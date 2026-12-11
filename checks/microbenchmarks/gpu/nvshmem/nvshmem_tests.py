# Copyright Swiss National Supercomputing Centre (CSCS/ETH Zurich)
# ReFrame Project Developers. See the top-level LICENSE file for details.
#
# SPDX-License-Identifier: BSD-3-Clause

import pathlib
import sys

import reframe as rfm
import reframe.utility.sanity as sn

sys.path.append(
    str(pathlib.Path(__file__).parent.parent.parent.parent / 'mixins'))
sys.path.append(
    str(pathlib.Path(__file__).parent.parent.parent.parent.parent /
        'config' / 'utilities'))

from uenv import uarch                                       # noqa: E402
from uenv_slurm_mpi_options import UenvSlurmMpiOptionsMixin  # noqa: E402


# One GPU per PE, with access to the other GPUs of the node.
#
# - Without binding, MPI_Init (NVSHMEM_BOOTSTRAP=mpi with
#   MPICH_GPU_SUPPORT_ENABLED=1) creates a CUDA context on GPU 0 before the
#   application selects its GPU, and NVSHMEM fails ("invalid resource handle"
#   in the collectives, illegal memory access in the puts).
# - --gpus-per-task=1 alone is not enough where Slurm constrains the devices
#   of each task with cgroups (ConstrainDevices=yes, e.g. starlex): a PE
#   cannot open the GPUs of the other PEs, CUDA P2P over NVLink is
#   unavailable and NVSHMEM falls back to the network for intranode
#   transfers (~24 GB/s instead of ~120 GB/s).
#   --gres-flags=allow-task-sharing gives every task access to all GPUs of
#   the job on the node, while CUDA_VISIBLE_DEVICES still selects one GPU per
#   task.  See https://jira.cscs.ch/browse/SD-70265 (node sharing), where
#   making this flag the default is being considered; once it is, it can be
#   dropped here.
GPU_BINDING = ['--gpus-per-task=1', '--gres-flags=allow-task-sharing']


class NVSHMEMPerftestBase(rfm.RunOnlyRegressionTest,
                          UenvSlurmMpiOptionsMixin):
    '''Run the device perftests shipped with NVSHMEM in the uenv.'''

    valid_systems = ['+nvgpu +uenv']
    valid_prog_environs = ['+uenv +nvshmem']
    maintainers = ['SSA']
    sourcesdir = None
    tags = {'production', 'uenv', 'bencher'}
    time_limit = '10m'
    benchmark = variable(str)
    min_size = variable(str, value='8')
    max_size = variable(str, value='1M')

    @run_after('setup')
    def set_executable(self):
        # The perftests are not part of the view: locate the nvshmem
        # installation in the uenv store
        self.prerun_cmds = [
            'NVSHMEM_PERFTEST=$(echo /user-environment/linux-*/nvshmem-*'
            '/bin/perftest/device)',
            'echo "NVSHMEM_PERFTEST=$NVSHMEM_PERFTEST"',
            'nvshmem-info -a | head -2'
        ]
        self.executable = f'$NVSHMEM_PERFTEST/{self.benchmark}'
        self.executable_opts = [
            f'--min_size {self.min_size}', f'--max_size {self.max_size}'
        ]
        self.job.launcher.options += GPU_BINDING

    @run_before('performance')
    def set_reference(self):
        arch = uarch(self.current_partition)
        if arch in self.reference_per_uarch:
            self.reference = {
                self.current_partition.fullname: self.reference_per_uarch[arch]
            }


@rfm.simple_test
class NVSHMEMPutBandwidthUENV(NVSHMEMPerftestBase):
    descr = 'NVSHMEM device put bandwidth between two GPUs'
    benchmark = 'pt-to-pt/shmem_put_bw'
    max_size = '8M'
    # intranode: NVLink between 2 GPUs of the same node
    # internode: Slingshot (libfabric/cxi) between 2 nodes
    placement = parameter(['intranode', 'internode'])
    reference_per_placement = {
        'intranode': {
            'gh200': {'bw': (120.0, -0.10, None, 'GB/s')},
        },
        'internode': {
            'gh200': {'bw': (23.0, -0.10, None, 'GB/s')},
        },
    }

    @run_after('init')
    def set_placement(self):
        self.num_tasks = 2
        self.num_tasks_per_node = 2 if self.placement == 'intranode' else 1
        self.reference_per_uarch = self.reference_per_placement[
            self.placement]

    @sanity_function
    def assert_sanity(self):
        return sn.assert_found(r'^#shmem_put_bw_uni', self.stdout)

    @performance_function('GB/s')
    def bw(self):
        # Bandwidth of the largest message size (last row of the table)
        return sn.extractall(
            r'^\d+\s+None\s+(?P<bw>\S+)', self.stdout, 'bw', float)[-1]


@rfm.simple_test
class NVSHMEMAlltoallLatencyUENV(NVSHMEMPerftestBase):
    descr = 'NVSHMEM device alltoall latency on all GPUs of 2 nodes'
    benchmark = 'coll/alltoall_latency'
    num_nodes = variable(int, value=2)
    # The small-message latency depends on the placement of the two nodes in
    # the dragonfly network (daint, prgenv-gnu/26.9:v3): ~38 us with both
    # nodes in the same group (as with sbatch --switches=1, which would pass
    # a 45 us limit), 48-50 us with the nodes in different groups.  The test
    # does not request --switches=1, to avoid long queue times, so the limit
    # (54 us) covers cross-group placement.  NVLink problems are caught by
    # NVSHMEMPutBandwidthUENV %placement=intranode.
    reference_per_uarch = {
        'gh200': {
            'latency': (36.0, None, 0.5, 'us'),
            'busbw': (8.7, -0.15, None, 'GB/s'),
        },
    }

    # 32-bit, block scope rows: size count type scope latency algbw busbw
    _row = (r'^\d+\s+\d+\s+32-bit\s+block\s+(?P<lat>\S+)\s+\S+\s+'
            r'(?P<busbw>\S+)')

    @run_after('setup')
    def set_num_tasks(self):
        num_gpus = self.current_partition.select_devices('gpu')[0].num_devices
        self.num_tasks_per_node = num_gpus
        self.num_tasks = self.num_nodes * num_gpus

    @sanity_function
    def assert_sanity(self):
        return sn.all([
            sn.assert_found(r'^#alltoall_device', self.stdout),
            sn.assert_found(self._row, self.stdout),
        ])

    @performance_function('us')
    def latency(self):
        # Smallest message size
        return sn.extractall(self._row, self.stdout, 'lat', float)[0]

    @performance_function('GB/s')
    def busbw(self):
        # Largest message size
        return sn.extractall(self._row, self.stdout, 'busbw', float)[-1]


class NVSHMEMBuildBase(rfm.RegressionTest, UenvSlurmMpiOptionsMixin):
    '''Build a single NVSHMEM source from src/ and run it on all GPUs of
    num_nodes nodes, one PE per GPU.'''

    valid_systems = ['+nvgpu +uenv']
    valid_prog_environs = ['+uenv +nvshmem']
    maintainers = ['SSA']
    build_system = 'SingleSource'
    build_locally = False
    tags = {'production', 'uenv'}
    time_limit = '10m'
    num_nodes = variable(int, value=2)

    @run_before('compile')
    def set_build(self):
        gpu = self.current_partition.select_devices('gpu')[0]
        view = '/user-environment/env/default'
        self.build_system.cxxflags = [
            '-rdc=true', f'-arch={gpu.arch}', '-ccbin mpicxx',
            f'-I{view}/include'
        ]
        self.build_system.ldflags = [
            f'-L{view}/lib', '-lnvshmem_host', '-lnvshmem_device'
        ]

    @run_after('setup')
    def set_num_tasks(self):
        num_gpus = self.current_partition.select_devices('gpu')[0].num_devices
        self.num_tasks_per_node = num_gpus
        self.num_tasks = self.num_nodes * num_gpus

    def assert_received(self, patt):
        '''Every PE must report exactly once that it received the number of
        its left neighbour; patt captures (pe, value).'''
        pes = sn.extractall(patt, self.stdout, 1, int)
        vals = sn.extractall(patt, self.stdout, 2, int)
        npes = self.num_tasks
        return sn.all([
            sn.assert_eq(sn.sorted(pes), list(range(npes))),
            sn.all(sn.map(
                lambda pv: sn.assert_eq(pv[1], (pv[0] - 1 + npes) % npes),
                sn.zip(pes, vals))),
        ])


@rfm.simple_test
class NVSHMEMRingUENV(NVSHMEMBuildBase):
    '''Build and run the dev-guide-ring example of NVSHMEM.

    The source in src/ is a copy of
    https://github.com/NVIDIA/nvshmem/blob/devel/examples/dev-guide-ring.cu
    (Apache-2.0).  Every PE sends its PE number to its right neighbour, so
    each PE must receive the number of its left neighbour.  The ring spans
    all GPUs of all nodes, so both NVLink and the network are exercised.

    The example selects its GPU with cudaSetDevice(mype_node) after
    nvshmem_init() (without checking the return code).  Two bootstraps are
    tested:

    - mpi: the uenv default (NVSHMEM_BOOTSTRAP=mpi, srun --mpi=cray_shasta,
      MPICH_GPU_SUPPORT_ENABLED=1).  MPI_Init, called by nvshmem_init(),
      creates a CUDA context on GPU 0 before the example selects its GPU;
      without GPU binding all PEs of a node would end up on GPU 0 and the
      internode puts fail with an illegal memory access.  Each task is
      therefore bound to one GPU with GPU_BINDING (--gpus-per-task=1
      --gres-flags=allow-task-sharing, see the comment there).
    - pmi2: NVSHMEM_BOOTSTRAP=pmi with NVSHMEM_BOOTSTRAP_PMI=PMI-2 and
      srun --mpi=pmi2, no GPU binding (the plain PMI bootstrap does not work
      with libfabric).  This only works for codes without MPI: Cray MPICH
      fails in MPI_Init under --mpi=pmi2.
    '''

    descr = 'Build and run the NVSHMEM dev-guide-ring example'
    sourcepath = 'dev-guide-ring.cu'
    executable = './dev-guide-ring'
    bootstrap = parameter(['mpi', 'pmi2'])

    @run_after('setup')
    def set_bootstrap(self):
        if self.bootstrap == 'mpi':
            self.env_vars['NVSHMEM_BOOTSTRAP'] = 'mpi'
            self.job.launcher.options += GPU_BINDING
        else:
            self.env_vars['NVSHMEM_BOOTSTRAP'] = 'pmi'
            self.env_vars['NVSHMEM_BOOTSTRAP_PMI'] = 'PMI-2'
            # Replace the --mpi option set by UenvSlurmMpiOptionsMixin
            self.job.launcher.options = [
                opt for opt in self.job.launcher.options
                if not opt.startswith('--mpi=')
            ] + ['--mpi=pmi2']

    @sanity_function
    def assert_sanity(self):
        return self.assert_received(r'^(\d+): received message (\d+)')


@rfm.simple_test
class NVSHMEMMPIInitUENV(NVSHMEMBuildBase):
    '''NVSHMEM and GPU-aware MPI in the same application.

    src/mpi-nvshmem-init.cu is based on
    https://github.com/NVIDIA/nvshmem/blob/devel/examples/mpi-based-init.cu:
    MPI is initialised first, the GPU is selected with the node-local MPI
    rank, and NVSHMEM is initialised on MPI_COMM_WORLD.  Every PE sends its
    PE number to its right neighbour with NVSHMEM, and an MPI_Allreduce is
    run on device memory.

    The test runs with the uenv defaults (NVSHMEM_BOOTSTRAP=mpi,
    MPICH_GPU_SUPPORT_ENABLED=1, srun --mpi=cray_shasta) and without GPU
    binding.  Selecting the GPU before NVSHMEM is initialised is what makes
    this work with MPICH_GPU_SUPPORT_ENABLED=1: the upstream example selects
    it afterwards and fails with an illegal memory access (or with an invalid
    device ordinal with --gpus-per-task=1).
    '''

    descr = 'NVSHMEM with GPU-aware Cray MPICH in the same application'
    sourcepath = 'mpi-nvshmem-init.cu'
    executable = './mpi-nvshmem-init'
    env_vars = {
        'NVSHMEM_BOOTSTRAP': 'mpi',
        'MPICH_GPU_SUPPORT_ENABLED': '1',
    }

    @sanity_function
    def assert_sanity(self):
        n = self.num_tasks
        return sn.all([
            self.assert_received(
                r'^\[(\d+) of \d+\] nvshmem received (\d+)'),
            sn.assert_eq(
                sn.count(sn.findall(
                    rf'^\[\d+ of {n}\] mpi allreduce {n * (n - 1) // 2} ',
                    self.stdout)),
                n),
        ])

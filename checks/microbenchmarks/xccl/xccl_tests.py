# Copyright Swiss National Supercomputing Centre (CSCS/ETH Zurich)
# ReFrame Project Developers. See the top-level LICENSE file for details.
#
# SPDX-License-Identifier: BSD-3-Clause

import pathlib
import sys

import reframe as rfm
import reframe.utility.sanity as sn

sys.path.append(str(pathlib.Path(__file__).parent.parent.parent / 'mixins'))
sys.path.append(str(pathlib.Path(__file__).parent.parent.parent.parent / 'config' / 'utilities'))  # noqa: E501

from uenv import uarch                                       # noqa: E402
from container_engine import ContainerEngineMixin            # noqa: E402
from lys_host_stack import LysHostStackMixin                 # noqa: E402
from slurm_mpi_pmix import SlurmMpiPmixMixin                 # noqa: E402
from uenv_slurm_mpi_options import UenvSlurmMpiOptionsMixin  # noqa: E402


class XCCLTestsBase(rfm.RunOnlyRegressionTest):
    valid_prog_environs = ['builtin']
    maintainers = ['amadonna', 'msimberg', 'UE', 'SSA']
    sourcesdir = None
    test_name = parameter(['all_reduce', 'sendrecv'])
    num_nodes = variable(int, value=2)
    min_bytes = variable(str, value='1024M')
    max_bytes = variable(str, value='1024M')
    tags = {'production', 'maintenance'}
    env_vars = {
        'NCCL_DEBUG': 'Info',
        'FI_LOG_LEVEL': 'Info',
        # Make sure hwloc doesn't try to load GL components, which would make
        # the tests hang if there's no display.
        'HWLOC_COMPONENTS': '-gl',
    }

    reference_per_test = {
        'sendrecv': {
            'gh200': {
                'GB/s': (24.0, -0.05, 0.05, 'GB/s')
            },
            'mi300': {
                'GB/s': (24.0, -0.05, 0.05, 'GB/s')
            },
            'mi200': {
                # No upper bound: RCCL 2.30 (ROCm 7.14) reaches ~20 GB/s,
                # RCCL from ROCm 7.2 ~12 GB/s
                'GB/s': (13.5, -0.18, None, 'GB/s')
            },
            'a100': {
                'GB/s': (13.5, -0.15, 0.15, 'GB/s')
            }
        },
        'all_reduce': {
            'gh200': {
                'GB/s': (150.0, -0.10, 0.10, 'GB/s')
            },
            'mi300': {
                'GB/s': (140.0, -0.05, 0.05, 'GB/s')
            },
            'mi200': {
                'GB/s': (105.0, -0.05, 0.05, 'GB/s')
            },
            'a100': {
                'GB/s': (66.0, -0.05, 0.05, 'GB/s')
            }
        }
    }

    @run_after('setup')
    def set_executable(self):
        self.executable = f'{self.test_name}_perf'

    @run_after('setup')
    def set_num_gpus_per_node(self):
        curr_part = self.current_partition
        self.num_gpus_per_node = curr_part.select_devices('gpu')[0].num_devices
        self.num_tasks_per_node = self.num_gpus_per_node
        self.num_tasks = self.num_nodes * self.num_gpus_per_node

        # Give each rank its share of the node: with a single core per rank
        # the (R|N)CCL proxy threads compete with the rank and the bandwidth
        # drops (e.g. from 101 to 45 GB/s for RCCL all_reduce on MI200)
        num_cpus = curr_part.processor.num_cpus
        if num_cpus:
            self.num_cpus_per_task = num_cpus // self.num_gpus_per_node

    @run_after('setup')
    def set_switches(self):
        # Keep both nodes in the same network group: the inter-node
        # bandwidth drops when the nodes are in different groups
        self.extra_resources.update({'switches': {'num_switches': 1}})

    @run_after('setup')
    def set_nchannels_per_net_peer(self):
        # The following boosts performance for sendrecv in multiple nodes
        # See https://github.com/NVIDIA/nccl/issues/1272
        if self.test_name == 'sendrecv':
            self.env_vars['NCCL_NCHANNELS_PER_NET_PEER'] = 4

    @run_after('setup')
    def set_executable_opts(self):
        self.executable_opts = [
            f'--minbytes {self.min_bytes}', f'--maxbytes {self.max_bytes}',
            '--ngpus 1'
        ]

    @sanity_function
    def assert_sanity(self):
        return sn.all([
            sn.assert_found(r'Out of bounds values\s*:\s*0\s*OK', self.stdout),
            sn.assert_found(
                r'NCCL (INFO|WARN) NET/OFI Selected [pP]rovider is cxi',
                self.stdout
            )
        ])

    @run_before('performance')
    def set_reference(self):
        self.uarch = uarch(self.current_partition)
        if self.uarch is not None and \
           self.uarch in self.reference_per_test[self.test_name]:
            self.reference = {
                self.current_partition.fullname:
                    self.reference_per_test[self.test_name][self.uarch]
            }

    @run_before('performance')
    def set_perf(self):
        self.perf_patterns = {
            'GB/s': sn.extractsingle(
                r'Avg bus bandwidth\s*:\s*(?P<gbs>\S+)',
                self.stdout, 'gbs', float)
        }


class XCCLTestsBaseCE(XCCLTestsBase, ContainerEngineMixin,
                      SlurmMpiPmixMixin, LysHostStackMixin):
    # NCCL over Slingshot: on lys the host libfabric stack must be mounted
    # into the container (see LysHostStackMixin).
    host_libfabric_mounts = True
    container_env_table = {
        'annotations.com.hooks': {
            'aws_ofi_nccl.enabled': 'true'
        }
    }


class XCCLTestsBaseUENV(XCCLTestsBase, UenvSlurmMpiOptionsMixin):
    tags.add('bencher')


def _set_xccl_uenv_env_vars(env_vars):
    env_vars.update(
        {
            # These variables are documented on
            # https://docs.cscs.ch/software/communication/nccl/#using-nccl
            'NCCL_CROSS_NIC': '0',
            'NCCL_PXN_DISABLE': '1',
            'NCCL_NET': '\'AWS Libfabric\'',
            'NCCL_NET_GDR_LEVEL': 'PHB',
            'NCCL_PROTO': '^LL128',
            'FI_CXI_DEFAULT_CQ_SIZE': '131072',
            'FI_CXI_DEFAULT_TX_SIZE': '32768',
            'FI_CXI_DISABLE_HOST_REGISTER': '1',
            'FI_CXI_RX_MATCH_MODE': 'software',
            'FI_MR_CACHE_MONITOR': 'userfaultfd',
            # The following have been found to help avoid hangs, but are not
            # yet documented elsewhere
            'FI_CXI_RDZV_EAGER_SIZE': '0',
            'FI_CXI_RDZV_GET_MIN': '0',
            'FI_CXI_RDZV_THRESHOLD': '0',
        }
    )


@rfm.simple_test
class NCCLTestsCE(XCCLTestsBaseCE):
    # The Containerfiles for the images used in NCCL CE checks can be found at
    # https://github.com/sarus-suite/containerfiles-ci/tree/main/hpc/benchmarks
    descr = 'Point-to-Point and All-Reduce NCCL tests with CE'
    valid_systems = ['+ce +nvgpu']
    tags.add('ce_dev')
    container_image = (
        'jfrog.svc.cscs.ch/ghcr/sarus-suite/containerfiles-ci/'
        'nccl-tests:2.17.9-ompi5.0.9-ofi1.22-cuda12.8.1')
    container_workdir = '/nccl-tests-2.17.9/build/'

    # Disable Nvidia Driver requirement
    env_vars['NVIDIA_DISABLE_REQUIRE'] = 1

    @run_after('init')
    def setup_ce(self):
        self.container_env_table['annotations.com.hooks'].update({
            'aws_ofi_nccl.variant': 'cuda-dl'
        })


@rfm.simple_test
class NCCLTestsCEHost(NCCLTestsCE):
    descr = 'Point-to-Point and All-Reduce NCCL test with CE and host netstack'

    @run_after('init')
    def setup_netstack_source(self):
        self.container_env_table['annotations.com.hooks'].update({
            'netstack.source': 'host'
        })


@rfm.simple_test
class NCCLTestsSkybox(NCCLTestsCE):
    descr = 'Point-to-Point and All-Reduce NCCL tests with CE/Skybox'
    tags = {'ce_dev', 'skybox'}
    spank_option = 'edf'

    @run_after('init')
    def setup_hooks(self):
        self.container_env_table['annotations.com.hooks'].update({
            'cxi.enabled': 'true'
        })


@rfm.simple_test
class NCCLTestsUENV(XCCLTestsBaseUENV):
    descr = 'Point-to-Point and All-Reduce NCCL tests with uenv'
    valid_systems = ['+nvgpu']
    valid_prog_environs = ['+uenv +nccl-tests']

    @run_after('setup')
    def set_env_vars(self):
        _set_xccl_uenv_env_vars(self.env_vars)


def _set_rccl_min_nchannels(gpu_devices, env_vars):
    # https://rocm.docs.amd.com/projects/rccl/en/latest/how-to/rccl-usage-tips.html#improving-performance-on-the-mi300x-accelerator-when-using-fewer-than-8-gpus # noqa: E501
    if gpu_devices.num_devices < 8 and gpu_devices.arch == 'gfx942':
        env_vars['NCCL_MIN_NCHANNELS'] = 32


@rfm.simple_test
class RCCLTestsCE(XCCLTestsBaseCE):
    descr = 'Point-to-Point and All-Reduce RCCL tests with CE'
    valid_systems = ['+ce +amdgpu']
    image_tag = parameter(['rocm7.2.3-ubuntu24.04'])

    @run_after('init')
    def setup_ce(self):
        rocm_major = self.image_tag.split('.')[0]
        self.container_image = (f'jfrog.svc.cscs.ch#reframe-oci/rccl-tests:'
                                f'{self.image_tag}')
        self.container_env_table['annotations.com.hooks'].update({
            'aws_ofi_nccl.variant': rocm_major
        })

    @run_after('setup')
    def set_env_vars(self):
        _set_rccl_min_nchannels(
            self.current_partition.select_devices('gpu')[0], self.env_vars)
        self.env_vars['HSA_ENABLE_IPC_MODE_LEGACY'] = 1


def _set_rccl_uenv_env_vars(env_vars):
    env_vars.update(
        {
            'NCCL_GDRCOPY_ENABLE': '1',
            'NCCL_NET_FORCE_FLUSH': '1',
            'FI_CXI_DISABLE_NON_INJECT_MSG_IDC': '1',
            'NCCL_NET_PLUGIN': 'librccl-net.so'
            # Use aws-ofi-rccl plugin with rccl
        }
    )


@rfm.simple_test
class RCCLTestsUENV(XCCLTestsBaseUENV):
    descr = 'Point-to-Point and All-Reduce RCCL tests with uenv'
    valid_systems = ['+amdgpu']
    valid_prog_environs = ['+uenv +rccl-tests']
    sourcesdir = 'src'

    @run_after('setup')
    def set_gpu_wrapper(self):
        # Select the GPU local to the cores Slurm assigned to each rank:
        # Slurm assigns cores in rank order, which on MI200 does not
        # match the GPU numbering
        wrapper = f'{uarch(self.current_partition)}-wrapper.sh'
        if (pathlib.Path(self.prefix) / 'src' / wrapper).exists():
            self.executable = f'./{wrapper} {self.executable}'
            # The wrapper exposes a single GPU per rank: use it instead of
            # the default local rank based device selection of rccl-tests
            self.env_vars['NCCL_TESTS_DEVICE'] = 0

    @run_after('setup')
    def set_env_vars(self):
        gpu_devices = self.current_partition.select_devices('gpu')[0]
        _set_rccl_min_nchannels(gpu_devices, self.env_vars)
        _set_xccl_uenv_env_vars(self.env_vars)
        _set_rccl_uenv_env_vars(self.env_vars)

        # The RCCL 2.30 (ROCm 7.14) tuner picks Ring over Tree for the
        # 2-node all_reduce on MI300A, which caps it at ~85 GB/s; Tree
        # reaches ~135 GB/s, as RCCL 2.27 (ROCm 7.2) selects by default
        if self.test_name == 'all_reduce' and gpu_devices.arch == 'gfx942':
            self.env_vars['NCCL_ALGO'] = 'Tree'

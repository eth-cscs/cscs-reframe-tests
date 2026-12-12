# Copyright Swiss National Supercomputing Centre (CSCS/ETH Zurich)
# ReFrame Project Developers. See the top-level LICENSE file for details.
#
# SPDX-License-Identifier: BSD-3-Clause
#
# The Containerfiles for the images used in these checks can be found at
# https://github.com/sarus-suite/containerfiles-ci/tree/main/hpc/applications/pyfr

import sys
import pathlib
import reframe as rfm
import reframe.utility.sanity as sn

sys.path.append(str(pathlib.Path(__file__).parent.parent.parent / 'mixins'))  # noqa: E501
sys.path.append(str(pathlib.Path(__file__).parent.parent.parent.parent / 'config' / 'utilities'))  # noqa: E501

from uenv import uarch                             # noqa: E402
from container_engine import ContainerEngineMixin  # noqa: E402
from slurm_mpi_pmix import SlurmMpiPmixMixin       # noqa: E402


@rfm.simple_test
class PyFR_CE(rfm.RunOnlyRegressionTest,
              ContainerEngineMixin,
              SlurmMpiPmixMixin):
    descr = 'PyFR for CE'
    valid_systems = ['+ce +nvgpu']
    valid_prog_environs = ['builtin']
    backend = parameter(['cuda'])
    test_name = parameter(['3d-taylor-green-ci'])
    maintainers = ['UE']
    tags = {'production', 'ce_dev', 'maintenance'}

    num_tasks = 2
    num_tasks_per_node = 1
    time_limit = '3m'

    container_image = 'jfrog.svc.cscs.ch/ghcr/sarus-suite/containerfiles-ci/pyfr:2.1-ompi5.0.9-ofi1.22-cuda12.8.1'
    container_workdir = '/pyfr-test-cases/3d-taylor-green'
    container_env_table = {
        'env': {
            'UCX_WARN_UNUSED_ENV_VARS': 'n'
        }
    }
    regex_sim_complete = (
        r'100\.0.* 5.00/5.00 ela: 00:00:(?P<sec>\d+) rem: 00:00:00$')

    reference_per_test = {
        '3d-taylor-green-ci': {
            'gh200': {
                'elapsed': (18.0, -0.10, 0.10, 's')
            },
            'a100': {
                'elapsed': (36.0, -0.10, 0.10, 's')
            }
        }
    }

    @run_after('setup')
    def set_executable(self):
        self.executable = f'pyfr'
        self.executable_opts = [
            f'-p',
            f'run',
            f'--backend {self.backend}',
            f'taylor-green-p2.pyfrm',
            f'taylor-green-ci.ini',
        ]

    @sanity_function
    def assert_sanity(self):
        s1 = sn.assert_found(self.regex_sim_complete, self.stderr)
        return sn.all([s1])

    @performance_function('s')
    def elapsed(self):
        return sn.extractsingle(self.regex_sim_complete, self.stderr, 'sec',
                                float)

    @run_before('performance')
    def set_perf_reference(self):
        self.uarch = uarch(self.current_partition)
        if self.uarch is not None and \
           self.uarch in self.reference_per_test[self.test_name]:
            self.reference = {
                self.current_partition.fullname:
                    self.reference_per_test[self.test_name][self.uarch]
            }
            # lys-specific: the cross-group penalty (check nodes span
            # different switch groups) costs ~11% vs the same-group
            # gh200 baseline — 20.0 s measured on the 5509+7670 pair
            # (n=1, re-base after more samples), consistent with OMB -8%
            # and NCCL sendrecv -6%. Override the gh200 reference with a
            # lys-adjusted value.
            if self.current_system.name == 'lys':
                self.reference = {
                    self.current_partition.fullname: {
                        'elapsed': (20.0, -0.10, 0.10, 's')
                    }
                }


@rfm.simple_test
class PyFR_Skybox(PyFR_CE):
    descr = 'PyFR for CE/Skybox'
    tags = {'ce_dev', 'skybox'}
    spank_option = 'edf'

    @run_after('init')
    def setup_hooks(self):
        self.container_env_table['annotations.com.hooks'] = {
            'cxi.enabled': 'true'
        }

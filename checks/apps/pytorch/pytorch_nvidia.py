import re  # noqa: F401
import sys
import pathlib
import reframe as rfm
import reframe.utility.sanity as sn


from pytorch_test_base import PyTorchTestBase
sys.path.append(str(pathlib.Path(__file__).parent.parent.parent / 'mixins'))
from container_engine import ContainerEngineMixin  # noqa: E402
from lys_host_stack import LysHostStackMixin       # noqa: E402

sys.path.append(
    str(pathlib.Path(__file__).parent.parent.parent.parent / 'utility')
)
from nvcr import nvidia_image_tags


@rfm.simple_test
class test_image_tag_retrieval(rfm.RunOnlyRegressionTest):
    valid_systems = ['+nvgpu']
    valid_prog_environs = ['builtin']
    executable = 'echo'

    @sanity_function
    def assert_found_tags(self):
        return sn.assert_found(r'pytorch tags: \S+', self.stdout)
    
    @run_before('run')
    def set_container_variables(self):
        self.executable_opts = [
            f'pytorch tags: {",".join(nvidia_image_tags("pytorch"))}'
        ]


@rfm.simple_test
class PyTorchDdpCeNv(PyTorchTestBase, ContainerEngineMixin,
                     LysHostStackMixin):
    descr = ('Check the training throughput using the ContainerEngine and '
             'NVIDIA NGC')
    valid_systems = ['+ce +nvgpu']
    maintainers = ['ml-team']
    # NCCL over Slingshot: on lys the host libfabric stack must be mounted
    # into the container (see LysHostStackMixin).
    host_libfabric_mounts = True
    aws_ofi_nccl = parameter([True])
    curated_images = ['nvcr.io#nvidia/pytorch:25.06-py3']

    # NOTE: only the "-py3" image is supported by the test
    supported_flavors = ["-py3"] 

    pytorch_tags = nvidia_image_tags('pytorch')
    latest_tags = []

    # FIXME: 25.08-py3 version and above use Cuda 13 see:
    # https://jira.cscs.ch/browse/VCUE-1039

    # for flavor in supported_flavors:
    #     versions = []
    #     for tag in pytorch_tags:
    #         if re.match(rf'^\d+\.\d+{flavor}$', tag):
    #             versions.append(tag[:-len(flavor)])

    #     if versions:
    #         latest_version = max(versions)
    #         latest_tags += [f'{latest_version}{flavor}']

    latest_images = [f'nvcr.io#nvidia/pytorch:{tag}' for tag in latest_tags]
    image = parameter(curated_images + latest_images)
    env_vars = {
        'NCCL_DEBUG': 'Info',
    }
    tags = {'production', 'ce'}

    @run_after('init')
    def set_image(self):
        self.container_image = self.image
        if self.aws_ofi_nccl:
            # Only cuda12 is supported at the moment
            cuda_major = 'cuda12'
            self.container_env_table = {
                'annotations.com.hooks': {
                    'aws_ofi_nccl.enabled': 'true',
                    'aws_ofi_nccl.variant': cuda_major,
                },
            }

@rfm.simple_test
class PyTorchDdpCeNvlarge(PyTorchDdpCeNv):
    num_nodes = parameter([3, 8])

    @run_after('init')
    def lys_node_budget(self):
        # lys has 5 nodes, 3 of them usable (one is permanently held by a
        # maintenance reservation); the 8-node variant can never run there.
        if (self.current_system.name == 'lys' and self.num_nodes > 3):
            self.skip(f'{self.num_nodes}-node variant exceeds the lys '
                      f'node budget (3 usable nodes)')


# FIXME: libc comptibility issue on Clariden
# + srun -l --gpus-per-task=1 python cnn_distr.py
# srun: /lib64/libc.so.6: version `GLIBC_2.34' not found
# (required by /opt/cscs/aws-ofi-ccl-plugin/cuda12/libnccl-net.so)
# TODO: build libnccl-net.so plug-in in the test setup phase
@rfm.simple_test
class PyTorchDdpMambaNv(PyTorchTestBase):
    descr = 'Check the training throughput on bare-metal'
    valid_systems = []  #DISABLED TEST, change to ['+nvgpu'] to renable it
    maintainers = ['ml-team']
    time_limit = '30m'
    torch_version = parameter([
         'nccl cuda=12.6', # Latest cu12.6; incompatible driver
    ])
    tags = {'production'}

    @run_after('setup')
    def activate_venv(self):
        self.prerun_cmds = [
            f'set -xe', f'. setup_conda.sh $PWD/forge',
            f'conda update -n base -c conda-forge conda',
            f'conda clean --all',
            f'conda create -p $PWD/forge/envs/rfm {self.torch_version} '
            f'-c nvidia -y',
            f'conda activate $PWD/forge/envs/rfm',
            f'pip install torch torchvision torchaudio --index-url '
            f'https://download.pytorch.org/whl/cu126',
            f'pip install python-hostlist',
            f'. activate_ofi.sh cuda12',
        ]

        self.postrun_cmds = ['rm Miniforge*.sh', 'rm -rf forge']

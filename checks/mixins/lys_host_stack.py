# Copyright Swiss National Supercomputing Centre (CSCS/ETH Zurich)
# ReFrame Project Developers. See the top-level LICENSE file for details.
#
# SPDX-License-Identifier: BSD-3-Clause

"""Fallback workaround for the lys vcluster's host hook stack.

**2026-12-07: the lys host hook stack was fixed server-side.** Containers
start cleanly with the stock hooks and *no* OCI annotations - verified with
single- and two-node starts from the documented EDF.  This mixin therefore
no longer applies anything by default; the workaround below is kept behind
``lys_hook_workaround = True`` as a fallback and for bisecting hook vs.
mount problems.

History: the lys enroot hook stack (CSCS_2026_05_1, installed 2026-10-02)
was templated for Alps and broke container starts:

- ``10-netstack.sh`` mounts a netstack artifact from ``/capstor``, which is
  not mounted on lys.
- ``89-libfabric-cxi.sh`` mounts the host libfabric from the Alps path
  ``/opt/cray/libfabric/host/lib64``, which does not exist on lys (lys has
  ``/opt/cray/libfabric/<version>/``).

The workaround switched containers to the host netstack, disabled the cxi
hook and - for MPI containers - bind-mounted the host libfabric stack
(which has the ``cxi`` provider) at paths the container loader searches.
The mount targets must be ``/lib`` and ``/usr/lib``: ``/usr/lib64`` is not
in the Ubuntu container's loader path and ``LD_LIBRARY_PATH`` from the job
environment is overridden by the image environment (pyxis/enroot).

See ``containers/reframe/README.md`` ("lys container notes") for the full
story and the verified ``OMB_MBW_MR_FullTopology`` result (23.4 GB/s
aggregate cross-switch, matching the daint baseline).

On every system other than lys the mixin is a no-op, so upstream test
behaviour is unchanged.
"""

import reframe as rfm


# Host libfabric on lys (OFI 1.29.1 with the cxi provider compiled in).
LIBFABRIC_DIR = '/opt/cray/libfabric/2.3.1/lib64'

# Host dependencies of libfabric.so.1 (from ldd, minus glibc libraries).
# Regenerate with:
#   ldd /opt/cray/libfabric/2.3.1/lib64/libfabric.so.1
# mounted into /usr/lib, which the container loader searches by default.
LIBFABRIC_DEPS = [
    'libcxi.so.1',
    'libcurl.so.4',
    'libjson-c.so.5',
    'libatomic.so.1',
    'libnl-3.so.200',
    'libnghttp2.so.14',
    'libidn2.so.0',
    'libssh.so.4',
    'libpsl.so.5',
    'libssl.so.3',
    'libcrypto.so.3',
    'libgssapi_krb5.so.2',
    'libldap_r-2.4.so.2',
    'liblber-2.4.so.2',
    'libzstd.so.1',
    'libbrotlidec.so.1',
    'libz.so.1',
    'libunistring.so.2',
    'libjitterentropy.so.3',
    'libkrb5.so.3',
    'libk5crypto.so.3',
    'libcom_err.so.2',      # from /lib64 on the host
    'libkrb5support.so.0',
    'libsasl2.so.3',
    'libbrotlicommon.so.1',
    'libkeyutils.so.1',
    'libselinux.so.1',
    'libpcre2-8.so.0',
]


class LysHostStackMixin(rfm.RegressionTestPlugin):
    """Fallback hook workaround for lys (no-op by default since 2026-12-07).

    Set ``lys_hook_workaround = True`` to restore the pre-fix behaviour
    (hook-disabling annotations, plus the host libfabric mounts when
    ``host_libfabric_mounts`` is set) - useful if the server-side fix
    regresses or to bisect hook vs. mount problems.
    """

    #: Restore the pre-fix hook workaround (annotations + optional mounts).
    lys_hook_workaround = variable(bool, value=False)

    #: Bind-mount the host libfabric stack into the container (required for
    #: MPI over Slingshot inside the container when the workaround is
    #: active).  Harmless for non-MPI containers, but kept opt-in to keep
    #: EDFs minimal.
    host_libfabric_mounts = variable(bool, value=False)

    @run_after('init')
    def lys_host_stack(self):
        if self.current_system.name != 'lys':
            return

        if not self.lys_hook_workaround:
            return

        self.container_env_table.setdefault(
            'annotations.com.hooks', {}).update({
                'netstack.source': 'host',
                'cxi.enabled': 'false',
            })

        if self.host_libfabric_mounts:
            mounts = [f'{LIBFABRIC_DIR}:{LIBFABRIC_DIR}']
            mounts.append(f'{LIBFABRIC_DIR}/libfabric.so.1:/lib/libfabric.so.1')
            mounts.append(
                f'{LIBFABRIC_DIR}/libfabric.so.1:/usr/lib/libfabric.so.1')
            for lib in LIBFABRIC_DEPS:
                # libcom_err.so.2 lives under /lib64 on the lys host
                src_dir = '/lib64' if lib == 'libcom_err.so.2' else '/usr/lib64'
                mounts.append(f'{src_dir}/{lib}:/usr/lib/{lib}')
            self.container_mounts += mounts

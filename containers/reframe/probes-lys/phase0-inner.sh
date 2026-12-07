#!/bin/bash
#
# Runs INSIDE the container started with only the _Host netstack annotation
# (netstack.source=host, cxi.enabled=true) - the condition the
# OMB_*_CE_Host / NCCLTestsCEHost variants produce on a normal node.
# Reaching this output at all means the container STARTED (hooks soft-failed
# or worked); pyxis errors in the surrounding slurm log mean a hard failure.
#

echo "== P1 hostname =="
hostname
echo "== /dev/cxi =="
ls /dev/cxi* 2>&1 | head -6
echo "== libfabric seen by the loader =="
ldconfig -p 2>/dev/null | grep -i fabric | head -2
echo "== providers of the container's libfabric =="
/usr/bin/fi_info -l 2>&1 | grep -E "^[a-z_0-9]+:" | head -10
echo "P1 INNER DONE"

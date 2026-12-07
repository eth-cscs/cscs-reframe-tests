#!/bin/bash
#
# Phase-0 probes for the lys TRE test porting (Milestone A pre-flight).
# Runs host-level probes (P3-P6), the _Host netstack container probe (P1)
# and an nvcr.io image pull (P2) on one compute node.
#
# Submit via FirecREST:
#   firecrest submit --working-dir "${REMOTE_DIR}" \
#       "remote://${REMOTE_DIR}/probes/phase0.sh"
#

#SBATCH --job-name=lys-phase0
#SBATCH --time=00:30:00
#SBATCH --nodes=1

echo "== node =="
hostname

echo "== P3: cray pm_counters (sysfs) =="
ls /sys/cray/pm_counters/ 2>&1
echo -n "energy: "; cat /sys/cray/pm_counters/energy 2>&1 | head -1
echo -n "power:  "; cat /sys/cray/pm_counters/power 2>&1 | head -1
scontrol show node "$(hostname)" 2>/dev/null | grep -iE "energy|power" | head -4

echo "== P3: DCGM =="
ls -l /usr/bin/dcgmi 2>&1
dcgmi discovery -l 2>&1 | head -6

echo "== P4: netifaces =="
ip -o link show | awk '{print $2, $9}'
ip -o addr show | awk '{print $2, $4}' | head -20

echo "== P5: storage layout =="
echo "SCRATCH=${SCRATCH:-unset}"
df -h /vast 2>&1 | tail -1
ls -ld /vast/scratch/"$(whoami)" 2>&1
ls -ld /store /project /capstor /iopsstor /ritom 2>&1 | head -6
echo -n "resourcesdir: "; ls /vast/scratch/firecr02/reframe/resources 2>&1 | head -3

echo "== P6: egress =="
echo -n "dns github.com: "; getent hosts github.com 2>&1 | head -1
echo -n "https www.cscs.ch: "; curl -sI -m 15 https://www.cscs.ch 2>&1 | head -1
echo -n "https nvcr.io/v2/: "; curl -sI -m 15 https://nvcr.io/v2/ 2>&1 | head -1

echo "== P1: container with netstack.source=host ONLY (faithful _Host condition) =="
srun --environment="${SCRATCH}/reframe/probes/phase0-host.toml" \
    bash "${SCRATCH}/reframe/probes/phase0-inner.sh"

echo "== P2: nvcr.io image pull (small CUDA base image) =="
which enroot
cd "${SCRATCH}/reframe/probes" \
    && timeout 900 enroot import \
       docker://nvcr.io/nvidia/cuda:12.8.1-base-ubuntu24.04 \
       -o nvcr-cuda-base.sqsh 2>&1 | tail -3
ls -lh "${SCRATCH}/reframe/probes/nvcr-cuda-base.sqsh" 2>&1

echo "PHASE0 DONE"

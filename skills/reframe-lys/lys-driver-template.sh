#!/bin/bash
# =============================================================================
# lys-driver-template.sh — the canonical ReFrame driver for the lys vcluster
# =============================================================================
#
# USAGE: copy this script, set DRIVER_NAME, CHECKS array (or the reframe
# invocation), and submit via FirecREST:
#
#   firecrest submit --working-dir ${SCRATCH}/reframe \
#       remote://${SCRATCH}/reframe/<this-script>.sh
#
# This template embodies ALL THREE lys workarounds (see skills/reframe-lys/
# SKILL.md §3–§6 for the full story). Do NOT remove any of them unless the
# corresponding platform fix has landed and been verified.
#
# -----------------------------------------------------------------------------
# THE WORKAROUND STACK (all three are needed for every lys driver):
#
# W1 — SCRATCH fix (EDF [env] override):
#     The driver EDF (reframe-fix.toml) carries an [env] section with a
#     literal SCRATCH value, bypassing the token-export mangling that
#     corrupts $SCRATCH inside the driver container. Without this, pyxis
#     computes an invalid imagestore path and cold pulls trigger the
#     per-step re-pull storm (the 11-27 mechanism). The EDF is now
#     shipped in the repo as containers/reframe/reframe-fix.toml (a
#     template; test-on-lys.sh fills and uploads it) - the path in the
#     srun --environment line below must match.
#
# W2 — SLURM_CPU_BIND scrub (driver-script unset):
#     The driver srun sets SLURM_CPU_BIND (and friends) with a full-node
#     mask for THIS node's allocation (288 CPUs on nid005508). Reframe
#     inherits it inside the container, and sbatch propagates it to the
#     check jobs — where the stale mask collides with the check's own
#     (smaller) allocation: "CPU binding outside of job step allocation"
#     → "Unable to satisfy cpu bind request" → task launch failure.
#     The unset in the bash -c below scrubs these before reframe runs.
#
# W3 — Config access-block (config/systems/lys.py):
#     lys.py now carries 'access': [account, --gpus-per-node=4] matching
#     every other vcluster (daint, clariden, santis, starlex, turnen).
#     This is parity, not a binding fix — but keep it for consistency.
#
# -----------------------------------------------------------------------------
# OPERATIONAL RULES (from the milestone-A runbook):
#   R1: Pin the driver to ONE node and keep >= 2 nodes free for the
#       checks (never occupy a node a check needs: the full-node driver
#       allocation holds it and the check deadlocks in PENDING). On lys
#       the proven example pin is nid005508 - it keeps the healthy pair
#       5509/7670 free for the checks; see the node table in SKILL.md
#       for the current healthy set.
#   R2: 2-node checks must run ONE per reframe invocation (concurrent
#       2-node jobs block-cancel each other).
#   R3: Stage dirs persist for FAILED checks only; successful checks'
#       stage dirs are cleaned at run end.
#   R4: f7t uploads over an existing filename silently no-op — always
#       upload under a NEW name + rename via a job (mv + chmod + md5).
#   R5 (2026-12-10): check jobs get AT MOST 2 nodes — 3 usable nodes
#       minus 1 for this driver. 3-node checks are on-demand only and
#       must NOT run under this driver: the full-node allocation holds
#       the node they need (PENDING(Resources) forever; jobs 151495/151496).
# =============================================================================

#SBATCH --job-name=lys-DRIVER_NAME
#SBATCH --time=00:30:00
#SBATCH --nodes=1
# Example pin per R1 (any single node the checks do NOT need works);
# on lys nid005508 keeps the pair 5509/7670 free for check jobs.
#SBATCH --nodelist=nid005508

CRT=${SCRATCH}/reframe/crt
export CRT

# ---------------------------------------------------------------------------
# Replace the check list below with the checks you want to run (serial,
# one reframe invocation per 2-node check — rule R2).
# ---------------------------------------------------------------------------
echo "=============== DRIVER_NAME ==============="
srun --environment="${SCRATCH}/reframe/reframe-fix.toml" \
    bash -c 'unset SLURM_CPU_BIND SLURM_CPU_BIND_LIST SLURM_CPU_BIND_TYPE \
             SLURM_DISTRIBUTION SLURM_JOB_CPUS_PER_NODE SLURM_JOB_GPUS \
             SLURM_CPUS_ON_NODE SLURM_JOB_NUM_NODES; \
             exec reframe -C "$CRT"/config/cscs.py \
                 -c "$CRT"/checks/containers/container_engine/sphexa.py \
                 -p builtin --system lys -r \
                 -n SphExa_CE' \
    || echo "!!! SphExa_CE FAILED (rc=$?)"

# For additional checks, duplicate the srun block above with the
# appropriate -c (check file) and -n (check name). For single-node
# checks you may batch them in one invocation; for 2-node checks,
# one invocation each (rule R2).

echo DRIVER-DONE

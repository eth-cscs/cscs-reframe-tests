#!/bin/bash

# NOTE: no hardcoded --account. The `csstaff` account is no longer valid
# for all lys users ("Invalid account or account/partition combination"
# as of 2026-11); sbatch then uses the user's default account (e.g.
# `chuv`). Pass an account via `firecrest submit --account <name>` if
# needed.
#SBATCH --job-name=test-reframe-lys
#SBATCH --time=00:10:00
#SBATCH --nodes=1

# The lys host hook stack required the two annotation overrides below
# during the 2026-11-27 -> 12-07 outage; it was fixed server-side on
# 2026-12-07 and containers now start cleanly with NO annotations
# (verified single- and two-node after the fix). The overrides were
# removed with the fix - do NOT reintroduce them by default: setting
# cxi.enabled=false also disables the aws-ofi-nccl injection.
# See README.md "lys container notes" for the full story.

set -euo pipefail

mkdir -p "${SCRATCH}/reframe/.reframe"

# Move the freshly uploaded EDF into place (f7t same-name upload
# no-ops; W1 SCRATCH fix - see containers/reframe/README.md).
mv -f "${SCRATCH}/reframe/reframe-fix.new.toml" \
    "${SCRATCH}/reframe/reframe-fix.toml" \
    || { echo "ERROR: EDF reframe-fix.new.toml missing - the upload did not land" >&2; exit 1; }

srun --environment="${SCRATCH}/reframe/reframe-fix.toml" \
    reframe -C /opt/cscs-reframe-tests/config/cscs.py \
    -c /opt/cscs-reframe-tests/checks/ \
    --system lys:normal \
    -n SlurmGPUGresTest \
    -r

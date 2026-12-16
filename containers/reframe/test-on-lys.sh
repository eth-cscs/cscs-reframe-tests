#!/bin/bash

# Local driver script (runs on any FirecREST-capable host) that runs the ReFrame smoke test
# inside the container on lys via FirecREST.

set -euo pipefail

# PRE-REQ: Load FirecREST environment and CLI.

export FIRECREST_SYSTEM=lys

# Derive remote user and scratch path from FirecREST.
#
# `firecrest id` fails against the lys deployment with CLI 3.7.x ("Operation
# failed: 'group'": the server returns `groups` as a list and no singular
# `group` key). Fall back to FIRECREST_REMOTE_USER in that case.
REMOTE_USER="${FIRECREST_REMOTE_USER:-}"
if [[ -z "${REMOTE_USER}" ]]; then
    REMOTE_USER="$(firecrest id 2>/dev/null | awk -F'[()]' '{print $2}' || true)"
fi
if [[ -z "${REMOTE_USER}" ]]; then
    echo "ERROR: could not determine the remote user." >&2
    echo "       'firecrest id' failed and FIRECREST_REMOTE_USER is unset." >&2
    exit 1
fi
REMOTE_SCRATCH=$(firecrest systems | jq -r '.[0].fileSystems[] | select(.dataType=="scratch") | .path')
REMOTE_DIR="${REMOTE_SCRATCH}/${REMOTE_USER}/reframe"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# f7t uploads are asynchronous (they return on submission, not
# completion): poll the remote size until it matches before anything
# depends on the file (SKILL §2).
wait_for_upload() {
    local local_file="$1" remote_path="$2" try
    local local_size remote_size
    local_size=$(stat -c '%s' "${local_file}")
    for try in 1 2 3 4 5 6 7 8 9 10; do
        remote_size="$(firecrest stat "${remote_path}" 2>/dev/null | jq -r '.size // 0' 2>/dev/null || true)"
        [[ "${remote_size}" == "${local_size}" ]] && return 0
        sleep 5
    done
    echo "ERROR: upload did not land within 50 s: ${remote_path}" >&2
    exit 1
}

# lys requires an explicit account for (transfer-based) uploads; set
# FIRECREST_ACCOUNT to the user's default Slurm account, e.g. `chuv`.
ACCOUNT_ARGS=()
if [[ -n "${FIRECREST_ACCOUNT:-}" ]]; then
    ACCOUNT_ARGS=(--account "${FIRECREST_ACCOUNT}")
fi

echo "==> Ensuring remote working directory ${REMOTE_DIR} exists"
firecrest mkdir -p "${REMOTE_DIR}"

echo "==> Uploading test scripts to ${REMOTE_DIR}"
# Fill the EDF template (W1 SCRATCH fix) with this user's scratch path
# and upload it under a NEW name; the submit script renames it into
# place at job start (same-name uploads overwrite changed content —
# probe 2026-12-10 — the dance stays as the validated pattern).
USER_SCRATCH="${REMOTE_SCRATCH}/${REMOTE_USER}"
sed "s|__USER_SCRATCH__|${USER_SCRATCH}|g" \
    "${SCRIPT_DIR}/reframe-fix.toml" > "${SCRIPT_DIR}/reframe-fix.new.toml"
firecrest upload ${ACCOUNT_ARGS[@]+"${ACCOUNT_ARGS[@]}"} "${SCRIPT_DIR}/reframe-fix.new.toml" "${REMOTE_DIR}" reframe-fix.new.toml
wait_for_upload "${SCRIPT_DIR}/reframe-fix.new.toml" "${REMOTE_DIR}/reframe-fix.new.toml"
firecrest upload ${ACCOUNT_ARGS[@]+"${ACCOUNT_ARGS[@]}"} "${SCRIPT_DIR}/submit-reframe-lys-firecrest.sh" "${REMOTE_DIR}" submit-reframe-lys-firecrest.sh
wait_for_upload "${SCRIPT_DIR}/submit-reframe-lys-firecrest.sh" "${REMOTE_DIR}/submit-reframe-lys-firecrest.sh"

echo "==> Making remote test script executable"
firecrest chmod "${REMOTE_DIR}/submit-reframe-lys-firecrest.sh" 755

echo "==> Submitting remote test job"
SUBMIT_OUT="$(firecrest submit --working-dir "${REMOTE_DIR}" "remote://${REMOTE_DIR}/submit-reframe-lys-firecrest.sh" || true)"
echo "${SUBMIT_OUT}"

JOBID=$(echo "${SUBMIT_OUT}" | jq -r '.jobId')
if [[ -z "${JOBID}" || "${JOBID}" == "null" ]]; then
    echo "ERROR: failed to extract job ID from submit response" >&2
    exit 1
fi

echo "==> Waiting for test job ${JOBID}"
firecrest wait-for-job "${JOBID}"

echo "==> Downloading test output"
firecrest download "${REMOTE_DIR}/slurm-${JOBID}.out" "${SCRIPT_DIR}/slurm-${JOBID}.out"
echo "Test log saved to: ${SCRIPT_DIR}/slurm-${JOBID}.out"

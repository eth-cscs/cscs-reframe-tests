---
name: reframe-lys
description: >
  Use when developing, reviewing, or running ReFrame tests on the lys
  vcluster (CHUV TRE): FirecREST-driven execution without SSH access,
  container hook-stack notes (workaround fixed server-side 2026-12-07,
  kept as fallback), node-budget constraints, topology seeding, and the
  container-only (no uenv) test scope.
---

# reframe-lys — Working with ReFrame on the lys vcluster

This skill captures the lys-specific knowledge: how to reach the system
(**FirecREST only, no SSH**), why every container start needs a workaround,
the node budget, and the validated results.  For general ReFrame on Alps
systems, see [`skills/reframe-alps/SKILL.md`](../reframe-alps/SKILL.md).

---

## 1.  What lys is

- CHUV **Trusted Research Environment** vcluster, instantiated from the
  clariden configuration.  **Container-only: no uenvs.**  The Container
  Engine is the primary vehicle; all uenv-dependent checks are out of
  scope (see §6).
- **5 nodes, 3 usable** — plan every test around this budget:

  | Node | Switch group | Note |
  |------|--------------|------|
  | nid001806 | (xfer) | `xfer` partition only, no GPU |
  | nid005508 / nid005509 | group18 | usable |
  | nid007670 | group37 | usable |
  | nid007671 | group37 | permanently `IDLE,RESERVED,MAINTENANCE` (`lys-image-update` reservation) |

  **Consequence (2026-12-10, node-budget policy):** the standard driver
  occupies ONE full node (R1), so check jobs get **at most 2 nodes**.
  Regular testing is limited to **2-node checks** — this covers the whole
  validated suite. **3-node checks are on-demand only** and cannot run
  under the standard driver (the driver's full-node allocation holds the
  node a 3-node check needs → PENDING(Resources) forever; jobs
  151495/151496, cancelled after 40 min). On-demand 3-node runs must
  bypass the driver (submit the check job directly / run reframe outside
  an allocation) and monopolize the cluster (~15–30 min) around a ~10 min
  computation. `PyTorchDdpCeNv %num_nodes=1` (~5 min) is the regular
  training-throughput signal.

- No login partition in `config/systems/lys.py`; features are
  `['ce', 'gpu', 'nvgpu', 'remote', 'scontrol', 'uenv', 'hugepages_slurm']`
  — `uenv`/`remote` are clariden leftovers, nothing in the lys scope uses
  them.  4 × GH200 (`sm_90`) per node; 4 HSN NICs (`hsn0–3`) + `nmn0`.
- Storage is **`/vast` only** (NFS, ~1.7 PB): `$SCRATCH=/vast/scratch/<user>`.
  There is **no** `/store`, `/project`, `/capstor`, `/iopsstor`, `/ritom`.
- Outbound network (DNS/HTTPS) is **open** from compute nodes; JFrog and
  nvcr.io image pulls both work.

## 2.  Access model — FirecREST, no SSH

Everything runs through the FirecREST CLI (`FIRECREST_SYSTEM=lys`) from
another machine; there is no lys login.  CLI 3.7.x quirks:

- `firecrest id` **fails** (server returns `groups` as a list; CLI expects
  `group`) — export `FIRECREST_REMOTE_USER` instead.
- Transfers (>1 MB uploads **and** downloads) require
  `--account <account>` (the user's default Slurm account).
- **Transfers are asynchronous**: `firecrest upload` returns on
  *submission*, not completion.  Before submitting a job that reads an
  uploaded file, poll `firecrest stat <path> | jq .size` until it equals
  the local size.
- There is no job-listing command — use `firecrest get-nodes`
  (`allocCpus` per node) as a busy-state proxy.
- Batch jobs write `<working-dir>/slurm-<JOBID>.out`; fetch with
  `firecrest download --account ... <path> <local>`.
  `firecrest wait-for-job <id>` blocks until completion.

## 3.  Container hook-stack workaround (FIXED server-side 2026-12-07; kept as fallback)

> **Update 2026-12-07:** the hook stack was fixed on lys — containers start
> cleanly with **no** OCI annotations (verified single- and two-node).
> Keep the exports below only as a fallback / for bisecting; do not set
> them by default (`cxi.enabled=false` also disables the aws-ofi-nccl
> injection you want for NCCL).

The lys host enroot hook stack (`CSCS_2026_05_1`, installed 2026-10-02) is
templated for Alps and breaks container starts:

| Hook | Failure on lys |
|------|----------------|
| `10-netstack.sh` | mounts a netstack artifact from `/capstor` — not mounted on lys |
| `89-libfabric-cxi.sh` | mounts `/opt/cray/libfabric/host/lib64/libfabric.so.1` (Alps layout); **hard-fails** the container on lys (verified by probe job 150940) |

Every container start on lys therefore needs:

```bash
export OCI_ANNOTATION_com__hooks__netstack__source=host
export OCI_ANNOTATION_com__hooks__cxi__enabled=false
```

(set as job-environment exports or EDF `[annotations.com.hooks]` — both
reach the hooks; with *only* `netstack.source=host` the container still
dies in hook 89).

**MPI containers** additionally need the host libfabric stack (OFI 1.29.1
with the `cxi` provider) mounted where the container loader searches —
during the 2026-11-27 → 12-07 breakage this was productized in a fallback
mixin (`checks/mixins/lys_host_stack.py`, no-op on every other system);
**the mixin and its CE-check wiring were removed from the tree on
2026-12-10** (restore from the branch history if the hook stack breaks
again). The mechanism, for reference:

- mount `/opt/cray/libfabric/2.3.1/lib64/libfabric.so.1` over
  `/lib/libfabric.so.1` **and** `/usr/lib/libfabric.so.1`, plus its ~28
  host deps into `/usr/lib/`
- **two traps**: `/usr/lib64` is not in the Ubuntu container's loader path,
  and `LD_LIBRARY_PATH` set in the job env is overridden by the image env
  (pyxis/enroot) — so loader-visible *mount targets* are the only thing
  that works
- `/dev/cxi*` is exposed by enroot defaults; devices were never the issue

The clean fix is an admin-side symlink
`/opt/cray/libfabric/host/lib64 -> 2.3.1/lib64` (reported to the lys
administrators 2026-11, still open); the workaround is dropped from the
tree regardless — if the symlink lands, nothing changes, and if the hook
stack breaks again, the fallback is restored from the branch history.

## 4.  SCRATCH corruption — the EDF `[env]` fix

> **Status: LIVE BUG (reported to sysadmins 2026-12-09, jobs 151255/151257).**
> Workaround: `reframe-fix.toml` — a variant EDF with a literal `[env]`
> section. **All lys drivers must use this EDF** until the platform fix lands.

The driver EDF exports `$SCRATCH` via a token that gets mangled by the
EDF/pyxis layer: the container sees a literal `$` prefix (e.g.
`$/vast/scratch/<user>`) instead of the expanded path. Check jobs
inherit the corrupted value through the sbatch chain, and pyxis
computes an invalid `.edf_imagestore` path — cold pulls then trigger
the per-step re-pull storm (the 2026-11-27 mechanism).

**The fix:** an `[env]` section in the EDF with a *literal* value bypasses
the token-export mangling entirely:

```toml
# reframe-fix.toml — the variant EDF (do NOT overwrite the original
# reframe.toml; it is sysadmin evidence)
image = "${SCRATCH}/reframe/ce-images/reframe-release.sqsh"
mounts = [
    "${SCRATCH}/reframe:${SCRATCH}/reframe",
    "${SCRATCH}/reframe/.reframe:${HOME}/.reframe"
]
workdir = "${SCRATCH}/reframe"

[env]
SCRATCH = "${SCRATCH}"
```

This heals the whole inheritance chain (driver container → sbatch → check
containers) because check jobs inherit SCRATCH from the driver. The
imagestore path becomes valid, and cold pulls land in the proper shared
store.

**Location on lys:** `${SCRATCH}/reframe/reframe-fix.toml`
(local copy: `~/.opencode/lys-artifacts/reframe-fix.toml`).

## 5.  SLURM_CPU_BIND propagation — the driver scrub

> **Status: LIVE BUG (found 2026-12-09, jobs 151373–151375).**
> Workaround: scrub the stale binding variables in the driver script
> before reframe runs. **Every lys driver must include this scrub.**

The driver job (no `--cpus-per-task` in its sbatch) gets **all 288 CPUs**
on nid005508 allocated; its srun sets `SLURM_CPU_BIND=Quiet,mask_cpu:
0xFFF…` (a full-node mask). Reframe inherits this inside the container,
and sbatch propagates it to the check jobs — where the stale mask
collides with the check's own (smaller) allocation:

- Check job has 120 CPUs/node (4 tasks × 30)
- Inherited mask says 288 CPUs (the driver's node)
- srun tries to bind to the stale mask → "CPU binding outside of job
  step allocation" → "Unable to satisfy cpu bind request" → task launch
  failure

**The fix:** unset the stale binding variables before reframe runs:

```bash
srun --environment="${SCRATCH}/reframe/reframe-fix.toml" \
    bash -c 'unset SLURM_CPU_BIND SLURM_CPU_BIND_LIST SLURM_CPU_BIND_TYPE \
             SLURM_DISTRIBUTION SLURM_JOB_CPUS_PER_NODE SLURM_JOB_GPUS \
             SLURM_CPUS_ON_NODE SLURM_JOB_NUM_NODES; \
             exec reframe -C "$CRT"/config/cscs.py …' \
    || echo "!!! FAILED"
```

**Evidence chain (2026-12-09):**
- Job 151373: dumped the container's SLURM_* env — the full mask is
  inherited from the driver's srun.
- Job 151374: submitted a test job FROM the container — it failed with
  the identical binding error, proving the propagation.
- Job 151375: driver with the scrub → **SphExa_CE PASSED** (15.89 s).

**General lesson:** any environment variable set in the driver's job
propagates through the sbatch chain into the check jobs. SCRATCH and
SLURM_CPU_BIND are two confirmed instances. Others may be lurking —
watch for stale driver state leaking into check jobs. The
platform-level fix belongs to the admins (filter binding vars at
sbatch, or provide a clean env).

## 6.  Running tests (FirecREST-driven driver)

ReFrame runs **inside the reframe container** on a compute node; the checks
submit their own jobs natively.  Driver skeleton (validated, with the full
workaround stack):

```bash
#!/bin/bash
#SBATCH --job-name=lys-<batch>
#SBATCH --time=02:00:00
#SBATCH --nodes=1
#SBATCH --nodelist=nid005508   # operational rule R1: never occupy a pair node

CRT=${SCRATCH}/reframe/crt
export CRT

# --- WORKAROUND STACK (W1 + W2 + W3; see §4–§5 above) ---
srun --environment="${SCRATCH}/reframe/reframe-fix.toml" \
    bash -c 'unset SLURM_CPU_BIND SLURM_CPU_BIND_LIST SLURM_CPU_BIND_TYPE \
             SLURM_DISTRIBUTION SLURM_JOB_CPUS_PER_NODE SLURM_JOB_GPUS \
             SLURM_CPUS_ON_NODE SLURM_JOB_NUM_NODES; \
             exec reframe -C "$CRT"/config/cscs.py \
                 -c "$CRT"/checks/<path>.py \
                 -p builtin --system lys -r \
                 -n <CheckName>' \
    || echo "!!! <CheckName> FAILED (rc=$?)"
```

Pitfalls:

- **Absolute `-C`/`-c` paths are required**: the reframe EDF pins
  `workdir = ${SCRATCH}/reframe`, so a shell-level `cd ${CRT}` has no
  effect on where reframe runs inside the container.
- Repo transfer: `git archive --format=tar.gz --prefix=crt/ HEAD`
  (plain `git archive` to a `.tar.gz` name produces an uncompressed tar —
  job 150943 died on this), upload with `--account`, **poll the remote
  size** (async transfer), then submit.
- **Topology seeding (one-time)**: ReFrame's auto-detection submits a
  *native* `uv run reframe` job which fails on lys (compute nodes have no
  `uv`).  Seed once instead — run
  `reframe --detect-host-topology=${SCRATCH}/reframe/.reframe/topology/lys-normal/processor.json`
  *inside the reframe container* (validated as job 150956).  Without it,
  checks that query devices/processors (node-burn, …) skip with
  `no topology information found for partition 'lys:normal'`.
- **Node placement**: for 2-node cross-switch tests pin the driver to
  group18 (`#SBATCH --nodelist=nid[005508-005509]`) so group37's single
  usable node stays free; node states flap for minutes after any job ends
  (including FirecREST's own transfer jobs), so IDLE-only node filters are
  unreliable at this scale — `OMB_MBW_MR_FullTopology` uses a
  lys-specific schedulable-node selection (exclude
  MAINTENANCE/RESERVED/DRAIN + the driver node) and lets Slurm queue.
- **Image warming for multi-node CE checks**: reframe-submitted check jobs
  lack `$SCRATCH`, so pyxis skips the shared imagestore
  (`error creating $SCRATCH/.edf_imagestore: No such file or directory`)
  and every node cold-pulls multi-GB images at step-launch time; on
  multi-node steps the srun launch handshake then times out with
  `Communication connection failure` (job 150975, NCCL batch).  Warm the
  images natively on the target nodes first
  (`srun --container-image=<ref>` inside a driver job) — single-node
  checks tolerate cold pulls, multi-node ones do not.  A killed
  multi-node cold-pull can wedge the non-driver slurmds persistently
  (probe job 150982: 20 attempts over 24 min, no self-recovery; needed
  admin attention).

  **Warm-up recipe** (inside a driver job, before a multi-node batch;
  one `srun --container-image` per image touches every node in the
  allocation):

  ```bash
  for IMG in \
      jfrog.svc.cscs.ch/ghcr/sarus-suite/containerfiles-ci/nccl-tests:2.17.9-ompi5.0.9-ofi1.22-cuda12.8.1 \
      nvcr.io#nvidia/pytorch:25.06-py3 \
      nvcr.io#nvidia/pytorch:26.05-py3; do
      srun --container-image="$IMG" bash -c "echo warmed on \$(hostname -s)"
  done
  ```
- `#SBATCH --account` must not be hardcoded in test job scripts
  (`csstaff` is invalid; sbatch falls back to the user's default).

## 7.  Validated results (evidence)

| Check | Result | Job |
|-------|--------|-----|
| `OMB_MBW_MR_FullTopology` (2 nodes cross-group, host libfabric mounts) | **23441 MB/s agg** / 5588 msg/s — matches daint N=2 baseline (23215 MB/s) | 150921 |
| same check without libfabric mounts (TCP fallback) | 1838 MB/s agg — proves the mounts are what brings CXI | 150913 |
| `RunJobCE`, `RunNVGPUJobCE` (NGC image), `CUDA_MPS_CE`, `SSH_CE` | all OK | 150947 |
| `SlurmGPUGresTest` (smoke test) | OK | 150924 |
| Host-level checks (native + reframe container) | 7/7 | 150881 |
| nvcr.io registry pull from compute node | works (anonymous auth) | 150941 |
| `OMB_MPICH_CE` (2 nodes) | 21370 MB/s — PASS | 151502 |
| `NCCLTestsCE %all_reduce` (2 nodes) | 136.19 GB/s — PASS | 151502 |
| `NCCLTestsCE %sendrecv` (2 nodes) | 23.63 GB/s — PASS | 151502 |
| `PyTorchNCCLAllReduce %num_nodes=2` | 140.75 GB/s — first 2-node allreduce on lys | 151502 |
| `NCCLTestsCE %sendrecv` re-validation (3 runs) | 23.57 / 23.60 / 23.60 GB/s — all PASS, adjustment dropped | 151539 |

First image pull per account is slow (~20–30 min for ~9.6 GB OMB image);
cached in `${SCRATCH}/.edf_imagestore` afterwards.

## 8.  Test scope (container-only)

Already eligible without changes (43 checks concretize on `lys:normal`,
maintenance+production): the CE family, node-burn CE, Slurm checks,
GSSR, I/O and most integration checks.

Excluded by policy/verification:

- **uenv-only** (all of prgenv dual-mode): `HelloWorldTest*`, `MpiInitTest`,
  `MPIIntranodePinned`, `HDF5Test`, `MemoryOverconsumptionCheck*`,
  ParaView (`valid_systems=['+uenv']`)
- **node budget** (> 3 usable nodes): `PyTorchDdpCeNvlarge %num_nodes=8`,
  `OMB_MBW_MR_PerSwitch` (4 nodes per switch group — self-skips on lys).
  `PyTorchNCCLAllReduce` is **validated at `%num_nodes=2`** (job 151502,
  140.75 GB/s) — the lys guard skips only `num_nodes > 3`.
- **known-failing upstream on GH200** (PR #670):
  `CPUNodeBurnGemmCE`/`CPUNodeBurnStreamCE` — the burn matrix/references
  are not calibrated for the 4-Grace-module GH200 CPU configuration
  (pre-existing failure on starlex too); the CUDA variants pass on lys
  (jobs 150958, 150960) and are the meaningful node-burn checks there
- **storage**: ritom/capstor/iopsstor tests need `/vast` rewrites
- `InvalidAccount` needs the `remote` feature dropped from `lys:normal`
  (it is `local=True`, `-remote`)

NCCL-over-CXI inside containers is **validated** on the 2-node pair
(NCCLTestsCE all_reduce 136.19 GB/s, sendrecv 23.63 GB/s — job 151502);
the host libfabric mounts carry the plugin path.

## 9.  Key files

| File | Purpose |
|------|---------|
| `config/systems/lys.py` | system config (single `normal` partition) |
| `checks/mixins/lys_host_stack.py` | `LysHostStackMixin` — hook workaround (fallback since 12-07 fix) + temporary healthy-node pin |
| `containers/reframe/README.md` | workflow docs incl. the "lys container notes" section |
| `$SCRATCH/reframe/reframe.toml` (on lys) | the reframe driver container EDF |

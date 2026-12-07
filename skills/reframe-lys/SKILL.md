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
>
> Known issue (transient, ops): nid005508's node-to-node overlay has been
> dead bilaterally since 2026-11-27 — multi-node jobs must not have 5508
> as batch host until it is repaired (a temporary nodelist pin for 2-node
> checks lives on the working branch, not upstream).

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
this is productized in `checks/mixins/lys_host_stack.py`
(`LysHostStackMixin`, no-op on every other system):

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
administrators 2026-11); once in place, the mixin's mounts and the exports
can be dropped.

## 4.  Running tests (FirecREST-driven driver)

ReFrame runs **inside the reframe container** on a compute node; the checks
submit their own jobs natively.  Driver skeleton (validated):

```bash
#!/bin/bash
#SBATCH --job-name=lys-<batch>
#SBATCH --time=02:00:00
#SBATCH --nodes=1
#SBATCH --nodelist=nid[005508-005509]   # pin to group18 for cross-group 2-node tests

export OCI_ANNOTATION_com__hooks__netstack__source=host
export OCI_ANNOTATION_com__hooks__cxi__enabled=false    # reframe container itself needs these

CRT=${SCRATCH}/reframe/crt
srun --environment="${SCRATCH}/reframe/reframe.toml" \
    reframe -C "${CRT}/config/cscs.py" \
    -c "${CRT}/checks/<...>.py" \
    --system lys:normal -n '<PATTERN>' -r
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
- `#SBATCH --account` must not be hardcoded in test job scripts
  (`csstaff` is invalid; sbatch falls back to the user's default).

## 5.  Validated results (evidence)

| Check | Result | Job |
|-------|--------|-----|
| `OMB_MBW_MR_FullTopology` (2 nodes cross-group, host libfabric mounts) | **23441 MB/s agg** / 5588 msg/s — matches daint N=2 baseline (23215 MB/s) | 150921 |
| same check without libfabric mounts (TCP fallback) | 1838 MB/s agg — proves the mounts are what brings CXI | 150913 |
| `RunJobCE`, `RunNVGPUJobCE` (NGC image), `CUDA_MPS_CE`, `SSH_CE` | all OK | 150947 |
| `SlurmGPUGresTest` (smoke test) | OK | 150924 |
| Host-level checks (native + reframe container) | 7/7 | 150881 |
| nvcr.io registry pull from compute node | works (anonymous auth) | 150941 |

First image pull per account is slow (~20–30 min for ~9.6 GB OMB image);
cached in `${SCRATCH}/.edf_imagestore` afterwards.

## 6.  Test scope (container-only)

Already eligible without changes (43 checks concretize on `lys:normal`,
maintenance+production): the CE family, node-burn CE, Slurm checks,
GSSR, I/O and most integration checks.

Excluded by policy/verification:

- **uenv-only** (all of prgenv dual-mode): `HelloWorldTest*`, `MpiInitTest`,
  `MPIIntranodePinned`, `HDF5Test`, `MemoryOverconsumptionCheck*`,
  ParaView (`valid_systems=['+uenv']`)
- **node budget** (> 3 usable nodes): `PyTorchDdpCeNvlarge %num_nodes=8`,
  `PyTorchNCCLAllReduce` (8 nodes), `PyTorchMegatronLM_CE` (≥ 16 nodes),
  `OMB_MBW_MR_PerSwitch` (4 nodes per switch group — self-skips on lys)
- **known-failing upstream on GH200** (PR #670):
  `CPUNodeBurnGemmCE`/`CPUNodeBurnStreamCE` — the burn matrix/references
  are not calibrated for the 4-Grace-module GH200 CPU configuration
  (pre-existing failure on starlex too); the CUDA variants pass on lys
  (jobs 150958, 150960) and are the meaningful node-burn checks there
- **storage**: ritom/capstor/iopsstor tests need `/vast` rewrites
- `InvalidAccount` needs the `remote` feature dropped from `lys:normal`
  (it is `local=True`, `-remote`)

Open risks: NCCL-over-CXI inside containers on lys (hook
`90-aws-ofi-nccl.sh` injection path untested — the CE images carry the
plugin, but the CXI path relies on the host libfabric mounts).

## 7.  Key files

| File | Purpose |
|------|---------|
| `config/systems/lys.py` | system config (single `normal` partition) |
| `checks/mixins/lys_host_stack.py` | `LysHostStackMixin` — hook workaround as opt-in fallback (since the 12-07 server-side fix) |
| `containers/reframe/probes-lys/` | Phase-0 probe scripts (hook behaviour, storage, egress, pm_counters, DCGM, netifaces) |
| `containers/reframe/README.md` | workflow docs incl. the "lys container notes" section |
| `$SCRATCH/reframe/reframe.toml` (on lys) | the reframe driver container EDF |

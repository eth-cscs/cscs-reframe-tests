---
name: reframe-lys
description: >
  Use when developing, reviewing, or running ReFrame tests on the lys
  vcluster (CHUV TRE): running the suite through the FirecREST (f7t)
  firecrest-slurm scheduler from an off-system client, the single-command
  async workflow, node-budget and topology facts, container-only (no
  uenv) test scope, and the validated CE check references.
---

# reframe-lys — Working with ReFrame on the lys vcluster

## 1.  What lys is

- CHUV **Trusted Research Environment** vcluster, instantiated from the
  clariden configuration.  **Container-only: no uenvs.**  The Container
  Engine is the primary vehicle; all uenv-dependent checks are out of
  scope (see §5).
- **5 nodes, 3 usable** — plan every test around this budget:

  | Node | Switch group | Note |
  |------|--------------|------|
  | nid001806 | (xfer) | `xfer` partition only, no GPU |
  | nid005508 / nid005509 | group18 | usable |
  | nid007670 | group37 | usable |
  | nid007671 | group37 | permanently `IDLE,RESERVED,MAINTENANCE` (`lys-image-update` reservation) |

  All 3 usable nodes are available to check jobs (nothing is reserved
  for an orchestrator).  With 3 free nodes, 1-node checks run up to
  3-way concurrent and 2-node jobs coexist with them — no serialization
  policy is needed (validated 2026-12-12: the full CE suite, 17 test
  cases, ran in ONE async reframe invocation with no deadlocks and no
  block-cancels).

- Features are `['ce', 'gpu', 'nvgpu', 'remote']` in the
  firecrest-slurm config (the `remote` feature is load-bearing:
  `SlurmGPUGresTest` inherits `+remote`).  `scontrol` and
  `hugepages_slurm` remain in the native `config/systems/lys.py` for
  the upcoming system/slurm scope.  4 × GH200 (`sm_90`) per node;
  4 HSN NICs (`hsn0–3`) + `nmn0`.
- Storage is **`/vast` only** (NFS, ~1.7 PB): `$SCRATCH=/vast/scratch/<user>`.
  There is **no** `/store`, `/project`, `/capstor`, `/iopsstor`, `/ritom`.
- Outbound network (DNS/HTTPS) is **open** from compute nodes; JFrog and
  nvcr.io image pulls both work.  First registry pull per image is slow
  (~20–30 min for a multi-GB image); the enroot imagestore caches it
  afterwards.

## 2.  Running the suite — the f7t (FirecREST) orchestrator

ReFrame runs **client-side** with the `firecrest-slurm` scheduler: per
test it compresses+uploads the stage dir, submits, polls, and pulls the
logs back.  No driver container, no SSH, no image build for reframe
itself.

### Environment (client host, e.g. starlex)

```bash
# A python venv with reframe >= 4.11 + pyfirecrest v2
# Upstream configuration switch (config/cscs.py selects systems-firecrest/)
export CSCS_RFM_FIRECREST=1
export FIRECREST_CLIENT_ID=...
export FIRECREST_CLIENT_SECRET=...
export AUTH_TOKEN_URL=...
export FIRECREST_URL=...
export FIRECREST_SYSTEM=lys
# Base dir on lys for the per-test stage dirs
export FIRECREST_BASEDIR=/vast/scratch/<user>/rfm-fc
# lys rejects transfer jobs without an explicit Slurm account
export CSCS_RFM_FIRECREST_ACCOUNT=chuv
# Optional: pull only rfm_job.out/err + perf files back; stage dirs
# stay on lys (keeps multi-GB fixture images off the wire)
export CSCS_RFM_FIRECREST_LOGS_ONLY_PULL=1
```

### The single command

```bash
reframe -C ${CRT}/config/cscs.py -c ${CRT}/checks --system lys:normal -r \
    -n 'RunJobCE|RunNVGPUJobCE|CUDA_MPS_CE|SSH_CE|CudaNodeBurnGemmCE|CudaNodeBurnStreamCE|TorchHammerCEMultiGPU|PyTorchDdpCeNv(?!large)|SphExa_CE|PyFR_CE|OMB_MPICH_CE(?!_Host)|OMB_OMPI_CE(?!_Host)|NCCLTestsCE(?!Host)|PyTorchNCCLAllReduce' \
    -S 'PyTorchDdpCeNv.num_nodes=1' -S 'PyTorchNCCLAllReduce.num_nodes=2'
```

- The `-S` overrides are essential: `PyTorchDdpCeNv` declares
  `num_nodes = parameter([3, 8])` (its 8-node default can never be
  scheduled on lys; `(?!large)` excludes the 3-node variant), and
  `PyTorchNCCLAllReduce` defaults to 8 nodes.
- The lookaheads exclude the `_Host` variants (P3-skipped on lys; see
  §4) and the 3-node DDP variant.
- **Off-system uid**: `CUDA_MPS_CE` and `SSH_CE` pgrep for a
  hook-started daemon owned by the job user.  The scheduler resolves it
  automatically (f7t `userinfo` → `CSCS_RFM_FIRECREST_REMOTE_UID`); on a
  native run it falls back to the client uid.  An explicit
  `-S <Check>.job_uid=N` always wins if the automatic resolution is
  wrong.

### Scheduler behavior worth knowing

- **Remote stage dirs are never purged on success** — `FIRECREST_BASEDIR`
  accumulates one stage dir per test case.  Clean it periodically
  (`rm -rf <basedir>/lys/...` through the f7t API); failed checks'
  dirs are the ones worth keeping for post-mortem.
- **Transient container-start failure**: pyxis may fail with
  `container start error: Interrupted system call` on a node pair that
  was just released by a previous job.  Retrying the failed cases
  serially is the validated remedy — a retry is authoritative, a
  failure in both attempts is real.
- **`--nodes=N` must accompany `--nodelist`** in any manual job shape —
  without it tasks pack onto one node
  (`Requested node configuration is not available`).
- Node states flap for minutes after a job ends (including f7t's own
  transfer jobs); IDLE-only node filters are unreliable at this scale.
- **Always run fixture-bearing suites with `LOGS_ONLY_PULL=1`** — the f7t
  server-side `compress` command has an execution timeout and returns 504
  on multi-GB stage dirs (e.g. the NGC hpc-benchmarks image a fixture
  imports), which aborts the reframe run.
- **Suite wall time**: the full 17-case selection completes in **~12 min**
  in a single async invocation (image pulls warm); the previous driver
  approach needed two serialized invocations (~30 min plus image warm-up)
  and reserved a 2-hour batch walltime for the driver itself.

## 3.  Access model — FirecREST CLI, no SSH

Everything runs through the FirecREST CLI (`FIRECREST_SYSTEM=lys`) from
another machine; there is no lys login.  CLI 3.7.x quirks:

- `firecrest id` **fails** (server returns `groups` as a list; CLI expects
  `group`) — export `FIRECREST_REMOTE_USER` instead.
- Transfers (>1 MB uploads **and** downloads) require
  `--account <account>` — and the identity's **S3 staging bucket must be
  provisioned**; a user without one fails with `CreateBucket: not
  authorized` on anything above the 1 MiB direct-upload threshold.
- **Transfers are asynchronous**: `firecrest upload` returns on
  *submission*, not completion.  Before submitting a job that reads an
  uploaded file, poll `firecrest stat <path> | jq .size` until it equals
  the local size.
- Same-name uploads: changed content **overwrites** (probed 2026-12-10).
- There is no job-listing command — use `firecrest get-nodes`
  (`allocCpus` per node) as a busy-state proxy.
- Batch jobs write `<working-dir>/slurm-<JOBID>.out`; fetch with
  `firecrest download --account ... <path> <local>`.

## 4.  Container hook stack (fixed server-side; one item open)

The lys host enroot hook stack was **fixed server-side on 2026-12-07**:
containers start cleanly with no OCI annotations (verified single- and
two-node).  If hooks break again, the fallback history lives on the
`lys/pr-1612` branch.

**Still open:** the admin-side symlink
`/opt/cray/libfabric/host/lib64 -> 2.3.1/lib64` (Alps-path expectation
of `89-libfabric-cxi.sh`).  Until it lands, **`NCCLTestsCEHost` fails**
(the hook hard-fails the container); the non-Host NCCL CE checks are
the lys signal for NCCL fabric coverage.

## 5.  Test scope (container-only)

Eligible without changes: the CE family, node-burn CE, Slurm checks,
GSSR, I/O and most integration checks.  Excluded by policy/verification:

- **uenv-only** (all of prgenv dual-mode): `HelloWorldTest*`, `MpiInitTest`,
  `MPIIntranodePinned`, `HDF5Test`, `MemoryOverconsumptionCheck*`,
  ParaView (`valid_systems=['+uenv']`)
- **node budget** (> 3 usable nodes): `PyTorchDdpCeNvlarge %num_nodes=8`,
  the whole `omb_mbw_mr.py` family (`PerSwitch`, `FullTopology`) — it
  runs only on the large vclusters; the lys exception was dropped
  2026-12-10.
- **known-failing upstream on GH200** (PR #670):
  `CPUNodeBurnGemmCE`/`CPUNodeBurnStreamCE` — the burn matrix/references
  are not calibrated for the 4-Grace-module GH200 CPU configuration;
  the CUDA variants pass and are the meaningful node-burn checks on lys.
- **storage**: ritom/capstor/iopsstor tests need `/vast` rewrites
- `InvalidAccount` needs the `remote` feature dropped from `lys:normal`
  (it is `local=True`, `-remote`)

## 6.  Validated results (f7t orchestrator, 2026-12-12)

Final suite run (2026-12-12), single async invocation, 17/17 test
cases PASS, no `-S job_uid` overrides (the scheduler auto-injects the
remote uid; numbers below are from this final run — earlier eval runs
differed slightly):

| Check | Nodes | Result |
|-------|-------|--------|
| `RunJobCE` (+dockerhub fixture) | 1 | PASS (30 MB import round-trip) |
| `RunNVGPUJobCE` (+NGC hpc-benchmarks fixture) | 1 | PASS, 3718394 MB/s (ref 3705000) |
| `CUDA_MPS_CE` | 1 | PASS |
| `SSH_CE` | 1 | PASS |
| `CudaNodeBurnGemmCE` | 1 | 43410 GFlops (ref 42700) |
| `CudaNodeBurnStreamCE` | 1 | 3731.8 GB/s (ref 3700) |
| `PyTorchDdpCeNv %num_nodes=1` | 1 | 6294 samples/s (ref 3920) |
| `TorchHammerCEMultiGPU` | 1 | 761172 GFLOP/s |
| `OMB_MPICH_CE` | 2 | 21529 MB/s (ref 24000, -15% floor) |
| `OMB_OMPI_CE` | 2 | 21893 MB/s (ref 24000, -15% floor) |
| `NCCLTestsCE %all_reduce` | 2 | 152.4 GB/s (ref 150 +-10%) |
| `NCCLTestsCE %sendrecv` | 2 | 23.05 GB/s (ref 24 +-5%) |
| `PyTorchNCCLAllReduce %num_nodes=2` | 2 | 160.78 GB/s |
| `PyFR_CE` | 2 | 20.0 s (lys reference) |
| `SphExa_CE` | 2 | 7.03 s elapsed (no perf ref for elapsed; sec_per_step 0.70 vs ref 1.7), 15.70 s in the earlier run |

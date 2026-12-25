# AGENTS.md — cscs-reframe-tests

The agent-facing knowledge for this repository lives in two skills:

- [`skills/reframe-alps/SKILL.md`](skills/reframe-alps/SKILL.md): a
  cheat-sheet of environment setup, Alps-specific gotchas, and the
  conventions shared across the GH200 vclusters (**daint**,
  **starlex**, **clariden**, **santis**) and the MI300/MI200 system
  **beverin**.  It is *not* a general ReFrame tutorial.
- [`skills/reframe-lys/SKILL.md`](skills/reframe-lys/SKILL.md): the
  **lys** vcluster (CHUV TRE) — running the suite through the
  FirecREST (f7t) `firecrest-slurm` scheduler from an off-system
  client, the single-command async workflow, node-budget and
  topology facts, and the container-only (no uenv) test scope.

- **AI agents** — before writing, reviewing or running ReFrame tests,
  read the skill for the target system:
  [`skills/reframe-alps/SKILL.md`](skills/reframe-alps/SKILL.md) for
  daint, starlex, clariden, santis and beverin;
  [`skills/reframe-lys/SKILL.md`](skills/reframe-lys/SKILL.md) for lys.
  reframe-alps is the canonical cheat sheet for ReFrame on Alps; once
  published it will also be installable from
  [docs.cscs.ch/agents](https://docs.cscs.ch/agents/).
- **Human contributors** — see
  [`CONTRIBUTING.md`](CONTRIBUTING.md), [`README.md`](README.md) and
  the [CSCS uenv documentation](https://docs.cscs.ch/software/uenv/)
  for contributor conventions and the user-environment workflow.

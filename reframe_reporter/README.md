# ReFrame Test Reporter

A modular Python tool for discovering, analyzing, and reporting eligible ReFrame tests by extracting structural metadata from `reframe --describe` JSON output.

---

## 🚀 Key Features

* **Matrix Reporting**: Generates comprehensive Markdown reports for one or more target configurations, producing a cross-system test eligibility matrix (✅/❌) with summary metrics.
* **Parameter Breakdown**: Extracts internal ReFrame parameter injections (e.g., %param=val) and formats them into readable sub-bullets.
* **uenv Metadata Enrichment**: Extends ReFrame test listing by cross-checking:
  * `uenv image ls --json`
  * `reframe.yaml` from [https://github.com/eth-cscs/alps-uenv](https://github.com/eth-cscs/alps-uenv)


---

## Prerequisites

Before using the ReFrame Test Reporter, ensure the following are available:

- **Python 3.9+** — required for type hint syntax used throughout the codebase. Run the reporter with the Python that has ReFrame installed (e.g. the ReFrame virtualenv, `$VENV/bin/python`). On Python 3.6 `dataclasses` is not part of the standard library, so a plain system `python3` is not enough.
- **ReFrame** — must be installed and accessible in `PATH`. The reporter runs `reframe --describe` as a subprocess.
- **uenv CLI** — required to query the uenv image registry on Alps vClusters.
- **Access to CSCS vClusters** — needed for uenv registry queries and for running ReFrame with system configurations.

---

### 🔄 Workflow: Matrix Generation & uenv Integration

The reporter follows a multi-stage pipeline to transform raw ReFrame metadata and uenv environment information into a structured compliance matrix.

#### 1. Input Phase (Configuration)
* **CLI Arguments**: The user provides parameters such as `--matrix-mode` (defining targets) and `--uenv-recipes-dir`.
* **Command Construction**: `CommandBuilder` parses these arguments and prepares the ReFrame command structure.

#### 2. Enrichment Phase (Environment Injection)
* **uenv Integration**: Before execution, the `Orchestrator` injects uenv paths into the subprocess environment:
    * `CSCS_RFM_UENV_RECIPES_DIR` $\leftarrow$ `--uenv-recipes-dir` (ingests `reframe.yaml` data from the uenv recipes directory)
* This ensures that ReFrame's `--describe` output is contextually aware of the available software recipes.

#### 3. Execution & Extraction Phase (ReFrame)
* **Subprocess Execution**: The `Executor` runs `reframe --describe` for each target in the matrix.
* **JSON Parsing**: The tool intercepts the standard output, isolates the JSON array within specific delimiters, and parses it into structured Python objects.

#### 4. Aggregation & Rendering Phase (Reporting)
* **Data Normalization**: Extracted metadata is normalized into a consistent schema.
* **Matrix Comparison**: For matrix mode, the `MatrixModeRenderer` compares the presence of tests across different targets.
* **Final Output**: A Markdown report is generated, featuring:
    * ✅/❌ eligibility checkboxes.
    * Parameter breakdowns (e.g., `%compiler=gcc`).
    * Organized test categories.

```mermaid
graph TD
    subgraph "Input Phase"
        A[CLI Arguments<br/>--matrix-mode, --uenv-*] --> O[ReportOrchestrator]
        O --> B(CommandBuilder)
        C[uenv Recipes] -.->|Injects Env Vars| B
    end

    subgraph "Execution Phase (ReFrame)"
        O --> D{Executor}
        D -->|Runs subprocess| E["reframe --describe<br/>(Target 1, Target 2, ...)"]
        E -->|Raw JSON Output| F[JSON Parser]
    end

    subgraph "Aggregation & Rendering"
        O --> R[MatrixModeRenderer]
        F -->|Parsed Data| R
        R --> I[Final Markdown Report<br/>with ✅/❌ Compliance]
    end
```
---

## 🛠️ Project Architecture

The core logic is structured cleanly within a decoupled, single-responsibility layout:

```text
reframe_reporter/
├── run_report.py                       # Main entry point.
├── cli.py                              # Parses CLI flags, applies defaults, and builds the configuration schema.
├── models.py                           # Structured dataclasses ensuring internal type-safety (ReFrameReporterConfig).
├── orchestrator.py                     # Coordinates execution flow between builder, executor, and renderers.
├── builder.py                          # Constructs sanitized ReFrame sub-commands and handles complex file naming logic.
├── executor.py                         # Subprocess layer featuring bracket-isolation logic to pull clean JSON from noisy logs.
├── renderers.py                        # Strategy-pattern generators translating parsed datasets into final Markdown tables.
├── utils.py                            # Reusable, robust string sanitizers and Markdown-safe formatting helpers.
├── CHANGELOG.md                        # Version history.
└── README.md                           # This file.
```

> See [CHANGELOG.md](CHANGELOG.md) for the full version history.

---

## 💻 Getting Started & Usage

Run the reporter from outside the repository checkout using the main entry script (`run_report.py`). All examples below assume the current directory is the parent of the `cscs-reframe-tests` checkout.

### 1. Matrix Mode 
Provide multiple target entries to generate an aggregated test matrix. The `--matrix-mode` flag accepts a comma-separated list of targets formatted as `label:system:mode`.

**Example with multiple targets:**
```bash
python3 cscs-reframe-tests/reframe_reporter/run_report.py \
   --matrix-mode "daint-maint:daint:maintenance,daint-prod:daint:production" \
   -C cscs-reframe-tests/config/cscs.py \
   -c cscs-reframe-tests/checks
```

> **Note on `-C` and `-c`.** The flags are forwarded to ReFrame verbatim: `-C` (`--config`) selects the ReFrame configuration file and `-c` (`--checks`) adds a check search path — it never restricts the listing. The `production` / `maintenance` modes defined in `config/cscs.py` already add the whole `checks/` tree to the search path, so passing a narrower `-c` still lists the full suite. To narrow the listing, pass ReFrame filters as extra arguments after `--` (e.g. `-- --tag=...` or `-n <pattern>`).

### 2. Matrix Tag 
Compare test coverage across different tag expressions on one or more systems. The `--matrix-tag` flag accepts a comma-separated list of targets formatted as `label:system:tag`.

```bash
python3 cscs-reframe-tests/reframe_reporter/run_report.py \
   --matrix-tag "daint-prod:daint:production,daint-maint:daint:maintenance" \
   -C cscs-reframe-tests/config/cscs.py \
   -c cscs-reframe-tests/checks
```

### 3. Metadata Ingestion with User Environments (uenv)
Perform uenv-aware test listing by letting the reporter query the uenv image registry live for each target system:

```bash
python3 cscs-reframe-tests/reframe_reporter/run_report.py \
  --matrix-mode "daint-maint:daint:maintenance,daint-prod:daint:production" \
  --uenv-recipes-dir alps-uenv/recipes \
  -C cscs-reframe-tests/config/cscs.py
```
* **Requirements** 
  * Access to a vcluster with the `uenv` CLI (registry queries run per target system)
  * uenv recipes (from [alps-uenv](https://github.com/eth-cscs/alps-uenv))

### 4. Report with Latest-Run Results (latest.json)
Add one or more `--results-root` directories to colour the HTML matrix by the outcome of the most recent ReFrame run. The same run also writes `uenv.html` next to the matrix, the uenv coverage page:

```bash
python3 cscs-reframe-tests/reframe_reporter/run_report.py \
  --matrix-mode "daint-prod:daint:production,daint-maint:daint:maintenance" \
  --uenv-recipes-dir alps-uenv/recipes \
  -C cscs-reframe-tests/config/cscs.py \
  -c cscs-reframe-tests/checks \
  --results-root /ritom/scratch/cscs/svc_reframe/reframe \
  --results-root /capstor/scratch/cscs/svc_reframe/reframe \
  --results-root /iopsstor/scratch/cscs/svc_reframe/reframe \
  -o ./coverage_reports
```
Without `--results-root` the HTML view stays in eligibility-only mode. `--results-root` applies to `--matrix-tag` runs as well; see [Latest-run result sources](#latest-run-result-sources).
---

## 📋 Command-Line Interface Reference

| Argument / Flag | Input Type | Description |
| :--- | :--- | :--- |
| `-C`, `--config`     | `path` | **Required.** Path(s) forwarded as ReFrame's `-C` (config file). Can be specified multiple times. |
| `-c`, `--checks` | `path` | **Required.** Directory forwarded as ReFrame's `-c` (check path). |
| `-R`, `--recursive`| *Flag* | Instructs the framework to search for check directories recursively. |
| `-f`, `--filename` | `str` | Custom base string for the output report (Defaults to `eligible_tests.md`). |
| `-o`, `--output_dir` | `path` | Override path for outputs (Defaults to the current working directory). |
| `--uenv-recipes-dir`| `path` | Repository containing the `reframe.yaml` files. |
| `--matrix-mode` | `str` | Comma-separated list map for system testing targets (`label:system:mode`). |
| `--matrix-tag` | `str` | Comma-separated list for tag-based coverage matrix (`label:system:tag`). Mutually exclusive with `--matrix-mode`. |
| `-v`, `--verbose` | *Flag* | Enables verbose logging output. |

---

## UENV Integration Details

The reporter enriches ReFrame test listings by integrating with the UENV (User Environment) system through two environment variables consumed by `config/utilities/uenv.py`:

| Environment Variable | Source | Purpose |
| :--- | :--- | :--- |
| `CSCS_RFM_UENV_RECIPES_DIR` | `--uenv-recipes-dir` | Path to `alps-uenv/recipes` containing `extra/reframe.yaml` metadata files. |
| `CSCS_RFM_UENV_TARGET_SYSTEMS` | Inferred from `--matrix-mode` | Comma-separated systems for per-system `uenv image find --json @<system>` queries. |

### How it works

1. **`_query_uenv_image_inventory()`** — Queries the uenv CLI for the image inventory: per target system via `uenv image find --json @<system>` when `CSCS_RFM_UENV_TARGET_SYSTEMS` is set (results merged with deduplication), otherwise a single unfiltered query (or `@$CLUSTER_NAME`).

2. **`_recipe_target_systems(recipe_root, recipe_dir_path, inventory_records)`** — Matches a recipe (by name/version/uarch) against inventory records to determine which systems it is available on.

3. **`_load_uenvs_from_recipes(recipe_dir)`** — Scans the recipes directory for `extra/reframe.yaml` files, resolves target systems via inventory records, and builds structured environment definitions for ReFrame.

When `CSCS_RFM_UENV_RECIPES_DIR` is set, the normal `CSCS_RFM_UENV`-based path is bypassed entirely and recipe-based discovery is used instead. This is intended for listing eligible tests; it does not replace setting `CSCS_RFM_UENV` when actually running uenv tests.

---

## Coverage Matrix Snapshots

Live coverage matrices for the CSCS vClusters (production and maintenance modes
across daint, eiger, santis, clariden, starlex and pilatus) are regenerated nightly by the scheduled `report-snapshots` job in the
[vcluster-validation](https://git.cscs.ch/alps/vcluster-validation) GitLab CI pipeline and published in the
[cscs-reframe-bot/reframe-snapshots](https://github.com/cscs-reframe-bot/reframe-snapshots) repository.

Each snapshot set contains:

* the full maintenance + production test coverage matrix (Markdown)
* the same matrix as a self-contained HTML page (published as `index.html`, the GitHub Pages entry point)
* a `manifest.json` recording the generator cluster, the ReFrame version, and the exact `cscs-reframe-tests` and `alps-uenv` commits the matrix was produced from

The static copies previously stored under `reframe_reporter/snapshots/` have been removed; consult the snapshots repository for up-to-date results.

### HTML coverage matrix

Every matrix run also writes a self-contained HTML view next to the Markdown report (same stem, `.html` suffix). The page embeds the matrix data as JSON and needs no server or network access: open it from disk, or publish it as-is on GitHub Pages.

* **Cluster selection** — tick individual clusters, or use a preset (HPC platform, MLP/CWP, TDS subsets, GH-cluster groups). TDS vClusters are ordinary columns (they carry `tds`/`ochami` badges and list the production cluster they validate); the `TDS / development` preset selects all of them, while `include TDS` adds only the TDS validating the currently selected production clusters — for HPC Platform that is starlex, pilatus and the OpenCHAMI clones turnen (clone of starlex) and pfaffen (clone of pilatus); starlex, being the generic GPU TDS, also shows up under the MLP and CWP presets. Clones are placed right after their original in the table so the two can be compared side by side.
* **Columns** — one group per system with `prod` / `maint` sub-columns; the mode toggle switches between both, production only, and maintenance only. `uarch` and the TDS filter sit in their own row, which keeps the preset row narrow.
* **Test details** — description, tags and maintainers per row, parameter variants in an expandable list, and a link to the test source pinned to the commit from `CSCS_RFM_SOURCE_REVISION` (when set) so the links stay valid after the branch moves on.
* **Latest-run outcomes** — the default view colours each eligible cell by the outcome of the most recent ReFrame run (`✓` pass, `✗` fail, `⚠` expected failure, `⊘` skipped, `○` eligible but no result recorded, `–` not eligible), worst outcome winning when a row has several test cases. `eligibility only` turns the colours off. The legend sits in the table footer under the per-target totals row, so both stay visible while scrolling. Results are embedded, so gaps are visible: a cluster whose nightly run is missing or stale shows `○`.
* **System metadata** — `reframe_reporter/systems_meta.py` is a small hand-maintained table seeded from [docs.cscs.ch/clusters](https://docs.cscs.ch/clusters) (platforms) and [docs.cscs.ch/alps/hardware](https://docs.cscs.ch/alps/hardware) (micro-architectures); update it when a vCluster changes.

### uenv coverage page

When the matrix runs with `--results-root`, the reporter also writes `uenv.html` next to it (linked from the matrix header, and linking back). The page answers "which of the registry images does the test suite actually exercise?":

* **Rows** are the uenv families registered on the selected vCluster (`uenv image find --json @<system>`), all of them — exercised ones first, then a separator and the families that are in the registry but that no test uses (the visible gap).
* **Columns** in the grid view are only the uenvs exercised by at least one test; tests are grouped by their `checks/<section>` folder.
* A test case is attributed to an image through ReFrame's environment name (`<name>_<version>_<tag>_<uarch>[_<view>]`, dots in the version turned into underscores), which maps one-to-one onto a registry record; the nightly `latest.json` reports carry the `environ` per test case.
* Three views: **summary** (one row per family: registry versions and newest image, the image the run used, test count, outcome breakdown per outcome), **grid** (tests as rows, exercised uenvs as columns, glyphs only) and **detail** (one row per test × uenv with the outcome written out and the failure cause from the run's `fail_reason` / `fail_phase`, e.g. `aborted due to ForceExitError (compile)`, `sanity error: ...`, `performance error: ...`; `fail_deps` / `skip` / `xfail` get a plain-text fallback when the report carries no reason).

### Latest-run result sources

The HTML matrix can show whether each eligible test passed in the last run. Results are read from the nightly `latest.json` reports under `--results-root`; nothing is queried over the network. Without a results root the page stays in eligibility-only mode and the results toggle is hidden.

| Option | Env fallback | Purpose |
| :--- | :--- | :--- |
| `--results-root DIR` (repeatable) | `CSCS_RFM_RESULTS_ROOTS` (colon-separated) | Scratch roots searched for `<root>/<system>/<prod\|maint>/latest.json` ReFrame run reports. Pass every scratch tree that holds `svc_reframe` reports — on daint that is `/ritom/scratch/cscs/svc_reframe/reframe`, `/capstor/scratch/cscs/svc_reframe/reframe` and `/iopsstor/scratch/cscs/svc_reframe/reframe`. |
| — | `CSCS_RFM_SOURCE_REVISION` | Commit SHA used for the per-test source links and the page header. |

## Generating Coverage Reports Manually

The reporter can also be run manually on any vcluster; `--describe` only lists
tests and submits no Slurm jobs.

### Single-System Report (Daint)

```bash
python3 cscs-reframe-tests/reframe_reporter/run_report.py \
--matrix-mode "daint-prod:daint:production" \
-C cscs-reframe-tests/config/cscs.py -c cscs-reframe-tests/checks \
-R --uenv-recipes-dir alps-uenv/recipes \
-o ./coverage_reports \
-f eligible_tests_matrix_mode-daint-production.md
```

### Full Multi-System Matrix

Pass all targets in a single `--matrix-mode` invocation; see the
[snapshots repository](https://github.com/cscs-reframe-bot/reframe-snapshots)
for the exact target list used by the nightly pipeline. Add `--results-root`
(repeat per scratch tree) to embed the latest-run outcomes:

```bash
python3 cscs-reframe-tests/reframe_reporter/run_report.py \
--matrix-mode "daint-prod:daint:production,daint-maint:daint:maintenance" \
-C cscs-reframe-tests/config/cscs.py -c cscs-reframe-tests/checks \
-R --uenv-recipes-dir alps-uenv/recipes \
--results-root /ritom/scratch/cscs/svc_reframe/reframe \
--results-root /capstor/scratch/cscs/svc_reframe/reframe \
--results-root /iopsstor/scratch/cscs/svc_reframe/reframe \
-o ./coverage_reports \
-f eligible_tests_matrix.md
```

## Tag-based Coverage Matrix

```bash
python3 cscs-reframe-tests/reframe_reporter/run_report.py \
  --matrix-tag "prod:daint:production,maint:daint:maintenance,node-validator:daint:vs-node-validator" \
  -C cscs-reframe-tests/config/cscs.py \
  -c cscs-reframe-tests/checks \
  -o ./coverage_reports
```

`--results-root` applies to tag-based runs too; a tag target (e.g. `node-validator:daint:vs-node-validator`) has no `latest.json` report of its own, so it shows no results.

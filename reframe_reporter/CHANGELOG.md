# Changelog

All notable changes to `reframe_reporter` are documented here.

---

## [1.5.3] - 2026-12-18

### Added
- Self-contained HTML coverage matrix written next to the Markdown report (same stem, `.html`): cluster checkboxes, platform / micro-architecture presets, per-system column groups with `prod`/`maint` sub-columns, a mode toggle (both / production only / maintenance only), per-section collapse, and a legend pinned in the table footer. The page embeds the data as JSON and makes no network requests, so it can be opened from disk or served straight from GitHub Pages.
- Latest-run outcomes in the HTML view: each eligible cell can be coloured by the outcome of the most recent ReFrame run (pass / fail / xfail / skip, worst outcome wins). The outcomes come from the per-cluster `latest.json` run reports (`--results-root`, repeatable; `CSCS_RFM_RESULTS_ROOTS` colon-separated); without a results root the page stays in eligibility-only mode. Collection never fails the run.
- `reframe_reporter/results.py`: `latest.json` reader and `fetch_results()`; a target without a report is left out rather than guessed.
- `reframe_reporter/systems_meta.py`: hand-maintained platform / uarch / tag metadata per vCluster (seeded from docs.cscs.ch) used for the presets and the TDS grouping.
- TDS clusters sit beside the production cluster they validate, with the OpenCHAMI clones (`turnen`, `pfaffen`) placed right after their original (`starlex`, `pilatus`) for side-by-side comparison. The `include TDS` shortcut adds only the TDS serving the selected platform (so HPC Platform shows `starlex`, `pilatus`, `turnen`, `pfaffen`; `starlex`, the generic GPU TDS, also follows MLP and CWP).
- Shared `reframe_reporter/matrix.py` data builder consumed by both the Markdown and HTML renderers, so the two views cannot drift.
- The reporter now keeps `tags` and `maintainers` from `reframe --describe` in its internal schema (they were dropped) and shows them in the HTML view.
- `CSCS_RFM_SOURCE_REVISION` (optional) pins the per-test source links and the page header to a commit instead of the current branch.
- The reporter now prints every file it writes: the Markdown report path, the HTML sibling (`HTML report: ...`) and the uenv coverage page when one is generated.

### Changed
- CLI long option names aligned with ReFrame's own flags: `-C/--config` (configuration file) and `-c/--checks` (check search path). The short flags are unchanged; the old long names `--checks` (for `-C`) and `--config_dir` (for `-c`) are gone.
- README: Getting Started examples all run `python3 cscs-reframe-tests/reframe_reporter/run_report.py` from outside the checkout and name the interpreter (the one with ReFrame installed, Python >= 3.9; `dataclasses` is not in the stdlib on 3.6); a new §4 shows a report with the latest-run results; a note explains that `-c` adds a ReFrame check search path and never restricts the listing.

## [1.5.2] - 2026-12-16

### Changed
- Coverage matrix snapshots are no longer stored in this repository; they are regenerated nightly by the CSCS validation pipeline and published in [cscs-reframe-bot/reframe-snapshots](https://github.com/cscs-reframe-bot/reframe-snapshots).
- Removed the stale static snapshot files under `reframe_reporter/snapshots/` (unmodified since July 2026) and rewrote the README to document the live snapshots, including the provenance recorded in their `manifest.json`.

### Removed
- The pre-generated uenv image inventory option (`--uenv-image-inventory`, the `CSCS_RFM_UENV_IMAGE_INVENTORY` environment variable, and the standalone `generate_uenv_image_inventory.py` script). The reporter now always queries the uenv registry live via `uenv image find --json @<system>` per target system; an A/B comparison on daint (2026-12-16) produced byte-identical matrices apart from the generation timestamp. `config/utilities/uenv.py` correspondingly dropped its inventory-file branch. The snapshot baselines test (`tests/test_snapshot.py`) was removed with the baselines it compared against.
- Note for anyone still exporting `CSCS_RFM_UENV_IMAGE_INVENTORY`: the variable is now **ignored** — the reporter queries the uenv CLI live regardless, so off-cluster use requires access to a vcluster with the `uenv` CLI.

### Added
- Unit tests for `_query_uenv_image_inventory()` (`config/utilities/test_uenv_inventory.py`): per-system query merge with deduplication, the fallback query without target systems, and the error paths (CLI failure, invalid JSON, missing `records`). The uenv CLI failure now raises an actionable `ConfigError` naming the CLI instead of an opaque JSON-parse error.

---

## [1.5.1] - 2026-07-07

### Fixed
- Aligned reporter-injected uenv environment variables with `config/utilities/uenv.py`:
  - `RFM_UENV_RECIPES_DIR` → `CSCS_RFM_UENV_RECIPES_DIR`
  - `RFM_UENV_IMAGE_INVENTORY` → `CSCS_RFM_UENV_IMAGE_INVENTORY`
  - `RFM_UENV_TARGET_SYSTEMS` → `CSCS_RFM_UENV_TARGET_SYSTEMS`
- Clarified README description of when the `CSCS_RFM_UENV` runtime path is bypassed.

---

## [1.5.0] - 2026-06-22

### Added
- Matrix mode support for tag-based coverage.
- `uenv.py` implementation for fetching UEnv tests within the reporter.
- Utilities and snapshots for generating/managing JSON UEnv inventories.
- Initial tests with pytest

### Changed
- Removed single system run option (to simplify the code)
  - Should use matrix mode with single item instead
- Refactored command building and filename logic for improved reliability.
- Renamed UEnv environment variable to `CSCS_RFM_UENV`.
- Improved Markdown report formatting, including timestamps and alphabetical grouping for matrix runs.

### Fixed
- Fixed missing CLI arguments during matrix execution.
- Corrected documentation gaps and repository links.

---

## [1.4.0] - 2026-06-10

### Changed
- Refactored `list_tests.py` into an object-oriented architecture.
- Introduced a cleaner, more intuitive API.
- Simplified the interface specifically for matrix mode operations.

### Added
- `run_report.py`: The new primary entry point for running the reporter.
- `orchestrator.py`: Manages execution flow, command construction, and result processing.
- `renderers.py`: Handles Markdown report generation for both single and matrix modes.
- `cli.py`: Provides a structured CLI interface for interacting with the reporter.
- `executor.py`: Manages ReFrame CLI command execution and output parsing.
- `models.py` and `utils.py`: Core data models and shared utility functions.

For more details, see [README.md](README.md).

---

## [1.3.0] - 2026-06-03

### Added
- Added support for explicit per-system UENV inventory queries via `CSCS_RFM_UENV_TARGET_SYSTEMS`.
- Added merging of multiple `uenv image find --json @<system>` lookups so multi-system availability can be checked from a single run.
- Added support for two data retrieval paths: direct UENV output on a target system, or pre-generated inventory JSON from `generate_uenv_image_inventory.py`.

### Changed
- Stopped relying on `config.yaml` for UENV recipe system mapping because it is not reliable.
- Documented direct UENV output and inventory generator usage as the preferred retrieval options.

## [1.2.0] - 2026-06-02

### Added
- Added exact deployment mapping for local UENV recipes using `alps-uenv/config.yaml`.
- Local UENV recipe mode now assigns `target_systems` only for systems explicitly declared in `config.yaml`.

### Changed
- Switched local UENV recipe discovery from generic global availability to explicit system mapping.

---

## [1.1.1] - 2026-06-02

### Added
- Added `--uenv-recipes-dir` option to list UENV-enabled tests from local recipe metadata without installed uenv images.
- Local recipe mode is enabled by setting `CSCS_RFM_UENV_RECIPES_DIR` for ReFrame subprocesses.

---

## [1.1.0] - 2026-05-30

### Changed
- Swapped fragile `reframe -L` textual/regex stdout parsing for native `reframe --describe` JSON serialization.
- Replaced custom stateful line matching with robust `json.loads()` processing, successfully addressing edge cases involving cropped or multi-line wrapped descriptions.
- Removed obsolete `--list-type` and `--exclude-related` CLI options since `--describe` strictly lists selected checks natively without tree entities.

---

## [1.0.0] - 2026-05-28

### Added
- Matrix mode for cross-system coverage visualization:
  - `--matrix-mode label:system:mode`
  - `--matrix-tag label:system:tag`
- Matrix tables grouped by category
- Eligibility matrix with ✅ / ❌ indicators
- Summary table with totals per column
- Timestamp in matrix report
- Explicit debug output showing full ReFrame commands

### Improved
- Clear separation of mode and tag selection in matrix CLI
- Markdown formatting for summary tables
- Output files generated relative to script location
- Reuse of helper utilities (links, categories, filenames)

### Fixed
- Ensured `-R` is correctly propagated for recursive discovery
- Fixed `-L` / `--list` CLI conflict
- Fixed malformed TOTAL row in Markdown output
- Resolved inconsistencies between matrix and single-system results

### Behavior
- Single-system mode remains fully backward compatible
- Matrix mode is opt-in via `--matrix-*`

---

## [0.9.0] - 2026-05-27

### Added
- Initial matrix prototype combining multiple system runs
- Basic ✅ / ❌ matrix output
- First implementation of category grouping

### Notes
- Used generic `--target` CLI (later replaced)
- Partial formatting differences with original script


---

## [< 0.9.0] - Initial versions

### Features
- Single-system Markdown report generation
- Parsing of `reframe -L` output
- Category-based grouping
- Clickable links to test files
- Support for `--system`, `--mode`, `--tag`
- Support for `-C`, `-c`, `-R`
- Raw `.reframe.out` output capture

### Design principle
- Reuse ReFrame’s selection logic instead of reimplementing filtering
- Retrieve test data using ReFrame's JSON output from --describe
- `uenv.html`: self-contained uenv coverage page written next to the matrix when `--results-root` is set. Shows the uenv families registered on each vCluster (all of them: exercised first, then the families no test uses) and, per family, the image the nightly run exercised and the tests behind it; summary / grid / detail views, linked both ways with the matrix page. Test cases are attributed to images through ReFrame's environment name, so the attribution needs no extra ReFrame call.

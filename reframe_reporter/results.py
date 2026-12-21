"""Latest ReFrame test outcomes for the coverage matrix.

Reads the ReFrame ``latest.json`` report written by the nightly run under
``<results_root>/<cluster>/<prod|maint>/latest.json`` (the
``svc_reframe/reframe`` tree on a shared scratch file system, which covers
most of the matrix rows). A target without a report file is simply absent
from the result and shows up as "no result recorded yet" in the page.
"""

import json
import os

from .matrix import base_test_name

_MODE_DIR = {"production": "prod", "maintenance": "maint",
             "prod": "prod", "maint": "maint"}


def normalize_result_name(display_name):
    """Normalize a report test name to a coverage-matrix row base name."""
    name = display_name.split(" ~")[0].strip()
    return base_test_name(name)


def latest_report_path(system, mode, results_root):
    """Return the actual ``latest.json`` path for one target, or None.

    ``mode`` is the third field of a matrix target: a run mode for
    ``--matrix-mode`` entries, a tag for ``--matrix-tag`` entries. Only
    run modes have a nightly ``latest.json`` report, so anything else
    yields None.
    """
    mode_dir = _MODE_DIR.get(mode)
    if mode_dir is None:
        return None
    roots = (results_root if isinstance(results_root, (list, tuple))
             else [results_root])
    for root in roots or []:
        candidate = os.path.join(root, system, mode_dir,
                                 "latest.json")
        if os.path.isfile(candidate):
            return candidate
    return None


def results_from_latest(targets, results_root):
    """Read latest.json report files under ``<results_root>/<sys>/<mode>/``.

    Args:
        targets: matrix targets ``label:system:mode``.
        results_root: one root directory, or a list of roots, each
            containing per-cluster report directories (e.g. the
            ``svc_reframe/reframe`` tree).

    Returns:
        dict label -> {"rows": {base: {result: n}}}
    """
    counts = {}
    for entry in targets:
        parts = entry.split(":")
        if len(parts) < 3:
            continue
        label, system, mode = parts[0], parts[1], parts[2]
        path = latest_report_path(system, mode,
                                     results_root)
        if path is None:
            continue
        try:
            with open(path, encoding="utf-8") as fh:
                report = json.load(fh)
        except (OSError, ValueError):
            continue
        for run in report.get("runs", []):
            for case in run.get("testcases", []):
                name = normalize_result_name(
                    case.get("display_name") or case.get("name") or "")
                result = case.get("result") or ""
                if not name or not result:
                    continue
                row = counts.setdefault(label, {}).setdefault(name, {})
                row[result] = row.get(result, 0) + 1

    return {label: {"rows": rows} for label, rows in counts.items()}


def fetch_results(targets, results_root=None):
    """Collect test outcomes per target from the latest.json report files.

    Returns:
        dict label -> {"rows": {base: {result: n}}}
        Targets without a report are omitted. Never raises.
    """
    if not results_root:
        return {}
    try:
        return results_from_latest(targets, results_root)
    except Exception:
        return {}

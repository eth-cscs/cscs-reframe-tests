"""uenv coverage: which registry images the nightly tests exercise.

Combines the uenv image registry of a vCluster (``uenv image find --json
@<system>``) with the per-test ``environ`` recorded in the nightly ReFrame
``latest.json`` reports. ReFrame names an environment
``<name>_<version>_<tag>_<uarch>[_<view>]`` (dots in the version become
underscores), which maps one-to-one onto a registry record, so a test case
can be attributed to the image it actually used.
"""

import json
import subprocess
from collections import defaultdict

from .matrix import base_test_name
from .results import latest_report_path

#: Outcome severity; worst outcome wins when several test cases map to one
#: matrix row (mirrors the matrix page).
SEVERITY = {"fail": 4, "abort": 3, "skip": 2, "xfail": 1, "pass": 0}

_UENV_CLI = "uenv"


def normalize_name(display_name):
    """Normalize a report test name to its coverage-matrix row base name."""
    return base_test_name(display_name.split(" ~")[0].strip())


def query_inventory(system, timeout=120):
    """Return the uenv image records registered for ``system``.

    Never raises: a missing ``uenv`` CLI or an unreachable registry returns
    an empty list (the page then shows no uenv for that system).
    """
    try:
        proc = subprocess.run(
            [_UENV_CLI, "image", "find", "--json", "@" + system],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if proc.returncode != 0 or not proc.stdout.strip():
        return []
    try:
        data = json.loads(proc.stdout)
    except ValueError:
        return []
    records = data.get("records") if isinstance(data, dict) else data
    return [r for r in records or [] if isinstance(r, dict)]


def image_prefixes(images):
    """Return ``(prefix, key)`` pairs, longest prefix first.

    ``images`` is the set of ``(name, version, tag, uarch)`` keys. Both the
    ``name_ver_tag_uarch`` and the shorter ``name_ver_tag`` spellings are
    tried so the uarch-less environ names still match.
    """
    prefixes = []
    for key in images:
        name, version, tag, uarch = key
        base = "%s_%s_%s" % (name, (version or "").replace(".", "_"), tag)
        if uarch:
            prefixes.append((base + "_" + uarch, key))
        prefixes.append((base, key))
    prefixes.sort(key=lambda p: -len(p[0]))
    return prefixes


def image_for_environ(environ, prefixes):
    """Return ``(key, view)`` an environ name belongs to, or ``(None, "")``."""
    for prefix, key in prefixes:
        if environ == prefix:
            return key, ""
        if environ.startswith(prefix + "_"):
            return key, environ[len(prefix) + 1:]
    return None, ""


def section(filename):
    """Return the top-level folder of a check file (apps, libraries, ...)."""
    parts = (filename or "").split("/")
    if "checks" in parts:
        idx = parts.index("checks")
        if idx + 1 < len(parts):
            return parts[idx + 1]
    return "other"


def _worst_case(current, outcome, cause):
    """Merge a case into ``current`` (``{"outcome", "cause"}``), worst wins."""
    if current is None or SEVERITY.get(outcome, 0) > \
            SEVERITY.get(current["outcome"], 0):
        return {"outcome": outcome, "cause": cause}
    if SEVERITY.get(outcome, 0) == SEVERITY.get(current["outcome"], 0) \
            and not current["cause"] and cause:
        return {"outcome": current["outcome"], "cause": cause}
    return current


#: Fallback explanation when the report carries no fail_reason.
_OUTCOME_CAUSE = {
    "fail_deps": "dependency failed",
    "skip": "skipped",
    "xfail": "expected failure",
}


def case_cause(case):
    """Return a one-line reason for a non-passing test case (or "")."""
    result = case.get("result") or ""
    reason = (case.get("fail_reason") or "").strip()
    phase = case.get("fail_phase") or ""
    if reason:
        first = " ".join(reason.splitlines()[0].split())
        if first.startswith("aborted due to") and phase:
            return "%s (%s)" % (first, phase)
        return first
    if phase:
        return "phase: %s" % phase
    return _OUTCOME_CAUSE.get(result, "")


def _system_cases(system, targets, results_root):
    """Yield ``(environ, name, result, filename, cause)`` for a system."""
    for entry in targets:
        parts = entry.split(":")
        if len(parts) < 3 or parts[1] != system:
            continue
        path = latest_report_path(system, parts[2], results_root)
        if path is None:
            continue
        try:
            with open(path, encoding="utf-8") as fh:
                report = json.load(fh)
        except (OSError, ValueError):
            continue
        for run in report.get("runs", []):
            for case in run.get("testcases", []):
                name = normalize_name(
                    case.get("display_name") or case.get("name") or "")
                result = case.get("result") or ""
                if not name or not result:
                    continue
                yield (case.get("environ") or "", name, result,
                       case.get("filename") or "", case_cause(case))


def collect(targets, results_root):
    """Build the uenv coverage payload for every system in ``targets``.

    Returns:
        dict ``{"systems": {system: {...}}}``. Each system carries one entry
        per uenv family in the registry (versions, newest image, which image
        the run used, the tests it exercised) plus the sorted test list, the
        check section per test and the ``builtin``-only test count. Systems
        whose registry is empty are left out; a system without a report
        keeps its registry rows with no tested image.
    """
    systems = []
    for entry in targets:
        parts = entry.split(":")
        if len(parts) >= 3 and parts[1] not in systems:
            systems.append(parts[1])

    payload = {}
    for system in systems:
        records = query_inventory(system)
        images = {}
        for rec in records:
            name = rec.get("name", "")
            if not name:
                continue
            key = (name, rec.get("version", ""), rec.get("tag", ""),
                   rec.get("uarch", ""))
            images[key] = (rec.get("date") or "")[:10]
        if not images:
            continue

        prefixes = image_prefixes(images)
        per_image = defaultdict(lambda: {"tests": {}, "views": set()})
        builtin = set()
        groups = {}
        for environ, name, result, filename, cause in _system_cases(
                system, targets, results_root):
            groups.setdefault(name, section(filename))
            if environ == "builtin":
                builtin.add(name)
                continue
            key, view = image_for_environ(environ, prefixes)
            if key is None:
                continue
            rec = per_image[key]
            rec["tests"][name] = _worst_case(
                rec["tests"].get(name), result, cause)
            if view:
                rec["views"].add(view)

        families = {}
        for (name, version, tag, uarch), date in images.items():
            families.setdefault(name, []).append({
                "version": version, "tag": tag, "uarch": uarch,
                "date": date,
                "tested": bool(
                    per_image[(name, version, tag, uarch)]["tests"]),
            })

        families_out = []
        all_tests = {}
        for name in sorted(families):
            versions = families[name]
            latest = max(versions, key=lambda v: (v["date"], v["version"],
                                                  v["tag"]))
            tested = [v for v in versions if v["tested"]]
            rep = None
            if tested:
                rep = max(tested, key=lambda v: (1 if v is latest else 0,
                                                 v["date"]))
            tests = {}
            views = []
            if rep is not None:
                key = (name, rep["version"], rep["tag"], rep["uarch"])
                tests = dict(per_image[key]["tests"])
                views = sorted(per_image[key]["views"])
            all_tests.update({n: v["outcome"] for n, v in tests.items()})
            families_out.append({
                "name": name,
                "versions": len(versions),
                "latest": "%s:%s" % (latest["version"], latest["tag"]),
                "latest_date": latest["date"],
                "latest_tested": bool(rep is not None and rep is latest),
                "tested_version": ("%s:%s" % (rep["version"], rep["tag"])
                                   if rep else ""),
                "tested_versions": ["%s:%s" % (v["version"], v["tag"])
                                    for v in tested],
                "uarch": latest["uarch"],
                "tests": tests,
                "views": views,
            })

        payload[system] = {
            "families": families_out,
            "tests": sorted(all_tests),
            "test_groups": {t: groups.get(t, "other") for t in all_tests},
            "builtin": len(builtin),
            "total_images": len(images),
            "tested_images": sum(1 for k in images
                                 if per_image[k]["tests"]),
        }
    return {"systems": payload}

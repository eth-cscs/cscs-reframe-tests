"""Shared coverage-matrix data builder.

Both the Markdown renderer and the HTML renderer consume the structure built
here so the two views cannot disagree on rows, groups, variants or totals.
"""

import re
from collections import defaultdict


def target_label(target_entry):
    """Return the short label of a `label:system:mode` matrix target."""
    return target_entry.split(':')[0] if ':' in target_entry else target_entry


def target_system(target_entry):
    """Return the system part of a `label:system:mode` matrix target."""
    parts = target_entry.split(':')
    return parts[1] if len(parts) > 1 else ''


def target_mode(target_entry):
    """Return the mode part of a `label:system:mode` matrix target."""
    parts = target_entry.split(':')
    return parts[2] if len(parts) > 2 else ''


def base_test_name(display_name):
    """Strip ReFrame parameter suffixes and CPE_/Uenv_ prefixes."""
    base = re.sub(r"\s*%.*?(?=\s%|$)", "", display_name).strip()
    base = base.removeprefix("CPE_").removeprefix("Uenv_")
    return base or display_name


def checks_rel_path(file_path):
    """Return the path relative to the repository root (`checks/...`)."""
    if "/checks/" in file_path:
        return "checks/" + file_path.split("/checks/")[-1]
    if "checks/" in file_path:
        return "checks/" + file_path.split("checks/")[-1]
    return ""


def _category(rel_path):
    if not rel_path:
        return "other"
    parts = rel_path.split("/")
    if len(parts) >= 2 and parts[0] == "checks":
        folders = parts[1:-1]
        if folders:
            return "/".join(folders)
    return "other"


def variant_params(display_name):
    """Return the `%param=value` tokens of a ReFrame display name."""
    return re.findall(r"%.*?(?=\s%|$)", display_name)


def build_matrix(data, targets):
    """Aggregate described tests into groups of rows with per-target coverage.

    Args:
        data: list of parsed test dicts (see executor.parse_json), each with
            `display_name`, `file` and `target` (the `label:system:mode`
            entry).
        targets: ordered matrix target entries.

    Returns:
        dict with `labels`, `groups` (sorted categories, each with sorted
        rows) and `counts` (`visible` per row, `raw` per described test).
    """
    labels = [target_label(t) for t in targets]

    existence = set()
    raw_seen = set()
    raw_counts = {label: 0 for label in labels}
    unique_tests = {}

    for test in data:
        display_name = test.get("display_name", "Unknown")
        file_path = test.get("file", "")
        target_key = target_label(test.get("target", ""))

        key = (display_name, file_path, target_key)
        existence.add(key)

        if key not in raw_seen:
            raw_seen.add(key)
            if target_key in raw_counts:
                raw_counts[target_key] += 1

        if (display_name, file_path) not in unique_tests:
            unique_tests[(display_name, file_path)] = test

    grouped = defaultdict(list)
    for test in unique_tests.values():
        rel_path = checks_rel_path(test.get("file", ""))
        grouped[_category(rel_path)].append(test)

    visible_counts = {label: 0 for label in labels}
    groups = []

    for category in sorted(grouped):
        by_base = defaultdict(list)
        for test in grouped[category]:
            by_base[base_test_name(test.get("display_name", ""))].append(test)

        rows = []
        for base_name in sorted(by_base):
            variants = by_base[base_name]
            representative = variants[0]

            variant_entries = []
            row_targets = set()
            all_params = set()
            for variant in variants:
                dn = variant.get("display_name", "")
                fp = variant.get("file", "")
                params = variant_params(dn)
                all_params.update(params)
                variant_targets = [
                    label for label in labels
                    if (dn, fp, label) in existence
                ]
                row_targets.update(variant_targets)
                variant_entries.append({
                    "params": params,
                    "targets": variant_targets,
                })

            for label in row_targets:
                if label in visible_counts:
                    visible_counts[label] += 1

            tags = sorted({
                t for variant in variants for t in (variant.get("tags") or [])
            })
            maintainers = sorted({
                m for variant in variants
                for m in (variant.get("maintainers") or [])
            })
            descriptions = [
                variant.get("description", "") for variant in variants
                if variant.get("description")
            ]

            rows.append({
                "name": base_name,
                "path": checks_rel_path(representative.get("file", "")),
                "file": representative.get("file", ""),
                "description": descriptions[0] if descriptions else "",
                "tags": tags,
                "maintainers": maintainers,
                "targets": [label for label in labels if label in row_targets],
                "variants": variant_entries,
                "params": sorted(all_params),
            })

        groups.append({"name": category, "rows": rows})

    return {
        "labels": labels,
        "groups": groups,
        "counts": {"visible": visible_counts, "raw": raw_counts},
    }

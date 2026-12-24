import datetime
from abc import ABC, abstractmethod
from pathlib import Path
from typing import List, Dict, Any, Tuple
from urllib.parse import quote

from .matrix import base_test_name, build_matrix
from .utils import StringUtils


class ReportGenerator(ABC):
    """Base class for generating report files from test data.

    Provides common utilities for string normalization and path handling
    used by
    specific renderer implementations.
    """

    @abstractmethod
    def generate(self, data: List[Dict[str, Any]], path: Path,
                 context: Dict[str, Any]) -> None:
        """Generates a report file at the specified path.

        Args:
            data (List[Dict[str, Any]]): The list of test data entries to
                include in the report.
            path (Path): The output destination file path.
            context (Dict[str, Any]): Metadata and configuration for the
                current run.
        """
        pass

    def normalize_table_string(self, text: str) -> str:
        """Normalizes a string to be safe for use in Markdown tables.

        Args:
            text (str): The raw input string.

        Returns:
            str: The normalized string with table-breaking characters
                removed or replaced.
        """
        return StringUtils.normalize_table_string(text)

    def split_name_and_params(self, test_name: str) -> Tuple[str, List[str]]:
        """Splits a test name from its associated parameters.

        Args:
            test_name (str): The full test name string including parameters
                (e.g., 'TestName %param1 %param2').

        Returns:
            Tuple[str, List[str]]: A tuple containing the base test name and
                a list of parameters.
        """
        return StringUtils.split_name_and_params(test_name)

    def _base_test_id(self, name: str) -> str:
        """Strip parameter part from a test name."""
        import re
        return re.sub(r'<br>.*', '', name).strip()

    def _normalize_test_name(self, name: str) -> str:
        """Normalize prefixes so names match eligible-tests style."""
        return base_test_name(name)

    def _extract_variant_details(self, name: str):
        """Extract parameter lines from test name."""
        parts = name.split('<br>')
        return [p.strip('• ').strip() for p in parts[1:]]

    def _render_collapsible_variants(self, variants):
        """Render collapsible block listing parameter variants."""
        if len(variants) <= 1:
            return ""

        lines = []
        for v in variants:
            details = self._extract_variant_details(v)
            if details:
                lines.append(f"- {' '.join(details)}")
            else:
                lines.append(f"- {v}")

        inner = "\n".join(lines)

        return (
            "<details>\n"
            f"<summary>Variants ({len(variants)})</summary>\n\n"
            f"{inner}\n\n"
            "</details>"
        )

    def _group_tests_by_base(self, test_names):
        from collections import defaultdict
        import re

        grouped = defaultdict(list)

        for full_name in test_names:
            # remove markdown link wrapper [text](link)
            name = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", full_name)

            # remove parameter part
            name = re.split(r"<br>|•", name)[0]

            # normalize spaces
            name = name.strip()

            grouped[name].append(full_name)

        return grouped


class MatrixModeRenderer(ReportGenerator):
    """Renderer for creating a coverage matrix across multiple systems."""

    def generate(self, data: List[Dict[str, Any]], path: Path,
                 context: Dict[str, Any]) -> None:
        """Generates a Markdown coverage matrix.

        Args:
            data (List[Dict[str, Any]]): The test data to render.
            path (Path): Output file path.
            context (Dict[str, Any]): Context containing 'targets'.
        """
        timestamp = datetime.datetime.now().astimezone().strftime(
            "%Y-%m-%d %H:%M:%S %z")
        content = ["## Test Coverage Matrix", "",
                   f"- Generated: `{timestamp}`", ""]

        targets = context.get("targets", [])
        if not targets:
            return

        matrix = build_matrix(data, targets)
        labels = matrix["labels"]
        target_counts = matrix["counts"]["visible"]
        raw_target_counts = matrix["counts"]["raw"]

        for group in matrix["groups"]:
            if group["name"] == "other" and not group["rows"]:
                continue

            content.append(f"### {group['name']}")
            content.append("")

            header = ["Test name"] + labels
            sep_str = "|" + ("-----------|" * len(header))
            content.append("| " + " | ".join(header) + " |")
            content.append(sep_str)

            for row in group["rows"]:
                file_path = row["file"]

                rel_link = file_path
                if "/checks/" in file_path:
                    rel_link = "../checks/" + file_path.split("/checks/")[-1]
                elif "checks/" in file_path:
                    rel_link = "../" + file_path.replace("checks/", "", 1)

                test_link_text = self.normalize_table_string(row["name"])

                if rel_link:
                    href = quote(rel_link, safe="/._-")
                    formatted_name = f"[{test_link_text}]({href})"
                else:
                    formatted_name = test_link_text

                # cleaner collapsible block
                if len(row["variants"]) > 1:
                    unique_params = row["params"]

                    if unique_params:
                        details = "".join(
                            f"<br>- {self.normalize_table_string(p)}"
                            for p in unique_params
                        )

                        formatted_name += (
                            f"<br><details>"
                            f"<summary>🔽 {len(row['variants'])} variants"
                            f"</summary>"
                            f"{details}</details>"
                        )

                row_cells = [formatted_name]
                present = set(row["targets"])
                for target_key in labels:
                    row_cells.append("✅" if target_key in present else "❌")

                content.append("| " + " | ".join(row_cells) + " |")

            content.append("")

        if target_counts:
            content.append("### Summary")
            content.append("")

            summary_header = ["Metric"] + labels
            summary_sep = "|" + ("--------|" * len(summary_header))

            content.append("| " + " | ".join(summary_header) + " |")
            content.append(summary_sep)

            grouped_row = ["TOTAL (visible grouped rows)"] + [
                str(target_counts[target_key]) for target_key in labels
            ]
            content.append("| " + " | ".join(grouped_row) + " |")

            raw_row = ["TOTAL (raw ReFrame-selected tests)"] + [
                str(raw_target_counts[target_key]) for target_key in labels
            ]
            content.append("| " + " | ".join(raw_row) + " |")

        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(content))

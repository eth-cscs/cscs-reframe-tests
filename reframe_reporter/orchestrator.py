import os
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List
from .models import ReFrameReporterConfig
from .builder import CommandBuilder
from .executor import ReFrameReporterExecutor
from .renderers import MatrixModeRenderer
from .html_renderer import HtmlMatrixRenderer
from .uenv_renderer import HtmlUenvRenderer
from . import results as results_mod
from . import uenv_coverage as uenv_cov_mod


class ReportOrchestrator:
    def __init__(self, config: ReFrameReporterConfig,
                 explicit_filename: bool = False):
        """
        Initializes the ReportOrchestrator with the provided configuration.

        Args:
            config (ReFrameReporterConfig): The configuration object
                containing settings for output directories, check paths,
                environment variables, and other parameters.
            explicit_filename (bool): If True, the filename from config is
                used as-is without modification (for '-f' flag). If False,
                the filename is modified based on report type (matrix mode
                appends suffix).
        """
        self.config = config
        self.builder = CommandBuilder(config)
        self.executor = ReFrameReporterExecutor()
        self.matrix_renderer = MatrixModeRenderer()
        self.html_renderer = HtmlMatrixRenderer()
        self.uenv_renderer = HtmlUenvRenderer()
        self.explicit_filename = explicit_filename

    def _get_target_dir(self) -> Path:
        """
        Determines the target directory for output based on the configuration.

        Returns:
            Path: The resolved path to use as the output directory. Defaults
                to the current directory if no specific paths are provided
                in the config.
        """
        if self.config.output_dir:
            return self.post_process_path(self.config.output_dir)
        elif self.config.check_paths:
            return self.config.check_paths[0].parent
        else:
            return Path(".")

    def post_process_path(self, path: Path) -> Path:
        """
        Ensures the output directory exists by creating it if necessary.

        Args:
            path (Path): The path to the directory that should be ensured to
                exist.

        Returns:
            Path: The validated and created directory path.
        """
        os.makedirs(path, exist_ok=True)
        return path

    def run_matrix_mode(self, targets: List[str],
                        extra_args: List[str]) -> Path:
        """
        Executes ReFrame for multiple targets and aggregates the results
        into a matrix report.

        Args:
            targets (List[str]): A list of targets in
                'label:system:mode' format.
            extra_args (List[str]): Additional arguments to pass to ReFrame.

        Returns:
            Path: The path to the generated matrix report file.
        """
        all_results = []
        processed_targets_ordered = []
        any_failures = False

        for target in targets:
            clean_target = target.strip()
            parts = clean_target.split(':')
            label = (parts[0] if len(parts) > 0 and parts[0]
                     else clean_target)
            exec_system = parts[1] if len(parts) > 1 and parts[1] else ""
            exec_mode = parts[2] if len(parts) > 2 and parts[2] else ""

            cmd = self.builder.build_reframe_cmd(
                exec_system, exec_mode, "", extra_args)
            env = self._prepare_env(exec_system)

            print(
                f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [INFO] "
                f"Executing Matrix Target: {exec_system} "
                f"(Label entry: {label}, Mode: {exec_mode})"
            )
            print(
                f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [INFO] "
                f"Executing Matrix Mode Command: {' '.join(cmd)}")

            result = self._run_and_save_raw(cmd, env)

            if result.returncode == 0:
                try:
                    data = self.executor.parse_json(result.stdout)
                    for item in data:
                        item["target"] = clean_target
                        all_results.append(item)
                    if clean_target not in processed_targets_ordered:
                        processed_targets_ordered.append(clean_target)
                except ValueError as e:
                    print(f"ERROR: {e}")
                    any_failures = True
            else:
                self._report_failure(
                    f"Matrix Target ({clean_target})", cmd, result)
                any_failures = True

        filename = self.builder.build_output_filename(
            "matrix", explicit_filename=self.explicit_filename)
        target_dir = self._get_target_dir()
        output_path = target_dir / filename
        targets = processed_targets_ordered or targets
        return self._render_outputs(
            all_results, output_path, targets, any_failures)

    def run_matrix_tag_mode(self, targets: List[str],
                            extra_args: List[str]) -> Path:
        """
        Executes ReFrame for multiple tag targets and aggregates the results
        into a matrix report.

        Args:
            targets (List[str]): A list of targets in
                'label:system:tag' format.
            extra_args (List[str]): Additional arguments to pass to ReFrame.

        Returns:
            Path: The path to the generated matrix report file.
        """
        all_results = []
        processed_targets_ordered = []
        any_failures = False

        for target in targets:
            clean_target = target.strip()
            parts = clean_target.split(':')
            label = parts[0] if len(parts) > 0 and parts[0] else clean_target
            exec_system = parts[1] if len(parts) > 1 and parts[1] else ""
            exec_tag = parts[2] if len(parts) > 2 and parts[2] else ""

            cmd = self.builder.build_tag_reframe_cmd(
                exec_tag, extra_args, exec_system)
            env = self._prepare_env(exec_system)

            print(
                f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [INFO] "
                f"Executing Matrix Tag Target: {exec_system} "
                f"(Label: {label}, Tag: {exec_tag})"
            )
            print(
                f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [INFO] "
                f"Command: {' '.join(cmd)}")

            result = self._run_and_save_raw(cmd, env)

            if result.returncode == 0:
                try:
                    data = self.executor.parse_json(result.stdout)
                    for item in data:
                        item["target"] = clean_target
                        all_results.append(item)
                    if clean_target not in processed_targets_ordered:
                        processed_targets_ordered.append(clean_target)
                except ValueError as e:
                    print(f"ERROR: {e}")
                    any_failures = True
            else:
                self._report_failure(
                    f"Matrix Tag Target ({clean_target})", cmd, result)
                any_failures = True

        filename = self.builder.build_output_filename(
            "tag_matrix", explicit_filename=self.explicit_filename)
        target_dir = self._get_target_dir()
        output_path = target_dir / filename
        targets = processed_targets_ordered or targets
        return self._render_outputs(
            all_results, output_path, targets, any_failures)

    def _render_outputs(self, all_results: List[Dict[str, Any]],
                        output_path: Path, targets: List[str],
                        any_failures: bool) -> Path:
        """Write the Markdown matrix, the HTML matrix and the uenv page,
        printing the path of every output that was written."""
        context = {
            "system": "",
            "mode": "",
            "tag": "",
            "targets": targets,
            "any_failures": any_failures,
            "source_revision": os.environ.get("CSCS_RFM_SOURCE_REVISION", "")
        }
        context = self._results_context(context)
        self.matrix_renderer.generate(all_results, output_path, context)
        print(f"[INFO] Output file: {output_path}")
        uenv_path = self._write_uenv_html(output_path, context)
        if uenv_path is not None:
            context = dict(context, uenv_page=uenv_path.name)
        html_path = self._write_html(all_results, output_path, context)
        if html_path is not None:
            print(f"[INFO] HTML report: {html_path}")
        if uenv_path is not None:
            print(f"[INFO] uenv coverage page: {uenv_path}")
        return output_path

    def _results_context(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Add the latest-run outcomes to a render context, when enabled.

        Results are collected only when at least one results root is
        configured (``--results-root`` or ``CSCS_RFM_RESULTS_ROOTS``).
        Collection never raises: a missing or unreadable root simply leaves
        the matrix in eligibility-only mode.
        """
        roots = list(getattr(self.config, "results_roots", None) or [])
        if not roots:
            return context
        targets = context.get("targets", [])
        results = results_mod.fetch_results(targets, results_root=roots)
        if results:
            context = dict(context)
            context["results"] = results
            print(f"[INFO] Collected latest-run results for "
                  f"{len(results)}/{len(targets)} targets")
        return context

    def _write_html(self, all_results: List[Dict[str, Any]],
                    output_path: Path,
                    context: Dict[str, Any]):
        """Write the self-contained HTML sibling of the Markdown matrix.

        Returns the path when the page was written, None on failure.
        """
        html_path = output_path.with_suffix(".html")
        try:
            self.html_renderer.generate(all_results, html_path, context)
        except Exception as e:
            print(f"WARNING: failed to write HTML matrix {html_path}: {e}")
            return None
        return html_path

    def _write_uenv_html(self, output_path: Path, context: Dict[str, Any]):
        """Write the uenv coverage page next to the matrix (best effort).

        Returns the path when the page was written, None when there was no
        uenv data (no results root, no report, or no registry image).
        """
        uenv_path = output_path.parent / "uenv.html"
        roots = list(getattr(self.config, "results_roots", None) or [])
        if not roots:
            return None
        try:
            coverage = uenv_cov_mod.collect(context.get("targets", []),
                                            roots)
            if not coverage.get("systems"):
                return None
            ctx = dict(context)
            ctx["matrix_page"] = output_path.with_suffix(".html").name
            self.uenv_renderer.generate(coverage, uenv_path, ctx)
            return uenv_path
        except Exception as e:
            print(f"WARNING: failed to write uenv coverage {uenv_path}: {e}")
            return None

    def _report_failure(self, context_label: str, cmd: List[str],
                        result: Any) -> None:
        """Detailed error reporting for failed ReFrame executions."""
        print(f"\n{'!'*20} ERROR {'!'*20}")
        print(f"Context: {context_label}")
        print(f"Command: {' '.join(cmd)}")
        print(f"Return Code: {result.returncode}")
        if result.stdout:
            print(f"\n--- STDOUT --- \n{result.stdout}")
        if result.stderr:
            print(f"\n--- STDERR --- \n{result.stderr}")
        print(f"{'!'*49}\n")

    def _run_and_save_raw(self, cmd: List[str], env: Dict[str, str]) -> Any:
        """Executes the command and preserves raw stdout/stderr to a file."""
        result = self.executor.run(cmd, env=env)
        try:
            directory = self._get_target_dir()
            from .utils import StringUtils
            raw_name = "reframe_raw"
            raw_filename = (StringUtils.sanitize_for_filename(raw_name)
                            + ".reframe.out")
            raw_path = directory / raw_filename
            os.makedirs(directory, exist_ok=True)
            with open(raw_path, "w") as f:
                f.write("=== COMMAND ===\n")
                f.write(" ".join(cmd) + "\n")
        except (OSError, IOError) as e:
            print(
                f"WARNING: Failed to save raw output file due to I/O "
                f"error: {e}")
        except Exception as e:
            print(
                f"WARNING: An unexpected error occurred while saving raw "
                f"output: {e}")
        return result

    def _prepare_env(self, system: str) -> Dict[str, str]:
        """Prepares the environment variables."""
        env = os.environ.copy()
        if self.config.uenv_recipes_dir:
            env["CSCS_RFM_UENV_RECIPES_DIR"] = str(
                self.config.uenv_recipes_dir.resolve())
            env["CSCS_RFM_UENV_TARGET_SYSTEMS"] = system
        env.update(self.config.uenv_env)
        return env

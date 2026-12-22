import json

from reframe_reporter import results as rm


def test_normalize_result_name_strips_params_and_env_suffix():
    assert rm.normalize_result_name("Foo %x=1 ~starlex:normal+e") == "Foo"
    assert rm.normalize_result_name("Uenv_foo") == "foo"
    assert rm.normalize_result_name("CPE_bar %baz=2") == "bar"


def _latest(tmp_path, system, mode, cases):
    d = tmp_path / system / mode
    d.mkdir(parents=True)
    report = {"runs": [{"testcases": cases}]}
    (d / "latest.json").write_text(json.dumps(report))


def test_results_from_latest_reads_report_files(tmp_path):
    _latest(tmp_path, "foo", "prod", [
        {"display_name": "Alpha %x=1 ~foo:normal+e", "result": "pass"},
        {"display_name": "Alpha %x=2 ~foo:normal+e", "result": "fail"},
        {"display_name": "Beta", "result": "xfail"},
    ])
    res = rm.results_from_latest(
        ["foo-prod:foo:production", "bar-prod:bar:production"], str(tmp_path))
    assert set(res) == {"foo-prod"}
    rows = res["foo-prod"]["rows"]
    assert rows["Alpha"] == {"pass": 1, "fail": 1}
    assert rows["Beta"] == {"xfail": 1}


def test_results_from_latest_ignores_missing_and_broken(tmp_path):
    (tmp_path / "bad" / "prod").mkdir(parents=True)
    (tmp_path / "bad" / "prod" / "latest.json").write_text("not json")
    res = rm.results_from_latest(
        ["bad-prod:bad:production", "none-prod:none:production"],
        str(tmp_path))
    assert res == {}


def test_fetch_results_reads_the_roots(tmp_path):
    _latest(tmp_path, "foo", "prod", [{"display_name": "Alpha",
                                       "result": "pass"}])
    res = rm.fetch_results(["foo-prod:foo:production"],
                           results_root=str(tmp_path))
    assert res["foo-prod"]["rows"]["Alpha"] == {"pass": 1}


def test_fetch_results_without_root_is_empty():
    assert rm.fetch_results(["foo-prod:foo:production"]) == {}


def test_results_from_latest_accepts_multiple_roots(tmp_path):
    _latest(tmp_path / "ritom", "alpha", "prod",
            [{"display_name": "Alpha", "result": "pass"}])
    _latest(tmp_path / "capstor", "beta", "maint",
            [{"display_name": "Beta", "result": "fail"}])
    res = rm.results_from_latest(
        ["alpha-prod:alpha:production", "beta-maint:beta:maintenance"],
        [str(tmp_path / "ritom"), str(tmp_path / "capstor")])
    assert res["alpha-prod"]["rows"]["Alpha"] == {"pass": 1}
    assert res["beta-maint"]["rows"]["Beta"] == {"fail": 1}


def test_orchestrator_results_context_is_opt_in(tmp_path):
    from reframe_reporter.models import ReFrameReporterConfig
    from reframe_reporter.orchestrator import ReportOrchestrator

    _latest(tmp_path / "results", "foo", "prod",
            [{"display_name": "Alpha", "result": "pass"}])

    base = ReFrameReporterConfig(output_dir=tmp_path)
    ctx = {"targets": ["foo-prod:foo:production"]}
    off = ReportOrchestrator(base)._results_context(ctx)
    assert "results" not in off

    on = ReFrameReporterConfig(
        output_dir=tmp_path,
        results_roots=[str(tmp_path / "results")])
    got = ReportOrchestrator(on)._results_context(ctx)
    assert got["results"]["foo-prod"]["rows"]["Alpha"] == {"pass": 1}
    # the original context dict is not mutated
    assert "results" not in ctx


def test_orchestrator_results_context_survives_missing_root(tmp_path):
    from reframe_reporter.models import ReFrameReporterConfig
    from reframe_reporter.orchestrator import ReportOrchestrator

    cfg = ReFrameReporterConfig(
        output_dir=tmp_path,
        results_roots=[str(tmp_path / "does-not-exist")])
    ctx = {"targets": ["foo-prod:foo:production"]}
    got = ReportOrchestrator(cfg)._results_context(ctx)
    assert "results" not in got


def test_cli_results_root_flag_and_env(monkeypatch):
    import sys
    from unittest.mock import patch
    from reframe_reporter.cli import parse_args

    monkeypatch.delenv("CSCS_RFM_RESULTS_ROOTS", raising=False)

    with patch.object(sys, "argv",
                      ["reframe_reporter", "--matrix-mode", "a:b:c"]):
        parsed, _ = parse_args()
    assert parsed.config.results_roots == []

    argv = ["reframe_reporter", "--matrix-mode", "a:b:c",
            "--results-root", "/one", "--results-root", "/two"]
    with patch.object(sys, "argv", argv):
        parsed, _ = parse_args()
    assert parsed.config.results_roots == ["/one", "/two"]

    monkeypatch.setenv("CSCS_RFM_RESULTS_ROOTS", "/env/one:/env/two")
    with patch.object(sys, "argv",
                      ["reframe_reporter", "--matrix-mode", "a:b:c"]):
        parsed, _ = parse_args()
    assert parsed.config.results_roots == ["/env/one", "/env/two"]


def test_latest_report_path_only_maps_run_modes(tmp_path):
    _latest(tmp_path, "foo", "prod",
            [{"display_name": "Alpha", "result": "pass"}])
    assert rm.latest_report_path("foo", "production", str(tmp_path))
    assert rm.latest_report_path("foo", "prod", str(tmp_path))
    assert rm.latest_report_path("foo", "vs-node-validator",
                                 str(tmp_path)) is None
    res = rm.results_from_latest(["tag:foo:vs-node-validator"], str(tmp_path))
    assert res == {}


def test_cli_config_and_checks_long_options(monkeypatch):
    """-C/--config is the ReFrame config file, -c/--checks the check path."""
    import sys
    from pathlib import Path
    from unittest.mock import patch
    from reframe_reporter.cli import parse_args

    monkeypatch.delenv("CSCS_RFM_RESULTS_ROOTS", raising=False)
    argv = ["reframe_reporter", "--matrix-mode", "a:b:c",
            "-C", "cfg.py", "-c", "checks"]
    with patch.object(sys, "argv", argv):
        parsed, _ = parse_args()
    assert parsed.extra_args[:2] == ["-C", str(Path("cfg.py").resolve())]
    assert parsed.extra_args[2:4] == ["-c", str(Path("checks").resolve())]

    argv = ["reframe_reporter", "--matrix-mode", "a:b:c",
            "--config", "cfg.py", "--checks", "checks"]
    with patch.object(sys, "argv", argv):
        parsed, _ = parse_args()
    assert parsed.extra_args[:4] == [
        "-C", str(Path("cfg.py").resolve()),
        "-c", str(Path("checks").resolve())]


def test_orchestrator_prints_html_and_uenv_outputs(tmp_path, capsys):
    """_render_outputs reports the Markdown, HTML and uenv page it wrote."""
    from reframe_reporter.models import ReFrameReporterConfig
    from reframe_reporter.orchestrator import ReportOrchestrator

    orch = ReportOrchestrator(
        ReFrameReporterConfig(output_dir=tmp_path, results_roots=[]))
    out = tmp_path / "matrix.md"
    orch._write_uenv_html = lambda path, ctx: None
    orch._render_outputs([], out, ["a-prod:a:production"], False)
    printed = capsys.readouterr().out
    assert f"[INFO] Output file: {out}" in printed
    assert f"[INFO] HTML report: {out.with_suffix('.html')}" in printed

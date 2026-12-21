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


def test_latest_report_path_only_maps_run_modes(tmp_path):
    _latest(tmp_path, "foo", "prod",
            [{"display_name": "Alpha", "result": "pass"}])
    assert rm.latest_report_path("foo", "production", str(tmp_path))
    assert rm.latest_report_path("foo", "prod", str(tmp_path))
    assert rm.latest_report_path("foo", "vs-node-validator",
                                 str(tmp_path)) is None
    res = rm.results_from_latest(["tag:foo:vs-node-validator"], str(tmp_path))
    assert res == {}

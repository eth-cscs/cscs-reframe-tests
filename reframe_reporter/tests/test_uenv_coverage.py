import json

from reframe_reporter import uenv_coverage as uc
from reframe_reporter.uenv_renderer import HtmlUenvRenderer


def test_image_prefixes_match_environ_names():
    images = {("prgenv-gnu", "26.9", "v3", "gh200"): "",
              ("cp2k", "2026.1", "v2", "gh200"): ""}
    prefixes = uc.image_prefixes(images)
    key, view = uc.image_for_environ("prgenv-gnu_26_9_v3_gh200_default",
                                     prefixes)
    assert key == ("prgenv-gnu", "26.9", "v3", "gh200")
    assert view == "default"
    key, view = uc.image_for_environ("cp2k_2026_1_v2_gh200_run", prefixes)
    assert key == ("cp2k", "2026.1", "v2", "gh200")
    assert view == "run"
    assert uc.image_for_environ("builtin", prefixes) == (None, "")
    assert uc.image_for_environ("other_1_2_x_y", prefixes) == (None, "")


def test_section_extracts_check_folder():
    assert uc.section("/repo/checks/apps/ascent/ascent.py") == "apps"
    assert uc.section("/repo/checks/microbenchmarks/gpu/x.py") == \
        "microbenchmarks"
    assert uc.section("") == "other"


def test_worst_case_wins_and_keeps_its_cause():
    worst = uc._worst_case
    assert worst(None, "pass", "") == {"outcome": "pass", "cause": ""}
    assert worst({"outcome": "pass", "cause": ""}, "fail",
                 "sanity error") == {"outcome": "fail",
                                     "cause": "sanity error"}
    assert worst({"outcome": "fail", "cause": "x"}, "pass", "") == {
        "outcome": "fail", "cause": "x"}
    # same outcome: keep the first cause, adopt a later one only if missing
    assert worst({"outcome": "skip", "cause": ""}, "skip",
                 "why") == {"outcome": "skip", "cause": "why"}


def _inventory(monkeypatch, records):
    monkeypatch.setattr(uc, "query_inventory", lambda system: records)


def _latest(tmp_path, system, mode, cases):
    d = tmp_path / system / mode
    d.mkdir(parents=True)
    (d / "latest.json").write_text(json.dumps(
        {"runs": [{"testcases": cases}]}))


def test_collect_maps_environ_to_registry_image(tmp_path, monkeypatch):
    _latest(tmp_path, "foo", "prod", [
        {"display_name": "Alpha %x=1 "
                         "~foo:normal+prgenv-gnu_26_9_v3_gh200_default",
         "result": "pass",
         "environ": "prgenv-gnu_26_9_v3_gh200_default",
         "filename": "/r/checks/microbenchmarks/alpha.py"},
        {"display_name": "Alpha %x=2 "
                         "~foo:normal+prgenv-gnu_26_9_v3_gh200_default",
         "result": "fail",
         "environ": "prgenv-gnu_26_9_v3_gh200_default",
         "filename": "/r/checks/microbenchmarks/alpha.py"},
        {"display_name": "Beta", "result": "pass", "environ": "builtin",
         "filename": "/r/checks/prgenv/beta.py"},
        {"display_name": "Gamma", "result": "pass",
         "environ": "cp2k_2026_1_v2_gh200_run",
         "filename": "/r/checks/apps/cp2k/gamma.py"},
    ])
    _inventory(monkeypatch, [
        {"name": "prgenv-gnu", "version": "26.9", "tag": "v3",
         "uarch": "gh200", "date": "2026-12-01 00:00:00"},
        {"name": "prgenv-gnu", "version": "24.11", "tag": "v1",
         "uarch": "gh200", "date": "2024-11-27 00:00:00"},
        {"name": "cp2k", "version": "2026.1", "tag": "v2",
         "uarch": "gh200", "date": "2026-06-08 00:00:00"},
        {"name": "vasp", "version": "v6.6.0", "tag": "v1",
         "uarch": "gh200", "date": "2026-04-02 00:00:00"},
    ])
    cov = uc.collect(["foo-prod:foo:production"], str(tmp_path))
    d = cov["systems"]["foo"]
    assert d["total_images"] == 4
    assert d["builtin"] == 1
    assert d["tests"] == ["Alpha", "Gamma"]
    assert d["test_groups"]["Alpha"] == "microbenchmarks"
    fams = {f["name"]: f for f in d["families"]}
    assert fams["prgenv-gnu"]["tested_version"] == "26.9:v3"
    assert fams["prgenv-gnu"]["latest_tested"] is True
    assert fams["prgenv-gnu"]["tests"] == {
        "Alpha": {"outcome": "fail", "cause": ""}}
    assert fams["prgenv-gnu"]["views"] == ["default"]
    assert fams["cp2k"]["tests"] == {
        "Gamma": {"outcome": "pass", "cause": ""}}
    assert fams["vasp"]["tests"] == {}
    assert fams["vasp"]["latest"] == "v6.6.0:v1"


def test_collect_keeps_registry_rows_without_report(tmp_path, monkeypatch):
    _inventory(monkeypatch, [
        {"name": "foo", "version": "1.0", "tag": "v1", "uarch": "zen2",
         "date": "2026-01-01 00:00:00"},
    ])
    cov = uc.collect(["foo-prod:foo:production"], str(tmp_path))
    d = cov["systems"]["foo"]
    assert d["tests"] == []
    assert d["families"][0]["tested_version"] == ""
    assert d["families"][0]["latest"] == "1.0:v1"


def test_collect_skips_system_without_registry(tmp_path, monkeypatch):
    _inventory(monkeypatch, [])
    assert uc.collect(["foo-prod:foo:production"], str(tmp_path)) == \
        {"systems": {}}


def test_uenv_payload_links_back_to_the_matrix(tmp_path):
    cov = {"systems": {"foo": {"families": [], "tests": [],
                               "test_groups": {}, "builtin": 0,
                               "total_images": 0, "tested_images": 0}}}
    payload = HtmlUenvRenderer().build_payload(
        cov, {"matrix_page": "index.html", "source_revision": "deadbeef"})
    assert payload["schema_version"] == 1
    assert payload["matrix_page"] == "index.html"
    assert payload["default_system"] == "foo"
    assert payload["systems"]["foo"]["families"] == []


def test_case_cause_reads_fail_reason_and_phase():
    assert uc.case_cause({"result": "pass"}) == ""
    assert uc.case_cause(
        {"fail_phase": "sanity", "fail_reason": "sanity error: boom\nmore"}) \
        == "sanity error: boom"
    assert uc.case_cause(
        {"fail_phase": "run",
         "fail_reason": "aborted due to ForceExitError"}) \
        == "aborted due to ForceExitError (run)"
    assert uc.case_cause({"fail_phase": "compile"}) == "phase: compile"
    assert uc.case_cause({"result": "fail_deps"}) == "dependency failed"
    assert uc.case_cause({"result": "skip"}) == "skipped"
    assert uc.case_cause({"result": "xfail"}) == "expected failure"


def test_collect_carries_case_cause(tmp_path, monkeypatch):
    _latest(tmp_path, "foo", "prod", [
        {"display_name": "Alpha", "result": "fail",
         "environ": "cp2k_2026_1_v2_gh200_run",
         "fail_phase": "sanity",
         "fail_reason": "sanity error: boom",
         "filename": "/r/checks/apps/x.py"},
        {"display_name": "Beta", "result": "pass",
         "environ": "cp2k_2026_1_v2_gh200_run",
         "filename": "/r/checks/apps/x.py"},
    ])
    _inventory(monkeypatch, [
        {"name": "cp2k", "version": "2026.1", "tag": "v2",
         "uarch": "gh200", "date": "2026-06-08 00:00:00"},
    ])
    cov = uc.collect(["foo-prod:foo:production"], str(tmp_path))
    fam = cov["systems"]["foo"]["families"][0]
    assert fam["tests"]["Alpha"] == {"outcome": "fail",
                                     "cause": "sanity error: boom"}
    assert fam["tests"]["Beta"] == {"outcome": "pass", "cause": ""}

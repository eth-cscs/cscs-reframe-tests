import json
import re

from reframe_reporter.html_renderer import HtmlMatrixRenderer
from reframe_reporter.matrix import build_matrix, base_test_name
from reframe_reporter.renderers import MatrixModeRenderer
from reframe_reporter.systems_meta import SYSTEMS, system_meta


def _item(name, path, target, tags=(), maint=(), descr=""):
    return {
        "kind": "check",
        "display_name": name,
        "hashcode": "abc",
        "file": f"/repo/checks/{path}",
        "description": descr,
        "tags": list(tags),
        "maintainers": list(maint),
        "target": target,
    }


TARGETS = ["a-prod:a:production", "a-maint:a:maintenance",
           "b-prod:b:production", "b-maint:b:maintenance"]

DATA = [
    _item("Foo_test", "apps/foo/foo.py", "a-prod:a:production",
          tags=["production", "uenv"], maint=["UE"], descr="Foo desc"),
    _item("Foo_test %x=1", "apps/foo/foo.py", "a-prod:a:production"),
    _item("Foo_test %x=2", "apps/foo/foo.py", "a-prod:a:production"),
    _item("Foo_test", "apps/foo/foo.py", "b-prod:b:production"),
    _item("Bar_test", "system/bar/bar.py", "a-maint:a:maintenance"),
    _item("Baz_test", "system/baz/baz.py", "b-maint:b:maintenance"),
]


def test_base_test_name_strips_params_and_prefix():
    assert base_test_name("Foo_test %x=1 %y=2") == "Foo_test"
    assert base_test_name("Uenv_foo") == "foo"
    assert base_test_name("CPE_foo") == "foo"


def test_base_test_name_only_strips_prefixes():
    assert base_test_name("MyUenv_test") == "MyUenv_test"
    assert base_test_name("FooCPE_bar") == "FooCPE_bar"
    assert base_test_name("Uenv_CPE_x") == "CPE_x"


def test_build_matrix_groups_rows_and_counts():
    m = build_matrix(DATA, TARGETS)
    assert m["labels"] == ["a-prod", "a-maint", "b-prod", "b-maint"]
    groups = {g["name"]: g for g in m["groups"]}
    assert set(groups) == {"apps/foo", "system/bar", "system/baz"}

    rows = groups["apps/foo"]["rows"]
    assert len(rows) == 1
    row = rows[0]
    assert row["name"] == "Foo_test"
    assert row["targets"] == ["a-prod", "b-prod"]
    assert len(row["variants"]) == 3
    assert row["tags"] == ["production", "uenv"]
    assert row["maintainers"] == ["UE"]
    assert row["description"] == "Foo desc"
    assert row["path"] == "checks/apps/foo/foo.py"

    assert m["counts"]["visible"]["a-prod"] == 1
    assert m["counts"]["visible"]["a-maint"] == 1
    assert m["counts"]["visible"]["b-prod"] == 1
    assert m["counts"]["visible"]["b-maint"] == 1
    assert m["counts"]["raw"]["a-prod"] == 3
    assert m["counts"]["raw"]["b-prod"] == 1


def test_md_and_html_agree_on_rows_and_totals(tmp_path):
    ctx = {"targets": TARGETS, "source_revision": "deadbeef"}
    md_path = tmp_path / "matrix.md"
    html_path = tmp_path / "matrix.html"
    MatrixModeRenderer().generate(DATA, md_path, ctx)
    HtmlMatrixRenderer().generate(DATA, html_path, ctx)

    md = md_path.read_text()
    html = html_path.read_text()

    md_rows = re.findall(r"^\| \[([^\]]+)\]", md, re.M)
    payload = json.loads(re.search(
        r'<script id="matrix-data" type="application/json">(.*?)</script>',
        html, re.S).group(1))
    html_rows = [r["name"] for g in payload["groups"] for r in g["rows"]]
    assert md_rows == html_rows

    for label in payload["counts"]["visible"]:
        assert f"| {label} |" in md
        assert payload["counts"]["visible"][label] == sum(
            1 for g in payload["groups"] for r in g["rows"]
            if label in r["targets"])

    # links are pinned to the manifest commit, never relative
    links = [r["file_link"] for g in payload["groups"] for r in g["rows"]]
    assert links and all(
        link.startswith(
            "https://github.com/eth-cscs/cscs-reframe-tests/blob/deadbeef/")
        for link in links)
    assert all(link.endswith("checks/apps/foo/foo.py")
               for link in links if "/apps/foo/" in link)


def test_html_payload_carries_system_metadata():
    ctx = {"targets": TARGETS}
    payload = HtmlMatrixRenderer().build_payload(DATA, ctx)
    assert payload["schema_version"] == 1
    assert set(payload["systems"]) == {"a", "b"}
    # unknown systems fall back to the safe default
    assert system_meta("a")["platform"] == "Other"
    assert payload["targets"][0]["system"] == "a"


def test_html_payload_carries_tags_and_tds_serves():
    ctx = {"targets": ["starlex-prod:starlex:production",
                       "daint-prod:daint:production"]}
    payload = HtmlMatrixRenderer().build_payload([], ctx)
    assert payload["systems"]["starlex"]["tags"] == ["tds"]
    assert "daint" in payload["systems"]["starlex"]["serves"]
    assert payload["systems"]["daint"]["tags"] == []
    assert payload["systems"]["daint"]["serves"] == []


def test_system_meta_covers_all_config_systems():
    nightly = ["daint", "eiger", "santis", "clariden", "starlex",
               "pilatus", "beverin", "bristen", "linard", "turnen",
               "pfaffen", "balfrin", "wildhorn", "tasna", "lys"]
    for s in nightly:
        assert s in SYSTEMS, f"missing metadata for {s}"
        assert SYSTEMS[s]["platform"] in ("HPCP", "MLP", "CWP", "TDS",
                                          "MCH", "Partner", "Other")
        assert isinstance(SYSTEMS[s]["uarch"], list)
        assert isinstance(SYSTEMS[s].get("tags", []), list)


def test_tds_tag_and_serves_consistency():
    for name, meta in SYSTEMS.items():
        tags = meta.get("tags", [])
        serves = meta.get("serves", [])
        if "tds" in tags:
            for target in serves:
                assert target in SYSTEMS, f"{name} serves unknown {target}"
                assert "tds" not in SYSTEMS[target].get("tags", []), (
                    f"{name} serves non-production {target}")
        else:
            assert not serves, f"non-TDS {name} should not have serves"
    # the ochami tag marks the OpenCHAMI-managed TDS hosts
    ochami = sorted(s for s, m in SYSTEMS.items()
                    if "ochami" in m.get("tags", []))
    assert ochami == ["pfaffen", "turnen"]


def test_tds_clusters_are_selectable_columns(tmp_path):
    """TDS-tagged systems are ordinary columns, not hidden behind a filter."""
    ctx = {"targets": ["starlex-prod:starlex:production",
                       "daint-prod:daint:production"]}
    out = tmp_path / "matrix.html"
    HtmlMatrixRenderer().generate([], out, ctx)
    page = out.read_text()
    # the old second-level filter gated columns on a separate flag; TDS
    # clusters must now be selected like any other cluster
    assert "if (isTds(s)) { return; }" not in page
    assert "applySelection" in page
    # TDS clusters are selected by the normal checkboxes, and the MDS
    # shortcut scopes to the selected platform's TDS
    assert "include TDS" in page
    assert "tdsServing" in page


def test_clone_of_marks_ochami_clones():
    payload = HtmlMatrixRenderer().build_payload(
        [], {"targets": ["turnen-prod:turnen:production",
                         "starlex-prod:starlex:production",
                         "pfaffen-prod:pfaffen:production",
                         "pilatus-prod:pilatus:production"]})
    assert payload["systems"]["turnen"]["clone_of"] == "starlex"
    assert payload["systems"]["pfaffen"]["clone_of"] == "pilatus"
    assert payload["systems"]["starlex"]["clone_of"] == ""
    # clones keep serving the production cluster of their stack
    assert payload["systems"]["turnen"]["serves"] == ["daint"]
    assert payload["systems"]["pfaffen"]["serves"] == ["eiger"]

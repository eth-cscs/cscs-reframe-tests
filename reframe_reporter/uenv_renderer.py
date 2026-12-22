"""Self-contained HTML uenv coverage view.

Written next to the matrix page (default ``uenv.html``) and linked from it:
the page embeds the uenv coverage payload as JSON and renders it with inline
vanilla JavaScript, so it works from disk, from GitHub Pages or as a CI
artifact with no server and no network.
"""

import datetime
import json
from pathlib import Path
from typing import Any, Dict

SCHEMA_VERSION = 1

_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ReFrame uenv coverage</title>
<style>
:root {
  --fg: #1b1f23;
  --muted: #57606a;
  --border: #d0d7de;
  --bg: #ffffff;
  --bg-alt: #f6f8fa;
  --accent: #0969da;
  --accent-bg: #ddf4ff;
  --yes: #1a7f37;
  --no: #cf222e;
  --warn: #bf8700;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  padding: 0 1.25rem 3rem;
  font: 15px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto,
        "Helvetica Neue", Arial, sans-serif;
  color: var(--fg);
  background: var(--bg);
}
header { padding: 1.25rem 0 0.4rem; }
h1 { font-size: 1.35rem; margin: 0 0 0.35rem; }
h1 a, .meta a { color: var(--accent); text-decoration: none; }
h1 a:hover, .meta a:hover { text-decoration: underline; }
.meta { color: var(--muted); font-size: 0.92rem; }
.controls {
  display: flex; flex-direction: column; gap: 0.45rem;
  padding: 0.6rem 0 0.75rem;
  border-bottom: 1px solid var(--border);
}
.controls .row {
  position: relative;
  display: flex; flex-wrap: wrap; align-items: center; gap: 0.35rem;
  padding-left: 5.4rem;
}
.controls .lbl {
  position: absolute; left: 0; top: 0.3rem;
  font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.05em;
  color: var(--muted);
}
.controls button {
  border: 1px solid var(--border); background: var(--bg); color: var(--fg);
  border-radius: 999px; padding: 0.18rem 0.68rem; font-size: 0.86rem;
  cursor: pointer; line-height: 1.4;
}
.controls button:hover { border-color: var(--accent); color: var(--accent); }
.controls button.active {
  background: var(--accent-bg); border-color: var(--accent);
  color: var(--accent); font-weight: 600;
}
.summary { margin: 0.75rem 0 0.4rem; font-size: 0.9rem; color: var(--muted); }
.summary b { color: var(--fg); }
.summary .sep { margin: 0 0.45rem; }
.empty { color: var(--muted); padding: 1.2rem 0; }
table {
  border-collapse: separate; border-spacing: 0;
  margin-top: 0.6rem; font-size: 0.95rem; width: 100%;
}
th, td {
  border-right: 1px solid var(--border);
  border-bottom: 1px solid var(--border);
  padding: 0.28rem 0.5rem;
  vertical-align: top;
}
thead th {
  position: sticky; top: 0; z-index: 5;
  background: var(--bg-alt);
  text-align: center; white-space: nowrap;
}
thead th.left { text-align: left; }
thead tr.sys th { height: 2rem; font-size: 1rem; }
thead th .sub { font-weight: 400; color: var(--muted); font-size: 0.78rem; }
tbody td.name { text-align: left; min-width: 13rem; }
tbody td.name .ver { color: var(--muted); font-size: 0.82rem; }
tbody tr.cat th {
  background: var(--bg-alt); text-align: left;
  font-weight: 600; font-size: 0.92rem;
}
tbody tr.cat th .pill {
  font-weight: 400; font-size: 0.8rem; color: var(--muted);
  margin-left: 0.4rem;
}
td.cell { text-align: center; }
td.cell.pass { color: var(--yes); font-weight: 600; }
td.cell.xfail { color: var(--warn); font-weight: 600; }
td.cell.skip { color: var(--muted); font-weight: 400; }
td.cell.fail, td.cell.abort { color: var(--no); font-weight: 600; }
td.cell.none { color: var(--muted); }
td.cell.untested { color: var(--muted); }
tbody td.cause { text-align: left; color: var(--muted); font-size: 0.86rem;
  max-width: 42rem; }
.dense td, .dense th { padding: 0.16rem 0.35rem; font-size: 0.86rem; }
.chips { margin: 0.1rem 0; }
.chips .secname {
  font-weight: 600; color: var(--muted); font-size: 0.8rem;
  text-transform: uppercase; letter-spacing: 0.03em; margin-right: 0.4rem;
}
.chips .chip { margin-right: 0.5rem; }
.legend {
  margin-top: 0.9rem; font-size: 0.84rem; color: var(--muted);
  display: flex; flex-wrap: wrap; align-items: center; gap: 0.9rem;
}
.legend .lbl {
  font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.05em;
}
.legend .item { display: inline-flex; align-items: center; gap: 0.25rem; }
.legend .sym { font-weight: 600; font-size: 1rem; }
.legend .sym.pass { color: var(--yes); }
.legend .sym.fail, .legend .sym.abort { color: var(--no); }
.legend .sym.xfail { color: var(--warn); }
.legend .sym.skip, .legend .sym.none { color: var(--muted); }
</style>
</head>
<body>
<header>
  <h1>ReFrame uenv coverage</h1>
  <div class="meta" id="meta"></div>
</header>
<div class="controls" id="controls"></div>
<div class="summary" id="summary"></div>
<main id="root"></main>
<div class="legend" id="legend"></div>
<script id="uenv-data" type="application/json">__PAYLOAD__</script>
<script>
(function () {
  'use strict';
  var payload = JSON.parse(document.getElementById('uenv-data').textContent);
  var systemsData = payload.systems || {};
  var systems = Object.keys(systemsData);
  var sysNow = payload.default_system || systems[0] || '';
  var view = 'summary';

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) { n.className = cls; }
    if (text !== undefined) { n.textContent = text; }
    return n;
  }

  function esc(s) {
    return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function metaHtml() {
    var parts = [];
    parts.push('Generated ' + esc(payload.generated));
    if (payload.source_revision) {
      parts.push('Source <a href="' + esc(payload.source_url) +
        '" target="_blank" rel="noopener">' +
        esc(payload.source_revision.slice(0, 12)) + '</a>');
    }
    if (payload.matrix_page) {
      parts.push('<a href="' + esc(payload.matrix_page) +
        '">Cluster coverage matrix &rarr;</a>');
    }
    return parts.join(' &middot; ');
  }

  function nTests(f) { return Object.keys(f.tests || {}).length; }

  function outcomeOf(rec) {
    if (typeof rec === 'string') { return rec; }
    return (rec && rec.outcome) || 'pass';
  }

  function causeOf(rec) {
    if (!rec || typeof rec === 'string') { return ''; }
    return rec.cause || '';
  }

  function buildControls() {
    var c = document.getElementById('controls');
    c.innerHTML = '';
    var r1 = el('div', 'row');
    r1.appendChild(el('span', 'lbl', 'vCluster'));
    systems.forEach(function (s) {
      var b = el('button', s === sysNow ? 'active' : null, s);
      b.type = 'button';
      b.title = s + ': ' + (systemsData[s].total_images || 0) +
        ' images, ' + (systemsData[s].families || []).length + ' families';
      b.addEventListener('click', function () { sysNow = s; render(); });
      r1.appendChild(b);
    });
    c.appendChild(r1);

    var r2 = el('div', 'row');
    r2.appendChild(el('span', 'lbl', 'View'));
    [['summary', 'summary (uenv \\u2192 tests)'],
     ['grid', 'grid (test \\u2192 uenv)'],
     ['detail',
      'detail (test \\u2192 outcome + cause)']].forEach(function (p) {
      var b = el('button', view === p[0] ? 'active' : null, p[1]);
      b.type = 'button';
      b.addEventListener('click', function () { view = p[0]; render(); });
      r2.appendChild(b);
    });
    c.appendChild(r2);
  }

  function renderSummary(d) {
    var root = document.getElementById('root');
    root.innerHTML = '';
    var table = el('table', 'dense');
    var thead = el('thead');
    var tr = el('tr', 'sys');
    tr.appendChild(el('th', 'left', 'uenv (family)'));
    var th1 = el('th', null, 'registry');
    th1.appendChild(el('div', 'sub', 'versions \\u00b7 newest image'));
    tr.appendChild(th1);
    var th2 = el('th', null, 'tested?');
    th2.appendChild(el('div', 'sub', 'image in the run'));
    tr.appendChild(th2);
    var th3 = el('th', null, 'tests');
    th3.appendChild(el('div', 'sub', 'exercised'));
    tr.appendChild(th3);
    var th4 = el('th', null, 'outcome');
    th4.appendChild(el('div', 'sub', 'worst per test'));
    tr.appendChild(th4);
    thead.appendChild(tr);
    table.appendChild(thead);

    var tbody = el('tbody');
    var fams = (d.families || []).slice().sort(function (a, b) {
      var ta = nTests(a), tb = nTests(b);
      if (!!ta !== !!tb) { return ta ? -1 : 1; }
      return a.name < b.name ? -1 : a.name > b.name ? 1 : 0;
    });
    var sepDone = false;
    fams.forEach(function (f) {
      var n = nTests(f);
      if (!n && !sepDone && fams.some(nTests)) {
        sepDone = true;
        var sep = el('tr', 'cat');
        var sth = el('th', null,
                     'register present, not exercised by any test');
        sth.colSpan = 5;
        sep.appendChild(sth);
        tbody.appendChild(sep);
      }
      var tr = el('tr');
      tr.appendChild(el('td', 'name', f.name));

      var tdV = el('td', 'cell none', f.versions + ' \\u00b7 ' + f.latest);
      tdV.title = 'newest image ' + f.latest + ' (' + f.latest_date + ')';
      tr.appendChild(tdV);

      var tdT = el('td', 'cell ' + (n ? 'pass' : 'none'));
      if (n) {
        tdT.textContent = f.tested_version;
        tdT.title = (f.views && f.views.length)
          ? 'views: ' + f.views.join(', ') : '';
      } else {
        tdT.textContent = '\\u2013';
      }
      tr.appendChild(tdT);

      tr.appendChild(el('td', 'cell' + (n ? '' : ' untested'), String(n)));

      var tdO = el('td', 'cell');
      if (n) {
        var counts = {};
        Object.keys(f.tests).forEach(function (t) {
          var o = outcomeOf(f.tests[t]);
          counts[o] = (counts[o] || 0) + 1;
        });
        Object.keys(counts).sort(function (a, b) {
          return counts[b] - counts[a];
        }).forEach(function (o, ix) {
          if (ix) { tdO.appendChild(document.createTextNode(' ')); }
          var s = el('span', 'cell ' + o, counts[o] + ' ' + o);
          s.title = counts[o] + ' test(s) ' + o;
          tdO.appendChild(s);
        });
      }
      tr.appendChild(tdO);
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    root.appendChild(table);
  }

  var GLYPH = {pass: '\\u2713', fail: '\\u2717', abort: '\\u2717',
               xfail: '\\u26a0', skip: '\\u2298'};

  function renderGrid(d) {
    var root = document.getElementById('root');
    root.innerHTML = '';
    var tested = (d.families || []).filter(function (f) {
      return nTests(f);
    });
    var table = el('table', 'dense');
    var thead = el('thead');
    var tr = el('tr', 'sys');
    tr.appendChild(el('th', 'left', 'test'));
    tested.forEach(function (f) {
      var th = el('th', null, f.name);
      th.appendChild(el('div', 'sub', f.tested_version));
      tr.appendChild(th);
    });
    thead.appendChild(tr);
    table.appendChild(thead);

    var tbody = el('tbody');
    var bySec = {};
    (d.tests || []).forEach(function (t) {
      var g = (d.test_groups || {})[t] || 'other';
      (bySec[g] = bySec[g] || []).push(t);
    });
    Object.keys(bySec).sort().forEach(function (g) {
      var sec = el('tr', 'cat');
      var th = el('th', null, g);
      th.colSpan = tested.length + 1;
      sec.appendChild(th);
      tbody.appendChild(sec);
      bySec[g].forEach(function (t) {
        var tr = el('tr');
        tr.appendChild(el('td', 'name', t));
        tested.forEach(function (f) {
          var rec = (f.tests || {})[t];
          var o = rec ? outcomeOf(rec) : '';
          var cell = el('td', 'cell ' + (o || 'none'),
            o ? (GLYPH[o] || '\\u2713') : '\\u00b7');
          cell.title = t + ' \\u2014 ' + f.name +
            (o ? ': ' + o : ': not exercised') +
            (causeOf(rec) ? ' \\u2014 ' + causeOf(rec) : '');
          tr.appendChild(cell);
        });
        tbody.appendChild(tr);
      });
    });
    table.appendChild(tbody);
    root.appendChild(table);
  }

  function renderDetail(d) {
    var root = document.getElementById('root');
    root.innerHTML = '';
    var tested = (d.families || []).filter(function (f) {
      return nTests(f);
    });
    var rows = [];
    tested.forEach(function (f) {
      Object.keys(f.tests || {}).forEach(function (t) {
        var rec = f.tests[t];
        rows.push({
          test: t,
          group: (d.test_groups || {})[t] || 'other',
          uenv: f.name,
          image: f.tested_version,
          outcome: outcomeOf(rec),
          cause: causeOf(rec)
        });
      });
    });
    rows.sort(function (a, b) {
      if (a.group !== b.group) { return a.group < b.group ? -1 : 1; }
      if (a.test !== b.test) { return a.test < b.test ? -1 : 1; }
      return a.uenv < b.uenv ? -1 : a.uenv > b.uenv ? 1 : 0;
    });

    var table = el('table', 'dense');
    var thead = el('thead');
    var tr = el('tr', 'sys');
    tr.appendChild(el('th', 'left', 'test'));
    tr.appendChild(el('th', 'left', 'uenv'));
    tr.appendChild(el('th', null, 'outcome'));
    tr.appendChild(el('th', 'left', 'cause (from the latest run)'));
    thead.appendChild(tr);
    table.appendChild(thead);

    var tbody = el('tbody');
    var curGroup = null;
    rows.forEach(function (r) {
      if (r.group !== curGroup) {
        curGroup = r.group;
        var sec = el('tr', 'cat');
        var th = el('th', null, r.group);
        th.colSpan = 4;
        sec.appendChild(th);
        tbody.appendChild(sec);
      }
      var tr = el('tr');
      tr.appendChild(el('td', 'name', r.test));
      var tdU = el('td', 'name');
      tdU.appendChild(document.createTextNode(r.uenv));
      tdU.appendChild(el('div', 'ver', r.image));
      tr.appendChild(tdU);
      var tdO = el('td', 'cell ' + r.outcome);
      tdO.textContent = (GLYPH[r.outcome] || '') + ' ' + r.outcome;
      tr.appendChild(tdO);
      tr.appendChild(el('td', 'cause', r.cause || '\u2013'));
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    root.appendChild(table);
  }

  function renderLegend() {
    var lg = document.getElementById('legend');
    lg.innerHTML = '';
    lg.appendChild(el('span', 'lbl', 'Legend'));
    [['\\u2713', 'pass', 'passes in the latest run'],
     ['\\u2717', 'fail', 'fails or aborts'],
     ['\\u26a0', 'xfail', 'expected failure'],
     ['\\u2298', 'skip', 'skipped'],
     ['\\u00b7', 'none', 'test not exercised with this uenv']]
      .forEach(function (it) {
      var sp = el('span', 'item');
      sp.appendChild(el('span', 'sym ' + it[1], it[0]));
      sp.appendChild(el('span', '', it[2]));
      lg.appendChild(sp);
    });
  }

  function render() {
    buildControls();
    var d = systemsData[sysNow];
    var s = document.getElementById('summary');
    s.innerHTML = '';
    if (!d) {
      s.textContent = 'No uenv data.';
      renderLegend();
      return;
    }
    var tested = (d.families || []).filter(function (f) { return nTests(f); });
    var latestTested = (d.families || []).filter(function (f) {
      return f.latest_tested;
    });
    var parts = [
      ['images in registry', d.total_images],
      ['uenv families', (d.families || []).length],
      ['exercised by tests', tested.length],
      ['newest image tested', latestTested.length],
      ['tests in view', (d.tests || []).length],
      ['builtin-only tests', d.builtin],
    ];
    parts.forEach(function (p, ix) {
      if (ix) { s.appendChild(el('span', 'sep', '\\u00b7')); }
      s.appendChild(document.createTextNode(p[0] + ' '));
      s.appendChild(el('b', null, String(p[1])));
    });

    if (view === 'grid') { renderGrid(d); }
    else if (view === 'detail') { renderDetail(d); }
    else { renderSummary(d); }
    renderLegend();
  }

  document.getElementById('meta').innerHTML = metaHtml();
  render();
})();
</script>
</body>
</html>
"""


class HtmlUenvRenderer:
    """Render the uenv coverage view as a self-contained HTML file."""

    def build_payload(self, coverage: Dict[str, Any],
                      context: Dict[str, Any]) -> Dict[str, Any]:
        systems = dict(coverage.get("systems") or {})
        source_revision = context.get("source_revision") or ""
        source_url = ""
        if source_revision:
            source_url = ("https://github.com/eth-cscs/cscs-reframe-tests/"
                          f"commit/{source_revision}")
        default_system = context.get("default_system") or ""
        if not default_system and systems:
            # targets are ordered: keep the first of the pipeline order
            default_system = next(iter(systems))
        return {
            "schema_version": SCHEMA_VERSION,
            "generated": context.get("generated") or
            datetime.datetime.now().astimezone().strftime(
                "%Y-%m-%d %H:%M:%S %z"),
            "source_revision": source_revision,
            "source_url": source_url,
            "matrix_page": context.get("matrix_page") or "index.html",
            "default_system": default_system,
            "systems": systems,
        }

    def generate(self, coverage: Dict[str, Any], path: Path,
                 context: Dict[str, Any]) -> None:
        payload = self.build_payload(coverage, context)
        body = json.dumps(payload, ensure_ascii=False)
        body = body.replace("</", "<\\/")
        page = _TEMPLATE.replace("__PAYLOAD__", body)
        with open(path, "w", encoding="utf-8") as f:
            f.write(page)

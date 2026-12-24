"""Self-contained HTML coverage-matrix renderer.

The page embeds the full matrix payload as JSON and renders the table with
inline vanilla JavaScript. No external requests are made: it works from a
local file, from GitHub Pages, or as a CI artifact.
"""

import datetime
import json
from pathlib import Path
from typing import Dict, Any, List

from .matrix import build_matrix, target_label, target_mode, target_system
from .systems_meta import SYSTEMS, PLATFORMS, system_meta
from .renderers import ReportGenerator


SCHEMA_VERSION = 1


_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ReFrame test coverage matrix</title>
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
.meta { color: var(--muted); font-size: 0.92rem; }
.meta a { color: var(--accent); }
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
.controls .sep {
  width: 1px; align-self: stretch; background: var(--border);
  margin: 0 0.35rem;
}
label.chk {
  display: inline-flex; align-items: center; gap: 0.3rem;
  border: 1px solid var(--border); border-radius: 4px;
  padding: 0.1rem 0.45rem; font-size: 0.86rem; cursor: pointer;
  background: var(--bg);
}
label.chk input { margin: 0; }
label.chk .plat { color: var(--muted); font-size: 0.78rem; }
label.chk .badge {
  font-size: 0.7rem; text-transform: uppercase; letter-spacing: 0.03em;
  border: 1px solid var(--border); border-radius: 3px; padding: 0 0.2rem;
  color: var(--muted); background: var(--bg-alt);
}
label.chk .badge.ochami { border-color: #8250df; color: #8250df; }
label.chk .badge.tds { border-color: #bf8700; color: #bf8700; }
.controls .tds-row { padding-left: 5.4rem; }
.controls .tds-row .tds-lbl {
  font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.05em;
  color: var(--muted);
}
button.toggle-tds.active {
  background: var(--accent-bg); border-color: var(--accent);
  color: var(--accent); font-weight: 600;
}
table {
  border-collapse: separate; border-spacing: 0;
  margin-top: 0.75rem; font-size: 0.96rem;
  width: 100%;
}
th, td {
  border-right: 1px solid var(--border);
  border-bottom: 1px solid var(--border);
  padding: 0.28rem 0.5rem;
  vertical-align: top;
}
thead th {
  position: sticky; z-index: 5;
  background: var(--bg-alt);
  text-align: center; white-space: nowrap;
}
thead tr.sys th { top: 0; height: 2rem; font-size: 1.02rem; }
thead tr.mode th { top: 2rem; font-weight: 500; font-size: 0.84rem;
  color: var(--muted); }
thead th.name-col {
  text-align: left; min-width: 22rem; left: 0; z-index: 7;
  background: var(--bg-alt);
}
thead th .sub { font-weight: 400; color: var(--muted); font-size: 0.78rem; }
thead th .cnt { font-weight: 400; color: var(--muted); font-size: 0.76rem; }
tbody tr.cat th {
  background: var(--bg-alt); text-align: left;
  font-weight: 600; font-size: 0.95rem;
}
tbody tr.cat.collapsed th { color: var(--muted); font-weight: 500; }
tbody tr.cat th .cat-toggle {
  font-weight: 400; font-size: 0.82rem; color: var(--muted);
  margin-left: 0.5rem; cursor: pointer; user-select: none;
}
tbody tr.cat th .cat-toggle:hover { color: var(--accent); }
tbody td.name {
  font-size: 1.04rem;
  position: sticky; left: 0; background: var(--bg);
  min-width: 22rem; max-width: 34rem; z-index: 2;
  text-align: left;
}
tbody td.name a { color: var(--accent); text-decoration: none; }
tbody td.name a:hover { text-decoration: underline; }
tbody td.cell { text-align: center; color: var(--yes); font-weight: 600; }
tbody td.cell.no { color: var(--no); font-weight: 400; opacity: 0.45; }
tbody td.cell.res-pass { color: var(--yes); }
tbody td.cell.res-fail { color: var(--no); }
tbody td.cell.res-xfail { color: #bf8700; }
tbody td.cell.res-skip { color: var(--muted); font-weight: 400; }
tbody td.cell.res-abort { color: var(--no); font-weight: 400; }
tbody td.cell.res-none { color: var(--muted); font-weight: 400; opacity: 0.5; }
.tags .rtag { font-size: 0.7rem; border: 1px solid var(--border);
  border-radius: 3px; padding: 0 0.25rem; }
.tags .rtag.pass { color: var(--yes); border-color: var(--yes); }
.tags .rtag.fail { color: var(--no); border-color: var(--no); }
.tags .rtag.xfail { color: #bf8700; border-color: #bf8700; }
.tags .rtag.skip { color: var(--muted); }
.variants { margin-top: 0.15rem; color: var(--muted); font-size: 0.9rem; }
.variants summary { cursor: pointer; }
.variants ul { margin: 0.2rem 0 0; padding-left: 1.1rem; }
.tags { margin-top: 0.2rem; display: flex; flex-wrap: wrap; gap: 0.2rem; }
.tag {
  font-size: 0.82rem; color: var(--muted);
  background: var(--bg-alt); border: 1px solid var(--border);
  border-radius: 3px; padding: 0 0.25rem;
}
.desc { color: var(--muted); font-size: 0.92rem; margin-top: 0.12rem;
        white-space: normal; }
tfoot th, tfoot td { background: var(--bg-alt); font-weight: 600;
  position: sticky; z-index: 3; }
tfoot tr.legend-row td {
  bottom: 0; background: var(--bg); border-top: 1px solid var(--border);
  padding: 0.2rem 0.5rem; text-align: left; font-weight: 400;
}
.empty { color: var(--muted); padding: 1.2rem 0; }
.legend {
  display: flex; flex-wrap: wrap; align-items: center; gap: 0.9rem;
  font-size: 0.84rem; color: var(--muted);
}
.legend .lbl {
  font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.05em;
}
.legend .item { display: inline-flex; align-items: center; gap: 0.25rem; }
.legend .sym { font-weight: 600; font-size: 1rem; }
.legend .sym.pass { color: var(--yes); }
.legend .sym.fail { color: var(--no); }
.legend .sym.xfail { color: #bf8700; }
.legend .sym.skip, .legend .sym.none { color: var(--muted); }
.legend .sym.no { color: var(--no); font-weight: 400; opacity: 0.45; }
</style>
</head>
<body>
<header>
  <h1>ReFrame test coverage matrix</h1>
  <div class="meta" id="meta"></div>
</header>
<div class="controls" id="controls"></div>
<main id="matrix"></main>
<script id="matrix-data" type="application/json">__PAYLOAD__</script>
<script>
(function () {
  'use strict';
  var payload = JSON.parse(document.getElementById('matrix-data').textContent);
  var targets = payload.targets;
  var systemList = [];
  targets.forEach(function (t) {
    if (systemList.indexOf(t.system) < 0) { systemList.push(t.system); }
  });

  var state = {
    selected: {},
    mode: 'all',
    includeTds: false,
    expanded: {},
    resultMode: (payload.results && Object.keys(payload.results).length)
      ? 'results' : 'eligibility'
  };
  systemList.forEach(function (s) { state.selected[s] = true; });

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
    if (payload.uenv_page) {
      parts.push('<a href="' + esc(payload.uenv_page) +
        '\">uenv coverage &rarr;</a>');
    }
    var rows = payload.groups.reduce(function (n, g) {
      return n + g.rows.length;
    }, 0);
    parts.push(rows + ' grouped tests');
    parts.push(systemList.length + ' clusters');
    return parts.join(' &middot; ');
  }

  function selectionEquals(pred) {
    return systemList.every(function (s) {
      return !!state.selected[s] === !!pred(s);
    });
  }

  function platformOf(s) {
    return (payload.systems[s] || {}).platform || 'Other';
  }

  function uarchOf(s) {
    return (payload.systems[s] || {}).uarch || [];
  }

  function tagsOf(s) {
    return (payload.systems[s] || {}).tags || [];
  }

  function servesOf(s) {
    return (payload.systems[s] || {}).serves || [];
  }

  function cloneOf(s) {
    return (payload.systems[s] || {}).clone_of || '';
  }

  function isTds(s) {
    return tagsOf(s).indexOf('tds') >= 0;
  }

  // TDS vClusters validating any of the given production clusters
  function tdsServing(prods) {
    return tdsClusters().filter(function (s) {
      var serves = servesOf(s);
      if (!serves.length) { return false; }
      return serves.some(function (x) { return prods.indexOf(x) >= 0; });
    });
  }

  function prodSelection() {
    return systemList.filter(function (s) {
      return state.selected[s] && !isTds(s);
    });
  }

  function tdsShortcutOn() {
    var rel = tdsServing(prodSelection());
    return rel.length > 0 && rel.every(function (s) {
      return !!state.selected[s];
    });
  }

  // column order: production cluster, then the TDS validating it, with
  // clones placed right after their original
  function orderSystems(selAll) {
    var sel = [];
    selAll.forEach(function (s) {
      if (sel.indexOf(s) < 0) { sel.push(s); }
    });
    var out = [];
    var done = {};
    function push(s) {
      if (done[s] || sel.indexOf(s) < 0) { return; }
      out.push(s); done[s] = true;
    }
    function pushClones(s) {
      sel.forEach(function (x) {
        if (cloneOf(x) === s) { push(x); }
      });
    }
    function anchorTds(p) {
      return sel.filter(function (t) {
        if (!isTds(t) || cloneOf(t)) { return false; }
        var serves = servesOf(t).filter(function (x) {
          return sel.indexOf(x) >= 0 && !isTds(x);
        });
        return serves.length && serves[0] === p;
      });
    }
    sel.forEach(function (p) {
      if (isTds(p)) { return; }
      push(p);
      pushClones(p);
      anchorTds(p).forEach(function (t) {
        push(t);
        pushClones(t);
      });
    });
    sel.forEach(function (t) {
      if (!isTds(t) || cloneOf(t)) { return; }
      push(t);
      pushClones(t);
    });
    sel.forEach(function (s) { push(s); });
    return out;
  }

  function prodClusters() {
    return systemList.filter(function (s) { return !isTds(s); });
  }

  function tdsClusters() {
    return systemList.filter(function (s) { return isTds(s); });
  }


  function applySelection(pick) {
    systemList.forEach(function (s) { state.selected[s] = !!pick[s]; });
  }

  function buildControls() {
    var c = document.getElementById('controls');
    c.innerHTML = '';

    // Row 1: platform presets + uarch presets
    var r1 = el('div', 'row');
    r1.appendChild(el('span', 'lbl', 'Presets'));
    var allOn = systemList.length > 0 && systemList.every(function (s) {
      return state.selected[s];
    });
    var allBtn = el('button', allOn ? 'active' : null, 'All');
    allBtn.type = 'button';
    allBtn.title = 'Show all clusters';
    allBtn.addEventListener('click', function () {
      var pick = {};
      systemList.forEach(function (s) { pick[s] = true; });
      applySelection(pick);
      state.includeTds = true;
      render();
    });
    r1.appendChild(allBtn);

    var noneBtn = el('button', null, 'None');
    noneBtn.type = 'button';
    noneBtn.title = 'Hide all clusters';
    noneBtn.addEventListener('click', function () {
      applySelection({});
      render();
    });
    r1.appendChild(noneBtn);

    var platforms = {};
    systemList.forEach(function (s) { platforms[platformOf(s)] = true; });
    Object.keys(platforms).sort().forEach(function (p) {
      var pred = (p === 'TDS')
        ? function (s) { return isTds(s); }
        : function (s) { return platformOf(s) === p && !isTds(s); };
      var members = systemList.filter(pred);
      var on = (p === 'TDS')
        ? selectionEquals(pred)
        : prodClusters().every(function (s) {
            return !!state.selected[s] === !!pred(s);
          });
      var b = el('button', on ? 'active' : null,
        (payload.platforms[p] || p));
      b.type = 'button';
      b.title = (p === 'TDS' ? 'Show all TDS-tagged clusters: '
        : 'Show only ' + p + ': ') + members.join(', ');
      b.addEventListener('click', function () {
        var pick = {};
        members.forEach(function (s) { pick[s] = true; });
        if (p !== 'TDS' && state.includeTds) {
          tdsServing(members).forEach(function (s) { pick[s] = true; });
        }
        if (p === 'TDS') { state.includeTds = false; }
        applySelection(pick);
        render();
      });
      r1.appendChild(b);
    });

    c.appendChild(r1);

    // Row 2: uarch presets + include-TDS toggle
    var ru = el('div', 'row');
    ru.appendChild(el('span', 'lbl', 'uarch'));
    var uarchs = {};
    systemList.forEach(function (s) {
      uarchOf(s).forEach(function (u) { uarchs[u] = true; });
    });
    Object.keys(uarchs).sort().forEach(function (u) {
      var pred = function (s) { return uarchOf(s).indexOf(u) >= 0; };
      var members = systemList.filter(pred);
      var on = selectionEquals(pred);
      var b = el('button', on ? 'active' : null, u);
      b.type = 'button';
      b.title = 'Show only ' + u + ': ' + members.join(', ');
      b.addEventListener('click', function () {
        var pick = {};
        members.forEach(function (s) { pick[s] = true; });
        applySelection(pick);
        render();
      });
      ru.appendChild(b);
    });

    // include-TDS shortcut: shows the TDS validating the selected
    // production clusters (and their clones); with no production cluster
    // selected it toggles every TDS-tagged cluster
    var tdsAvail = tdsClusters();
    if (tdsAvail.length) {
      ru.appendChild(el('span', 'sep'));
      var tdsOn = tdsShortcutOn();
      var relTds = tdsServing(prodSelection());
      var tdsBtn = el('button', 'toggle-tds' +
        (tdsOn ? ' active' : ''),
        'include TDS' + (tdsOn ? ' \\u2713' : ''));
      tdsBtn.type = 'button';
      tdsBtn.title = (relTds.length
        ? 'Select the TDS validating the selected clusters: '
        : 'Select or clear every TDS cluster: ') +
        (relTds.length ? relTds : tdsAvail).join(', ');
      tdsBtn.addEventListener('click', function () {
        var pick = {};
        systemList.forEach(function (s) {
          pick[s] = !!state.selected[s];
        });
        if (tdsOn) {
          tdsAvail.forEach(function (s) { pick[s] = false; });
          state.includeTds = false;
        } else if (relTds.length) {
          tdsAvail.forEach(function (s) { pick[s] = false; });
          relTds.forEach(function (s) { pick[s] = true; });
          state.includeTds = true;
        } else {
          tdsAvail.forEach(function (s) { pick[s] = true; });
          state.includeTds = true;
        }
        applySelection(pick);
        render();
      });
      ru.appendChild(tdsBtn);
    }
    c.appendChild(ru);

    // Row 3: cluster checkboxes (TDS hosts included, annotated)
    var r2 = el('div', 'row');
    r2.appendChild(el('span', 'lbl', 'Clusters'));
    systemList.forEach(function (s) {
      var lbl = el('label', 'chk');
      var cb = document.createElement('input');
      cb.type = 'checkbox';
      cb.checked = !!state.selected[s];
      cb.addEventListener('change', function () {
        state.selected[s] = cb.checked;
        render();
      });
      lbl.appendChild(cb);
      lbl.appendChild(document.createTextNode(s));
      var metaTxt = platformOf(s) + (uarchOf(s).length
        ? ' \\u00b7 ' + uarchOf(s).join(',') : '');
      if (isTds(s)) {
        if (cloneOf(s)) {
          metaTxt = 'clone of ' + cloneOf(s);
        } else if (servesOf(s).length) {
          metaTxt = '\\u2192 ' + servesOf(s).join(',');
        }
      }
      var meta = el('span', 'plat', metaTxt);
      lbl.appendChild(meta);
      if (isTds(s)) {
        tagsOf(s).forEach(function (t) {
          lbl.appendChild(el('span', 'badge ' + t, t));
        });
      }
      lbl.title = s + ': ' + (isTds(s) ? 'TDS' + (servesOf(s).length
        ? ' for ' + servesOf(s).join(', ') : ' standalone') +
        (cloneOf(s) ? ' (' + cloneOf(s) + ' clone)' : '') + ', ' : '') +
        'platform ' + platformOf(s) + ', uarch ' +
        (uarchOf(s).join(', ') || 'n/a');
      r2.appendChild(lbl);
    });
    c.appendChild(r2);

    // Row 5: mode toggle
    var r4 = el('div', 'row');
    r4.appendChild(el('span', 'lbl', 'Mode'));
    [['all', 'both'], ['production', 'production only'],
     ['maintenance', 'maintenance only']].forEach(function (pair) {
      var b = el('button', state.mode === pair[0] ? 'active' : null,
                 pair[1]);
      b.type = 'button';
      b.title = pair[1] + ' columns';
      b.addEventListener('click', function () {
        state.mode = pair[0];
        render();
      });
      r4.appendChild(b);
    });

    c.appendChild(r4);

    // Row 6: result view toggle (eligibility vs latest run outcome)
    var r5 = el('div', 'row');
    r5.appendChild(el('span', 'lbl', 'Results'));
    if (payload.results && Object.keys(payload.results).length) {
      [['eligibility', 'eligibility only'],
       ['results', 'show results (last run)']]
        .forEach(function (pair) {
          var b = el('button', state.resultMode === pair[0] ? 'active' : null,
                     pair[1]);
          b.type = 'button';
          b.title = 'Switch between eligibility-only and latest-run results';
          b.addEventListener('click', function () {
            state.resultMode = pair[0];
            render();
          });
          r5.appendChild(b);
        });
    } else {
      r5.appendChild(el('span', 'plat', 'no result data'));
    }
    c.appendChild(r5);
  }

  function activeTargets() {
    return targets.filter(function (t) {
      if (!state.selected[t.system]) { return false; }
      if (state.mode !== 'all' && t.mode !== state.mode) { return false; }
      return true;
    });
  }

  var SEVERITY = {fail: 4, abort: 3, skip: 2, xfail: 1, pass: 0};

  function worstKey(counts) {
    var keys = Object.keys(counts || {}).filter(
      function (k) { return counts[k]; });
    if (!keys.length) { return null; }
    return keys.reduce(function (a, b) {
      return (SEVERITY[b] || 0) > (SEVERITY[a] || 0) ? b : a;
    });
  }

  var MODE_SHORT = { production: 'prod', maintenance: 'maint' };

  function render() {
    buildControls();
    var cols = activeTargets();
    var root = document.getElementById('matrix');
    root.innerHTML = '';
    if (cols.length === 0) {
      root.appendChild(el('div', 'empty',
        'Select at least one cluster to display the matrix.'));
      var lg0 = el('div', 'legend');
      lg0.id = 'legend';
      root.appendChild(lg0);
      renderLegend();
      return;
    }

    var colsBySystem = {};
    cols.forEach(function (t) {
      if (!colsBySystem[t.system]) { colsBySystem[t.system] = []; }
      colsBySystem[t.system].push(t);
    });
    var systemsOrder = orderSystems(Object.keys(colsBySystem));
    var orderedCols = [];
    systemsOrder.forEach(function (sys) {
      colsBySystem[sys].forEach(function (t) { orderedCols.push(t); });
    });

    var totals = {};
    cols.forEach(function (t) { totals[t.label] = 0; });
    payload.groups.forEach(function (group) {
      group.rows.forEach(function (row) {
        row.targets.forEach(function (l) {
          if (l in totals) { totals[l] += 1; }
        });
      });
    });

    var table = el('table');
    var thead = el('thead');

    var trSys = el('tr', 'sys');
    var thName = el('th', 'name-col', 'Test name');
    thName.rowSpan = 2;
    trSys.appendChild(thName);
    systemsOrder.forEach(function (sys) {
      var list = colsBySystem[sys];
      var th = el('th');
      th.colSpan = list.length;
      th.appendChild(document.createTextNode(sys));
      var meta = payload.systems[sys] || {};
      var bits = [];
      if (isTds(sys)) {
        bits.push('TDS');
      } else {
        bits.push(meta.platform || 'Other');
      }
      bits = bits.concat(meta.uarch || []);
      var sub = bits.join(' \\u00b7 ');
      if (sub) {
        th.appendChild(el('div', 'sub', sub));
      }
      var full = [sys];
      if (isTds(sys)) {
        full.push(meta.clone_of ? 'clone of ' + meta.clone_of
          : 'TDS for ' + (meta.serves || []).join(', '));
      }
      full.push((meta.uarch || []).join(', ') || 'n/a');
      th.title = full.join(' \\u2014 ');
      trSys.appendChild(th);
    });
    thead.appendChild(trSys);

    var trMode = el('tr', 'mode');
    orderedCols.forEach(function (t) {
      var th = el('th');
      th.textContent = MODE_SHORT[t.mode] || t.mode;
      th.title = t.label + ' (' + t.mode + ')';
      th.appendChild(el('div', 'cnt', String(totals[t.label])));
      trMode.appendChild(th);
    });
    thead.appendChild(trMode);
    table.appendChild(thead);

    var tbody = el('tbody');
    payload.groups.forEach(function (group) {
      var visibleRows = group.rows.filter(function (row) {
        return row.targets.some(function (l) { return l in totals; });
      });
      var isEmpty = visibleRows.length === 0;
      var expanded = !!state.expanded[group.name];
      var rowsToRender = (isEmpty && !expanded) ? [] : group.rows;

      var catTr = el('tr', 'cat' + (isEmpty ? ' collapsed' : ''));
      var catTh = el('th', null, group.name);
      catTh.colSpan = cols.length + 1;
      if (isEmpty) {
        var tgl = el('span', 'cat-toggle',
          rowsToRender.length ? 'hide ' + group.rows.length + ' tests'
                              : 'no tests in view \u00b7 show ' +
                                group.rows.length);
        tgl.title = 'Toggle this section';
        tgl.addEventListener('click', function (ev) {
          ev.stopPropagation();
          state.expanded[group.name] = !expanded;
          render();
        });
        catTh.appendChild(tgl);
      }
      catTr.appendChild(catTh);
      tbody.appendChild(catTr);

      rowsToRender.forEach(function (row) {
        var tr = el('tr');
        var td = el('td', 'name');
        if (row.file_link) {
          var a = el('a', null, row.name);
          a.href = row.file_link;
          a.target = '_blank';
          a.rel = 'noopener';
          td.appendChild(a);
        } else {
          td.appendChild(document.createTextNode(row.name));
        }
        if (row.description) {
          td.appendChild(el('div', 'desc', row.description));
        }
        if (row.variants.length > 1) {
          var det = el('details', 'variants');
          det.appendChild(el('summary', null,
            row.variants.length + ' variants'));
          var ul = el('ul');
          row.variants.forEach(function (v) {
            var txt = (v.params && v.params.length)
              ? v.params.join(' ') : '(default)';
            var li = el('li', null, txt);
            li.title = 'eligible on: ' + (v.targets.join(', ') || 'none');
            ul.appendChild(li);
          });
          det.appendChild(ul);
          td.appendChild(det);
        }
        if (row.tags && row.tags.length) {
          var tagWrap = el('div', 'tags');
          row.tags.forEach(function (t) {
            tagWrap.appendChild(el('span', 'tag', t));
          });
          td.appendChild(tagWrap);
        }
        tr.appendChild(td);

        var has = {};
        row.targets.forEach(function (l) { has[l] = true; });
        orderedCols.forEach(function (t) {
          var cell = el('td', 'cell');
          if (has[t.label]) {
            cell.textContent = '\\u2713';
          } else {
            cell.className = 'cell no';
            cell.textContent = '\\u2013';
          }
          cell.title = row.name + ' \\u2014 ' + t.label + ' (' +
            (has[t.label] ? 'eligible' : 'not eligible') + ')';

          if (state.resultMode === 'results' && has[t.label]) {
            var resFor = (payload.results || {})[t.label] || {rows: {}};
            var counts = resFor.rows[row.name];
            if (counts) {
              var glyph = {pass: '\\u2713', fail: '\\u2717',
                           xfail: '\\u26a0', skip: '\\u2298',
                           abort: '\\u2717'}[worstKey(counts)] || '?';
              cell.textContent = glyph;
              cell.className = 'cell res-' + worstKey(counts);
              cell.title += ' \\u2014 latest: ' + worstKey(counts) +
                ' (' + JSON.stringify(counts) + ')';
            } else {
              cell.className = 'cell res-none';
              cell.textContent = '\\u25cb';
              cell.title += ' \\u2014 no result yet';
            }
          }
          tr.appendChild(cell);
        });
        tbody.appendChild(tr);
      });
    });
    table.appendChild(tbody);

    var tfoot = el('tfoot');
    var ftr = el('tr', 'total-row');
    var fth = el('th', 'name-col',
      'TOTAL rows eligible per target');
    ftr.appendChild(fth);
    orderedCols.forEach(function (t) {
      ftr.appendChild(el('td', null, String(totals[t.label])));
    });
    tfoot.appendChild(ftr);

    // legend row, always visible at the very bottom
    var lgr = el('tr', 'legend-row');
    var lgd = el('td');
    lgd.colSpan = orderedCols.length + 1;
    var lg = el('div', 'legend');
    lg.id = 'legend';
    lgd.appendChild(lg);
    lgr.appendChild(lgd);
    tfoot.appendChild(lgr);

    table.appendChild(tfoot);

    root.appendChild(table);
    renderLegend();
    stackFooterRows(ftr, lgr);
  }

  // keep the TOTAL row sitting exactly on top of the legend row, whose
  // height changes with wrapping
  function stackFooterRows(totalRow, legendRow) {
    var apply = function () {
      var h = legendRow.getBoundingClientRect().height;
      Array.prototype.forEach.call(totalRow.children, function (c) {
        c.style.bottom = h + 'px';
      });
    };
    apply();
    if (!window.__footerResize) {
      window.__footerResize = true;
      window.addEventListener('resize', function () {
        var tr = document.querySelector('tfoot tr.total-row');
        var lr = document.querySelector('tfoot tr.legend-row');
        if (tr && lr) { stackFooterRows(tr, lr); }
      });
    }
  }

  function renderLegend() {
    var el0 = document.getElementById('legend');
    el0.innerHTML = '';
    el0.appendChild(el('span', 'lbl', 'Legend'));
    var items = [
      ['\u2713', 'pass', 'pass', 'eligible and passing in the latest run'],
      ['\u2717', 'fail', 'fail', 'eligible but failing or aborted ' +
        '(worst outcome wins)'],
      ['\u26a0', 'xfail', 'xfail', 'expected failure'],
      ['\u2298', 'skip', 'skip', 'skipped'],
      ['\u25cb', 'none', 'no result yet', 'eligible, no result recorded yet'],
      ['\u2013', 'no', 'not eligible', 'not eligible for this target'],
    ];
    items.forEach(function (it) {
      var sp = el('span', 'item');
      sp.appendChild(el('span', 'sym ' + it[1], it[0]));
      sp.appendChild(el('span', '', it[2]));
      sp.title = it[3];
      el0.appendChild(sp);
    });
    if (state.resultMode !== 'results') {
      el0.appendChild(el('span', 'plat',
        '(switch Results \u2192 show results (last run) to colour by ' +
        'outcome)'));
    }
  }

  document.getElementById('meta').innerHTML = metaHtml();
  render();
})();
</script>
</body>
</html>
"""


class HtmlMatrixRenderer(ReportGenerator):
    """Render the coverage matrix as a single self-contained HTML file."""

    def build_payload(self, data: List[Dict[str, Any]],
                      context: Dict[str, Any]) -> Dict[str, Any]:
        targets = context.get("targets", [])
        matrix = build_matrix(data, targets)

        results = context.get("results") or {}

        target_entries = []
        for entry in targets:
            system = target_system(entry)
            meta = system_meta(system)
            target_entries.append({
                "label": target_label(entry),
                "system": system,
                "mode": target_mode(entry),
                "platform": meta.get("platform", "Other"),
                "uarch": meta.get("uarch", []),
            })

        used_systems = {t["system"] for t in target_entries}
        systems_payload = {}
        for s in sorted(used_systems):
            m = SYSTEMS.get(s, system_meta(s))
            systems_payload[s] = {
                "platform": m.get("platform", "Other"),
                "uarch": list(m.get("uarch", [])),
                "tags": list(m.get("tags", [])),
                "serves": list(m.get("serves", [])),
                "clone_of": m.get("clone_of", ""),
            }

        source_revision = context.get("source_revision") or ""
        source_url = ""
        if source_revision:
            source_url = ("https://github.com/eth-cscs/cscs-reframe-tests/"
                          f"commit/{source_revision}")

        groups_payload = []
        for group in matrix["groups"]:
            rows_payload = []
            for row in group["rows"]:
                rows_payload.append({
                    "name": row["name"],
                    "path": row["path"],
                    "description": row["description"],
                    "tags": row["tags"],
                    "maintainers": row["maintainers"],
                    "targets": row["targets"],
                    "variants": row["variants"],
                    "file_link": self._file_link(row["path"],
                                                 source_revision),
                })
            groups_payload.append({
                "name": group["name"],
                "rows": rows_payload,
            })

        return {
            "schema_version": SCHEMA_VERSION,
            "generated": context.get("generated") or
            datetime.datetime.now().astimezone().strftime(
                "%Y-%m-%d %H:%M:%S %z"),
            "source_revision": source_revision,
            "source_url": source_url,
            "platforms": PLATFORMS,
            "systems": systems_payload,
            "targets": target_entries,
            "groups": groups_payload,
            "counts": matrix["counts"],
            "results": results,
            "uenv_page": context.get("uenv_page") or "",
        }

    @staticmethod
    def _file_link(rel_path: str, revision: str) -> str:
        if not rel_path or not revision:
            return ""
        return ("https://github.com/eth-cscs/cscs-reframe-tests/blob/"
                f"{revision}/{rel_path}")

    def generate(self, data: List[Dict[str, Any]], path: Path,
                 context: Dict[str, Any]) -> None:
        payload = self.build_payload(data, context)
        body = json.dumps(payload, ensure_ascii=False)
        body = body.replace("</", "<\\/")
        page = _TEMPLATE.replace("__PAYLOAD__", body)
        with open(path, "w", encoding="utf-8") as f:
            f.write(page)

#!/usr/bin/env python3
"""TDQ Archify Adapter Module.

Facade and CLI orchestration module for diagram generation, model bridge,
document binding, master bundle publishing, incremental registry portal sync,
standalone drill-down rendering, local loopback serve, status, and verification.

Strictly stdlib-only (+ sibling archify_* modules). Env: TDQ_LOG=0 disables stderr logs.
All functions have <= 50 lines and cyclomatic complexity <= 10.
"""
from __future__ import annotations

import argparse
import base64
import contextlib
import datetime
import gzip
import hashlib
import html
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unicodedata
import uuid
from pathlib import Path
from typing import Any

import archify_portal
import archify_registry
import utf8_io  # noqa: F401 - Force UTF-8 on entrypoints
from archify_artifacts import (
    BINDING_END,
    BINDING_START,
    _hash_file,
    _is_excluded,
    _is_within,
    bind_document,
    build_manifest,
    check_binding,
    check_manifest,
    document_digest,
    mark_stale,
    publish_bundle,
    source_fingerprint,
    spec_arch_digest,
)
from archify_delivery import (
    FinalizeResult,
    atomic_delivery,
    build_finalize_command,
    check_environment,
    execute_finalize,
    find_archify_root,
    get_archify_bin,
    open_artifact,
    run_finalize,
    serve_directory,
)
from archify_model import (
    VALID_COMPONENT_TYPES,
    VALID_EVIDENCE_KINDS,
    VALID_VIEW_TYPES,
    graph_coverage,
    graphify_to_archify,
    validate_model,
)

__all__ = [
    "BINDING_END",
    "BINDING_START",
    "VALID_COMPONENT_TYPES",
    "VALID_EVIDENCE_KINDS",
    "VALID_VIEW_TYPES",
    "FinalizeResult",
    "atomic_delivery",
    "bind_document",
    "build_finalize_command",
    "build_manifest",
    "check_binding",
    "check_environment",
    "check_manifest",
    "check_master_status",
    "document_digest",
    "execute_finalize",
    "find_archify_root",
    "get_archify_bin",
    "graph_coverage",
    "graphify_to_archify",
    "handle_bridge",
    "handle_check",
    "handle_open",
    "handle_render",
    "handle_scaffold",
    "handle_serve",
    "handle_status",
    "handle_sync_master",
    "handle_test_bridge",
    "handle_verify",
    "main",
    "mark_stale",
    "open_artifact",
    "publish_bundle",
    "render_hologram_html",
    "render_inline_widget_html",
    "run_finalize",
    "scaffold_from_spec",
    "serve_directory",
    "source_fingerprint",
    "spec_arch_digest",
    "sync_master",
    "test_bridge",
    "validate_hologram_data",
    "validate_hologram_html",
    "validate_inline_widget_html",
    "validate_model",
    "verify_document_and_manifest",
]

_SVG_BLOCK_RE = re.compile(r"<svg\b[^>]*>.*?</svg>", re.IGNORECASE | re.DOTALL)
_WORKFLOW_ID_RE = re.compile(r"[a-zA-Z][a-zA-Z0-9_-]*")
_LEGACY_INDEX_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escaped_title}</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 0; background: #f8fafc; color: #0f172a; line-height: 1.6; }}
    .portal-header {{ background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%); color: #f8fafc; padding: 3rem 2rem; border-bottom: 1px solid #334155; }}
    .container {{ max-width: 1160px; margin: 0 auto; padding: 2rem; }}
    h1 {{ margin: 0 0 0.5rem 0; font-size: 2.25rem; letter-spacing: -0.02em; }}
    .subtitle {{ color: #94a3b8; margin: 0; font-size: 1.05rem; }}
    .meta-box {{ background: #ffffff; padding: 1.5rem; border-radius: 12px; border: 1px solid #e2e8f0; box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04); margin-bottom: 2rem; }}
    .meta-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 1rem; }}
    .meta-item {{ background: #f8fafc; padding: 0.85rem 1rem; border-radius: 8px; border: 1px solid #e2e8f0; font-size: 0.95rem; }}
    .module-bar {{ margin-top: 1rem; display: flex; flex-wrap: wrap; gap: 0.5rem; }}
    .module-pill {{ background: #eff6ff; color: #1d4ed8; border: 1px solid #bfdbfe; padding: 0.25rem 0.65rem; border-radius: 999px; font-size: 0.82rem; font-weight: 600; }}
    h2 {{ font-size: 1.4rem; margin: 1.5rem 0 1rem 0; color: #0f172a; }}
    table {{ border-collapse: collapse; width: 100%; background: #ffffff; border-radius: 12px; overflow: hidden; border: 1px solid #e2e8f0; box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04); }}
    th, td {{ border-bottom: 1px solid #e2e8f0; padding: 1rem 1.25rem; text-align: left; }}
    th {{ background: #f1f5f9; font-weight: 600; color: #334155; font-size: 0.9rem; }}
    tr:last-child td {{ border-bottom: none; }}
    .type-badge {{ background: #f1f5f9; color: #334155; padding: 0.2rem 0.6rem; border-radius: 6px; font-size: 0.85rem; font-weight: 500; }}
    .view-btn {{ display: inline-block; background: #2563eb; color: #ffffff; padding: 0.45rem 0.95rem; border-radius: 8px; text-decoration: none; font-weight: 600; font-size: 0.9rem; }}
    .view-btn:hover {{ background: #1d4ed8; text-decoration: none; }}
  </style>
</head>
<body>
  <header class="portal-header">
    <div class="container" style="padding: 0;">
      <h1>{escaped_title}</h1>
      <p class="subtitle">Interactive Master Architecture Portal · Verified by TDQ-Workflow &amp; Archify</p>
    </div>
  </header>
  <main class="container">
    <div class="meta-box">
      <div class="meta-grid">
        <div class="meta-item"><strong>Evidence Kind:</strong> {escaped_kind}</div>
        <div class="meta-item"><strong>Revision:</strong> {escaped_rev}</div>
        <div class="meta-item"><strong>Repository:</strong> {repo_display}</div>
        <div class="meta-item"><strong>Coverage:</strong> {mod_count} modules, {excl_count} excluded, {unk_count} unknown</div>
      </div>
      <div class="module-bar">{module_pills}</div>
    </div>
    <h2>Views Inventory</h2>
    <table>
      <thead>
        <tr>
          <th>ID</th>
          <th>Type</th>
          <th>Summary</th>
          <th>Artifact</th>
        </tr>
      </thead>
      <tbody>
        {inventory_html}
      </tbody>
    </table>
  </main>
</body>
</html>"""

_TAILWIND_CDN_URL = "https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js"
_HOLOGRAM_ALLOWED_SCRIPTS = frozenset({_TAILWIND_CDN_URL})
_HOLOGRAM_TOKEN_NAMES = frozenset({
    "--background", "--content", "--card", "--sidebar", "--border", "--card-border",
    "--foreground", "--muted-foreground", "--placeholder", "--code-foreground",
    "--primary", "--primary-foreground", "--secondary", "--secondary-foreground",
    "--accent", "--link", "--success", "--warning", "--error",
    "--chart-1", "--chart-2", "--chart-3", "--chart-4", "--chart-5", "--chart-6",
})
_DESIGNER_DEFAULT_STATES = (
    {"id": "empty", "label": "Empty", "title": "Empty State", "body": "No items yet. Start with the primary action.", "cta": "Get Started"},
    {"id": "loading", "label": "Loading", "title": "Loading State", "body": "Fetching latest state with duplicate-submit guard.", "cta": "Cancel"},
    {"id": "populated", "label": "Populated", "title": "Populated State", "body": "Primary data loaded with overflow-safe layout.", "cta": "Continue"},
    {"id": "degraded", "label": "Degraded", "title": "Degraded State", "body": "Showing cached snapshot while live sync retries.", "cta": "Retry"},
    {"id": "error", "label": "Error", "title": "Error State", "body": "Action failed cleanly while preserving user input.", "cta": "Try Again"},
)
_HOLOGRAM_LIGHT_VARS = (
    "--background:#f8fafc;--content:#ffffff;--card:#ffffff;--sidebar:#f1f5f9;"
    "--border:#cbd5e1;--card-border:#e2e8f0;--foreground:#0f172a;--muted-foreground:#475569;"
    "--placeholder:#64748b;--code-foreground:#1e293b;--primary:#1d4ed8;--primary-foreground:#ffffff;"
    "--secondary:#e2e8f0;--secondary-foreground:#0f172a;--accent:#0284c7;--link:#1d4ed8;"
    "--success:#15803d;--warning:#b45309;--error:#b91c1c;"
    "--chart-1:#2563eb;--chart-2:#0d9488;--chart-3:#d97706;"
    "--chart-4:#7c3aed;--chart-5:#e11d48;--chart-6:#475569;"
)
_HOLOGRAM_DARK_VARS = (
    "--background:#060c18;--content:#0f172a;--card:#0f172a;--sidebar:#162035;"
    "--border:#24324b;--card-border:#24324b;--foreground:#f1f5f9;--muted-foreground:#94a3b8;"
    "--placeholder:#64748b;--code-foreground:#e2e8f0;--primary:#38bdf8;--primary-foreground:#060c18;"
    "--secondary:#1e293b;--secondary-foreground:#f1f5f9;--accent:#38bdf8;--link:#7dd3fc;"
    "--success:#34d399;--warning:#fbbf24;--error:#fb7185;"
    "--chart-1:#38bdf8;--chart-2:#34d399;--chart-3:#fbbf24;"
    "--chart-4:#a78bfa;--chart-5:#fb7185;--chart-6:#94a3b8;"
)
_HOLOGRAM_CSS = (
    f":where(:root){{{_HOLOGRAM_LIGHT_VARS}}}\n"
    f"@media (prefers-color-scheme: dark){{:where(:root:not([data-theme=\"light\"])){{{_HOLOGRAM_DARK_VARS}}}}}\n"
    f"[data-theme=\"dark\"]{{{_HOLOGRAM_DARK_VARS}}}\n"
    f"[data-theme=\"light\"]{{{_HOLOGRAM_LIGHT_VARS}}}\n"
    "*,*::before,*::after{box-sizing:border-box}"
    "html,body{margin:0;padding:0;max-width:100%;overflow-x:hidden;background:var(--background);"
    "color:var(--foreground);font:14px/1.6 system-ui,-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif}"
    "*:focus-visible{outline:2px solid var(--primary);outline-offset:2px}"
    "[hidden]{display:none!important}"
    ".holo-shell{width:100%;max-width:1180px;margin:0 auto;padding:16px;min-width:0;display:flex;flex-direction:column;gap:14px}"
    ".holo-header{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px;"
    "padding:14px 16px;background:var(--card);border:1px solid var(--card-border);border-radius:12px;min-width:0}"
    ".holo-title{margin:0;font-size:1.15rem;font-weight:700;word-break:break-word;min-width:0}"
    ".holo-badges{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}"
    ".holo-badge{display:inline-flex;align-items:center;padding:2px 9px;border-radius:999px;font-size:12px;font-weight:600;"
    "border:1px solid var(--border);background:var(--sidebar);color:var(--foreground)}"
    ".holo-badge.status-success{color:var(--success);border-color:var(--success)}"
    ".holo-badge.status-warning{color:var(--warning);border-color:var(--warning)}"
    ".holo-badge.status-error{color:var(--error);border-color:var(--error)}"
    ".holo-controls{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;min-width:0}"
    ".holo-tabs,.holo-state-bar{display:flex;flex-wrap:wrap;gap:6px;min-width:0}"
    ".holo-btn,.holo-tab{min-height:36px;min-width:36px;padding:6px 12px;border-radius:8px;cursor:pointer;"
    "border:1px solid var(--border);background:var(--secondary);color:var(--secondary-foreground);font-size:13px;font-weight:600}"
    ".holo-tab.active,.holo-btn.primary{background:var(--primary);color:var(--primary-foreground);border-color:var(--primary)}"
    ".holo-filter{min-height:36px;padding:6px 10px;border-radius:8px;border:1px solid var(--border);"
    "background:var(--content);color:var(--foreground);font-size:13px;min-width:0;width:240px;max-width:100%}"
    ".holo-filter::placeholder{color:var(--placeholder)}"
    ".holo-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;min-width:0}"
    ".holo-card{background:var(--card);border:1px solid var(--card-border);border-radius:12px;padding:14px;min-width:0}"
    ".holo-muted{color:var(--muted-foreground);font-size:12.5px;margin:0}"
    ".holo-kpi-val{font-size:1.35rem;font-weight:700;font-variant-numeric:tabular-nums;margin:4px 0}"
    ".holo-chart-wrap,.holo-table-wrap{width:100%;overflow-x:auto;min-width:0}"
    ".holo-chart-wrap svg{display:block;width:100%;height:auto;min-width:300px}"
    ".holo-table{width:100%;border-collapse:collapse;font-size:13px;font-variant-numeric:tabular-nums}"
    ".holo-table th,.holo-table td{padding:8px 10px;border-bottom:1px solid var(--border);text-align:left;word-break:break-word}"
    ".holo-table th{background:var(--sidebar);font-weight:600}"
    ".holo-state-card{border:1px dashed var(--border);border-radius:10px;padding:14px;background:var(--content);margin-top:10px}"
    "@media (max-width:640px){.holo-shell{padding:10px}.holo-grid{grid-template-columns:1fr}"
    ".holo-btn,.holo-tab,.holo-filter{min-height:44px;min-width:44px}.holo-filter{width:100%}}"
)
_HOLOGRAM_JS = r"""
(function () {
  var rawEl = document.getElementById("tdq-hologram-data");
  if (!rawEl) return;
  var data = JSON.parse(rawEl.textContent || "{}");
  var root = document.documentElement;
  var state = { tab: "all", query: "", seriesIdx: 0, stateIdx: 0 };

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }
  function svgEl(tag, attrs) {
    var n = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.keys(attrs || {}).forEach(function (k) { n.setAttribute(k, String(attrs[k])); });
    return n;
  }
  function applyTheme(next) {
    if (next === "dark" || next === "light") {
      root.setAttribute("data-theme", next);
      try { localStorage.setItem("tdq-holo-theme", next); } catch (_e) {}
    }
    var btn = document.getElementById("holo-theme-btn");
    if (btn) btn.textContent = "Theme: " + (root.getAttribute("data-theme") || "auto");
  }
  var savedTheme = null;
  try { savedTheme = localStorage.getItem("tdq-holo-theme"); } catch (_e) {}
  if (savedTheme === "dark" || savedTheme === "light") applyTheme(savedTheme);

  var themeBtn = document.getElementById("holo-theme-btn");
  if (themeBtn) {
    themeBtn.addEventListener("click", function () {
      var cur = root.getAttribute("data-theme");
      var isDark = cur === "dark" || (!cur && window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
      applyTheme(isDark ? "light" : "dark");
      renderChart();
    });
  }
  window.addEventListener("themechange", function () { renderChart(); });
  if (window.matchMedia) {
    var mq = window.matchMedia("(prefers-color-scheme: dark)");
    if (mq.addEventListener) mq.addEventListener("change", function () { renderChart(); });
  }

  function matchesQuery(text) {
    if (!state.query) return true;
    return String(text || "").toLowerCase().indexOf(state.query) >= 0;
  }

  function renderOverview() {
    var wrap = document.getElementById("holo-overview");
    if (!wrap) return;
    wrap.replaceChildren();
    if (data.summary) wrap.appendChild(el("p", "holo-card", data.summary));
    var kpis = (data.kpis || []).filter(function (k) {
      return matchesQuery((k.label || "") + " " + (k.value || "") + " " + (k.delta || ""));
    });
    if (kpis.length) {
      var grid = el("div", "holo-grid");
      kpis.forEach(function (k) {
        var card = el("div", "holo-card");
        card.appendChild(el("div", "holo-muted", k.label || k.title || "Metric"));
        card.appendChild(el("div", "holo-kpi-val", k.value));
        if (k.delta) card.appendChild(el("span", "holo-badge status-" + (k.status || "info"), k.delta));
        grid.appendChild(card);
      });
      wrap.appendChild(grid);
    }
    var metrics = data.metrics;
    if (metrics && typeof metrics === "object" && !Array.isArray(metrics)) {
      var entries = Object.keys(metrics).filter(function (key) {
        return matchesQuery(key + " " + JSON.stringify(metrics[key]));
      });
      if (entries.length) {
        var mCard = el("div", "holo-card");
        mCard.appendChild(el("h2", "holo-title", "Verified Metrics"));
        var tblWrap = el("div", "holo-table-wrap");
        var tbl = el("table", "holo-table");
        var tb = el("tbody");
        entries.forEach(function (key) {
          var tr = el("tr");
          tr.appendChild(el("th", "", key));
          var val = typeof metrics[key] === "object" ? JSON.stringify(metrics[key]) : String(metrics[key]);
          tr.appendChild(el("td", "", val));
          tb.appendChild(tr);
        });
        tbl.appendChild(tb);
        tblWrap.appendChild(tbl);
        mCard.appendChild(tblWrap);
        wrap.appendChild(mCard);
      }
    }
  }

  function buildChartSeries() {
    if (Array.isArray(data.series) && data.series.length) return data.series;
    var pts = [];
    (data.kpis || []).forEach(function (k) {
      var num = parseFloat(String(k.value || "").replace(/[^0-9.-]/g, ""));
      if (!isNaN(num)) pts.push({ label: k.label || k.title || "KPI", value: num });
    });
    return pts.length ? [{ name: "KPI Values", points: pts }] : [];
  }

  function renderChart() {
    var host = document.getElementById("holo-chart-sec");
    if (!host) return;
    host.replaceChildren();
    var allSeries = buildChartSeries();
    if (!allSeries.length) {
      host.appendChild(el("p", "holo-muted", "No numeric series available."));
      return;
    }
    var active = allSeries[state.seriesIdx] || allSeries[0];
    var hdr = el("div", "holo-controls");
    hdr.appendChild(el("strong", "", active.name || "Series"));
    if (allSeries.length > 1) {
      var sel = el("select", "holo-btn");
      sel.setAttribute("aria-label", "Select chart series");
      allSeries.forEach(function (s, idx) {
        var opt = el("option", "", s.name || ("Series " + (idx + 1)));
        opt.value = String(idx);
        if (idx === state.seriesIdx) opt.selected = true;
        sel.appendChild(opt);
      });
      sel.addEventListener("change", function () { state.seriesIdx = Number(sel.value) || 0; renderChart(); });
      hdr.appendChild(sel);
    }
    host.appendChild(hdr);
    var pts = (active.points || []).map(function (p, i) {
      if (typeof p === "number") return { label: String(i + 1), value: p };
      return { label: String(p.label || p.x || (i + 1)), value: Number(p.value !== undefined ? p.value : (p.y || 0)) };
    });
    if (!pts.length) return;
    var wrap = el("div", "holo-chart-wrap");
    var w = 640, h = 220, pad = 38;
    var svg = svgEl("svg", { viewBox: "0 0 " + w + " " + h, role: "img", "aria-label": active.name || "Chart" });
    var vals = pts.map(function (p) { return p.value; });
    var minV = Math.min(0, Math.min.apply(null, vals));
    var maxV = Math.max.apply(null, vals);
    var span = (maxV - minV) || 1;
    var bw = Math.max(18, Math.floor((w - pad * 2) / Math.max(1, pts.length)) - 10);
    var step = (w - pad * 2) / Math.max(1, pts.length);
    var readout = el("p", "holo-muted", "Select or hover a bar to inspect exact values.");
    pts.forEach(function (pt, idx) {
      var x = pad + idx * step + (step - bw) / 2;
      var barH = Math.max(4, Math.round(((pt.value - minV) / span) * (h - pad * 2)));
      var y = h - pad - barH;
      var colorVar = "var(--chart-" + ((idx % 6) + 1) + ")";
      var rect = svgEl("rect", { x: x, y: y, width: bw, height: barH, rx: 4, fill: colorVar, tabindex: 0 });
      var onPick = function () { readout.textContent = pt.label + ": " + pt.value; };
      rect.addEventListener("mouseenter", onPick);
      rect.addEventListener("focus", onPick);
      rect.addEventListener("click", onPick);
      svg.appendChild(rect);
      var lbl = svgEl("text", { x: x + bw / 2, y: h - 12, "text-anchor": "middle", "font-size": 12, fill: "var(--muted-foreground)" });
      lbl.textContent = pt.label.slice(0, 12);
      svg.appendChild(lbl);
      var valT = svgEl("text", { x: x + bw / 2, y: Math.max(14, y - 4), "text-anchor": "middle", "font-size": 12, fill: "var(--foreground)" });
      valT.textContent = String(pt.value);
      svg.appendChild(valT);
    });
    wrap.appendChild(svg);
    host.appendChild(wrap);
    host.appendChild(readout);
  }

  function renderTables() {
    var host = document.getElementById("holo-tables-sec");
    if (!host) return;
    host.replaceChildren();
    var tables = data.tables || [];
    if (!tables.length) {
      host.appendChild(el("p", "holo-muted", "No tabular datasets attached."));
      return;
    }
    tables.forEach(function (tblDef) {
      var card = el("div", "holo-card");
      if (tblDef.title) card.appendChild(el("h3", "holo-title", tblDef.title));
      var wrap = el("div", "holo-table-wrap");
      var tbl = el("table", "holo-table");
      var thead = el("thead");
      var hrow = el("tr");
      (tblDef.columns || tblDef.headers || []).forEach(function (c) { hrow.appendChild(el("th", "", c)); });
      thead.appendChild(hrow);
      tbl.appendChild(thead);
      var tbody = el("tbody");
      (tblDef.rows || []).filter(function (r) {
        return matchesQuery(Array.isArray(r) ? r.join(" ") : JSON.stringify(r));
      }).forEach(function (r) {
        var tr = el("tr");
        var cells = Array.isArray(r) ? r : Object.values(r);
        cells.forEach(function (cell) { tr.appendChild(el("td", "", cell)); });
        tbody.appendChild(tr);
      });
      tbl.appendChild(tbody);
      wrap.appendChild(tbl);
      card.appendChild(wrap);
      host.appendChild(card);
    });
  }

  function renderStates() {
    var host = document.getElementById("holo-states-sec");
    if (!host) return;
    host.replaceChildren();
    var states = Array.isArray(data.states) ? data.states : [];
    if (!states.length) {
      host.appendChild(el("p", "holo-muted", "No UI state definitions in payload."));
      return;
    }
    var bar = el("div", "holo-state-bar");
    bar.setAttribute("role", "tablist");
    states.forEach(function (st, idx) {
      var btn = el("button", "holo-tab" + (idx === state.stateIdx ? " active" : ""), st.label || st.id || ("State " + (idx + 1)));
      btn.type = "button";
      btn.setAttribute("role", "tab");
      btn.setAttribute("aria-selected", idx === state.stateIdx ? "true" : "false");
      btn.addEventListener("click", function () { state.stateIdx = idx; renderStates(); });
      bar.appendChild(btn);
    });
    host.appendChild(bar);
    var cur = states[state.stateIdx] || states[0];
    var card = el("div", "holo-state-card");
    card.appendChild(el("div", "holo-badge", "State: " + (cur.label || cur.id || "active")));
    card.appendChild(el("h3", "holo-title", cur.title || cur.label || ""));
    card.appendChild(el("p", "", cur.body || cur.description || ""));
    if (cur.cta) {
      var cta = el("button", "holo-btn primary", cur.cta);
      cta.type = "button";
      card.appendChild(cta);
    }
    host.appendChild(card);
  }

  function syncTabVisibility() {
    var map = {
      overview: document.getElementById("holo-overview"),
      charts: document.getElementById("holo-chart-sec"),
      tables: document.getElementById("holo-tables-sec"),
      states: document.getElementById("holo-states-sec")
    };
    Object.keys(map).forEach(function (key) {
      if (!map[key]) return;
      map[key].hidden = state.tab !== "all" && state.tab !== key;
    });
    Array.prototype.forEach.call(document.querySelectorAll("[data-holo-tab]"), function (b) {
      var active = b.getAttribute("data-holo-tab") === state.tab;
      b.classList.toggle("active", active);
      b.setAttribute("aria-selected", active ? "true" : "false");
    });
  }

  Array.prototype.forEach.call(document.querySelectorAll("[data-holo-tab]"), function (b) {
    b.addEventListener("click", function () {
      state.tab = b.getAttribute("data-holo-tab") || "all";
      syncTabVisibility();
    });
  });

  var filterInput = document.getElementById("holo-filter");
  if (filterInput) {
    filterInput.addEventListener("input", function () {
      state.query = filterInput.value.trim().toLowerCase();
      renderOverview();
      renderTables();
    });
  }

  var csvBtn = document.getElementById("holo-export-csv");
  if (csvBtn) {
    csvBtn.addEventListener("click", function () {
      var tbl = (data.tables || [])[0];
      if (!tbl) return;
      var cols = tbl.columns || tbl.headers || [];
      var lines = [cols.map(function (c) { return '"' + String(c).replace(/"/g, '""') + '"'; }).join(",")];
      (tbl.rows || []).forEach(function (r) {
        var cells = Array.isArray(r) ? r : Object.values(r);
        lines.push(cells.map(function (c) { return '"' + String(c).replace(/"/g, '""') + '"'; }).join(","));
      });
      var blob = new Blob([lines.join("\n") + "\n"], { type: "text/csv;charset=utf-8" });
      var a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "hologram-export.csv";
      a.click();
    });
  }

  renderOverview();
  renderChart();
  renderTables();
  renderStates();
  syncTabVisibility();
})();
"""
_WIDGET_JS = r"""
(function () {
  var el = document.getElementById("tdq-hologram-widget-data");
  if (!el) return;
  var data = JSON.parse(el.textContent || "{}");
  var sel = document.getElementById("holo-widget-select");
  var detail = document.getElementById("holo-widget-detail");
  var canvas = document.getElementById("holo-widget-canvas");
  var modeIdx = 0;

  function draw() {
    if (!canvas || !canvas.getContext) return;
    var cs = getComputedStyle(document.documentElement);
    var fg = (cs.getPropertyValue("--foreground") || "").trim() || "#0f172a";
    var muted = (cs.getPropertyValue("--muted-foreground") || "").trim() || "#475569";
    var border = (cs.getPropertyValue("--card-border") || "").trim() || "#cbd5e1";
    var chartColors = [1, 2, 3, 4, 5, 6].map(function (i) {
      return (cs.getPropertyValue("--chart-" + i) || "").trim() || "#2563eb";
    });
    var w = Math.max(240, canvas.clientWidth || 320);
    var h = 150;
    canvas.width = w;
    canvas.height = h;
    var ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, w, h);
    ctx.font = "12px system-ui, -apple-system, sans-serif";

    var states = Array.isArray(data.states) ? data.states : [];
    var series = Array.isArray(data.series) ? data.series : [];
    if (states.length) {
      var st = states[modeIdx] || states[0];
      if (detail) detail.textContent = (st.title || st.label || "") + " — " + (st.body || "");
      var stepW = Math.max(40, Math.floor((w - 24) / states.length));
      states.forEach(function (item, idx) {
        var x = 12 + idx * stepW;
        var active = idx === modeIdx;
        ctx.fillStyle = active ? chartColors[idx % chartColors.length] : border;
        ctx.fillRect(x, 42, Math.max(20, stepW - 8), active ? 44 : 26);
        ctx.fillStyle = active ? fg : muted;
        ctx.fillText(String(item.label || item.id || idx + 1).slice(0, 10), x, 110);
      });
      return;
    }

    var activeSeries = series[modeIdx] || series[0];
    var pts = activeSeries ? (activeSeries.points || []) : [];
    if (!pts.length) {
      (data.kpis || []).slice(0, 5).forEach(function (k) {
        var n = parseFloat(String(k.value || "").replace(/[^0-9.-]/g, ""));
        if (!isNaN(n)) pts.push({ label: k.label || "KPI", value: n });
      });
    }
    if (!pts.length) {
      ctx.fillStyle = muted;
      ctx.fillText(String(data.summary || data.title || "Ready").slice(0, 48), 12, 76);
      return;
    }
    var vals = pts.map(function (p) { return Number(p.value !== undefined ? p.value : p); });
    var minV = Math.min(0, Math.min.apply(null, vals));
    var maxV = Math.max.apply(null, vals);
    var span = (maxV - minV) || 1;
    var step = (w - 24) / Math.max(1, pts.length);
    var bw = Math.max(14, Math.floor(step) - 8);
    pts.forEach(function (p, idx) {
      var val = Number(p.value !== undefined ? p.value : p);
      var barH = Math.max(6, Math.round(((val - minV) / span) * 86));
      var x = 12 + idx * step + (step - bw) / 2;
      var y = 114 - barH;
      ctx.fillStyle = chartColors[idx % chartColors.length];
      ctx.fillRect(x, y, bw, barH);
      ctx.fillStyle = muted;
      ctx.fillText(String(p.label || idx + 1).slice(0, 8), x, 134);
    });
  }

  if (sel) {
    sel.addEventListener("change", function () { modeIdx = Number(sel.value) || 0; draw(); });
  }
  window.addEventListener("themechange", draw);
  window.addEventListener("resize", draw);
  draw();
})();
"""


def _log_enabled() -> bool:
    """Return True unless stderr logging is muted via TDQ_LOG=0."""
    return os.environ.get("TDQ_LOG", "1") != "0"


def _log(message: str) -> None:
    """Emit one ISO-timestamped diagnostic line to stderr."""
    if _log_enabled():
        stamp = datetime.datetime.now().replace(microsecond=0).isoformat()
        print(f"[{stamp}] tdq_archify: {message}", file=sys.stderr)


def test_bridge() -> bool:
    """Self-test graphify_to_archify conversion."""
    sample = {"directed": True, "nodes": [{"id": "n1", "label": "Node 1"}], "links": []}
    ir = graphify_to_archify(sample)
    assert ir.get("schema_version") == 1, "schema_version must be 1"
    assert ir.get("diagram_type") == "architecture", "diagram_type must be architecture"
    return True


def _get_git_dirty_files(project_root: Path) -> list[str]:
    """Parse git status --porcelain -z safely handling raw Unicode and rename tokens."""
    proc = subprocess.run(
        ["git", "status", "--porcelain", "-z"],
        cwd=str(project_root),
        capture_output=True,
        timeout=15,
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace")
        raise RuntimeError(f"git status failed: {err}")

    parts = proc.stdout.split(b"\0")
    dirty_files: list[str] = []
    i = 0
    while i < len(parts):
        token = parts[i]
        if len(token) > 3:
            status_code = token[:2]
            path_str = token[3:].decode("utf-8", errors="surrogateescape").replace("\\", "/")
            dirty_files.append(path_str)
            if b"R" in status_code or b"C" in status_code:
                i += 1
        i += 1
    return dirty_files


def _is_path_matched(file_rel: str, source_paths: list[str]) -> bool:
    """Check if a relative file path matches any source path or directory prefix."""
    for sp in source_paths:
        sp_norm = sp.rstrip("/\\").replace("\\", "/")
        if file_rel == sp_norm or file_rel.startswith(sp_norm + "/"):
            return True
    return False


def _verify_repo_head(project_root: Path, expected_rev: str) -> bool:
    """Verify git rev-parse HEAD matches expected_rev."""
    try:
        rev_proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(project_root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        sys.stderr.write(f"Error checking git revision: {exc}\n")
        return False
    if rev_proc.returncode != 0:
        sys.stderr.write(f"Error: git rev-parse HEAD failed: {rev_proc.stderr}\n")
        return False
    actual_rev = rev_proc.stdout.strip()
    if actual_rev.lower() != expected_rev.lower():
        sys.stderr.write(
            f"Error: Git revision mismatch: model asserts {expected_rev} but HEAD is {actual_rev}\n"
        )
        return False
    return True


def _filter_relevant_dirty(dirty_files: list[str], source_paths: list[str], model_rel: str) -> list[str]:
    """Filter dirty files to source_paths or non-output project files."""
    if source_paths:
        return [fp for fp in dirty_files if _is_path_matched(fp, source_paths)]
    ignored = ("docs/architecture", "docs/tdq", "logs")
    return [
        fp for fp in dirty_files
        if not (fp.startswith(ignored) or fp == model_rel or fp.endswith(".lock"))
    ]


def _verify_committed_revision(project_root: Path, validated_model: dict, model_file: Path) -> bool:
    """Validate git HEAD revision and dirty working tree for committed evidence."""
    if validated_model.get("evidence_kind", "working-tree") != "committed":
        return True
    expected_rev = validated_model.get("revision", "")
    repo_rev = validated_model.get("repository", {}).get("revision", "")
    if repo_rev and expected_rev.lower() != repo_rev.lower():
        sys.stderr.write(
            f"Error: Master committed revision '{expected_rev}' mismatch repository.revision '{repo_rev}'\n"
        )
        return False
    if not _verify_repo_head(project_root, expected_rev):
        return False
    try:
        dirty_files = _get_git_dirty_files(project_root)
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.stderr.write(f"Error checking git dirty status: {exc}\n")
        return False
    model_rel = model_file.relative_to(project_root).as_posix() if _is_within(model_file, project_root) else ""
    relevant_dirty = _filter_relevant_dirty(dirty_files, validated_model.get("source_paths") or [], model_rel)
    if relevant_dirty:
        sys.stderr.write(
            f"Error: Working tree is dirty ({len(relevant_dirty)} source files modified: {relevant_dirty[:3]}). "
            "Committed evidence requires a clean git status.\n"
        )
        return False
    return True


def _verify_candidate_confinement(model_file: Path, views: list[dict]) -> bool:
    """Ensure all view candidates are confined within model parent directory and exist."""
    model_parent = model_file.parent.resolve()
    for v in views:
        cand_rel = v.get("candidate", "")
        cand_abs = (model_parent / cand_rel).resolve()
        try:
            cand_abs.relative_to(model_parent)
        except ValueError:
            sys.stderr.write(
                f"Error: View '{v.get('id')}' candidate escapes model parent directory: {cand_rel}\n"
            )
            return False
        if not cand_abs.is_file():
            sys.stderr.write(
                f"Error: Candidate file for view '{v.get('id')}' not found: {cand_abs}\n"
            )
            return False
    return True


def _verify_master_sources(model: dict, project_root: Path) -> bool:
    """Reject missing, escaping or out-of-range flow evidence before rendering."""
    root = project_root.resolve()
    try:
        for flow in model.get("master", {}).get("flows", []):
            for step in flow.get("steps", []):
                for source in step.get("sources", []):
                    path = (root / source["path"].replace("\\", "/")).resolve()
                    path.relative_to(root)
                    with path.open("r", encoding="utf-8") as stream:
                        line_count = sum(1 for _ in stream)
                    if source.get("end_line", source["line"]) > line_count:
                        raise ValueError(f"Source line range exceeds file: {source['path']}")
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"Error: Master flow evidence invalid: {exc}\n")
        return False
    return True


def _load_prior_manifest(dest_dir: Path) -> dict[str, Any] | None:
    """Load existing dest_dir/manifest.json if present and valid."""
    manifest_path = dest_dir / "manifest.json"
    if not manifest_path.is_file():
        return None
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _extract_json_source_paths(node: Any, out: set[str]) -> None:
    """Collect normalized source file paths from nested 'sources' lists in candidate JSON."""
    if isinstance(node, list):
        for item in node:
            _extract_json_source_paths(item, out)
        return
    if not isinstance(node, dict):
        return
    sources = node.get("sources")
    if isinstance(sources, list):
        for src in sources:
            if isinstance(src, dict) and isinstance(src.get("path"), str) and src["path"].strip():
                out.add(src["path"].replace("\\", "/").strip())
    for key, val in node.items():
        if key != "sources":
            _extract_json_source_paths(val, out)


def _collect_view_source_paths(
    view: dict[str, Any],
    cand_abs: Path,
    model: dict[str, Any] | None,
    project_root: Path,
) -> list[str]:
    """Collect relative POSIX source paths associated with one native view."""
    paths: set[str] = set()
    if _is_within(cand_abs, project_root):
        paths.add(cand_abs.resolve().relative_to(project_root.resolve()).as_posix())
    try:
        cand_data = json.loads(cand_abs.read_text(encoding="utf-8"))
        _extract_json_source_paths(cand_data, paths)
    except (OSError, ValueError) as exc:
        _log(f"skip source extraction for {cand_abs}: {exc}")
    for flow in (model or {}).get("master", {}).get("flows", []):
        if (flow.get("target") or {}).get("diagram") != view["id"]:
            continue
        for step in flow.get("steps", []):
            for src in step.get("sources", []):
                if isinstance(src, dict) and isinstance(src.get("path"), str):
                    paths.add(src["path"].replace("\\", "/").strip())
    return sorted(paths)


def _view_files_match_prior(
    vid: str,
    cand_abs: Path,
    dest_dir: Path,
    prior_child: dict[str, Any],
) -> bool:
    """Return True if dest HTML/candidate exist and match prior child_files and live candidate."""
    html_name, cand_name = f"{vid}.html", f"{vid}.candidate.json"
    dest_html, dest_cand = dest_dir / html_name, dest_dir / cand_name
    if not dest_html.is_file() or not dest_cand.is_file():
        return False
    exp_html = str(prior_child.get(html_name) or "").lower()
    exp_cand = str(prior_child.get(cand_name) or "").lower()
    if not exp_html or not exp_cand:
        return False
    return (
        _hash_file(dest_html).lower() == exp_html
        and _hash_file(dest_cand).lower() == exp_cand
        and _hash_file(cand_abs).lower() == exp_cand
    )


def _can_reuse_view(
    view: dict[str, Any],
    cand_abs: Path,
    dest_dir: Path,
    prior: dict[str, Any] | None,
    pre_sources: dict[str, str],
    model: dict[str, Any] | None,
    project_root: Path,
) -> bool:
    """Return True when cached view artifacts in dest_dir are fresh and reusable."""
    if not isinstance(prior, dict):
        return False
    vid = view["id"]
    if not _view_files_match_prior(vid, cand_abs, dest_dir, prior.get("child_files") or {}):
        return False
    prior_views = {
        pv["id"]: pv for pv in prior.get("views", []) if isinstance(pv, dict) and "id" in pv
    }
    pv = prior_views.get(vid)
    if pv is None or pv.get("type") != view["type"] or pv.get("summary", "") != view.get("summary", ""):
        return False
    prior_sources = prior.get("source_files") or {}
    for rel_p in _collect_view_source_paths(view, cand_abs, model, project_root):
        if pre_sources.get(rel_p) != prior_sources.get(rel_p):
            return False
    return True


def _reuse_cached_view(
    view: dict[str, Any],
    dest_dir: Path,
    staging_dir: Path,
    prior: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, str], Any]:
    """Copy clean cached view HTML and candidate JSON from dest_dir to staging_dir."""
    vid = view["id"]
    html_name, cand_name = f"{vid}.html", f"{vid}.candidate.json"
    shutil.copy2(dest_dir / html_name, staging_dir / html_name)
    shutil.copy2(dest_dir / cand_name, staging_dir / cand_name)
    v_hash = _hash_file(staging_dir / html_name)
    c_hash = _hash_file(staging_dir / cand_name)
    receipt = (prior.get("view_receipts") or {}).get(vid, {"ok": True, "status": "pass", "cached": True})
    _log(f"reused cached view id={vid}")
    return (
        {
            "id": vid,
            "type": view["type"],
            "summary": view.get("summary", ""),
            "file": html_name,
            "hash": v_hash,
        },
        {html_name: v_hash, cand_name: c_hash},
        receipt,
    )


def _render_single_view_to_staging(
    v: dict[str, Any],
    model_parent: Path,
    staging_dir: Path,
    project_root: Path,
    quality: str,
) -> tuple[dict[str, Any], dict[str, str], Any]:
    """Render one native view into staging directory via run_finalize."""
    vid, vtype = v["id"], v["type"]
    cand_abs = (model_parent / v["candidate"]).resolve()
    view_filename = f"{vid}.html"
    view_out = staging_dir / view_filename

    res = run_finalize(
        diagram_type=vtype,
        candidate_path=cand_abs,
        output_path=view_out,
        quality=quality,
        repo_root=project_root,
    )
    if not res.status or not view_out.is_file():
        raise RuntimeError(f"Failed to finalize view '{vid}': {res.receipt}")

    v_hash = _hash_file(view_out)
    cand_bundle_name = f"{vid}.candidate.json"
    cand_bundle_path = staging_dir / cand_bundle_name
    cand_bundle_path.write_text(cand_abs.read_text(encoding="utf-8"), encoding="utf-8")
    return (
        {
            "id": vid,
            "type": vtype,
            "summary": v.get("summary", ""),
            "file": view_filename,
            "hash": v_hash,
        },
        {view_filename: v_hash, cand_bundle_name: _hash_file(cand_bundle_path)},
        res.receipt,
    )


def _render_views_to_staging(
    views: list[dict],
    model_parent: Path,
    staging_dir: Path,
    project_root: Path,
    quality: str = "showcase",
    *,
    dest_dir: Path | None = None,
    prior_manifest: dict[str, Any] | None = None,
    pre_sources: dict[str, str] | None = None,
    validated_model: dict[str, Any] | None = None,
    incremental: bool = False,
) -> tuple[list[dict], dict[str, str], dict[str, Any]]:
    """Render or reuse native views into staging directory."""
    rendered_views: list[dict] = []
    child_files: dict[str, str] = {}
    receipts: dict[str, Any] = {}

    for v in views:
        cand_abs = (model_parent / v["candidate"]).resolve()
        can_reuse = (
            incremental
            and dest_dir is not None
            and prior_manifest is not None
            and pre_sources is not None
            and _can_reuse_view(v, cand_abs, dest_dir, prior_manifest, pre_sources, validated_model, project_root)
        )
        if can_reuse and dest_dir is not None and prior_manifest is not None:
            rv, cf, rec = _reuse_cached_view(v, dest_dir, staging_dir, prior_manifest)
        else:
            rv, cf, rec = _render_single_view_to_staging(v, model_parent, staging_dir, project_root, quality)
        rendered_views.append(rv)
        child_files.update(cf)
        receipts[v["id"]] = rec
    return rendered_views, child_files, receipts


def _generate_index_html(validated_model: dict, rendered_views: list[dict]) -> str:
    """Generate legacy index HTML with escaped text labels, dashboard layout, and relative links."""
    coverage = validated_model.get("coverage", {})
    repo_info = validated_model.get("repository") or {}
    modules_list = coverage.get("modules", [])
    module_pills = " ".join(
        f'<span class="module-pill">{html.escape(str(m.get("id", "")))} · '
        f'{html.escape(str(m.get("status", "selected")))}</span>'
        for m in modules_list if isinstance(m, dict)
    )
    table_rows = [
        f"<tr><td><strong>{html.escape(rv['id'])}</strong></td>"
        f"<td><span class=\"type-badge\">{html.escape(rv['type'])}</span></td>"
        f"<td>{html.escape(rv['summary'])}</td>"
        f"<td><a class=\"view-btn\" href=\"{html.escape(rv['file'])}\">View Diagram</a></td></tr>"
        for rv in rendered_views
    ]
    return _LEGACY_INDEX_TEMPLATE.format(
        escaped_title=html.escape(str(validated_model.get("title", "Master Architecture"))),
        escaped_rev=html.escape(str(validated_model.get("revision", "N/A"))),
        escaped_kind=html.escape(str(validated_model.get("evidence_kind", "unknown"))),
        repo_display=html.escape(str(repo_info.get("url", ""))) or "N/A",
        mod_count=len(coverage.get("modules", [])),
        excl_count=len(coverage.get("excluded", [])),
        unk_count=len(coverage.get("unknown", [])),
        module_pills=module_pills,
        inventory_html="\n".join(table_rows),
    )


def _alloc_id(base: str, used: set[str]) -> str:
    cand = "".join(c if c.isalnum() or c in "_-" else "-" for c in base).strip("-") or "item"
    if not cand[0].isalpha() or cand.startswith("explainer-"):
        cand = f"m-{cand}"
    out, idx = cand[:90], 1
    while out in used:
        out, idx = f"{cand[:84]}-{idx}", idx + 1
    used.add(out)
    return out


def _step_detail_text(step: dict[str, Any]) -> str:
    refs = [
        f"`{s['path']}:{s['line']}" + (f"-{s['end_line']}`" if s.get("end_line", s["line"]) != s["line"] else "`")
        for s in step.get("sources", [])
    ]
    detail = step.get("detail", "").strip()
    return f"{detail} ({', '.join(refs)})" if detail and refs else (detail or ", ".join(refs))


_META_LOCALE_RE = re.compile(r"(?im)^@meta\b[^\n]*\blocale\s*=")
_HTML_LANG_RE = re.compile(r"<html\b([^>]*?)\blang=([\"'])(?:en|zh(?:-[A-Za-z0-9]+)?)\2", re.IGNORECASE)
_READER_WORDS_RE = re.compile(
    r'(<script\b[^>]*id="explainer-reader-words"[^>]*>)(.*?)(</script>)',
    re.DOTALL,
)
_PREPARED_BUNDLE_RE = re.compile(
    r'(<script\s+type="application/json"\s+id="archify-explainer-prepared">)(.*?)(</script>)',
    re.DOTALL,
)
_VI_BRANCH_RE = re.compile(r"分支\s+(\d+)")

# i18n-allow: Vietnamese UI dictionary mirroring Archify explainer/render.mjs keys
_VI_READER_WORDS: dict[str, Any] = {
    "answer": "Tóm tắt",  # i18n-allow
    "answerMark": "Đ",  # i18n-allow
    "scope": "Phạm vi áp dụng",  # i18n-allow
    "sources": "Nguồn đối chiếu",  # i18n-allow
    "print": "In / PDF",  # i18n-allow
    "image": "Ảnh dài",  # i18n-allow
    "imageHints": ["Nét nhất", "Nhẹ nhất", "Mở mọi nơi"],  # i18n-allow
    "export": "Xuất tệp",  # i18n-allow
    "style": "Giao diện",  # i18n-allow
    "styles": {
        "clean": "Gọn sạch",  # i18n-allow
        "editorial": "Tạp chí",  # i18n-allow
        "product": "Sản phẩm",  # i18n-allow
        "swiss": "Lưới chuẩn",  # i18n-allow
    },
    "auto": "Hệ thống",  # i18n-allow
    "light": "Sáng",  # i18n-allow
    "dark": "Tối",  # i18n-allow
    "typical": "Giá trị điển hình",  # i18n-allow
    "explore": "Mở sơ đồ tương tác",  # i18n-allow
    "exploreTitle": "Phóng to, tìm nút, lần luồng dữ liệu và xuất ảnh",  # i18n-allow
    "close": "Đóng",  # i18n-allow
    "loading": "Đang mở sơ đồ…",  # i18n-allow
    "graph": "Cấu trúc sơ đồ",  # i18n-allow
    "changes": "Thay đổi cấu trúc",  # i18n-allow
    "added": "Thêm mới",  # i18n-allow
    "removed": "Đã xóa",  # i18n-allow
    "modified": "Đã sửa",  # i18n-allow
    "copy": "Sao chép",  # i18n-allow
    "copied": "Đã sao chép",  # i18n-allow
    "walk": "Xem từng bước",  # i18n-allow
    "walkMessages": "Chạy từng thông điệp",  # i18n-allow
    "walkFlow": "Đi theo luồng",  # i18n-allow
    "prev": "Quay lại",  # i18n-allow
    "next": "Tiếp theo",  # i18n-allow
    "end": "Xong",  # i18n-allow
    "ask": "Hỏi thêm",  # i18n-allow
    "askQuote": "Hỏi về đoạn này",  # i18n-allow
    "askPlaceholder": "Chỗ nào chưa rõ hoặc muốn bổ sung gì?",  # i18n-allow
    "askCopy": "Sao chép câu hỏi",  # i18n-allow
    "askCopied": "Đã sao chép. Dán câu hỏi cho agent.",  # i18n-allow
    "askCancel": "Hủy",  # i18n-allow
    "askChips": [
        "Tôi chưa hiểu phần này",  # i18n-allow
        "Giải thích sâu hơn",  # i18n-allow
        "Cho ví dụ cụ thể",  # i18n-allow
        "Dựa trên bằng chứng nào?",  # i18n-allow
    ],
    "askPage": "Trang",  # i18n-allow
    "askFile": "Tệp",  # i18n-allow
    "askWhere": "Vị trí",  # i18n-allow
    "askQuoteLabel": "Trích dẫn",  # i18n-allow
    "askQuestion": "Câu hỏi",  # i18n-allow
    "askNote": "Sao chép trang, khung và mã ID để agent sửa đúng phần này.",  # i18n-allow
    "askPatch": "Chỉ sửa khung này qua Archify patch explainer và giữ nguyên ID.",  # i18n-allow
    "tagline": "Biến mọi nội dung cần hiểu, lên kế hoạch hay chia sẻ thành trang trực quan tương tác.",  # i18n-allow
}

_VI_STATIC_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    ('<a class="skip-link" href="#board">Skip to content</a>', '<a class="skip-link" href="#board">Chuyển tới nội dung</a>'),  # i18n-allow
    ('aria-label="Theme"', 'aria-label="Chế độ màu"'),  # i18n-allow
    ('>System</button>', '>Hệ thống</button>'),  # i18n-allow
    ('>Light</button>', '>Sáng</button>'),  # i18n-allow
    ('>Dark</button>', '>Tối</button>'),  # i18n-allow
    ('aria-label="Style"', 'aria-label="Giao diện"'),  # i18n-allow
    ('<span data-style-label>Clean</span>', '<span data-style-label>Gọn sạch</span>'),  # i18n-allow
    ('<span data-style-label>Editorial</span>', '<span data-style-label>Tạp chí</span>'),  # i18n-allow
    ('<span data-style-label>Product</span>', '<span data-style-label>Sản phẩm</span>'),  # i18n-allow
    ('<span data-style-label>Swiss</span>', '<span data-style-label>Lưới chuẩn</span>'),  # i18n-allow
    ('<span>Export</span>', '<span>Xuất tệp</span>'),  # i18n-allow
    ('aria-label="Export"', 'aria-label="Xuất tệp"'),  # i18n-allow
    ('>Long image</p>', '>Ảnh dài</p>'),  # i18n-allow
    ('aria-label="Long image ', 'aria-label="Ảnh dài '),  # i18n-allow
    ('<small>Sharpest</small>', '<small>Nét nhất</small>'),  # i18n-allow
    ('<small>Smallest</small>', '<small>Nhẹ nhất</small>'),  # i18n-allow
    ('<small>Opens anywhere</small>', '<small>Mở mọi nơi</small>'),  # i18n-allow
    ('<span>Print / PDF</span>', '<span>In / PDF</span>'),  # i18n-allow
    ('>A</span><h2>Answer</h2>', '>Đ</span><h2>Tóm tắt</h2>'),  # i18n-allow
    ('<span class="scope-label">Applies to</span>', '<span class="scope-label">Phạm vi áp dụng</span>'),  # i18n-allow
    (
        'title="Zoom, find nodes, trace paths, upstream and downstream, export images or motion"',
        'title="Phóng to, tìm nút, lần luồng dữ liệu và xuất ảnh"',  # i18n-allow
    ),
    ('<span>Open interactive view</span>', '<span>Mở sơ đồ tương tác</span>'),  # i18n-allow
    ('<summary>Diagram structure</summary>', '<summary>Cấu trúc sơ đồ</summary>'),  # i18n-allow
    ('<dt>Structure changes</dt>', '<dt>Thay đổi cấu trúc</dt>'),  # i18n-allow
    ('<span class="chip added">Added</span>', '<span class="chip added">Thêm mới</span>'),  # i18n-allow
    ('<span class="chip removed">Removed</span>', '<span class="chip removed">Đã xóa</span>'),  # i18n-allow
    ('<span class="chip modified">Modified</span>', '<span class="chip modified">Đã sửa</span>'),  # i18n-allow
    ('>Copy</button>', '>Sao chép</button>'),  # i18n-allow
    ('<span class="typical">Typical value</span>', '<span class="typical">Giá trị điển hình</span>'),  # i18n-allow
    ('<h2>Typical value notes</h2>', '<h2>Ghi chú giá trị điển hình</h2>'),  # i18n-allow
    ('aria-label="Code changes"', 'aria-label="Thay đổi mã"'),  # i18n-allow
    (
        '<th scope="col">Old</th><th scope="col">New</th><th scope="col">Change</th>',
        '<th scope="col">Cũ</th><th scope="col">Mới</th><th scope="col">Thay đổi</th>',  # i18n-allow
    ),
    ('<section class="sources"><h2>Sources</h2>', '<section class="sources"><h2>Nguồn đối chiếu</h2>'),  # i18n-allow
    (
        '<span class="colophon-tagline">Turn anything you want to understand, plan, or share into an interactive visual.</span>',
        '<span class="colophon-tagline">Biến mọi nội dung cần hiểu, lên kế hoạch hay chia sẻ thành trang trực quan tương tác.</span>',  # i18n-allow
    ),
    ('<span>Close</span>', '<span>Đóng</span>'),  # i18n-allow
    ('role="status">Opening diagram…</p>', 'role="status">Đang mở sơ đồ…</p>'),  # i18n-allow
)

_VI_REGEX_REPLACEMENTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r'(<button\b[^>]*data-style-choice="clean"[^>]*>(?:<span[^>]*></span>)?<span>)Clean(</span>)'), r'\1Gọn sạch\2'),  # i18n-allow
    (re.compile(r'(<button\b[^>]*data-style-choice="editorial"[^>]*>(?:<span[^>]*></span>)?<span>)Editorial(</span>)'), r'\1Tạp chí\2'),  # i18n-allow
    (re.compile(r'(<button\b[^>]*data-style-choice="product"[^>]*>(?:<span[^>]*></span>)?<span>)Product(</span>)'), r'\1Sản phẩm\2'),  # i18n-allow
    (re.compile(r'(<button\b[^>]*data-style-choice="swiss"[^>]*>(?:<span[^>]*></span>)?<span>)Swiss(</span>)'), r'\1Lưới chuẩn\2'),  # i18n-allow
    (re.compile(r'(<span class="assessment good"[^>]*>(?:<span[^>]*>(?:<i></i>)*</span>)?<b>)Favorable(</b>)'), r'\1Tích cực\2'),  # i18n-allow
    (re.compile(r'(<span class="assessment caution"[^>]*>(?:<span[^>]*>(?:<i></i>)*</span>)?<b>)Tradeoff(</b>)'), r'\1Cần cân nhắc\2'),  # i18n-allow
    (re.compile(r'(<span class="assessment bad"[^>]*>(?:<span[^>]*>(?:<i></i>)*</span>)?<b>)Unfavorable(</b>)'), r'\1Bất lợi\2'),  # i18n-allow
    (re.compile(r"<span>(\d+)\s+panels?</span>"), r"<span>\1 bảng</span>"),  # i18n-allow
    (re.compile(r"<span>(\d+)\s+diagrams?\s+validated</span>"), r"<span>\1 sơ đồ đã kiểm chuẩn</span>"),  # i18n-allow
    (re.compile(r"<span>(\d+)\s+sources?</span>"), r"<span>\1 nguồn</span>"),  # i18n-allow
    (re.compile(r"<span>code pinned to ([^<]+)</span>"), r"<span>mã cố định ở \1</span>"),  # i18n-allow
    (_VI_BRANCH_RE, r"Nhánh \1"),  # i18n-allow
    (re.compile(r'(<p class="metric-value">)Limit '), r"\1Giới hạn "),  # i18n-allow
    (re.compile(r'(<p class="metric-overflow">)Over limit by '), r"\1Vượt mức "),  # i18n-allow
)


def _read_doc_lang(project_root: Path) -> str:
    """Read `doc_lang` from docs/tdq/state.json; default to 'vi' when absent or unreadable."""
    state_file = project_root / "docs" / "tdq" / "state.json"
    if not state_file.is_file():
        return "vi"
    try:
        data = json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "vi"
    lang = str(data.get("doc_lang") or "vi").strip().lower()
    return lang or "vi"


def _ensure_explainer_locale_candidate(
    cand_path: Path,
    temp_dir: Path | None = None,
) -> tuple[Path, Path | None]:
    """Inject English fallback locale into a transient candidate copy when omitted."""
    raw = cand_path.read_text(encoding="utf-8")
    target_dir = temp_dir or cand_path.parent
    tmp_name = f".tmp.{cand_path.stem}.{uuid.uuid4().hex}{cand_path.suffix}"
    if cand_path.suffix.lower() == ".json":
        try:
            payload = json.loads(raw)
        except ValueError:
            return cand_path, None
        meta = payload.get("meta") if isinstance(payload, dict) else None
        if not isinstance(meta, dict) or meta.get("locale"):
            return cand_path, None
        meta["locale"] = "en"
        tmp_path = target_dir / tmp_name
        tmp_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return tmp_path, tmp_path

    if _META_LOCALE_RE.search(raw):
        return cand_path, None
    lines = raw.splitlines(keepends=True)
    insert_at = 1 if lines and re.match(r"^#{1,2}\s+", lines[0]) else 0
    lines.insert(insert_at, "\n@meta locale=en\n")
    tmp_path = target_dir / tmp_name
    tmp_path.write_text("".join(lines), encoding="utf-8")
    return tmp_path, tmp_path


def _serialize_script_json(payload: dict[str, Any]) -> str:
    """Serialize JSON safely for inline `<script type="application/json">` embedding."""
    serialized = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    for ch, esc in (("<", "\\u003c"), (">", "\\u003e"), ("&", "\\u0026"), ("\u2028", "\\u2028"), ("\u2029", "\\u2029")):
        serialized = serialized.replace(ch, esc)
    return serialized


def _localize_html_gzip_vi(encoded: str) -> tuple[str, bool]:
    """Localize auto-generated Chinese branch labels inside a gzipped child diagram."""
    try:
        raw = gzip.decompress(base64.b64decode(encoded)).decode("utf-8")
    except (ValueError, OSError, UnicodeDecodeError):
        return encoded, False
    updated = _VI_BRANCH_RE.sub(r"Nhánh \1", raw)  # i18n-allow
    if updated == raw:
        return encoded, False
    repacked = base64.b64encode(gzip.compress(updated.encode("utf-8"), compresslevel=6)).decode("ascii")
    return repacked, True


def _replace_branch_in_json(node: Any) -> tuple[Any, bool]:
    """Recursively localize workflow branch labels in prepared-bundle JSON and `htmlGzip`."""
    if isinstance(node, str):
        updated = _VI_BRANCH_RE.sub(r"Nhánh \1", node)  # i18n-allow
        return updated, updated != node
    if isinstance(node, list):
        items = [_replace_branch_in_json(item) for item in node]
        return ([item for item, _ in items], any(changed for _, changed in items))
    if isinstance(node, dict):
        out: dict[str, Any] = {}
        any_changed = False
        for key, val in node.items():
            if key == "htmlGzip" and isinstance(val, str):
                new_val, changed = _localize_html_gzip_vi(val)
            else:
                new_val, changed = _replace_branch_in_json(val)
            out[key] = new_val
            any_changed = any_changed or changed
        return out, any_changed
    return node, False


def _localize_prepared_diagrams_vi(html_text: str) -> str:
    """Translate auto-generated Chinese lane/branch labels inside `#archify-explainer-prepared`."""
    def _replace(match: re.Match[str]) -> str:
        prefix, body, suffix = match.group(1), match.group(2), match.group(3)
        try:
            data = json.loads(body)
        except ValueError:
            return match.group(0)
        updated, changed = _replace_branch_in_json(data)
        if not changed or not isinstance(updated, dict):
            return match.group(0)
        return f"{prefix}{_serialize_script_json(updated)}{suffix}"

    return _PREPARED_BUNDLE_RE.sub(_replace, html_text, count=1)


def _localize_reader_words_json(html_text: str) -> str:
    """Translate embedded `#explainer-reader-words` JSON safely for browser JS controls."""
    def _replace(match: re.Match[str]) -> str:
        prefix, body, suffix = match.group(1), match.group(2), match.group(3)
        try:
            words = json.loads(body)
        except ValueError:
            return match.group(0)
        if not isinstance(words, dict):
            return match.group(0)
        merged = dict(words)
        for key, val in _VI_READER_WORDS.items():
            merged[key] = dict(val) if isinstance(val, dict) else list(val) if isinstance(val, list) else val
        return f"{prefix}{_serialize_script_json(merged)}{suffix}"

    return _READER_WORDS_RE.sub(_replace, html_text, count=1)


def _localize_explainer_html_vi(html_text: str) -> str:
    """Localize rendered Archify explainer HTML chrome and JS word table to Vietnamese."""
    out = _HTML_LANG_RE.sub(lambda m: f"<html{m.group(1)}lang={m.group(2)}vi{m.group(2)}", html_text, count=1)
    for src, dst in _VI_STATIC_REPLACEMENTS:
        out = out.replace(src, dst)
    for pat, repl in _VI_REGEX_REPLACEMENTS:
        out = pat.sub(repl, out)
    return _localize_prepared_diagrams_vi(_localize_reader_words_json(out))


def _build_detail_panels(views: list[dict[str, Any]], overview_id: str, flows: list[dict[str, Any]], used: set[str]) -> list[dict[str, Any]]:
    """Build per-view explainer panels and matching step blocks."""
    panels: list[dict[str, Any]] = []
    for v in views:
        vid = v["id"]
        if vid == overview_id or v["type"] == "explainer":
            continue
        blocks: list[dict[str, Any]] = [{
            "id": vid, "type": "diagram", "diagramType": v["type"], "source": f"{vid}.candidate.json",
        }]
        for f in (fl for fl in flows if (fl.get("target") or {}).get("diagram") == vid):
            blocks.append({
                "id": _alloc_id(f"{f['id']}-steps", used),
                "type": "steps",
                "items": [{"id": s["id"], "text": s["text"], "detail": _step_detail_text(s)} for s in f.get("steps", [])],
            })
        panels.append({"id": _alloc_id(f"{vid}-panel", used), "title": v.get("summary") or vid, "blocks": blocks})
    return panels


def _build_master_explainer(validated_model: dict[str, Any], quality: str, doc_lang: str = "en") -> dict[str, Any]:
    """Assemble master explainer candidate JSON for legacy master.flows models."""
    master = validated_model["master"]
    views = validated_model["views"]
    views_by_id = {v["id"]: v for v in views}
    overview_id, flows = master["overview"], master["flows"]
    used = {"answer", "diagram-dialog", "diagram-dialog-title", "toast"} | set(views_by_id)
    used.update(f["id"] for f in flows)
    used.update(s["id"] for f in flows for s in f.get("steps", []))

    overview_view = views_by_id[overview_id]
    overview_blocks: list[dict[str, Any]] = [{
        "id": overview_id, "type": "diagram", "diagramType": overview_view["type"], "source": f"{overview_id}.candidate.json",
    }]
    if flows:
        overview_blocks.append({
            "id": _alloc_id("master-flows", used),
            "type": "steps",
            "items": [{k: f[k] for k in ("id", "text", "detail", "target") if f.get(k)} for f in flows],
        })
    panels = [{
        "id": _alloc_id(f"{overview_id}-panel", used),
        "title": overview_view.get("summary") or "Overview",
        "blocks": overview_blocks,
    }]
    panels.extend(_build_detail_panels(views, overview_id, flows, used))
    title = str(validated_model.get("title", "Master Architecture"))
    locale = "vi" if str(doc_lang).strip().lower().startswith("vi") else "en"
    return {
        "schema_version": 1,
        "diagram_type": "explainer",
        "meta": {"id": _alloc_id("master-architecture", used), "title": title, "locale": locale, "output": "index.html", "quality_profile": quality},
        "answer": {"summary": f"{title} ({validated_model.get('evidence_kind', 'working-tree')})."},
        "panels": panels,
        "sources": [],
    }


def _collect_registry_extra_paths(reg_dir: Path | None) -> list[Path]:
    """Collect registry index.json and nodes/*.json paths when registry is configured."""
    if reg_dir is None or not reg_dir.is_dir():
        return []
    paths: list[Path] = []
    idx_file = reg_dir / "index.json"
    if idx_file.is_file():
        paths.append(idx_file.resolve())
    nodes_dir = reg_dir / "nodes"
    if nodes_dir.is_dir():
        paths.extend(p.resolve() for p in sorted(nodes_dir.glob("*.json")))
    return paths


def _derive_stable_source_paths(
    project_root: Path,
    dest_dir: Path,
    model_file: Path,
    validated_model: dict,
    *,
    reg_dir: Path | None = None,
) -> list[str]:
    """Derive stable project source_paths excluding outputs, dest, and staging directories."""
    dest_rel = dest_dir.resolve().relative_to(project_root).as_posix() if _is_within(dest_dir, project_root) else ""
    model_rel = model_file.resolve().relative_to(project_root).as_posix() if _is_within(model_file, project_root) else ""
    declared = validated_model.get("source_paths")
    base_paths = list(declared) if declared is not None else list(source_fingerprint(project_root).keys())
    model_parent = model_file.parent.resolve()
    extra_abs = [
        *((model_parent / v.get("candidate", "")).resolve() for v in validated_model.get("views", [])),
        *(
            (project_root / src["path"].replace("\\", "/")).resolve()
            for flow in validated_model.get("master", {}).get("flows", [])
            for step in flow.get("steps", [])
            for src in step.get("sources", [])
        ),
        *_collect_registry_extra_paths(reg_dir),
    ]
    for p_abs in extra_abs:
        if _is_within(p_abs, project_root):
            base_paths.append(p_abs.relative_to(project_root).as_posix())

    clean = list(dict.fromkeys(
        p for p in base_paths
        if p != model_rel and ".staging" not in p and "staging." not in p
        and not (dest_rel and (p == dest_rel or p.startswith(dest_rel + "/")))
    ))
    return clean if declared is not None else sorted(clean)


def _assemble_master_manifest(
    project_root: Path,
    dest_dir: Path,
    staging_dir: Path,
    model_file: Path,
    validated_model: dict,
    rendered_views: list[dict],
    child_files: dict[str, str],
    receipts: dict[str, Any],
    source_paths: list[str],
    pre_sources: dict[str, str] | None,
    slice_cache: dict[str, dict[str, str]] | None,
) -> dict[str, Any]:
    """Build aggregate master manifest with rebased artifact path and optional slice cache."""
    aggregate_receipt = {
        "ok": True, "status": "pass", "engine": "archify", "views_count": len(rendered_views), "index": "index.html",
    }
    raw_manifest = build_manifest(
        project=project_root, document=model_file, candidate=model_file,
        artifact=staging_dir / "index.html", receipt=aggregate_receipt,
        evidence_kind=validated_model.get("evidence_kind", "working-tree"),
        revision=validated_model.get("revision"), coverage=validated_model.get("coverage", {}),
        source_paths=source_paths, source_files=pre_sources,
    )
    raw_manifest["artifact_path"] = (dest_dir / "index.html").resolve().relative_to(project_root).as_posix()
    raw_manifest["child_files"] = child_files
    raw_manifest["views"] = rendered_views
    raw_manifest["view_receipts"] = receipts
    if slice_cache is not None:
        raw_manifest["slice_cache"] = slice_cache
    return raw_manifest


def _build_and_publish_manifest(
    project_root: Path,
    dest_dir: Path,
    staging_dir: Path,
    model_file: Path,
    validated_model: dict,
    rendered_views: list[dict],
    child_files: dict[str, str],
    receipts: dict[str, Any],
    source_paths: list[str] | None = None,
    pre_sources: dict[str, str] | None = None,
    pre_model_hash: str | None = None,
    slice_cache: dict[str, dict[str, str]] | None = None,
) -> Path:
    """Construct aggregate manifest, rebase final paths, and publish bundle atomically."""
    if source_paths is None:
        source_paths = _derive_stable_source_paths(project_root, dest_dir, model_file, validated_model)
    if pre_model_hash is not None and _hash_file(model_file) != pre_model_hash:
        raise RuntimeError("Master model modified during render")
    if pre_sources is not None and source_fingerprint(project_root, paths=source_paths) != pre_sources:
        raise RuntimeError("Source or candidate modified during render")

    raw_manifest = _assemble_master_manifest(
        project_root, dest_dir, staging_dir, model_file, validated_model,
        rendered_views, child_files, receipts, source_paths, pre_sources, slice_cache,
    )
    (staging_dir / "manifest.json").write_text(
        json.dumps(raw_manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    published_index = publish_bundle(staging=staging_dir, destination=dest_dir)
    readback = check_manifest(project_root, dest_dir / "manifest.json")
    if readback.get("status") != "current":
        raise RuntimeError(f"Post-publish readback not current: {readback.get('reasons')}")
    return published_index


def _sync_legacy_graph(graph_path: str | Path, out_path: str | Path | None, max_nodes: int) -> bool:
    """Fallback sync for legacy graph.json conversion calls."""
    target_graph = Path(graph_path)
    if not target_graph.is_file():
        sys.stderr.write(f"Warning: Graph file not found: {target_graph}, skipping sync.\n")
        return False

    if out_path:
        target_out = Path(out_path)
    else:
        repo_root = Path(__file__).resolve().parent.parent
        target_out = repo_root / "docs" / "architecture" / "master.architecture.json"

    ir = graphify_to_archify(target_graph, max_nodes=max_nodes)
    atomic_delivery(target_out, json.dumps(ir, indent=2, ensure_ascii=False))
    print(f"Master architecture JSON synchronized: {target_out}")
    return True


def _resolve_sync_paths(
    model: str | Path | None,
    project: str | Path | None,
    out: str | Path | None,
) -> tuple[Path, Path, Path] | None:
    """Resolve project_root, dest_dir, and model_file paths safely."""
    project_root = Path(project).resolve() if project else Path.cwd().resolve()
    if not project_root.is_dir():
        sys.stderr.write(f"Error: Project root directory not found: {project_root}\n")
        return None
    raw_out = Path(out) if out is not None else Path("docs") / "architecture"
    dest_dir = raw_out.resolve() if raw_out.is_absolute() else (project_root / raw_out).resolve()
    raw_m = Path(model) if model is not None else Path("docs") / "tdq" / "models" / "master.model.json"
    model_file = raw_m.resolve() if raw_m.is_absolute() else (project_root / raw_m).resolve()
    if not model_file.is_file():
        sys.stderr.write(f"Error: Master model file not found: {model_file}\n")
        return None
    return project_root, dest_dir, model_file


def _load_and_validate_model(model_file: Path) -> dict | None:
    """Read and validate Master model file."""
    try:
        content = model_file.read_text(encoding="utf-8")
        if not content.strip():
            sys.stderr.write(f"Error: Master model file is empty: {model_file}\n")
            return None
        return validate_model(json.loads(content))
    except (OSError, ValueError, TypeError) as exc:
        sys.stderr.write(f"Error: Master model validation failed: {exc}\n")
        return None


def _resolve_registry_config(
    validated_model: dict[str, Any],
    project_root: Path,
) -> tuple[Path, dict[str, Any]] | None:
    """Return confined (registry_dir, registry_cfg) when master.registry is configured."""
    master = validated_model.get("master")
    if not isinstance(master, dict) or "registry" not in master:
        return None
    reg_cfg = master["registry"]
    if not isinstance(reg_cfg, dict):
        raise ValueError("master.registry must be a dictionary")
    raw_path = reg_cfg.get("path")
    if raw_path is None:
        raw_path = "docs/tdq/models/registry"
    if not isinstance(raw_path, str) or "\n" in raw_path or "\r" in raw_path or not archify_registry._is_safe_relative_path(raw_path):
        raise ValueError(f"master.registry.path must be a safe relative path: {raw_path!r}")
    reg_rel = raw_path.strip().replace("\\", "/")
    root = project_root.resolve()
    cur = root
    for seg in reg_rel.split("/"):
        if not seg or seg == ".":
            continue
        cur = cur / seg
        if cur.is_symlink():
            raise ValueError(f"Registry path cannot contain a symlink: {reg_rel}")
    reg_dir = cur.resolve()
    if not _is_within(reg_dir, root) or reg_dir == root:
        raise ValueError(f"Registry path escapes project root: {reg_rel}")
    if not reg_dir.is_dir():
        raise FileNotFoundError(f"Registry directory not found: {reg_dir}")
    return reg_dir, reg_cfg


def _verify_node_sources_confined(nodes: dict[str, dict[str, Any]], project_root: Path) -> None:
    """Verify every Logic Node source path stays within project_root."""
    root = project_root.resolve()
    for nid, node in nodes.items():
        for src in node.get("sources", []):
            src_abs = (root / str(src["path"]).replace("\\", "/")).resolve()
            if not _is_within(src_abs, root):
                raise ValueError(f"Node '{nid}' source escapes project root: {src['path']}")


def _sync_registry_context(
    reg_dir: Path,
    reg_cfg: dict[str, Any],
    project_root: Path,
    model_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute dirty slices and sync registry index BEFORE source fingerprinting."""
    dirty_info = archify_registry.compute_dirty_set(reg_dir, project_root)
    reg_index = archify_registry.sync_registry_index(reg_dir, project_root, include_planned=False)
    nodes, node_paths, _ = archify_registry._load_registry_nodes(reg_dir)
    _verify_node_sources_confined(nodes, project_root)
    changed_index = False
    if reg_cfg.get("root_flows"):
        missing = [rf for rf in reg_cfg["root_flows"] if rf not in nodes]
        if missing:
            raise ValueError(f"master.registry.root_flows references unknown node(s): {missing}")
        desired_roots = list(reg_cfg["root_flows"])
        if reg_index.get("root_flows") != desired_roots:
            reg_index["root_flows"] = desired_roots
            changed_index = True
    if reg_cfg.get("max_depth") is not None:
        desired_depth = int(reg_cfg["max_depth"])
        if reg_index.get("max_depth") != desired_depth:
            reg_index["max_depth"] = desired_depth
            changed_index = True
    if changed_index:
        archify_registry._atomic_write_json(reg_dir / "index.json", reg_index)
    if isinstance(model_data, dict):
        cov = archify_registry.evaluate_master_coverage(model_data, reg_dir, project_root)
        if cov["enabled"] and not cov["ok"]:
            raise ValueError("Master coverage gate failed: " + "; ".join(cov["reasons"][:10]))
    _log(f"registry pre-sync: nodes={len(nodes)} dirty_slices={dirty_info['dirty_slices']}")
    return {
        "reg_dir": reg_dir,
        "reg_cfg": reg_cfg,
        "dirty_info": dirty_info,
        "reg_index": reg_index,
        "nodes": nodes,
        "node_paths": node_paths,
    }


def _compute_slice_hash(owner_nodes: list[dict[str, Any]]) -> str:
    """Compute deterministic combined AST + sub_flow hash for a slice."""
    payload = [
        {
            "node_id": n["node_id"],
            "ast_symbol_sha256": n["fingerprint"].get("ast_symbol_sha256"),
            "sub_flow": n.get("sub_flow"),
        }
        for n in sorted(owner_nodes, key=lambda item: item["node_id"])
    ]
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _wf_node_id(step: dict[str, Any], used_ids: set[str]) -> str:
    """Choose a schema-safe workflow node id preserving target_node_id when unique."""
    target = step.get("target_node_id")
    if isinstance(target, str) and _WORKFLOW_ID_RE.fullmatch(target) and target not in used_ids:
        used_ids.add(target)
        return target
    raw = str(step.get("step_id") or "step")
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "_", raw)
    if not cleaned or not cleaned[0].isalpha():
        cleaned = f"s_{cleaned}"
    cand, idx = cleaned, 2
    while cand in used_ids:
        cand, idx = f"{cleaned}_{idx}", idx + 1
    used_ids.add(cand)
    return cand


def _build_slice_workflow_candidate(
    owner_nodes: list[dict[str, Any]],
    slice_id: str,
    quality: str,
    doc_lang: str,
) -> dict[str, Any]:
    """Build valid workflow v2 candidate JSON from owning node sub_flow."""
    primary = owner_nodes[0]
    sub_flow = primary.get("sub_flow") or {}
    lane_defs = {
        "main": {"id": "main", "label": "Main Flow", "variant": "normal"},
        "branch": {"id": "branch", "label": "Branch", "variant": "normal"},
        "error": {"id": "error", "label": "Error Path", "variant": "exception"},
    }
    used_ids: set[str] = set()
    step_to_wf: dict[str, str] = {}
    lanes_seen: list[str] = []
    wf_nodes: list[dict[str, Any]] = []
    for idx, step in enumerate(sub_flow.get("steps", [])):
        lane = str(step.get("lane") or "main")
        if lane not in lane_defs:
            lane = "main"
        if lane not in lanes_seen:
            lanes_seen.append(lane)
        wf_id = _wf_node_id(step, used_ids)
        step_to_wf[str(step["step_id"])] = wf_id
        ntype = "security" if lane == "error" else ("cloud" if lane == "branch" else "backend")
        entry: dict[str, Any] = {
            "id": wf_id,
            "lane": lane,
            "col": max(0, min(5, int(step.get("col", idx)))),
            "type": ntype,
            "label": str(step.get("label") or step["step_id"]),
        }
        if step.get("cycle_back_to"):
            entry["sublabel"] = f"cycle -> {step['cycle_back_to']}"
        wf_nodes.append(entry)
    wf_edges = _build_slice_workflow_edges(sub_flow.get("edges", []), step_to_wf)
    locale = "vi" if str(doc_lang).strip().lower().startswith("vi") else "en"
    return {
        "schema_version": 2,
        "diagram_type": "workflow",
        "meta": {"title": str(primary.get("title") or slice_id), "output": f"{slice_id}.html", "locale": locale, "quality_profile": quality},
        "lanes": [lane_defs[ln] for ln in (lanes_seen or ["main"])],
        "nodes": wf_nodes,
        "edges": wf_edges,
    }


def _build_slice_workflow_edges(raw_edges: list[dict[str, Any]], step_to_wf: dict[str, str]) -> list[dict[str, Any]]:
    """Map sub_flow edges to schema-valid workflow edges."""
    edges: list[dict[str, Any]] = []
    for idx, edge in enumerate(raw_edges):
        src = step_to_wf.get(str(edge.get("from", "")))
        dst = step_to_wf.get(str(edge.get("to", "")))
        if not src or not dst or src == dst:
            continue
        item: dict[str, Any] = {"id": f"e_{idx}", "from": src, "to": dst, "variant": "default"}
        if isinstance(edge.get("label"), str) and edge["label"].strip():
            item["label"] = edge["label"].strip()
        edges.append(item)
    return edges


def _build_placeholder_svg(owner_nodes: list[dict[str, Any]], slice_id: str) -> str:
    """Build clean fallback SVG without inline handlers when rendered HTML lacks <svg>."""
    steps = (owner_nodes[0].get("sub_flow") or {}).get("steps", [])
    groups: list[str] = []
    for idx, step in enumerate(steps):
        target_id = str(step.get("target_node_id") or step.get("step_id") or f"step-{idx}")
        label = str(step.get("label") or target_id)
        x = 24 + idx * 172
        groups.append(
            f'<g id="node-{html.escape(target_id, quote=True)}" '
            f'data-node-id="{html.escape(target_id, quote=True)}" '
            f'data-node-label="{html.escape(label, quote=True)}" tabindex="0" role="button">'
            f'<rect x="{x}" y="30" width="144" height="56" rx="8" class="c-backend"/>'
            f'<text x="{x + 72}" y="62" class="t-primary" text-anchor="middle">{html.escape(label)}</text>'
            f"</g>"
        )
    width = max(420, len(steps) * 172 + 48)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 140" '
        f'data-slice-id="{html.escape(slice_id, quote=True)}">{"".join(groups)}</svg>'
    )


def _extract_svg_from_html(html_text: str, owner_nodes: list[dict[str, Any]], slice_id: str) -> str:
    """Extract verbatim <svg>...</svg> from HTML or return clean placeholder SVG."""
    matches = _SVG_BLOCK_RE.findall(html_text)
    if matches:
        return max(matches, key=lambda m: (1 if "data-node-id" in m else 0, len(m)))
    return _build_placeholder_svg(owner_nodes, slice_id)


def _svg_covers_owner_steps(svg_text: str, owner_nodes: list[dict[str, Any]]) -> bool:
    """Return True when extracted SVG contains at least one registered target/step ID."""
    expected: set[str] = set()
    for node in owner_nodes:
        for st in (node.get("sub_flow") or {}).get("steps") or []:
            if isinstance(st, dict):
                if st.get("target_node_id"):
                    expected.add(str(st["target_node_id"]))
                if st.get("step_id"):
                    expected.add(str(st["step_id"]))
    if not expected:
        return True
    found = set(re.findall(r'data-node-id="([^"]+)"', svg_text))
    return bool(found & expected)


def _render_single_slice(
    slice_id: str,
    owner_nodes: list[dict[str, Any]],
    staging_dir: Path,
    project_root: Path,
    quality: str,
    doc_lang: str,
) -> str:
    """Render one dirty or missing sub-flow slice to clean SVG text."""
    view_html = staging_dir / f"{slice_id}.html"
    if view_html.is_file():
        extracted = _extract_svg_from_html(view_html.read_text(encoding="utf-8"), owner_nodes, slice_id)
        if _svg_covers_owner_steps(extracted, owner_nodes):
            _log(f"extracting slice svg from view html slice_id={slice_id}")
            return extracted
        _log(f"ignoring mismatched static view html for slice_id={slice_id}; rendering from registry steps")

    cand_payload = _build_slice_workflow_candidate(owner_nodes, slice_id, quality, doc_lang)
    with tempfile.TemporaryDirectory(prefix="tdq-slice-") as tmp_dir:
        tmp_root = Path(tmp_dir)
        tmp_cand = tmp_root / "cand.json"
        tmp_html = tmp_root / "slice.html"
        tmp_cand.write_text(json.dumps(cand_payload, indent=2, ensure_ascii=False), encoding="utf-8")
        res = run_finalize(
            diagram_type="workflow",
            candidate_path=tmp_cand,
            output_path=tmp_html,
            quality=quality,
            repo_root=project_root,
        )
        if not res.status or not tmp_html.is_file():
            raise RuntimeError(f"Failed to finalize slice '{slice_id}': {res.receipt}")
        _log(f"rendered dirty slice_id={slice_id}")
        return _extract_svg_from_html(tmp_html.read_text(encoding="utf-8"), owner_nodes, slice_id)


def _should_render_slice(
    slice_id: str,
    slice_hash: str,
    dirty_slices: set[str],
    dest_dir: Path,
    prior_manifest: dict[str, Any] | None,
    incremental: bool,
) -> bool:
    """Decide whether slice_id must be rendered or can be reused from dest_dir/slices."""
    if not incremental or slice_id in dirty_slices or prior_manifest is None:
        return True
    dest_svg = dest_dir / "slices" / f"{slice_id}.svg"
    if not dest_svg.is_file():
        return True
    prior_cache = (prior_manifest.get("slice_cache") or {}).get(slice_id)
    if not isinstance(prior_cache, dict) or prior_cache.get("hash") != slice_hash:
        return True
    exp_child = str((prior_manifest.get("child_files") or {}).get(f"slices/{slice_id}.svg") or "").lower()
    return not exp_child or _hash_file(dest_svg).lower() != exp_child


def _stage_registry_slices(
    slice_owners: dict[str, list[dict[str, Any]]],
    staging_dir: Path,
    dest_dir: Path,
    prior_manifest: dict[str, Any] | None,
    dirty_slices: set[str],
    project_root: Path,
    quality: str,
    doc_lang: str,
    incremental: bool,
) -> tuple[dict[str, str], dict[str, str], dict[str, dict[str, str]]]:
    """Render dirty/missing slices and reuse clean slices into staging_dir/slices."""
    slices_dir = staging_dir / "slices"
    slices_dir.mkdir(parents=True, exist_ok=True)
    slices_map: dict[str, str] = {}
    slice_children: dict[str, str] = {}
    slice_cache: dict[str, dict[str, str]] = {}

    for sid in sorted(slice_owners):
        owners = slice_owners[sid]
        s_hash = _compute_slice_hash(owners)
        out_svg = slices_dir / f"{sid}.svg"
        if _should_render_slice(sid, s_hash, dirty_slices, dest_dir, prior_manifest, incremental):
            svg_text = _render_single_slice(sid, owners, staging_dir, project_root, quality, doc_lang)
            out_svg.write_text(svg_text, encoding="utf-8")
        else:
            svg_text = (dest_dir / "slices" / f"{sid}.svg").read_text(encoding="utf-8")
            out_svg.write_text(svg_text, encoding="utf-8")
            _log(f"reused clean slice_id={sid}")
        slices_map[sid] = svg_text
        slice_children[f"slices/{sid}.svg"] = _hash_file(out_svg)
        slice_cache[sid] = {"hash": s_hash}
    return slices_map, slice_children, slice_cache


def _populate_registry_staging(
    reg_ctx: dict[str, Any],
    validated_model: dict[str, Any],
    staging_dir: Path,
    dest_dir: Path,
    prior_manifest: dict[str, Any] | None,
    child_files: dict[str, str],
    project_root: Path,
    quality: str,
    doc_lang: str,
    incremental: bool,
) -> dict[str, dict[str, str]]:
    """Stage slices, nodes JSON, registry-bundle.js, and lazy portal index.html."""
    nodes = reg_ctx["nodes"]
    slice_owners: dict[str, list[dict[str, Any]]] = {}
    for nid in sorted(nodes):
        sf = nodes[nid].get("sub_flow")
        if isinstance(sf, dict) and sf.get("slice_id"):
            slice_owners.setdefault(str(sf["slice_id"]), []).append(nodes[nid])

    slices_map, slice_children, slice_cache = _stage_registry_slices(
        slice_owners, staging_dir, dest_dir, prior_manifest,
        set(reg_ctx["dirty_info"].get("dirty_slices", [])), project_root, quality, doc_lang, incremental,
    )
    child_files.update(slice_children)

    nodes_dir = staging_dir / "nodes"
    nodes_dir.mkdir(parents=True, exist_ok=True)
    for nid in sorted(nodes):
        dst_node = nodes_dir / f"{nid}.json"
        dst_node.write_text(reg_ctx["node_paths"][nid].read_text(encoding="utf-8"), encoding="utf-8")
        child_files[f"nodes/{nid}.json"] = _hash_file(dst_node)

    bundle_path = staging_dir / "registry-bundle.js"
    bundle_path.write_text(
        archify_portal.build_registry_bundle_js(reg_ctx["reg_index"], slices_map, nodes), encoding="utf-8"
    )
    child_files["registry-bundle.js"] = _hash_file(bundle_path)

    shell_html = archify_portal.build_portal_shell(
        reg_ctx["reg_index"], slices_map, nodes,
        mode="lazy", title=str(validated_model.get("title") or "Archify Portal"), doc_lang=doc_lang,
    )
    if len(shell_html.encode("utf-8")) >= 300_000:
        raise RuntimeError("Portal shell index.html exceeded 300_000 byte lazy budget")
    (staging_dir / "index.html").write_text(shell_html, encoding="utf-8")
    return slice_cache


def _build_legacy_index_to_staging(
    validated_model: dict[str, Any],
    rendered_views: list[dict],
    staging_dir: Path,
    project_root: Path,
    quality: str,
    doc_lang: str,
    child_files: dict[str, str],
    receipts: dict[str, Any],
) -> None:
    """Build index.html via explainer finalize or legacy HTML table when registry is absent."""
    index_out = staging_dir / "index.html"
    if "master" not in validated_model:
        index_out.write_text(_generate_index_html(validated_model, rendered_views), encoding="utf-8")
        return
    master_cand = staging_dir / "master.candidate.json"
    master_cand.write_text(
        json.dumps(_build_master_explainer(validated_model, quality, doc_lang=doc_lang), indent=2),
        encoding="utf-8",
    )
    res = run_finalize(
        diagram_type="explainer", candidate_path=master_cand, output_path=index_out,
        quality=quality, repo_root=project_root,
    )
    if not res.status or not index_out.is_file():
        raise RuntimeError(f"Failed to finalize master explainer: {res.receipt}")
    if doc_lang.startswith("vi"):
        index_out.write_text(_localize_explainer_html_vi(index_out.read_text(encoding="utf-8")), encoding="utf-8")
    child_files["master.candidate.json"] = _hash_file(master_cand)
    receipts["master"] = res.receipt


def _execute_sync_staging(
    project_root: Path,
    dest_dir: Path,
    staging_dir: Path,
    model_file: Path,
    validated_model: dict[str, Any],
    reg_ctx: dict[str, Any] | None,
    quality: str,
    incremental: bool,
    full: bool,
) -> Path:
    """Execute staging build and atomic publication for master sync."""
    use_incremental = bool(incremental) and not bool(full) and (reg_ctx is not None)
    reg_dir = reg_ctx["reg_dir"] if reg_ctx is not None else None
    source_paths = _derive_stable_source_paths(
        project_root, dest_dir, model_file, validated_model, reg_dir=reg_dir
    )
    pre_sources = source_fingerprint(project_root, paths=source_paths)
    pre_model_hash = _hash_file(model_file)
    prior_manifest = _load_prior_manifest(dest_dir) if use_incremental else None

    rendered_views, child_files, receipts = _render_views_to_staging(
        validated_model.get("views", []), model_file.parent.resolve(), staging_dir, project_root, quality,
        dest_dir=dest_dir, prior_manifest=prior_manifest, pre_sources=pre_sources,
        validated_model=validated_model, incremental=use_incremental,
    )
    doc_lang = _read_doc_lang(project_root)
    slice_cache: dict[str, dict[str, str]] | None = None
    if reg_ctx is not None:
        slice_cache = _populate_registry_staging(
            reg_ctx, validated_model, staging_dir, dest_dir, prior_manifest,
            child_files, project_root, quality, doc_lang, use_incremental,
        )
    else:
        _build_legacy_index_to_staging(
            validated_model, rendered_views, staging_dir, project_root, quality, doc_lang, child_files, receipts
        )
    return _build_and_publish_manifest(
        project_root, dest_dir, staging_dir, model_file, validated_model,
        rendered_views, child_files, receipts,
        source_paths=source_paths, pre_sources=pre_sources, pre_model_hash=pre_model_hash, slice_cache=slice_cache,
    )


def sync_master(
    model: str | Path | None = None,
    project: str | Path | None = None,
    out: str | Path | None = None,
    *,
    graph_path: str | Path | None = None,
    out_path: str | Path | None = None,
    max_nodes: int = 25,
    quality: str = "showcase",
    incremental: bool = True,
    full: bool = False,
) -> bool:
    """Synchronize Master architecture bundle (legacy or incremental portal registry)."""
    if graph_path is not None and model is None:
        return _sync_legacy_graph(graph_path, out_path, max_nodes)
    paths = _resolve_sync_paths(model, project, out)
    if paths is None:
        return False
    project_root, dest_dir, model_file = paths
    validated_model = _load_and_validate_model(model_file)
    if validated_model is None or not _verify_committed_revision(project_root, validated_model, model_file):
        return False
    if not _verify_candidate_confinement(model_file, validated_model.get("views", [])):
        return False
    if not _verify_master_sources(validated_model, project_root):
        return False

    dest_dir.parent.mkdir(parents=True, exist_ok=True)
    staging_dir = dest_dir.parent / f".staging.{uuid.uuid4().hex}"
    staging_dir.mkdir(parents=True, exist_ok=True)
    try:
        reg_pair = _resolve_registry_config(validated_model, project_root)
        reg_ctx = _sync_registry_context(reg_pair[0], reg_pair[1], project_root, validated_model) if reg_pair else None
        published_index = _execute_sync_staging(
            project_root, dest_dir, staging_dir, model_file, validated_model, reg_ctx, quality, incremental, full
        )
        _log(f"sync_master published index={published_index} incremental={bool(incremental and not full)}")
        print(f"Master architecture published: {published_index}")
        return True
    except (OSError, ValueError, RuntimeError, TypeError, LookupError, subprocess.SubprocessError) as exc:
        sys.stderr.write(f"Error during sync_master: {exc}\n")
        return False
    finally:
        if staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)


def _apply_master_coverage_check(
    project_root: Path,
    status_val: str,
    reasons: list[str],
) -> tuple[str, bool, list[str], list[str]]:
    """Evaluate coverage_contract when present in docs/tdq/models/master.model.json."""
    model_path = project_root / "docs" / "tdq" / "models" / "master.model.json"
    if not model_path.is_file():
        return status_val, False, [], []
    try:
        model_data = json.loads(model_path.read_text(encoding="utf-8"))
        reg_pair = _resolve_registry_config(model_data, project_root)
        if not reg_pair:
            return status_val, False, [], []
        cov = archify_registry.evaluate_master_coverage(model_data, reg_pair[0], project_root)
        if not cov.get("enabled"):
            return status_val, False, [], []
        if not cov.get("ok"):
            reasons.extend(cov.get("reasons", []))
            if status_val == "current":
                status_val = "stale"
        return status_val, True, list(cov.get("coverage_gaps", [])), list(cov.get("spine_errors", []))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        reasons.append(f"Error evaluating master coverage contract: {exc}")
        return ("invalid" if status_val != "absent" else status_val), True, [], [str(exc)]


def check_master_status(
    project: str | Path | None = None,
    manifest: str | Path | None = None,
) -> dict:
    """Inspect status of Master architecture bundle, freshness, and child tampering."""
    project_root = Path(project).resolve() if project else Path.cwd().resolve()
    manifest_path = (
        (Path(manifest) if Path(manifest).is_absolute() else (project_root / manifest)).resolve()
        if manifest
        else (project_root / "docs" / "architecture" / "manifest.json")
    )
    if not manifest_path.is_file():
        return {"status": "absent", "reasons": [f"Master manifest not found: {manifest_path}"]}

    res = check_manifest(project_root, manifest_path)
    status_val = res.get("status", "invalid")
    reasons = list(res.get("reasons", []))
    try:
        man_data = json.loads(manifest_path.read_text(encoding="utf-8"))
        bundle_dir = manifest_path.parent
        for child_name, exp_hash in man_data.get("child_files", {}).items():
            child_file = bundle_dir / child_name
            if not child_file.is_file():
                reasons.append(f"Child file missing: {child_name}")
                status_val = "stale" if status_val == "current" else status_val
            elif _hash_file(child_file).lower() != exp_hash.lower():
                reasons.append(f"Child file tampered: {child_name}")
                status_val = "stale" if status_val == "current" else status_val
    except (OSError, ValueError, TypeError) as exc:
        reasons.append(f"Error reading manifest child files: {exc}")
        status_val = "invalid"
    status_val, cov_enabled, gaps, spine_errors = _apply_master_coverage_check(project_root, status_val, reasons)
    manifest_rel = (
        manifest_path.resolve().relative_to(project_root).as_posix()
        if _is_within(manifest_path, project_root)
        else str(manifest_path)
    )
    out: dict[str, Any] = {
        "status": status_val,
        "reasons": reasons,
        "manifest_path": manifest_rel,
    }
    if cov_enabled:
        out["coverage_gaps"] = gaps
        out["spine_errors"] = spine_errors
    return out


def _check_bundle_child_tampering(man_path: Path) -> list[str]:
    """Return list of missing or tampered child_files declared in manifest."""
    tamper_reasons: list[str] = []
    try:
        man_data = json.loads(man_path.read_text(encoding="utf-8"))
        bundle_dir = man_path.parent
        for child_name, exp_hash in man_data.get("child_files", {}).items():
            child_file = bundle_dir / child_name
            if not child_file.is_file():
                tamper_reasons.append(f"Child file missing: {child_name}")
            elif _hash_file(child_file).lower() != exp_hash.lower():
                tamper_reasons.append(f"Child file tampered: {child_name}")
    except (OSError, ValueError, TypeError) as exc:
        _log(f"skipped child check while reading {man_path}: {exc}")
    return tamper_reasons


def verify_document_and_manifest(
    document: str | Path,
    manifest: str | Path,
    project: str | Path | None = None,
) -> dict:
    """Verify document binding and manifest freshness."""
    project_root = Path(project).resolve() if project else Path.cwd().resolve()
    doc_path = Path(document) if Path(document).is_absolute() else (project_root / document).resolve()
    man_path = Path(manifest) if Path(manifest).is_absolute() else (project_root / manifest).resolve()
    if not doc_path.is_file():
        return {"status": "invalid", "reasons": [f"Document not found: {doc_path}"]}
    if not man_path.is_file():
        return {"status": "invalid", "reasons": [f"Manifest not found: {man_path}"]}

    b_res = check_binding(doc_path, man_path)
    m_res = check_manifest(project_root, man_path)
    reasons: list[str] = []
    if not b_res.get("valid") or b_res.get("status") != "current":
        reasons.extend(b_res.get("reasons", []))
    if m_res.get("status") != "current":
        reasons.extend(m_res.get("reasons", []))
    reasons.extend(_check_bundle_child_tampering(man_path))

    if "invalid" in (b_res.get("status"), m_res.get("status")):
        status_val = "invalid"
    elif reasons:
        status_val = "stale"
    else:
        status_val = "current"
    return {"status": status_val, "reasons": reasons, "binding": b_res, "manifest": m_res}


def handle_check(_args: argparse.Namespace) -> int:
    """Handle CLI check sub-command."""
    try:
        res = check_environment()
        print(json.dumps(res, indent=2))
        return 0 if res.get("ready") else 1
    except (OSError, RuntimeError, ValueError) as exc:
        sys.stderr.write(f"Error checking environment: {exc}\n")
        return 1


def _prepare_render_paths(args: argparse.Namespace) -> tuple[Path, Path, Path, Path | None, bytes | None]:
    """Validate inputs and resolve project_root, cand_path, out_path, doc_path."""
    project_root = Path(args.repo_root).resolve() if args.repo_root else Path.cwd().resolve()
    if not project_root.is_dir():
        raise FileNotFoundError(f"Project root not found: {project_root}")

    cand_path = Path(args.candidate) if Path(args.candidate).is_absolute() else (project_root / args.candidate).resolve()
    if not cand_path.is_file():
        raise FileNotFoundError(f"Candidate file not found: {cand_path}")
    out_path = Path(args.out) if Path(args.out).is_absolute() else (project_root / args.out).resolve()

    doc_path: Path | None = None
    doc_original_bytes: bytes | None = None
    if args.document:
        doc_path = Path(args.document) if Path(args.document).is_absolute() else (project_root / args.document).resolve()
        if not doc_path.is_file():
            raise FileNotFoundError(f"Document file not found: {doc_path}")
        doc_original_bytes = doc_path.read_bytes()
    return project_root, cand_path, out_path, doc_path, doc_original_bytes


def _promote_staged_artifacts(temp_out: Path, out_path: Path) -> list[Path]:
    """Promote staged HTML artifact and any matching engine sidecars to final destination."""
    promoted: list[Path] = []
    temp_dir = temp_out.parent
    temp_prefix = temp_out.stem
    os.replace(temp_out, out_path)
    promoted.append(out_path)

    for item in temp_dir.glob(f"{temp_prefix}*"):
        if item.is_file() and item != temp_out:
            suffix = item.name[len(temp_prefix):]
            dest_item = out_path.parent / f"{out_path.stem}{suffix}"
            try:
                os.replace(item, dest_item)
                promoted.append(dest_item)
            except OSError as exc:
                _log(f"failed promoting sidecar {item.name}: {exc}")
    return promoted


_MODULE_ROOT_MARKERS = (
    "__init__.py", "mod.rs", "lib.rs", "main.rs", "index.ts", "index.tsx",
    "index.js", "index.jsx", "Cargo.toml", "pyproject.toml", "package.json",
)
_REPO_ROOT_MARKERS = (
    "pyproject.toml", "Cargo.toml", "package.json", "tdq-config.json",
    "AGENTS.md", "CLAUDE.md", "docs/kien-truc.md",
)


def _is_planned_output_or_staging(rel_str: str, output_excluded: set[str]) -> bool:
    name = posixpath.basename(rel_str)
    if rel_str in output_excluded or name.startswith((".tmp.", ".bak.")):
        return True
    return name.endswith((".manifest.json", ".receipt.json")) or _is_excluded(Path(rel_str))


def _expand_planned_raw_paths(raw: str) -> list[str]:
    cleaned = re.sub(r":L?\d+(?:-L?\d+)?$", "", raw.strip().strip("`")).replace("\\", "/")
    if not cleaned:
        return []
    m_brace = re.search(r"\{([^{}]+)\}", cleaned)
    if not m_brace:
        return [cleaned]
    prefix, suffix = cleaned[:m_brace.start()], cleaned[m_brace.end():]
    return [f"{prefix}{part.strip()}{suffix}" for part in m_brace.group(1).split(",") if part.strip()]


def _normalize_planned_rel(raw: str, resolved_root: Path) -> str | None:
    if not raw or (len(raw) >= 2 and raw[1] == ":"):
        return None
    cand_p = Path(raw)
    if cand_p.is_absolute():
        if not _is_within(cand_p, resolved_root):
            return None
        return cand_p.resolve().relative_to(resolved_root).as_posix()
    norm = posixpath.normpath(raw)
    if norm in ("", ".") or norm == ".." or norm.startswith("../"):
        return None
    return norm.rstrip("/")


def _collect_module_root_files(
    dir_abs: Path, resolved_root: Path, output_excluded: set[str], existing: set[str], limit: int = 0
) -> int:
    added = 0
    if dir_abs == resolved_root or not dir_abs.is_dir() or not _is_within(dir_abs, resolved_root):
        return 0
    for child in sorted(dir_abs.iterdir(), key=lambda p: p.name):
        if child.is_symlink() and not _is_within(child, resolved_root):
            continue
        if not child.is_file():
            continue
        rel = child.resolve().relative_to(resolved_root).as_posix()
        if not _is_planned_output_or_staging(rel, output_excluded):
            existing.add(rel)
            added += 1
            if limit and added >= limit:
                break
    return added


def _collect_parent_module_roots(
    resolved_root: Path, missing_rel: str, output_excluded: set[str], existing: set[str]
) -> None:
    cur = Path(missing_rel).parent
    while str(cur) not in ("", "."):
        anc_abs = resolved_root / cur
        if anc_abs.is_dir() and _is_within(anc_abs, resolved_root) and not _is_excluded(cur):
            for marker in _MODULE_ROOT_MARKERS:
                mp = anc_abs / marker
                if mp.is_file() and _is_within(mp, resolved_root):
                    rel = mp.resolve().relative_to(resolved_root).as_posix()
                    if not _is_planned_output_or_staging(rel, output_excluded):
                        existing.add(rel)
        cur = cur.parent
    for marker in _REPO_ROOT_MARKERS:
        mp = resolved_root / marker
        if mp.is_file() and _is_within(mp, resolved_root):
            rel = mp.resolve().relative_to(resolved_root).as_posix()
            if rel not in output_excluded:
                existing.add(rel)


def _resolve_planned_glob(
    item: str, resolved_root: Path, output_excluded: set[str], existing: set[str], missing: set[str]
) -> None:
    norm = _normalize_planned_rel(item, resolved_root)
    if not norm:
        return
    if norm.endswith("/**"):
        prefix = norm[:-3].rstrip("/")
        if prefix and (resolved_root / prefix).is_dir():
            if _collect_module_root_files(resolved_root / prefix, resolved_root, output_excluded, existing) == 0:
                _collect_parent_module_roots(resolved_root, f"{prefix}/_anchor", output_excluded, existing)
            return
    hits = 0
    for matched in sorted(resolved_root.glob(norm)):
        if matched.is_file() and _is_within(matched, resolved_root):
            rel = matched.resolve().relative_to(resolved_root).as_posix()
            if not _is_planned_output_or_staging(rel, output_excluded):
                existing.add(rel)
                hits += 1
    if hits == 0:
        missing.add(norm)
        _collect_parent_module_roots(resolved_root, norm, output_excluded, existing)


def _resolve_planned_item(
    item: str, resolved_root: Path, output_excluded: set[str], existing: set[str], missing: set[str]
) -> None:
    if "*" in item or "?" in item:
        _resolve_planned_glob(item, resolved_root, output_excluded, existing, missing)
        return
    norm = _normalize_planned_rel(item, resolved_root)
    if not norm:
        return
    target = resolved_root / norm
    if not _is_within(target, resolved_root):
        return
    try:
        canon = target.resolve()
    except OSError:
        return
    if canon.is_file():
        rel = canon.relative_to(resolved_root).as_posix()
        if rel not in output_excluded and not Path(rel).name.startswith((".tmp.", ".bak.")):
            existing.add(rel)
    elif canon.is_dir():
        if _collect_module_root_files(canon, resolved_root, output_excluded, existing) == 0:
            _collect_parent_module_roots(resolved_root, f"{norm}/_anchor", output_excluded, existing)
    else:
        missing.add(norm)
        _collect_parent_module_roots(resolved_root, norm, output_excluded, existing)


def _extract_planned_source_evidence(
    project_root: Path,
    cand_path: Path,
    output_excluded: set[str],
) -> tuple[list[str], list[str]]:
    """Return `(existing_sources, missing_targets)` for planned evidence rendering."""
    raw_paths: set[str] = set()
    resolved_root = project_root.resolve()
    existing: set[str] = set()
    missing: set[str] = set()
    if _is_within(cand_path, resolved_root):
        cand_rel = cand_path.resolve().relative_to(resolved_root).as_posix()
        if cand_rel not in output_excluded:
            existing.add(cand_rel)
    try:
        cand_data = json.loads(cand_path.read_text(encoding="utf-8"))
        _extract_json_source_paths(cand_data, raw_paths)
        for sp in (cand_data.get("source_paths") or []) if isinstance(cand_data, dict) else []:
            if isinstance(sp, str) and sp.strip():
                raw_paths.add(sp.strip())
    except (OSError, ValueError) as exc:
        _log(f"skip planned source extraction for {cand_path}: {exc}")
    for raw in sorted(raw_paths):
        for expanded in _expand_planned_raw_paths(raw):
            _resolve_planned_item(expanded, resolved_root, output_excluded, existing, missing)
    return sorted(existing), sorted(missing)


def _extract_planned_source_paths(
    project_root: Path,
    cand_path: Path,
    output_excluded: set[str],
) -> list[str]:
    """Return sorted existing repo-relative paths cited by candidate plus candidate itself."""
    return _extract_planned_source_evidence(project_root, cand_path, output_excluded)[0]


def _candidate_digest_scope(cand_path: Path) -> str | None:
    """Return 'ba-preview' when candidate uses the compact BA preview profile."""
    try:
        cand_data = json.loads(cand_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if isinstance(cand_data, dict) and cand_data.get("schema_profile") == "ba-preview":
        return "ba-preview"
    return None


def _deliver_render_manifest(
    project_root: Path,
    doc_path: Path,
    cand_path: Path,
    out_path: Path,
    manifest_path: Path,
    receipt: dict,
    evidence_kind: str,
    request: str | None,
    lane: str | None,
    widget_path: Path | None = None,
) -> None:
    """Build manifest with scoped planned or whole-repo sources, deliver, and bind doc."""
    output_excluded: set[str] = set()
    targets = [out_path, manifest_path, doc_path, out_path.with_suffix(".receipt.json")]
    if widget_path is not None:
        targets.append(widget_path)
    for p in targets:
        if _is_within(p, project_root):
            output_excluded.add(p.resolve().relative_to(project_root).as_posix())
    missing_targets: list[str] = []
    if evidence_kind == "planned":
        clean_sources, missing_targets = _extract_planned_source_evidence(project_root, cand_path, output_excluded)
    else:
        all_sources = source_fingerprint(project_root)
        excluded_rel = set(output_excluded)
        if _is_within(cand_path, project_root):
            excluded_rel.add(cand_path.resolve().relative_to(project_root).as_posix())
        clean_sources = [s for s in all_sources if s not in excluded_rel]
    digest_scope = _candidate_digest_scope(cand_path) if evidence_kind == "planned" else None
    manifest = build_manifest(
        project=project_root, document=doc_path, candidate=cand_path, artifact=out_path,
        receipt=receipt, evidence_kind=evidence_kind, request=request, lane=lane,
        source_paths=clean_sources, document_digest_scope=digest_scope,
    )
    if evidence_kind == "planned":
        manifest["planned_missing_targets"] = missing_targets
    atomic_delivery(manifest_path, json.dumps(manifest, indent=2, ensure_ascii=False))
    bind_document(doc_path, manifest_path)


def _restore_or_unlink(had_orig: bool, backup_path: Path, target_path: Path) -> None:
    """Restore target_path from backup_path if it existed, else unlink newly created target."""
    if had_orig:
        if backup_path.is_file():
            try:
                os.replace(backup_path, target_path)
            except OSError as exc:
                sys.stderr.write(
                    f"Warning: Failed to restore {target_path} from backup. "
                    f"Backup preserved at: {backup_path} (error: {exc})\n"
                )
        return
    if target_path.exists():
        try:
            target_path.unlink()
        except OSError as exc:
            _log(f"failed cleanup of {target_path}: {exc}")


def _rollback_render_transaction(
    had_out: bool,
    backup_out: Path,
    out_path: Path,
    had_manifest: bool,
    backup_manifest: Path,
    manifest_path: Path,
    had_receipt: bool,
    backup_receipt: Path,
    receipt_path: Path,
    doc_path: Path | None,
    doc_original_bytes: bytes | None,
    temp_out: Path,
) -> None:
    """Full transactional rollback preserving backup if restore fails."""
    _restore_or_unlink(had_out, backup_out, out_path)
    _restore_or_unlink(had_manifest, backup_manifest, manifest_path)
    _restore_or_unlink(had_receipt, backup_receipt, receipt_path)
    if doc_path and doc_original_bytes is not None:
        try:
            doc_path.write_bytes(doc_original_bytes)
        except OSError as exc:
            sys.stderr.write(f"Warning: Failed to restore document content: {exc}\n")
    if temp_out.exists():
        try:
            temp_out.unlink()
        except OSError as exc:
            _log(f"failed removing temp output {temp_out}: {exc}")


def _is_drilldown_strict(allow_shallow: bool = False) -> bool:
    """Return True unless strict Richness Gate is explicitly disabled via flag or env."""
    if allow_shallow:
        return False
    return os.environ.get("TDQ_ARCHIFY_STRICT", "1") != "0"


def _render_drilldown_to_temp(
    cand_path: Path,
    temp_out: Path,
    project_root: Path,
    *,
    strict: bool | None = None,
) -> FinalizeResult:
    """Render standalone <= 4 level drill-down HTML via archify_portal without calling node."""
    enforce_strict = _is_drilldown_strict() if strict is None else bool(strict)
    try:
        candidate = json.loads(cand_path.read_text(encoding="utf-8"))
        doc_lang = _read_doc_lang(project_root)
        html_text = archify_portal.render_drilldown_standalone(candidate, doc_lang=doc_lang, strict=enforce_strict)
        temp_out.write_text(html_text, encoding="utf-8")
        _log(
            f"rendered standalone drilldown candidate={cand_path.name} "
            f"strict={enforce_strict} bytes={len(html_text.encode('utf-8'))}"
        )
        return FinalizeResult(
            status=True,
            receipt={"ok": True, "status": "pass", "engine": "archify-portal", "diagram_type": "drilldown"},
        )
    except (OSError, ValueError, TypeError) as exc:
        temp_out.unlink(missing_ok=True)
        _log(f"drilldown render failed: {exc}")
        sys.stderr.write(f"Error: Drilldown render failed: {exc}\n")
        return FinalizeResult(
            status=False,
            receipt={"ok": False, "status": "fail", "engine": "archify-portal", "diagram_type": "drilldown", "error": str(exc)},
        )


def _validate_hologram_list(data: dict[str, Any], key: str) -> list[dict[str, Any]]:
    """Validate optional list-of-dicts hologram field and return normalized copy."""
    if key not in data or data[key] is None:
        return []
    val = data[key]
    if not isinstance(val, list) or not val or not all(isinstance(item, dict) for item in val):
        raise ValueError(f"Hologram field '{key}' must be a non-empty list of objects")
    return [dict(item) for item in val]


def _validate_hologram_states(raw_states: Any) -> list[dict[str, Any]]:
    """Validate optional designer state definitions from list or dict."""
    if raw_states is None:
        return []
    if isinstance(raw_states, list):
        if not raw_states or not all(isinstance(item, dict) for item in raw_states):
            raise ValueError("Hologram field 'states' list must contain non-empty state objects")
        return [dict(item) for item in raw_states]
    if isinstance(raw_states, dict) and raw_states:
        out: list[dict[str, Any]] = []
        for sid, body in raw_states.items():
            entry = dict(body) if isinstance(body, dict) else {"body": str(body)}
            entry.setdefault("id", str(sid))
            entry.setdefault("label", str(sid).capitalize())
            out.append(entry)
        return out
    raise ValueError("Hologram field 'states' must be a non-empty list or object")


def validate_hologram_data(candidate: Any) -> dict[str, Any]:
    """Validate hologram-data.json structure across analytics, quant, and designer payloads."""
    if not isinstance(candidate, dict):
        raise ValueError("Hologram candidate must be a JSON object")
    title = candidate.get("title")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("Hologram candidate requires a non-empty 'title'")
    domain_id = candidate.get("domain_id")
    kind = candidate.get("kind")
    if domain_id is not None and (not isinstance(domain_id, str) or not domain_id.strip()):
        raise ValueError("Hologram candidate 'domain_id' must be a non-empty string")
    if kind is not None and (not isinstance(kind, str) or not kind.strip()):
        raise ValueError("Hologram candidate 'kind' must be a non-empty string")
    if not (domain_id or kind):
        raise ValueError("Hologram candidate requires a non-empty 'domain_id' or 'kind'")
    ev_kind = candidate.get("evidence_kind")
    if ev_kind is not None and ev_kind not in VALID_EVIDENCE_KINDS:
        raise ValueError(f"Invalid hologram evidence_kind: {ev_kind!r}")
    summary = candidate.get("summary")
    if summary is not None and not isinstance(summary, str):
        raise ValueError("Hologram field 'summary' must be a string")
    kpis = _validate_hologram_list(candidate, "kpis")
    series = _validate_hologram_list(candidate, "series")
    tables = _validate_hologram_list(candidate, "tables")
    states = _validate_hologram_states(candidate.get("states"))
    metrics = candidate.get("metrics")
    if metrics is not None and (not isinstance(metrics, (dict, list)) or not metrics):
        raise ValueError("Hologram field 'metrics' must be a non-empty object or list")
    has_content = bool((summary and summary.strip()) or kpis or series or tables or states or metrics)
    if not has_content:
        raise ValueError("Hologram candidate requires summary, kpis, series, tables, states, or metrics")
    return {
        **candidate, "title": title.strip(), "domain_id": (domain_id or kind).strip(),
        "kind": (kind or domain_id).strip(), "kpis": kpis, "series": series, "tables": tables,
        "states": states or ([dict(s) for s in _DESIGNER_DEFAULT_STATES] if (domain_id or kind).strip() == "designer" else []),
    }


def _strip_json_scripts(html_text: str) -> str:
    """Strip inline JSON script bodies before scanning HTML/CSS compliance rules."""
    return re.sub(
        r'<script\b[^>]*type=["\']application/json["\'][^>]*>.*?</script>',
        "",
        html_text,
        flags=re.IGNORECASE | re.DOTALL,
    )


def _check_hologram_css_vars(html_text: str) -> list[str]:
    """Verify CSS variables in Surface 2 HTML avoid host leaks and undefined var(--*) names."""
    markup = _strip_json_scripts(html_text)
    errors: list[str] = []
    if re.search(r"var\(\s*--(?:vscode|app)-", markup, re.IGNORECASE):
        errors.append("Forbidden host CSS variable var(--vscode-*) or var(--app-*) found")
    for name in re.findall(r"var\(\s*(--[a-zA-Z0-9_-]+)\s*\)", markup):
        if name not in _HOLOGRAM_TOKEN_NAMES:
            errors.append(f"Undefined bare CSS variable without token definition: {name}")
    return errors


def _check_script_tags_allowlisted(html_text: str, data_script_id: str) -> list[str]:
    """Validate script/stylesheet/frame tags and inline JSON payload escaping."""
    errors: list[str] = []
    markup = _strip_json_scripts(html_text)
    if re.search(r"<(?:iframe|object|embed|applet)\b", markup, re.IGNORECASE):
        errors.append("Embedded frame/object tag (<iframe/<object/<embed>) disallowed")
    for src in re.findall(r'<script\b[^>]*\bsrc=["\']([^"\']+)["\']', html_text, re.IGNORECASE):
        if src not in _HOLOGRAM_ALLOWED_SCRIPTS:
            errors.append(f"External script URL outside allowlist: {src}")
    for href in re.findall(r'<link\b[^>]*\brel=["\']stylesheet["\'][^>]*\bhref=["\']([^"\']+)["\']', html_text, re.IGNORECASE):
        errors.append(f"External stylesheet link disallowed: {href}")
    if _TAILWIND_CDN_URL not in html_text:
        errors.append("Missing allowlisted Tailwind script tag")
    pat = re.compile(rf'<script\b[^>]*id=["\']{re.escape(data_script_id)}["\'][^>]*>(.*?)</script>', re.IGNORECASE | re.DOTALL)
    match = pat.search(html_text)
    if match is None:
        errors.append(f"Missing inline JSON payload <script id={data_script_id!r}>")
    else:
        body = match.group(1)
        if "<" in body:
            errors.append("Raw '<' found in inline JSON script payload")
        try:
            json.loads(body)
        except json.JSONDecodeError as exc:
            errors.append(f"Invalid inline JSON payload: {exc}")
    return errors


def validate_hologram_html(html_text: str) -> list[str]:
    """Validate Surface 2 standalone Hologram HTML for tokens, responsiveness, and CSP."""
    if not isinstance(html_text, str) or not html_text.strip():
        return ["Empty hologram HTML output"]
    errors: list[str] = []
    required_snippets = (
        ('name="viewport" content="width=device-width, initial-scale=1"', "Missing responsive viewport meta"),
        (":where(:root)", "Missing zero-specificity :where(:root) CSS tokens"),
        ('[data-theme="dark"]', "Missing explicit [data-theme=\"dark\"] tokens"),
        ('[data-theme="light"]', "Missing explicit [data-theme=\"light\"] tokens"),
        ("@media (prefers-color-scheme: dark)", "Missing prefers-color-scheme dark media query"),
        (".holo-shell", "Missing offline CSS fallback rules"),
    )
    for needle, msg in required_snippets:
        if needle not in html_text:
            errors.append(msg)
    errors.extend(_check_hologram_css_vars(html_text))
    errors.extend(_check_script_tags_allowlisted(html_text, "tdq-hologram-data"))
    return errors


def render_hologram_html(candidate: dict[str, Any], *, doc_lang: str = "en") -> str:
    """Render Surface 2 standalone responsive Hologram HTML from validated hologram-data.json."""
    norm = validate_hologram_data(candidate)
    lang = "vi" if str(doc_lang or "en").strip().lower().startswith("vi") else "en"
    safe_title = html.escape(norm["title"], quote=True)
    safe_domain = html.escape(norm["domain_id"], quote=True)
    safe_ev = html.escape(str(norm.get("evidence_kind") or "planned"), quote=True)
    payload_json = _serialize_script_json(norm)
    html_out = (
        f"<!DOCTYPE html>\n<html lang=\"{lang}\">\n<head>\n"
        f"  <meta charset=\"utf-8\">\n"
        f"  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        f"  <title>{safe_title}</title>\n"
        f"  <script src=\"{_TAILWIND_CDN_URL}\"></script>\n"
        f"  <style>{_HOLOGRAM_CSS}</style>\n</head>\n<body>\n"
        f"  <div class=\"holo-shell\">\n    <header class=\"holo-header\">\n"
        f"      <div><h1 class=\"holo-title\">{safe_title}</h1>\n"
        f"      <div class=\"holo-badges\"><span class=\"holo-badge\">{safe_domain}</span>"
        f"<span class=\"holo-badge\">{safe_ev}</span></div></div>\n"
        f"      <div class=\"holo-controls\"><button id=\"holo-theme-btn\" class=\"holo-btn\" type=\"button\">Theme: auto</button>"
        f"<button id=\"holo-export-csv\" class=\"holo-btn\" type=\"button\">Export CSV</button></div>\n"
        f"    </header>\n    <div class=\"holo-controls\">\n"
        f"      <div class=\"holo-tabs\" role=\"tablist\">\n"
        f"        <button type=\"button\" class=\"holo-tab active\" data-holo-tab=\"all\" role=\"tab\" aria-selected=\"true\">All</button>\n"
        f"        <button type=\"button\" class=\"holo-tab\" data-holo-tab=\"overview\" role=\"tab\" aria-selected=\"false\">Overview</button>\n"
        f"        <button type=\"button\" class=\"holo-tab\" data-holo-tab=\"charts\" role=\"tab\" aria-selected=\"false\">Charts</button>\n"
        f"        <button type=\"button\" class=\"holo-tab\" data-holo-tab=\"tables\" role=\"tab\" aria-selected=\"false\">Tables</button>\n"
        f"        <button type=\"button\" class=\"holo-tab\" data-holo-tab=\"states\" role=\"tab\" aria-selected=\"false\">5-State UI</button>\n"
        f"      </div>\n"
        f"      <input id=\"holo-filter\" class=\"holo-filter\" type=\"search\" placeholder=\"Filter metrics, rows, states...\" aria-label=\"Filter metrics, rows, states\">\n"
        f"    </div>\n    <main class=\"holo-shell\" style=\"padding:0\">\n"
        f"      <section id=\"holo-overview\" class=\"holo-shell\" style=\"padding:0\"></section>\n"
        f"      <section id=\"holo-chart-sec\" class=\"holo-card\"></section>\n"
        f"      <section id=\"holo-tables-sec\" class=\"holo-shell\" style=\"padding:0\"></section>\n"
        f"      <section id=\"holo-states-sec\" class=\"holo-card\"></section>\n"
        f"    </main>\n  </div>\n"
        f"  <script id=\"tdq-hologram-data\" type=\"application/json\">{payload_json}</script>\n"
        f"  <script>{_HOLOGRAM_JS}</script>\n</body>\n</html>\n"
    )
    errs = validate_hologram_html(html_out)
    if errs:
        raise ValueError("Hologram HTML self-check failed: " + "; ".join(errs))
    return html_out


def _build_widget_controls_and_kpis(norm: dict[str, Any]) -> tuple[str, str]:
    """Render single compact control row and up to 3 KPI tiles for Surface 1 widget."""
    states = norm.get("states") or []
    series = norm.get("series") or []
    options: list[str] = []
    if states:
        options = [html.escape(str(s.get("label") or s.get("id") or f"State {i + 1}")) for i, s in enumerate(states)]
    elif series:
        options = [html.escape(str(s.get("name") or f"Series {i + 1}")) for i, s in enumerate(series)]
    ctrl = ""
    if options:
        opts_html = "".join(f'<option value="{i}">{lbl}</option>' for i, lbl in enumerate(options))
        ctrl = f'<select id="holo-widget-select" aria-label="View selector" class="rounded border border-[var(--card-border)] bg-[var(--card)] text-[var(--foreground)] px-2 py-1 text-xs max-w-full">{opts_html}</select>'
    title_html = f'<span class="font-semibold text-[var(--foreground)] truncate">{html.escape(norm["title"])}</span>'
    control_row = f'<div data-holo-control-row="1" class="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-[var(--card-border)] text-xs min-w-0">{title_html}{ctrl}</div>'
    kpis = (norm.get("kpis") or [])[:3]
    kpi_html = ""
    if kpis:
        tiles = "".join(
            f'<div class="border border-[var(--card-border)] rounded px-2.5 py-1.5 min-w-0">'
            f'<div class="text-xs text-[var(--muted-foreground)] truncate">{html.escape(str(k.get("label") or k.get("title") or "Metric"))}</div>'
            f'<div class="text-sm font-semibold tabular-nums text-[var(--foreground)] truncate">{html.escape(str(k.get("value", "")))}</div></div>'
            for k in kpis
        )
        kpi_html = f'<div class="grid grid-cols-1 sm:grid-cols-3 gap-2 min-w-0">{tiles}</div>'
    return control_row, kpi_html


def validate_inline_widget_html(html_text: str) -> list[str]:
    """Verify strict generative_ui/SKILL.md compliance on Surface 1 inline widget HTML."""
    if not isinstance(html_text, str) or not html_text.strip():
        return ["Empty inline widget HTML"]
    markup = _strip_json_scripts(html_text)
    errors: list[str] = []
    if '<body class="bg-transparent text-[var(--foreground)] antialiased p-0 m-0">' not in markup:
        errors.append("Inline widget body must use exact generative_ui transparent classes")
    forbidden = (
        (r":root\b", "Inline widget must not declare :root rules"),
        (r"var\(\s*--(?:vscode|app)-", "Inline widget must not reference var(--vscode-*) or var(--app-*)"),
        (r"(?:100vh|h-screen|min-h-screen|height\s*:\s*100%)", "Inline widget must not use viewport-relative sizing"),
        (r"overflow-y-auto", "Inline widget must not use nested overflow-y-auto containers"),
        (r"(?:text-\[(?:[0-9]|1[01])px\]|font-size\s*:\s*(?:[0-9]|1[01])px)", "Inline widget text must be >= 12px"),
    )
    for pat, msg in forbidden:
        if re.search(pat, markup, re.IGNORECASE):
            errors.append(msg)
    if markup.count("data-holo-control-row") > 1:
        errors.append("Inline widget must have at most 1 compact control row")
    for raw_h in re.findall(r'(?:height=["\']?|h-\[|max-h-\[)(\d+)(?:px)?', markup, re.IGNORECASE):
        if int(raw_h) > 450:
            errors.append(f"Inline widget height {raw_h}px exceeds 450px cap")
    if "<canvas" in markup and "themechange" not in markup:
        errors.append("Inline widget canvas must listen for themechange events")
    errors.extend(_check_script_tags_allowlisted(html_text, "tdq-hologram-widget-data"))
    return errors


def render_inline_widget_html(candidate: dict[str, Any], *, standalone_hint: str | None = None) -> str:
    """Render Surface 1 strict generative_ui inline embed widget HTML (<= 450px)."""
    norm = validate_hologram_data(candidate)
    control_row, kpi_html = _build_widget_controls_and_kpis(norm)
    hint_text = html.escape(standalone_hint or "Full interactive view available in standalone Hologram link below.")
    payload_json = _serialize_script_json(norm)
    detail_line = '<p id="holo-widget-detail" class="text-xs text-[var(--muted-foreground)] m-0 truncate"></p>' if norm.get("states") else ""
    widget_html = (
        f"<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n"
        f"  <meta charset=\"utf-8\">\n"
        f"  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        f"  <title>{html.escape(norm['title'], quote=True)}</title>\n"
        f"  <script src=\"{_TAILWIND_CDN_URL}\"></script>\n</head>\n"
        f"<body class=\"bg-transparent text-[var(--foreground)] antialiased p-0 m-0\">\n"
        f"  <div class=\"py-2 space-y-2 min-w-0\">\n"
        f"    {control_row}\n"
        f"    {kpi_html}\n"
        f"    {detail_line}\n"
        f"    <div class=\"w-full overflow-x-auto min-w-0\"><canvas id=\"holo-widget-canvas\" class=\"w-full block\" height=\"150\"></canvas></div>\n"
        f"    <p class=\"text-xs text-[var(--muted-foreground)] border-t border-[var(--card-border)] pt-1.5 m-0\">{hint_text}</p>\n"
        f"  </div>\n"
        f"  <script id=\"tdq-hologram-widget-data\" type=\"application/json\">{payload_json}</script>\n"
        f"  <script>{_WIDGET_JS}</script>\n</body>\n</html>\n"
    )
    errs = validate_inline_widget_html(widget_html)
    if errs:
        raise ValueError("Inline widget validation failed: " + "; ".join(errs))
    return widget_html


def _render_hologram_to_temp(
    cand_path: Path,
    temp_out: Path,
    project_root: Path,
    *,
    widget_temp: Path | None = None,
) -> FinalizeResult:
    """Render Dual-Surface Hologram HTML files to temp paths without node."""
    try:
        candidate = json.loads(cand_path.read_text(encoding="utf-8"))
        doc_lang = _read_doc_lang(project_root)
        html_text = render_hologram_html(candidate, doc_lang=doc_lang)
        temp_out.write_text(html_text, encoding="utf-8")
        if widget_temp is not None:
            widget_temp.parent.mkdir(parents=True, exist_ok=True)
            widget_temp.write_text(render_inline_widget_html(candidate), encoding="utf-8")
        _log(f"rendered hologram candidate={cand_path.name} bytes={len(html_text.encode('utf-8'))}")
        return FinalizeResult(
            status=True,
            receipt={"ok": True, "status": "pass", "engine": "tdq-hologram", "diagram_type": "hologram"},
        )
    except (OSError, ValueError, TypeError) as exc:
        temp_out.unlink(missing_ok=True)
        if widget_temp is not None:
            widget_temp.unlink(missing_ok=True)
        _log(f"hologram render failed: {exc}")
        sys.stderr.write(f"Error: Hologram render failed: {exc}\n")
        return FinalizeResult(
            status=False,
            receipt={"ok": False, "status": "fail", "engine": "tdq-hologram", "diagram_type": "hologram", "error": str(exc)},
        )


def _prepare_widget_tx(
    args: argparse.Namespace, project_root: Path,
) -> tuple[Path | None, Path | None, Path | None, bool]:
    """Validate optional --widget-out path and allocate staging/backup paths."""
    raw_widget = getattr(args, "widget_out", None)
    if not raw_widget:
        return None, None, None, False
    if args.type != "hologram":
        raise ValueError("--widget-out is only supported with --type hologram")
    widget_out = Path(raw_widget) if Path(raw_widget).is_absolute() else (project_root / raw_widget).resolve()
    widget_out.parent.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex
    widget_temp = widget_out.parent / f".tmp.{widget_out.stem}.{token}.html"
    widget_backup = widget_out.parent / f".bak.{widget_out.stem}.{token}.html"
    return widget_out, widget_temp, widget_backup, widget_out.is_file()


def _promote_widget_tx(
    widget_out: Path | None, widget_temp: Path | None, widget_backup: Path | None, had_widget: bool,
) -> None:
    """Back up existing widget file and atomically promote staged widget HTML."""
    if widget_out is None or widget_temp is None or not widget_temp.is_file():
        return
    if had_widget and widget_backup is not None:
        shutil.copy2(widget_out, widget_backup)
    os.replace(widget_temp, widget_out)


def _cleanup_or_rollback_widget(
    widget_out: Path | None, widget_temp: Path | None, widget_backup: Path | None, had_widget: bool, *, ok: bool,
) -> None:
    """Prune widget backup on success or roll back widget file on failure."""
    if widget_temp is not None:
        widget_temp.unlink(missing_ok=True)
    if ok:
        if had_widget and widget_backup is not None and widget_backup.exists():
            widget_backup.unlink()
        return
    if widget_out is not None and widget_backup is not None:
        _restore_or_unlink(had_widget, widget_backup, widget_out)


def _run_localized_finalize(
    diagram_type: str,
    cand_path: Path,
    temp_out: Path,
    quality: str,
    project_root: Path,
    *,
    allow_shallow: bool = False,
    widget_temp: Path | None = None,
) -> FinalizeResult:
    """Dispatch hologram/drilldown locally or run finalize with explainer locale handling."""
    if diagram_type == "hologram":
        return _render_hologram_to_temp(cand_path, temp_out, project_root, widget_temp=widget_temp)
    if diagram_type == "drilldown":
        return _render_drilldown_to_temp(
            cand_path,
            temp_out,
            project_root,
            strict=_is_drilldown_strict(allow_shallow),
        )
    effective_cand, temp_cand = (cand_path, None)
    if diagram_type == "explainer":
        effective_cand, temp_cand = _ensure_explainer_locale_candidate(cand_path, cand_path.parent)
    try:
        result = run_finalize(
            diagram_type=diagram_type,
            candidate_path=effective_cand,
            output_path=temp_out,
            quality=quality,
            repo_root=project_root,
        )
    finally:
        if temp_cand and temp_cand.exists():
            with contextlib.suppress(OSError):
                temp_cand.unlink()
    if result.status and temp_out.is_file() and diagram_type == "explainer" and _read_doc_lang(project_root).startswith("vi"):
        temp_out.write_text(_localize_explainer_html_vi(temp_out.read_text(encoding="utf-8")), encoding="utf-8")
    return result


def _publish_render_outputs(
    args: argparse.Namespace,
    project_root: Path,
    cand_path: Path,
    out_path: Path,
    doc_path: Path | None,
    temp_out: Path,
    receipt: dict,
    backups: tuple[Path, Path, Path],
    hads: tuple[bool, bool, bool],
    widget_tx: tuple[Path | None, Path | None, Path | None, bool] = (None, None, None, False),
) -> dict[str, Any]:
    """Promote staged outputs, write receipt/manifest, bind document, and prune backups."""
    backup_out, backup_manifest, backup_receipt = backups
    had_out, had_manifest, had_receipt = hads
    manifest_path, receipt_path = out_path.with_suffix(".manifest.json"), out_path.with_suffix(".receipt.json")
    for had, src, bak in zip(hads, (out_path, manifest_path, receipt_path), backups):
        if had:
            shutil.copy2(src, bak)
    _promote_staged_artifacts(temp_out, out_path)
    _promote_widget_tx(*widget_tx)
    atomic_delivery(receipt_path, json.dumps(receipt, indent=2, ensure_ascii=False))
    response: dict[str, Any] = {
        **receipt, "published_artifact": str(out_path), "artifact_path": str(out_path), "receipt_path": str(receipt_path),
    }
    if widget_tx[0] is not None:
        response["widget_path"] = str(widget_tx[0])
    if not doc_path:
        response.update({"binding": "unbound", "binding_status": "artifact_unbound"})
        if had_out and backup_out.exists():
            backup_out.unlink()
        _cleanup_or_rollback_widget(*widget_tx, ok=True)
        return response
    _deliver_render_manifest(
        project_root, doc_path, cand_path, out_path, manifest_path,
        receipt, args.evidence_kind or "planned", args.request, args.lane, widget_path=widget_tx[0],
    )
    for had, bpath in zip(hads, backups):
        if had and bpath.exists():
            bpath.unlink()
    _cleanup_or_rollback_widget(*widget_tx, ok=True)
    response.update({
        "binding": "bound", "binding_status": "registered", "manifest_path": str(manifest_path), "document_bound": str(doc_path),
    })
    return response


def handle_render(args: argparse.Namespace) -> int:
    """Handle CLI render sub-command with staging and transactional rollback."""
    try:
        project_root, cand_path, out_path, doc_path, doc_original_bytes = _prepare_render_paths(args)
        widget_tx = _prepare_widget_tx(args, project_root)
    except FileNotFoundError as fnf:
        sys.stderr.write(f"Error: {fnf}\n")
        return 1
    except (OSError, ValueError, TypeError) as exc:
        sys.stderr.write(f"Error validating render arguments: {exc}\n")
        return 1

    out_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path, receipt_path = out_path.with_suffix(".manifest.json"), out_path.with_suffix(".receipt.json")
    tok = uuid.uuid4().hex
    temp_out = out_path.parent / f".tmp.{out_path.stem}.{tok}.html"
    backups = (
        out_path.parent / f".bak.{out_path.stem}.{tok}.html",
        out_path.parent / f".bak.{manifest_path.stem}.{tok}.json",
        out_path.parent / f".bak.{receipt_path.stem}.{tok}.json",
    )
    hads = (out_path.is_file(), manifest_path.is_file(), receipt_path.is_file())
    try:
        result = _run_localized_finalize(
            args.type, cand_path, temp_out, args.quality, project_root,
            allow_shallow=bool(getattr(args, "allow_shallow", False)), widget_temp=widget_tx[1],
        )
        if not result.status or not temp_out.is_file():
            temp_out.unlink(missing_ok=True)
            _cleanup_or_rollback_widget(*widget_tx, ok=False)
            print(json.dumps(result.receipt if isinstance(result.receipt, dict) else {"ok": False}, indent=2))
            return 1
        receipt = dict(result.receipt) if isinstance(result.receipt, dict) else {}
        response = _publish_render_outputs(args, project_root, cand_path, out_path, doc_path, temp_out, receipt, backups, hads, widget_tx)
        print(json.dumps(response, indent=2))
        return 0
    except (OSError, ValueError, RuntimeError, TypeError, subprocess.SubprocessError) as proc_exc:
        _rollback_render_transaction(hads[0], backups[0], out_path, hads[1], backups[1], manifest_path, hads[2], backups[2], receipt_path, doc_path, doc_original_bytes, temp_out)
        _cleanup_or_rollback_widget(*widget_tx, ok=False)
        sys.stderr.write(f"Error during render publication: {proc_exc}\n")
        return 1


def handle_open(args: argparse.Namespace) -> int:
    """Handle CLI open sub-command."""
    try:
        return 0 if open_artifact(args.file_path) else 1
    except (OSError, ValueError, RuntimeError) as exc:
        sys.stderr.write(f"Error opening artifact: {exc}\n")
        return 1


def handle_bridge(args: argparse.Namespace) -> int:
    """Handle CLI bridge sub-command with structured error handling."""
    try:
        ir = graphify_to_archify(
            graph_json_path=args.graph,
            focus_community=args.community,
            max_nodes=args.max_nodes,
            evidence_kind=args.evidence_kind,
        )
        atomic_delivery(args.out, json.dumps(ir, indent=2, ensure_ascii=False))
        selected_ids = [c["id"] for c in ir.get("components", []) if c.get("id")]
        cov = graph_coverage(args.graph, selected_ids=selected_ids)
        sidecar_path = Path(args.out).with_suffix(".coverage.json")
        atomic_delivery(sidecar_path, json.dumps(cov, indent=2, ensure_ascii=False))
        print(f"Archify JSON-IR generated: {args.out}")
        print(f"Coverage sidecar generated: {sidecar_path}")
        return 0
    except (ValueError, OSError, json.JSONDecodeError, FileNotFoundError, TypeError) as exc:
        sys.stderr.write(f"Error during bridge conversion: {exc}\n")
        return 1


def handle_test_bridge(_args: argparse.Namespace) -> int:
    """Handle CLI test-bridge sub-command."""
    try:
        return 0 if test_bridge() else 1
    except (AssertionError, ValueError, KeyError) as exc:
        sys.stderr.write(f"Test failed: {exc}\n")
        return 1


def handle_sync_master(args: argparse.Namespace) -> int:
    """Handle CLI sync-master sub-command with structured error handling."""
    full_flag = bool(getattr(args, "full", False))
    inc_flag = bool(getattr(args, "incremental", True)) and not full_flag
    try:
        ok = sync_master(
            model=args.model,
            project=args.project,
            out=args.out,
            graph_path=args.graph,
            max_nodes=args.max_nodes,
            quality=args.quality,
            incremental=inc_flag,
            full=full_flag,
        )
        return 0 if ok else 1
    except (ValueError, OSError, json.JSONDecodeError, FileNotFoundError, TypeError) as exc:
        sys.stderr.write(f"Error during sync-master: {exc}\n")
        return 1


MAX_STDOUT_REASONS = 20
_SPEC_TITLE_RE = re.compile(r"^#\s+(?:SPEC\s*[—:-]\s*)?(.+?)\s*$", re.IGNORECASE)
_SPEC_CALLOUT_RE = re.compile(r"^>\s*\*\*[^*]+:\*\*\s*(.+?)\s*$")
_SPEC_1C_HEADING_RE = re.compile(r"^##\s+1c\b", re.IGNORECASE)
_SPEC_2B_HEADING_RE = re.compile(r"^##\s+2b\b", re.IGNORECASE)
_SPEC_3C_HEADING_RE = re.compile(r"^##\s+3c\b", re.IGNORECASE)
_SPEC_2_HEADING_RE = re.compile(r"^##\s+2\.", re.IGNORECASE)
_BRACE_RE = re.compile(r"([A-Za-z0-9_./-]*)\{([^{}]+)\}([A-Za-z0-9_./-]*)")
_BACKTICK_TOKEN_RE = re.compile(r"`([^`]+)`")
_PATH_TOKEN_RE = re.compile(r"(?:[A-Za-z0-9_.-]+/)+[A-Za-z0-9_.-]+\.[A-Za-z0-9]+")
_TECH_BY_EXT = {
    ".py": "Python 3",
    ".rs": "Rust",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".md": "Markdown",
    ".json": "JSON",
    ".sh": "Shell",
}


def _cap_reasons_obj(obj: dict[str, Any], limit: int = MAX_STDOUT_REASONS) -> None:
    """Cap a dict's 'reasons' array in place and emit truncation metadata when exceeded."""
    reasons = obj.get("reasons")
    if not isinstance(reasons, list) or len(reasons) <= limit:
        return
    total = len(reasons)
    obj["reasons"] = reasons[:limit]
    obj["reasons_truncated"] = True
    obj["total_reasons"] = total


def _cap_reasons_output(res: dict[str, Any], *, full: bool = False) -> dict[str, Any]:
    """Return payload with reasons arrays capped unless full=True."""
    if full or not isinstance(res, dict):
        return res
    out = dict(res)
    _cap_reasons_obj(out)
    for nested_key in ("binding", "manifest"):
        nested = out.get(nested_key)
        if isinstance(nested, dict):
            nested_copy = dict(nested)
            _cap_reasons_obj(nested_copy)
            out[nested_key] = nested_copy
    return out


def _slugify_archify_id(text: str, prefix: str = "mod") -> str:
    """Convert arbitrary title text into a deterministic Archify node_id matching _ID_RE."""
    cleaned = text.replace("\u0111", "d").replace("\u0110", "D")
    norm = unicodedata.normalize("NFKD", cleaned).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", norm.lower()).strip("-") or "item"
    base = f"{prefix}-{slug}" if prefix else slug
    if not base[0].isalnum():
        base = f"n-{base}"
    return base[:64].rstrip("-") or "node"


def _expand_braced_token(token: str) -> list[str]:
    """Expand a single path token that may contain one brace group like dir/{a,b}.py."""
    m = _BRACE_RE.search(token)
    if not m:
        return [token]
    head, body, tail = m.group(1), m.group(2), m.group(3)
    return [f"{head}{item.strip()}{tail}" for item in body.split(",") if item.strip()]


def _extract_safe_spec_paths(text: str) -> list[str]:
    """Extract unique safe relative file paths from markdown cells or bullet text."""
    candidates: list[str] = []
    for raw in _BACKTICK_TOKEN_RE.findall(text):
        candidates.extend(_expand_braced_token(raw.strip()))
    for raw in _PATH_TOKEN_RE.findall(text):
        candidates.extend(_expand_braced_token(raw.strip()))
    seen: list[str] = []
    for item in candidates:
        norm = item.replace("\\", "/").strip().rstrip(".,;:")
        if any(ch in norm for ch in ("*", "?", "[", "]", "{", "}", " ")):
            continue
        if "/" not in norm and "." not in norm:
            continue
        if archify_registry._is_safe_relative_path(norm) and norm not in seen:
            seen.append(norm)
    return seen


def _extract_spec_header(lines: list[str], spec_path: Path, request_arg: str | None) -> tuple[str, str, str]:
    """Extract spec title, plain-language summary, and request slug."""
    title = spec_path.stem
    for line in lines[:20]:
        m = _SPEC_TITLE_RE.match(line.strip())
        if m:
            title = m.group(1).strip()
            break
    summary = ""
    for line in lines[:35]:
        m = _SPEC_CALLOUT_RE.match(line.strip())
        if m:
            summary = m.group(1).strip()
            break
    if len(summary) < 15 or summary.lower() == title.lower():
        summary = f"Planned L1-L2 architecture preview derived from specification {title}."
    req_slug = (request_arg or "").strip() or spec_path.stem
    return title, summary, req_slug


def _collect_section_lines(lines: list[str], heading_re: re.Pattern[str]) -> list[str]:
    """Collect lines belonging to the first matching level-2 markdown section."""
    collecting = False
    in_fence = False
    collected: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith(("```", "~~~")):
            in_fence = not in_fence
        if not in_fence and heading_re.match(stripped):
            collecting = True
            continue
        if collecting and not in_fence and stripped.startswith("## "):
            break
        if collecting:
            collected.append(line)
    return collected


def _clean_cell_title(raw: str) -> str:
    """Strip markdown code/bold formatting from a module name cell."""
    return re.sub(r"[`*]+", "", raw).strip()


def _is_template_placeholder(raw: str) -> bool:
    """Return True when markdown cell is empty or an unedited <placeholder> token."""
    text = _clean_cell_title(raw)
    if not text or text in ("...", "—", "-", "TBD", "N/A"):
        return True
    return text.startswith("<") and text.endswith(">")


def _parse_module_table_rows(sec_lines: list[str]) -> list[dict[str, Any]]:
    """Parse markdown table rows into module entries (title, files, deps, detail)."""
    modules: list[dict[str, Any]] = []
    saw_sep = False
    for line in sec_lines:
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if len(cells) < 2:
            continue
        if all(set(c) <= {"-", ":", " "} for c in cells if c):
            saw_sep = True
            continue
        if not saw_sep:
            continue
        mod_title = _clean_cell_title(cells[0])
        if _is_template_placeholder(mod_title):
            continue
        files = _extract_safe_spec_paths(" ".join(cells[1:]))
        if not files and all(_is_template_placeholder(c) for c in cells[1:]):
            continue
        deps = _clean_cell_title(cells[2]) if len(cells) > 2 else ""
        modules.append({"title": mod_title, "files": files, "deps": deps, "detail": " ".join(cells[1:])})
    return modules


def _parse_1c_table_rows(sec_1c: list[str]) -> list[dict[str, Any]]:
    """Parse §1c MVP completeness table rows into normalized module/item dictionaries."""
    items: list[dict[str, Any]] = []
    header_cells: list[str] = []
    saw_sep = False
    for line in sec_1c:
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if len(cells) < 2:
            continue
        if all(set(c) <= {"-", ":", " "} for c in cells if c):
            saw_sep = True
            continue
        if not saw_sep:
            header_cells = [_clean_cell_title(c).lower() for c in cells]
            continue
        has_id_col = len(cells) >= 3 and (
            (header_cells and header_cells[0] in ("id", "#", "\u006d\u00e3", "ma"))
            or bool(re.match(r"^(?:M|B|Q)?\d+$", _clean_cell_title(cells[0]), re.IGNORECASE))
        )
        row_id = _clean_cell_title(cells[0]) if has_id_col else ""
        item_title = _clean_cell_title(cells[1] if has_id_col else cells[0])
        if _is_template_placeholder(item_title):
            continue
        bucket = _clean_cell_title(cells[2] if has_id_col else cells[1]) if len(cells) > (2 if has_id_col else 1) else "INCLUDED"
        tail_idx = 3 if has_id_col else 2
        criteria = _clean_cell_title(cells[tail_idx]) if len(cells) > tail_idx else ""
        oracle = _clean_cell_title(cells[tail_idx + 1]) if len(cells) > tail_idx + 1 else ""
        ref = _clean_cell_title(cells[tail_idx + 2]) if len(cells) > tail_idx + 2 else ""
        title = f"{row_id}: {item_title}" if row_id and not item_title.lower().startswith(row_id.lower()) else item_title
        items.append({
            "id": row_id,
            "title": title,
            "item_title": item_title,
            "bucket": bucket or "INCLUDED",
            "files": _extract_safe_spec_paths(" ".join(cells)),
            "deps": ref or bucket or "INCLUDED",
            "criteria": criteria,
            "oracle": oracle,
            "detail": " | ".join(p for p in (bucket, criteria, oracle) if p),
        })
    return items


def _parse_1c_rows(sec_1c: list[str]) -> list[dict[str, Any]]:
    """Parse §1c table rows or bullet entries while ignoring Archetype headers."""
    rows = _parse_1c_table_rows(sec_1c)
    if rows:
        return rows
    items: list[dict[str, Any]] = []
    for line in sec_1c:
        stripped = line.strip()
        if not stripped.startswith(("- ", "* ")):
            continue
        body = stripped[2:].strip()
        raw_title = body.split(":", 1)[0].split("—", 1)[0]
        title = _clean_cell_title(raw_title)[:60]
        if len(title) >= 3 and not _is_template_placeholder(title):
            items.append({
                "id": "", "title": title, "item_title": title, "bucket": "INCLUDED",
                "files": _extract_safe_spec_paths(body), "deps": "INCLUDED",
                "criteria": body, "oracle": "", "detail": body,
            })
    return items


def _merge_1c_into_modules(modules: list[dict[str, Any]], mvp_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Attach matching §1c acceptance items onto §2b modules without altering §2b boundaries."""
    if not mvp_rows:
        return modules
    for mod in modules:
        mod_files = set(mod.get("files") or [])
        mod_tok = mod.get("title", "").lower()
        matched: list[dict[str, Any]] = []
        for row in mvp_rows:
            row_files = set(row.get("files") or [])
            if (mod_files & row_files) or (mod_tok and mod_tok in row.get("detail", "").lower()):
                matched.append(row)
        if matched:
            mod["mvp_items"] = matched
    return modules


def _parse_spec_modules(lines: list[str]) -> list[dict[str, Any]]:
    """Parse §2b module boundaries and §1c MVP rows, falling back to §3c or §2 items."""
    sec_2b = _collect_section_lines(lines, _SPEC_2B_HEADING_RE)
    modules_2b = _parse_module_table_rows(sec_2b)
    mvp_rows = _parse_1c_rows(_collect_section_lines(lines, _SPEC_1C_HEADING_RE))
    if modules_2b:
        return _merge_1c_into_modules(modules_2b, mvp_rows)
    if mvp_rows:
        return mvp_rows
    sec_3c = _collect_section_lines(lines, _SPEC_3C_HEADING_RE)
    modules = _parse_module_table_rows(sec_3c)
    if modules:
        return modules
    for line in sec_2b + sec_3c:
        stripped = line.strip()
        if stripped.startswith("### "):
            title = _clean_cell_title(stripped[4:])
            if title and not _is_template_placeholder(title):
                modules.append({"title": title, "files": _extract_safe_spec_paths(stripped), "deps": "", "detail": title})
        elif stripped.startswith(("- ", "* ")):
            raw_title = stripped[2:].split(":", 1)[0].split("—", 1)[0]
            title = _clean_cell_title(raw_title)[:60]
            if len(title) >= 3 and not _is_template_placeholder(title):
                modules.append({"title": title, "files": _extract_safe_spec_paths(stripped), "deps": "", "detail": stripped[2:]})
    if modules:
        return modules
    return _parse_module_table_rows(_collect_section_lines(lines, _SPEC_2_HEADING_RE))


def _infer_tech_stack(paths: list[str]) -> list[str]:
    """Infer distinct technology names from file suffixes."""
    techs: list[str] = []
    for p in paths:
        label = _TECH_BY_EXT.get(Path(p).suffix.lower())
        if label and label not in techs:
            techs.append(label)
    return techs or ["Architecture"]


def _compact_module_groups(modules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep at most 5 L2 module entries so L1+L2 stays <= 6 nodes and sub_flow <= 5 steps."""
    if len(modules) <= 5:
        return modules
    kept = list(modules[:4])
    tail = modules[4:]
    merged_files: list[str] = []
    for item in tail:
        for fp in item["files"]:
            if fp not in merged_files:
                merged_files.append(fp)
    names = ", ".join(item["title"] for item in tail[:4])
    suffix = f" (+{len(tail) - 4} more)" if len(tail) > 4 else ""
    kept.append({
        "title": f"{tail[0]['title']} & Peers",
        "files": merged_files,
        "deps": tail[0].get("deps", ""),
        "detail": f"Grouped modules: {names}{suffix}.",
    })
    return kept


def _resolve_scaffold_repo_root(spec_path: Path) -> Path | None:
    """Infer repository root when spec_path resides under docs/tdq or a git repo."""
    resolved = spec_path.resolve()
    for parent in resolved.parents:
        if (parent / "docs" / "tdq").is_dir() or (parent / ".git").exists():
            return parent
    return None


def _verified_scaffold_sources(files: list[str], repo_root: Path | None) -> list[dict[str, Any]]:
    """Build span entries strictly for files verified on disk; never invent line:1 for planned code."""
    if repo_root is None:
        return []
    sources: list[dict[str, Any]] = []
    for rel in files:
        if len(sources) >= 3:
            break
        cand = (repo_root / rel).resolve()
        if not _is_within(cand, repo_root) or not cand.is_file():
            continue
        try:
            line_count = len(cand.read_text(encoding="utf-8", errors="replace").splitlines())
        except OSError:
            continue
        if line_count > 0:
            sources.append({"path": rel, "line": 1, "end_line": line_count})
    return sources


def _build_l2_scaffold_node(
    mod: dict[str, Any],
    root_id: str,
    req_slug: str,
    used_ids: set[str],
    repo_root: Path | None = None,
) -> dict[str, Any]:
    """Construct one validated L2 planned Logic Node dictionary."""
    nid = _alloc_id(_slugify_archify_id(mod["title"], prefix="mod"), used_ids)
    files = list(mod.get("files") or [])
    sources = _verified_scaffold_sources(files, repo_root)
    file_desc = ", ".join(files[:3]) if files else "components defined in Spec §1c/§2b/§3c"
    deps = (mod.get("deps") or "").strip() or "standalone"
    summary = f"Implements planned {mod['title']} responsibilities for {req_slug}."
    if len(summary) < 15 or summary.lower() == mod["title"].lower():
        summary = f"Planned module handling {mod['title']} behavior and interfaces."
    edge_cases = [
        f"{item['title']} [{item.get('bucket', 'INCLUDED')}]"
        for item in (mod.get("mvp_items") or [])[:4]
    ]
    if not edge_cases and mod.get("criteria"):
        edge_cases = [str(mod["criteria"])[:140]]
    return {
        "node_id": nid,
        "title": mod["title"],
        "depth": 2,
        "node_kind": "decision_branch",
        "hydration_tier": "eager_l1_l2",
        "evidence_kind": "planned",
        "view_group": "after",
        "tech_stack": _infer_tech_stack(files),
        "natural_explanation": {
            "summary": summary,
            "what_goes_where": f"Scoped to {file_desc}.",
            "why_it_exists": f"Isolates {mod['title']} boundary (dependencies: {deps}).",
            "edge_cases": edge_cases,
        },
        "io_contract": {
            "inputs": [f"Dependency context: {deps}"],
            "outputs": [f"Planned implementation for {mod['title']}"],
            "side_effects": [],
        },
        "sources": sources,
        "reused_by": [root_id],
    }


def _build_l1_sub_flow(root_id: str, l2_nodes: list[dict[str, Any]]) -> dict[str, Any]:
    """Build L1 sub_flow steps and edges linking sequentially to L2 nodes."""
    steps = [
        {
            "step_id": f"st-{idx + 1}",
            "label": l2["title"][:44],
            "col": idx,
            "lane": "main",
            "summary": l2["natural_explanation"]["summary"],
            "target_node_id": l2["node_id"],
        }
        for idx, l2 in enumerate(l2_nodes)
    ]
    edges = [{"from": f"st-{idx}", "to": f"st-{idx + 1}"} for idx in range(1, len(steps))]
    return {"slice_id": f"slice-{root_id}", "max_cols": min(6, len(steps)), "steps": steps, "edges": edges}


def _build_l1_root_node(
    root_id: str,
    title: str,
    summary: str,
    l2_nodes: list[dict[str, Any]],
    all_files: list[str],
) -> dict[str, Any]:
    """Construct the L1 flow_root Logic Node linking to L2 modules."""
    root_node: dict[str, Any] = {
        "node_id": root_id,
        "title": title,
        "depth": 1,
        "node_kind": "flow_root",
        "hydration_tier": "eager_l1_l2",
        "evidence_kind": "planned",
        "view_group": "after",
        "tech_stack": _infer_tech_stack(all_files),
        "natural_explanation": {
            "summary": summary,
            "what_goes_where": "Coordinates L1-L2 planned module boundaries defined in Spec §1c/§2b/§3c.",
            "why_it_exists": "Provides a compact BA preview whose node IDs carry into report-drilldown.json.",
            "edge_cases": [],
        },
        "io_contract": {
            "inputs": ["Approved specification §1c, §2b, and §3c"],
            "outputs": [f"L1-L2 architecture flow ({len(l2_nodes)} module(s))"],
            "side_effects": [],
        },
        "sources": [],
        "reused_by": [root_id],
    }
    if l2_nodes:
        root_node["sub_flow"] = _build_l1_sub_flow(root_id, l2_nodes)
    return root_node


def scaffold_from_spec(
    spec_path: str | Path,
    *,
    request: str | None = None,
    title: str | None = None,
) -> dict[str, Any]:
    """Build a compact L1-L2 BA preview drilldown candidate from a Spec markdown file."""
    sp = Path(spec_path)
    if not sp.is_file():
        raise FileNotFoundError(f"Spec file not found: {sp}")
    lines = sp.read_text(encoding="utf-8").splitlines()
    spec_title, summary, req_slug = _extract_spec_header(lines, sp, request)
    final_title = (title or "").strip() or spec_title
    if summary.lower() == final_title.lower():
        summary = f"Planned L1-L2 architecture preview for {final_title}."
    modules = _compact_module_groups(_parse_spec_modules(lines))
    repo_root = _resolve_scaffold_repo_root(sp)
    root_id = "flow-overview"
    used_ids: set[str] = {root_id}
    l2_nodes = [_build_l2_scaffold_node(m, root_id, req_slug, used_ids, repo_root) for m in modules]
    all_files: list[str] = []
    for mod in modules:
        for fp in mod.get("files") or []:
            if fp not in all_files:
                all_files.append(fp)
    root_node = _build_l1_root_node(root_id, final_title, summary, l2_nodes, all_files)
    nodes_dict = {root_id: root_node, **{n["node_id"]: n for n in l2_nodes}}
    payload: dict[str, Any] = {
        "schema_version": 1, "schema_profile": "ba-preview", "title": final_title,
        "request": req_slug, "evidence_kind": "planned", "max_depth": 2,
        "root_flows": [root_id], "source_paths": all_files,
        "meta": {
            "title": final_title, "request": req_slug, "schema_profile": "ba-preview",
            "reusable_node_ids": list(nodes_dict.keys()),
        },
        "nodes": nodes_dict,
    }
    errors = archify_registry.validate_node_richness(payload, strict=True, evidence_kind="planned")
    if errors:
        raise ValueError("Scaffolded candidate failed Richness Gate: " + "; ".join(errors))
    return payload


def handle_scaffold(args: argparse.Namespace) -> int:
    """Handle CLI scaffold sub-command generating compact L1-L2 drilldown JSON from Spec."""
    try:
        payload = scaffold_from_spec(
            args.from_spec,
            request=getattr(args, "request", None),
            title=getattr(args, "title", None),
        )
        out_path = Path(args.out)
        atomic_delivery(out_path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
        _log(f"scaffolded preview nodes={len(payload['nodes'])} out={out_path}")
        print(
            json.dumps(
                {
                    "ok": True,
                    "out": str(out_path),
                    "request": payload["request"],
                    "nodes": len(payload["nodes"]),
                    "root_flows": payload["root_flows"],
                },
                indent=2,
            )
        )
        return 0
    except (OSError, ValueError, TypeError) as exc:
        sys.stderr.write(f"Error scaffolding preview from spec: {exc}\n")
        return 1


def handle_status(args: argparse.Namespace) -> int:
    """Handle CLI status sub-command."""
    try:
        manifest_arg = getattr(args, "manifest", None)
        full_flag = bool(getattr(args, "full", False))
        res = _cap_reasons_output(
            check_master_status(project=args.project, manifest=manifest_arg),
            full=full_flag,
        )
        print(json.dumps(res, indent=2))
        return 0 if res.get("status") == "current" else 1
    except (OSError, ValueError, TypeError) as exc:
        sys.stderr.write(f"Error inspecting status: {exc}\n")
        return 1


def handle_verify(args: argparse.Namespace) -> int:
    """Handle CLI verify sub-command."""
    try:
        full_flag = bool(getattr(args, "full", False))
        res = _cap_reasons_output(
            verify_document_and_manifest(
                document=args.document, manifest=args.manifest, project=args.project
            ),
            full=full_flag,
        )
        print(json.dumps(res, indent=2))
        return 0 if res.get("status") == "current" else 1
    except (OSError, ValueError, TypeError) as exc:
        sys.stderr.write(f"Error during verify: {exc}\n")
        return 1


def _wait_for_serve_exit() -> None:
    """Block until KeyboardInterrupt/SIGINT wakes the loop."""
    stop_event = threading.Event()
    while not stop_event.wait(0.25):
        pass


def handle_serve(args: argparse.Namespace) -> int:
    """Handle CLI serve sub-command over loopback HTTP."""
    raw_dir = Path(args.directory)
    target_dir = raw_dir if raw_dir.is_absolute() else (Path.cwd() / raw_dir)
    server = None
    try:
        server, url = serve_directory(
            target_dir, host=args.host, port=args.port, open_browser=args.open
        )
        _log(f"serving directory={target_dir.resolve()} url={url}")
        print(json.dumps({"url": url, "directory": str(target_dir.resolve())}, indent=2))
        sys.stdout.flush()
        _wait_for_serve_exit()
        return 0
    except KeyboardInterrupt:
        _log("serve stopped by interrupt")
        return 0
    except (ValueError, FileNotFoundError, OSError) as exc:
        sys.stderr.write(f"Error serving directory: {exc}\n")
        return 1
    finally:
        if server is not None:
            with contextlib.suppress(OSError, RuntimeError):
                server.shutdown()
                server.server_close()


def _add_render_and_bridge_parsers(subparsers: Any) -> None:
    """Register render, open, bridge, and test-bridge subparsers."""
    rp = subparsers.add_parser("render", help="Render diagram to standalone HTML via finalize or drilldown portal")
    rp.add_argument("--type", required=True, help="Diagram type (workflow, architecture, sequence, drilldown, hologram, ...)")
    rp.add_argument("--candidate", required=True, help="Path to input candidate JSON")
    rp.add_argument("--out", required=True, help="Path to output HTML artifact")
    rp.add_argument("--widget-out", default=None, help="Optional Surface 1 inline widget HTML output path (for --type hologram)")
    rp.add_argument("--quality", default="showcase", choices=["standard", "showcase"], help="Rendering quality")
    rp.add_argument("--repo-root", "--project", dest="repo_root", default=None, help="Root path of target repository")
    rp.add_argument("--document", default=None, help="Path to document to bind (markdown)")
    rp.add_argument("--request", default=None, help="Request slug")
    rp.add_argument("--lane", default=None, help="Lane identifier (full, quick)")
    rp.add_argument("--evidence-kind", default="planned", help="Evidence kind (planned, working-tree, committed, partial)")
    rp.add_argument(
        "--allow-shallow",
        action="store_true",
        default=False,
        help="Bypass strict Richness Gate for legacy shallow drilldown candidates",
    )

    op = subparsers.add_parser("open", help="Open artifact safely in default browser")
    op.add_argument("file_path", help="Path to file to open")

    bp = subparsers.add_parser("bridge", help="Convert Graphify graph.json to Archify JSON-IR and coverage sidecar")
    bp.add_argument("--graph", required=True, help="Path to input graph.json")
    bp.add_argument("--out", required=True, help="Path to output architecture JSON-IR")
    bp.add_argument("--community", default=None, help="Filter by community id")
    bp.add_argument("--max-nodes", type=int, default=25, help="Maximum number of nodes (default: 25)")
    bp.add_argument("--evidence-kind", default="working-tree", help="Evidence kind (default: working-tree)")

    subparsers.add_parser("test-bridge", help="Self-test graphify-to-archify conversion logic")


def _add_sync_and_lifecycle_parsers(subparsers: Any) -> None:
    """Register sync-master, status, verify, and serve subparsers."""
    sp = subparsers.add_parser("sync-master", help="Synchronize master architecture bundle")
    sp.add_argument("--model", default=None, help="Path to master model JSON (default: docs/tdq/models/master.model.json)")
    sp.add_argument("--project", default=None, help="Target project root directory")
    sp.add_argument("--out", default=None, help="Output destination directory (default: docs/architecture)")
    sp.add_argument("--quality", default="showcase", choices=["standard", "showcase"], help="Rendering quality")
    sp.add_argument("--graph", default=None, help="Path to input graph.json (legacy mode)")
    sp.add_argument("--max-nodes", type=int, default=25, help="Maximum number of nodes (legacy mode)")
    sp.add_argument("--incremental", action="store_true", default=True, help="Reuse clean slices when registry is present")
    sp.add_argument("--full", action="store_true", default=False, help="Force full rebuild of all views and slices")

    stp = subparsers.add_parser("status", help="Inspect status and freshness of master architecture")
    stp.add_argument("--project", default=None, help="Target project root directory")
    stp.add_argument("--manifest", default=None, help="Path to manifest JSON file")
    stp.add_argument("--json", action="store_true", default=False, help="Emit JSON output")
    stp.add_argument("--full", action="store_true", default=False, help="Emit all reasons without capping")

    vp = subparsers.add_parser("verify", help="Verify document binding and manifest integrity")
    vp.add_argument("--document", required=True, help="Path to document file (markdown)")
    vp.add_argument("--manifest", required=True, help="Path to manifest JSON file")
    vp.add_argument("--project", default=None, help="Target project root directory")
    vp.add_argument("--json", action="store_true", default=False, help="Emit JSON output")
    vp.add_argument("--full", action="store_true", default=False, help="Emit all reasons without capping")

    scp = subparsers.add_parser("scaffold", help="Scaffold compact L1-L2 drilldown preview JSON from Spec")
    scp.add_argument("--from-spec", required=True, help="Path to specification markdown file")
    scp.add_argument("--out", required=True, help="Path to output preview-drilldown.json")
    scp.add_argument("--request", default=None, help="Request slug override")
    scp.add_argument("--title", default=None, help="Optional title override")

    svp = subparsers.add_parser("serve", help="Serve a local Archify portal directory over loopback HTTP")
    svp.add_argument("directory", nargs="?", default="docs/architecture", help="Directory to serve (default: docs/architecture)")
    svp.add_argument("--host", default="127.0.0.1", help="Loopback host to bind (127.0.0.1 or localhost)")
    svp.add_argument("--port", type=int, default=0, help="TCP port (0 selects a free port)")
    svp.add_argument("--open", action="store_true", help="Open index.html in default browser")


def _build_cli_parser() -> argparse.ArgumentParser:
    """Build TDQ Archify CLI parser with all supported subcommands."""
    parser = argparse.ArgumentParser(
        description="TDQ Archify Adapter CLI — orchestrate diagram generation, model bridge, and bundle lifecycle."
    )
    subparsers = parser.add_subparsers(dest="command", help="Sub-commands")
    subparsers.add_parser("check", help="Check Node.js and Archify environment")
    _add_render_and_bridge_parsers(subparsers)
    _add_sync_and_lifecycle_parsers(subparsers)
    return parser


def _is_scoped_ba_verify(argv: list[str]) -> bool:
    """Return True when verify targets a manifest using ba-preview scoped Spec digest."""
    if not argv or argv[0] != "verify":
        return False
    man_val: str | None = None
    proj_val: str | None = None
    for idx, tok in enumerate(argv[1:], start=1):
        if tok == "--manifest" and idx + 1 < len(argv):
            man_val = argv[idx + 1]
        elif tok.startswith("--manifest="):
            man_val = tok.split("=", 1)[1]
        elif tok == "--project" and idx + 1 < len(argv):
            proj_val = argv[idx + 1]
        elif tok.startswith("--project="):
            proj_val = tok.split("=", 1)[1]
    if not man_val:
        return False
    base = Path(proj_val).resolve() if proj_val else Path.cwd().resolve()
    man_path = Path(man_val) if Path(man_val).is_absolute() else (base / man_val)
    try:
        data = json.loads(man_path.read_text(encoding="utf-8"))
        return isinstance(data, dict) and data.get("document_digest_scope") == "ba-preview"
    except (OSError, ValueError):
        return False


def main() -> int:
    """CLI entrypoint for tdq_archify."""
    if not _is_scoped_ba_verify(sys.argv[1:]):
        import tdq_rust_cli
        rust_rc = tdq_rust_cli.try_forward_to_rust_cli("archify", sys.argv[1:])
        if rust_rc is not None:
            return rust_rc
    parser = _build_cli_parser()
    args = parser.parse_args()
    handlers = {
        "check": handle_check,
        "render": handle_render,
        "open": handle_open,
        "bridge": handle_bridge,
        "test-bridge": handle_test_bridge,
        "sync-master": handle_sync_master,
        "status": handle_status,
        "verify": handle_verify,
        "scaffold": handle_scaffold,
        "serve": handle_serve,
    }
    handler = handlers.get(args.command)
    if handler is not None:
        return handler(args)
    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())

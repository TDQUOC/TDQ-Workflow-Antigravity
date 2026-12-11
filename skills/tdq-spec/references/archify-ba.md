# Archify BA preview for the full pipeline

Load while authoring a full spec, before presenting its approval gate. The current agent scaffolds and refines the candidate locally. No separate AI endpoint or credential is required. There is no extra approval gate.

## 1. Scaffold & Author Compact L1–L2 BA Preview

Run `tdq archify scaffold` first to generate a validated compact `L1–L2` (`<= 6` nodes, `schema_profile: "ba-preview"`) preview directly from `§2b`/`§3c` of the spec:

```sh
tdq archify scaffold --from-spec "docs/tdq/spec/<slug>.md" --out "docs/tdq/artifacts/<slug>/preview-drilldown.json" --request "<slug>"
```

Keep candidates and receipts outside the spec Markdown namespace under `docs/tdq/artifacts/<slug>/`. Label existing responsibilities from evidence (`sources` with `path`, `line`, `end_line`), proposed behavior as `evidence_kind: "planned"`, and unresolved claims as unknown. Never invent a repository URL or committed source lines for planned code. Optional `meta.legend.entries` and `meta.translations` customize domain labels; `archify_portal.render_drilldown_standalone` only requires `meta.title`.

### 3-Bucket `ba-preview` & Domain `§2c` Alignment (`sub_flow.steps <= 6`)
- Map `B3` **Core Ask**, **MVP+ Recommended**, and **Deferred** scopes cleanly across `<= 6` `sub_flow.steps` (`<= 6` nodes, `max_depth <= 2`) without inflating node budget.
- Match non-coding domain `§2c` flows naturally: Data Lineage (`Raw -> Profile -> JOIN -> Stats -> Hologram`) for Data/Quant/ML, UX Breadboard (`Places -> Affordances`, `0` dead ends) for Design, and Safety FSM (`BOOT -> STANDBY -> ARMED -> ESTOP`) for IoT. Use `tdq archify render --type hologram` when interactive dashboards replace static drill-downs.

### Canonical Minimal L1–L2 `preview-drilldown.json` Schema (`ba-preview`)

```json
{
  "schema_version": 1,
  "schema_profile": "ba-preview",
  "title": "<Spec Title>",
  "request": "<slug>",
  "evidence_kind": "planned",
  "max_depth": 2,
  "root_flows": ["flow-overview"],
  "meta": {
    "title": "<Spec Title>",
    "request": "<slug>",
    "schema_profile": "ba-preview",
    "reusable_node_ids": ["flow-overview", "mod-core"]
  },
  "nodes": {
    "flow-overview": {
      "node_id": "flow-overview",
      "title": "<Spec Title>",
      "depth": 1,
      "node_kind": "flow_root",
      "hydration_tier": "eager_l1_l2",
      "evidence_kind": "planned",
      "view_group": "after",
      "tech_stack": ["Python", "Rust"],
      "natural_explanation": {
        "summary": "High-level user impact and Before -> After flow (>= 15 chars).",
        "what_goes_where": "Coordinates L1-L2 module boundaries defined in Spec §2b/§3c.",
        "why_it_exists": "Provides a compact BA preview whose IDs carry into report-drilldown.json."
      },
      "io_contract": { "inputs": ["Approved Spec §2b/§3c"], "outputs": ["L1-L2 BA preview"] },
      "sub_flow": {
        "slice_id": "slice-flow-overview",
        "max_cols": 6,
        "steps": [
          {
            "step_id": "st-1",
            "label": "Core Module",
            "col": 0,
            "lane": "main",
            "summary": "Step impact explanation (>= 10 chars).",
            "target_node_id": "mod-core"
          }
        ],
        "edges": []
      },
      "sources": [],
      "reused_by": ["flow-overview"]
    },
    "mod-core": {
      "node_id": "mod-core",
      "title": "Core Module",
      "depth": 2,
      "node_kind": "decision_branch",
      "hydration_tier": "eager_l1_l2",
      "evidence_kind": "planned",
      "view_group": "after",
      "tech_stack": ["Python"],
      "natural_explanation": {
        "summary": "Planned behavior for Core Module (>= 15 chars, != title).",
        "what_goes_where": "Scoped to paths declared in Spec §2b.",
        "why_it_exists": "Isolates Core Module boundary."
      },
      "io_contract": { "inputs": ["Request input"], "outputs": ["Module output"] },
      "sources": [{ "path": "scripts/example.py", "line": 1, "end_line": 1 }],
      "reused_by": ["flow-overview"]
    }
  }
}
```

## 2. Spec -> Report `node_id` Reuse & `--type drilldown` Render

- **Spec -> Report Reuse Contract:** Preserve `flow-overview` and `mod-*` keys from `meta.reusable_node_ids` when authoring `docs/tdq/artifacts/<slug>/report-drilldown.json`. Upgrade `evidence_kind` to `"working-tree"` (or `"committed"`), attach `view_group` (`"before"` / `"after"` / `"both"`), add L3–L4 drill-down nodes if needed, and populate verified `sources`.
- **Richness Gate (`strict=True`):** Every node MUST carry a real `natural_explanation.summary` (`>= 15` chars, `!= title`), `what_goes_where` or `why_it_exists`, valid `target_node_id` links, and `tech_stack`, `algorithm`, or `io_contract`. Compact `planned` `ba-preview` (`<= 6` nodes, `max_depth <= 2`) waives sub-flows on `L2` leaves while keeping full strict checks on `report` and Master nodes.

```sh
tdq archify render --type drilldown --candidate "docs/tdq/artifacts/<slug>/preview-drilldown.json" --out "docs/tdq/spec/<slug>-preview.html" --document "docs/tdq/spec/<slug>.md" --request "<slug>" --lane full --evidence-kind planned
tdq archify verify --document "docs/tdq/spec/<slug>.md" --manifest "docs/tdq/spec/<slug>-preview.manifest.json"
tdq doc url "docs/tdq/spec/<slug>.md" "docs/tdq/spec/<slug>-preview.html"
```

Always place the clickable `file:///` link and the live Tailscale/LAN HTTP URL side by side when presenting any `.html` or `.md` file in chat.

## 3. Legacy Fallback (`--type explainer`) & Approval Gate

- **Legacy `--type explainer`:** Only when explicitly requested (`truoc-sau.archify.md`), run `tdq archify check`, place `@meta locale=en` under the title, and render after finishing spec prose.
- **Approval Gate:** `approve spec` enforces `docs/tdq/spec/<slug>-preview.manifest.json` `status == "current"` (`> 2026-11-09-0143`); missing/stale manifests exit non-zero. Emergency user-consented bypass: `--bo-qua-archify "<reason>"`.

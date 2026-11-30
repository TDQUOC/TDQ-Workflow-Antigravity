# Archify BA preview for the full pipeline

Load while authoring a full spec, before presenting its approval gate. The current agent authors the candidate; Archify validates and renders it locally. No separate AI endpoint or credential is required. There is no extra approval gate.

## Author the BA

Record the actor, trigger, inputs, business rules, happy path, exceptions/fallbacks, outputs and acceptance criteria. Derive existing responsibilities from evidence; label proposed behavior as planned and unresolved claims as unknown. Choose architecture for components, workflow for business steps, sequence for ordered messages, lifecycle for states and ERD for data. Do not drop behavior to meet an arbitrary node count; split views instead.

Read the installed Archify SKILL.md and the selected schema/example. Keep candidates and receipts outside the spec Markdown namespace, for example under `docs/tdq/artifacts/<slug>/`. Always customize `meta.legend.entries` and `meta.translations` (`viewer.kind.*`, `legend.architecture.*`, `legend.workflow.*`) to match the domain roles of the system (e.g., `Host Adapters`, `Skills & Agents`, `Lifecycle Hooks`, `CLI Runtime`) instead of leaving Web-App defaults (`Frontend`, `Backend`, `Database`). Use committed citations only against their actual revision; sources use `path`, `line`, `end_line`. Never invent a repository URL or source for planned code.

## Default: Interactive 4-Level Drill-Down (`--type drilldown`)

For all Spec Previews, Report HTML deliverables, and the Master Architecture Portal, default to **`--type drilldown`** using a candidate JSON file under `docs/tdq/artifacts/<slug>/preview-drilldown.json` (or `report-drilldown.json`). This renders a self-contained offline portal HTML (`archify_portal.render_drilldown_standalone`) with:
- Spacious `220x84` cards, wrapped labels, directional arrowheads with edge labels, tech badges, and `▶ N steps` / `i Details` cues.
- 2-tab inspection drawer (**User** tab for plain-language explanations and drill-down button; **Dev** tab for `tech_stack`, `algorithm`, `io_contract`, and `sources`), plus a **Before / After** view switcher (`view_group`: `before` / `after` / `both`).
- Mandatory **Richness Gate** (`strict=True`): every node MUST have a real `natural_explanation.summary` (`>= 15` chars, never equal to `title`), non-empty `what_goes_where` or `why_it_exists`, valid `target_node_id` links, and technical metadata (`tech_stack`, `algorithm`, or `io_contract`). Multi-node root/complex nodes require `sub_flow.steps`, and every leaf step (`sub_flow.steps` without `target_node_id`) must carry a real `summary` (`>= 10` chars).

```sh
py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_archify.py" render --type drilldown --candidate "docs/tdq/artifacts/<slug>/preview-drilldown.json" --out "docs/tdq/spec/<slug>-preview.html" --document "docs/tdq/spec/<slug>.md" --request "<slug>" --lane full --evidence-kind planned
py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_archify.py" verify --document "docs/tdq/spec/<slug>.md" --manifest "docs/tdq/spec/<slug>-preview.manifest.json"
py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_doc_server.py" url "docs/tdq/spec/<slug>.md" "docs/tdq/spec/<slug>-preview.html"
```

Always show the clickable `file:///` link and the live Tailscale/LAN HTTP URL side by side when presenting any `.html` or `.md` file in chat.

## Legacy Optional Fallback (`--type explainer`)

When a legacy Archify native explainer (`truoc-sau.archify.md`) is explicitly requested, check Node/Archify (`tdq_archify.py check`), put `@meta locale=en` right under the title, skip `lane` rows, and render with `--type explainer`. Finish the spec's content before rendering/binding; any later content edit requires rerendering and rebinding before presentation. Plan references the approved preview and manifest rather than creating another design.

## Approval Gate

`approve spec` enforces that `docs/tdq/spec/<slug>-preview.manifest.json` is `current` (bound and hash-matched) for requests opened after mốc `2026-11-09-0143`. If the preview manifest is missing or stale, `approve spec` exits non-zero and refuses to approve.
Emergency bypass (requires user consent in chat): pass `--bo-qua-archify "<reason>"` to record the bypass in state.

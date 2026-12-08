"""Unit tests for Archify Logic Node schema extensions and richness gate."""
from __future__ import annotations

import contextlib
import copy
import io
import os
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

_TESTS_DIR = Path(__file__).resolve().parent
_SCRIPTS_DIR = _TESTS_DIR.parent / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))


def _make_logic_node(
    node_id: str,
    *,
    title: str | None = None,
    depth: int = 1,
    node_kind: str | None = None,
    summary: str | None = None,
    what_goes_where: str = "Reads verified input payload and routes output downstream.",
    why_it_exists: str = "Keeps architectural validation modular and deterministic.",
    inputs: list[str] | None = None,
    outputs: list[str] | None = None,
    steps: list[dict[str, Any]] | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a canonical Logic Node dictionary with optional overrides."""
    resolved_kind = node_kind or ("flow_root" if depth == 1 else "decision_branch")
    node: dict[str, Any] = {
        "node_id": node_id,
        "title": title if title is not None else f"Node {node_id}",
        "depth": depth,
        "node_kind": resolved_kind,
        "hydration_tier": "eager_l1_l2" if depth <= 2 else "lazy_l3_plus",
        "evidence_kind": "working-tree",
        "fingerprint": {
            "symbol_ref": f"src/app.py::{node_id}",
            "ast_symbol_sha256": "a" * 64,
            "span_binding": {"path": "src/app.py", "line": 1, "end_line": 10},
            "render_slice_sha256": None,
            "cache_status": "clean",
            "hash_mode": "tree_sitter_ast",
        },
        "natural_explanation": {
            "summary": summary if summary is not None else f"Processes {node_id} stage with full checks.",
            "what_goes_where": what_goes_where,
            "why_it_exists": why_it_exists,
            "edge_cases": ["Invalid input fails closed"],
        },
        "io_contract": {
            "inputs": ["request_payload"] if inputs is None else inputs,
            "outputs": ["validated_result"] if outputs is None else outputs,
            "side_effects": ["Emits ISO stderr log"],
        },
        "sources": [{"path": "src/app.py", "line": 1, "end_line": 10}],
        "reused_by": ["root-flow"],
    }
    if steps is not None:
        node["sub_flow"] = {
            "slice_id": f"slice-{node_id}",
            "max_cols": 4,
            "steps": steps,
            "edges": [],
        }
    if extra:
        node.update(extra)
    return node


def _make_rich_pair_graph() -> dict[str, Any]:
    """Create a valid two-node graph that passes validate_node_richness(strict=True)."""
    root = _make_logic_node(
        "root-flow",
        title="Validation Pipeline",
        depth=1,
        steps=[
            {
                "step_id": "s1",
                "label": "Inspect Payload",
                "col": 0,
                "lane": "main",
                "summary": "Validates required metadata fields.",
                "tech_badge": "Python 3",
                "target_node_id": "child-check",
            }
        ],
        extra={
            "tech_stack": ["Python 3", "JSON"],
            "algorithm": {"summary": "Linear graph pass", "complexity": "O(V + E)"},
            "view_group": "after",
            "subtitle": "Python 3 · O(V + E)",
            "requires_subflow": True,
        },
    )
    child = _make_logic_node(
        "child-check",
        title="Schema Checker",
        depth=2,
        extra={"tech_stack": ["Python 3"]},
    )
    return {
        "root_flows": ["root-flow"],
        "nodes": {"root-flow": root, "child-check": child},
    }


class TestLogicNodeSchemaExtensions(unittest.TestCase):
    """Tests for optional Logic Node schema extensions in validate_logic_node."""

    def test_backward_compatible_without_optional_fields(self) -> None:
        import archify_registry

        legacy_node = _make_logic_node("legacy-node")
        result = archify_registry.validate_logic_node(legacy_node)
        self.assertEqual(result["node_id"], "legacy-node")

    def test_valid_optional_fields_and_step_metadata(self) -> None:
        import archify_registry

        self.assertEqual(archify_registry._VALID_VIEW_GROUPS, frozenset({"before", "after", "both"}))
        node = _make_logic_node(
            "rich-node",
            steps=[
                {
                    "step_id": "s1",
                    "label": "Run AST Hash",
                    "col": 0,
                    "lane": "main",
                    "summary": "Computes comment-invariant symbol hash.",
                    "tech_badge": "Tree-sitter",
                    "target_node_id": "child-node",
                },
                {
                    "step_id": "s2",
                    "label": "Fallback Leaf",
                    "col": 1,
                    "lane": "error",
                    "summary": "Anchors back to root on cycle.",
                    "tech_badge": "Python AST",
                    "target_node_id": None,
                    "cycle_back_to": "rich-node",
                },
            ],
            extra={
                "tech_stack": ["Python 3", "SQLite", "SVG"],
                "algorithm": {
                    "summary": "Normalized AST token hashing",
                    "steps": ["Parse file", "Strip comments", "Compute SHA-256"],
                    "complexity": "O(N)",
                },
                "view_group": "both",
                "subtitle": "Comment-invariant AST hashing",
                "requires_subflow": True,
            },
        )
        validated = archify_registry.validate_logic_node(node)
        self.assertEqual(validated["tech_stack"], ["Python 3", "SQLite", "SVG"])
        self.assertEqual(validated["view_group"], "both")
        self.assertTrue(validated["requires_subflow"])

    def test_tech_stack_validation(self) -> None:
        import archify_registry

        valid_empty = _make_logic_node("ts-empty", extra={"tech_stack": []})
        self.assertEqual(archify_registry.validate_logic_node(valid_empty)["tech_stack"], [])

        invalid_values: list[Any] = ["Python 3", [""], ["  "], [123], None, {"lang": "Python"}]
        for bad in invalid_values:
            with self.subTest(tech_stack=bad):
                node = _make_logic_node("ts-bad", extra={"tech_stack": bad})
                with self.assertRaises(ValueError):
                    archify_registry.validate_logic_node(node)

    def test_algorithm_validation(self) -> None:
        import archify_registry

        valid_algs: list[Any] = [
            "Bounded DFS with visited_stack",
            {"summary": "BFS graph traversal"},
            {"steps": ["Init queue", "Expand neighbors"]},
            {"complexity": "O(V + E)"},
            {"summary": "DFS", "steps": ["Visit", "Backtrack"], "complexity": "O(V + E)"},
        ]
        for good in valid_algs:
            with self.subTest(algorithm=good):
                node = _make_logic_node("alg-ok", extra={"algorithm": good})
                self.assertEqual(archify_registry.validate_logic_node(node)["algorithm"], good)

        invalid_algs: list[Any] = [
            "",
            "   ",
            123,
            None,
            ["step 1"],
            {"unknown_key": "value"},
            {"summary": 42},
            {"steps": "not-a-list"},
            {"steps": ["ok", 99]},
            {"complexity": ["O(1)"]},
        ]
        for bad in invalid_algs:
            with self.subTest(algorithm=bad):
                node = _make_logic_node("alg-bad", extra={"algorithm": bad})
                with self.assertRaises(ValueError):
                    archify_registry.validate_logic_node(node)

    def test_view_group_subtitle_requires_subflow_and_step_types(self) -> None:
        import archify_registry

        for vg in ("before", "after", "both"):
            node = _make_logic_node("vg-ok", extra={"view_group": vg, "subtitle": "", "requires_subflow": False})
            self.assertEqual(archify_registry.validate_logic_node(node)["view_group"], vg)

        for bad_vg in ("during", "", None, 1):
            with self.subTest(view_group=bad_vg):
                with self.assertRaises(ValueError):
                    archify_registry.validate_logic_node(_make_logic_node("vg-bad", extra={"view_group": bad_vg}))

        for bad_sub in (123, None, ["line"]):
            with self.subTest(subtitle=bad_sub):
                with self.assertRaises(ValueError):
                    archify_registry.validate_logic_node(_make_logic_node("sub-bad", extra={"subtitle": bad_sub}))

        for bad_req in (1, 0, "true", None):
            with self.subTest(requires_subflow=bad_req):
                with self.assertRaises(ValueError):
                    archify_registry.validate_logic_node(
                        _make_logic_node("req-bad", extra={"requires_subflow": bad_req})
                    )

        for field, bad_val in (
            ("summary", 123),
            ("tech_badge", ["Python"]),
            ("target_node_id", 42),
            ("cycle_back_to", True),
        ):
            with self.subTest(step_field=field):
                step = {"step_id": "s1", "label": "Step 1", "col": 0, "lane": "main", field: bad_val}
                with self.assertRaises(ValueError):
                    archify_registry.validate_logic_node(_make_logic_node("step-bad", steps=[step]))


class TestValidateNodeRichness(unittest.TestCase):
    """Behavior tests for validate_node_richness across strict and legacy modes."""

    def test_valid_graphs_pass_in_all_payload_shapes_without_mutation(self) -> None:
        import archify_registry

        graph_dict = _make_rich_pair_graph()
        graph_list = {
            "root_flows": ["root-flow"],
            "nodes": list(graph_dict["nodes"].values()),
        }
        direct_map = dict(graph_dict["nodes"])

        for label, payload in (("dict", graph_dict), ("list", graph_list), ("direct", direct_map)):
            with self.subTest(shape=label):
                snapshot = copy.deepcopy(payload)
                errors = archify_registry.validate_node_richness(payload, strict=True)
                self.assertEqual(errors, [])
                self.assertEqual(payload, snapshot)

    def test_rejects_empty_short_and_title_duplicate_summary(self) -> None:
        import archify_registry

        cases = [
            ("empty", "Auth Service", ""),
            ("whitespace", "Auth Service", "   \t  "),
            ("too-short", "Auth Service", "Checks auth."),
            ("padded-short", "Auth Service", "   Short text   "),
            ("exact-dup", "Authentication Gate Service", "Authentication Gate Service"),
            ("case-ws-dup", "  Authentication Gate Service ", "authentication gate service"),
        ]
        for label, title, bad_summary in cases:
            with self.subTest(case=label):
                node = _make_logic_node("leaf-1", title=title, summary=bad_summary)
                errors = archify_registry.validate_node_richness({"nodes": [node]}, strict=True)
                self.assertTrue(errors, f"Expected errors for {label}")
                self.assertTrue(any("summary" in err for err in errors))

        exact_15 = _make_logic_node("leaf-ok", title="Gate", summary="Validates input")
        self.assertEqual(len(exact_15["natural_explanation"]["summary"]), 15)
        self.assertEqual(archify_registry.validate_node_richness({"nodes": [exact_15]}, strict=True), [])

    def test_requires_what_goes_where_or_why_it_exists(self) -> None:
        import archify_registry

        both_empty = _make_logic_node("n1", what_goes_where="", why_it_exists="")
        self.assertTrue(archify_registry.validate_node_richness({"nodes": [both_empty]}, strict=True))

        both_short = _make_logic_node("n2", what_goes_where="Too short", why_it_exists="Also tiny")
        self.assertTrue(archify_registry.validate_node_richness({"nodes": [both_short]}, strict=True))

        only_wgw = _make_logic_node("n3", what_goes_where="Routes payload safely to storage.", why_it_exists="")
        self.assertEqual(archify_registry.validate_node_richness({"nodes": [only_wgw]}, strict=True), [])

        only_why = _make_logic_node("n4", what_goes_where="", why_it_exists="Prevents invalid state transitions.")
        self.assertEqual(archify_registry.validate_node_richness({"nodes": [only_why]}, strict=True), [])

    def test_link_integrity_enforced_in_strict_and_non_strict_modes(self) -> None:
        import archify_registry

        dead_target = _make_rich_pair_graph()
        dead_target["nodes"]["root-flow"]["sub_flow"]["steps"][0]["target_node_id"] = "missing-node"
        for strict in (True, False):
            with self.subTest(kind="target_node_id", strict=strict):
                errs = archify_registry.validate_node_richness(dead_target, strict=strict)
                self.assertTrue(any("missing-node" in err and "target_node_id" in err for err in errs))

        dead_cycle = _make_rich_pair_graph()
        dead_cycle["nodes"]["root-flow"]["sub_flow"]["steps"][0]["cycle_back_to"] = "ghost-root"
        for strict in (True, False):
            with self.subTest(kind="cycle_back_to", strict=strict):
                errs = archify_registry.validate_node_richness(dead_cycle, strict=strict)
                self.assertTrue(any("ghost-root" in err and "cycle_back_to" in err for err in errs))

        valid_cycle = _make_rich_pair_graph()
        valid_cycle["nodes"]["root-flow"]["sub_flow"]["steps"][0]["cycle_back_to"] = "root-flow"
        self.assertEqual(archify_registry.validate_node_richness(valid_cycle, strict=True), [])

    def test_multi_node_requires_subflow_for_roots_and_flagged_nodes(self) -> None:
        import archify_registry

        missing_root_sf = _make_rich_pair_graph()
        del missing_root_sf["nodes"]["root-flow"]["sub_flow"]
        errs = archify_registry.validate_node_richness(missing_root_sf, strict=True)
        self.assertTrue(any("sub_flow" in err and "root-flow" in err for err in errs))

        empty_steps_sf = _make_rich_pair_graph()
        empty_steps_sf["nodes"]["root-flow"]["sub_flow"]["steps"] = []
        errs_empty = archify_registry.validate_node_richness(empty_steps_sf, strict=True)
        self.assertTrue(any("sub_flow" in err and "root-flow" in err for err in errs_empty))

        flagged_child = _make_rich_pair_graph()
        flagged_child["nodes"]["child-check"]["requires_subflow"] = True
        errs_flagged = archify_registry.validate_node_richness(flagged_child, strict=True)
        self.assertTrue(any("sub_flow" in err and "child-check" in err for err in errs_flagged))

        flow_root_kind = _make_rich_pair_graph()
        flow_root_kind["nodes"]["child-check"]["node_kind"] = "flow_root"
        errs_kind = archify_registry.validate_node_richness(flow_root_kind, strict=True)
        self.assertTrue(any("sub_flow" in err and "child-check" in err for err in errs_kind))

    def test_technical_depth_required_for_composite_and_high_level_nodes(self) -> None:
        import archify_registry

        base = _make_rich_pair_graph()
        child = base["nodes"]["child-check"]
        child.pop("tech_stack", None)
        child.pop("algorithm", None)
        child["io_contract"] = {"inputs": [], "outputs": [], "side_effects": ["Writes log"]}

        errs = archify_registry.validate_node_richness(base, strict=True)
        self.assertTrue(any("child-check" in err and "technical" in err.lower() for err in errs))

        alternatives: list[tuple[str, dict[str, Any]]] = [
            ("tech_stack", {"tech_stack": ["Python 3"]}),
            ("alg_str", {"algorithm": "Linear scan"}),
            ("alg_summary", {"algorithm": {"summary": "DFS traversal"}}),
            ("alg_steps", {"algorithm": {"steps": ["Push root"]}}),
            ("alg_complexity", {"algorithm": {"complexity": "O(n)"}}),
            ("io_inputs", {"io_contract": {"inputs": ["raw_json"], "outputs": [], "side_effects": []}}),
            ("io_outputs", {"io_contract": {"inputs": [], "outputs": ["errors"], "side_effects": []}}),
        ]
        for label, patch in alternatives:
            with self.subTest(tech_source=label):
                candidate = copy.deepcopy(base)
                candidate["nodes"]["child-check"].update(patch)
                self.assertEqual(archify_registry.validate_node_richness(candidate, strict=True), [])

        empty_meta = copy.deepcopy(base)
        empty_meta["nodes"]["child-check"].update({"tech_stack": [], "algorithm": {}})
        self.assertTrue(archify_registry.validate_node_richness(empty_meta, strict=True))

        deep_leaf = copy.deepcopy(base)
        deep_leaf["nodes"]["child-check"]["depth"] = 3
        self.assertEqual(archify_registry.validate_node_richness(deep_leaf, strict=True), [])

    def test_single_node_leaf_passes_strict_without_subflow_or_tech_meta(self) -> None:
        import archify_registry

        single_leaf = {
            "root_flows": ["solo-leaf"],
            "nodes": {
                "solo-leaf": {
                    "node_id": "solo-leaf",
                    "title": "Solo Config Loader",
                    "depth": 1,
                    "node_kind": "flow_root",
                    "natural_explanation": {
                        "summary": "Loads user configuration safely from the local workspace.",
                        "what_goes_where": "Reads config JSON and returns normalized defaults.",
                        "why_it_exists": "",
                        "edge_cases": [],
                    },
                }
            },
        }
        self.assertEqual(archify_registry.validate_node_richness(single_leaf, strict=True), [])

    def test_non_strict_mode_preserves_legacy_light_nodes(self) -> None:
        import archify_registry

        legacy_graph = {
            "nodes": [
                {
                    "node_id": "r1",
                    "title": "Root",
                    "depth": 1,
                    "sub_flow": {
                        "slice_id": "sr1",
                        "max_cols": 2,
                        "steps": [{"step_id": "s1", "label": "Next", "col": 0, "target_node_id": "r2"}],
                        "edges": [],
                    },
                },
                {
                    "node_id": "r2",
                    "title": "Child",
                    "depth": 2,
                    "sub_flow": {
                        "slice_id": "sr2",
                        "max_cols": 2,
                        "steps": [
                            {
                                "step_id": "s2",
                                "label": "Back",
                                "col": 0,
                                "target_node_id": "r1",
                                "cycle_back_to": "r1",
                            }
                        ],
                        "edges": [],
                    },
                },
            ]
        }
        self.assertEqual(archify_registry.validate_node_richness(legacy_graph, strict=False), [])
        self.assertTrue(archify_registry.validate_node_richness(legacy_graph, strict=True))

    def test_tdq_log_toggle_for_validate_node_richness(self) -> None:
        import archify_registry

        graph = _make_rich_pair_graph()
        buf_on = io.StringIO()
        with mock.patch.dict(os.environ, {"TDQ_LOG": "1"}), contextlib.redirect_stderr(buf_on):
            archify_registry.validate_node_richness(graph, strict=True)
        self.assertRegex(
            buf_on.getvalue(),
            r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\] archify_registry: "
            r"validate_node_richness strict=True nodes=2 errors=0",
        )

        buf_off = io.StringIO()
        with mock.patch.dict(os.environ, {"TDQ_LOG": "0"}), contextlib.redirect_stderr(buf_off):
            archify_registry.validate_node_richness(graph, strict=True)
        self.assertEqual(buf_off.getvalue(), "")

    def test_strict_rejects_leaf_step_without_summary(self) -> None:
        import archify_registry

        graph = _make_rich_pair_graph()
        graph["nodes"]["root-flow"]["sub_flow"]["steps"].append(
            {"step_id": "st_bare_leaf", "label": "Bare Leaf", "col": 1, "lane": "branch"}
        )
        errs = archify_registry.validate_node_richness(graph, strict=True)
        self.assertTrue(any("st_bare_leaf" in e and "summary" in e for e in errs), errs)

        graph["nodes"]["root-flow"]["sub_flow"]["steps"][-1]["summary"] = (
            "Detailed explanation for this leaf step."
        )
        self.assertEqual(archify_registry.validate_node_richness(graph, strict=True), [])

    def test_compact_planned_l1_l2_relaxes_depth2_leaf_bloat_keeps_strict_default(self) -> None:
        import archify_portal
        import archify_registry

        compact = {
            "schema_profile": "ba-preview",
            "evidence_kind": "planned",
            "max_depth": 2,
            "root_flows": ["flow-root"],
            "nodes": {
                "flow-root": _make_logic_node(
                    "flow-root",
                    title="BA Flow Root",
                    depth=1,
                    steps=[
                        {
                            "step_id": "st-1",
                            "label": "Check Auth",
                            "col": 0,
                            "lane": "main",
                            "target_node_id": "mod-auth",
                        }
                    ],
                    extra={"tech_stack": ["Python 3"]},
                ),
                "mod-auth": _make_logic_node(
                    "mod-auth",
                    title="Auth Boundary",
                    depth=2,
                    node_kind="flow_root",
                    steps=[{"step_id": "leaf-1", "label": "Validate", "col": 0, "lane": "main"}],
                    extra={"tech_stack": ["Python 3"], "requires_subflow": True},
                ),
            },
        }
        # Strict default / committed / working-tree rejects depth-2 leaf step missing summary.
        self.assertTrue(archify_registry.validate_node_richness(compact, strict=True))
        self.assertTrue(archify_registry.validate_node_richness(compact, strict=True, evidence_kind="working-tree"))
        self.assertTrue(archify_registry.validate_node_richness(compact, strict=True, evidence_kind="committed"))
        # Compact planned L1-L2 accepts depth-2 relaxed sub_flow/leaf steps and renders standalone HTML.
        self.assertEqual(archify_registry.validate_node_richness(compact, strict=True, evidence_kind="planned"), [])
        html_out = archify_portal.render_drilldown_standalone(compact, strict=True)
        self.assertIn("Auth Boundary", html_out)

        # Even without schema_profile, <= 6 nodes and depth <= 2 on planned activates compact mode.
        no_profile = copy.deepcopy(compact)
        no_profile.pop("schema_profile")
        del no_profile["nodes"]["mod-auth"]["sub_flow"]
        self.assertEqual(archify_registry.validate_node_richness(no_profile, strict=True, evidence_kind="planned"), [])
        self.assertTrue(archify_registry.validate_node_richness(no_profile, strict=True))

        # Core richness invariants still enforced in compact planned mode.
        bad_summary = copy.deepcopy(compact)
        bad_summary["nodes"]["mod-auth"]["natural_explanation"]["summary"] = "Auth Boundary"
        self.assertTrue(archify_registry.validate_node_richness(bad_summary, strict=True, evidence_kind="planned"))

        bad_tech = copy.deepcopy(compact)
        bad_tech["nodes"]["mod-auth"].pop("tech_stack", None)
        bad_tech["nodes"]["mod-auth"].pop("algorithm", None)
        bad_tech["nodes"]["mod-auth"]["io_contract"] = {"inputs": [], "outputs": [], "side_effects": []}
        self.assertTrue(archify_registry.validate_node_richness(bad_tech, strict=True, evidence_kind="planned"))

        bad_link = copy.deepcopy(compact)
        bad_link["nodes"]["flow-root"]["sub_flow"]["steps"][0]["target_node_id"] = "ghost-node"
        self.assertTrue(archify_registry.validate_node_richness(bad_link, strict=True, evidence_kind="planned"))


if __name__ == "__main__":
    unittest.main()

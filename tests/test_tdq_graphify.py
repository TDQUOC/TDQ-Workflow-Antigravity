"""Contract tests for TDQ's full Graphify transaction."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from helper import ROOT

sys.path.insert(0, os.path.join(ROOT, "scripts"))
import tdq_graphify  # noqa: E402

GRAPHIFY_SCRIPT = os.path.join(ROOT, "scripts", "tdq_graphify.py")


class FakeRun:
    def __init__(self, results):
        self.results = iter(results)
        self.calls = []

    def __call__(self, command, cwd, timeout):
        self.calls.append((command, cwd, timeout))
        result = next(self.results)
        if command == ["graphify", "wiki"] and result[0] == 0:
            output = os.path.join(cwd, "graphify-out", "wiki")
            os.makedirs(output, exist_ok=True)
            with open(os.path.join(output, "index.md"), "w", encoding="utf-8") as handle:
                handle.write("# Derived wiki\n")
        return result


class FullTransactionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        with open(os.path.join(self.temp.name, "app.py"), "w", encoding="utf-8") as handle:
            handle.write("print('ok')\n")
        with open(os.path.join(self.temp.name, "README.md"), "w", encoding="utf-8") as handle:
            handle.write("# Docs\n")

    def test_success_runs_full_then_wiki_and_writes_manifest(self):
        runner = FakeRun([(0, "extract ok"), (0, "wiki ok")])
        result = tdq_graphify.full_extract(self.temp.name, runner=runner)
        self.assertTrue(result.ok, result.message)
        self.assertEqual(runner.calls[0][0], ["graphify", "extract", "."])
        self.assertNotIn("--code-only", runner.calls[0][0])
        self.assertEqual(runner.calls[1][0], ["graphify", "wiki"])
        manifest = os.path.join(self.temp.name, "graphify-out", "tdq-full-manifest.json")
        with open(manifest, encoding="utf-8") as handle:
            data = json.load(handle)
        self.assertEqual(data["status"], "fresh")
        self.assertTrue(data["inputs"])
        self.assertNotIn("token", json.dumps(data).lower())

    def test_extract_failure_is_closed_and_skips_wiki(self):
        runner = FakeRun([(1, "backend unavailable")])
        result = tdq_graphify.full_extract(self.temp.name, runner=runner)
        self.assertFalse(result.ok)
        self.assertTrue(result.stale)
        self.assertIn("LSP + grep", result.message)
        self.assertEqual(len(runner.calls), 1)
        self.assertFalse(os.path.exists(os.path.join(self.temp.name, "graphify-out", "tdq-full-manifest.json")))

    def test_wiki_failure_is_closed_and_does_not_publish_manifest(self):
        runner = FakeRun([(0, "extract ok"), (1, "wiki failed")])
        result = tdq_graphify.full_extract(self.temp.name, runner=runner)
        self.assertFalse(result.ok)
        self.assertIn("wiki failed", result.message)
        self.assertFalse(os.path.exists(os.path.join(self.temp.name, "graphify-out", "tdq-full-manifest.json")))

    def test_stale_detects_doc_or_config_change(self):
        runner = FakeRun([(0, "extract ok"), (0, "wiki ok")])
        self.assertTrue(tdq_graphify.full_extract(self.temp.name, runner=runner).ok)
        self.assertFalse(tdq_graphify.freshness(self.temp.name).stale)
        with open(os.path.join(self.temp.name, "README.md"), "a", encoding="utf-8") as handle:
            handle.write("changed\n")
        self.assertTrue(tdq_graphify.freshness(self.temp.name).stale)

    def test_log_metadata_does_not_include_secrets(self):
        previous = os.environ.get("OPENAI_API_KEY")
        os.environ["OPENAI_API_KEY"] = "secret-value"
        try:
            runner = FakeRun([(0, "extract ok"), (0, "wiki ok")])
            result = tdq_graphify.full_extract(self.temp.name, runner=runner)
            self.assertTrue(result.ok)
            manifest = os.path.join(self.temp.name, "graphify-out", "tdq-full-manifest.json")
            with open(manifest, encoding="utf-8") as handle:
                self.assertNotIn("secret-value", handle.read())
        finally:
            if previous is None:
                os.environ.pop("OPENAI_API_KEY")
            else:
                os.environ["OPENAI_API_KEY"] = previous

    def test_graphify_output_is_not_an_input(self):
        os.makedirs(os.path.join(self.temp.name, "graphify-out", "wiki"))
        with open(os.path.join(self.temp.name, "graphify-out", "wiki", "index.md"), "w", encoding="utf-8") as handle:
            handle.write("derived wiki\n")
        paths = tdq_graphify.input_files(self.temp.name)
        self.assertEqual(sorted(path.name for path in paths), ["README.md", "app.py"])

    def test_graphifyignore_patterns_filter_matching_paths(self):
        with open(os.path.join(self.temp.name, ".graphifyignore"), "w", encoding="utf-8") as handle:
            handle.write(
                "# Ignore tests, artifacts, targets, and scratch files\n"
                "\n"
                "tests/\n"
                "docs/tdq/artifacts/\n"
                "hooks/rust/*/target/\n"
                "**/vendor/\n"
                "*.tmp.py\n"
                "/scratch.py\n"
                "*.md\n"
                "!README.md\n"
            )
        rel_files = [
            "scripts/core.py",
            "hooks/rust/tdq-dispatch/src/main.rs",
            "hooks/rust/tdq-dispatch/target/debug/gen.rs",
            "tests/test_core.py",
            "sub/vendor/dep.py",
            "scripts/gen.tmp.py",
            "scratch.py",
            "sub/scratch.py",
            "notes.md",
        ]
        for rel in rel_files:
            full = os.path.join(self.temp.name, rel)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as handle:
                handle.write("# x\n")

        got = sorted(
            os.path.relpath(p, self.temp.name).replace("\\", "/")
            for p in tdq_graphify.input_files(self.temp.name)
        )
        self.assertEqual(
            got,
            [
                "README.md",
                "app.py",
                "hooks/rust/tdq-dispatch/src/main.rs",
                "scripts/core.py",
                "sub/scratch.py",
            ],
        )

    def test_editing_docs_target_worktrees_plugins_preserves_freshness(self):
        ignored_paths = [
            "docs/tdq/spec.md",
            "target/debug/out.rs",
            ".tdq-worktrees/slot-1/wip.py",
            "plugins/tdq-workflow-agy/scripts/copy.py",
        ]
        for rel in ignored_paths:
            full = os.path.join(self.temp.name, rel)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as handle:
                handle.write("v1\n")

        runner = FakeRun([(0, "extract ok"), (0, "wiki ok")])
        self.assertTrue(tdq_graphify.full_extract(self.temp.name, runner=runner).ok)
        self.assertFalse(tdq_graphify.freshness(self.temp.name).stale)

        for rel in ignored_paths:
            with open(os.path.join(self.temp.name, rel), "a", encoding="utf-8") as handle:
                handle.write("v2\n")
        with open(os.path.join(self.temp.name, "docs", "tdq", "state.json"), "w", encoding="utf-8") as handle:
            handle.write('{"phase": "implement"}\n')

        out = tdq_graphify.freshness(self.temp.name)
        self.assertTrue(out.ok, out.message)
        self.assertFalse(out.stale)

        repo_inputs = [
            os.path.relpath(p, ROOT).replace("\\", "/")
            for p in tdq_graphify.input_files(ROOT)
        ]
        self.assertFalse(any(p.startswith(("docs/", "tests/", "plugins/", "target/", ".tdq-worktrees/")) for p in repo_inputs))

    def test_stat_cache_skips_rehash_and_detects_size_and_same_second_mutations(self):
        with open(os.path.join(self.temp.name, ".graphifyignore"), "w", encoding="utf-8") as handle:
            handle.write("tests/\n")
        app_path = os.path.join(self.temp.name, "app.py")
        runner = FakeRun([(0, "extract ok"), (0, "wiki ok")])
        self.assertTrue(tdq_graphify.full_extract(self.temp.name, runner=runner).ok)

        with mock.patch.object(tdq_graphify, "_sha256", wraps=tdq_graphify._sha256) as spy:
            self.assertFalse(tdq_graphify.freshness(self.temp.name).stale)
            self.assertFalse(tdq_graphify.freshness(self.temp.name).stale)
            self.assertEqual(spy.call_count, 0)

        # Size change even with identical mtime_ns must invalidate cache and mark stale.
        before = os.stat(app_path)
        with open(app_path, "w", encoding="utf-8") as handle:
            handle.write("print('ok-longer')\n")
        os.utime(app_path, ns=(before.st_atime_ns, before.st_mtime_ns))
        with mock.patch.object(tdq_graphify, "_sha256", wraps=tdq_graphify._sha256) as spy:
            out_size = tdq_graphify.freshness(self.temp.name)
            self.assertTrue(out_size.stale)
            self.assertEqual(spy.call_count, 1)

        # Same-second same-byte-length mutation changes mtime_ns and must mark stale.
        runner2 = FakeRun([(0, "extract ok"), (0, "wiki ok")])
        self.assertTrue(tdq_graphify.full_extract(self.temp.name, runner=runner2).ok)
        with open(app_path, "w", encoding="utf-8") as handle:
            handle.write("print('NO-longer')\n")
        with mock.patch.object(tdq_graphify, "_sha256", wraps=tdq_graphify._sha256) as spy:
            out_same_sec = tdq_graphify.freshness(self.temp.name)
            self.assertTrue(out_same_sec.stale)
            self.assertEqual(spy.call_count, 1)

    def test_repeated_status_speed_under_half_second(self):
        for idx in range(400):
            doc_p = os.path.join(self.temp.name, "docs", "tdq", f"d{idx}.md")
            os.makedirs(os.path.dirname(doc_p), exist_ok=True)
            with open(doc_p, "w", encoding="utf-8") as handle:
                handle.write("# doc\n")
        for idx in range(120):
            src_p = os.path.join(self.temp.name, "scripts", f"m{idx}.py")
            os.makedirs(os.path.dirname(src_p), exist_ok=True)
            with open(src_p, "w", encoding="utf-8") as handle:
                handle.write(f"VAL = {idx}\n")

        runner = FakeRun([(0, "extract ok"), (0, "wiki ok")])
        self.assertTrue(tdq_graphify.full_extract(self.temp.name, runner=runner).ok)
        tdq_graphify._status_payload(self.temp.name)

        t0 = time.monotonic()
        payload = tdq_graphify._status_payload(self.temp.name)
        elapsed = time.monotonic() - t0
        self.assertFalse(payload["stale"])
        self.assertLessEqual(elapsed, 0.5)


class GraphifyCliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        with open(os.path.join(self.temp.name, "app.py"), "w", encoding="utf-8") as handle:
            handle.write("def run():\n    return 1\n")

    def _run_cli(self, *args, tdq_log="0"):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        if tdq_log is None:
            env.pop("TDQ_LOG", None)
        else:
            env["TDQ_LOG"] = tdq_log
        proc = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", GRAPHIFY_SCRIPT, *args],
            capture_output=True, encoding="utf-8", text=True, timeout=60, env=env,
        )
        return proc.returncode, proc.stdout, proc.stderr

    def test_help_and_tdq_log_zero_behavior(self):
        rc, out, err = self._run_cli("--help", tdq_log="0")
        self.assertEqual(rc, 0)
        self.assertEqual(err, "")
        for sub in ("freshness", "status", "query"):
            self.assertIn(sub, out)

        rc_on, _out_on, err_on = self._run_cli("status", "--project", self.temp.name, tdq_log=None)
        self.assertEqual(rc_on, 0)
        self.assertRegex(err_on, r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")

        rc_off, _out_off, err_off = self._run_cli("status", "--project", self.temp.name, "--json", tdq_log="0")
        self.assertEqual(rc_off, 0)
        self.assertEqual(err_off, "")

    def test_freshness_and_status_cli(self):
        rc_missing, out_missing, err_missing = self._run_cli("freshness", "--project", self.temp.name, "--json")
        self.assertEqual(rc_missing, 1)
        self.assertEqual(err_missing, "")
        self.assertTrue(json.loads(out_missing)["stale"])

        runner = FakeRun([(0, "extract ok"), (0, "wiki ok")])
        self.assertTrue(tdq_graphify.full_extract(self.temp.name, runner=runner).ok)

        rc_fresh, out_fresh, err_fresh = self._run_cli("freshness", "--project", self.temp.name, "--json")
        self.assertEqual(rc_fresh, 0)
        self.assertEqual(err_fresh, "")
        fresh_data = json.loads(out_fresh)
        self.assertTrue(fresh_data["ok"])
        self.assertFalse(fresh_data["stale"])

        rc_st, out_st, _err_st = self._run_cli("status", "--project", self.temp.name, "--json")
        self.assertEqual(rc_st, 0)
        st_data = json.loads(out_st)
        self.assertEqual(st_data["status"], "fresh")
        self.assertTrue(st_data["wiki_exists"])

    def test_query_subcommand(self):
        rc_miss, out_miss, _ = self._run_cli("query", "Outcome", "--project", self.temp.name, "--json")
        self.assertEqual(rc_miss, 1)
        self.assertFalse(json.loads(out_miss)["ok"])

        os.makedirs(os.path.join(self.temp.name, "graphify-out"), exist_ok=True)
        graph_payload = {
            "nodes": [
                {"id": "n_outcome", "label": "Outcome", "norm_label": "outcome", "source_file": "app.py", "source_location": "L1"},
                {"id": "n_other", "label": "helper_fn", "norm_label": "helper_fn", "source_file": "util.py", "source_location": "L9"},
            ],
            "links": [{"source": "n_outcome", "target": "n_other", "relation": "uses"}],
        }
        with open(os.path.join(self.temp.name, "graphify-out", "graph.json"), "w", encoding="utf-8") as handle:
            json.dump(graph_payload, handle)

        rc_ok, out_ok, err_ok = self._run_cli("query", "Outcome", "--project", self.temp.name, "--json")
        self.assertEqual(rc_ok, 0)
        self.assertEqual(err_ok, "")
        q_data = json.loads(out_ok)
        self.assertTrue(q_data["ok"])
        self.assertEqual(q_data["matches"][0]["id"], "n_outcome")
        self.assertEqual(len(q_data["edges"]), 1)
        self.assertTrue(q_data["stale_warning"])

        rc_miss_strict, out_miss_strict, _ = self._run_cli(
            "query", "Outcome", "--project", self.temp.name, "--strict", "--json"
        )
        self.assertEqual(rc_miss_strict, 1)
        self.assertFalse(json.loads(out_miss_strict)["ok"])

    def test_query_soft_stale_warns_without_failing_unless_strict(self):
        runner = FakeRun([(0, "extract ok"), (0, "wiki ok")])
        self.assertTrue(tdq_graphify.full_extract(self.temp.name, runner=runner).ok)
        graph_payload = {
            "nodes": [
                {"id": "n_outcome", "label": "Outcome", "norm_label": "outcome", "source_file": "app.py", "source_location": "L1"},
            ],
            "links": [],
        }
        with open(os.path.join(self.temp.name, "graphify-out", "graph.json"), "w", encoding="utf-8") as handle:
            json.dump(graph_payload, handle)

        # Introduce source drift so manifest exists and is stale.
        with open(os.path.join(self.temp.name, "app.py"), "a", encoding="utf-8") as handle:
            handle.write("x = 2\n")

        rc_soft, out_soft, err_soft = self._run_cli("query", "Outcome", "--project", self.temp.name, "--json", tdq_log="0")
        self.assertEqual(rc_soft, 0)
        self.assertEqual(err_soft, "")
        soft_data = json.loads(out_soft)
        self.assertTrue(soft_data["ok"])
        self.assertTrue(soft_data["stale"])
        self.assertFalse(soft_data["fresh"])
        self.assertEqual(soft_data["matches"][0]["id"], "n_outcome")
        self.assertIn("changed", soft_data["stale_warning"])

        rc_txt, out_txt, err_txt = self._run_cli("query", "Outcome", "--project", self.temp.name, tdq_log="0")
        self.assertEqual(rc_txt, 0)
        self.assertIn("Warning:", err_txt)
        self.assertIn("Outcome", out_txt)

        rc_strict, out_strict, _ = self._run_cli(
            "query", "Outcome", "--project", self.temp.name, "--strict", "--json", tdq_log="0"
        )
        self.assertEqual(rc_strict, 1)
        strict_data = json.loads(out_strict)
        self.assertFalse(strict_data["ok"])
        self.assertEqual(strict_data["matches"], [])
        self.assertIn("Stale graph refused", strict_data["error"])


if __name__ == "__main__":
    unittest.main()

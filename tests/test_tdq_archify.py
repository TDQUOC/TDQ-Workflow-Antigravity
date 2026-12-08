"""Unit tests for tdq_archify adapter module.

Tests cover:
- find_archify_root & get_archify_bin
- check_environment (Node >= 18 check, missing Node, missing Archify)
- build_finalize_command (quality, json, repo-root flags)
- graphify_to_archify (AST parsing, community filtering, max_nodes, sources)
- open_artifact (platform-specific browser opening)
- cli execution (check, test-bridge, bridge, render, sync-master)
- atomic_delivery and run_finalize execution
"""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helper import ROOT

sys.path.insert(0, os.path.join(ROOT, "scripts"))
import tdq_archify


class TestFindArchifyRoot(unittest.TestCase):
    """Test suite for find_archify_root and get_archify_bin."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.temp_dir, True)

    def test_find_archify_root_via_env(self):
        """ARCHIFY_ROOT environment variable pointing to a valid installation."""
        bin_dir = Path(self.temp_dir) / "bin"
        bin_dir.mkdir(parents=True)
        mjs_file = bin_dir / "archify.mjs"
        mjs_file.write_text("// test archify entry", encoding="utf-8")

        with mock.patch.dict(os.environ, {"ARCHIFY_ROOT": self.temp_dir}):
            root = tdq_archify.find_archify_root()
            self.assertEqual(root, self.temp_dir)

    def test_find_archify_root_via_nested_bin(self):
        """ARCHIFY_ROOT containing archify/bin/archify.mjs."""
        bin_dir = Path(self.temp_dir) / "archify" / "bin"
        bin_dir.mkdir(parents=True)
        mjs_file = bin_dir / "archify.mjs"
        mjs_file.write_text("// test archify entry", encoding="utf-8")

        with mock.patch.dict(os.environ, {"ARCHIFY_ROOT": self.temp_dir}):
            root = tdq_archify.find_archify_root()
            self.assertEqual(root, self.temp_dir)

    def test_find_archify_root_not_found(self):
        """Returns None when no candidate directories contain archify.mjs."""
        with (
            mock.patch.dict(os.environ, {"ARCHIFY_ROOT": ""}, clear=True),
            mock.patch("pathlib.Path.exists", return_value=False),
        ):
            root = tdq_archify.find_archify_root()
            self.assertIsNone(root)

    def test_get_archify_bin_direct(self):
        """Resolve archify.mjs under direct bin/."""
        bin_dir = Path(self.temp_dir) / "bin"
        bin_dir.mkdir(parents=True)
        mjs_file = bin_dir / "archify.mjs"
        mjs_file.write_text("// direct", encoding="utf-8")

        resolved = tdq_archify.get_archify_bin(self.temp_dir)
        self.assertEqual(resolved, mjs_file)

    def test_get_archify_bin_nested(self):
        """Resolve archify.mjs under archify/bin/."""
        bin_dir = Path(self.temp_dir) / "archify" / "bin"
        bin_dir.mkdir(parents=True)
        mjs_file = bin_dir / "archify.mjs"
        mjs_file.write_text("// nested", encoding="utf-8")

        resolved = tdq_archify.get_archify_bin(self.temp_dir)
        self.assertEqual(resolved, mjs_file)

    def test_get_archify_bin_none_when_missing(self):
        """Returns None if archify.mjs does not exist in root."""
        resolved = tdq_archify.get_archify_bin(self.temp_dir)
        self.assertIsNone(resolved)


class TestCheckEnvironment(unittest.TestCase):
    """Test suite for check_environment pre-flight validation."""

    def test_check_environment_no_node(self):
        """When Node.js is not installed, node_ok and ready must be False."""
        with (
            mock.patch("shutil.which", return_value=None),
            mock.patch("archify_delivery.find_archify_root", return_value=None),
        ):
            env = tdq_archify.check_environment()
            self.assertFalse(env["node_ok"])
            self.assertEqual(env["node_version"], "")
            self.assertFalse(env["ready"])

    def test_check_environment_old_node(self):
        """When Node.js version is < 18, node_ok must be False."""
        mock_proc = mock.MagicMock(stdout="v16.14.2\n")
        with (
            mock.patch("shutil.which", return_value="node"),
            mock.patch("subprocess.run", return_value=mock_proc),
            mock.patch("archify_delivery.find_archify_root", return_value="/opt/archify"),
            mock.patch("archify_delivery.get_archify_bin", return_value=Path("/opt/archify/bin/archify.mjs")),
        ):
            env = tdq_archify.check_environment()
            self.assertFalse(env["node_ok"])
            self.assertIn("16", env["node_version"])
            self.assertFalse(env["ready"])

    def test_check_environment_valid_node_and_archify(self):
        """When Node >= 18 and Archify is installed, ready must be True."""
        mock_proc = mock.MagicMock(stdout="v20.10.0\n")
        with (
            mock.patch("shutil.which", return_value="node"),
            mock.patch("subprocess.run", return_value=mock_proc),
            mock.patch("archify_delivery.find_archify_root", return_value="/opt/archify"),
            mock.patch("archify_delivery.get_archify_bin", return_value=Path("/opt/archify/bin/archify.mjs")),
        ):
            env = tdq_archify.check_environment()
            self.assertTrue(env["node_ok"])
            self.assertEqual(env["node_version"], "v20.10.0")
            self.assertEqual(env["archify_root"], "/opt/archify")
            self.assertTrue(env["ready"])

    def test_check_environment_valid_node_missing_archify(self):
        """When Node >= 18 but Archify is missing, ready must be False."""
        mock_proc = mock.MagicMock(stdout="v22.5.0\n")
        with (
            mock.patch("shutil.which", return_value="node"),
            mock.patch("subprocess.run", return_value=mock_proc),
            mock.patch("archify_delivery.find_archify_root", return_value=None),
        ):
            env = tdq_archify.check_environment()
            self.assertTrue(env["node_ok"])
            self.assertFalse(env["ready"])


class TestBuildFinalizeCommand(unittest.TestCase):
    """Test suite for build_finalize_command argument construction."""

    def test_build_finalize_command_success(self):
        """Verify command arguments match CLI contract."""
        fake_bin = Path("/tmp/archify/bin/archify.mjs")
        with (
            mock.patch("shutil.which", return_value="node"),
            mock.patch("archify_delivery.get_archify_bin", return_value=fake_bin),
        ):
            cmd = tdq_archify.build_finalize_command(
                diagram_type="architecture",
                candidate_path="candidate.json",
                output_path="out.html",
                quality="showcase",
            )
            self.assertEqual(cmd[0], "node")
            self.assertEqual(cmd[1], str(fake_bin))
            self.assertEqual(cmd[2], "finalize")
            self.assertEqual(cmd[3], "architecture")
            self.assertEqual(cmd[4], "candidate.json")
            self.assertEqual(cmd[5], "out.html")
            self.assertIn("--quality", cmd)
            self.assertEqual(cmd[cmd.index("--quality") + 1], "showcase")
            self.assertIn("--json", cmd)

    def test_build_finalize_command_with_repo_root(self):
        """Verify --repo-root is appended when specified."""
        fake_bin = Path("/tmp/archify/bin/archify.mjs")
        with (
            mock.patch("shutil.which", return_value="node"),
            mock.patch("archify_delivery.get_archify_bin", return_value=fake_bin),
        ):
            cmd = tdq_archify.build_finalize_command(
                diagram_type="architecture",
                candidate_path="candidate.json",
                output_path="out.html",
                repo_root="/repo",
            )
            self.assertIn("--repo-root", cmd)
            self.assertEqual(cmd[cmd.index("--repo-root") + 1], "/repo")

    def test_build_finalize_command_missing_archify_bin(self):
        """Raises FileNotFoundError when archify binary cannot be located."""
        with (
            mock.patch("archify_delivery.get_archify_bin", return_value=None),
            self.assertRaises(FileNotFoundError),
        ):
            tdq_archify.build_finalize_command(
                diagram_type="architecture",
                candidate_path="candidate.json",
                output_path="out.html",
            )


class TestGraphifyToArchify(unittest.TestCase):
    """Test suite for graphify_to_archify parser and JSON-IR structure."""

    def setUp(self):
        self.sample_graph = {
            "directed": True,
            "nodes": [
                {
                    "id": "auth_svc",
                    "label": "Auth Service",
                    "community": 1,
                    "source_file": "src/auth.py",
                    "source_location": "L10-L40",
                    "type": "security",
                },
                {
                    "id": "order_api",
                    "label": "Order API",
                    "community": 1,
                    "source_file": "src/order.py",
                    "source_location": "L50",
                    "type": "backend",
                },
                {
                    "id": "postgres_db",
                    "label": "Postgres DB",
                    "community": 1,
                    "source_file": "src/db.py",
                    "source_location": "L100",
                    "type": "database",
                },
                {
                    "id": "frontend_app",
                    "label": "Web Client",
                    "community": 2,
                    "source_file": "frontend/app.tsx",
                    "type": "frontend",
                },
                {
                    "id": "kafka_stream",
                    "label": "Kafka Event Bus",
                    "community": 2,
                    "type": "messagebus",
                },
                {
                    "id": "s3_storage",
                    "label": "AWS S3",
                    "community": 2,
                    "type": "cloud",
                },
                {
                    "id": "third_party_api",
                    "label": "Payment Gateway",
                    "community": 2,
                    "external": True,
                },
            ],
            "links": [
                {"source": "frontend_app", "target": "auth_svc", "relation": "authenticates"},
                {"source": "frontend_app", "target": "order_api", "relation": "places_order"},
                {"source": "order_api", "target": "postgres_db", "relation": "writes"},
                {"source": "order_api", "target": "kafka_stream", "relation": "publishes"},
                {"source": "order_api", "target": "third_party_api", "relation": "calls"},
            ],
        }

    def test_valid_json_ir_structure(self):
        """Verifies schema_version, diagram_type, components, connections, and meta."""
        ir = tdq_archify.graphify_to_archify(self.sample_graph)
        self.assertEqual(ir["schema_version"], 1)
        self.assertEqual(ir["diagram_type"], "architecture")
        self.assertIn("meta", ir)
        self.assertEqual(ir["meta"]["output"], "master.architecture.html")
        self.assertIsInstance(ir["components"], list)
        self.assertIsInstance(ir["connections"], list)
        self.assertEqual(len(ir["components"]), 7)
        self.assertEqual(len(ir["connections"]), 5)

    def test_sources_and_line_number_parsing(self):
        """Tests line range L10-L40 vs single line L50 parsing."""
        repo = {"url": "https://example.com/repo.git", "revision": "a" * 40, "link_mode": "local-only"}
        ir = tdq_archify.graphify_to_archify(self.sample_graph, repository=repo, evidence_kind="committed")
        auth = next(c for c in ir["components"] if c["id"] == "auth_svc")
        self.assertEqual(len(auth["sources"]), 1)
        self.assertEqual(auth["sources"][0]["path"], "src/auth.py")
        self.assertEqual(auth["sources"][0]["line"], 10)
        self.assertEqual(auth["sources"][0]["end_line"], 40)

        order = next(c for c in ir["components"] if c["id"] == "order_api")
        self.assertEqual(order["sources"][0]["line"], 50)
        self.assertEqual(order["sources"][0]["end_line"], 50)

    def test_type_heuristics_and_mappings(self):
        """Tests type categorization for frontend, cloud, messagebus, external."""
        ir = tdq_archify.graphify_to_archify(self.sample_graph)
        type_by_id = {c["id"]: c["type"] for c in ir["components"]}
        self.assertEqual(type_by_id["frontend_app"], "frontend")
        self.assertEqual(type_by_id["kafka_stream"], "messagebus")
        self.assertEqual(type_by_id["s3_storage"], "cloud")
        self.assertEqual(type_by_id["third_party_api"], "external")

    def test_focus_community_filter(self):
        """Filters nodes and links to only those belonging to focus_community."""
        ir_comm1 = tdq_archify.graphify_to_archify(self.sample_graph, focus_community=1)
        comp_ids = {c["id"] for c in ir_comm1["components"]}
        self.assertEqual(comp_ids, {"auth_svc", "order_api", "postgres_db"})
        # Only order_api -> postgres_db is within community 1
        self.assertEqual(len(ir_comm1["connections"]), 1)
        self.assertEqual(ir_comm1["connections"][0]["from"], "order_api")
        self.assertEqual(ir_comm1["connections"][0]["to"], "postgres_db")
        self.assertIn("Community 1", ir_comm1["meta"]["title"])

    def test_max_nodes_filter(self):
        """Limits output to top-degree nodes when total exceeds max_nodes."""
        ir = tdq_archify.graphify_to_archify(self.sample_graph, max_nodes=3)
        self.assertEqual(len(ir["components"]), 3)
        # order_api has degree 4 (order_api -> postgres, kafka, payment, and frontend -> order_api)
        comp_ids = {c["id"] for c in ir["components"]}
        self.assertIn("order_api", comp_ids)

    def test_graphify_from_file(self):
        """Verifies loading graph from JSON file on disk."""
        temp_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, temp_dir, True)
        file_path = Path(temp_dir) / "graph.json"
        file_path.write_text(json.dumps(self.sample_graph), encoding="utf-8")

        ir = tdq_archify.graphify_to_archify(file_path)
        self.assertEqual(len(ir["components"]), 7)

    def test_graphify_file_not_found(self):
        """Raises FileNotFoundError when graph file does not exist."""
        with self.assertRaises(FileNotFoundError):
            tdq_archify.graphify_to_archify("nonexistent_graph_file.json")


class TestOpenArtifact(unittest.TestCase):
    """Test suite for open_artifact browser launcher."""

    def setUp(self):
        temp_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, temp_dir, True)
        self.temp_html = Path(temp_dir) / "sample.html"
        self.temp_html.write_text("<html></html>", encoding="utf-8")

    def test_open_artifact_not_found(self):
        """Returns False when target artifact file does not exist."""
        ok = tdq_archify.open_artifact("missing_file.html")
        self.assertFalse(ok)

    def test_open_artifact_windows(self):
        """Verifies safe OS API invocation on Windows."""
        with (
            mock.patch("platform.system", return_value="Windows"),
            mock.patch("os.startfile", create=True) as mock_startfile,
        ):
            ok = tdq_archify.open_artifact(self.temp_html)
            self.assertTrue(ok)
            mock_startfile.assert_called_once()

    def test_open_artifact_darwin(self):
        """Verifies open command invocation on macOS (Darwin)."""
        with (
            mock.patch("platform.system", return_value="Darwin"),
            mock.patch("subprocess.run") as mock_run,
        ):
            mock_run.return_value = mock.MagicMock(returncode=0)
            ok = tdq_archify.open_artifact(self.temp_html)
            self.assertTrue(ok)
            mock_run.assert_called_once()
            args = mock_run.call_args[0][0]
            self.assertEqual(args[0], "open")

    def test_open_artifact_linux(self):
        """Verifies xdg-open command invocation on Linux."""
        with (
            mock.patch("platform.system", return_value="Linux"),
            mock.patch("subprocess.run") as mock_run,
        ):
            mock_run.return_value = mock.MagicMock(returncode=0)
            ok = tdq_archify.open_artifact(self.temp_html)
            self.assertTrue(ok)
            mock_run.assert_called_once()
            args = mock_run.call_args[0][0]
            self.assertEqual(args[0], "xdg-open")

    def test_open_artifact_subprocess_failure(self):
        """Returns False when subprocess raises an exception."""
        with (
            mock.patch("platform.system", return_value="Linux"),
            mock.patch("subprocess.run", side_effect=OSError("Exec failed")),
        ):
            ok = tdq_archify.open_artifact(self.temp_html)
            self.assertFalse(ok)

    def test_open_artifact_non_zero_exit_fails(self):
        """Returns False when browser command exits with non-zero code."""
        with (
            mock.patch("platform.system", return_value="Linux"),
            mock.patch("subprocess.run") as mock_run,
        ):
            mock_run.return_value = mock.MagicMock(returncode=1)
            ok = tdq_archify.open_artifact(self.temp_html)
            self.assertFalse(ok)


class TestCliCommands(unittest.TestCase):
    """Test suite for CLI sub-command execution."""

    def test_cli_check_success(self):
        """CLI 'check' exits with code 0 when ready is True."""
        mock_env = {"node_ok": True, "node_version": "v20.0.0", "ready": True}
        with (
            mock.patch("tdq_archify.check_environment", return_value=mock_env),
            mock.patch.object(sys, "argv", ["tdq_archify.py", "check"]),
        ):
            code = tdq_archify.main()
            self.assertEqual(code, 0)

    def test_cli_check_failure(self):
        """CLI 'check' exits with code 1 when ready is False."""
        mock_env = {"node_ok": False, "node_version": "", "ready": False}
        with (
            mock.patch("tdq_archify.check_environment", return_value=mock_env),
            mock.patch.object(sys, "argv", ["tdq_archify.py", "check"]),
        ):
            code = tdq_archify.main()
            self.assertEqual(code, 1)

    def test_cli_test_bridge(self):
        """CLI 'test-bridge' executes self-test and returns 0 on success."""
        with (
            mock.patch("tdq_archify.test_bridge", return_value=True),
            mock.patch.object(sys, "argv", ["tdq_archify.py", "test-bridge"]),
        ):
            code = tdq_archify.main()
            self.assertEqual(code, 0)

    def test_cli_test_bridge_failure(self):
        """CLI 'test-bridge' returns 1 when test_bridge raises an error."""
        with (
            mock.patch("tdq_archify.test_bridge", side_effect=AssertionError("Mismatch")),
            mock.patch.object(sys, "argv", ["tdq_archify.py", "test-bridge"]),
        ):
            code = tdq_archify.main()
            self.assertEqual(code, 1)

    def test_cli_render(self):
        """Reject a missing candidate before starting the engine."""
        with tempfile.TemporaryDirectory() as directory:
            candidate = Path(directory) / "missing.json"
            output = Path(directory) / "out.html"
            with (
                mock.patch("tdq_archify.run_finalize") as engine,
                mock.patch.object(sys, "argv", [
                    "tdq_archify.py", "render", "--type", "architecture",
                    "--candidate", str(candidate), "--out", str(output),
                ]),
            ):
                self.assertNotEqual(tdq_archify.main(), 0)
                engine.assert_not_called()
            self.assertFalse(output.exists())

    def test_cli_bridge_empty_graph_fails(self):
        """CLI 'bridge' with empty graph asserts non-zero exit code, error, and no output."""
        temp_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, temp_dir, True)
        graph_file = Path(temp_dir) / "empty_graph.json"
        graph_file.write_text(json.dumps({"nodes": [], "links": []}), encoding="utf-8")
        out_file = Path(temp_dir) / "out.json"

        with mock.patch.object(
            sys,
            "argv",
            [
                "tdq_archify.py",
                "bridge",
                "--graph",
                str(graph_file),
                "--out",
                str(out_file),
            ],
        ):
            code = tdq_archify.main()
            self.assertNotEqual(code, 0)
            self.assertFalse(out_file.is_file())

    def test_cli_bridge_valid_graph_success(self):
        """CLI 'bridge' with valid graph generates output and exits 0."""
        temp_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, temp_dir, True)
        graph_file = Path(temp_dir) / "valid_graph.json"
        valid_data = {"directed": True, "nodes": [{"id": "n1", "label": "Node 1"}], "links": []}
        graph_file.write_text(json.dumps(valid_data), encoding="utf-8")
        out_file = Path(temp_dir) / "out.json"

        with mock.patch.object(
            sys,
            "argv",
            [
                "tdq_archify.py",
                "bridge",
                "--graph",
                str(graph_file),
                "--out",
                str(out_file),
            ],
        ):
            code = tdq_archify.main()
            self.assertEqual(code, 0)
            self.assertTrue(out_file.is_file())


class TestUtilities(unittest.TestCase):
    """Test atomic_delivery, sync_master, and test_bridge built-in runner."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.temp_dir, True)

    def test_atomic_delivery_str_and_bytes(self):
        """atomic_delivery safely writes text and binary payloads."""
        file_txt = Path(self.temp_dir) / "nested" / "test.txt"
        tdq_archify.atomic_delivery(file_txt, "hello world")
        self.assertEqual(file_txt.read_text(encoding="utf-8"), "hello world")

        file_bin = Path(self.temp_dir) / "nested" / "test.bin"
        tdq_archify.atomic_delivery(file_bin, b"\x00\x01\x02")
        self.assertEqual(file_bin.read_bytes(), b"\x00\x01\x02")

    def test_run_test_bridge_builtin(self):
        """test_bridge self-test function returns True."""
        self.assertTrue(tdq_archify.test_bridge())

    def test_sync_master_with_mock_graph(self):
        """sync_master converts graph and outputs to target JSON path."""
        graph_path = Path(self.temp_dir) / "graph.json"
        out_path = Path(self.temp_dir) / "master.architecture.json"
        graph_path.write_text(json.dumps({"nodes": [{"id": "n1"}], "links": []}), encoding="utf-8")

        ok = tdq_archify.sync_master(graph_path=graph_path, out_path=out_path)
        self.assertTrue(ok)
        self.assertTrue(out_path.is_file())
        data = json.loads(out_path.read_text(encoding="utf-8"))
        self.assertEqual(data["schema_version"], 1)

    def test_sync_master_missing_graph(self):
        """sync_master gracefully skips and returns False if graph.json is absent."""
        missing = Path(self.temp_dir) / "not_there.json"
        ok = tdq_archify.sync_master(graph_path=missing)
        self.assertFalse(ok)


class TestServeAndSyncCliFlags(unittest.TestCase):
    """Test serve subcommand, sync-master --incremental/--full flags, and TDQ_LOG."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.temp_dir, True)

    def test_cli_serve_delegates_and_exits_zero_on_interrupt(self):
        """CLI serve parses <dir> --port 0 --open, prints URL JSON, and shuts down cleanly."""
        serve_dir = Path(self.temp_dir) / "bundle"
        serve_dir.mkdir(parents=True)
        (serve_dir / "index.html").write_text("<html>portal</html>", encoding="utf-8")
        mock_server = mock.MagicMock()

        with (
            mock.patch(
                "tdq_archify.serve_directory",
                return_value=(mock_server, "http://127.0.0.1:43210/"),
            ) as mock_serve,
            mock.patch("tdq_archify._wait_for_serve_exit", side_effect=KeyboardInterrupt),
            mock.patch("sys.stdout", new_callable=io.StringIO) as mock_out,
            mock.patch.object(
                sys,
                "argv",
                ["tdq_archify.py", "serve", str(serve_dir), "--port", "0", "--open"],
            ),
        ):
            code = tdq_archify.main()

        self.assertEqual(code, 0)
        payload = json.loads(mock_out.getvalue())
        self.assertEqual(payload["url"], "http://127.0.0.1:43210/")
        mock_serve.assert_called_once_with(
            serve_dir, host="127.0.0.1", port=0, open_browser=True
        )
        mock_server.shutdown.assert_called_once()
        mock_server.server_close.assert_called_once()

    def test_cli_serve_defaults_and_rejects_wildcard_host(self):
        """CLI serve uses defaults and exits non-zero when host=0.0.0.0."""
        serve_dir = Path(self.temp_dir) / "docs" / "architecture"
        serve_dir.mkdir(parents=True)
        mock_server = mock.MagicMock()

        with (
            mock.patch(
                "tdq_archify.serve_directory",
                return_value=(mock_server, "http://127.0.0.1:50001/"),
            ) as mock_serve,
            mock.patch("tdq_archify._wait_for_serve_exit", return_value=None),
            mock.patch.object(sys, "argv", ["tdq_archify.py", "serve"]),
        ):
            self.assertEqual(tdq_archify.main(), 0)
            self.assertEqual(mock_serve.call_args.kwargs["host"], "127.0.0.1")
            self.assertEqual(mock_serve.call_args.kwargs["port"], 0)
            self.assertFalse(mock_serve.call_args.kwargs["open_browser"])

        with (
            mock.patch("sys.stderr", new_callable=io.StringIO) as mock_err,
            mock.patch.object(
                sys,
                "argv",
                ["tdq_archify.py", "serve", str(serve_dir), "--host", "0.0.0.0"],
            ),
        ):
            code = tdq_archify.main()
        self.assertNotEqual(code, 0)
        self.assertIn("0.0.0.0", mock_err.getvalue())

    def test_cli_sync_master_incremental_and_full_flags(self):
        """CLI sync-master passes --incremental and --full (overriding incremental)."""
        with (
            mock.patch("tdq_archify.sync_master", return_value=True) as mock_sync,
            mock.patch.object(sys, "argv", ["tdq_archify.py", "sync-master", "--incremental"]),
        ):
            self.assertEqual(tdq_archify.main(), 0)
            self.assertTrue(mock_sync.call_args.kwargs["incremental"])
            self.assertFalse(mock_sync.call_args.kwargs["full"])

        with (
            mock.patch("tdq_archify.sync_master", return_value=True) as mock_sync,
            mock.patch.object(
                sys, "argv", ["tdq_archify.py", "sync-master", "--incremental", "--full"]
            ),
        ):
            self.assertEqual(tdq_archify.main(), 0)
            self.assertTrue(mock_sync.call_args.kwargs["full"])

    def test_tdq_archify_log_honors_tdq_log_env(self):
        """_log emits ISO-timestamped stderr by default and mutes when TDQ_LOG=0."""
        with (
            mock.patch.dict(os.environ, {"TDQ_LOG": "1"}),
            mock.patch("sys.stderr", new_callable=io.StringIO) as buf,
        ):
            tdq_archify._log("sync test event")
            self.assertIn("tdq_archify: sync test event", buf.getvalue())

        with (
            mock.patch.dict(os.environ, {"TDQ_LOG": "0"}),
            mock.patch("sys.stderr", new_callable=io.StringIO) as buf,
        ):
            tdq_archify._log("muted event")
            self.assertEqual(buf.getvalue(), "")


class TestPlannedManifestScopingCapsAndScaffold(unittest.TestCase):
    """Tests for P0-4 planned manifest scoping, reason capping/parity, and P1-1 scaffold."""

    def setUp(self):
        self._env_patcher = mock.patch.dict(os.environ, {"TDQ_RUST_CLI": "0"})
        self._env_patcher.start()
        self.addCleanup(self._env_patcher.stop)
        self.temp_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.temp_dir, True)
        self.repo = Path(self.temp_dir)
        (self.repo / "src").mkdir(parents=True)
        (self.repo / "src" / "cited.py").write_text("def cited():\n    return 1\n", encoding="utf-8")
        (self.repo / "src" / "unrelated.py").write_text("def other():\n    return 2\n", encoding="utf-8")
        (self.repo / "docs" / "tdq" / "spec").mkdir(parents=True)
        (self.repo / "docs" / "tdq" / "artifacts" / "2026-12-08-demo").mkdir(parents=True)

    def test_render_planned_scopes_manifest_to_candidate_and_cited_sources(self):
        spec = self.repo / "docs" / "tdq" / "spec" / "demo.md"
        spec.write_text("# SPEC — Demo\n\nBody\n", encoding="utf-8")
        cand_path = self.repo / "docs" / "tdq" / "artifacts" / "2026-12-08-demo" / "preview-drilldown.json"
        out_html = self.repo / "docs" / "tdq" / "spec" / "demo-preview.html"
        cand = {
            "schema_profile": "ba-preview",
            "title": "Demo Preview",
            "evidence_kind": "planned",
            "root_flows": ["flow-root"],
            "nodes": {
                "flow-root": {
                    "node_id": "flow-root",
                    "title": "Root Overview",
                    "depth": 1,
                    "node_kind": "flow_root",
                    "tech_stack": ["Python 3"],
                    "natural_explanation": {
                        "summary": "Planned overview coordinating cited module flow.",
                        "what_goes_where": "Tracks cited module and ignores unrelated code.",
                        "why_it_exists": "Avoids hashing entire repository on planned drafts.",
                        "edge_cases": [],
                    },
                    "io_contract": {"inputs": ["spec"], "outputs": ["preview"], "side_effects": []},
                    "sources": [
                        {"path": "src/cited.py", "line": 1, "end_line": 2},
                        {"path": "src/future_missing.py", "line": 1, "end_line": 1},
                    ],
                }
            },
        }
        cand_path.write_text(json.dumps(cand), encoding="utf-8")

        with mock.patch.object(
            sys,
            "argv",
            [
                "tdq_archify.py",
                "render",
                "--type",
                "drilldown",
                "--candidate",
                str(cand_path),
                "--out",
                str(out_html),
                "--document",
                str(spec),
                "--repo-root",
                str(self.repo),
                "--evidence-kind",
                "planned",
            ],
        ):
            self.assertEqual(tdq_archify.main(), 0)

        manifest = json.loads(out_html.with_suffix(".manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(
            manifest["source_paths"],
            ["docs/tdq/artifacts/2026-12-08-demo/preview-drilldown.json", "src/cited.py"],
        )
        self.assertNotIn("src/unrelated.py", manifest["source_files"])
        self.assertNotIn("src/future_missing.py", manifest["source_files"])

        # Editing unrelated file keeps planned manifest current; editing cited file turns stale.
        (self.repo / "src" / "unrelated.py").write_text("def other():\n    return 99\n", encoding="utf-8")
        with mock.patch.object(
            sys,
            "argv",
            [
                "tdq_archify.py",
                "verify",
                "--document",
                str(spec),
                "--manifest",
                str(out_html.with_suffix(".manifest.json")),
                "--project",
                str(self.repo),
            ],
        ):
            self.assertEqual(tdq_archify.main(), 0)

        (self.repo / "src" / "cited.py").write_text("def cited():\n    return 42\n", encoding="utf-8")
        with mock.patch.object(
            sys,
            "argv",
            [
                "tdq_archify.py",
                "verify",
                "--document",
                str(spec),
                "--manifest",
                str(out_html.with_suffix(".manifest.json")),
                "--project",
                str(self.repo),
            ],
        ):
            self.assertEqual(tdq_archify.main(), 1)

    def test_status_and_verify_cap_reasons_at_20_and_support_json_manifest_full(self):
        doc = self.repo / "docs" / "tdq" / "spec" / "cap.md"
        doc.write_text("# Spec\n", encoding="utf-8")
        cand = self.repo / "cand.json"
        cand.write_text("{}", encoding="utf-8")
        art = self.repo / "docs" / "architecture" / "index.html"
        art.parent.mkdir(parents=True, exist_ok=True)
        art.write_text("<html>ok</html>", encoding="utf-8")
        man = art.parent / "manifest.json"
        for i in range(25):
            (self.repo / "src" / f"f_{i:02d}.py").write_text(f"X = {i}\n", encoding="utf-8")
        manifest_data = tdq_archify.build_manifest(self.repo, doc, cand, art, {}, evidence_kind="working-tree")
        man.write_text(json.dumps(manifest_data), encoding="utf-8")
        tdq_archify.bind_document(doc, man)
        for i in range(25):
            (self.repo / "src" / f"f_{i:02d}.py").write_text(f"X = {i + 100}\n", encoding="utf-8")

        for sub_argv in (
            ["status", "--project", str(self.repo), "--manifest", str(man), "--json"],
            ["verify", "--document", str(doc), "--manifest", str(man), "--project", str(self.repo), "--json"],
        ):
            buf = io.StringIO()
            with mock.patch("sys.stdout", buf), mock.patch.object(sys, "argv", ["tdq_archify.py", *sub_argv]):
                rc = tdq_archify.main()
            self.assertEqual(rc, 1)
            parsed = json.loads(buf.getvalue())
            self.assertEqual(len(parsed["reasons"]), 20)
            self.assertTrue(parsed["reasons_truncated"])
            self.assertGreaterEqual(parsed["total_reasons"], 25)

            full_buf = io.StringIO()
            with mock.patch("sys.stdout", full_buf), mock.patch.object(sys, "argv", ["tdq_archify.py", *sub_argv, "--full"]):
                rc_full = tdq_archify.main()
            self.assertEqual(rc_full, 1)
            parsed_full = json.loads(full_buf.getvalue())
            self.assertGreaterEqual(len(parsed_full["reasons"]), 25)
            self.assertNotIn("reasons_truncated", parsed_full)

    def test_scaffold_from_spec_generates_deterministic_l1_l2_renderable_preview(self):
        spec = self.repo / "docs" / "tdq" / "spec" / "2026-12-08-2200-sample.md"
        spec.write_text(
            "\n".join([
                "# SPEC — Sample Feature",
                "",
                "> **Plain summary:** Coordinates core parser and storage gate boundaries before rollout.",
                "",
                "## 2b. Module boundaries",
                "| Module | Files | Dependencies | Deliverables |",
                "|---|---|---|---|",
                "| `parser-core` | `src/{cited,unrelated}.py` | none | 1 |",
                "| `gate-store` | `src/cited.py` | `parser-core` | 2 |",
                "",
                "## 3c. Core Contracts",
                "- `parse_item(raw: str) -> dict`",
            ]) + "\n",
            encoding="utf-8",
        )
        out_json = self.repo / "docs" / "tdq" / "artifacts" / "2026-12-08-2200-sample" / "preview-drilldown.json"
        out_html = self.repo / "docs" / "tdq" / "spec" / "2026-12-08-2200-sample-preview.html"
        buf = io.StringIO()
        err_buf = io.StringIO()
        with (
            mock.patch.dict(os.environ, {"TDQ_LOG": "0"}),
            mock.patch("sys.stdout", buf),
            mock.patch("sys.stderr", err_buf),
            mock.patch.object(
                sys,
                "argv",
                ["tdq_archify.py", "scaffold", "--from-spec", str(spec), "--out", str(out_json), "--request", "2026-12-08-2200-sample"],
            ),
        ):
            self.assertEqual(tdq_archify.main(), 0)
        self.assertEqual(err_buf.getvalue(), "")
        summary = json.loads(buf.getvalue())
        self.assertTrue(summary["ok"])
        self.assertEqual(summary["nodes"], 3)

        cand1 = json.loads(out_json.read_text(encoding="utf-8"))
        cand2 = tdq_archify.scaffold_from_spec(spec, request="2026-12-08-2200-sample")
        self.assertEqual(list(cand1["nodes"].keys()), list(cand2["nodes"].keys()))
        self.assertEqual(cand1["schema_profile"], "ba-preview")
        self.assertEqual(cand1["max_depth"], 2)

        with mock.patch.object(
            sys,
            "argv",
            [
                "tdq_archify.py", "render", "--type", "drilldown",
                "--candidate", str(out_json), "--out", str(out_html),
                "--document", str(spec), "--repo-root", str(self.repo),
                "--evidence-kind", "planned",
            ],
        ):
            self.assertEqual(tdq_archify.main(), 0)
        with mock.patch.object(
            sys,
            "argv",
            [
                "tdq_archify.py", "verify",
                "--document", str(spec),
                "--manifest", str(out_html.with_suffix(".manifest.json")),
                "--project", str(self.repo),
            ],
        ):
            self.assertEqual(tdq_archify.main(), 0)

        # Missing spec exits 1 cleanly.
        with mock.patch("sys.stderr", new_callable=io.StringIO), mock.patch.object(
            sys,
            "argv",
            ["tdq_archify.py", "scaffold", "--from-spec", str(self.repo / "missing.md"), "--out", str(out_json)],
        ):
            self.assertEqual(tdq_archify.main(), 1)

        # Specs with >5 modules compact cleanly to <=6 L1-L2 nodes; minimal spec without §2b passes.
        many_spec = self.repo / "docs" / "tdq" / "spec" / "many.md"
        rows = [f"| `mod-{i}` | `src/cited.py` | none | {i} |" for i in range(1, 8)]
        many_spec.write_text(
            "\n".join(["# SPEC — Many", "## 2b. Module boundaries", "| M | F | D | O |", "|---|---|---|---|", *rows]) + "\n",
            encoding="utf-8",
        )
        many_cand = tdq_archify.scaffold_from_spec(many_spec)
        self.assertEqual(len(many_cand["nodes"]), 6)

        min_spec = self.repo / "docs" / "tdq" / "spec" / "minimal.md"
        min_spec.write_text("# SPEC — Minimal\n\nJust prose.\n", encoding="utf-8")
        min_cand = tdq_archify.scaffold_from_spec(min_spec)
        self.assertEqual(len(min_cand["nodes"]), 1)


if __name__ == "__main__":
    unittest.main()

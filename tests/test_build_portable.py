"""Test cho scripts/build_portable.py.

2026-09-21: bản này bỏ chín lớp test cùng lúc với hai hàm chúng kiểm — `sinh_ban_claude` và
`sinh_ban_codex`. Hai bundle đó không còn tồn tại: Claude Code đọc repo qua
`.claude-plugin/marketplace.json`, Codex đọc qua `.agents/plugins/marketplace.json`, cả hai trỏ
thẳng vào `skills/` dùng chung thay vì một bản sao được dựng ra. Phần còn lại của file này vẫn
áp dụng: đổi biến plugin, copy lọc, manifest, và bản agy — thứ duy nhất còn sinh ra file thật.
"""
import ast
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import helper  # noqa: F401  — nạp sys.path cho scripts/
import pytest

# isort: split
import build_portable
import tdq_checkportable  # chủ của phép kiểm dấu ~

pytestmark = pytest.mark.smoke

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "build_portable.py")
# Committed O1-O6 runtime additions from the approved 2026-10-27 request.
PHASE1_RUNTIME_MODULES = {
    "tdq_transcript", "tdq_test_result", "tdq_readiness", "tdq_runtime_bench",
    "tdq_test_manifest", "tdq_test_process", "tdq_test_receipt", "tdq_transcript_cache",
}
# Current O4 and eval suite modules are required in live packaging, but may not yet exist in Git HEAD.
APPROVED_RUNTIME_MODULES = PHASE1_RUNTIME_MODULES | {
    "tdq_test_report", "tdq_eval_contract", "tdq_eval_hosts", "tdq_skill_eval",
    "rtk_integration", "tdq_mcp_shrink", "tdq_ccr", "caveman_config",
    "tdq_plan_scaffold", "tdq_config", "tdq_meta_gate",
    # Approved 2026-11-22-1521-trien-khai-setup-fully-agy state & 6-layer verifier
    "tdq_setup_state", "tdq_simulate_verify",
    # Approved 2026-11-24-1308-implement-archify-drilldown-registry AST registry & portal
    "archify_registry", "archify_portal",
    # Approved 2026-11-25-1834-p0-runtime-safety-rust-parity P0 lease & MCP policy
    "tdq_lease", "mcp_policy",
    # Approved 2026-11-26-0210-p1-domain-packs-bm25 domain packs & BM25 skill router
    "skill_router", "tdq_domains",
    # Approved 2026-11-26-2321-p2-paperclip-cli-bridge one-way Paperclip CLI bridge
    "tdq_paperclip_bridge",
    # Approved 2026-11-28-1257-toi-uu-rust-va-he-thong-tdq Rust CLI shim
    "tdq_rust_cli",
}
APPROVED_RELEASE_DOCS = {
    "skills/tdq-build/references/skill-eval.md",
    # Shipped in v0.87.0 (9827127), before the v0.88.0 quick-lane budget increase.
    "skills/tdq-conventions/references/ultracode.md",
    # Approved 2026-11-17-0325-tich-hop-rtk-antigravity collapsed PreToolUse gate.
    "hooks/scripts/command_gate.py",
    # Approved 2026-11-20-0015-trien-khai-plan-v2-planner-spec Plan V2+ tier-1 references.
    "skills/tdq-plan/references/planner-rules.md",
    "skills/tdq-plan/references/plan-examples.md",
    "skills/tdq-build/references/qc-vong-fix.md",
    # Approved 2026-11-20-1230-trien-khai-4-de-xuat-agent
    "tdq-config.json",
    "agents/tdq-explorer.md",
    "agents/tdq-debugger.md",
    "hooks/scripts/subagent_stop.py",
    # Approved 2026-11-21-0217-trien-khai-investigate-v2
    "skills/tdq-conventions/references/investigate-mode.md",
    # Approved 2026-11-21-1536-nang-cap-qc-tester-e2e Wave 3 E2E scenario template
    "skills/tdq-browser-test/references/scenario-template.md",
    # Approved 2026-11-22-1521-trien-khai-setup-fully-agy Gate-0 & Zero-to-Full deliverables
    "scripts/bootstrap.ps1",
    "scripts/bootstrap.sh",
    "scripts/tdq_setup_probe.mjs",
    "skills/tdq-setup/references/zero-to-full-agy.md",
    # Approved 2026-11-25-1834-p0-runtime-safety-rust-parity default MCP policy
    "scripts/defaults/mcp-policy.default.json",
    # Approved 2026-11-26-0210-p1-domain-packs-bm25 default domain packs
    "scripts/defaults/domains/code-build.json",
    "scripts/defaults/domains/research-rca.json",
    "scripts/defaults/domains/pm-ba-content.json",
    "scripts/defaults/domains/ops-checklist.json",
    # Approved 2026-11-26-2321-p2-paperclip-cli-bridge default bridge config
    "scripts/defaults/paperclip-bridge.default.json",
    # Approved 2026-11-28-0256-tich-hop-paperclip-gio-12 expanded default domain packs
    "scripts/defaults/domains/security.json",
    "scripts/defaults/domains/devops.json",
    "scripts/defaults/domains/designer.json",
    "scripts/defaults/domains/cto.json",
    # Approved 2026-11-28-1257-toi-uu-rust-va-he-thong-tdq Claude Rust hook launcher & prebuilt bin/
    "scripts/tdq_claude_hook_launcher.mjs",
    "bin/tdq-dispatch.exe",
    "bin/tdq-dispatch-linux-x86_64",
    "bin/tdq-dispatch-darwin-arm64",
    "bin/tdq-dispatch-darwin-x64",
}


def _imports_report(source):
    """Recognize only the named report dependency in a committed source blob."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            if any(name.name.split(".")[0] == "tdq_test_report" for name in node.names):
                return True
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module.split(".")[0] == "tdq_test_report":
                return True
    return False


def chay(*args, env=None):
    """Gọi build_portable.py như tiến trình con — kiểm cả CLI lẫn log ra stderr."""
    proc = subprocess.run(
        [sys.executable, SCRIPT, *args],
        capture_output=True, encoding="utf-8", text=True, timeout=120,
        env=dict(os.environ, **(env or {})),
    )
    return proc.returncode, proc.stdout, proc.stderr


class TempDest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dest = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()


class TestCLI(TempDest):
    def test_help_co_du_ba_co(self):
        ma, out, _ = chay("--help")
        self.assertEqual(ma, 0)
        for co in ("--dest", "--sinh-agy", "--sinh-hook-claude", "--sinh-main"):
            self.assertIn(co, out)
        # 2026-09-21: `--only` từng được nhận rồi lờ đi — cờ không làm gì còn tệ hơn không có cờ.
        self.assertNotIn("--only", out)
        self.assertNotIn("two portable bundles", out)

    def test_khong_co_hanh_dong_thi_thoat_2_va_khong_ghi_gi(self):
        """Không cờ nào từng mặc định dựng `antigravity_portable/` NGAY TRONG repo — tức mọc lại
        đúng bundle vừa xoá. Giờ phải chọn hành động rõ ràng."""
        truoc = sorted(os.listdir(ROOT))
        ma, _, err = chay()
        self.assertEqual(ma, 2)
        self.assertIn("--sinh-agy", err)
        self.assertEqual(sorted(os.listdir(ROOT)), truoc)

    def test_dest_la_chinh_repo_bi_tu_choi(self):
        ma, _, err = chay("--dest", ROOT)
        self.assertEqual(ma, 2)
        self.assertFalse(os.path.exists(os.path.join(ROOT, "antigravity_portable")))
        self.assertIn("repo", err)

    def test_log_tat_duoc_bang_bien_moi_truong(self):
        _, _, bat = chay("--dest", self.dest)
        self.assertTrue(bat.strip(), "log mặc định phải BẬT, ghi ra stderr")
        with tempfile.TemporaryDirectory() as d2:
            _, _, tat = chay("--dest", d2, env={"TDQ_LOG": "0"})
        self.assertEqual(tat.strip(), "", "TDQ_LOG=0 phải im hoàn toàn")


class TestManifest(TempDest):
    def test_manifest_du_5_khoi(self):
        os.makedirs(os.path.join(self.dest, "sub"), exist_ok=True)
        with open(os.path.join(self.dest, "sub", "a.txt"), "w", encoding="utf-8") as f:
            f.write("xin chao")
        man = build_portable.sinh_manifest(self.dest)
        for khoi in ("files", "version", "python_min", "external_commands", "mcp_servers"):
            self.assertIn(khoi, man, f"manifest thiếu khối {khoi}")
        self.assertIn("sub/a.txt", man["files"], "đường dẫn trong manifest phải dùng dấu /")

    def test_sha256_khop_file_that(self):
        noi_dung = "nội dung kiểm tra"
        with open(os.path.join(self.dest, "b.txt"), "w", encoding="utf-8") as f:
            f.write(noi_dung)
        man = build_portable.sinh_manifest(self.dest)
        cho_doi = hashlib.sha256(noi_dung.encode("utf-8")).hexdigest()
        self.assertEqual(man["files"]["b.txt"], cho_doi)

    def test_manifest_khong_tu_liet_ke_chinh_no(self):
        with open(os.path.join(self.dest, "manifest.json"), "w", encoding="utf-8") as f:
            json.dump({}, f)
        man = build_portable.sinh_manifest(self.dest)
        self.assertNotIn("manifest.json", man["files"],
                         "manifest tự liệt kê chính nó thì sha256 không bao giờ khớp")


class TestDoiBien(unittest.TestCase):
    def test_doi_bien_dem_dung_so_lan(self):
        goc = 'a ${CLAUDE_PLUGIN_ROOT}/x và $CLAUDE_PLUGIN_ROOT/y'
        moi, so_lan = build_portable.doi_bien_plugin_root(goc)
        self.assertEqual(so_lan, 2, "phải đếm cả dạng ngoặc nhọn lẫn dạng trần")
        self.assertNotIn("CLAUDE_PLUGIN_ROOT", moi)
        self.assertEqual(moi.count("${CLAUDE_PROJECT_DIR}"), 2)

    def test_khong_co_bien_thi_khong_doi_gi(self):
        moi, so_lan = build_portable.doi_bien_plugin_root("khong co gi")
        self.assertEqual(so_lan, 0)
        self.assertEqual(moi, "khong co gi")


class TestCopyLoc(TempDest):
    def _dung_nguon_gia(self):
        """Dựng cây nguồn giả có sẵn đúng loại rác cần bị loại."""
        nguon = os.path.join(self.dest, "nguon")
        for duong in ("skills/tdq-x", "docs/tdq", ".git", "graphify-out", "__pycache__"):
            os.makedirs(os.path.join(nguon, duong), exist_ok=True)
        ghi = {
            "skills/tdq-x/SKILL.md": "noi dung skill",
            "docs/tdq/state.json": "{}",
            ".git/config": "x",
            "graphify-out/g.json": "{}",
            "__pycache__/a.pyc": "x",
        }
        for duong, noi in ghi.items():
            with open(os.path.join(nguon, duong), "w", encoding="utf-8") as f:
                f.write(noi)
        return nguon

    def test_copy_khong_mang_rac(self):
        nguon = self._dung_nguon_gia()
        dich = os.path.join(self.dest, "dich")
        build_portable.copy_loc(nguon, dich)
        self.assertTrue(os.path.exists(os.path.join(dich, "skills/tdq-x/SKILL.md")))
        for rac in ("docs/tdq/state.json", ".git/config", "graphify-out/g.json",
                    "__pycache__/a.pyc"):
            self.assertFalse(os.path.exists(os.path.join(dich, rac)),
                             f"bản sinh không được mang theo {rac}")

    def test_bo_do_khong_di_theo_ban_sinh(self):
        """`tdq_eval.py` là bộ đo của repo nguồn, không phải phần workflow đem đi.

        Nó cố ý ĐẶT biến `CLAUDE_PLUGIN_ROOT` cho tiến trình con của phiên đo, nên copy kèm
        rewrite sẽ đổi đúng cái hằng số nó cần giữ — y hệt lý do `build_portable.py` bị loại.
        """
        nguon = os.path.join(self.dest, "n3", "scripts")
        os.makedirs(nguon, exist_ok=True)
        for ten in ("tdq_eval.py", "tdq_state.py"):
            with open(os.path.join(nguon, ten), "w", encoding="utf-8") as f:
                f.write("x = 1\n")
        dich = os.path.join(self.dest, "d3")
        build_portable.copy_loc(os.path.join(self.dest, "n3"), dich)
        self.assertTrue(os.path.exists(os.path.join(dich, "scripts", "tdq_state.py")))
        self.assertFalse(os.path.exists(os.path.join(dich, "scripts", "tdq_eval.py")),
                         "bộ đo không được lọt vào bản portable")

    def test_giu_quyen_thuc_thi(self):
        nguon = os.path.join(self.dest, "n2")
        os.makedirs(nguon, exist_ok=True)
        kich_ban = os.path.join(nguon, "run.sh")
        with open(kich_ban, "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\n")
        os.chmod(kich_ban, 0o755)
        dich = os.path.join(self.dest, "d2")
        build_portable.copy_loc(nguon, dich)
        self.assertTrue(os.access(os.path.join(dich, "run.sh"), os.X_OK))


class TestBanAntigravity(TempDest):
    """Bản antigravity: user-level/global cho agy, đối xứng `TestCodexNativeLayers`.

    Khác codex (project-level, cwd = gốc project): agy cài ở path CỐ ĐỊNH dưới $HOME, nên
    mọi `command`/tham chiếu path trong bundle phải là absolute path cố định (`GOC_AGY`),
    không phải relative "." như codex.
    """

    def setUp(self):
        super().setUp()
        self.goc = build_portable.sinh_ban_antigravity(ROOT, self.dest)

    def test_du_skill_theo_dung_thu_tu_va_frontmatter_hop_le(self):
        for ten in build_portable.THU_TU_SKILL:
            duong = os.path.join(self.goc, "skills", ten, "SKILL.md")
            self.assertTrue(os.path.isfile(duong), f"thiếu {ten}/SKILL.md")
            # Đọc tại chỗ thay vì gọi `doc_frontmatter`: helper đó sinh ra để phục vụ
            # adapter của bundle codex, mà bundle đó đã bỏ. Một helper chỉ còn test gọi là
            # code chết đội lốt code sống.
            noi_dung = build_portable._doc_text(duong)
            khoi = noi_dung.split("---", 2)
            self.assertEqual(len(khoi), 3, f"{ten}/SKILL.md thiếu khối frontmatter")
            for khoa in ("name:", "description:"):
                self.assertIn(khoa, khoi[1], f"{ten}/SKILL.md thiếu frontmatter {khoa}")

    def test_skill_giu_duoc_references_di_kem(self):
        duong = os.path.join(self.goc, "skills", "tdq-conventions", "references")
        self.assertTrue(os.path.isdir(duong))
        self.assertTrue(os.listdir(duong))

    def test_khong_con_bien_plugin_hay_duong_dan_tuong_doi_tran(self):
        tien_to = build_portable.GOC_AGY + "/"
        for thu_muc, thu_muc_con, files in os.walk(os.path.join(self.goc, "skills")):
            thu_muc_con[:] = [d for d in thu_muc_con if d != "__pycache__"]
            for ten in files:
                if not ten.endswith(".md"):
                    continue
                duong = os.path.join(thu_muc, ten)
                noi = build_portable._doc_text(duong) or ""
                self.assertNotIn("CLAUDE_PLUGIN_ROOT", noi, f"còn biến plugin ở {duong}")
                for tu in ("scripts/", "hooks/"):
                    for m in re.finditer(re.escape(tu), noi):
                        truoc = noi[max(0, m.start() - len(tien_to)):m.start()]
                        self.assertEqual(truoc, tien_to,
                                         f"{duong}: '{tu}' trần chưa được thay absolute path")

    def test_moi_hook_khai_trong_hooks_json_deu_co_file_that(self):
        """Bản dựng từng khai một hook mà không chép file của nó — PreToolUse chạy vào hư vô.

        Nên phép kiểm này đọc đúng `hooks.json` ĐÃ SINH RA, lấy tên file từ đó, chứ không chép
        tay một danh sách thứ ba để rồi lệch tiếp.
        """
        with open(os.path.join(self.goc, "hooks.json"), encoding="utf-8") as f:
            du_lieu = json.load(f)
        ten_file = set()
        for muc in du_lieu["hooks"].values():
            for matcher in muc:
                for hook in matcher.get("hooks", [matcher]):
                    ten_file.add(os.path.basename(hook["command"].split()[-1].strip("\"")))
        self.assertTrue(ten_file, "hooks.json không khai hook nào")
        for ten in sorted(ten_file):
            duong = os.path.join(self.goc, "hooks", "scripts", ten)
            self.assertTrue(os.path.isfile(duong), f"hooks.json khai {ten} mà bản dựng không chép")
            self.assertTrue(os.access(duong, os.X_OK), f"{ten} phải có quyền thực thi")

    def test_phu_thuoc_chung_cua_hook_cung_duoc_chep(self):
        """`read_gate.py` import `_common.py`; thiếu nó thì hook có mặt vẫn chết lúc nạp."""
        duong = os.path.join(self.goc, "hooks", "scripts", "_common.py")
        self.assertTrue(os.path.isfile(duong), "bản agy thiếu hooks/scripts/_common.py")

    def test_hooks_json_dung_2_event_va_command_tro_path_co_dinh(self):
        duong = os.path.join(self.goc, "hooks.json")
        with open(duong, encoding="utf-8") as f:
            du_lieu = json.load(f)
        self.assertNotIn("description", du_lieu, "top-level string description breaks agy JSONHookSpec")
        su_kien = du_lieu["hooks"]
        self.assertEqual(sorted(su_kien), ["PreToolUse", "Stop"])
        for nhom_list in su_kien.values():
            for nhom in nhom_list:
                for hook in nhom.get("hooks", [nhom]):
                    lenh = hook["command"]
                    self.assertNotIn("${", lenh, "command không được còn biến chưa thay")
                    self.assertFalse(tdq_checkportable.con_dau_nga_chua_bung(lenh),
                                     "dấu ~ chưa bung → shell không bung trong nháy → exit 127")
                    self.assertIn(build_portable.goc_agy_tuyet_doi(), lenh,
                                  "command phải là absolute path đã bung dưới gốc plugin")

    def test_khong_ship_settings_json(self):
        """Bundle KHÔNG được mang `settings.json`: file thật của agy giữ model/colorScheme/
        trustedWorkspaces và không có mục permissions — copy đè là xoá cấu hình người dùng mà
        không thêm được hàng rào nào. Hook mới là hàng rào."""
        self.assertFalse(os.path.exists(os.path.join(self.goc, "config", "settings.json")))
        self.assertFalse(os.path.exists(os.path.join(self.goc, "settings.json")))

    def test_plugin_json_dung_khuon_agy(self):
        """`plugin.json` ở GỐC là thứ duy nhất khiến agy 1.1.11 coi thư mục này là plugin."""
        duong = os.path.join(self.goc, "plugin.json")
        with open(duong, encoding="utf-8") as f:
            du_lieu = json.load(f)
        self.assertEqual(du_lieu["name"], build_portable.TEN_PLUGIN_AGY)
        self.assertTrue(du_lieu["description"])

    def test_mcp_config_du_2_server_va_khong_lo_khoa(self):
        duong = os.path.join(self.goc, "mcp_config.json")
        with open(duong, encoding="utf-8") as f:
            du_lieu = json.load(f)
        self.assertEqual(sorted(du_lieu["mcpServers"]), sorted(build_portable.MCP_SERVERS))
        noi_dung = build_portable._doc_text(duong)
        for ten_bien, gia_tri in os.environ.items():
            if any(d in ten_bien for d in ("KEY", "TOKEN", "SECRET")) and len(gia_tri) > 8:
                self.assertNotIn(gia_tri, noi_dung, f"mcp_config.json lộ giá trị của {ten_bien}")

    def test_readme_du_3_cum_bat_buoc(self):
        noi_dung = build_portable._doc_text(os.path.join(self.goc, "README.md"))
        for cum in ("/skills", "/mcp", "agy plugin list"):
            self.assertIn(cum, noi_dung, f"README thiếu cụm bắt buộc {cum}")

    def test_manifest_liet_ke_du_file_moi(self):
        with open(os.path.join(self.goc, "manifest.json"), encoding="utf-8") as f:
            files = json.load(f)["files"]
        for duong in ("plugin.json", "hooks.json", "mcp_config.json",
                      "skills/tdq-intake/SKILL.md", "hooks/scripts/agy_pretooluse_gate.py",
                      "hooks/scripts/agy_stop_gate.py", "scripts/tdq_state.py"):
            self.assertIn(duong, files, f"manifest thiếu {duong}")
        for module in APPROVED_RUNTIME_MODULES:
            self.assertIn(f"scripts/{module}.py", files,
                          "Approved runtime modules must be packaged")

    @unittest.skipUnless(helper.co_lenh("graphify"), "chưa cài graphify — check báo MISSING, thoát 1")
    def test_checkportable_xac_nhan_ban_sach(self):
        proc = subprocess.run(
            [sys.executable, os.path.join(self.goc, "scripts", "tdq_checkportable.py"),
             "check", "--root", self.goc],
            capture_output=True, encoding="utf-8", text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


class TestTachPatch(unittest.TestCase):
    """Rút đường dẫn ra khỏi thân patch của `apply_patch` — hàm thuần, kiểm riêng.

    Nạp thẳng từ file NGUỒN `hooks/scripts/codex_edit_gate.py`: trước đây hàm này có hai
    bản (một bản sống trong chuỗi sinh bundle, một bản chép lại trong `build_portable.py`
    chỉ để test bám vào) và hai bản đó có thể lệch nhau mà không ai biết.
    """

    @classmethod
    def setUpClass(cls):
        import importlib.util
        duong = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             "hooks", "scripts", "codex_edit_gate.py")
        spec = importlib.util.spec_from_file_location("codex_edit_gate_thuan", duong)
        mo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mo)
        cls.tach = staticmethod(mo.tach_duong_dan_patch)

    def test_ba_dang_lenh_patch(self):
        tach = self.tach
        self.assertEqual(tach("*** Update File: a/b.py\n"), "a/b.py")
        self.assertEqual(tach("*** Add File: c.md\n@@\n+x\n"), "c.md")
        self.assertEqual(tach("*** Delete File: d.txt\n"), "d.txt")

    def test_khong_co_gi_thi_tra_chuoi_rong(self):
        tach = self.tach
        self.assertEqual(tach("khong phai patch"), "")
        self.assertEqual(tach(""), "")

    def test_lay_file_dau_tien_khi_patch_nhieu_file(self):
        than = "*** Begin Patch\n*** Update File: mot.py\n*** Update File: hai.py\n"
        self.assertEqual(self.tach(than), "mot.py")


class TestAdapterLaFileThat(unittest.TestCase):
    """Adapter Codex là FILE nguồn, không còn là chuỗi nằm trong hàm sinh bundle.

    Vì sao khoá: một hook viết dưới dạng chuỗi thì không test được, không lint được,
    không có diff đọc nổi — và mỗi lần sửa phải nhớ escape tay. T6.2 sắp thêm cả nhánh
    `Bash` vào đây, nên nó phải là file thật trước đã.
    """

    GOC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    NGUON = os.path.join(GOC, "hooks", "scripts", "codex_edit_gate.py")

    def test_file_nguon_ton_tai_va_chay_duoc(self):
        self.assertTrue(os.path.isfile(self.NGUON), "thiếu hooks/scripts/codex_edit_gate.py")
        self.assertTrue(os.access(self.NGUON, os.X_OK), "file adapter phải có cờ chạy")

    def test_khong_con_chuoi_adapter_trong_build_portable(self):
        with open(os.path.join(self.GOC, "scripts", "build_portable.py"),
                  encoding="utf-8") as f:
            nguon = f.read()
        self.assertFalse("ADAPTER_CODEX" in nguon,
                         "adapter vẫn còn dạng chuỗi trong build_portable.py")

    def test_build_portable_doc_file_chu_khong_import(self):
        """Import một file hook nghĩa là nạp — và nạp nhầm là chạy. Chỉ được đọc."""
        import ast
        with open(os.path.join(self.GOC, "scripts", "build_portable.py"),
                  encoding="utf-8") as f:
            cay = ast.parse(f.read())
        for nut in ast.walk(cay):
            if isinstance(nut, ast.Import):
                ten = [a.name for a in nut.names]
            elif isinstance(nut, ast.ImportFrom):
                ten = [nut.module or ""]
            else:
                continue
            for t in ten:
                self.assertNotIn("codex_edit_gate", t,
                                 "build_portable.py phải ĐỌC adapter, không import")


def _ten_chet(duong, goc_repo):
    """Tên cấp module (hàm LẪN hằng) không với tới được từ `main`, khối `__main__`, hay từ bất
    kỳ module nào khác của repo. Đi theo chuỗi: hằng chỉ được một hằng chết dùng cũng là chết."""
    import ast
    import glob
    with open(duong, encoding="utf-8") as f:
        cay = ast.parse(f.read())
    dinh = {}
    for nut in cay.body:
        if isinstance(nut, (ast.FunctionDef, ast.ClassDef)):
            dinh[nut.name] = nut
        elif isinstance(nut, ast.Assign):
            dinh.update({t.id: nut for t in nut.targets if isinstance(t, ast.Name)})

    def ten_dung(nut):
        return ({x.id for x in ast.walk(nut) if isinstance(x, ast.Name)}
                | {x.attr for x in ast.walk(nut) if isinstance(x, ast.Attribute)})

    nguon_khac = []
    for mau in ("scripts/*.py", "hooks/scripts/*.py", "tests/*.py"):
        for f in glob.glob(os.path.join(goc_repo, mau)):
            if os.path.abspath(f) != os.path.abspath(duong):
                with open(f, encoding="utf-8") as g:
                    nguon_khac.append(g.read())
    nguon_khac = "\n".join(nguon_khac)
    # Chỉ tính lời gọi QUA TÊN MODULE. Khớp tên trần thì một hằng trùng tên ở module khác
    # (`GOC_TDQ` có ở cả `tdq_checkportable`) làm hằng chết trông như còn sống.
    mod = os.path.splitext(os.path.basename(duong))[0]
    ngoai = set(re.findall(rf"\b{mod}\.(\w+)", nguon_khac))
    for cum in re.findall(rf"from {mod} import \(?([\w\s,]+)\)?", nguon_khac):
        ngoai |= {t.strip() for t in cum.split(",") if t.strip()}
    song = {"main"} | (set(dinh) & ngoai)
    for nut in cay.body:
        if isinstance(nut, ast.If):
            song |= ten_dung(nut)
    hang_doi = list(song)
    while hang_doi:
        ten = hang_doi.pop()
        for dung in ten_dung(dinh[ten]) if ten in dinh else ():
            if dung in dinh and dung not in song:
                song.add(dung)
                hang_doi.append(dung)
    return sorted(set(dinh) - song)


class TestKhongConTenChet(unittest.TestCase):
    """QC vòng 1 (2026-09-21): lượt cắt ở T2.3 chỉ đo HÀM, nên 9 hằng của hai bundle đã gỡ
    (61 dòng) nằm lại mà không phép kiểm nào thấy. Đo cả hằng, và đo bằng máy."""

    def test_khong_con_ten_chet(self):
        self.assertEqual(_ten_chet(SCRIPT, ROOT), [])

    def test_bo_do_bat_duoc_hang_chet_theo_chuoi(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "scripts"))
            duong = os.path.join(d, "scripts", "mau.py")
            with open(duong, "w", encoding="utf-8") as f:
                f.write("A = 1\nB = A + 1\nC = 3\n\ndef main():\n    return C\n")
            self.assertEqual(_ten_chet(duong, d), ["A", "B"])


class TestSinhNhanhRelease(TempDest):
    """Kiểm chứng bộ lọc đường dẫn release và lệnh `--sinh-main` bằng Git plumbing."""

    def _git(self, repo, *args):
        proc = subprocess.run(
            ["git", "-C", repo, *args],
            capture_output=True, encoding="utf-8", text=True, check=True, timeout=30,
        )
        return proc.stdout.strip()

    def _tao_repo_dev_gia(self):
        repo = os.path.join(self.dest, "repo_release")
        os.makedirs(repo, exist_ok=True)
        self._git(repo, "init", "-b", "dev")
        self._git(repo, "config", "user.name", "TDQ Test")
        self._git(repo, "config", "user.email", "tdq@example.com")
        files = {
            "README.md": "# TDQ\n",
            ".claude-plugin/plugin.json": json.dumps({"name": "tdq-workflow", "version": "0.59.0"}),
            "skills/tdq-intake/SKILL.md": "---\nname: tdq-intake\n---\n",
            "scripts/tdq_state.py": "X = 1\n",
            "docs/tdq/STATE.md": "internal state\n",
            "tests/test_sample.py": "import unittest\n",
            "scripts/i18n_check.py": "dev only\n",
            "scripts/samples/transcript-step-audit.jsonl": "{}\n",
            "CHANGELOG-archive.md": "old\n",
            "pyrightconfig.json": "{}\n",
        }
        for rel, content in files.items():
            full = os.path.join(repo, *rel.split("/"))
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as f:
                f.write(content)
        self._git(repo, "add", "-A")
        self._git(repo, "commit", "-m", "init dev")
        return repo

    def test_release_loai_bo_docs_tests_va_12_script_dev(self):
        bi_loai = (
            "docs/tdq/STATE.md",
            "tests/test_build_portable.py",
            "evals/a.json",
            "graphify-out/graph.json",
            ".taskmaster/config.json",
            "tools_kiem/dem_da_nen_tang.py",
            ".github/workflows/test.yml",
            ".agents/plugins.json",
            "CHANGELOG-archive.md",
            "pyrightconfig.json",
            "scripts/samples/transcript-step-audit.jsonl",
            "scripts/canvas_a4_ch4_ch7.py",
            "scripts/canvas_a4_rebuild.py",
            "scripts/canvas_draw.py",
            "scripts/canvas_layout_apply.py",
            "scripts/canvas_move_block.py",
            "scripts/check_canvas_layout.py",
            "scripts/doc_dup.py",
            "scripts/doc_index.py",
            "scripts/i18n_check.py",
            "scripts/luat_phan_loai.py",
            "scripts/tdq_eval.py",
            "scripts/tdq_knowledge.py",
            "bin/junk.txt",
            "bin/SHA256SUMS",
            "bin/sub/tdq-dispatch",
        )
        for duong in bi_loai:
            self.assertFalse(build_portable.la_duong_dan_release(duong),
                             f"Đường dẫn dev {duong} phải bị loại khỏi nhánh release")
        duoc_giu = (
            "README.md",
            "CHANGELOG.md",
            "skills/tdq-intake/SKILL.md",
            "hooks/hooks.json",
            "agents/tdq-implementer.md",
            ".claude-plugin/plugin.json",
            ".codex-plugin/plugin.json",
            ".agents/plugins/marketplace.json",
            ".opencode/plugins/tdq-workflow.js",
            "scripts/tdq_state.py",
            "scripts/build_portable.py",
            "scripts/tdq_test.py",
            "scripts/tdq_vision_diff.py",
            "scripts/skill_router.py",
            "scripts/tdq_domains.py",
            "scripts/defaults/domains/code-build.json",
            "scripts/tdq_paperclip_bridge.py",
            "scripts/defaults/paperclip-bridge.default.json",
            "scripts/tdq_rust_cli.py",
            "scripts/tdq_claude_hook_launcher.mjs",
            "bin/tdq-dispatch",
            "bin/tdq-dispatch.exe",
            "bin/tdq-dispatch-linux-x86_64",
            "bin/tdq-dispatch-darwin-arm64",
            "bin/tdq-dispatch-darwin-x64",
        )
        for duong in duoc_giu:
            self.assertTrue(build_portable.la_duong_dan_release(duong),
                            f"Đường dẫn runtime {duong} phải được giữ trên nhánh release")

    def test_release_bao_dong_import_35_script_runtime(self):
        """Kiểm tra bao đóng import runtime của release branch:
        - Không dùng con số đếm cứng dễ vỡ (như đúng 38 file).
        - Kiểm tra các điểm vào bắt buộc (bao gồm các module archify mới) đều thuộc release.
        - Kiểm tra bao đóng import bắc cầu (transitive closure) từ các điểm vào và giữa tất cả script runtime:
          mọi script được import nội bộ đều không bị loại khỏi release.
        - Đảm bảo số lượng script runtime không tụt dưới ngưỡng sàn 38.
        """
        import ast
        scripts_dir = os.path.join(ROOT, "scripts")
        all_py = {f[:-3] for f in os.listdir(scripts_dir) if f.endswith(".py")}
        kept_py = {
            m for m in all_py
            if build_portable.la_duong_dan_release(f"scripts/{m}.py")
        }
        # Ngưỡng sàn bảo vệ: không để mất script runtime ngoài ý muốn
        self.assertGreaterEqual(
            len(kept_py), 38,
            f"Kỳ vọng ít nhất 38 script runtime trên nhánh release, thực tế: {len(kept_py)}"
        )

        # 1. Các điểm vào runtime bắt buộc phải nằm trong release branch
        diem_vao_bat_buoc = {
            "tdq_setup", "tdq_state", "tdq_finish", "tdq_archify",
            "archify_delivery", "archify_model", "archify_artifacts",
            "archify_registry", "archify_portal",
            "tdq_lsp", "build_portable", "tdq_test", "tdq_checkportable",
        } | APPROVED_RUNTIME_MODULES
        self.assertLessEqual(APPROVED_RUNTIME_MODULES, kept_py,
                             "Approved runtime modules must remain in release")
        for dv in diem_vao_bat_buoc:
            if dv in all_py:
                self.assertIn(
                    dv, kept_py,
                    f"Điểm vào runtime bắt buộc '{dv}.py' phải được giữ trên nhánh release"
                )

        # 2. Bao đóng import từ các điểm vào bắt buộc: tất cả dependencies phải thuộc kept_py
        bao_dong_entry = build_portable.tinh_bao_dong_import(scripts_dir, diem_vao=diem_vao_bat_buoc & all_py)
        for dep in bao_dong_entry:
            self.assertIn(
                dep, kept_py,
                f"Dependency '{dep}.py' trong bao đóng import của entrypoints nhưng bị loại khỏi release!"
            )
            self.assertNotIn(
                f"{dep}.py", build_portable.RELEASE_EXCLUDE_SCRIPTS,
                f"Dependency '{dep}.py' không được nằm trong RELEASE_EXCLUDE_SCRIPTS!"
            )

        # 3. Tính đóng (closure): Mọi script trong kept_py khi import script nội bộ khác thì script đó cũng phải được giữ
        for mod in sorted(kept_py):
            duong = os.path.join(scripts_dir, f"{mod}.py")
            with open(duong, encoding="utf-8") as f:
                cay = ast.parse(f.read(), duong)
            for nut in ast.walk(cay):
                if isinstance(nut, ast.Import):
                    targets = [a.name.split(".")[0] for a in nut.names]
                elif isinstance(nut, ast.ImportFrom) and nut.module:
                    targets = [nut.module.split(".")[0]]
                else:
                    continue
                for t in targets:
                    if t in all_py:
                        self.assertIn(
                            t, kept_py,
                            f"Script runtime scripts/{mod}.py import scripts/{t}.py nhưng {t}.py bị loại!"
                        )

        # 4. Các script thuần dev trong RELEASE_EXCLUDE_SCRIPTS phải bị loại
        for excl in build_portable.RELEASE_EXCLUDE_SCRIPTS:
            if excl.endswith(".py"):
                base_name = excl[:-3]
                if base_name in all_py:
                    self.assertNotIn(
                        base_name, kept_py,
                        f"Script dev '{excl}' phải bị loại khỏi release branch"
                    )

    def test_release_budget_excludes_only_approved_runtime_modules(self):
        proc = subprocess.run(
            ["git", "-C", ROOT, "ls-tree", "-r", "-z", "HEAD"],
            capture_output=True, check=True, timeout=30,
        )
        kept = build_portable.loc_muc_ls_tree(proc.stdout)
        paths = {entry.split(b"\t", 1)[1].decode("utf-8") for entry in kept}
        approved_paths = {f"scripts/{module}.py" for module in PHASE1_RUNTIME_MODULES}
        self.assertLessEqual(approved_paths, paths)
        source = subprocess.run(
            ["git", "-C", ROOT, "show", "HEAD:scripts/tdq_test.py"],
            capture_output=True, check=True, timeout=30,
        )
        if _imports_report(source.stdout):
            self.assertIn("scripts/tdq_test_report.py", paths,
                          "HEAD imports tdq_test_report; release must keep it")
        approved_paths = {f"scripts/{module}.py" for module in APPROVED_RUNTIME_MODULES} | APPROVED_RELEASE_DOCS
        # One new tier-1 quick-lane template ships with the runtime skill; no new runtime module.
        self.assertLessEqual(len(paths - approved_paths), 161)
        self.assertGreaterEqual(len(kept), 120)
        for path in paths:
            self.assertFalse(path.startswith(("docs/", "tests/", "evals/", "graphify-out/")))

    def test_head_report_import_requires_kept_module(self):
        legacy = {"tdq_transcript", "tdq_test_result", "tdq_readiness", "tdq_runtime_bench",
                  "tdq_test_manifest", "tdq_test_process", "tdq_test_receipt", "tdq_transcript_cache"}
        for label, imports_report, has_report, excludes_report, valid in (
                ("legacy-head", False, False, False, True),
                ("missing-report", True, False, False, False),
                ("filtered-report", True, True, True, False),
                ("complete-head", True, True, False, True)):
            with self.subTest(scenario=label):
                paths = {f"scripts/{module}.py" for module in legacy} | {"scripts/tdq_test.py"}
                paths.update(f"skills/fixture-{index}/SKILL.md" for index in range(120))
                if has_report:
                    paths.add("scripts/tdq_test_report.py")
                tree = b"".join(f"100644 blob {'0' * 40}\t{path}\0".encode()
                                for path in sorted(paths))
                source = b"VALUE = 1\n"
                if imports_report:
                    source = (b"from tdq_test_report import summarize_result\n" if label == "filtered-report"
                              else b"import tdq_test_report\n")
                def head(command, **kwargs):
                    if "ls-tree" in command:
                        return subprocess.CompletedProcess(command, 0, tree, b"")
                    if command[-1] == "HEAD:scripts/tdq_test.py":
                        return subprocess.CompletedProcess(command, 0, source, b"")
                    self.fail(f"Unexpected Git read: {command}")
                excluded = set(build_portable.RELEASE_EXCLUDE_SCRIPTS)
                if excludes_report:
                    excluded.add("tdq_test_report.py")
                with mock.patch.object(subprocess, "run", side_effect=head), \
                        mock.patch.object(build_portable, "RELEASE_EXCLUDE_SCRIPTS", excluded):
                    if valid:
                        self.test_release_budget_excludes_only_approved_runtime_modules()
                    else:
                        with self.assertRaisesRegex(AssertionError, "tdq_test_report"):
                            self.test_release_budget_excludes_only_approved_runtime_modules()

    def test_release_sinh_nhanh_main_tren_repo_tam_idempotent_va_dry_run(self):
        repo = self._tao_repo_dev_gia()
        dirty_file = os.path.join(repo, "untracked_dirty.txt")
        with open(dirty_file, "w", encoding="utf-8") as f:
            f.write("dang lam do tren dev\n")

        # 1. Dry-run không được tạo nhánh main
        kq_dry = build_portable.sinh_nhanh_main(repo, nguon="dev", nhanh_dich="main", dry_run=True)
        self.assertEqual(kq_dry["kept"], 4)
        self.assertEqual(kq_dry["dropped"], 6)
        self.assertIsNone(kq_dry["commit_sha"])
        self.assertTrue(kq_dry["changed"])
        proc_ref = subprocess.run(
            ["git", "-C", repo, "show-ref", "--verify", "--quiet", "refs/heads/main"],
            capture_output=True, timeout=10,
        )
        self.assertNotEqual(proc_ref.returncode, 0, "dry_run không được ghi refs/heads/main")

        # 2. Chạy thật tạo nhánh main sạch
        kq1 = build_portable.sinh_nhanh_main(repo, nguon="dev", nhanh_dich="main", dry_run=False)
        self.assertTrue(kq1["changed"])
        self.assertIsNotNone(kq1["commit_sha"])
        ds_main = self._git(repo, "ls-tree", "-r", "--name-only", "main").splitlines()
        self.assertEqual(
            sorted(ds_main),
            [".claude-plugin/plugin.json", "README.md", "scripts/tdq_state.py", "skills/tdq-intake/SKILL.md"],
        )
        msg = self._git(repo, "log", "-1", "--format=%s", "main")
        self.assertIn("release: v0.59.0 (from dev@", msg)
        # Working tree hiện tại vẫn ở dev và file untracked còn nguyên
        self.assertEqual(self._git(repo, "rev-parse", "--abbrev-ref", "HEAD"), "dev")
        self.assertTrue(os.path.isfile(dirty_file))

        # 3. Chạy lần 2 liên tiếp khi dev không đổi -> idempotent (changed=False)
        kq2 = build_portable.sinh_nhanh_main(repo, nguon="dev", nhanh_dich="main", dry_run=False)
        self.assertFalse(kq2["changed"])
        self.assertEqual(kq2["commit_sha"], kq1["commit_sha"])

        # 4. Thêm commit chỉ sửa docs/ trên dev -> cây release không đổi -> vẫn idempotent
        with open(os.path.join(repo, "docs", "tdq", "STATE.md"), "w", encoding="utf-8") as f:
            f.write("updated docs only\n")
        self._git(repo, "add", "docs/tdq/STATE.md")
        self._git(repo, "commit", "-m", "docs update")
        kq3 = build_portable.sinh_nhanh_main(repo, nguon="dev", nhanh_dich="main", dry_run=False)
        self.assertFalse(kq3["changed"])
        self.assertEqual(kq3["commit_sha"], kq1["commit_sha"])

        # 5. Sửa file runtime README.md trên dev -> tạo commit mới nối đúng 1 parent là main cũ
        with open(os.path.join(repo, "README.md"), "w", encoding="utf-8") as f:
            f.write("# TDQ v2\n")
        self._git(repo, "add", "README.md")
        self._git(repo, "commit", "-m", "update readme")
        kq4 = build_portable.sinh_nhanh_main(repo, nguon="dev", nhanh_dich="main", dry_run=False)
        self.assertTrue(kq4["changed"])
        self.assertNotEqual(kq4["commit_sha"], kq1["commit_sha"])
        parents = self._git(repo, "rev-list", "--parents", "-n", "1", "main").split()
        self.assertEqual(parents, [kq4["commit_sha"], kq1["commit_sha"]])

    def test_release_cli_sinh_main_va_log_service(self):
        repo = self._tao_repo_dev_gia()
        ma, _, err_bat = chay("--repo", repo, "--sinh-main", "--nguon", "dev", "--nhanh-dich", "main")
        self.assertEqual(ma, 0, err_bat)
        self.assertIn("build_portable:", err_bat)
        self.assertRegex(err_bat, r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
        ma2, _, err_tat = chay(
            "--repo", repo, "--sinh-main", "--nguon", "dev", "--nhanh-dich", "main",
            env={"TDQ_LOG": "0"},
        )
        self.assertEqual(ma2, 0)
        self.assertEqual(err_tat.strip(), "")
        ma_loi, _, err_loi = chay(
            "--repo", repo, "--sinh-main", "--nguon", "nhanh-khong-ton-tai", "--nhanh-dich", "main"
        )
        self.assertEqual(ma_loi, 1)
        self.assertIn("ERROR", err_loi)

    def test_release_agy_loc_muc_va_sinh_nhanh_idempotent(self):
        raw = (
            b"100644 blob " + (b"a" * 40) + b"\tplugins/tdq-workflow-agy/plugin.json\0"
            b"100644 blob " + (b"b" * 40) + b"\tplugins/tdq-workflow-agy/scripts/tdq_hook_launcher.mjs\0"
            b"100644 blob " + (b"c" * 40) + b"\tplugins/tdq-workflow-agy/bin/tdq-dispatch-linux-x86_64\0"
            b"100644 blob " + (b"d" * 40) + b"\tplugins/tdq-workflow-agy/scripts/__pycache__/x.pyc\0"
            b"100644 blob " + (b"e" * 40) + b"\tdocs/tdq/STATE.md\0"
        )
        kept = build_portable.loc_muc_agy_release(raw)
        kept_lines = [e.decode("utf-8") for e in kept]
        self.assertEqual(len(kept_lines), 3)
        self.assertIn("100644 blob " + ("a" * 40) + "\tplugin.json", kept_lines)
        self.assertIn("100755 blob " + ("b" * 40) + "\tscripts/tdq_hook_launcher.mjs", kept_lines)
        self.assertIn("100755 blob " + ("c" * 40) + "\tbin/tdq-dispatch-linux-x86_64", kept_lines)

        repo = self._tao_repo_dev_gia()
        with self.assertRaisesRegex(RuntimeError, "plugin.json"):
            build_portable.sinh_nhanh_release_agy(repo, nguon="dev", nhanh_dich="release/antigravity")

        agy_files = {
            "plugins/tdq-workflow-agy/plugin.json": json.dumps({"name": "tdq-workflow-agy", "version": "0.105.0"}),
            "plugins/tdq-workflow-agy/hooks.json": json.dumps({"tdq-stop-gate": {"enabled": True}}),
            "plugins/tdq-workflow-agy/scripts/tdq_hook_launcher.mjs": "console.log('{}');\n",
            "plugins/tdq-workflow-agy/bin/tdq-dispatch-linux-x86_64": "elf-stub",
            "plugins/tdq-workflow-agy/scripts/__pycache__/x.pyc": "pyc",
        }
        for rel, content in agy_files.items():
            full = os.path.join(repo, *rel.split("/"))
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as f:
                f.write(content)
        self._git(repo, "add", "-f", "plugins/tdq-workflow-agy")
        self._git(repo, "commit", "-m", "add agy bundle")

        kq_dry = build_portable.sinh_nhanh_release_agy(repo, nguon="dev", nhanh_dich="release/antigravity", dry_run=True)
        self.assertTrue(kq_dry["changed"])
        self.assertIsNone(kq_dry["commit_sha"])
        self.assertEqual(kq_dry["kept"], 4)

        kq1 = build_portable.sinh_nhanh_release_agy(repo, nguon="dev", nhanh_dich="release/antigravity", dry_run=False)
        self.assertTrue(kq1["changed"])
        tree_files = self._git(repo, "ls-tree", "-r", "--name-only", "release/antigravity").splitlines()
        self.assertEqual(
            sorted(tree_files),
            ["bin/tdq-dispatch-linux-x86_64", "hooks.json", "plugin.json", "scripts/tdq_hook_launcher.mjs"],
        )
        ls_full = self._git(repo, "ls-tree", "-r", "release/antigravity").splitlines()
        self.assertTrue(any(ln.startswith("100755 blob ") and ln.endswith("\tbin/tdq-dispatch-linux-x86_64") for ln in ls_full))
        self.assertTrue(any(ln.startswith("100755 blob ") and ln.endswith("\tscripts/tdq_hook_launcher.mjs") for ln in ls_full))

        kq2 = build_portable.sinh_nhanh_release_agy(repo, nguon="dev", nhanh_dich="release/antigravity", dry_run=False)
        self.assertFalse(kq2["changed"])
        self.assertEqual(kq2["commit_sha"], kq1["commit_sha"])

        ma_on, _, err_on = chay("--repo", repo, "--sinh-release-agy", "--nguon", "dev", "--nhanh-dich", "release/antigravity")
        self.assertEqual(ma_on, 0, err_on)
        self.assertRegex(err_on, r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
        ma_off, _, err_off = chay(
            "--repo", repo, "--sinh-release-agy", "--nguon", "dev", "--nhanh-dich", "release/antigravity",
            env={"TDQ_LOG": "0"},
        )
        self.assertEqual(ma_off, 0)
        self.assertEqual(err_off.strip(), "")

    def test_release_bin_allowlist_mode_normalization_and_fail_closed(self):
        approved_bins = (
            "bin/tdq-dispatch",
            "bin/tdq-dispatch.exe",
            "bin/tdq-dispatch-linux-x86_64",
            "bin/tdq-dispatch-darwin-arm64",
            "bin/tdq-dispatch-darwin-x64",
        )
        raw = b"".join(
            f"100644 blob {'a' * 40}\t{p}\0".encode()
            for p in (*approved_bins, "scripts/tdq_claude_hook_launcher.mjs", "scripts/tdq_rust_cli.py")
        )
        kept = [e.decode("utf-8") for e in build_portable.loc_muc_ls_tree(raw)]
        for bin_path in approved_bins:
            self.assertIn(f"100755 blob {'a' * 40}\t{bin_path}", kept)
        self.assertIn(f"100755 blob {'a' * 40}\tscripts/tdq_claude_hook_launcher.mjs", kept)
        self.assertIn(f"100644 blob {'a' * 40}\tscripts/tdq_rust_cli.py", kept)

        raw_junk = raw + f"100644 blob {'b' * 40}\tbin/junk.txt\0".encode()
        with self.assertRaisesRegex(RuntimeError, "bin/junk.txt"):
            build_portable.loc_muc_ls_tree(raw_junk)

        agy_junk = (
            f"100644 blob {'a' * 40}\tplugins/tdq-workflow-agy/plugin.json\0"
            f"100644 blob {'b' * 40}\tplugins/tdq-workflow-agy/bin/junk.txt\0"
        ).encode()
        with self.assertRaisesRegex(RuntimeError, "bin/junk.txt"):
            build_portable.loc_muc_agy_release(agy_junk)

        repo = self._tao_repo_dev_gia()
        bin_dir = os.path.join(repo, "bin")
        os.makedirs(bin_dir, exist_ok=True)
        for rel in approved_bins:
            with open(os.path.join(repo, *rel.split("/")), "wb") as f:
                f.write(b"stub-bin")
        self._git(repo, "add", "bin")
        self._git(repo, "commit", "-m", "add approved bins")

        kq = build_portable.sinh_nhanh_main(repo, nguon="dev", nhanh_dich="main", dry_run=False)
        self.assertTrue(kq["changed"])
        ls_main = self._git(repo, "ls-tree", "-r", "main").splitlines()
        for rel in approved_bins:
            self.assertTrue(
                any(ln.startswith("100755 blob ") and ln.endswith(f"\t{rel}") for ln in ls_main),
                f"{rel} must have mode 100755 on main",
            )

        with open(os.path.join(bin_dir, "unapproved.txt"), "w", encoding="utf-8") as f:
            f.write("junk")
        self._git(repo, "add", "bin/unapproved.txt")
        self._git(repo, "commit", "-m", "add unapproved bin junk")
        with self.assertRaisesRegex(RuntimeError, "bin/unapproved.txt"):
            build_portable.sinh_nhanh_main(repo, nguon="dev", nhanh_dich="main", dry_run=False)


if __name__ == "__main__":
    unittest.main()

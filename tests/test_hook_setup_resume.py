"""Red-Green tests verifying Rust hook unit suite & cargo workflow parity."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUST_DIR = ROOT / "hooks" / "rust" / "tdq-dispatch"


def test_rust_unit_suite_and_parity_isolation():
    wf_text = (ROOT / ".github" / "workflows" / "build-rust-hooks.yml").read_text(encoding="utf-8")
    assert "cargo test" in wf_text, "CI workflow must verify Rust unit tests before uploading binaries"

    cargo_env = dict(os.environ)
    cargo_bin = shutil.which("cargo")
    if cargo_bin and "RUSTUP_HOME" not in cargo_env:
        cargo_home = Path(cargo_bin).resolve().parent.parent
        rustup_home = cargo_home.parent / ".rustup"
        if rustup_home.is_dir():
            cargo_env.setdefault("CARGO_HOME", str(cargo_home))
            cargo_env["RUSTUP_HOME"] = str(rustup_home)

    kw: dict = {
        "cwd": str(ROOT),
        "env": cargo_env,
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "timeout": 120,
    }
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    res = subprocess.run(
        ["cargo", "test", "--manifest-path", str(RUST_DIR / "Cargo.toml")],
        check=False,
        **kw,
    )
    assert res.returncode == 0, f"cargo test failed:\n{res.stdout}\n{res.stderr}"

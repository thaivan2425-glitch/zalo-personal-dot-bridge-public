#!/usr/bin/env python3
"""Automated verification for VPS packaging (.tar.gz, .deb) and zalo-dot CLI."""
import hashlib
import json
import os
import subprocess
import tarfile
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / "deploy" / "zalo-dot"
INSTALLER = ROOT / "deploy" / "install.sh"
BUILDER = ROOT / "deploy" / "build-vps-package.sh"


def run(cmd, env=None):
    res = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if res.returncode != 0:
        raise AssertionError(
            f"Command failed ({res.returncode}): {' '.join(cmd)}\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
        )
    return res


def test_bash_syntax():
    run(["bash", "-n", str(CLI), str(INSTALLER), str(BUILDER)])


def test_cli_help_and_version():
    v = run(["bash", str(CLI), "version"]).stdout.strip()
    assert v.startswith("zalo-dot v"), f"Unexpected version output: {v}"
    h = run(["bash", str(CLI), "help"]).stdout
    for sub in ("status", "doctor", "mode", "kill-switch", "tunnel", "doorbell", "export-plugin", "backup", "upgrade"):
        assert sub in h, f"Missing command '{sub}' in help output"


def test_export_plugin_combined_and_split(tmpdir: Path):
    env = dict(os.environ)
    env["INSTALL_DIR"] = str(ROOT)

    combined = tmpdir / "combined.zip"
    run(
        [
            "bash",
            str(CLI),
            "export-plugin",
            "--ro-url",
            "https://example.invalid/ro/mcp",
            "--send-url",
            "https://example.invalid/send/mcp",
            "--out",
            str(combined),
            "--mode",
            "combined",
        ],
        env=env,
    )
    assert combined.is_file(), "Combined plugin zip not created"
    with zipfile.ZipFile(combined, "r") as zf:
        names = set(zf.namelist())
        assert {"plugin.json", "mcp.json", "skills/zalo-personal-bridge/SKILL.md"}.issubset(names)
        mcp = json.loads(zf.read("mcp.json").decode("utf-8"))
        assert mcp["mcpServers"]["zalo-personal-readonly"]["url"] == "https://example.invalid/ro/mcp"
        assert mcp["mcpServers"]["zalo-personal-send"]["url"] == "https://example.invalid/send/mcp"

    split_dir = tmpdir / "split"
    split_dir.mkdir()
    run(
        [
            "bash",
            str(CLI),
            "export-plugin",
            "--ro-url",
            "https://example.invalid/ro/mcp",
            "--send-url",
            "https://example.invalid/send/mcp",
            "--out",
            str(split_dir),
            "--mode",
            "split",
        ],
        env=env,
    )
    assert (split_dir / "zalo-personal-readonly.zip").is_file()
    assert (split_dir / "zalo-personal-send.zip").is_file()


def test_build_vps_packages(tmpdir: Path):
    out_dir = tmpdir / "dist-vps"
    env = dict(os.environ)
    env["OUT_DIR"] = str(out_dir)
    env["VERSION"] = "3.5.2"
    run(["bash", str(BUILDER)], env=env)

    tar_path = out_dir / "zalo-dot-vps-3.5.2-linux.tar.gz"
    deb_path = out_dir / "zalo-dot-bridge_3.5.2_all.deb"
    sums_path = out_dir / "SHA256SUMS.txt"

    assert tar_path.is_file(), "tar.gz artifact missing"
    assert deb_path.is_file(), ".deb artifact missing"
    assert sums_path.is_file(), "SHA256SUMS.txt missing"

    # Verify tar.gz contents
    with tarfile.open(tar_path, "r:gz") as tf:
        members = set(tf.getnames())
        assert "zalo-dot-vps-3.5.2-linux/install.sh" in members
        assert "zalo-dot-vps-3.5.2-linux/deploy/zalo-dot" in members
        assert "zalo-dot-vps-3.5.2-linux/deploy/install.sh" in members
        assert "zalo-dot-vps-3.5.2-linux/src/mcp_server.py" in members
        assert "zalo-dot-vps-3.5.2-linux/src/zca-extended.mjs" in members
        assert "zalo-dot-vps-3.5.2-linux/package-lock.json" in members

    # Verify .deb ar archive structure
    raw = deb_path.read_bytes()
    assert raw.startswith(b"!<arch>\n"), "Invalid .deb ar magic header"
    assert b"debian-binary" in raw[:128], "Missing debian-binary member"
    assert b"control.tar.gz" in raw[:512], "Missing control.tar.gz member"
    assert b"data.tar.gz" in raw, "Missing data.tar.gz member"

    # Verify SHA256SUMS.txt matches actual file digests
    for line in sums_path.read_text(encoding="utf-8").strip().splitlines():
        expected_hash, fname = line.split()
        actual_hash = hashlib.sha256((out_dir / fname).read_bytes()).hexdigest()
        assert actual_hash == expected_hash, f"SHA-256 mismatch for {fname}"


def main():
    test_bash_syntax()
    test_cli_help_and_version()
    with tempfile.TemporaryDirectory(prefix="zalo-vps-test-") as td:
        tmpdir = Path(td)
        test_export_plugin_combined_and_split(tmpdir)
        test_build_vps_packages(tmpdir)
    print("PASS: VPS CLI, plugin exporter, .tar.gz bundle, .deb package, and SHA256SUMS verified")


if __name__ == "__main__":
    main()

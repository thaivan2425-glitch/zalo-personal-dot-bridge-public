#!/usr/bin/env bash
set -euo pipefail

# Build self-contained VPS release artifacts:
#   1. zalo-dot-vps-<version>-linux.tar.gz (Universal Linux systemd bundle)
#   2. zalo-dot-bridge_<version>_all.deb   (Ubuntu/Debian .deb package)
#   3. SHA256SUMS.txt
# Works on both macOS and Linux (no external dpkg-deb required).

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="${VERSION:-3.5.2}"
OUT_DIR="${OUT_DIR:-$ROOT_DIR/dist-vps}"
STAGE_DIR="$(mktemp -d)"
trap 'rm -rf "$STAGE_DIR"' EXIT

mkdir -p "$OUT_DIR"

echo "==> Building VPS packages for zalo-personal-dot-bridge v${VERSION}..."

# --- 1. Build universal Linux .tar.gz bundle ---
TAR_NAME="zalo-dot-vps-${VERSION}-linux"
TAR_STAGE="$STAGE_DIR/$TAR_NAME"
mkdir -p "$TAR_STAGE/assets"

cp -a "$ROOT_DIR/src" "$TAR_STAGE/"
cp -a "$ROOT_DIR/deploy" "$TAR_STAGE/"
cp -a "$ROOT_DIR/package.json" "$ROOT_DIR/package-lock.json" "$TAR_STAGE/"
cp -a "$ROOT_DIR/LICENSE" "$ROOT_DIR/README.md" "$ROOT_DIR/SECURITY.md" "$ROOT_DIR/CHANGELOG.md" "$TAR_STAGE/"
[ -f "$ROOT_DIR/assets/bridge-logo.png" ] && cp -a "$ROOT_DIR/assets/bridge-logo.png" "$TAR_STAGE/assets/" || true

# Clean any local caches or macOS metadata
find "$TAR_STAGE" -name '__pycache__' -type d -exec rm -rf {} + 2>/dev/null || true
find "$TAR_STAGE" -name '*.pyc' -delete 2>/dev/null || true
find "$TAR_STAGE" -name '.DS_Store' -delete 2>/dev/null || true
chmod 755 "$TAR_STAGE/deploy/install.sh" "$TAR_STAGE/deploy/zalo-dot" "$TAR_STAGE/deploy/build-vps-package.sh"

cat > "$TAR_STAGE/install.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
exec bash "$SCRIPT_DIR/deploy/install.sh" "$@"
EOF
chmod 755 "$TAR_STAGE/install.sh"

TAR_OUT="$OUT_DIR/${TAR_NAME}.tar.gz"
COPYFILE_DISABLE=1 tar -czf "$TAR_OUT" -C "$STAGE_DIR" "$TAR_NAME"
echo "    Created: $TAR_OUT"

# --- 2. Build Debian/Ubuntu .deb package (pure Python ar + tar, portable on macOS & Linux) ---
DEB_OUT="$OUT_DIR/zalo-dot-bridge_${VERSION}_all.deb"
python3 - "$TAR_STAGE" "$DEB_OUT" "$VERSION" <<'PY'
import io, os, sys, tarfile, time

tar_stage, deb_out, version = sys.argv[1:4]
now = int(time.time())

def add_bytes_to_tar(tf, arcname, data, mode=0o644):
    ti = tarfile.TarInfo(name=arcname)
    ti.size = len(data)
    ti.mode = mode
    ti.mtime = now
    ti.uid = 0
    ti.gid = 0
    ti.uname = "root"
    ti.gname = "root"
    tf.addfile(ti, io.BytesIO(data))

def add_dir_to_tar(tf, arcname, mode=0o755):
    ti = tarfile.TarInfo(name=arcname)
    ti.type = tarfile.DIRTYPE
    ti.mode = mode
    ti.mtime = now
    ti.uid = 0
    ti.gid = 0
    ti.uname = "root"
    ti.gname = "root"
    tf.addfile(ti)

# Build data.tar.gz
data_buf = io.BytesIO()
installed_bytes = 0
with tarfile.open(fileobj=data_buf, mode="w:gz") as tf:
    for d in ("./opt", "./opt/zalo-personal-dot-bridge", "./usr", "./usr/local", "./usr/local/bin"):
        add_dir_to_tar(tf, d)

    for root, dirs, files in os.walk(tar_stage):
        dirs.sort()
        files.sort()
        rel_root = os.path.relpath(root, tar_stage)
        for d in dirs:
            rel_d = d if rel_root == "." else os.path.join(rel_root, d)
            add_dir_to_tar(tf, "./opt/zalo-personal-dot-bridge/" + rel_d.replace("\\", "/"))
        for f in files:
            full = os.path.join(root, f)
            rel_f = f if rel_root == "." else os.path.join(rel_root, f)
            with open(full, "rb") as fp:
                content = fp.read()
            installed_bytes += len(content)
            mode = 0o755 if (os.access(full, os.X_OK) or f in ("install.sh", "zalo-dot", "build-vps-package.sh")) else 0o644
            add_bytes_to_tar(tf, "./opt/zalo-personal-dot-bridge/" + rel_f.replace("\\", "/"), content, mode=mode)

    with open(os.path.join(tar_stage, "deploy", "zalo-dot"), "rb") as fp:
        cli_bytes = fp.read()
    installed_bytes += len(cli_bytes)
    add_bytes_to_tar(tf, "./usr/local/bin/zalo-dot", cli_bytes, mode=0o755)

data_tar_gz = data_buf.getvalue()
installed_kb = max(1, (installed_bytes + 1023) // 1024)

# Build control.tar.gz
control_text = f"""Package: zalo-dot-bridge
Version: {version}
Section: net
Priority: optional
Architecture: all
Installed-Size: {installed_kb}
Maintainer: Zalo Personal Dot Bridge Contributors <noreply@users.noreply.github.com>
Depends: python3, python3-pil, libjxl-tools, poppler-utils, ffmpeg, curl, openssl, ca-certificates
Homepage: https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public
Description: Zalo Personal to ChatGPT Dot MCP Bridge (VPS Edition)
 Self-hosted Zalo Personal bridge, private Tailscale Serve QR portal,
 resilient history sync, SQLite FTS5 store, Doorbell wake signals,
 and 41 separated MCP tools (24 Read-Only + 17 Send/Action with Kill Switch).
"""

postinst_text = """#!/bin/sh
set -e
echo ""
echo "==================================================================="
echo "  zalo-dot-bridge installed to /opt/zalo-personal-dot-bridge"
echo "  CLI command installed at /usr/local/bin/zalo-dot"
echo ""
echo "  Complete VPS setup with:"
echo "    sudo zalo-dot setup --tailscale-login you@example.com --mode live"
echo "==================================================================="
exit 0
"""

ctrl_buf = io.BytesIO()
with tarfile.open(fileobj=ctrl_buf, mode="w:gz") as tf:
    add_bytes_to_tar(tf, "./control", control_text.encode("utf-8"), mode=0o644)
    add_bytes_to_tar(tf, "./postinst", postinst_text.encode("utf-8"), mode=0o755)
control_tar_gz = ctrl_buf.getvalue()

# Write standard GNU ar archive (.deb)
def ar_member(name, payload):
    header = (
        f"{name:<16}"
        f"{now:<12}"
        f"{'0':<6}"
        f"{'0':<6}"
        f"{'100644':<8}"
        f"{len(payload):<10}"
        "`\n"
    ).encode("ascii")
    assert len(header) == 60
    pad = b"\n" if (len(payload) % 2 == 1) else b""
    return header + payload + pad

with open(deb_out, "wb") as out:
    out.write(b"!<arch>\n")
    out.write(ar_member("debian-binary", b"2.0\n"))
    out.write(ar_member("control.tar.gz", control_tar_gz))
    out.write(ar_member("data.tar.gz", data_tar_gz))
PY
echo "    Created: $DEB_OUT"

# --- 3. Generate SHA256SUMS.txt ---
(
  cd "$OUT_DIR"
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "${TAR_NAME}.tar.gz" "zalo-dot-bridge_${VERSION}_all.deb" > SHA256SUMS.txt
  else
    shasum -a 256 "${TAR_NAME}.tar.gz" "zalo-dot-bridge_${VERSION}_all.deb" > SHA256SUMS.txt
  fi
)
echo "    Created: $OUT_DIR/SHA256SUMS.txt"
echo "==> VPS packaging complete."

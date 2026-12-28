#!/usr/bin/env bash
set -euo pipefail

# One-command Linux/Ubuntu/Debian VPS installer for zalo-personal-dot-bridge (v3.5.2)
# Supports:
#   1. Local repo / extracted tarball: sudo bash deploy/install.sh --tailscale-login you@example.com --mode live
#   2. Curl one-liner: curl -fsSL <raw-url>/deploy/install.sh | sudo bash -s -- --tailscale-login you@example.com --mode live
#   3. Environment variables (backward compatible): sudo OWNER_TAILSCALE_LOGIN=you@example.com bash deploy/install.sh

REPO_URL="${REPO_URL:-https://github.com/thaivan2425-glitch/zalo-personal-dot-bridge-public.git}"
OWNER_TAILSCALE_LOGIN="${OWNER_TAILSCALE_LOGIN:-}"
SERVICE_USER="${SERVICE_USER:-zalo-bot}"
INSTALL_DIR="${INSTALL_DIR:-/opt/zalo-personal-dot-bridge}"
TAILSCALE_PORT="${TAILSCALE_PORT:-8452}"
DEPLOY_MODE="${DEPLOY_MODE:-eval}" # eval (safe defaults) or live (full 41 MCP tools ready)
ALLOW_ALL_THREADS="${ALLOW_ALL_THREADS:-0}"
INSTALL_TAILSCALE="${INSTALL_TAILSCALE:-0}"
SKIP_DOCTOR="${SKIP_DOCTOR:-0}"

usage() {
  cat <<'EOF'
Usage: sudo bash deploy/install.sh [options]

Options:
  --tailscale-login <email>   Owner Tailscale login email for Private Portal (required)
  --user <username>           Dedicated Linux service user (default: zalo-bot)
  --dir <path>                Install directory (default: /opt/zalo-personal-dot-bridge)
  --port <port>               Tailscale Serve HTTPS port for Portal (default: 8452)
  --mode <eval|live>          eval = safe defaults (default), live = enable Zalo + 41 MCP tools (Kill Switch still OFF)
  --allow-all-threads         Enable ZALO_ALLOW_ALL_THREADS=1 in live mode
  --install-tailscale         Install Tailscale automatically if not installed
  --skip-doctor               Skip post-install zalo-dot doctor check
  -h, --help                  Show this help
EOF
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --tailscale-login) OWNER_TAILSCALE_LOGIN="$2"; shift 2 ;;
    --user) SERVICE_USER="$2"; shift 2 ;;
    --dir) INSTALL_DIR="$2"; shift 2 ;;
    --port) TAILSCALE_PORT="$2"; shift 2 ;;
    --mode) DEPLOY_MODE="$2"; shift 2 ;;
    --allow-all-threads) ALLOW_ALL_THREADS="1"; shift ;;
    --install-tailscale) INSTALL_TAILSCALE="1"; shift ;;
    --skip-doctor) SKIP_DOCTOR="1"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "ERROR: Unknown option: $1" >&2; usage; exit 1 ;;
  esac
done

if [ "${EUID:-$(id -u)}" -ne 0 ]; then
  echo "Run with sudo: sudo bash deploy/install.sh --tailscale-login you@example.com --mode live" >&2
  exit 1
fi

if ! command -v apt-get >/dev/null 2>&1 || ! command -v systemctl >/dev/null 2>&1; then
  echo "ERROR: This installer requires a Debian/Ubuntu Linux host with apt-get and systemd." >&2
  exit 1
fi

if [ -z "$OWNER_TAILSCALE_LOGIN" ] && [ -r /dev/tty ]; then
  echo "=== Zalo Personal -> ChatGPT Dot Bridge — VPS Installer ==="
  read -r -p "Owner Tailscale login email (e.g. you@example.com): " OWNER_TAILSCALE_LOGIN </dev/tty
  read -r -p "Linux service user [${SERVICE_USER}]: " inp </dev/tty; [ -n "$inp" ] && SERVICE_USER="$inp"
  read -r -p "Deployment mode (eval = safe defaults, live = ready for Zalo + 41 MCP tools) [${DEPLOY_MODE}]: " inp </dev/tty
  [ -n "$inp" ] && DEPLOY_MODE="$inp"
  if ! command -v tailscale >/dev/null 2>&1 && [ "$INSTALL_TAILSCALE" = "0" ]; then
    read -r -p "Tailscale not found. Install Tailscale now? [Y/n]: " ts_ans </dev/tty
    case "${ts_ans:-Y}" in
      [Yy]*) INSTALL_TAILSCALE="1" ;;
    esac
  fi
fi

# Strict input validation (prevents sed/shell injection into systemd units or install.env)
if [[ ! "$OWNER_TAILSCALE_LOGIN" =~ ^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$ ]]; then
  echo "ERROR: Invalid --tailscale-login email. Example: --tailscale-login you@example.com" >&2
  exit 1
fi
if [[ ! "$SERVICE_USER" =~ ^[a-z_][a-z0-9_-]{0,31}$ ]]; then
  echo "ERROR: Invalid --user '$SERVICE_USER'. Use lowercase Linux username (a-z, 0-9, _, -)." >&2
  exit 1
fi
if [[ ! "$TAILSCALE_PORT" =~ ^[0-9]+$ ]] || [ "$TAILSCALE_PORT" -lt 1 ] || [ "$TAILSCALE_PORT" -gt 65535 ]; then
  echo "ERROR: Invalid --port '$TAILSCALE_PORT' (must be 1..65535)." >&2
  exit 1
fi
if [[ ! "$INSTALL_DIR" =~ ^/[A-Za-z0-9._/-]+$ ]]; then
  echo "ERROR: Invalid --dir '$INSTALL_DIR' (must be an absolute path without spaces)." >&2
  exit 1
fi
if [ "$DEPLOY_MODE" != "eval" ] && [ "$DEPLOY_MODE" != "live" ]; then
  echo "ERROR: --mode must be 'eval' or 'live' (got: $DEPLOY_MODE)." >&2
  exit 1
fi

echo "==> [1/7] Installing system packages (Python 3, Pillow, JXL, Poppler PDF, FFmpeg, curl, openssl)..."
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends \
  ca-certificates curl gnupg git openssl \
  python3 python3-pil \
  libjxl-tools poppler-utils ffmpeg

echo "==> [2/7] Checking Node.js >= 22 LTS..."
NEED_NODE=1
if command -v node >/dev/null 2>&1; then
  NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]' 2>/dev/null || echo 0)"
  if [ "$NODE_MAJOR" -ge 22 ]; then
    echo "    Found Node.js $(node -v) — OK."
    NEED_NODE=0
  else
    echo "    Found Node.js $(node -v) (< 22) — upgrading to Node.js 22 LTS..."
  fi
fi
if [ "$NEED_NODE" -eq 1 ]; then
  curl -fsSL https://deb.nodesource.com/setup_22.x | bash - >/dev/null
  apt-get install -y -qq nodejs
  echo "    Installed Node.js $(node -v)."
fi

if [ "$INSTALL_TAILSCALE" = "1" ] && ! command -v tailscale >/dev/null 2>&1; then
  echo "==> Installing Tailscale..."
  curl -fsSL https://tailscale.com/install.sh | sh
fi

echo "==> [3/7] Preparing source bundle and service user ($SERVICE_USER)..."
SOURCE_DIR=""
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
TMP_CLONE=""
cleanup() {
  [ -n "$TMP_CLONE" ] && rm -rf "$TMP_CLONE" || true
}
trap cleanup EXIT

if [ -f "./src/api.py" ] && [ -f "./package.json" ]; then
  SOURCE_DIR="$(pwd)"
elif [ -n "$SCRIPT_DIR" ] && [ -f "$SCRIPT_DIR/../src/api.py" ] && [ -f "$SCRIPT_DIR/../package.json" ]; then
  SOURCE_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
elif [ -f "$INSTALL_DIR/src/api.py" ] && [ -f "$INSTALL_DIR/package.json" ]; then
  SOURCE_DIR="$INSTALL_DIR"
else
  TMP_CLONE="$(mktemp -d)"
  echo "    Cloning $REPO_URL..."
  git clone --depth 1 "$REPO_URL" "$TMP_CLONE/repo"
  SOURCE_DIR="$TMP_CLONE/repo"
fi

if ! id -u "$SERVICE_USER" >/dev/null 2>&1; then
  useradd -m -s /bin/bash "$SERVICE_USER"
fi

HOME_DIR="$(getent passwd "$SERVICE_USER" | cut -d: -f6)"
CFG_DIR="$HOME_DIR/.config/zalo-personal-dot"
STATE_DIR="$HOME_DIR/.local/state/zalo-personal-dot"

if [ -e "$INSTALL_DIR" ] && { [ ! -O "$INSTALL_DIR" ] || [ -L "$INSTALL_DIR" ]; }; then
  echo "ERROR: Install into a trusted root-owned directory. Preserve existing state separately." >&2
  exit 1
fi

install -d -o root -g root -m 755 "$INSTALL_DIR"
mkdir -p "$CFG_DIR/tunnel/profiles" "$STATE_DIR/media" /etc/zalo-personal-dot

if [ "$(cd "$SOURCE_DIR" && pwd)" != "$(cd "$INSTALL_DIR" && pwd)" ]; then
  cp -a "$SOURCE_DIR/src" "$SOURCE_DIR/package.json" "$SOURCE_DIR/package-lock.json" "$SOURCE_DIR/deploy" "$INSTALL_DIR/"
  [ -d "$SOURCE_DIR/assets" ] && cp -a "$SOURCE_DIR/assets" "$INSTALL_DIR/" || true
  [ -f "$SOURCE_DIR/LICENSE" ] && cp -a "$SOURCE_DIR/LICENSE" "$INSTALL_DIR/" || true
fi

chown -R root:root "$INSTALL_DIR"
chmod -R go-w "$INSTALL_DIR"
chown -R "$SERVICE_USER:$SERVICE_USER" "$CFG_DIR" "$STATE_DIR"
chmod 700 "$CFG_DIR" "$CFG_DIR/tunnel" "$CFG_DIR/tunnel/profiles" "$STATE_DIR" "$STATE_DIR/media"

echo "==> [4/7] Installing locked Node dependencies (zca-js@2.4.0) & syntax check..."
(cd "$INSTALL_DIR" && npm ci --ignore-scripts --no-audit --no-fund)
node --check "$INSTALL_DIR/src/zalo-bridge.mjs" "$INSTALL_DIR/src/adapter.mjs" "$INSTALL_DIR/src/resilient-sync.mjs" "$INSTALL_DIR/src/zca-extended.mjs"
python3 -m py_compile "$INSTALL_DIR"/src/*.py

echo "==> [5/7] Generating 256-bit tokens & default configs (chmod 600)..."
if [ ! -f "$CFG_DIR/tokens" ]; then
  umask 077
  cat >"$CFG_DIR/tokens" <<EOF
INBOX_INGRESS_TOKEN=$(openssl rand -hex 32)
INBOX_REVIEW_TOKEN=$(openssl rand -hex 32)
BRIDGE_CONTROL_TOKEN=$(openssl rand -hex 32)
ZALO_MCP_ACCESS_TOKEN=$(openssl rand -hex 32)
EOF
  chown "$SERVICE_USER:$SERVICE_USER" "$CFG_DIR/tokens"
  chmod 600 "$CFG_DIR/tokens"
else
  # Backfill ZALO_MCP_ACCESS_TOKEN on upgrades from older installers
  if ! grep -q '^ZALO_MCP_ACCESS_TOKEN=' "$CFG_DIR/tokens"; then
    echo "ZALO_MCP_ACCESS_TOKEN=$(openssl rand -hex 32)" >> "$CFG_DIR/tokens"
    chown "$SERVICE_USER:$SERVICE_USER" "$CFG_DIR/tokens"
    chmod 600 "$CFG_DIR/tokens"
  fi
fi

[ -f "$CFG_DIR/policy.json" ]   || cp "$INSTALL_DIR/deploy/config/policy.json.example" "$CFG_DIR/policy.json"
[ -f "$CFG_DIR/allow.json" ]    || cp "$INSTALL_DIR/deploy/config/allow.json.example" "$CFG_DIR/allow.json"
[ -f "$CFG_DIR/doorbell.json" ] || cp "$INSTALL_DIR/deploy/config/doorbell.json.example" "$CFG_DIR/doorbell.json"
chown "$SERVICE_USER:$SERVICE_USER" "$CFG_DIR/policy.json" "$CFG_DIR/allow.json" "$CFG_DIR/doorbell.json"
chmod 600 "$CFG_DIR/policy.json" "$CFG_DIR/allow.json" "$CFG_DIR/doorbell.json"

[ -f "$CFG_DIR/tunnel/profiles/zalo-personal-readonly.yaml" ] ||
  cp "$INSTALL_DIR/deploy/tunnel/zalo-personal-readonly.yaml.example" "$CFG_DIR/tunnel/profiles/zalo-personal-readonly.yaml"
[ -f "$CFG_DIR/tunnel/profiles/zalo-personal-send.yaml" ] ||
  cp "$INSTALL_DIR/deploy/tunnel/zalo-personal-send.yaml.example" "$CFG_DIR/tunnel/profiles/zalo-personal-send.yaml"
chown -R "$SERVICE_USER:$SERVICE_USER" "$CFG_DIR/tunnel"
chmod 600 "$CFG_DIR/tunnel/profiles/"*.yaml

umask 077
cat > /etc/zalo-personal-dot/install.env <<EOF
INSTALL_DIR="${INSTALL_DIR}"
SERVICE_USER="${SERVICE_USER}"
TAILSCALE_PORT="${TAILSCALE_PORT}"
OWNER_TAILSCALE_LOGIN="${OWNER_TAILSCALE_LOGIN}"
EOF
chmod 600 /etc/zalo-personal-dot/install.env

install -m 755 "$INSTALL_DIR/deploy/zalo-dot" /usr/local/bin/zalo-dot

echo "==> [6/7] Installing systemd services & maintenance timer..."
NODE_BIN="$(command -v node)"
for f in "$INSTALL_DIR"/deploy/systemd/*.service.example "$INSTALL_DIR"/deploy/systemd/*.timer.example; do
  [ -e "$f" ] || continue
  base="$(basename "$f" .example)"
  sed \
    -e "s|User=zalo-bot|User=$SERVICE_USER|g" \
    -e "s|Group=zalo-bot|Group=$SERVICE_USER|g" \
    -e "s|/home/zalo-bot|$HOME_DIR|g" \
    -e "s|/opt/zalo-personal-dot-bridge|$INSTALL_DIR|g" \
    -e "s|/usr/bin/node|$NODE_BIN|g" \
    -e "s|OWNER_TAILSCALE_LOGIN=you@example.com|OWNER_TAILSCALE_LOGIN=$OWNER_TAILSCALE_LOGIN|g" \
    "$f" > "/etc/systemd/system/$base"
done

systemctl daemon-reload
systemctl enable --now zalo-inbox-api zalo-inbox-bridge zalo-inbox-portal zalo-inbox-maintenance.timer

if command -v tailscale >/dev/null 2>&1; then
  if tailscale status >/dev/null 2>&1; then
    tailscale serve --bg --https="$TAILSCALE_PORT" unix:/run/zalo-inbox-portal/portal.sock || true
  else
    echo "    NOTE: Tailscale is installed but not logged in yet. Run 'sudo tailscale up' then:"
    echo "          sudo tailscale serve --bg --https=${TAILSCALE_PORT} unix:/run/zalo-inbox-portal/portal.sock"
  fi
else
  echo "    NOTE: Tailscale not installed. Install Tailscale to expose Private Portal safely on tailnet."
fi

if [ "$DEPLOY_MODE" = "live" ]; then
  echo "==> [7/7] Enabling LIVE mode (Zalo access + 41 MCP tools; Kill Switch remains OFF by default)..."
  if [ "$ALLOW_ALL_THREADS" = "1" ]; then
    /usr/local/bin/zalo-dot mode live --allow-all-threads
  else
    /usr/local/bin/zalo-dot mode live
  fi
else
  echo "==> [7/7] Safe evaluation mode active (Zalo sessions and MCP personal data disabled by default)."
  echo "    When ready for personal live usage, run: sudo zalo-dot mode live"
fi

echo ""
echo "================================================================="
echo "  Zalo Personal -> ChatGPT Dot Bridge installed successfully!"
echo "================================================================="
echo "  CLI command : zalo-dot status | zalo-dot doctor | zalo-dot help"
if command -v tailscale >/dev/null 2>&1 && tailscale status >/dev/null 2>&1; then
  TS_FQDN="$(python3 -c 'import json,subprocess; d=json.loads(subprocess.check_output(["tailscale","status","--json"])); print((d.get("Self",{}).get("DNSName","") or "").rstrip("."))' 2>/dev/null || true)"
  if [ -n "$TS_FQDN" ]; then
    echo "  Portal URL  : https://${TS_FQDN}:${TAILSCALE_PORT}/"
  fi
fi
echo "  Next steps  :"
echo "    1. Open Private Portal above to scan Zalo QR & verify UID"
echo "    2. Configure MCP Tunnel: sudo zalo-dot tunnel setup-openai"
echo "    3. (Optional) Configure Gmail/Dotmail Doorbell: sudo zalo-dot doorbell setup"
echo "    4. Verify all 41 MCP tools: sudo zalo-dot doctor"
echo "================================================================="

if [ "$SKIP_DOCTOR" != "1" ]; then
  sleep 2
  /usr/local/bin/zalo-dot doctor || true
fi

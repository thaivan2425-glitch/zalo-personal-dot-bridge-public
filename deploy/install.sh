#!/usr/bin/env bash
set -euo pipefail

# One-command Ubuntu 24.04 installer for zalo-personal-dot-bridge
if [ "${EUID}" -ne 0 ]; then
  echo "Run with sudo: sudo OWNER_TAILSCALE_LOGIN=you@example.com bash deploy/install.sh"
  exit 1
fi

OWNER_TAILSCALE_LOGIN="${OWNER_TAILSCALE_LOGIN:-}"
SERVICE_USER="${SERVICE_USER:-zalo-bot}"
INSTALL_DIR="${INSTALL_DIR:-/opt/zalo-personal-dot-bridge}"
TAILSCALE_PORT="${TAILSCALE_PORT:-8452}"

if [ -z "$OWNER_TAILSCALE_LOGIN" ] || [[ "$OWNER_TAILSCALE_LOGIN" != *"@"* ]]; then
  echo "ERROR: Set OWNER_TAILSCALE_LOGIN=you@example.com before running."
  exit 1
fi

echo "==> Installing system packages (libjxl-tools, poppler-utils, python3)..."
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends libjxl-tools poppler-utils python3 curl openssl

if ! id -u "$SERVICE_USER" >/dev/null 2>&1; then
  useradd -m -s /bin/bash "$SERVICE_USER"
fi

HOME_DIR="$(getent passwd "$SERVICE_USER" | cut -d: -f6)"
CFG_DIR="$HOME_DIR/.config/zalo-personal-dot"
STATE_DIR="$HOME_DIR/.local/state/zalo-personal-dot"

if [ -e "$INSTALL_DIR" ] && { [ ! -O "$INSTALL_DIR" ] || [ -L "$INSTALL_DIR" ]; }; then
  echo "ERROR: Install into a trusted root-owned directory. Preserve existing state separately."
  exit 1
fi
install -d -o root -g root -m 755 "$INSTALL_DIR"
mkdir -p "$CFG_DIR/tunnel/profiles" "$STATE_DIR/media"
cp -a src package.json package-lock.json deploy "$INSTALL_DIR/"
chown -R root:root "$INSTALL_DIR"
chmod -R go-w "$INSTALL_DIR"
chown -R "$SERVICE_USER:$SERVICE_USER" "$CFG_DIR" "$STATE_DIR"
chmod 700 "$CFG_DIR" "$CFG_DIR/tunnel" "$CFG_DIR/tunnel/profiles" "$STATE_DIR" "$STATE_DIR/media"

echo "==> Installing locked Node dependencies (zca-js@2.4.0)..."
(cd "$INSTALL_DIR" && npm ci --ignore-scripts --no-audit --no-fund)

if [ ! -f "$CFG_DIR/tokens" ]; then
  umask 077
  cat >"$CFG_DIR/tokens" <<EOF
INBOX_INGRESS_TOKEN=$(openssl rand -hex 32)
INBOX_REVIEW_TOKEN=$(openssl rand -hex 32)
BRIDGE_CONTROL_TOKEN=$(openssl rand -hex 32)
EOF
  chown "$SERVICE_USER:$SERVICE_USER" "$CFG_DIR/tokens"
  chmod 600 "$CFG_DIR/tokens"
fi

[ -f "$CFG_DIR/policy.json" ] || cp "$INSTALL_DIR/deploy/config/policy.json.example" "$CFG_DIR/policy.json"
[ -f "$CFG_DIR/allow.json" ]  || cp "$INSTALL_DIR/deploy/config/allow.json.example" "$CFG_DIR/allow.json"
chown "$SERVICE_USER:$SERVICE_USER" "$CFG_DIR/policy.json" "$CFG_DIR/allow.json"
chmod 600 "$CFG_DIR/policy.json" "$CFG_DIR/allow.json"

[ -f "$CFG_DIR/tunnel/profiles/zalo-personal-readonly.yaml" ] ||
  cp "$INSTALL_DIR/deploy/tunnel/zalo-personal-readonly.yaml.example" "$CFG_DIR/tunnel/profiles/zalo-personal-readonly.yaml"
[ -f "$CFG_DIR/tunnel/profiles/zalo-personal-send.yaml" ] ||
  cp "$INSTALL_DIR/deploy/tunnel/zalo-personal-send.yaml.example" "$CFG_DIR/tunnel/profiles/zalo-personal-send.yaml"
chown -R "$SERVICE_USER:$SERVICE_USER" "$CFG_DIR/tunnel"
chmod 600 "$CFG_DIR/tunnel/profiles/"*.yaml

echo "==> Installing systemd units..."
for f in "$INSTALL_DIR"/deploy/systemd/*.service.example; do
  base="$(basename "$f" .example)"
  sed \
    -e "s|User=zalo-bot|User=$SERVICE_USER|g" \
    -e "s|Group=zalo-bot|Group=$SERVICE_USER|g" \
    -e "s|/home/zalo-bot|$HOME_DIR|g" \
    -e "s|/opt/zalo-personal-dot-bridge|$INSTALL_DIR|g" \
    -e "s|OWNER_TAILSCALE_LOGIN=you@example.com|OWNER_TAILSCALE_LOGIN=$OWNER_TAILSCALE_LOGIN|g" \
    "$f" > "/etc/systemd/system/$base"
done

systemctl daemon-reload
systemctl enable --now zalo-inbox-api zalo-inbox-bridge zalo-inbox-portal

if command -v tailscale >/dev/null 2>&1; then
  tailscale serve --bg --https="$TAILSCALE_PORT" unix:/run/zalo-inbox-portal/portal.sock
fi

echo "==> Private portal configured on port :$TAILSCALE_PORT."
echo "==> Zalo sessions and MCP data access are disabled by default. See SECURITY.md before enabling them."

#!/usr/bin/env bash
# Oracle Cloud Always Free (Ubuntu 22.04/24.04, ARM64) setup for stream-clipper.
# Run on the VM after copying the project to /opt/stream-clipper:
#   sudo bash deploy/oracle_setup.sh
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/stream-clipper}"
APP_USER="${APP_USER:-clipper}"
ENV_FILE="/etc/stream-clipper.env"

if [[ ! -d "$APP_DIR" ]]; then
  echo "Project not found at $APP_DIR" >&2
  exit 1
fi

echo "[1/6] packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y ffmpeg python3 python3-venv python3-pip git curl

echo "[2/6] swap (2G, only if missing)"
if ! swapon --show | grep -q .; then
  fallocate -l 2G /swapfile || dd if=/dev/zero of=/swapfile bs=1M count=2048
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  grep -q '/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "[3/6] user + venv"
id -u "$APP_USER" >/dev/null 2>&1 || useradd -m -s /bin/bash "$APP_USER"
chown -R "$APP_USER:$APP_USER" "$APP_DIR"
sudo -u "$APP_USER" python3 -m venv "$APP_DIR/.venv"
sudo -u "$APP_USER" "$APP_DIR/.venv/bin/pip" install --upgrade pip
sudo -u "$APP_USER" "$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/requirements.txt" requests

echo "[4/6] env file"
if [[ ! -f "$ENV_FILE" ]]; then
  cat > "$ENV_FILE" <<'EOF'
TELEGRAM_BOT_TOKEN=
TELEGRAM_ALLOWED_IDS=
EOF
  chmod 600 "$ENV_FILE"
  echo "Fill $ENV_FILE with the bot token and your Telegram id."
fi

echo "[5/6] systemd"
install -m 644 "$APP_DIR/deploy/stream-clipper-bot.service" /etc/systemd/system/stream-clipper-bot.service
systemctl daemon-reload
systemctl enable stream-clipper-bot.service
systemctl restart stream-clipper-bot.service

echo "[6/6] status"
systemctl --no-pager --full status stream-clipper-bot.service || true
echo
echo "Logs: journalctl -u stream-clipper-bot -f"
echo "ffmpeg: $(ffmpeg -version | head -n1)"

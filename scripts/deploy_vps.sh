#!/usr/bin/env bash
# ============================================================================
# AI Study Assistant — one-shot VPS deployment script
#
# Запускается на удалённом сервере. Делает следующее:
#   1. Ставит python3.11 + venv + git
#   2. Клонирует репо в /opt/aistudyassistant
#   3. Создаёт venv и ставит зависимости
#   4. Создаёт .env шаблон (если ещё нет)
#   5. Регистрирует systemd-сервис aistudyassistant.service
#
# ВЫЗОВ С ЛОКАЛЬНОЙ МАШИНЫ:
#   ssh root@SERVER 'bash -s' < scripts/deploy_vps.sh
#
# После завершения нужно вручную:
#   1. Открыть /opt/aistudyassistant/.env и вписать TELEGRAM_BOT_TOKEN и ANTHROPIC_API_KEY
#   2. systemctl start aistudyassistant && systemctl status aistudyassistant
#   3. journalctl -fu aistudyassistant   (логи в реальном времени)
# ============================================================================
set -euo pipefail

REPO_URL="https://github.com/Dembayev/AiStudyAssistant.git"
APP_DIR="/opt/aistudyassistant"
APP_USER="aistudy"
SERVICE_NAME="aistudyassistant"
PYTHON_BIN="python3.11"

echo "==> [1/6] Обновляем apt и ставим базовые зависимости"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq software-properties-common ca-certificates curl git
# python3.11 на Ubuntu 22.04 — из deadsnakes PPA
if ! command -v $PYTHON_BIN >/dev/null 2>&1; then
  add-apt-repository -y ppa:deadsnakes/ppa
  apt-get update -qq
  apt-get install -y -qq python3.11 python3.11-venv python3.11-dev
else
  apt-get install -y -qq python3.11-venv python3.11-dev || true
fi

echo "==> [2/6] Создаём пользователя $APP_USER"
if ! id "$APP_USER" >/dev/null 2>&1; then
  useradd --system --create-home --shell /bin/bash "$APP_USER"
fi

echo "==> [3/6] Клонируем / обновляем репо в $APP_DIR"
if [ -d "$APP_DIR/.git" ]; then
  git -C "$APP_DIR" fetch --depth 1 origin main
  git -C "$APP_DIR" reset --hard origin/main
else
  git clone --depth 1 "$REPO_URL" "$APP_DIR"
fi
chown -R "$APP_USER:$APP_USER" "$APP_DIR"

echo "==> [4/6] venv + dependencies"
sudo -u "$APP_USER" bash <<'INNER'
set -euo pipefail
cd /opt/aistudyassistant
if [ ! -d ".venv" ]; then
  python3.11 -m venv .venv
fi
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -r requirements.txt
INNER

echo "==> [5/6] .env шаблон"
if [ ! -f "$APP_DIR/.env" ]; then
  cp "$APP_DIR/.env.example" "$APP_DIR/.env"
  chown "$APP_USER:$APP_USER" "$APP_DIR/.env"
  chmod 600 "$APP_DIR/.env"
  echo "    .env создан из шаблона. Заполни TELEGRAM_BOT_TOKEN и ANTHROPIC_API_KEY."
else
  echo "    .env уже существует — не трогаю."
fi

echo "==> [6/6] systemd unit"
cat > "/etc/systemd/system/${SERVICE_NAME}.service" <<UNIT
[Unit]
Description=AI Study Assistant Telegram Bot
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=${APP_USER}
WorkingDirectory=${APP_DIR}
EnvironmentFile=${APP_DIR}/.env
ExecStart=${APP_DIR}/.venv/bin/python -u main.py
Restart=on-failure
RestartSec=5s
StandardOutput=journal
StandardError=journal

# базовые харднинги
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=full
ProtectHome=yes
ReadWritePaths=${APP_DIR}

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
systemctl enable "${SERVICE_NAME}.service"

echo ""
echo "============================================================================"
echo "✅ Установка завершена."
echo ""
echo "Дальше ВРУЧНУЮ:"
echo "  1. nano $APP_DIR/.env      — вписать TELEGRAM_BOT_TOKEN и ANTHROPIC_API_KEY"
echo "  2. systemctl start $SERVICE_NAME"
echo "  3. systemctl status $SERVICE_NAME"
echo "  4. journalctl -fu $SERVICE_NAME   (логи)"
echo ""
echo "Для обновления кода с GitHub:"
echo "  cd $APP_DIR && git pull && systemctl restart $SERVICE_NAME"
echo "============================================================================"

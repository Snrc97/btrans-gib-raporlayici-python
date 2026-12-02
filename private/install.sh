#!/usr/bin/env bash
#
# btrans-portal — BTRANS portal otomasyonu kurulumu.
#
# Kullanım (root):   bash /www/wwwroot/btrans-portal/private/install.sh
# Kullanıcı seçmek:  WEB_USER=www bash .../install.sh
#
set -euo pipefail

APP_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV="$APP_ROOT/private/.venv"
BROWSERS="$APP_ROOT/storage/browsers"
PORTAL="$APP_ROOT/storage/portal"
WEB_USER="${WEB_USER:-www}"
PYTHON_BIN="${PYTHON_BIN:-python3}"

if ! "$PYTHON_BIN" -m venv "$VENV" 2>/dev/null; then
    echo "HATA: python venv oluşturulamadı."
    echo "Debian/Ubuntu: apt-get install -y python3-venv python3-pip"
    exit 1
fi

"$VENV/bin/pip" install --upgrade pip -q
"$VENV/bin/pip" install -r "$APP_ROOT/private/requirements.txt"

install -d -m 755 "$PORTAL" "$PORTAL/payloads" "$BROWSERS"

if [ "$(id -u)" -eq 0 ]; then
    chown -R "$WEB_USER:$WEB_USER" "$APP_ROOT/storage"
    # Sistem kütüphaneleri root olarak kurulur; tarayıcı www kullanıcısına kurulur.
    "$VENV/bin/playwright" install-deps chromium
    runuser -u "$WEB_USER" -- env PLAYWRIGHT_BROWSERS_PATH="$BROWSERS" HOME="$PORTAL" \
        "$VENV/bin/playwright" install chromium
    chown -R "$WEB_USER:$WEB_USER" "$VENV" "$BROWSERS" "$PORTAL"
else
    PLAYWRIGHT_BROWSERS_PATH="$BROWSERS" "$VENV/bin/playwright" install chromium
fi

"$VENV/bin/python" -c "import lxml, playwright; print('BTRANS portal Python hazır:', '$VENV')"

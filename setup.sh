#!/bin/sh
export PATH="/opt/bin:/opt/sbin:$PATH"
BOT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$BOT_DIR" || exit 1

echo "=== Установка ASSISTbot в $BOT_DIR ==="

if command -v opkg >/dev/null 2>&1; then
    opkg update
    for pkg in python3 python3-sqlite3 python3-openssl ca-certificates git git-http; do
        opkg install "$pkg" >/dev/null 2>&1 || true
    done
fi

PYTHON_BIN="$(command -v python3)"
[ -z "$PYTHON_BIN" ] && echo "[Ошибка] python3 не найден. Установите Entware на USB/SSD." && exit 1

mkdir -p "$BOT_DIR/logs" "$BOT_DIR/backups" "$BOT_DIR/vault" "$BOT_DIR/addons" "$BOT_DIR/scripts"
chmod +x "$BOT_DIR"/*.sh "$BOT_DIR"/*.py 2>/dev/null || true

if [ ! -f "$BOT_DIR/config.json" ]; then
    printf "OpenRouter API Key (sk-or-v1-...): " && read -r OR_KEY
    printf "URL VoceChat [http://127.0.0.1:3000]: " && read -r VC_URL
    [ -z "$VC_URL" ] && VC_URL="http://127.0.0.1:3000"
    printf "API-токен бота VoceChat: " && read -r VC_KEY
    printf "Модель [google/gemini-2.5-flash]: " && read -r AI_MODEL
    [ -z "$AI_MODEL" ] && AI_MODEL="google/gemini-2.5-flash"

    "$PYTHON_BIN" -c 'import json,sys; json.dump({"openrouter_api_key":sys.argv[2].strip(),"vocechat_url":sys.argv[3].strip(),"vocechat_api_key":sys.argv[4].strip(),"model":sys.argv[5].strip()},open(sys.argv[1],"w",encoding="utf-8"),indent=2,ensure_ascii=False)' "$BOT_DIR/config.json" "$OR_KEY" "$VC_URL" "$VC_KEY" "$AI_MODEL"
    chmod 600 "$BOT_DIR/config.json"
fi

if [ -d "/opt/etc/init.d" ]; then
    INIT_SCRIPT="/opt/etc/init.d/S99aibot"
    printf '#!/bin/sh\nexport PATH="/opt/bin:/opt/sbin:$PATH"\nBOT_DIR="%s"\ncase "$1" in\n  start) ps w | grep -v grep | grep -q "$BOT_DIR/router_bot.py" || nohup "$BOT_DIR/bot_watchdog.sh" >/dev/null 2>&1 & ;;\n  stop) kill $(ps w | grep "[b]ot_watchdog.sh" | awk \047{print $1}\047) $(ps w | grep "[r]outer_bot.py" | awk \047{print $1}\047) 2>/dev/null || true ;;\n  restart) "$0" stop; sleep 2; "$0" start ;;\n  *) echo "Usage: $0 {start|stop|restart}" ;;\nesac\n' "$BOT_DIR" > "$INIT_SCRIPT"
    chmod +x "$INIT_SCRIPT"
fi

kill $(ps w | grep "[r]outer_bot.py" | awk '{print $1}') 2>/dev/null || true
sleep 1
nohup "$BOT_DIR/bot_watchdog.sh" >/dev/null 2>&1 &
sleep 2
ps w | grep -v grep | grep -q "router_bot.py" && echo "[OK] ASSISTbot запущен" || echo "[!] Проверьте error_log.txt"

mkdir -p "$BOT_DIR/logs"
[ -e "$BOT_DIR/patrol.log" ] || ln -s logs/patrol.log "$BOT_DIR/patrol.log"

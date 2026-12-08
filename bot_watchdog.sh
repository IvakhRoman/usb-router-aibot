#!/bin/sh
BOT_DIR="$(cd "$(dirname "$0")" && pwd)"
SSD_DIR="$(dirname "$BOT_DIR")"
trap '' HUP
export GOMEMLIMIT=64MiB
DIR="${BOT_DIR}"
TICK=0
while true; do
    if ! ps w | grep -q "[r]outer_bot.py"; then
        if ! /opt/bin/python3 -m py_compile "$DIR/mem_ext.py" "$DIR/router_bot.py" 2>/dev/null; then
            [ -f "$DIR/backups/mem_ext.py.last_good" ] && cp -f "$DIR/backups/mem_ext.py.last_good" "$DIR/mem_ext.py"
        else
            cp -f "$DIR/mem_ext.py" "$DIR/backups/mem_ext.py.last_good"
        fi
        /opt/bin/python3 "$DIR/router_bot.py" </dev/null >>"$DIR/logs/bot.log" 2>&1 &
    fi
    if ! ps w | grep -q "[f]ilebrowser"; then
        ${SSD_DIR}/filebrowser/filebrowser -a 0.0.0.0 -p 8095 -b /files -r ${SSD_DIR} -d ${SSD_DIR}/filebrowser/filebrowser.db </dev/null >${SSD_DIR}/filebrowser/fb.log 2>&1 &
    fi
    TICK=$((TICK + 1))
    if [ "$TICK" -eq 6 ] || [ "$TICK" -ge 360 ]; then
        /opt/bin/python3 "$DIR/scripts/hourly_patrol.py" </dev/null >/dev/null 2>&1 &
        [ "$TICK" -ge 360 ] && TICK=0
    fi
    sleep 10
done

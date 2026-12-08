#!/bin/sh
export PATH="/opt/bin:/opt/sbin:$PATH"

BOT_DIR="$(cd "$(dirname "$0")" && pwd)"
SSD_DIR="$(dirname "$BOT_DIR")"
ARCH_RAW="$(uname -m)"

case "$ARCH_RAW" in
    aarch64|arm64) ARCH="arm64"; VC_PAT="aarch64-unknown-linux-musl"; TS_PAT="TorrServer-linux-arm64"; FB_PAT="linux-arm64-filebrowser.tar.gz" ;;
    armv7l|armv7)  ARCH="armv7"; VC_PAT="armv7-unknown-linux-musleabihf"; TS_PAT="TorrServer-linux-arm7"; FB_PAT="linux-armv7-filebrowser.tar.gz" ;;
    x86_64)        ARCH="amd64"; VC_PAT="x86_64-unknown-linux-musl"; TS_PAT="TorrServer-linux-amd64"; FB_PAT="linux-amd64-filebrowser.tar.gz" ;;
    *) echo "[Ошибка] Неподдерживаемая архитектура: $ARCH_RAW"; exit 1 ;;
esac

echo "=== Полная установка стека ASSISTbot на $SSD_DIR ($ARCH_RAW) ==="

# 1. Базовые пакеты Entware / OpenWrt
if command -v opkg >/dev/null 2>&1; then
    echo "[1/5] Установка системных пакетов..."
    opkg update
    for pkg in python3 python3-sqlite3 python3-openssl ca-certificates git git-http curl tar unzip nginx-ssl; do
        opkg install "$pkg" >/dev/null 2>&1 || true
    done
fi

PYTHON_BIN="$(command -v python3)"
[ -z "$PYTHON_BIN" ] && echo "[Ошибка] python3 не найден. Установите Entware на USB/SSD." && exit 1

# 2. Функция загрузки свежих бинарников с GitHub Releases
dl_github_bin() {
    "$PYTHON_BIN" - "$1" "$2" "$3" << 'PYEOF'
import json, os, shutil, sys, tarfile, urllib.request, zipfile

repo, pattern, out_bin = sys.argv[1], sys.argv[2].lower(), sys.argv[3]
req = urllib.request.Request(
    f"https://api.github.com/repos/{repo}/releases/latest",
    headers={"User-Agent": "ASSISTbot-Full-Installer"}
)
data = json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8"))
url, fname = "", ""
for asset in data.get("assets", []):
    name = asset.get("name", "")
    if pattern in name.lower() and not name.lower().endswith((".sha256", ".md5", ".sig")):
        url, fname = asset["browser_download_url"], name
        break

if not url:
    sys.exit(1)

os.makedirs(os.path.dirname(out_bin), exist_ok=True)
tmp_file = out_bin + ".dl"
urllib.request.urlretrieve(url, tmp_file)
target_name = os.path.basename(out_bin)

if fname.endswith((".tar.gz", ".tgz")):
    with tarfile.open(tmp_file, "r:gz") as tf:
        for m in tf.getmembers():
            if m.isfile() and os.path.basename(m.name) == target_name:
                with tf.extractfile(m) as src, open(out_bin, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                break
    os.remove(tmp_file)
elif fname.endswith(".zip"):
    with zipfile.ZipFile(tmp_file, "r") as zf:
        for m in zf.namelist():
            if os.path.basename(m) == target_name:
                with zf.open(m) as src, open(out_bin, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                break
    os.remove(tmp_file)
else:
    os.replace(tmp_file, out_bin)

os.chmod(out_bin, 0o755)
PYEOF
}

# 2.5. Автонастройка файла подкачки (Swap) при наличии места на накопителе
if [ "$(awk 'NR>1 {c++} END {print c+0}' /proc/swaps 2>/dev/null)" -eq 0 ]; then
    FREE_MB="$(df -m "$SSD_DIR" 2>/dev/null | awk 'NR==2 {print $4+0}')"
    SWAP_MB=0
    [ "$FREE_MB" -ge 20480 ] && SWAP_MB=4096
    [ "$SWAP_MB" -eq 0 ] && [ "$FREE_MB" -ge 10240 ] && SWAP_MB=2048
    if [ "$SWAP_MB" -gt 0 ]; then
        echo "[+] Создание файла подкачки ${SWAP_MB} МБ ($SSD_DIR/myswap.swp)..."
        if [ ! -f "$SSD_DIR/myswap.swp" ]; then
            dd if=/dev/zero of="$SSD_DIR/myswap.swp" bs=1M count="$SWAP_MB" >/dev/null 2>&1
            chmod 0600 "$SSD_DIR/myswap.swp"
            mkswap "$SSD_DIR/myswap.swp" >/dev/null 2>&1
        fi
        swapon "$SSD_DIR/myswap.swp" 2>/dev/null && [ -w /proc/sys/vm/swappiness ] && echo 10 > /proc/sys/vm/swappiness
        if [ -d "/jffs" ] || mkdir -p /jffs/scripts 2>/dev/null; then
            mkdir -p /jffs/scripts
            [ -f /jffs/scripts/post-mount ] || printf '#!/bin/sh\n' > /jffs/scripts/post-mount
            grep -q "myswap.swp" /jffs/scripts/post-mount || printf '\n[ -f "$1/myswap.swp" ] && swapon "$1/myswap.swp" && echo 10 > /proc/sys/vm/swappiness\n' >> /jffs/scripts/post-mount
            chmod 0755 /jffs/scripts/post-mount
            if command -v nvram >/dev/null 2>&1 && [ "$(nvram get jffs2_scripts)" != "1" ]; then
                nvram set jffs2_scripts=1 && nvram commit
            fi
        fi
    else
        echo "[!] Пропуск создания Swap: на $SSD_DIR свободно ${FREE_MB} МБ (нужно >= 10240 МБ)"
    fi
fi

# 3. Установка VoceChat (3000), TorrServer (8090) и FileBrowser (8095)
echo "[2/5] Загрузка VoceChat, TorrServer и FileBrowser..."
mkdir -p "$SSD_DIR/vocechat" "$SSD_DIR/torrserver" "$SSD_DIR/filebrowser"

[ ! -x "$SSD_DIR/vocechat/vocechat-server" ] && {
    dl_github_bin "Privoce/vocechat-server-rust" "$VC_PAT" "$SSD_DIR/vocechat/vocechat-server" \
        && echo "  + VoceChat установлен" || echo "  ! Не удалось скачать VoceChat"
}

[ ! -x "$SSD_DIR/torrserver/TorrServer" ] && {
    dl_github_bin "YouROK/TorrServer" "$TS_PAT" "$SSD_DIR/torrserver/TorrServer" \
        && echo "  + TorrServer установлен" || echo "  ! Не удалось скачать TorrServer"
}

[ ! -x "$SSD_DIR/filebrowser/filebrowser" ] && {
    dl_github_bin "filebrowser/filebrowser" "$FB_PAT" "$SSD_DIR/filebrowser/filebrowser" \
        && echo "  + FileBrowser установлен" || echo "  ! Не удалось скачать FileBrowser"
}

if [ -x "$SSD_DIR/filebrowser/filebrowser" ] && [ ! -f "$SSD_DIR/filebrowser/filebrowser.db" ]; then
    "$SSD_DIR/filebrowser/filebrowser" config init -d "$SSD_DIR/filebrowser/filebrowser.db" -a 0.0.0.0 -p 8095 -r "$SSD_DIR" >/dev/null 2>&1
    "$SSD_DIR/filebrowser/filebrowser" users add admin admin12345 -d "$SSD_DIR/filebrowser/filebrowser.db" --perm.admin >/dev/null 2>&1
    echo "  + FileBrowser настроен (порт 8095, вход: admin / admin12345)"
fi

# 3.5. Настройка обратного прокси Nginx (порт 8088, без конфликта с веб-UI роутера на порту 80)
if command -v nginx >/dev/null 2>&1 || [ -x /opt/sbin/nginx ]; then
    echo "[+] Настройка обратного прокси Nginx (порт 8088)..."
    mkdir -p /opt/etc/nginx /opt/var/log/nginx
    [ -f /opt/etc/nginx/nginx.conf ] && [ ! -f /opt/etc/nginx/nginx.conf.orig ] && cp /opt/etc/nginx/nginx.conf /opt/etc/nginx/nginx.conf.orig
    cat << 'NGXEOF' > /opt/etc/nginx/nginx.conf
worker_processes 1;

events {
    worker_connections 512;
}

http {
    include       mime.types;
    default_type  application/octet-stream;
    sendfile      on;
    keepalive_timeout 65;
    client_max_body_size 0;

    map $http_upgrade $connection_upgrade {
        default upgrade;
        ''      close;
    }

    server {
        listen 8088;
        server_name _;

        # VoceChat (основной интерфейс + WebSocket)
        location / {
            proxy_pass http://127.0.0.1:3000;
            proxy_http_version 1.1;
            proxy_set_header Upgrade $http_upgrade;
            proxy_set_header Connection $connection_upgrade;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_read_timeout 86400s;
        }

        # TorrServer
        location /torrserver/ {
            proxy_pass http://127.0.0.1:8090/;
            proxy_http_version 1.1;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
        }

        # FileBrowser
        location /files/ {
            proxy_pass http://127.0.0.1:8095/;
            proxy_http_version 1.1;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
        }
    }
}
NGXEOF
    if nginx -t >/dev/null 2>&1; then
        [ -x /opt/etc/init.d/S80nginx ] && /opt/etc/init.d/S80nginx restart >/dev/null 2>&1 || true
        echo "  + Nginx настроен и проверен (порт 8088)"
    else
        echo "  ! Ошибка конфигурации Nginx, восстановлен исходный nginx.conf"
        [ -f /opt/etc/nginx/nginx.conf.orig ] && cp /opt/etc/nginx/nginx.conf.orig /opt/etc/nginx/nginx.conf
    fi
fi

# 4. Создание общего скрипта запуска и служб /opt/etc/init.d
echo "[3/5] Настройка автозапуска служб..."
cat << STARTEOF > "$SSD_DIR/start_stack.sh"
#!/bin/sh
export PATH="/opt/bin:/opt/sbin:\$PATH"
SSD_DIR="$SSD_DIR"

if [ -x "\$SSD_DIR/vocechat/vocechat-server" ] && ! ps w | grep -v grep | grep -q "vocechat-server"; then
    (cd "\$SSD_DIR/vocechat" && nohup ./vocechat-server >/dev/null 2>&1 &)
fi

if [ -x "\$SSD_DIR/torrserver/TorrServer" ] && ! ps w | grep -v grep | grep -q "TorrServer"; then
    nohup "\$SSD_DIR/torrserver/TorrServer" --port 8090 --path "\$SSD_DIR/torrserver" >/dev/null 2>&1 &
fi

if [ -x "\$SSD_DIR/filebrowser/filebrowser" ] && ! ps w | grep -v grep | grep -q "filebrowser"; then
    nohup "\$SSD_DIR/filebrowser/filebrowser" -d "\$SSD_DIR/filebrowser/filebrowser.db" >/dev/null 2>&1 &
fi
STARTEOF
chmod +x "$SSD_DIR/start_stack.sh"

if [ -d "/opt/etc/init.d" ]; then
    printf '#!/bin/sh\ncase "$1" in\n  start) "%s/start_stack.sh" ;;\n  stop) killall vocechat-server TorrServer filebrowser 2>/dev/null || true ;;\n  restart) "$0" stop; sleep 2; "$0" start ;;\nesac\n' "$SSD_DIR" > /opt/etc/init.d/S90routerstack
    chmod +x /opt/etc/init.d/S90routerstack
fi

sh "$SSD_DIR/start_stack.sh"
sleep 2

# 5. Пауза для создания бота в VoceChat и запуск setup.sh
echo "[4/5] Службы запущены:"
echo "  - Nginx Proxy: http://IP_роутера:8088 (единый вход с WebSocket)"
echo "  - VoceChat:    http://IP_роутера:3000"
echo "  - TorrServer:  http://IP_роутера:8090"
echo "  - FileBrowser: http://IP_роутера:8095 (логин: admin, пароль: admin12345)"
if [ ! -f "$BOT_DIR/config.json" ]; then
    echo ""
    echo "Откройте VoceChat в браузере, создайте администратора и бота в Settings -> Bots."
    printf "Когда скопируете токен бота VoceChat и ключ OpenRouter, нажмите Enter..."
    read -r _
fi

echo "[5/5] Настройка и запуск ASSISTbot..."
sh "$BOT_DIR/setup.sh"

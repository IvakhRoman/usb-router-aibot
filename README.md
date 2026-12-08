# ASSISTbot — Универсальный стек ИИ-ассистента для роутеров с USB/SSD

Полный автономный комплект для любого роутера с подключённым внешним накопителем (формат `ext4`) и средой **Entware** или **OpenWrt** (`aarch64` / `armv7`). При генерации кода и фоновой самоэволюции (`idle_evolve.py`) бот использует **правила Андрея Карпаты (`SKILLS.md` / Karpathy Guidelines)** — минимализм, хирургические правки только нужных строк, отказ от внешних зависимостей и обязательную проверку синтаксиса перед сохранением.

## Вариант 1: Установка полного стека одной командой (ASSISTbot + VoceChat + TorrServer + FileBrowser)

Подходит для роутеров с настроенным Entware/OpenWrt «с нуля». Скрипт сам определит подключённый USB/SSD, установит зависимости, загрузит чистые бинарники всех служб без личных данных и настроит автозапуск:

    opkg update && opkg install git-http ca-certificates; USB_DIR=$(awk '$2 ~ /^\/(tmp\/)?mnt\// {print $2; exit}' /proc/mounts); [ -z "$USB_DIR" ] && USB_DIR="/opt"; git clone https://github.com/IvakhRoman/usb-router-aibot.git "$USB_DIR/aibot" && sh "$USB_DIR/aibot/setup_full.sh"

После установки на роутере поднимаются сервисы:
* **VoceChat** — порт `3000` (веб-чат и API для бота)
* **TorrServer** — порт `8090` (стриминг торрентов для ТВ)
* **FileBrowser** — порт `8095` (веб-менеджер файлов SSD, начальный вход `admin` / `admin12345`)
* **ASSISTbot** — фоновый самоэволюционирующий ИИ-ассистент с правилами `SKILLS.md` (Karpathy Guidelines)

## Вариант 2: Установка только ASSISTbot (если VoceChat уже установлен)

    opkg update && opkg install git-http ca-certificates; USB_DIR=$(awk '$2 ~ /^\/(tmp\/)?mnt\// {print $2; exit}' /proc/mounts); [ -z "$USB_DIR" ] && USB_DIR="/opt"; git clone https://github.com/IvakhRoman/usb-router-aibot.git "$USB_DIR/aibot" && sh "$USB_DIR/aibot/setup.sh"

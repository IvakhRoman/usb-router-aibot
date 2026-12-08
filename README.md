# ASSISTbot — Универсальный стек ИИ-ассистента для роутеров с USB/SSD

> **Навигация:** Универсальный установщик для роутеров с Entware/OpenWrt (`aarch64` / `armv7` / `x86_64`). Основная ветка разработки и тестов под ASUS RT-BE92U ведётся в **[asus-rt-be92u-aibot](https://github.com/IvakhRoman/asus-rt-be92u-aibot)**.

Полный автономный комплект для любого роутера с подключённым внешним накопителем (формат `ext4`) и средой **Entware** или **OpenWrt** (`aarch64` / `armv7`). При генерации кода и фоновой самоэволюции (`idle_evolve.py`) бот использует **правила Андрея Карпаты (`SKILLS.md` / Karpathy Guidelines)** — минимализм, хирургические правки только нужных строк, отказ от внешних зависимостей и обязательную проверку синтаксиса перед сохранением.
## Вариант 1: Установка полного стека одной командой (Nginx + ASSISTbot + VoceChat + TorrServer + FileBrowser)
Подходит для роутеров с настроенным Entware/OpenWrt «с нуля». Скрипт сам определит подключённый USB/SSD, установит зависимости, создаст файл подкачки **Swap** (2–4 ГБ при наличии свободного места на диске с автозапуском в `/jffs/scripts/post-mount`), загрузит чистые бинарники всех служб без личных данных и настроит автозапуск:
    opkg update && opkg install git-http ca-certificates; USB_DIR=$(awk '$2 ~ /^\/(tmp\/)?mnt\// {print $2; exit}' /proc/mounts); [ -z "$USB_DIR" ] && USB_DIR="/opt"; git clone https://github.com/IvakhRoman/usb-router-aibot.git "$USB_DIR/aibot" && sh "$USB_DIR/aibot/setup_full.sh"
После установки на роутере поднимаются сервисы и модули:
* **Nginx** — обратный прокси и веб-сервер (Entware, порт `8088` с поддержкой WebSocket)
* **VoceChat** — порт `3000` (веб-чат и API для бота)
* **TorrServer** — порт `8090` (стриминг торрентов для ТВ)
* **FileBrowser** — порт `8095` (веб-менеджер файлов SSD, начальный вход `admin` / `admin12345`)
* **ASSISTbot** — фоновый самоэволюционирующий ИИ-ассистент с правилами `SKILLS.md` (Karpathy Guidelines), мониторингом ОЗУ и **Swap**, локальным чтением `syslog.log`, детальным логированием вебхуков и ежечасным автопатрулём (`logs/patrol.log`)
## Вариант 2: Установка только ASSISTbot (если VoceChat уже установлен)
    opkg update && opkg install git-http ca-certificates; USB_DIR=$(awk '$2 ~ /^\/(tmp\/)?mnt\// {print $2; exit}' /proc/mounts); [ -z "$USB_DIR" ] && USB_DIR="/opt"; git clone https://github.com/IvakhRoman/usb-router-aibot.git "$USB_DIR/aibot" && sh "$USB_DIR/aibot/setup.sh"
## Ключевые возможности и команды
* **Контроль ресурсов (`система`, `железо`):** температура CPU, загрузка процессора, свободная ОЗУ и занятый объём **Swap** (МБ и %), статус и PID всех запущенных служб.
* **Системный журнал и вебхуки (`системный лог`, `лог патруля`):** чтение `/tmp/syslog.log` за `0 токенов` с фильтрацией шума `kernel: DROP`, ежечасный контроль служб и заполнения Swap (уведомление в чат при ≥ 80%) с ротацией `logs/patrol.log` до 2000 строк.
* **Автоподкачка (Swap):** автоматическое создание `myswap.swp` в `setup_full.sh` при наличии свободного места (`4 ГБ` при ≥ 20 ГБ свободно или `2 ГБ` при ≥ 10 ГБ), установка `vm.swappiness=10` и прописывание автоподключения в `/jffs/scripts/post-mount`.
* **Медиа и ИИ:** поиск раздач, управление пулом фильмов в TorrServer (`8090`) и диалоги через OpenRouter API с долговременной памятью (`brain.db`).

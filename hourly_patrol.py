import os as _os
_BOT_DIR = _os.path.dirname(_os.path.abspath(__file__))
_SSD_DIR = _os.path.dirname(_BOT_DIR)
import datetime, os, py_compile, shutil, subprocess, time, urllib.request

BASE_DIR = f"{_BOT_DIR}"
BOT_PY = os.path.join(BASE_DIR, "router_bot.py")
LAST_GOOD = os.path.join(BASE_DIR, "backups", "router_bot.py.last_good")
BOT_LOG = os.path.join(BASE_DIR, "bot.log")
PATROL_LOG = os.path.join(BASE_DIR, "patrol.log")


def log_msg(text):
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {text}\n"
    try:
        with open(PATROL_LOG, "a", encoding="utf-8") as log_file:
            log_file.write(line)
    except Exception as e:
        print(f"Ошибка записи в лог: {e}")


def check_http(url, timeout=4):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def restart_bot():
    subprocess.run("pkill -f router_bot.py", shell=True)
    time.sleep(1)
    subprocess.Popen(
        ["/opt/bin/python3", "-u", BOT_PY],
        stdin=subprocess.DEVNULL,
        stdout=open(BOT_LOG, "a", encoding="utf-8"),
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    time.sleep(3)


def main():
    if check_http("http://127.0.0.1:8096/"):
        vc = "OK" if check_http("http://127.0.0.1:3000/") else "DOWN"
        ts = "OK" if check_http("http://127.0.0.1:8090/") else "DOWN"
        log_msg(f"OK: bot:8096=UP, vocechat:3000={vc}, torrserver:8090={ts}")
        return

    log_msg("WARN: bot:8096 не отвечает, запускаю восстановление...")
    try:
        py_compile.compile(BOT_PY, doraise=True)
    except Exception as e:
        if os.path.isfile(LAST_GOOD):
            shutil.copy2(LAST_GOOD, BOT_PY)
            log_msg(f"ROLLBACK: ошибка синтаксиса ({e}), восстановлен last_good")

    restart_bot()
    if check_http("http://127.0.0.1:8096/"):
        log_msg("HEALED: router_bot.py успешно перезапущен")
        return

    if os.path.isfile(LAST_GOOD):
        shutil.copy2(LAST_GOOD, BOT_PY)
        log_msg("ROLLBACK: бот не поднялся после рестарта, откат на last_good")
        restart_bot()
        if check_http("http://127.0.0.1:8096/"):
            log_msg("HEALED: бот восстановлен после отката на last_good")
            return

    log_msg("ERROR: не удалось поднять router_bot.py")


if __name__ == "__main__":
    main()
import os as _os
_BOT_DIR = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_SSD_DIR = _os.path.dirname(_BOT_DIR)
import datetime

TRIGGERS = ["log_error"]
LOG_FILE = f"{_BOT_DIR}/error_log.txt"


def log_error(err):
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"[{ts}] {err}\n")


def handle(text, cfg=None):
    log_error(text)
    return "Ошибка записана в лог на SSD."

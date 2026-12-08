import os as _os
_BOT_DIR = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_SSD_DIR = _os.path.dirname(_BOT_DIR)
import json
import re
import urllib.request

TRIGGERS = ["чистка тв", "очистить тв", "ротация тв"]
AUTO_DB = f"{_BOT_DIR}/ts_auto.json"
TS_URL = "http://127.0.0.1:8090/torrents"


def handle(text, cfg=None):
    m = re.search(r"\b(\d{1,3})\b", text)
    limit = max(5, int(m.group(1))) if m else 60
    try:
        auto_hashes = json.load(open(AUTO_DB, encoding="utf-8"))
        if not isinstance(auto_hashes, list):
            auto_hashes = []
    except Exception:
        auto_hashes = []

    req_l = urllib.request.Request(
        TS_URL,
        data=json.dumps({"action": "list"}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req_l, timeout=5) as r:
        existing = json.loads(r.read().decode("utf-8") or "[]")
    ex_hashes = {str(x.get("hash", "")).lower() for x in existing if isinstance(x, dict)}

    removed = 0
    while len(auto_hashes) > limit:
        old_h = auto_hashes.pop(0)
        if old_h in ex_hashes:
            req_r = urllib.request.Request(
                TS_URL,
                data=json.dumps({"action": "rem", "hash": old_h}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req_r, timeout=5) as r:
                r.read()
            removed += 1

    json.dump(auto_hashes, open(AUTO_DB, "w", encoding="utf-8"), indent=2)
    return f"🧹 Ротация завершена (лимит `{limit}`): удалено `{removed}`, в авто-пуле осталось `{len(auto_hashes)}`."

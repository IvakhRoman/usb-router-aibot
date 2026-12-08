import json
import urllib.request

TRIGGERS = ["тв список", "список тв", "торренты"]


def _fmt_gb(b):
    if not b or b <= 0:
        return "?"
    gb = b / (1024 ** 3)
    return f"{gb:.1f} ГБ" if gb >= 1 else f"{b / (1024 ** 2):.0f} МБ"


def handle(text, cfg=None):
    req = urllib.request.Request(
        "http://127.0.0.1:8090/torrents",
        data=json.dumps({"action": "list"}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5) as r:
        items = json.loads(r.read().decode("utf-8") or "[]")
    if not items:
        return "В TorrServer сейчас пусто."
    lines = [f"📺 **Раздачи на ТВ ({len(items)} / 60):**"]
    for i, it in enumerate(items[:35], 1):
        title = (it.get("title") or "Без названия").strip()
        sz = _fmt_gb(it.get("torrent_size") or it.get("length") or 0)
        lines.append(f"{i}. {title} — `{sz}`")
    if len(items) > 35:
        lines.append(f"...и ещё {len(items) - 35} раздач.")
    return "\n".join(lines)

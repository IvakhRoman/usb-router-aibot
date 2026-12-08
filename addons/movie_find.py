import os as _os
_BOT_DIR = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_SSD_DIR = _os.path.dirname(_BOT_DIR)
import json
import os
import re

TRIGGERS = ["поиск", "найти фильм"]
IDX_PATHS = [
    f"{_BOT_DIR}/movies_index.json",
    f"{_SSD_DIR}/movies_index.json",
]


def handle(text, cfg=None):
    q = re.sub(r"^(?:поиск|найти\s+фильм)\s*", "", text.strip(), flags=re.I).strip()
    if not q:
        return "Укажите название после команды, например: `поиск Дюна`"
    idx_file = next((p for p in IDX_PATHS if os.path.exists(p)), None)
    if not idx_file:
        return "Индекс релизов `movies_index.json` пока не создан."
    raw = json.load(open(idx_file, encoding="utf-8"))
    items = raw if isinstance(raw, list) else next((v for v in raw.values() if isinstance(v, list)), [])
    ql = q.lower()
    hits = [
        it for it in items
        if isinstance(it, dict) and ql in f"{it.get('title', '')} {it.get('name', '')}".lower()
    ]
    if not hits:
        return f"По запросу **{q}** в локальном каталоге ничего не найдено."
    lines = [f"🔎 **Найдено в каталоге ({len(hits)}):**"]
    for i, it in enumerate(hits[:7], 1):
        t = it.get("title") or it.get("name") or "?"
        sz = it.get("size") or "?"
        sd = it.get("seeds") if it.get("seeds") is not None else it.get("sid", "?")
        pr = it.get("peers") or it.get("pir") or 0
        lines.append(f"{i}. **{t}** — 💾 {sz} | 🌱 {sd} / 👥 {pr}")
    return "\n".join(lines)

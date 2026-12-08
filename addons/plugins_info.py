import os as _os
_BOT_DIR = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_SSD_DIR = _os.path.dirname(_BOT_DIR)
import os

TRIGGERS = ["плагины", "аддоны"]
ADDONS_DIR = f"{_BOT_DIR}/addons"


def handle(text, cfg=None):
    files = sorted(f for f in os.listdir(ADDONS_DIR) if f.endswith(".py") and not f.startswith("_"))
    if not files:
        return "Папка addons/ пуста."
    lines = [f"- `{fn}`" for fn in files]
    return "Активные модули в `addons/` (горячая подгрузка без перезапуска бота):\n" + "\n".join(lines)

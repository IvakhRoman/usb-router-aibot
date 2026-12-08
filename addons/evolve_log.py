import os as _os
_BOT_DIR = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_SSD_DIR = _os.path.dirname(_BOT_DIR)
import os

TRIGGERS = ["лог эволюции", "история эволюции"]
ELOG = f"{_BOT_DIR}/evolve.log"
BDIR = f"{_BOT_DIR}/backups"


def handle(text, cfg=None):
    lines = ["🧬 **Журнал автоэволюции (последние 10 записей):**"]
    if os.path.exists(ELOG):
        tail = [x.strip() for x in open(ELOG, encoding="utf-8", errors="ignore").readlines()[-10:] if x.strip()]
        lines.extend(f"- `{row}`" for row in tail)
    else:
        lines.append("- Файл `evolve.log` пока пуст.")

    if os.path.isdir(BDIR):
        snaps = sorted(os.listdir(BDIR), reverse=True)[:4]
        if snaps:
            lines.append("\n📦 **Свежие резервные копии (`backups/`):**")
            lines.extend(f"- `{s}`" for s in snaps)
    return "\n".join(lines)

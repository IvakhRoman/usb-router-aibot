import os as _os
_BOT_DIR = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_SSD_DIR = _os.path.dirname(_BOT_DIR)
import os, re

p = f"{_BOT_DIR}/logs/patrol.log"
print("🛡️ **Журнал автопатруля:**")
if not os.path.exists(p):
    print("• Журнал патруля пока пуст")
    raise SystemExit(0)

lines = open(p, "rb").read().decode("utf-8", errors="replace").splitlines()[-8:]
out = []
for ln in lines:
    ln = re.sub(r"\s+", " ", ln.strip())
    if not ln:
        continue
    m = re.match(r"^\[?(\d{4}-\d{2}-\d{2}[ T])?(\d{2}:\d{2}:\d{2})\]?\s*(.*)$", ln)
    tm = m.group(2) if m else ""
    txt = m.group(3) if m else ln
    ic = "🟢"
    if "ISSUES" in txt or "не удалось" in txt or "error" in txt.lower():
        ic = "⚠️"
    elif "AI_REPAIR" in txt:
        ic = "🔧"
    if len(txt) > 185:
        cut = txt[:185].rsplit(" ", 1)[0]
        txt = (cut if cut else txt[:185]) + "…"
    if tm:
        out.append(f"• {ic} **{tm}** — {txt}")
    else:
        out.append(f"• {ic} {txt}")

print("\n".join(out) if out else "• Журнал патруля пока пуст")

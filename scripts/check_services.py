import os

targets = [
    ("🌐 Nginx", "nginx"),
    ("🤖 ASSISTbot", "router_bot.py"),
    ("💬 VoceChat (3000)", "vocechat"),
    ("🎬 TorrServer (8090)", "torrserver"),
    ("📂 FileBrowser (8095)", "filebrowser"),
]

procs = []
for p in os.listdir("/proc"):
    if p.isdigit():
        try:
            cmd = open(f"/proc/{p}/cmdline", "rb").read().decode("utf-8", "ignore").replace("\x00", " ").lower()
            comm_path = f"/proc/{p}/comm"
            comm = open(comm_path, "r", encoding="utf-8", errors="ignore").read().strip().lower() if os.path.exists(comm_path) else ""
            full = f"{cmd} {comm}".strip()
            if full:
                procs.append((p, full))
        except Exception:
            pass

lines = ["🛠️ **Службы и ресурсы роутера:**"]
for label, pattern in targets:
    pids = [p for p, c in procs if pattern in c and "check_services.py" not in c]
    if pids:
        lines.append(f"• {label}: 🟢 Работает (PID {pids[0]})")
    else:
        lines.append(f"• {label}: 🔴 Остановлена")

try:
    mem = {l.split()[0].rstrip(":"): int(l.split()[1]) for l in open("/proc/meminfo") if len(l.split()) >= 2}
    ram_avail = mem.get("MemAvailable", mem.get("MemFree", 0)) // 1024
    ram_tot = mem.get("MemTotal", 0) // 1024
    sw_tot = mem.get("SwapTotal", 0) // 1024
    sw_free = mem.get("SwapFree", 0) // 1024
    lines.append("")
    lines.append(f"🧠 **ОЗУ:** свободно `{ram_avail} МБ` из `{ram_tot} МБ`")
    if sw_tot > 0:
        sw_used = max(0, sw_tot - sw_free)
        lines.append(f"💾 **Swap:** занято `{sw_used} МБ` из `{sw_tot} МБ` (`{round(sw_used * 100 / sw_tot)}%`)")
    else:
        lines.append("💾 **Swap:** отключён")
except Exception:
    pass

print("\n".join(lines))

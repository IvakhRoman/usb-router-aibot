import os


targets = [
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
            if cmd:
                procs.append((p, cmd))
        except Exception as e:
            print(f"Ошибка при чтении процесса {p}: {e}")

lines = ["🛠️ **Службы роутера (ASUS RT-BE92U):**"]
for label, pattern in targets:
    pids = [p for p, c in procs if pattern in c and "check_services.py" not in c]
    if pids:
        lines.append(f"• {label}: 🟢 Работает (PID {pids[0]})")
    else:
        lines.append(f"• {label}: 🔴 Остановлена")

print("\n".join(lines))
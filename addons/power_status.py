import os as _os
_BOT_DIR = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_SSD_DIR = _os.path.dirname(_BOT_DIR)
from concurrent.futures import ThreadPoolExecutor
import json
import os
import subprocess

TRIGGERS = ["питание", "свет", "ибп"]
CFG_PATH = f"{_BOT_DIR}/addons_cfg.json"


def _ping(ip):
    return subprocess.call(["ping", "-c", "1", "-W", "1", ip], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0


def handle(text, cfg=None):
    up_sec = int(float(open("/proc/uptime").read().split()[0]))
    days, rem = divmod(up_sec, 86400)
    hours, rem = divmod(rem, 3600)
    mins = rem // 60
    up_str = f"{days} дн. {hours} ч. {mins} мин." if days else f"{hours} ч. {mins} мин."

    targets = {}
    if os.path.exists(CFG_PATH):
        acfg = json.load(open(CFG_PATH, encoding="utf-8"))
        targets.update(acfg.get("grid_ips") or {})
        if acfg.get("pc_ip"):
            targets["ПК"] = acfg["pc_ip"]

    if not targets and os.path.exists("/var/lib/misc/dnsmasq.leases"):
        for line in open("/var/lib/misc/dnsmasq.leases", encoding="utf-8", errors="ignore"):
            parts = line.split()
            if len(parts) >= 4 and not parts[2].endswith(".1"):
                targets[parts[3] if parts[3] != "*" else parts[2]] = parts[2]

    if not targets:
        return f"🔌 **Питание и аптайм роутера:** `{up_str}` (добавьте IP потребителей 220В в `addons_cfg.json` для автопроверки сети)."

    names = list(targets.keys())
    ips = [targets[n] for n in names]
    with ThreadPoolExecutor(max_workers=8) as ex:
        alive = list(ex.map(_ping, ips))

    on_cnt = sum(1 for a in alive if a)
    state = "🟢 Сеть 220В в норме" if on_cnt > 0 else "🔋 Потребители 220В недоступны — роутер работает от резервного ИБП"
    details = [f"- {'🟢' if ok else '🔴'} {n} (`{ip}`)" for n, ip, ok in zip(names, ips, alive)]
    return f"🔌 **Статус электропитания:**\n- **Состояние:** {state}\n- **Непрерывная работа роутера:** `{up_str}`\n" + "\n".join(details[:8])

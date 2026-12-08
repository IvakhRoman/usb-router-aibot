import os as _os
_BOT_DIR = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_SSD_DIR = _os.path.dirname(_BOT_DIR)
from concurrent.futures import ThreadPoolExecutor
import json
import os
import subprocess

TRIGGERS = ["дома", "устройства", "клиенты"]
CFG_PATH = f"{_BOT_DIR}/addons_cfg.json"


def _ping(ip):
    return subprocess.call(["ping", "-c", "1", "-W", "1", ip], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0


def handle(text, cfg=None):
    hosts = {}
    if os.path.exists("/var/lib/misc/dnsmasq.leases"):
        for line in open("/var/lib/misc/dnsmasq.leases", encoding="utf-8", errors="ignore"):
            parts = line.split()
            if len(parts) >= 4:
                ip, name = parts[2], parts[3]
                hosts[ip] = name if name != "*" else "Без имени"

    if os.path.exists(CFG_PATH):
        acfg = json.load(open(CFG_PATH, encoding="utf-8"))
        for name, ip in (acfg.get("watch_devices") or {}).items():
            hosts[ip] = name

    if not hosts:
        return "В таблице DHCP активных клиентов не найдено."

    ips = sorted(hosts.keys(), key=lambda x: [int(p) for p in x.split(".") if p.isdigit()])
    with ThreadPoolExecutor(max_workers=12) as ex:
        results = list(ex.map(_ping, ips))

    online = [f"- 🟢 **{hosts[ip]}** (`{ip}`)" for ip, ok in zip(ips, results) if ok]
    offline = [f"- ⚪ {hosts[ip]} (`{ip}`)" for ip, ok in zip(ips, results) if not ok]
    lines = [f"🏠 **Устройства в локальной сети (онлайн: {len(online)} из {len(ips)}):**"] + online + offline[:8]
    return "\n".join(lines)

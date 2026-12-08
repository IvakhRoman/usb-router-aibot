import os as _os
_BOT_DIR = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_SSD_DIR = _os.path.dirname(_BOT_DIR)
import json
import os
import re
import socket
import subprocess

TRIGGERS = ["разбуди пк", "включи пк", "wol"]
CFG_PATH = f"{_BOT_DIR}/addons_cfg.json"


def _send_wol(mac):
    clean = mac.replace(":", "").replace("-", "").strip()
    pkt = bytes.fromhex("FF" * 6 + clean * 16)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.sendto(pkt, ("192.168.50.255", 9))
    subprocess.call(["ether-wake", "-i", "br0", mac], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def handle(text, cfg=None):
    acfg = json.load(open(CFG_PATH, encoding="utf-8")) if os.path.exists(CFG_PATH) else {}
    m = re.search(r"([0-9a-fA-F]{2}(?:[:\-][0-9a-fA-F]{2}){5})", text)
    if m:
        mac = m.group(1).upper().replace("-", ":")
        acfg["pc_mac"] = mac
        json.dump(acfg, open(CFG_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        _send_wol(mac)
        return f"⚡ Magic Packet отправлен на `{mac}` (MAC сохранён для следующих запусков без параметров)."

    mac = (acfg.get("pc_mac") or "").strip()
    if mac:
        _send_wol(mac)
        return f"⚡ Magic Packet отправлен на сохранённый ПК (`{mac}`)."

    leases = []
    if os.path.exists("/var/lib/misc/dnsmasq.leases"):
        for line in open("/var/lib/misc/dnsmasq.leases", encoding="utf-8", errors="ignore"):
            parts = line.split()
            if len(parts) >= 4:
                leases.append(f"- `{parts[1].upper()}` — {parts[3]} (`{parts[2]}`)")
    hint = "\n".join(leases[:10]) if leases else "Список аренды DHCP пуст."
    return f"MAC-адрес ПК ещё не задан. Один раз отправьте `разбуди пк AA:BB:CC:DD:EE:FF`.\nОбнаруженные устройства в сети:\n{hint}"

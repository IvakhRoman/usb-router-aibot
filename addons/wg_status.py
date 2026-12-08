import os
import subprocess

TRIGGERS = ["vpn", "впн", "wireguard"]


def handle(text, cfg=None):
    wg_bin = next((p for p in ("/usr/sbin/wg", "/opt/bin/wg", "wg") if p == "wg" or os.path.exists(p)), "wg")
    try:
        out = subprocess.check_output([wg_bin, "show"], text=True, stderr=subprocess.STDOUT, timeout=3).strip()
    except Exception as e:
        return f"Не удалось получить статус WireGuard: `{e}`"
    if not out:
        return "Активные интерфейсы WireGuard не найдены."
    return f"🔐 **Статус WireGuard:**\n```\n{out[:3200]}\n```"

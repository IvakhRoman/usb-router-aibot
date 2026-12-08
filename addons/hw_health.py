import os as _os
_BOT_DIR = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_SSD_DIR = _os.path.dirname(_BOT_DIR)
import glob
import os
import subprocess

TRIGGERS = ["железо", "температура", "диск"]


def handle(text, cfg=None):
    temps = []
    for tz in sorted(glob.glob("/sys/class/thermal/thermal_zone*/temp")):
        try:
            v = int(open(tz).read().strip())
            if v > 1000:
                v = round(v / 1000.0, 1)
            if 15 <= v <= 125:
                temps.append(f"{v}°C")
        except Exception:
            pass

    for iface in ("eth1", "eth2", "eth3"):
        try:
            raw = subprocess.check_output(["wl", "-i", iface, "phy_tempsense"], text=True, stderr=subprocess.DEVNULL, timeout=1).strip()
            num = int(raw.split()[0])
            c = round(num / 2.0 + 20, 1)
            temps.append(f"{iface}: {c}°C")
        except Exception:
            pass

    mem_tot = mem_avail = sw_tot = sw_avail = 0
    try:
        for line in open("/proc/meminfo"):
            if line.startswith("MemTotal:"):
                mem_tot = int(line.split()[1]) // 1024
            elif line.startswith("MemAvailable:"):
                mem_avail = int(line.split()[1]) // 1024
            elif line.startswith("SwapTotal:"):
                sw_tot = int(line.split()[1]) // 1024
            elif line.startswith("SwapFree:"):
                sw_avail = int(line.split()[1]) // 1024
    except Exception:
        pass

    load = open("/proc/loadavg").read().split()[:3] if os.path.exists("/proc/loadavg") else []
    st = os.statvfs(f"{_SSD_DIR}")
    free_gb = (st.f_bavail * st.f_frsize) / (1024 ** 3)
    tot_gb = (st.f_blocks * st.f_frsize) / (1024 ** 3)

    lines = [
        "🖥 **Состояние железа ASUS RT-BE92U:**",
        f"- **Температура:** {', '.join(temps) if temps else 'датчики недоступны'}",
        f"- **Нагрузка CPU (1/5/15 мин):** `{' / '.join(load)}`",
        f"- **ОЗУ свободно:** `{mem_avail} МБ` из `{mem_tot} МБ`",
        (
            f"- **Swap занято:** `{max(0, sw_tot - sw_avail)} МБ` из `{sw_tot} МБ` (`{round(max(0, sw_tot - sw_avail) * 100 / sw_tot)}%`)"
            if sw_tot > 0
            else "- **Swap:** отключён"
        ),
        f"- **SSD `/tmp/mnt/TORRENT`:** свободно `{free_gb:.1f} ГБ` из `{tot_gb:.1f} ГБ`",
    ]
    return "\n".join(lines)

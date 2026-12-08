import os as _os
_BOT_DIR = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_SSD_DIR = _os.path.dirname(_BOT_DIR)
from concurrent.futures import ThreadPoolExecutor
import glob
import json
import os
import re
import shutil
import subprocess

TRIGGERS = ["пинг сеть", "диагностика сети", "сигнал wifi", "линки"]
CFG_PATH = f"{_BOT_DIR}/addons_cfg.json"


def _bin(name):
    found = shutil.which(name)
    if found:
        return found
    for d in ("/usr/sbin", "/sbin", "/opt/sbin", "/opt/bin", "/usr/bin", "/bin"):
        p = f"{d}/{name}"
        if os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    return None


def _nv(key, cache):
    if key in cache:
        return cache[key]
    nv = _bin("nvram")
    if not nv:
        cache[key] = ""
        return ""
    try:
        val = subprocess.check_output([nv, "get", key], text=True, stderr=subprocess.DEVNULL, timeout=2).strip()
    except Exception:
        val = ""
    cache[key] = val
    return val


def _collect_wifi_ifaces(cache):
    ifaces = []
    seen = set()
    nband_map = {"2": "2.4 ГГц", "1": "5 ГГц", "4": "6 ГГц"}
    for idx in range(4):
        base_if = _nv(f"wl{idx}_ifname", cache)
        band = nband_map.get(_nv(f"wl{idx}_nband", cache), f"wl{idx}")
        vifs = _nv(f"wl{idx}_vifnames", cache).split()
        for cand in [base_if] + vifs:
            if cand and cand not in seen:
                seen.add(cand)
                lbl = band if cand == base_if else f"{band} гость"
                ifaces.append((cand, lbl))
    return ifaces


def _collect_wan_ifaces(cache):
    wans = {}
    for idx, label in ((0, "WAN1"), (1, "WAN2")):
        for key in (f"wan{idx}_ifname", f"wan{idx}_ifnames", f"wan{idx}_pppoe_ifname"):
            for item in _nv(key, cache).split():
                if item:
                    wans[item] = label
    return wans


def _fmt_speed(spd):
    if spd >= 1000:
        gb = spd / 1000.0
        txt = f"{int(gb)} Гбит/с" if gb.is_integer() else f"{gb:.1f} Гбит/с"
        return txt, ""
    if spd in (10, 100):
        return f"{spd} Мбит/с", " ⚠️ проверьте кабель"
    return f"{spd} Мбит/с", ""


def _eth_ports(wifi_set, wan_map):
    ethtool = _bin("ethtool")
    lines = []
    for path in sorted(glob.glob("/sys/class/net/eth*")):
        iface = os.path.basename(path)
        if "." in iface or iface in wifi_set:
            continue
        role = wan_map.get(iface, "LAN")
        link_up = False
        try:
            with open(f"{path}/carrier", encoding="utf-8") as f:
                link_up = f.read().strip() == "1"
        except Exception:
            try:
                with open(f"{path}/operstate", encoding="utf-8") as f:
                    link_up = f.read().strip() == "up"
            except Exception:
                link_up = False

        if not link_up:
            lines.append(f"- ⚪ `{iface}` ({role}): кабель не подключён")
            continue

        spd = 0
        dup = ""
        try:
            with open(f"{path}/speed", encoding="utf-8") as f:
                val = int(f.read().strip())
                if val > 0:
                    spd = val
        except Exception:
            pass
        try:
            with open(f"{path}/duplex", encoding="utf-8") as f:
                dup = f.read().strip()
        except Exception:
            pass

        if spd <= 0 and ethtool:
            try:
                et_out = subprocess.check_output([ethtool, iface], text=True, stderr=subprocess.DEVNULL, timeout=2)
                m_s = re.search(r"Speed:\s*(\d+)Mb/s", et_out)
                if m_s:
                    spd = int(m_s.group(1))
                m_d = re.search(r"Duplex:\s*(\w+)", et_out)
                if m_d and not dup:
                    dup = m_d.group(1).lower()
            except Exception:
                pass

        if spd > 0:
            spd_txt, warn = _fmt_speed(spd)
            dup_txt = f" ({dup})" if dup else ""
            lines.append(f"- 🟢 `{iface}` ({role}): `{spd_txt}`{dup_txt}{warn}")
        else:
            lines.append(f"- 🟢 `{iface}` ({role}): линк активен")
    return lines


def _query_one_wifi_client(args):
    wl_bin, iface, band_lbl, mac, name = args
    rssi = None
    try:
        r_out = subprocess.check_output([wl_bin, "-i", iface, "rssi", mac], text=True, stderr=subprocess.DEVNULL, timeout=1.5).strip()
        rssi = int(r_out.split()[0])
    except Exception:
        pass

    rate_str = ""
    try:
        st_out = subprocess.check_output([wl_bin, "-i", iface, "sta_info", mac], text=True, stderr=subprocess.DEVNULL, timeout=2)
        m_tx = re.search(r"rate of last tx pkt:\s*(\d+)\s*kbps", st_out)
        m_rx = re.search(r"rate of last rx pkt:\s*(\d+)\s*kbps", st_out)
        if m_tx:
            tx_mb = int(m_tx.group(1)) // 1000
            rx_mb = (int(m_rx.group(1)) // 1000) if m_rx else 0
            rate_str = f" | TX/RX: `{tx_mb}/{rx_mb} Мбит/с`"
    except Exception:
        pass

    if rssi is not None:
        icon = "🟢" if rssi >= -62 else ("🟡" if rssi >= -72 else "🔴")
        sig = f"{icon} `{rssi} dBm`"
    else:
        sig = "⚪ сигнал н/д"
    return f"- **{name}** [{band_lbl}]: {sig}{rate_str}"


def _wifi_clients(wifi_ifaces, mac_names, ex):
    wl_bin = _bin("wl")
    if not wl_bin:
        return ["- Утилита `wl` недоступна на роутере"]
    tasks = []
    for iface, band_lbl in wifi_ifaces:
        try:
            raw = subprocess.check_output([wl_bin, "-i", iface, "assoclist"], text=True, stderr=subprocess.DEVNULL, timeout=2)
        except Exception:
            continue
        for m in re.findall(r"([0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5})", raw):
            mu = m.upper()
            tasks.append((wl_bin, iface, band_lbl, mu, mac_names.get(mu, mu)))
    if not tasks:
        return ["- Активных Wi-Fi клиентов не обнаружено"]
    return list(ex.map(_query_one_wifi_client, tasks))


def _ping_one(item):
    ping_bin, name, ip = item
    if not ping_bin:
        return f"- ⚪ **{name}** (`{ip}`): `ping` недоступен"
    try:
        out = subprocess.check_output([ping_bin, "-c", "3", "-W", "1", ip], text=True, stderr=subprocess.STDOUT, timeout=6)
        m_loss = re.search(r"(\d+)%\s*packet loss", out)
        loss = int(m_loss.group(1)) if m_loss else 100
        m_rtt = re.search(r"(\d+(?:\.\d+)?)/(\d+(?:\.\d+)?)/(\d+(?:\.\d+)?)", out)
        if m_rtt and loss < 100:
            mn, avg, mx = float(m_rtt.group(1)), float(m_rtt.group(2)), float(m_rtt.group(3))
            jit = round(mx - mn, 2)
            icon = "🟢" if avg < 15 and jit < 10 else ("🟡" if avg < 45 else "🔴")
            return f"- {icon} **{name}** (`{ip}`): ср. `{avg:.1f} мс` | джиттер `{jit:.1f} мс` | потери `{loss}%`"
    except Exception:
        pass
    return f"- ⚪ **{name}** (`{ip}`): офлайн / не отвечает на ping"


def handle(text, cfg=None):
    nv_cache = {}
    mac_names = {}
    targets = []
    seen_ips = set()
    ping_bin = _bin("ping")

    if os.path.exists(CFG_PATH):
        try:
            with open(CFG_PATH, encoding="utf-8") as f:
                acfg = json.load(f)
            if acfg.get("pc_mac"):
                mac_names[acfg["pc_mac"].upper()] = "ПК"
            if acfg.get("pc_ip"):
                targets.append((ping_bin, "ПК", acfg["pc_ip"]))
                seen_ips.add(acfg["pc_ip"])
        except Exception:
            pass

    if os.path.exists("/var/lib/misc/dnsmasq.leases"):
        try:
            with open("/var/lib/misc/dnsmasq.leases", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    parts = line.split()
                    if len(parts) >= 4:
                        mac, ip, host = parts[1].upper(), parts[2], parts[3]
                        mac_names.setdefault(mac, host if host != "*" else ip)
        except Exception:
            pass

    if os.path.exists("/proc/net/arp"):
        try:
            with open("/proc/net/arp", encoding="utf-8", errors="ignore") as f:
                next(f, None)
                for line in f:
                    parts = line.split()
                    if len(parts) >= 6:
                        ip, flags, mac, dev = parts[0], parts[2], parts[3].upper(), parts[5]
                        if dev == "br0" and flags != "0x0" and mac != "00:00:00:00:00:00":
                            label = mac_names.get(mac, ip)
                            if ip not in seen_ips and len(targets) < 7:
                                targets.append((ping_bin, label, ip))
                                seen_ips.add(ip)
        except Exception:
            pass

    targets.append((ping_bin, "Интернет 1.1.1.1", "1.1.1.1"))

    wifi_ifaces = _collect_wifi_ifaces(nv_cache)
    wifi_set = {x[0] for x in wifi_ifaces}
    wan_map = _collect_wan_ifaces(nv_cache)

    with ThreadPoolExecutor(max_workers=10) as ex:
        fut_ports = ex.submit(_eth_ports, wifi_set, wan_map)
        fut_wifi = ex.submit(_wifi_clients, wifi_ifaces, mac_names, ex)
        pings = list(ex.map(_ping_one, targets))
        ports = fut_ports.result()
        wifi = fut_wifi.result()

    res = ["📡 **Диагностика портов, Wi-Fi и задержек:**", "\n**1. Физические порты Ethernet:**"]
    res.extend(ports or ["- Нет данных по физическим портам"])
    res.append("\n**2. Клиенты Wi-Fi (сигнал и канальная скорость):**")
    res.extend(wifi)
    res.append("\n**3. Задержки (Ping и Jitter):**")
    res.extend(pings)
    return "\n".join(res)

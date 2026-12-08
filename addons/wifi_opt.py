import os
import re
import shutil
import subprocess

TRIGGERS = ["wifi аудит", "вайфай аудит", "оптимизация wifi", "аудит wifi"]
DFS_CHANNELS = {52, 56, 60, 64, 100, 104, 108, 112, 116, 120, 124, 128, 132, 136, 140, 144}
UNII1_DFS_OVERLAP_160 = {36, 40, 44, 48, 52, 56, 60, 64}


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
        cache[key] = None
        return None
    try:
        val = subprocess.check_output([nv, "get", key], text=True, stderr=subprocess.DEVNULL, timeout=2).strip()
    except Exception:
        val = None
    cache[key] = val
    return val


def _sys(key):
    try:
        with open(f"/proc/sys/{key.replace('.', '/')}", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "?"


def _parse_chanspec(cs):
    if not cs or cs == "0":
        return "auto", None, None
    m = re.match(r"^(?:\d+[gG])?(\d+)(?:/(\d+)|([lu]))?$", cs.strip())
    if not m:
        return cs, None, None
    ch = int(m.group(1))
    if m.group(2):
        bw = int(m.group(2))
    elif m.group(3) in ("l", "u"):
        bw = 40
    else:
        bw = 20
    return str(ch), bw, ch


def _hw_nat_status(cache):
    fc_dis = _nv("fc_disable", cache)
    run_dis = _nv("runner_disable", cache)
    qos_on = _nv("qos_enable", cache)
    fcache_proc = os.path.exists("/proc/fcache")

    fc_active = None
    fc_bin = _bin("fc")
    if fc_bin:
        try:
            out = subprocess.check_output([fc_bin, "status"], text=True, stderr=subprocess.DEVNULL, timeout=2).lower()
            if "enabled" in out:
                fc_active = True
            elif "disabled" in out:
                fc_active = False
        except Exception:
            pass

    if fc_active is False or fc_dis == "1" or run_dis == "1" or (fc_active is None and not fcache_proc):
        return (
            "🔴 Отключено (скорость по кабелю/Wi-Fi ограничена CPU)",
            "Включите **NAT Acceleration** в разделе *LAN → Switch Control* (и отключите QoS, если он не критичен), иначе гигабитный канал будет резаться.",
        )
    if qos_on == "1":
        return (
            "🟡 Ограничено активным QoS (Runner/FlowCache частично обходится)",
            "Активный QoS отключает полное аппаратное ускорение NAT — если тариф выше 300–500 Мбит/с, проверьте скорость с выключенным QoS.",
        )
    return "🟢 Активно (FlowCache / Runner)", None


def handle(text, cfg=None):
    cache = {}
    tips = []
    lines = ["📶 **Аудит Wi-Fi и сетевого ускорения ASUS RT-BE92U:**"]

    nat_txt, nat_tip = _hw_nat_status(cache)
    lines.append(f"- **Аппаратное ускорение NAT:** {nat_txt}")
    if nat_tip:
        tips.append(nat_tip)

    wl_bin = _bin("wl")
    nband_map = {"2": "2.4 ГГц", "1": "5 ГГц", "4": "6 ГГц"}

    for idx in range(4):
        iface = _nv(f"wl{idx}_ifname", cache)
        if not iface:
            continue
        nb = _nv(f"wl{idx}_nband", cache) or ""
        band = nband_map.get(nb, f"wl{idx}")

        live_cs = ""
        if wl_bin:
            try:
                out = subprocess.check_output([wl_bin, "-i", iface, "chanspec"], text=True, stderr=subprocess.DEVNULL, timeout=2).strip()
                live_cs = out.split()[0] if out else ""
            except Exception:
                pass
        cfg_cs = _nv(f"wl{idx}_chanspec", cache) or ""
        is_auto = cfg_cs in ("", "0")

        ch_str, bw_mhz, ch_num = _parse_chanspec(live_cs or cfg_cs)
        bw_txt = f"{bw_mhz} МГц" if bw_mhz else "auto"
        mode_txt = " (auto)" if is_auto and ch_str != "auto" else ""

        extra = ""
        if nb == "2":
            coex = _nv(f"wl{idx}_obss_coex", cache)
            if bw_mhz == 40:
                extra = f" ⚠️ 40 МГц (obss_coex=`{coex or '?'}`)"
                tips.append("На 2.4 ГГц зафиксируйте ширину `20 МГц` — полоса 40 МГц в многоквартирном доме вызывает помехи и скачки пинга.")
        elif nb == "1":
            acs_dfs = _nv(f"wl{idx}_acs_dfs", cache) or _nv("acs_dfs", cache)
            in_dfs = ch_num in DFS_CHANNELS
            overlaps_dfs = (bw_mhz == 160 and ch_num in UNII1_DFS_OVERLAP_160)
            if in_dfs or overlaps_dfs:
                why = "канал DFS" if in_dfs else "160 МГц задевает DFS 52–64"
                extra = f" ⚠️ {why}"
                tips.append("На 5 ГГц задействован DFS-диапазон — при срабатывании радара Wi-Fi сбрасывается на 1–2 минуты. Для стабильного пинга без DFS зафиксируйте канал `36` или `40` с шириной `80 МГц`.")
            elif is_auto and acs_dfs == "1":
                extra = " 🟡 без DFS сейчас (разрешён auto-DFS)"
            else:
                extra = " 🟢 без DFS"

        lines.append(f"- **Диапазон {band} (`{iface}`):** канал `{ch_str}`{mode_txt}, ширина `{bw_txt}`{extra}")

        if nb in ("1", "4"):
            wmm = _nv(f"wl{idx}_wme", cache) or "?"
            txbf = _nv(f"wl{idx}_txbf", cache) or "?"
            itxbf = _nv(f"wl{idx}_itxbf", cache) or "?"
            mu = _nv(f"wl{idx}_mu_features", cache) or "?"
            ofdma = _nv(f"wl{idx}_ofdma", cache) or "?"
            atf = _nv(f"wl{idx}_atf", cache) or "?"
            lines.append(
                f"  - Функции ({band}): WMM=`{wmm}`, TxBF=`{txbf}/{itxbf}`, MU-MIMO=`{mu}`, OFDMA=`{ofdma}`, ATF=`{atf}`"
            )
            if wmm == "off":
                tips.append(f"На {band} включите WMM (Wi-Fi Multimedia) — без него отключаются скорости Wi-Fi 6/7 и приоритет игровых пакетов.")

    cc = _sys("net.ipv4.tcp_congestion_control")
    qd = _sys("net.core.default_qdisc")
    idle_ss = _sys("net.ipv4.tcp_slow_start_after_idle")
    lines.append(f"- **Стек ядра Linux:** TCP=`{cc}`, очередь=`{qd}`, slow_start_after_idle=`{idle_ss}`")

    if tips:
        lines.append("\n💡 **Рекомендации для снижения пинга:**")
        lines.extend(f"- {t}" for t in tips)
    else:
        lines.append("\n✅ **Все ключевые параметры Wi-Fi и аппаратного ускорения настроены оптимально.**")

    return "\n".join(lines)

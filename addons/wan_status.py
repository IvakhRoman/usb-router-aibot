import subprocess

TRIGGERS = ["wan", "dualwan", "провайдер", "сеть"]


def _nv(key):
    try:
        return subprocess.check_output(["nvram", "get", key], text=True, timeout=2).strip()
    except Exception:
        return ""


def handle(text, cfg=None):
    lines = ["🌐 **Состояние WAN и каналов ASUS RT-BE92U:**"]
    for idx, label in ((0, "WAN 1 (основной)"), (1, "WAN 2 (резервный)")):
        st = _nv(f"wan{idx}_state_t")
        ip = _nv(f"wan{idx}_ipaddr")
        prim = _nv(f"wan{idx}_primary")
        if not st and not ip:
            continue
        status = "🟢 Подключён" if st == "2" else f"🔴 Офлайн (код {st or '0'})"
        role = " [АКТИВНЫЙ]" if prim == "1" else ""
        lines.append(f"- **{label}{role}:** {status} | IP: `{ip or 'нет'}`")

    ddns = _nv("ddns_hostname_x")
    if ddns:
        lines.append(f"- **DDNS:** `{ddns}`")

    ok_inet = subprocess.call(["ping", "-c", "1", "-W", "2", "1.1.1.1"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0
    lines.append(f"- **Выход в интернет (1.1.1.1):** {'🟢 Доступен' if ok_inet else '🔴 Нет пинга'}")
    return "\n".join(lines)

import os as _os
_BOT_DIR = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_SSD_DIR = _os.path.dirname(_BOT_DIR)
import ipaddress
import json
import os
import shutil
import signal
import subprocess
import time

TRIGGERS = ["игра вкл", "игра выкл", "игровой режим", "турбо пинг"]
CFG_PATH = f"{_BOT_DIR}/addons_cfg.json"
STATE_PATH = "/tmp/game_mode_state.json"


def _bin(name):
    found = shutil.which(name)
    if found:
        return found
    for d in ("/usr/sbin", "/sbin", "/opt/sbin", "/opt/bin", "/usr/bin", "/bin"):
        p = f"{d}/{name}"
        if os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    return None


def _read_json(path, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _write_json_atomic(path, data):
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def _torrserver_pids():
    pids = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/cmdline", "rb") as f:
                cmd = f.read().replace(b"\x00", b" ").decode("utf-8", errors="ignore").lower()
            if "torrserver" in cmd and int(entry) != os.getpid():
                pids.append(int(entry))
        except Exception:
            pass
    return pids


def _set_torrserver_paused(pause):
    pids = _torrserver_pids()
    sig = signal.SIGSTOP if pause else signal.SIGCONT
    ok = 0
    for pid in pids:
        try:
            os.kill(pid, sig)
            ok += 1
        except Exception:
            pass
    return ok


def _sysctl_path(key):
    return "/proc/sys/" + key.replace(".", "/")


def _get_sysctl(key):
    try:
        with open(_sysctl_path(key), encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return None


def _apply_sysctl(enable, saved_orig):
    def _write_sys(key, val):
        try:
            with open(_sysctl_path(key), "w", encoding="utf-8") as f:
                f.write(str(val) + "\n")
            return True
        except Exception:
            return False

    targets = {}
    if os.path.exists(_sysctl_path("net.ipv4.tcp_fastopen")):
        targets["net.ipv4.tcp_fastopen"] = "3"
    if os.path.exists(_sysctl_path("net.core.netdev_budget")):
        targets["net.core.netdev_budget"] = "600"
    if os.path.exists(_sysctl_path("net.core.netdev_max_backlog")):
        targets["net.core.netdev_max_backlog"] = "5000"
    if os.path.exists(_sysctl_path("net.ipv4.tcp_max_syn_backlog")):
        targets["net.ipv4.tcp_max_syn_backlog"] = "4096"
    if os.path.exists(_sysctl_path("net.ipv4.tcp_fin_timeout")):
        targets["net.ipv4.tcp_fin_timeout"] = "15"
    if os.path.exists(_sysctl_path("net.ipv4.tcp_slow_start_after_idle")):
        targets["net.ipv4.tcp_slow_start_after_idle"] = "0"
    if os.path.exists(_sysctl_path("net.ipv4.tcp_low_latency")):
        targets["net.ipv4.tcp_low_latency"] = "1"
    if os.path.exists(_sysctl_path("net.core.rmem_max")):
        targets["net.core.rmem_max"] = "2097152"
    if os.path.exists(_sysctl_path("net.core.wmem_max")):
        targets["net.core.wmem_max"] = "2097152"
    if os.path.exists(_sysctl_path("net.ipv4.tcp_rmem")):
        targets["net.ipv4.tcp_rmem"] = "4096 87380 2097152"
    if os.path.exists(_sysctl_path("net.ipv4.tcp_wmem")):
        targets["net.ipv4.tcp_wmem"] = "4096 65536 2097152"
    if os.path.exists(_sysctl_path("net.ipv4.tcp_congestion_control")):
        try:
            with open(_sysctl_path("net.ipv4.tcp_available_congestion_control"), encoding="utf-8") as f:
                avail = f.read()
            if "bbr" in avail:
                targets["net.ipv4.tcp_congestion_control"] = "bbr"
        except Exception:
            pass

    applied = []
    if enable:
        orig = dict(saved_orig or {})
        for k, target_val in targets.items():
            cur = _get_sysctl(k)
            if cur is not None and k not in orig:
                orig[k] = cur
            try:
                rc = 0 if _write_sys(k, target_val) else 1
                if rc == 0:
                    applied.append(f"{k.split('.')[-1]}={target_val}")
            except Exception:
                pass
        return applied, orig

    fallbacks = {
        "net.ipv4.tcp_fastopen": "1",
        "net.core.netdev_budget": "300",
        "net.core.netdev_max_backlog": "1000",
        "net.ipv4.tcp_max_syn_backlog": "128",
        "net.ipv4.tcp_fin_timeout": "40",
        "net.ipv4.tcp_slow_start_after_idle": "1",
        "net.ipv4.tcp_low_latency": "0",
        "net.core.rmem_max": "524288",
        "net.core.wmem_max": "524288",
        "net.ipv4.tcp_rmem": "4096 131072 6291456",
        "net.ipv4.tcp_wmem": "4096 16384 4194304",
        "net.ipv4.tcp_congestion_control": "cubic",
    }
    restore_map = saved_orig if saved_orig else {k: fallbacks[k] for k in targets}
    for k, old_val in restore_map.items():
        if not os.path.exists(_sysctl_path(k)):
            continue
        try:
            rc = 0 if _write_sys(k, old_val) else 1
            if rc == 0:
                applied.append(f"{k.split('.')[-1]}={old_val}")
        except Exception:
            pass
    return applied, {}


def _set_pc_dscp(enable, pc_ip):
    ipt = _bin("iptables")
    if not ipt or not pc_ip:
        return False
    try:
        ipaddress.IPv4Address(pc_ip)
    except Exception:
        return False

    try:
        for chain in ("PREROUTING", "POSTROUTING"):
            subprocess.call([ipt, "-t", "mangle", "-D", chain, "-j", "AIBOT_GAME"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.call([ipt, "-t", "mangle", "-F", "AIBOT_GAME"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.call([ipt, "-t", "mangle", "-X", "AIBOT_GAME"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        if not enable:
            return True

        subprocess.check_call([ipt, "-t", "mangle", "-N", "AIBOT_GAME"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.check_call([ipt, "-t", "mangle", "-A", "AIBOT_GAME", "-s", pc_ip, "-j", "DSCP", "--set-dscp-class", "EF"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.check_call([ipt, "-t", "mangle", "-A", "AIBOT_GAME", "-d", pc_ip, "-j", "DSCP", "--set-dscp-class", "EF"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.check_call([ipt, "-t", "mangle", "-I", "PREROUTING", "-j", "AIBOT_GAME"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.check_call([ipt, "-t", "mangle", "-I", "POSTROUTING", "-j", "AIBOT_GAME"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False


def handle(text, cfg=None):
    tl = text.lower()
    st = _read_json(STATE_PATH, {"enabled": False, "orig_sysctl": {}})
    acfg = _read_json(CFG_PATH, {})
    pc_ip = str(acfg.get("pc_ip") or "").strip()

    if "вкл" in tl:
        enable = True
    elif "выкл" in tl:
        enable = False
    else:
        cur = "🟢 ВКЛЮЧЕН" if st.get("enabled") else "⚪ ВЫКЛЮЧЕН"
        return (
            f"🎮 **Игровой режим:** {cur}\n"
            f"- Целевой ПК: `{pc_ip or 'не задан'}`\n"
            f"- Управление: `игра вкл` / `игра выкл`"
        )

    sys_ok, orig_map = _apply_sysctl(enable, st.get("orig_sysctl", {}))
    dscp_ok = _set_pc_dscp(enable, pc_ip)
    ts_cnt = _set_torrserver_paused(enable)

    _write_json_atomic(
        STATE_PATH,
        {"enabled": enable, "orig_sysctl": orig_map, "updated_at": int(time.time())},
    )

    if enable:
        prio_txt = f"`{pc_ip}` (DSCP EF / WMM AC_VO)" if dscp_ok else f"`{pc_ip or 'не задан'}` (без iptables-правила)"
        return (
            "🎮 **Игровой режим ВКЛЮЧЕН (низкий пинг и джиттер):**\n"
            f"- **Параметры ядра:** `{', '.join(sys_ok) or 'не применено'}`\n"
            f"- **Приоритет ПК:** {prio_txt}\n"
            f"- **Фон TorrServer:** `{f'на паузе ({ts_cnt} проц.)' if ts_cnt else 'не запущен'}`"
        )
    return (
        "♻️ **Игровой режим ВЫКЛЮЧЕН (штатный профиль):**\n"
        f"- **Восстановлено ядро:** `{', '.join(sys_ok) or 'не применено'}`\n"
        f"- **DSCP-приоритет ПК:** `снят`\n"
        f"- **Фон TorrServer:** `{f'возобновлён ({ts_cnt} проц.)' if ts_cnt else 'не запущен'}`"
    )

import sys
import re
import glob
import datetime, os, py_compile, shutil, subprocess, time, urllib.request

def _rotate_patrol_log(max_lines=2000):
    try:
        import collections as _col, os as _os
        _here = _os.path.dirname(_os.path.abspath(__file__))
        for _rel in (("logs", "patrol.log"), ("patrol.log",), ("..", "logs", "patrol.log"), ("..", "patrol.log")):
            _p = _os.path.normpath(_os.path.join(_here, *_rel))
            if _os.path.isfile(_p):
                with open(_p, "r", encoding="utf-8", errors="replace") as _f:
                    _tail = _col.deque(_f, maxlen=max_lines + 1)
                if len(_tail) > max_lines:
                    _keep = list(_tail)[-max_lines:]
                    _tmp = _p + ".tmp"
                    with open(_tmp, "w", encoding="utf-8") as _out:
                        _out.writelines(_keep)
                    _os.replace(_tmp, _p)
    except Exception:
        pass

import atexit as _atexit
_atexit.register(_rotate_patrol_log, 2000)


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BOT_PY = os.path.join(BASE_DIR, "router_bot.py")
LAST_GOOD = os.path.join(BASE_DIR, "backups", "router_bot.py.last_good")
BOT_LOG = os.path.join(BASE_DIR, "bot.log")
PATROL_LOG = os.path.join(BASE_DIR, "logs", "patrol.log")


def log_msg(text):
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {text}\n"
    try:
        with open(PATROL_LOG, "a", encoding="utf-8") as log_file:
            log_file.write(line)
    except Exception as e:
        print(f"Ошибка записи в лог: {e}")


def check_http(url, timeout=4):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def restart_bot():
    subprocess.run("pkill -f router_bot.py", shell=True)
    time.sleep(1)
    subprocess.Popen(
        ["/opt/bin/python3", "-u", BOT_PY],
        stdin=subprocess.DEVNULL,
        stdout=open(BOT_LOG, "a", encoding="utf-8"),
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    time.sleep(3)


def _is_proc_running(pattern):
    for pid in os.listdir("/proc"):
        if pid.isdigit():
            try:
                c = open(f"/proc/{pid}/cmdline", "rb").read().replace(b"\x00", b" ").decode("utf-8", "ignore")
                comm_p = f"/proc/{pid}/comm"
                comm = open(comm_p, "r", encoding="utf-8", errors="ignore").read().strip() if os.path.exists(comm_p) else ""
                if pattern in f"{c} {comm}".lower():
                    return True
            except Exception:
                pass
    return False


def check_nginx_health():
    installed = any(os.path.exists(p) for p in ("/opt/etc/init.d/S80nginx", "/opt/sbin/nginx", "/usr/sbin/nginx"))
    if _is_proc_running("nginx"):
        return "OK", ""
    if not installed:
        return "N/A", ""
    try:
        if os.access("/opt/etc/init.d/S80nginx", os.X_OK):
            subprocess.run(["/opt/etc/init.d/S80nginx", "start"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        elif os.access("/opt/sbin/nginx", os.X_OK):
            subprocess.run(["/opt/sbin/nginx"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        time.sleep(2)
    except Exception:
        pass
    if _is_proc_running("nginx"):
        return "HEALED", ""
    return "DOWN", "Процесс Nginx остановлен и не удалось перезапустить его автоматически."


def check_vocechat_health():
    if check_http("http://127.0.0.1:3000/"):
        return "OK", ""
    ssd_dir = os.path.dirname(os.path.abspath(BASE_DIR))
    bins = [
        os.path.join(ssd_dir, "vocechat", "vocechat-server"),
        "/opt/bin/vocechat-server",
        "/opt/sbin/vocechat-server",
    ]
    bin_path = next((b for b in bins if os.path.isfile(b) and os.access(b, os.X_OK)), "")
    init_scripts = sorted(glob.glob("/opt/etc/init.d/*vocechat*"))
    stack_sh = os.path.join(ssd_dir, "start_stack.sh")
    if not bin_path and not init_scripts and not os.path.isfile(stack_sh):
        return "N/A", ""
    try:
        subprocess.run(["pkill", "-f", "vocechat-server"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1)
        if bin_path:
            subprocess.Popen(
                [bin_path],
                cwd=os.path.dirname(bin_path),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        elif init_scripts:
            subprocess.run([init_scripts[0], "start"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        elif os.path.isfile(stack_sh):
            subprocess.run(["/bin/sh", stack_sh], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        time.sleep(3)
    except Exception:
        pass
    if check_http("http://127.0.0.1:3000/"):
        return "HEALED", ""
    return "DOWN", "VoceChat (порт 3000) не отвечает и не удалось перезапустить его автоматически."


def _is_game_mode_active():
    try:
        if os.path.isfile("/tmp/game_mode_state.json"):
            st = json.load(open("/tmp/game_mode_state.json", "r", encoding="utf-8"))
            if st.get("enabled"):
                return True
    except Exception:
        pass
    for flag in (
        os.path.join(BASE_DIR, ".game_mode"),
        os.path.join(BASE_DIR, "game_mode.flag"),
        "/tmp/game_mode.on",
        "/tmp/game_mode.flag",
    ):
        if os.path.isfile(flag):
            return True
    try:
        out = subprocess.check_output(
            ["iptables", "-t", "mangle", "-S"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=3,
        )
        if "AIBOT_GAME" in out or "DSCP" in out or "0x2e" in out.lower():
            return True
    except Exception:
        pass
    return False


def check_torrserver_health():
    if check_http("http://127.0.0.1:8090/"):
        return "OK", ""
    if _is_game_mode_active():
        return "PAUSED(game)", ""
    ssd_dir = os.path.dirname(os.path.abspath(BASE_DIR))
    bins = (
        glob.glob(os.path.join(ssd_dir, "torrserver", "*[Tt]orr[Ss]erver*"))
        + glob.glob(os.path.join(ssd_dir, "*[Tt]orr[Ss]erver*"))
        + glob.glob("/opt/bin/*[Tt]orr[Ss]erver*")
        + glob.glob("/opt/sbin/*[Tt]orr[Ss]erver*")
    )
    bin_path = next((b for b in sorted(bins) if os.path.isfile(b) and os.access(b, os.X_OK)), "")
    init_scripts = sorted(glob.glob("/opt/etc/init.d/*torrserver*"))
    stack_sh = os.path.join(ssd_dir, "start_stack.sh")
    if not bin_path and not init_scripts and not os.path.isfile(stack_sh):
        return "N/A", ""
    try:
        subprocess.run(["pkill", "-f", "TorrServer"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1)
        if bin_path:
            ts_dir = os.path.dirname(bin_path)
            ts_start_sh = os.path.join(ts_dir, "start.sh")
            cmd = ["/bin/sh", ts_start_sh] if os.path.isfile(ts_start_sh) else [bin_path, "-p", "8090", "-d", ts_dir]
            subprocess.Popen(
                cmd,
                cwd=ts_dir,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        elif init_scripts:
            subprocess.run([init_scripts[0], "start"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        elif os.path.isfile(stack_sh):
            subprocess.run(["/bin/sh", stack_sh], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        time.sleep(3)
    except Exception:
        pass
    if check_http("http://127.0.0.1:8090/"):
        return "HEALED", ""
    return "DOWN", "TorrServer (порт 8090) не отвечает и не удалось перезапустить его автоматически."


def check_filebrowser_health():
    if check_http("http://127.0.0.1:8095/"):
        return "OK", ""
    ssd_dir = os.path.dirname(os.path.abspath(BASE_DIR))
    fb_dir = os.path.join(ssd_dir, "filebrowser")
    bins = [
        os.path.join(fb_dir, "filebrowser"),
        "/opt/bin/filebrowser",
        "/opt/sbin/filebrowser",
    ]
    bin_path = next((b for b in bins if os.path.isfile(b) and os.access(b, os.X_OK)), "")
    init_scripts = sorted(glob.glob("/opt/etc/init.d/*filebrowser*"))
    stack_sh = os.path.join(ssd_dir, "start_stack.sh")
    if not bin_path and not init_scripts and not os.path.isfile(stack_sh):
        return "N/A", ""
    try:
        subprocess.run(["pkill", "-f", "filebrowser"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1)
        if bin_path:
            run_dir = os.path.dirname(bin_path)
            db_path = os.path.join(run_dir, "filebrowser.db")
            cmd = [bin_path, "-d", db_path] if os.path.isfile(db_path) else [bin_path, "-a", "0.0.0.0", "-p", "8095", "-r", ssd_dir]
            subprocess.Popen(
                cmd,
                cwd=run_dir,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        elif init_scripts:
            subprocess.run([init_scripts[0], "start"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        elif os.path.isfile(stack_sh):
            subprocess.run(["/bin/sh", stack_sh], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        time.sleep(3)
    except Exception:
        pass
    if check_http("http://127.0.0.1:8095/"):
        return "HEALED", ""
    return "DOWN", "FileBrowser (порт 8095) не отвечает и не удалось перезапустить его автоматически."


def check_swap_health():
    try:
        mem = {l.split()[0].rstrip(":"): int(l.split()[1]) for l in open("/proc/meminfo") if len(l.split()) >= 2}
        tot = mem.get("SwapTotal", 0) // 1024
        free = mem.get("SwapFree", 0) // 1024
        if tot <= 0:
            return "swap=OFF", "Файл подкачки (Swap) отключён на роутере (SwapTotal=0)."
        used = max(0, tot - free)
        pct = round(used * 100 / tot)
        info = f"swap={used}/{tot}MB({pct}%)"
        if pct >= 80:
            return info, f"Высокая загрузка Swap: занято {used} МБ из {tot} МБ ({pct}%). Проверьте потребление ОЗУ службами."
        return info, ""
    except Exception:
        return "swap=ERR", ""


def notify_patrol_warn(tag, msg):
    if not msg:
        return
    flag = os.path.join(BASE_DIR, f".{tag}_warn_ts")
    now = time.time()
    try:
        if os.path.isfile(flag) and (now - float(open(flag).read().strip() or 0)) < 21600:
            return
        open(flag, "w").write(str(int(now)))
        import json
        cfg = json.load(open(os.path.join(BASE_DIR, "config.json"), encoding="utf-8"))
        vc_url = cfg.get("vocechat_url", "http://127.0.0.1:3000").rstrip("/")
        vc_key = cfg.get("vocechat_api_key") or cfg.get("bot_api_key") or ""
        uid = int(cfg.get("owner_uid") or cfg.get("admin_uid") or 1)
        if vc_key:
            req = urllib.request.Request(
                f"{vc_url}/api/bot/send_to_user/{uid}",
                data=f"⚠️ **Патруль роутера:** {msg}".encode("utf-8"),
                headers={"x-api-key": vc_key, "content-type": "text/markdown"},
                method="POST",
            )
            urllib.request.urlopen(req, timeout=5).read()
    except Exception:
        pass


def get_cpu_temp():
    for path in ("/sys/class/thermal/thermal_zone0/temp", "/sys/devices/virtual/thermal/thermal_zone0/temp"):
        if os.path.isfile(path):
            try:
                val = float(open(path).read().strip())
                if val > 200:
                    val /= 1000.0
                return f"{val:.1f}°C"
            except Exception:
                pass
    if os.path.isfile("/proc/dmu/temperature"):
        try:
            txt = open("/proc/dmu/temperature", encoding="utf-8", errors="ignore").read()
            m = re.search(r"(\d+(?:\.\d+)?)", txt)
            if m:
                return f"{m.group(1)}°C"
        except Exception:
            pass
    return "N/A"


def get_disk_usage(target_dir):
    try:
        st = os.statvfs(target_dir)
        tot_gb = (st.f_blocks * st.f_frsize) / (1024 ** 3)
        free_gb = (st.f_bavail * st.f_frsize) / (1024 ** 3)
        used_pct = round((1.0 - (free_gb / tot_gb)) * 100) if tot_gb > 0 else 0
        return f"свободно `{free_gb:.1f} ГБ` из `{tot_gb:.1f} ГБ` (занято `{used_pct}%`)"
    except Exception:
        return "недоступно"


def summarize_patrol_24h():
    log_path = os.path.join(BASE_DIR, "logs", "patrol.log")
    if not os.path.isfile(log_path):
        return "нет записей"
    try:
        recent = open(log_path, "r", encoding="utf-8", errors="ignore").read().splitlines()[-720:]
        ok_cnt = sum(1 for l in recent if " OK:" in l or l.startswith("OK:"))
        heal_cnt = sum(1 for l in recent if "HEALED:" in l or "=HEALED" in l)
        warn_cnt = sum(1 for l in recent if "WARN:" in l or "ERROR:" in l or "ROLLBACK:" in l)
        return f"OK: `{ok_cnt}` | Автолечений: `{heal_cnt}` | Сбоев: `{warn_cnt}`"
    except Exception:
        return "ошибка чтения"


def send_morning_digest(ng, vc, ts, fb, sw_info, force=False):
    now_lt = time.localtime()
    today_str = time.strftime("%Y-%m-%d", now_lt)
    stamp_file = os.path.join(BASE_DIR, ".morning_digest_date")

    if not force:
        if now_lt.tm_hour != 8:
            return
        if os.path.isfile(stamp_file) and open(stamp_file, "r", encoding="utf-8").read().strip() == today_str:
            return

    try:
        up_sec = int(float(open("/proc/uptime").read().split()[0]))
        days, rem = divmod(up_sec, 86400)
        hours, rem = divmod(rem, 3600)
        mins = rem // 60
        uptime_str = f"{days} дн. {hours} ч. {mins} мин." if days else f"{hours} ч. {mins} мин."
    except Exception:
        uptime_str = "N/A"

    try:
        la = " ".join(open("/proc/loadavg").read().split()[:3])
    except Exception:
        la = "N/A"

    try:
        mem = {l.split()[0].rstrip(":"): int(l.split()[1]) for l in open("/proc/meminfo") if len(l.split()) >= 2}
        ram_avail = mem.get("MemAvailable", mem.get("MemFree", 0)) // 1024
        ram_tot = mem.get("MemTotal", 0) // 1024
        ram_str = f"свободно `{ram_avail} МБ` из `{ram_tot} МБ`"
    except Exception:
        ram_str = "N/A"

    def _badge(st):
        if st in ("OK", "UP"):
            return f"🟢 {st}"
        if st in ("HEALED", "PAUSED(game)"):
            return f"🟡 {st}"
        if st == "N/A":
            return "⚪ N/A"
        return f"🔴 {st}"

    digest_text = chr(10).join([
        f"☀️ **Утренний дайджест роутера ({today_str}):**",
        f"⏱️ **Аптайм:** `{uptime_str}` | **Load:** `{la}`",
        f"🌡️ **CPU:** `{get_cpu_temp()}`",
        f"🧠 **ОЗУ:** {ram_str} | **Swap:** `{sw_info}`",
        f"💽 **Накопитель:** {get_disk_usage(BASE_DIR)}",
        "",
        "🛠️ **Службы:**",
        f"• ASSISTbot (8096): {_badge('UP')} | Nginx: {_badge(ng)}",
        f"• VoceChat (3000): {_badge(vc)} | TorrServer (8090): {_badge(ts)}",
        f"• FileBrowser (8095): {_badge(fb)}",
        "",
        f"📊 **Патруль за 24 ч:** {summarize_patrol_24h()}",
    ])

    cfg = json.load(open(os.path.join(BASE_DIR, "config.json"), encoding="utf-8"))
    vc_url = str(cfg.get("vocechat_url") or cfg.get("vc_url") or "http://127.0.0.1:3000").rstrip("/")
    vc_key = ""
    for k in ("vocechat_bot_key", "vocechat_api_key", "bot_api_key", "vocechat_token", "bot_token", "token"):
        if cfg.get(k):
            vc_key = str(cfg[k]).strip()
            break
    uid = 1
    for k in ("admin_uid", "owner_uid", "admin_id", "owner_id", "user_id"):
        if cfg.get(k) is not None and str(cfg[k]).isdigit():
            uid = int(cfg[k])
            break

    if not vc_key:
        log_msg("WARN: в config.json не найден vocechat_bot_key для отправки дайджеста")
        return

    try:
        req = urllib.request.Request(
            f"{vc_url}/api/bot/send_to_user/{uid}",
            data=digest_text.encode("utf-8"),
            headers={"x-api-key": vc_key, "content-type": "text/markdown"},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=8).read()
        if not force:
            open(stamp_file, "w", encoding="utf-8").write(today_str)
        log_msg(f"DIGEST: утренний дайджест отправлен в VoceChat (uid={uid})")
    except Exception as e:
        log_msg(f"WARN: ошибка отправки дайджеста в VoceChat: {e}")


def main():
    if check_http("http://127.0.0.1:8096/"):
        ng, ng_warn = check_nginx_health()
        vc, vc_warn = check_vocechat_health()
        ts, ts_warn = check_torrserver_health()
        fb, fb_warn = check_filebrowser_health()
        sw_info, sw_warn = check_swap_health()
        if any((ng_warn, vc_warn, ts_warn, fb_warn, sw_warn)):
            prefix = "WARN"
        elif "HEALED" in (ng, vc, ts, fb):
            prefix = "HEALED"
        else:
            prefix = "OK"
        log_msg(f"{prefix}: bot:8096=UP, nginx={ng}, vocechat:3000={vc}, torrserver:8090={ts}, filebrowser:8095={fb}, {sw_info}")
        notify_patrol_warn("nginx", ng_warn)
        notify_patrol_warn("vocechat", vc_warn)
        notify_patrol_warn("torrserver", ts_warn)
        notify_patrol_warn("filebrowser", fb_warn)
        notify_patrol_warn("swap", sw_warn)
        return

    log_msg("WARN: bot:8096 не отвечает, запускаю восстановление...")
    try:
        py_compile.compile(BOT_PY, doraise=True)
    except Exception as e:
        if os.path.isfile(LAST_GOOD):
            shutil.copy2(LAST_GOOD, BOT_PY)
            log_msg(f"ROLLBACK: ошибка синтаксиса ({e}), восстановлен last_good")

    restart_bot()
    if check_http("http://127.0.0.1:8096/"):
        log_msg("HEALED: router_bot.py успешно перезапущен")
        return

    if os.path.isfile(LAST_GOOD):
        shutil.copy2(LAST_GOOD, BOT_PY)
        log_msg("ROLLBACK: бот не поднялся после рестарта, откат на last_good")
        restart_bot()
        if check_http("http://127.0.0.1:8096/"):
            log_msg("HEALED: бот восстановлен после отката на last_good")
            return

    log_msg("ERROR: не удалось поднять router_bot.py")

if __name__ == "__main__":
    main()
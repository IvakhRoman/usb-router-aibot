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


def check_torrserver_health():
    if check_http("http://127.0.0.1:8090/"):
        return "OK", ""
    ssd_dir = os.path.dirname(os.path.abspath(BASE_DIR))
    bins = [
        os.path.join(ssd_dir, "torrserver", "TorrServer"),
        os.path.join(ssd_dir, "torrserver", "torrserver"),
        "/opt/bin/TorrServer",
        "/opt/bin/torrserver",
    ]
    bin_path = next((b for b in bins if os.path.isfile(b) and os.access(b, os.X_OK)), "")
    init_scripts = sorted(glob.glob("/opt/etc/init.d/*torrserver*"))
    stack_sh = os.path.join(ssd_dir, "start_stack.sh")
    if not bin_path and not init_scripts and not os.path.isfile(stack_sh):
        return "N/A", ""
    try:
        subprocess.run(["pkill", "-f", "TorrServer"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1)
        if bin_path:
            ts_dir = os.path.dirname(bin_path)
            subprocess.Popen(
                [bin_path, "--port", "8090", "--path", ts_dir],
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
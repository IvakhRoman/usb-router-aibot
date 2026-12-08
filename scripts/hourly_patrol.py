#!/opt/bin/python3
import os
import subprocess
import time
import urllib.request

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


def check_port(port):
    try:
        with urllib.request.urlopen(f"http://localhost:{port}/echo", timeout=3) as r:
            return r.status == 200
    except Exception:
        return False

def check_ping(host):
    result = subprocess.run(["ping", "-c", "1", "-W", "2", host], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return result.returncode == 0

def main():
    if not check_port(8090):
        print("TorrServer не отвечает на порту 8090, перезапуск...")
        subprocess.Popen(
            ["/tmp/mnt/TORRENT/torrserver/TorrServer-linux-arm64", "-p", "8090", "-d", "/tmp/mnt/TORRENT/torrserver"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    if not check_ping("8.8.8.8"):
        print("Проблемы с доступом к интернету, проверьте соединение.")

if __name__ == "__main__":
    main()

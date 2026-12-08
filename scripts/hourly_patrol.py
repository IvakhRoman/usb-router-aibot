#!/opt/bin/python3
import os as _os
_BOT_DIR = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_SSD_DIR = _os.path.dirname(_BOT_DIR)
import os
import subprocess
import time
import urllib.request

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
            [f"{_SSD_DIR}/torrserver/TorrServer-linux-arm64", "-p", "8090", "-d", f"{_SSD_DIR}/torrserver"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    if not check_ping("8.8.8.8"):
        print("Проблемы с доступом к интернету, проверьте соединение.")

if __name__ == "__main__":
    main()

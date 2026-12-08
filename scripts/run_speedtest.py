import re, subprocess, time, urllib.request, ssl

def get_ping():
    try:
        out = subprocess.check_output(["ping", "-c", "3", "-W", "2", "1.1.1.1"], stderr=subprocess.STDOUT, text=True, timeout=8)
        m = re.search(r"(?:min/avg/max[^=]*=|rtt[^=]*=)\s*[0-9.]+/([0-9.]+)/", out)
        if m:
            return f"{float(m.group(1)):.1f} мс"
    except Exception:
        pass
    return "н/д"

def curl_test(url):
    try:
        out = subprocess.check_output(
            ["curl", "-s", "-L", "-k", "-o", "/dev/null", "-w", "%{http_code} %{speed_download}", "--max-time", "20", url],
            stderr=subprocess.DEVNULL, text=True, timeout=24
        ).strip()
        parts = out.split()
        code = parts[0] if parts else "000"
        spd = float(parts[1]) if len(parts) > 1 else 0.0
        return code, spd
    except Exception:
        return "000", 0.0

def py_test(url):
    ctx = ssl._create_unverified_context()
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    t0 = time.monotonic()
    total = 0
    with urllib.request.urlopen(req, timeout=18, context=ctx) as resp:
        while True:
            chunk = resp.read(262144)
            if not chunk:
                break
            total += len(chunk)
            if time.monotonic() - t0 >= 12:
                break
    dt = max(time.monotonic() - t0, 0.001)
    return total / dt

pg = get_ping()
urls = [
    "https://speed.cloudflare.com/__down?bytes=50000000",
    "http://ash-speed.hetzner.com/100MB.bin",
    "http://speedtest.tele2.net/100MB.bin",
]
best_spd = 0.0
used_host = None
last_code = "000"
for u in urls:
    code, spd = curl_test(u)
    last_code = code
    if spd > 0 and code.startswith("2"):
        used_host = u.split("/")[2]
        best_spd = spd
        break
    try:
        spd2 = py_test(u)
        if spd2 > 0:
            used_host = u.split("/")[2]
            best_spd = spd2
            break
    except Exception:
        pass

print("🚀 **Тест скорости (ASUS RT-BE92U):**")
print(f"• ⚡ Пинг (1.1.1.1): {pg}")
if best_spd > 0:
    mbps = (best_spd * 8) / 1_000_000
    mbs = best_spd / 1_048_576
    if used_host:
        print(f"• 🌐 Источник: {used_host}")
    print(f"• ⬇️ Загрузка: {mbps:.1f} Мбит/с ({mbs:.1f} МБ/с)")
else:
    print(f"• ⚠️ Замер загрузки не вернул поток (последний HTTP-код: {last_code})")

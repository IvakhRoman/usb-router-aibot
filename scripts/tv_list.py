#!/opt/bin/python3
import json
import urllib.request

try:
    req = urllib.request.Request(
        "http://localhost:8090/torrents",
        data=b'{"action":"list"}',
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=4) as resp:
        items = json.loads(resp.read().decode("utf-8") or "[]")

    if not items:
        print("Список на ТВ пока пуст.")
    else:
        lines = [f"🎬 **На ТВ в TorrServer ({len(items)}):**"]
        for i, x in enumerate(items[:35], 1):
            title = x.get("title") or x.get("name") or "Без названия"
            lines.append(f"{i}. {title}")
        print("\n".join(lines))
except Exception as e:
    print(f"Ошибка опроса TorrServer: {e}")

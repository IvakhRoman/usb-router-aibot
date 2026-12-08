#!/opt/bin/python3
import json
import os
import urllib.error
import urllib.request

try:
    req = urllib.request.Request(
        os.environ.get("TORRSERVER_URL", "http://localhost:8090").rstrip("/") + "/torrents",
        data=b'{"action":"list"}',
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=4) as resp:
        items = json.loads(resp.read().decode("utf-8") or "[]")

    if isinstance(items, dict):
        items = items.get("torrents") or items.get("items") or []
    if not isinstance(items, list):
        items = []
    items = [x for x in items if isinstance(x, dict)]

    if not items:
        print("Список на ТВ пока пуст.")
    else:
        lines = [f"🎬 **На ТВ в TorrServer ({len(items)}):**"]
        for i, x in enumerate(items[:35], 1):
            title = str(x.get("title") or x.get("name") or "Без названия").strip() or "Без названия"
            lines.append(f"{i}. {title}")
        if len(items) > 35:
            lines.append(f"… и ещё {len(items) - 35}")
        print("\n".join(lines))
except urllib.error.URLError as e:
    print(f"TorrServer недоступен: {getattr(e, 'reason', e)}")
except json.JSONDecodeError as e:
    print(f"TorrServer вернул некорректный ответ: {e}")
except Exception as e:
    print(f"Ошибка опроса TorrServer: {e}")

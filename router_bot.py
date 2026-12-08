import os as _os

def _load_skills():
    try:
        import os as _os
        _p = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), 'SKILLS.md')
        if _os.path.isfile(_p):
            with open(_p, 'r', encoding='utf-8') as _f:
                return _f.read().strip()
    except Exception:
        pass
    return ''

_BOT_DIR = _os.path.dirname(_os.path.abspath(__file__))
_SSD_DIR = _os.path.dirname(_BOT_DIR)
import socket; socket.setdefaulttimeout(20)
import json, os, re, ssl, subprocess, threading, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer

os.environ["PATH"] = "/opt/bin:/opt/sbin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
os.environ["SSL_CERT_FILE"] = "/opt/etc/ssl/certs/ca-certificates.crt"
CFG_PATH = f"{_BOT_DIR}/config.json"
SEEN_MIDS = set()
LAST_SEARCH = {}
BLOCKED = ("mkfs", "nvram erase", "mtd-erase", "rm -rf /", "dd if=")

SYSTEM_PROMPT = (
    "Ты универсальный ИИ-ассистент и администратор роутера ASUS RT-BE92U. Отвечай на любые общие вопросы, подборки и советы на русском языке.\n"
    "Если пользователь просит проверить состояние, температуру, память, диск или запущенные программы роутера — выведи ТОЛЬКО <status>.\n"
    "Если пользователь просит найти и сразу добавить/включить КОНКРЕТНЫЙ фильм или сериал на ТВ — извлеки только чистое название (без слов фильм, сериал, на ТВ, найди и добавь) и выведи ТОЛЬКО <search_add>Название</search_add>.\n"
    "Если пользователь просит найти раздачи КОНКРЕТНОГО фильма или сериала для выбора — извлеки только чистое название и выведи ТОЛЬКО <search>Название</search>.\n"
    "Если пользователь просит подобрать фильмы по жанру/настроению или посоветовать — ответь списком фильмов текстом, НЕ используй теги <search> и <search_add>.\n"
    "Если пользователь просит выполнить системную команду на роутере — выведи ТОЛЬКО <cmd>команда</cmd>."
)

def load_cfg():
    with open(CFG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)

def get_status():
    res = []
    for p in ("/sys/class/thermal/thermal_zone0/temp", "/proc/dmu/temperature"):
        if os.path.exists(p):
            nums = re.findall(r"\d+", open(p).read())
            if nums:
                v = float(nums[0])
                res.append(f"**Температура CPU:** {v/1000.0 if v>1000 else v:.1f} °C")
                break
    up = float(open("/proc/uptime").read().split()[0])
    res.append(f"**Аптайм:** {int(up//86400)}д {int((up%86400)//3600)}ч {int((up%3600)//60)}м")
    mem = {l.split()[0].rstrip(":"): int(l.split()[1]) for l in open("/proc/meminfo") if len(l.split()) >= 2}
    res.append(f"**ОЗУ:** доступно {mem.get('MemAvailable', mem.get('MemFree', 0))/1024:.0f} МБ из {mem.get('MemTotal', 0)/1024:.0f} МБ")
    sw_tot = mem.get("SwapTotal", 0) / 1024
    sw_free = mem.get("SwapFree", 0) / 1024
    if sw_tot > 0:
        sw_used = max(0.0, sw_tot - sw_free)
        res.append(f"**Swap:** занято {sw_used:.0f} МБ из {sw_tot:.0f} МБ ({sw_used * 100 / sw_tot:.0f}%)")
    else:
        res.append("**Swap:** отключён")
    st = os.statvfs(f"{_SSD_DIR}")
    res.append(f"**SSD:** свободно {(st.f_bavail*st.f_frsize)/(1024**3):.1f} ГБ из {(st.f_blocks*st.f_frsize)/(1024**3):.1f} ГБ")
    apps = {"nginx": "Nginx", "vocechat-server": "VoceChat", "filebrowser": "FileBrowser", "TorrServer": "TorrServer", "router_bot.py": "ASSISTbot"}
    found = {k: [] for k in apps}
    for pid in os.listdir("/proc"):
        if pid.isdigit():
            try:
                c = open(f"/proc/{pid}/cmdline", "rb").read().replace(b"\x00", b" ").decode("utf-8", "ignore")
                comm = open(f"/proc/{pid}/comm", "r", encoding="utf-8", errors="ignore").read().strip() if os.path.exists(f"/proc/{pid}/comm") else ""
                full_proc = f"{c} {comm}".lower()
                for k in apps:
                    if k.lower() in full_proc:
                        found[k].append(pid)
            except Exception:
                pass
    res.append("\n**Запущенные программы:**")
    for k, name in apps.items():
        res.append(f"- {'✅' if found[k] else '❌'} {name}" + (f" (PID: {', '.join(found[k])})" if found[k] else " — не запущен"))
    return "\n".join(res)
def search_torrents(query):
    import html, urllib.parse
    q_clean = re.sub(r"\s+(?:202[0-9]|199[0-9])$", "", str(query or "").strip()).strip()
    if not q_clean:
        return []
    def _norm(it):
        mag = it.get("link") or it.get("magnet") or ""
        sz = it.get("sizeName") or it.get("size") or "—"
        return {"title": it.get("title") or q_clean, "name": it.get("name") or q_clean, "link": mag, "magnet": mag, "poster": it.get("poster") or "", "size": str(sz), "sizeName": str(sz), "tracker": it.get("tracker") or "Rutor", "sid": int(it.get("sid") or 0), "pir": int(it.get("pir") or 0)}
    try:
        idx_p = f"{_BOT_DIR}/scripts/movies_index.json"
        if os.path.exists(idx_p):
            idx = json.load(open(idx_p, encoding="utf-8"))
            if q_clean.isdigit() and q_clean in idx and idx[q_clean].get("magnet"):
                return [_norm(idx[q_clean])]
            for v in idx.values():
                if v.get("name", "").lower() == q_clean.lower() and v.get("magnet"):
                    return [_norm(v)]
    except Exception:
        pass
    q = urllib.parse.quote(q_clean)
    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    cands = []
    try:
        h = (subprocess.run(["curl", "-sL", "-A", ua, "--max-time", "6", f"http://new-rutor.org/search/0/0/100/2/{q}"], capture_output=True, timeout=8).stdout or b"").decode("utf-8", "ignore")
        for tr_b in re.findall(r'<tr class=["\'](?:gai|tum)["\']>(.*?)</tr>', h, re.S):
            tm = re.search(r'href=["\']/torrent/(\d+)/[^"\']*["\']>([^<]+)</a>', tr_b)
            sm = re.search(r'>([0-9.,]+(?:\s|&nbsp;)*(?:GB|MB|TB|ГБ|МБ|ТБ))<', tr_b, re.I)
            gm = re.search(r'class=["\']green["\'][^>]*>(?:<[^>]+>|\s|&nbsp;)*(\d+)', tr_b)
            rm = re.search(r'class=["\']red["\'][^>]*>(?:<[^>]+>|\s|&nbsp;)*(\d+)', tr_b)
            if tm and gm:
                sid, pir = int(gm.group(1)), int(rm.group(1)) if rm else 0
                title = html.unescape(tm.group(2)).strip()
                if sid >= 10 and not any(b in title.lower() for b in ("трейлер", "тизер", "trailer")):
                    sz = html.unescape(sm.group(1)).replace("\xa0", " ").strip() if sm else "—"
                    cands.append({"tid": tm.group(1), "title": title, "size": sz, "sid": sid, "pir": pir})
    except Exception:
        pass
    cands.sort(key=lambda x: (0 if re.search(r"(?:\b(?:camrip|hdcam|ts|telesync|tc)\b|телесинк|экранка)", x["title"], re.I) else 1, x["sid"] * 10 + x["pir"]), reverse=True)
    res = []
    for c in cands[:3]:
        try:
            pg = (subprocess.run(["curl", "-sL", "-A", ua, "--max-time", "5", f"http://new-rutor.org/torrent/{c['tid']}"], capture_output=True, timeout=7).stdout or b"").decode("utf-8", "ignore")
            m = re.search(r'href=["\'](magnet:\?xt=urn:btih:[^"\']+)["\']', pg)
            if m:
                c["magnet"] = html.unescape(m.group(1)); pm = re.search(r'id=["\']details["\'](.*)', pg, re.S); imgs = re.findall(r'<img[^>]+src=["\'](https?://[^"\']+)["\']', (pm.group(1)[:15000] if pm else pg[:20000]), re.I); c["poster"] = next((u for u in imgs if not any(x in u.lower() for x in ("/parse/", "rating", "banner", "counter", "smile", "logo", ".gif", "button", "icon"))), "")
                res.append(_norm(c))
        except Exception:
            pass
    return res

import os,sys; sys.path.insert(0,os.path.dirname(__file__)); from mem_ext import ask_ai

def _old_ask_ai(cfg, msgs):
    import json, subprocess
    url = "https://openrouter.ai/api/v1/chat/completions"
    body = json.dumps({
        "model": cfg["model"],
        "messages": msgs,
        "temperature": 0.3,
        "max_tokens": 700,
    }).encode("utf-8")
    cmd = [
        "curl", "-sSk", "--max-time", "35", "-X", "POST", url,
        "-H", "Authorization: Bearer " + cfg["openrouter_api_key"],
        "-H", "Content-Type: application/json",
        "-H", "Accept: application/json",
        "-H", "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "-H", "HTTP-Referer: https://localhost",
        "-H", "X-Title: ASSISTbot",
        "--data-binary", "@-",
    ]
    p = subprocess.run(cmd, input=body, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    raw = p.stdout.decode("utf-8", errors="ignore").strip()
    if not raw:
        err = p.stderr.decode("utf-8", errors="ignore").strip()
        raise RuntimeError(f"Пустой ответ OpenRouter (code={p.returncode}): {err or 'нет данных'}")
    data = json.loads(raw)
    if "choices" in data and data["choices"]:
        return data["choices"][0]["message"]["content"].strip()
    err_msg = (data.get("error") or {}).get("message") if isinstance(data, dict) else str(data)
    raise RuntimeError(f"OpenRouter API: {err_msg or raw[:180]}")


import threading
_REQ_CTX = threading.local()
_SYS_BLOCK_RE = re.compile(
    r"(?:^|\b)(?:статус|status|патруль|patrol|перезагруз\w*|ребут\w*|reboot|лог\b|logs?\b|скрипт\w*|script\w*|конфиг\w*|config\w*|память|диск\w*|температур\w*|wi-?fi|роутер\w*|router|ssh|shell|bash|терминал\w*|выполни|запусти|останови|процесс\w*|ps\b|top\b|kill\w*|entware|ip\b|пинг\w*|ping|торрсервер\s+перезап\w*)(?:\b|$)",
    flags=re.I,
)
if "_raw_ask_ai" not in globals():
    _raw_ask_ai = ask_ai


def _load_catalog_hint():
    import json, os
    idx_path = f"{_BOT_DIR}/scripts/movies_index.json" if os.path.isfile(f"{_BOT_DIR}/scripts/movies_index.json") and os.path.getsize(f"{_BOT_DIR}/scripts/movies_index.json") > 100 else f"{_BOT_DIR}/movies_index.json"
    if not os.path.isfile(idx_path):
        return ""
    try:
        data = json.load(open(idx_path, encoding="utf-8"))
        items = data if isinstance(data, list) else (data.get("movies") or data.get("items") or list(data.values()))
        titles = []
        for it in items:
            if isinstance(it, dict) and it.get("title"):
                sd = it.get("seeds") or it.get("sid") or "?"
                titles.append(f"- {it['title']} (сиды: {sd})")
            if len(titles) >= 25:
                break
        return "\n".join(titles)
    except Exception:
        return ""


def ask_ai(cfg, msgs, *args, **kwargs):
    cur_uid = getattr(_REQ_CTX, "uid", None)
    admin_uid = cfg.get("admin_uid", 1)
    if cur_uid is not None and cur_uid != admin_uid:
        user_q = ""
        if isinstance(msgs, list):
            for m in reversed(msgs):
                if isinstance(m, dict) and m.get("role") == "user":
                    user_q = str(m.get("content") or "")
                    break
        if _SYS_BLOCK_RE.search(user_q):
            return "⛔ Доступ ограничен: в этом режиме доступны только поиск, новинки, добавление и удаление фильмов."
        yr = __import__("datetime").datetime.now().year
        dt = __import__("datetime").datetime.now().strftime("%d.%m.%Y")
        cat_hint = _load_catalog_hint()
        cat_block = f"\nАктуальные раздачи 2025–2026 в локальной базе кинозала:\n{cat_hint}\n" if cat_hint else ""
        safe_msgs = [
            {
                "role": "system",
                "content": (
                    ((f"Сегодня {dt} (текущий год — {yr}). Ты кино-ассистент домашнего кинотеатра #КИНОЗАЛ. "
                    "НИКОГДА не говори про октябрь 2023 года и не утверждай, что у тебя нет информации о фильмах 2024–2026 годов. "
                    "Отвечай ТОЛЬКО на вопросы о фильмах, сериалах, мультфильмах и подборе кино, опираясь на актуальный каталог ниже. "
                    "На любые системные команды, вопросы о роутере, сервере, файлах или посторонние темы не про кино "
                    "отвечай коротким отказом: здесь доступны только поиск, добавление и удаление фильмов."
                    + cat_block) + ("\n\n" + _load_skills() if _load_skills() else ""))
                ),
            },
            {"role": "user", "content": user_q},
        ]
        return _old_ask_ai(cfg, safe_msgs)
    return _raw_ask_ai(cfg, msgs, *args, **kwargs)


def send_chat(cfg, target, uid, text):
    url = f"http://127.0.0.1:3000/api/bot/send_to_group/{target.get('gid')}" if isinstance(target, dict) and target.get("gid") else f"http://127.0.0.1:3000/api/bot/send_to_user/{uid}"
    urllib.request.urlopen(urllib.request.Request(url, data=text.encode("utf-8"), headers={"x-api-key": cfg["vocechat_bot_key"], "Content-Type": "text/markdown"}), timeout=15).read()
def transcribe_voice(cfg, detail):
    import base64, tempfile, urllib.parse
    props = detail.get("properties") or {}
    ct = str(detail.get("content_type") or props.get("content_type") or detail.get("type") or "").lower()
    fpath = str(detail.get("content") or props.get("file_path") or "").strip()
    if not fpath:
        return ""
    raw = b""
    for u in (
        f"http://127.0.0.1:3000/api/resource/file?file_path={urllib.parse.quote(fpath)}",
        f"http://127.0.0.1:3000/api/bot/file?file_path={urllib.parse.quote(fpath)}",
        f"http://127.0.0.1:3000/api/resource/file/{urllib.parse.quote(fpath)}",
    ):
        try:
            req = urllib.request.Request(u, headers={"x-api-key": cfg["vocechat_bot_key"]})
            with urllib.request.urlopen(req, timeout=10) as r:
                data = r.read()
                if data and len(data) > 100 and not data.lstrip().startswith(b"<"):
                    raw = data
                    break
        except Exception as e:
            print("VOICE_DL_ERR:", u, e, flush=True)
    if not raw:
        return ""
    fmt = "mp3" if ("mp3" in ct or fpath.lower().endswith(".mp3")) else "wav"
    if shutil.which("ffmpeg"):
        try:
            with tempfile.NamedTemporaryFile(suffix=".in", delete=True) as fin, tempfile.NamedTemporaryFile(suffix=".wav", delete=True) as fout:
                fin.write(raw)
                fin.flush()
                r_ff = subprocess.run(["ffmpeg", "-y", "-i", fin.name, "-ar", "16000", "-ac", "1", "-f", "wav", fout.name], capture_output=True, timeout=12)
                if r_ff.returncode == 0:
                    wav_d = open(fout.name, "rb").read()
                    if len(wav_d) > 200:
                        raw, fmt = wav_d, "wav"
        except Exception as e:
            print("VOICE_FF_ERR:", e, flush=True)
    b64 = base64.b64encode(raw).decode("ascii")
    for m_name in ("openai/gpt-4o-mini-audio-preview", "openai/gpt-4o-audio-preview"):
        body = json.dumps({
            "model": m_name,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "text", "text": "Расшифруй голосовую команду на русском языке дословно, без кавычек, знаков препинания в конце и пояснений. Числительные пиши цифрами (например: добавь 8, новинки фильмов, найди Человек с мешком)."},
                    {"type": "input_audio", "input_audio": {"data": b64, "format": fmt}}
                ]
            }],
            "temperature": 0.0
        }).encode("utf-8")
        try:
            req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=body, headers={"Authorization": "Bearer " + cfg["openrouter_api_key"], "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=25, context=ssl.create_default_context()) as r:
                out_txt = json.loads(r.read().decode("utf-8"))["choices"][0]["message"]["content"].strip().strip('."\'')
                if out_txt:
                    return out_txt
        except Exception as e:
            print("VOICE_API_ERR:", m_name, e, flush=True)
    return ""

def handle_delete_movie(cfg, target, uid, q_raw):
    q = re.sub(r"^(?:удалить|удаляет|удали)\s+(?:фильм\s+|раздачу\s+|с\s+тв\s+|на\s+тв\s+|из\s+торрсервера\s+)?", "", q_raw.strip(), flags=re.I).strip(" .!?\"'")
    torrs = []
    for act in ("list", "get"):
        try:
            res = ts_api({"action": act})
            if isinstance(res, list):
                torrs = res
                break
            if isinstance(res, dict):
                for k in ("torrents", "list", "data", "items", "result"):
                    if isinstance(res.get(k), list):
                        torrs = res[k]
                        break
            if torrs:
                break
        except Exception:
            pass
    if not torrs:
        send_chat(cfg, target, uid, "⚠️ Список TorrServer пуст или недоступен.")
        return True

    if not q:
        lines = [f"{i+1}. {t.get('title') or t.get('name') or 'Без названия'}" for i, t in enumerate(torrs[:30]) if isinstance(t, dict)]
        send_chat(cfg, target, uid, "Сейчас в TorrServer:\n" + "\n".join(lines) + "\n\nНапишите: `удалить <название>` или `удалить <номер>`.")
        return True

    matched = []
    if q.isdigit():
        idx = int(q) - 1
        if 0 <= idx < len(torrs) and isinstance(torrs[idx], dict):
            matched = [torrs[idx]]
    else:
        ql = q.lower()
        for t in torrs:
            if isinstance(t, dict) and ql in " ".join(str(t.get(k) or "") for k in ("title", "name")).lower():
                matched.append(t)

    if not matched:
        send_chat(cfg, target, uid, f"В TorrServer не найдено фильмов по запросу «{q}».")
        return True

    removed = []
    for t in matched:
        hsh = t.get("hash") or ""
        lnk = t.get("link") or t.get("magnet") or ""
        ttl = t.get("title") or t.get("name") or q
        ok = False
        for p_rem in ({"action": "rem", "hash": hsh}, {"action": "rem", "link": lnk}, {"action": "delete", "hash": hsh}):
            if not (p_rem.get("hash") or p_rem.get("link")):
                continue
            try:
                ts_api(p_rem)
                ok = True
                break
            except Exception:
                pass
        if ok:
            removed.append(ttl)

    if removed:
        send_chat(cfg, target, uid, "🗑️ Удалено из TorrServer:\n" + "\n".join(f"• {n}" for n in removed))
    else:
        send_chat(cfg, target, uid, f"⚠️ Нашёл «{q}», но TorrServer отклонил удаление.")
    return True

def handle_fresh_movies_cmd(cfg, target, uid, q_raw):
    import json, os, re, subprocess
    idx_path = f"{_BOT_DIR}/scripts/movies_index.json" if os.path.isfile(f"{_BOT_DIR}/scripts/movies_index.json") and os.path.getsize(f"{_BOT_DIR}/scripts/movies_index.json") > 100 else f"{_BOT_DIR}/movies_index.json"
    fresh_script = f"{_BOT_DIR}/fresh_movies.py"
    if (not os.path.isfile(idx_path) or os.path.getsize(idx_path) < 50) and os.path.isfile(fresh_script):
        try:
            subprocess.run(["/opt/bin/python3", fresh_script], timeout=45, check=False)
        except Exception:
            pass

    items = []
    if os.path.isfile(idx_path):
        try:
            data = json.load(open(idx_path, encoding="utf-8"))
            if isinstance(data, list):
                items = data
            elif isinstance(data, dict):
                items = data.get("movies") or data.get("items") or list(data.values())
        except Exception:
            items = []

    items = [it for it in items if isinstance(it, dict) and (it.get("magnet") or it.get("link"))]
    m_yr = re.search(r"\b(202[456])\b", q_raw)
    yr_label = m_yr.group(1) if m_yr else "2026"
    if m_yr:
        yr_items = [it for it in items if m_yr.group(1) in str(it.get("title", "")) or str(it.get("year", "")) == m_yr.group(1)]
        if yr_items:
            items = yr_items

    def _swarm_key(x):
        sd = int(x.get("seeds") or x.get("sid") or 0)
        pr = int(x.get("peers") or x.get("leech") or x.get("leechers") or 0)
        return (sd >= 10, sd + pr, sd)

    items.sort(key=_swarm_key, reverse=True)
    top = items[:30]
    if not top:
        send_chat(cfg, target, uid, f"⚠️ Индекс свежих фильмов ({yr_label}) пока пуст. Запустите обновление списка или укажите точное название фильма.")
        return True

    LAST_FRESH_PICKS[str(uid)] = top
    if isinstance(target, dict) and target.get("gid"):
        LAST_FRESH_PICKS[f"g_{target.get('gid')}"] = top
    lines = [f"🎬 Новинки кино ({yr_label}, Rutor, топ-{len(top)} по сидам и пирам):"]
    for i, it in enumerate(top, 1):
        ttl = it.get("title") or "Без названия"
        sz = it.get("size") or ""
        sd = int(it.get("seeds") or it.get("sid") or 0)
        pr = int(it.get("peers") or it.get("leech") or it.get("leechers") or 0)
        sz_part = f" — {sz}" if sz else ""
        pr_part = f", пиры: {pr}" if pr else ""
        lines.append(f"{i}. {ttl}{sz_part} (сиды: {sd}{pr_part})")
    lines.append("")
    lines.append("Напишите «добавь <1–30>» (например: добавь 12), чтобы отправить на ТВ.")
    send_chat(cfg, target, uid, "\n".join(lines))
    return True



def _kinozal_get_ordered(uid, target):
    gid = target.get("gid") if isinstance(target, dict) else None
    for name in ("KINOZAL_LAST_LIST", "LAST_FRESH_PICKS", "LAST_SEARCH"):
        st = globals().get(name)
        if isinstance(st, dict):
            for k in ([f"g_{gid}", str(gid), gid] if gid else []) + ["kinozal_shared", str(uid), uid]:
                v = st.get(k)
                if isinstance(v, list) and v:
                    return v
            for v in st.values():
                if isinstance(v, list) and v:
                    return v
    return None


def _try_kinozal_add_by_text(cfg, target, uid, raw_hint=""):
    import base64, json, os, re, urllib.request

    num = None
    for cand in (raw_hint, locals().get("q_raw"), locals().get("num_str"), locals().get("text")):
        if isinstance(cand, int) and cand > 0:
            num = cand
            break
        if isinstance(cand, str) and cand.strip():
            m = re.search(r"(?:добавь|кинь|включи|на\s+тв)?\s*(\d{1,2})\b", cand.strip(), flags=re.I)
            if m:
                num = int(m.group(1))
                break

    if not num:
        return False

    gid = target.get("gid") if isinstance(target, dict) else None
    pool = None
    for store_name in ("KINOZAL_LAST_LIST", "LAST_FRESH_PICKS", "LAST_SEARCH"):
        st = globals().get(store_name)
        if isinstance(st, dict):
            keys = ["kinozal_shared", str(uid), uid]
            if gid:
                keys = [f"g_{gid}", str(gid), gid] + keys
            for k in keys:
                v = st.get(k)
                if isinstance(v, list) and v:
                    pool = v
                    break
            if not pool:
                for v in st.values():
                    if isinstance(v, list) and v:
                        pool = v
                        break
        if pool:
            break

    # Восстанавливаем актуальный список 1..30 из индекса, если бот был перезапущен
    if not pool and callable(globals().get("format_kinozal_showcase")):
        for p in (f"{_BOT_DIR}/scripts/movies_index.json", f"{_BOT_DIR}/movies_index.json"):
            if os.path.isfile(p) and os.path.getsize(p) > 50:
                try:
                    raw_items = json.load(open(p, encoding="utf-8"))
                    if isinstance(raw_items, list) and raw_items:
                        _, ordered = globals()["format_kinozal_showcase"](raw_items)
                        if ordered:
                            pool = ordered
                            globals()["KINOZAL_LAST_LIST"] = {"kinozal_shared": ordered, str(uid): ordered}
                            break
                except Exception:
                    pass

    if not pool or num < 1 or num > len(pool):
        if callable(globals().get("send_chat")):
            send_chat(cfg, target, uid, f"⚠️ Номер {num} вне диапазона (доступны 1–{len(pool) if pool else 30}).")
        return True

    chosen = pool[num - 1]
    if isinstance(globals().get("LAST_SEARCH"), dict):
        globals()["LAST_SEARCH"][uid] = [chosen] + pool
        if gid:
            globals()["LAST_SEARCH"][f"g_{gid}"] = [chosen] + pool

    title = str(chosen.get("title") or "Фильм").strip()
    magnet = str(chosen.get("magnet") or chosen.get("link") or "").strip()
    detail_url = str(chosen.get("url") or "").strip()

    if not magnet.startswith("magnet:"):
        if callable(globals().get("send_chat")):
            send_chat(cfg, target, uid, f"⚠️ У позиции #{num} отсутствует magnet-ссылка.")
        return True

    poster = str(chosen.get("poster") or "").strip()
    if not poster and callable(globals().get("fetch_movie_poster")):
        try:
            poster = str(globals()["fetch_movie_poster"](title, detail_url=detail_url, magnet=magnet) or "").strip()
        except Exception:
            poster = ""

    c = cfg if isinstance(cfg, dict) else {}
    ts_url = str(
        c.get("torrserver_url")
        or c.get("ts_url")
        or os.environ.get("TORRSERVER_URL")
        or "http://127.0.0.1:8090"
    ).rstrip("/")
    ts_user = str(c.get("torrserver_user") or c.get("ts_user") or os.environ.get("TORRSERVER_USER") or "").strip()
    ts_pass = str(c.get("torrserver_pass") or c.get("ts_pass") or os.environ.get("TORRSERVER_PASS") or "").strip()

    payload = json.dumps({
        "action": "add",
        "link": magnet,
        "title": title,
        "poster": poster,
        "save_to_db": True,
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{ts_url}/torrents",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    if ts_user or ts_pass:
        token = base64.b64encode(f"{ts_user}:{ts_pass}".encode("utf-8")).decode("ascii")
        req.add_header("Authorization", f"Basic {token}")

    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            status = getattr(resp, "status", 200)
            if status >= 400:
                raise RuntimeError(f"HTTP {status}")
        if callable(globals().get("send_chat")):
            send_chat(cfg, target, uid, f"✅ Добавлено на ТВ (#{num}): **{title}**")
        return True
    except Exception as e:
        if callable(globals().get("send_chat")):
            send_chat(cfg, target, uid, f"⚠️ Ошибка отправки на ТВ (#{num}): {e}")
        return True


def handle_fresh_pick_add(cfg, target, uid, num_str):
    if _try_kinozal_add_by_text(cfg, target, uid, num_str):
        return True
    import inspect, re
    m = re.search(r"(\d{1,2})", str(num_str or ""))
    if not m:
        return False
    num = int(m.group(1))
    pool = _kinozal_get_ordered(uid, target)
    if not pool:
        send_chat(cfg, target, uid, "⚠️ Список новинок пуст. Сначала напишите «новые фильмы».")
        return True
    if num < 1 or num > len(pool):
        send_chat(cfg, target, uid, f"⚠️ Выберите номер от 1 до {len(pool)}.")
        return True
    chosen = pool[num - 1]
    if isinstance(globals().get("LAST_SEARCH"), dict):
        globals()["LAST_SEARCH"][uid] = [chosen] + pool
        if isinstance(target, dict) and target.get("gid"):
            globals()["LAST_SEARCH"][f"g_{target.get('gid')}"] = [chosen] + pool
    for fname, fn in list(globals().items()):
        if not callable(fn) or fname in ("handle_fresh_pick_add", "handle_fresh_movies_cmd", "show_local_fresh_movies"):
            continue
        if any(k in fname.lower() for k in ("add_torrent", "send_to_tv", "torrserver_add", "add_movie", "handle_add")):
            try:
                sig = inspect.signature(fn)
                params = list(sig.parameters.keys())
                if len(params) >= 4:
                    res = fn(cfg, target, uid, chosen)
                    if res is not False:
                        return True
                elif len(params) >= 2 and params[0] in ("cfg", "config"):
                    res = fn(cfg, chosen)
                    if res is not False:
                        return True
                elif len(params) == 1:
                    res = fn(chosen)
                    if res is not False:
                        return True
            except Exception:
                continue
    return False


def _ts_post(payload_obj):
    import json, urllib.request
    req = urllib.request.Request(
        "http://127.0.0.1:8090/torrents",
        data=json.dumps(payload_obj).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10) as r:
        raw = r.read().decode("utf-8", errors="ignore").strip()
        return json.loads(raw) if raw else {}


def _extract_rutor_poster(detail_url, ctx):
    import re, urllib.request
    if not detail_url or not detail_url.startswith("http"):
        return ""
    try:
        req = urllib.request.Request(detail_url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
        html = urllib.request.urlopen(req, timeout=8, context=ctx).read().decode("utf-8", errors="ignore")
        m_det = re.search(r'<table[^>]+id=["\']details["\'][^>]*>(.*?)</table>', html, re.S | re.I)
        block = m_det.group(1) if m_det else html
        block = re.split(r'<div[^>]+class=["\']hidewrap', block, flags=re.I)[0]
        for m_img in re.finditer(r'<img[^>]+src=["\'](https?://[^"\']+)["\']', block, re.I):
            u = m_img.group(1).strip()
            ul = u.lower()
            if any(b in ul for b in ("smile", "icon", "logo", "flag", "banner", "button", "rutor", "counter", "avatar", ".gif", "magnet", "download")):
                continue
            if u.startswith("http://") and any(h in ul for h in ("fastpic", "imageban", "ibb.co", "postimg", "imgur")):
                u = "https://" + u[7:]
            return u
    except Exception:
        pass
    return ""


def fetch_movie_poster(title, detail_url="", magnet=""):
    import json, os, re, ssl, urllib.parse, urllib.request

    idx_path = f"{_BOT_DIR}/scripts/movies_index.json" if os.path.isfile(f"{_BOT_DIR}/scripts/movies_index.json") and os.path.getsize(f"{_BOT_DIR}/scripts/movies_index.json") > 100 else f"{_BOT_DIR}/movies_index.json"
    if os.path.isfile(idx_path):
        try:
            data = json.load(open(idx_path, encoding="utf-8"))
            items = data if isinstance(data, list) else (data.get("movies") or data.get("items") or [])
            tl = (title or "").lower()
            for it in items:
                if not isinstance(it, dict):
                    continue
                p_url = (it.get("poster") or "").strip()
                if not p_url:
                    continue
                if magnet and it.get("magnet") and magnet[:60].lower() == str(it.get("magnet"))[:60].lower():
                    return p_url
                it_t = str(it.get("title") or "").lower()
                if tl and it_t and (tl[:26] in it_t or it_t[:26] in tl):
                    return p_url
        except Exception:
            pass

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    # 1. Прямая страница раздачи Rutor
    p_rutor = _extract_rutor_poster(detail_url, ctx)
    if p_rutor:
        return p_rutor

    clean = re.split(r"\(\d{4}\)|\[|WEB-DL|BDRip|HDRip|UHD|1080p|2160p|720p|Дубляж|\bот\b", title or "", flags=re.I)[0].strip(" /|-")
    m_yr = re.search(r"\b(202[0-9])\b", title or "")
    yr = m_yr.group(1) if m_yr else ""
    parts = [p.strip() for p in clean.split("/") if p.strip()]

    # 2. Поиск раздачи на Rutor по названию и забор постера из карточки
    if parts:
        for base_rutor in ("http://new-rutor.org", "http://rutor.info"):
            try:
                q_r = urllib.parse.quote(f"{parts[0]} {yr}".strip())
                req = urllib.request.Request(f"{base_rutor}/search/0/0/000/0/{q_r}", headers={"User-Agent": "Mozilla/5.0"})
                s_html = urllib.request.urlopen(req, timeout=7, context=ctx).read().decode("utf-8", errors="ignore")
                m_href = re.search(r'href=["\'](/torrent/\d+/[^"\']+)["\']', s_html, re.I)
                if m_href:
                    p_sr = _extract_rutor_poster(base_rutor + m_href.group(1), ctx)
                    if p_sr:
                        return p_sr
                break
            except Exception:
                pass

    # 3. Wikipedia API (RU / EN)
    for idx_p, q_term in enumerate(parts[:2]):
        lang = "ru" if re.search(r"[а-яА-ЯёЁ]", q_term) else "en"
        suffix = f"фильм {yr}".strip() if lang == "ru" else f"film {yr}".strip()
        try:
            u = (
                f"https://{lang}.wikipedia.org/w/api.php?action=query&generator=search"
                f"&gsrsearch={urllib.parse.quote(q_term + ' ' + suffix)}&gsrlimit=1"
                f"&prop=pageimages&pithumbsize=600&format=json"
            )
            req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
            wdata = json.loads(urllib.request.urlopen(req, timeout=7, context=ctx).read().decode("utf-8", errors="ignore"))
            pages = (wdata.get("query") or {}).get("pages") or {}
            for pg in pages.values():
                thumb = (pg.get("thumbnail") or {}).get("source") or ""
                if thumb.startswith("http"):
                    return thumb
        except Exception:
            pass

    # 4. iTunes Search API
    for q_term in parts[:2]:
        for extra in ("&country=ru", ""):
            try:
                u = f"https://itunes.apple.com/search?term={urllib.parse.quote(q_term)}{extra}&entity=movie&limit=1"
                req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
                idata = json.loads(urllib.request.urlopen(req, timeout=7, context=ctx).read().decode("utf-8", errors="ignore"))
                res = idata.get("results") or []
                if res and res[0].get("artworkUrl100"):
                    return res[0]["artworkUrl100"].replace("100x100bb", "600x600bb")
            except Exception:
                pass

    return ""

def handle_list_torrents(cfg, target, uid):
    import json, urllib.request
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:8090/torrents",
            data=json.dumps({"action": "list"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            raw = r.read().decode("utf-8", errors="ignore").strip()
            res = json.loads(raw) if raw else []
    except Exception as e:
        send_chat(cfg, target, uid, f"⚠️ TorrServer недоступен: {e}")
        return True

    torrs = res if isinstance(res, list) else (res.get("torrents") or res.get("list") or [])
    if not torrs:
        send_chat(cfg, target, uid, "Список фильмов в TorrServer сейчас пуст.")
        return True

    lines = ["📺 Сейчас в TorrServer (на ТВ):"]
    for i, t in enumerate(torrs, 1):
        if not isinstance(t, dict):
            continue
        ttl = t.get("title") or t.get("name") or "Без названия"
        sz_b = t.get("torrent_size") or t.get("size") or 0
        sz_txt = f" ({sz_b / (1024**3):.2f} GB)" if isinstance(sz_b, (int, float)) and sz_b > 1024**2 else ""
        lines.append(f"{i}. {ttl}{sz_txt}")
    lines.append("\nДля удаления напишите: «удалить <номер>» или «удалить <название>».")
    send_chat(cfg, target, uid, "\n".join(lines))
    return True

def ts_api(payload=None, **kwargs):
    import json, urllib.request
    if payload is None:
        payload = kwargs
    if isinstance(payload, dict) and payload.get("action") == "add" and not (payload.get("poster") or "").strip():
        if "fetch_movie_poster" in globals():
            try:
                p_found = fetch_movie_poster(payload.get("title", ""), payload.get("url", ""), payload.get("link", ""))
                if p_found:
                    payload["poster"] = p_found
            except Exception:
                pass
    req = urllib.request.Request(
        "http://127.0.0.1:8090/torrents",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=12) as r:
        raw = r.read().decode("utf-8", errors="ignore").strip()
        return json.loads(raw) if raw else {}


def sync_kinozal_members(cfg):
    import json, urllib.request
    bot_key = cfg.get("vocechat_bot_key") or ""
    if not bot_key:
        return
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:3000/api/bot/groups",
            headers={"x-api-key": bot_key},
        )
        raw = urllib.request.urlopen(req, timeout=6).read().decode("utf-8", errors="ignore")
        groups = json.loads(raw)
        if isinstance(groups, dict):
            groups = groups.get("groups") or groups.get("data") or []
        admin_uid = cfg.get("admin_uid", 1)
        au = set(cfg.get("allowed_uids") or [])
        changed = False
        for g in (groups if isinstance(groups, list) else []):
            if not isinstance(g, dict):
                continue
            gname = str(g.get("name") or "").lower()
            if "кинозал" in gname or len(groups) == 1:
                for m_uid in (g.get("members") or []):
                    if isinstance(m_uid, int) and m_uid != admin_uid and m_uid not in au:
                        au.add(m_uid)
                        changed = True
        if changed:
            cfg["allowed_uids"] = sorted(au)
            json.dump(cfg, open(f"{_BOT_DIR}/config.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    except Exception:
        pass


def is_fresh_movies_query(t):
    import re
    s = re.sub(r"[?!.,:;]+$", "", (t or "").strip().lower())
    s = re.sub(r"\s+", " ", s)
    prefixes = ("покажи ", "какие ", "список ", "дай ", "подскажи ", "выведи ", "мне ")
    changed = True
    while changed:
        changed = False
        for p in prefixes:
            if s.startswith(p):
                s = s[len(p):].strip()
                changed = True
    exact = {
        "новинки", "новинок", "новинки кино", "новинки фильмов",
        "новые фильмы", "свежие фильмы", "последние фильмы", "актуальные фильмы",
        "новое кино", "свежее кино", "премьеры", "премьеры кино", "релизы",
        "что нового", "что посмотреть",
        "фильмы 2024", "фильмы 2025", "фильмы 2026",
        "новые фильмы 2024", "новые фильмы 2025", "новые фильмы 2026",
        "новинки 2024", "новинки 2025", "новинки 2026",
    }
    return s in exact


def show_local_fresh_movies(cfg, target, uid, q_raw):
    import json, os, re

    idx_main = f"{_BOT_DIR}/movies_index.json"
    idx_sub = f"{_BOT_DIR}/scripts/movies_index.json"
    idx_path = idx_sub if (os.path.isfile(idx_sub) and os.path.getsize(idx_sub) > 100) else idx_main

    junk_re = re.compile(
        r"(?:\bFB2\b|\bEPUB\b|\bPDF\b|\bDJVU\b|\bMOBI\b|\bMP3\b|\bFLAC\b|\bPC\b|"
        r"сборник\s+произведений|аудиокнига|книга|журнал|"
        r"\[S\d+|\[E\d+|\bS\d{2}\b|\bE\d{2}\b|сезон\s*\d+|серии\s*\d+|эфир\s+от|\[\d+x\d+\]|выпуск\s*\d+|"
        r"уральские\s+пельмени|ну-ка,\s*все\s+вместе|comedy\s+club|"
        r"\bCAMRip\b|\bTS\b|\bTeleSynch\b|\bTC\b|\bWP\b|звук\s+с\s+TS|экранка)",
        re.I,
    )

    def _collect(node, out):
        if isinstance(node, list):
            for x in node:
                _collect(x, out)
        elif isinstance(node, dict):
            if node.get("magnet") or node.get("link") or node.get("url"):
                out.append(node)
            for v in node.values():
                if isinstance(v, (list, dict)):
                    _collect(v, out)

    def _dedup_clean(items):
        out, sm, st = [], set(), set()
        for it in items:
            if not isinstance(it, dict):
                continue
            ttl = str(it.get("title") or "").strip()
            mag = str(it.get("magnet") or it.get("link") or it.get("url") or "").strip()
            sd = int(it.get("seeds") or it.get("sid") or 0)
            pr = int(it.get("peers") or it.get("leech") or it.get("leechers") or 0)
            if not ttl or not mag.startswith("magnet:") or sd < 10 or junk_re.search(ttl):
                continue
            mk = mag[:60].lower()
            tk = re.sub(r"\(\d{4}\).*", "", ttl).strip().lower()
            if mk in sm or (tk and tk in st):
                continue
            sm.add(mk)
            if tk:
                st.add(tk)
            m_yr = re.search(r"\((202[456])\)", ttl)
            yr = m_yr.group(1) if m_yr else str(it.get("year") or "2026")
            it2 = dict(it)
            it2["title"] = ttl
            it2["year"] = yr
            it2["magnet"] = mag
            it2["seeds"] = sd
            it2["peers"] = pr
            out.append(it2)
        return out

    pool = []
    for p in (idx_sub, idx_main):
        if os.path.isfile(p):
            try:
                _collect(json.load(open(p, encoding="utf-8")), pool)
            except Exception:
                pass

    cleaned = _dedup_clean(pool)

    # Если чистых фильмов меньше 35 — добираем через родную search_torrents(query)
    if len(cleaned) < 42 and "search_torrents" in globals() and callable(globals()["search_torrents"]):
        st_fn = globals()["search_torrents"]
        queries = [
            "2026", "2026 WEB-DL", "2026 BDRip", "2026 1080p", "2026 4K",
            "2026 мультфильм", "2026 комедия", "2026 боевик", "2026 фантастика",
            "2025", "2025 WEB-DL", "2025 BDRip", "2025 мультфильм", "2025 комедия",
            "2024 WEB-DL", "2024 BDRip", "2024 1080p",
            "2023 WEB-DL", "2023 BDRip",
            "2026 HDRip", "2025 1080p", "2025 4K",
            "семейный", "приключения", "комедия", "боевик", "фантастика", "триллер", "драма",
        ]
        for q in queries:
            if len(cleaned) >= 55:
                break
            try:
                res = st_fn(q)
                if isinstance(res, list):
                    pool.extend(res)
                    cleaned = _dedup_clean(pool)
            except Exception:
                continue

        if cleaned:
            cleaned.sort(key=lambda x: (x["year"] == "2026", x["year"] == "2025", x["seeds"] + x["peers"]), reverse=True)
            for p in (idx_main, idx_sub):
                if os.path.isdir(os.path.dirname(p)):
                    try:
                        json.dump(cleaned[:55], open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
                    except Exception:
                        pass

    if not cleaned:
        if "handle_fresh_movies_cmd" in globals():
            return bool(handle_fresh_movies_cmd(cfg, target, uid, q_raw))
        return False

    m_yr = re.search(r"\b(202[456])\b", q_raw or "")
    yr_label = m_yr.group(1) if m_yr else "2026"
    candidates = cleaned
    if m_yr:
        yr_only = [x for x in cleaned if m_yr.group(1) in str(x.get("title", "")) or str(x.get("year", "")) == m_yr.group(1)]
        if len(yr_only) >= 12:
            candidates = yr_only

    text_out, ordered = format_kinozal_showcase(candidates, yr_label=yr_label)
    if not ordered:
        return False

    if "LAST_SEARCH" in globals():
        LAST_SEARCH[uid] = ordered
        if isinstance(target, dict) and target.get("gid"):
            LAST_SEARCH[f"g_{target.get('gid')}"] = ordered
    if "LAST_FRESH_PICKS" in globals():
        LAST_FRESH_PICKS[str(uid)] = ordered
        if isinstance(target, dict) and target.get("gid"):
            LAST_FRESH_PICKS[f"g_{target.get('gid')}"] = ordered

    send_chat(cfg, target, uid, text_out)
    return True


def format_kinozal_showcase(items, yr_label="2026"):
    import re

    fam_re = re.compile(
        r"(?:мультфильм|анимац|три\s+кота|зверополис|zootopia|семейн|дети|детск|"
        r"приключен\w*\s+детей|pixar|disney|dreamworks|маленькие\s+демоны|скотный\s+двор)",
        re.I,
    )
    dub_re = re.compile(
        r"(?:\bдубляж\b|\bдубл\b|\bdub\b|лицензия|itunes|звук\s+с\s+ts|\bру\s+дубл)",
        re.I,
    )

    clean_items = []
    for it in items:
        if not isinstance(it, dict) or not (it.get("magnet") or it.get("link")):
            continue
        sd = int(it.get("seeds") or it.get("sid") or 0)
        if sd < 10:
            continue
        clean_items.append(it)

    clean_items.sort(
        key=lambda x: int(x.get("seeds") or x.get("sid") or 0)
        + int(x.get("peers") or x.get("leech") or x.get("leechers") or 0),
        reverse=True,
    )

    dub, multi, family = [], [], []
    used = set()

    for it in clean_items:
        if len(family) >= 7:
            break
        ttl = str(it.get("title") or "")
        cat = str(it.get("category") or it.get("cat") or "")
        if fam_re.search(ttl) or fam_re.search(cat):
            family.append(it)
            used.add(id(it))

    for it in clean_items:
        if id(it) in used or len(dub) >= 12:
            continue
        ttl = str(it.get("title") or "")
        cat = str(it.get("category") or it.get("cat") or "")
        if dub_re.search(ttl) or dub_re.search(cat):
            dub.append(it)
            used.add(id(it))

    for it in clean_items:
        if id(it) in used or len(multi) >= 11:
            continue
        multi.append(it)
        used.add(id(it))

    for it in clean_items:
        if len(dub) + len(multi) + len(family) >= 30:
            break
        if id(it) not in used:
            multi.append(it)
            used.add(id(it))

    ordered = []
    sections = [
        ("🎙 Хорошее качество — Дубляж:", dub),
        ("🎬 Хорошее качество — Многоголосый и др.:", multi),
        ("🧸 Мультфильмы и семейное:", family),
    ]

    parts = [f"🍿 Свежие новинки кино ({yr_label}, Rutor, 0 токенов):"]
    idx = 1

    for header, group in sections:
        if not group:
            continue
        parts.append(header)
        for it in group:
            raw_t = str(it.get("title") or "Без названия").strip()
            m_clean = re.match(r"^(.+?\(\d{4}\))", raw_t)
            short_t = m_clean.group(1) if m_clean else raw_t.split("/")[0].strip()

            m_q = re.search(
                r"((?:2160p|1080p|720p|4K)?\s*(?:WEB-DL|WEBRip|BDRip|BLU-RAY|BluRay|HDRip))",
                raw_t,
                flags=re.I,
            )
            qual = re.sub(r"\s+", " ", m_q.group(1)).strip().upper() if m_q else ""
            sz = str(it.get("size") or "").strip()
            sd = int(it.get("seeds") or it.get("sid") or 0)
            pr = int(it.get("peers") or it.get("leech") or it.get("leechers") or 0)

            meta = [x for x in (qual, sz) if x]
            meta_str = f" — {', '.join(meta)}" if meta else ""
            swarm_str = f" · 🟢 {sd}/{pr}" if pr else f" · 🟢 {sd}"

            parts.append(f"{idx}. **{short_t}**{meta_str}{swarm_str}")
            ordered.append(it)
            idx += 1

    parts.append("Напишите «добавь <1–30>» (например: добавь 7), чтобы запустить на ТВ.")
    return "\n\n".join(parts), ordered


MENU_STATE = {}


def _format_vocechat_md(text):
    if not isinstance(text, str) or not text:
        return text
    import re
    lines = text.splitlines()
    out = []
    in_code = False
    for line in lines:
        s = line.strip()
        if s.startswith("```"):
            in_code = not in_code
            out.append(line)
            continue
        if in_code:
            out.append(line)
            continue
        m_bul = re.match(r'^([ \t]*)•[ \t]+(.*)$', line)
        if m_bul:
            if out and out[-1].strip() != "" and not re.match(r'^[ \t]*[-*][ \t]+', out[-1]):
                out.append("")
            out.append(f"{m_bul.group(1)}- {m_bul.group(2)}")
        else:
            out.append(line)

    final_lines = []
    in_code = False
    for idx, line in enumerate(out):
        s = line.strip()
        if s.startswith("```"):
            in_code = not in_code
            final_lines.append(line)
            continue
        if in_code or s == "":
            final_lines.append(line)
            continue
        is_block = bool(re.match(r'^(?:[-*+]\s+|\d+\.\s+|#{1,6}\s+|>\s*)', s))
        has_next_plain = (
            idx + 1 < len(out)
            and out[idx + 1].strip() != ""
            and not out[idx + 1].strip().startswith("```")
            and not re.match(r'^(?:[-*+]\s+|\d+\.\s+|#{1,6}\s+|>\s*)', out[idx + 1].strip())
        )
        if not is_block and has_next_plain and not line.endswith("  "):
            final_lines.append(line + "  ")
        else:
            final_lines.append(line)
    return "\n".join(final_lines)


def _try_bot_menu_command(cfg, payload, uid):
    import os, re, sqlite3, time

    if not isinstance(payload, dict):
        return False
    bot_uid = (cfg or {}).get("bot_uid")
    if uid is not None and (uid == bot_uid or str(uid) == "6"):
        return False

    if _try_version_command(cfg, payload, uid):
        return
    detail = payload.get("detail")
    if not isinstance(detail, dict):
        return False
    dtype = str(detail.get("type") or "")
    if dtype not in ("", "normal", "text", "markdown"):
        return False

    raw = str(detail.get("content") or "").strip()
    if not raw:
        return False

    clean = re.sub(r"^@\S+\s*", "", raw).strip().lower()
    target = payload.get("target") if isinstance(payload.get("target"), dict) else {}
    gid = target.get("gid")
    chat_key = f"g_{gid}" if gid else f"u_{uid}"

    sections = [
        ("🎬 **Кинозал и ТВ:**", [
            ("1", "новые фильмы", "30 свежих фильмов (2024–2026)", "новые фильмы", None),
            ("2", "найти <название>", "поиск фильма или сериала", None, "🎬 Введите название:\n- `найти <название фильма>` *(например: `найти Дюна 2`)*"),
            ("3", "добавь <1–30>", "отправить фильм из списка на ТВ", None, "📺 Введите номер из списка:\n- `добавь <1–30>` *(например: `добавь 15`)*"),
        ]),
        ("⚙️ **Роутер и ресурсы:**", [
            ("4", "система", "общая сводка роутера", "система", None),
            ("5", "железо", "температура CPU и нагрузка", "железо", None),
            ("6", "диски", "свободное место на разделах", "диски", None),
            ("7", "очисти озу", "сброс кэша оперативной памяти", "очисти озу", None),
        ]),
        ("🌐 **Сеть и устройства:**", [
            ("8", "онлайн", "устройства онлайн в сети", "онлайн", None),
            ("9", "кто в сети", "подробный список клиентов", "кто в сети", None),
            ("10", "вайфай", "статус Wi-Fi и подключений", "вайфай", None),
            ("11", "интернет", "статус WAN и внешнего канала", "интернет", None),
        ]),
        ("🛠 **Логи и обслуживание:**", [
            ("12", "лог бота", "последние события и ошибки", "лог бота", None),
            ("13", "лог патруля", "отчёт фонового мониторинга", "лог патруля", None),
            ("14", "запусти патруль", "проверка служб вне очереди", "запусти патруль", None),
            ("15", "бэкап бота", "резервная копия скриптов бота", "бэкап бота", None),
        ]),
    ]

    actions = {}
    known_cmds = set()
    for _, items in sections:
        for num, label, _, cmd_exec, hint in items:
            actions[num] = (cmd_exec, hint)
            known_cmds.add(label.lower())
            if cmd_exec:
                known_cmds.add(cmd_exec.lower())

    num_key = None
    if clean.startswith("/") and clean[1:] in actions:
        num_key = clean[1:]
    elif clean in actions and (time.time() - MENU_STATE.get(chat_key, 0) < 300):
        num_key = clean

    if num_key:
        MENU_STATE.pop(chat_key, None)
        cmd_text, hint_text = actions[num_key]
        if cmd_text:
            detail["content"] = cmd_text
            return False
        if hint_text and callable(globals().get("send_chat")):
            send_chat(cfg, target, uid, hint_text)
        return True

    triggers = {
        "меню", "/меню", "menu", "/menu",
        "команды", "/команды", "commands", "/commands",
        "помощь", "/помощь", "help", "/help",
        "справка", "/справка", "старт", "/старт", "start", "/start", "?",
    }
    if clean not in triggers:
        return False

    extra_macros = []
    brain_path = f"{_BOT_DIR}/brain.db"
    if os.path.isfile(brain_path):
        try:
            con = sqlite3.connect(f"file:{brain_path}?mode=ro", uri=True)
            cur = con.cursor()
            for (t,) in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
                cols = [c[1] for c in cur.execute(f"PRAGMA table_info({t})").fetchall()]
                kcol = next((c for c in ("trigger", "cmd", "command", "keyword", "pattern", "key") if c in cols), None)
                if kcol:
                    for (val,) in cur.execute(f"SELECT DISTINCT {kcol} FROM {t} LIMIT 40").fetchall():
                        s = str(val or "").strip()
                        if s and len(s) <= 35 and s.lower() not in known_cmds and s.lower() not in triggers:
                            extra_macros.append(s)
            con.close()
        except Exception:
            pass

    lines = ["📋 **КОМАНДЫ БОТА** *(отправьте цифру `1–15` или название)*"]
    for header, items in sections:
        lines.append("")
        lines.append(header)
        lines.append("")
        for num, label, desc, _, _ in items:
            lines.append(f"- **{num}.** `{label}` — {desc}")

    if extra_macros:
        lines.append("")
        lines.append("⚡ **Дополнительные макросы (`brain.db`):**")
        lines.append("")
        for m in extra_macros[:15]:
            lines.append(f"- `{m}`")

    MENU_STATE[chat_key] = time.time()
    if callable(globals().get("send_chat")):
        send_chat(cfg, target, uid, "\n".join(lines))
    return True


def _try_version_command(cfg, payload, uid):
    import re, subprocess, sys
    sys.path.insert(0, f"{_BOT_DIR}")
    import ver_mgr
    if not isinstance(payload, dict) or uid in ((cfg or {}).get("bot_uid"), 6, "6"):
        return False
    detail = payload.get("detail") or {}
    raw = str(detail.get("content") or "").strip()
    clean = re.sub(r"^@\S+\s*", "", raw).strip()
    low = clean.lower()
    target = payload.get("target") or {}
    reply = lambda m: send_chat(cfg, target, uid, m) if callable(globals().get("send_chat")) else None

    if low in ("версии", "/версии"):
        snaps = ver_mgr.list_snaps()
        if not snaps:
            reply("📭 История версий пока пуста.")
            return True
        lines = [f"🗂 **Версии в запасе ({len(snaps)}):**", ""] + [f"- `{x}`" for x in snaps[:15]] + ["", "↩️ Откат: `откат <файл>`"]
        reply("\n".join(lines))
        return True

    if low == "откат" or low.startswith("откат "):
        if str(uid) not in ("1", str((cfg or {}).get("admin_uid") or "1")):
            reply("⛔ Только для администратора.")
            return True
        parts = clean.split(None, 1)
        if len(parts) < 2:
            reply("⚠️ Укажите файл: `откат mem_ext.py` или `откат fresh_movies.py`")
            return True
        ok, msg, restart = ver_mgr.rollback_file(parts[1])
        reply(("↩️ " if ok else "⚠️ ") + msg)
        if ok and restart:
            cmd = ("sleep 2; for p in $(ps w | grep router_bot.py | grep -v grep | awk '{print $1}'); do kill -9 \"$p\" 2>/dev/null; done; /opt/bin/python3 -u /tmp/mnt/TORRENT/aibot/router_bot.py </dev/null >/tmp/mnt/TORRENT/aibot/bot.log 2>&1 &".replace("/tmp/mnt/TORRENT/aibot", _BOT_DIR).replace("/tmp/mnt/TORRENT", _SSD_DIR))
            subprocess.Popen(["/bin/sh", "-c", cmd], start_new_session=True)
        return True
    return False


def process_event(payload):
    try:
        cfg = load_cfg()
        mid, uid = payload.get("mid"), payload.get("from_uid")
        _allowed = {cfg.get("admin_uid")} | set(cfg.get("allowed_uids") or [])
        _is_grp = isinstance(payload.get("target"), dict) and bool(payload["target"].get("gid"))
        if uid not in _allowed and not _is_grp:
            sync_kinozal_members(cfg)
            _allowed = {cfg.get("admin_uid")} | set(cfg.get("allowed_uids") or [])
        if uid not in _allowed and not _is_grp:
            return
        if _is_grp and uid and uid not in _allowed:
            try:
                _au = list(cfg.get("allowed_uids") or [])
                _au.append(uid)
                cfg["allowed_uids"] = _au
                json.dump(cfg, open(f"{_BOT_DIR}/config.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
            except Exception:
                pass
        if mid is not None:
            SEEN_MIDS.add(mid)
            if len(SEEN_MIDS) > 500:
                SEEN_MIDS.clear()
        if _try_bot_menu_command(cfg, payload, uid):
            return
        detail = payload.get("detail", {})
        dtype = str(detail.get("type") or "")
        props = detail.get("properties") or {}
        ct = str(detail.get("content_type") or props.get("content_type") or "").lower()
        if "audio" in dtype or "audio" in ct or dtype == "file":
            text = transcribe_voice(cfg, detail)
            if not text:
                send_chat(cfg, payload.get("target", {}), uid, "⚠️ Не удалось распознать голосовое сообщение.")
                return
            send_chat(cfg, payload.get("target", {}), uid, f"🎙️ _{text}_")
        elif dtype == "normal":
            text = re.sub(r"^@\S+\s*", "", detail.get("content", "")).strip()
        else:
            return
        _REQ_CTX.uid = uid
        if not text:
            return
        # SHOW_LOCAL_FRESH_HOOK
        if is_fresh_movies_query(text):
            if show_local_fresh_movies(cfg, payload.get('target', {}), uid, text):
                return
        target = payload.get("target", {})
    # group channels enabled (#КИНОЗАЛ)
        m_pick = re.match(r"^(?:добавь|выбери|скачай|включи)?\s*([1–20])$", text.lower())
        _s_key = uid if uid in LAST_SEARCH else (f"g_{target.get('gid')}" if isinstance(target, dict) and f"g_{target.get('gid')}" in LAST_SEARCH else None)
        if m_pick and _s_key is not None:
            items = LAST_SEARCH[_s_key]
            idx = int(m_pick.group(1)) - 1
            if 0 <= idx < len(items):
                ch = items[idx]
                ts_api({"action": "add", "link": ch["link"], "title": ch["title"], "save_to_db": True})
                send_chat(cfg, target, uid, f"Добавлено на ТВ (TorrServer):\n**{ch['title']}** ({ch['size']}, сиды: {ch['sid']})")
                return
        m_link = re.search(r"(magnet:\?xt=urn:btih:[^\s]+|https?://[^\s]+\.torrent(?:\?[^\s]*)?)", text, re.I)
        if m_link:
            link = m_link.group(1)
            title = text.replace(link, "").strip(" :-—\n\t")
            res = ts_api({"action": "add", "link": link, "title": title, "save_to_db": True})
            send_chat(cfg, target, uid, f"Добавлено на ТВ (TorrServer):\n**{res.get('title') or title or 'Торрент'}**")
            return
        m_fadd = re.match(r"^(?:добавь|на\s+тв|включи|скачай)\s*(?:на\s+тв\s*)?(?:фильм\s*)?[№#]?(\d{1,2})(?:\s*на\s+тв)?\s*[.!?]*$", text.strip(), re.I)
        if m_fadd:
            num_k = m_fadd.group(1)
            idx_p = f"{_BOT_DIR}/scripts/movies_index.json"
            idx_d = json.load(open(idx_p, encoding="utf-8")) if os.path.exists(idx_p) else {}
            if num_k in idx_d and (idx_d[num_k].get("link") or idx_d[num_k].get("magnet")):
                it = idx_d[num_k]
                mag = it.get("link") or it.get("magnet")
                ttl = it.get("title") or it.get("name") or f"Фильм #{num_k}"
                ts_api({"action": "add", "link": mag, "title": ttl, "poster": it.get("poster", ""), "save_to_db": True})
                send_chat(cfg, target, uid, f"⚡ **Добавлено на ТВ (0 токенов):**\n🎬 **{ttl}**\n📦 {it.get('meta', it.get('size', ''))}")
            else:
                if not _try_kinozal_add_by_text(locals().get('cfg'), locals().get('target') or {}, locals().get('uid'), str(locals().get('text') or locals().get('q_raw') or locals().get('num_str') or '')):
                    send_chat(cfg, target, uid, f"⚠️ Номер **{num_k}** не найден в списке новинок (доступны 1–{len(idx_d)}). Сначала напишите **новинки фильмов**.")
            return
        if "список фильм" in text.lower() or "фильмы в torrserver" in text.lower(): return send_chat(cfg,target,uid,"\n".join(f"{i}. {x.get('title','')} ({x.get('hash','')})" for i,x in enumerate(ts_api({"action":"list"}),1)) or "Список фильмов в TorrServer пуст.")
        msgs = [{"role": "system", "content": ((f"Сегодня {__import__('datetime').datetime.now().strftime('%d.%m.%Y')} (текущий год — {__import__('datetime').datetime.now().year}). Никогда не утверждай, что 2026 год ещё не наступил. " + SYSTEM_PROMPT) + ("\n\n" + _load_skills() if _load_skills() else ""))}, {"role": "user", "content": text}]
        reply = ask_ai(cfg, msgs)
        if "<status>" in reply:
            send_chat(cfg, target, uid, get_status())
            return
        m_sa = re.search(r"<search_add>(.*?)</search_add>", reply, re.S)
        if m_sa:
            q = m_sa.group(1).strip()
            items = search_torrents(q)
            if not items:
                send_chat(cfg, target, uid, f"По запросу «{q}» раздачи не найдены.")
                return
            items.sort(key=lambda x: (int(x.get("sid") or x.get("seeds") or 0) + int(x.get("peers") or x.get("leech") or x.get("leechers") or 0), int(x.get("sid") or x.get("seeds") or 0)), reverse=True)
            items = items[:30]
            LAST_SEARCH[uid] = items
            if isinstance(target, dict) and target.get("gid"):
                LAST_SEARCH[f"g_{target.get('gid')}"] = items
            b = items[0]
            ts_api({"action": "add", "link": b["link"], "title": b["title"], "poster": b.get("poster", ""), "save_to_db": True})
            send_chat(cfg, target, uid, f"Найдено и добавлено на ТВ:\n**{b['title']}**\nРазмер: {b['size']} | Сиды: {b['sid']} ({b['tracker']})")
            return
        m_s = re.search(r"<search>(.*?)</search>", reply, re.S)
        if m_s:
            q = m_s.group(1).strip()
            items = search_torrents(q)
            if not items:
                send_chat(cfg, target, uid, f"По запросу «{q}» раздачи не найдены.")
                return
            items.sort(key=lambda x: (int(x.get("sid") or x.get("seeds") or 0) + int(x.get("peers") or x.get("leech") or x.get("leechers") or 0), int(x.get("sid") or x.get("seeds") or 0)), reverse=True)
            items = items[:30]
            LAST_SEARCH[uid] = items
            if isinstance(target, dict) and target.get("gid"):
                LAST_SEARCH[f"g_{target.get('gid')}"] = items
            lines = [f"Результаты по **«{q}»**:"] + [f"{i}. **{it['title']}** — {it['size']} (сиды: {it['sid']}, {it['tracker']})" for i, it in enumerate(items, 1)] + ["\nНапишите цифру **1–20**, чтобы отправить на ТВ."]
            send_chat(cfg, target, uid, "\n".join(lines))
            return
        m = re.search(r"<cmd>(.*?)</cmd>", reply, re.S)
        if m:
            cmd = re.sub(r"\bps\b[^|;&\n]*", "ps", m.group(1).strip())
            if any(b in cmd for b in BLOCKED):
                send_chat(cfg, target, uid, "Команда заблокирована.")
                return
            r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=25)
            out = ((r.stdout + "\n" + r.stderr).strip() or "(выполнено)")[:3000]
            msgs += [{"role": "assistant", "content": reply}, {"role": "user", "content": f"Вывод `{cmd}`:\n{out}\n\nКратко ответь на русском языке."}]
            reply = ask_ai(cfg, msgs)
        send_chat(cfg, target, uid, reply)
    except Exception as e:
        print("ERR:", e, flush=True)
        try:
            send_chat(load_cfg(), payload.get("target", {}), payload.get("from_uid", 1), f"Ошибка бота: {e}")
        except Exception:
            pass

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'OK')

    def do_POST(self):
        import time as _t
        _t0 = _t.monotonic()
        _ts = _t.strftime("%Y-%m-%d %H:%M:%S")
        _status = "200 OK"
        _size = 0
        try:
            _size = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(_size)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")
            try:
                _data = json.loads(body.decode("utf-8"))
                threading.Thread(target=process_event, args=(_data,), daemon=True).start()
            except Exception as _je:
                _status = f"200 IGNORED ({type(_je).__name__})"
        except Exception as _e:
            _status = f"500 ERR ({type(_e).__name__})"
        finally:
            _ms = (_t.monotonic() - _t0) * 1000.0
            print(f"[{_ts}] [WEBHOOK_POST] {self.path} | {_status} | {_size}B | {_ms:.1f}ms", flush=True)
    def log_message(self, format, *args):
        pass

if callable(globals().get("send_chat")) and not getattr(send_chat, "_vc_md_wrapped", False):
    _orig_send_chat = send_chat
    def send_chat(*args, **kwargs):
        args = list(args)
        if len(args) >= 4 and isinstance(args[3], str):
            args[3] = _format_vocechat_md(args[3])
        elif isinstance(kwargs.get("text"), str):
            kwargs["text"] = _format_vocechat_md(kwargs["text"])
        return _orig_send_chat(*args, **kwargs)
    send_chat._vc_md_wrapped = True

ThreadingHTTPServer.allow_reuse_address = True
ThreadingHTTPServer(("0.0.0.0", 8096), Handler).serve_forever()

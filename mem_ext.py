import os as _os
_BOT_DIR = _os.path.dirname(_os.path.abspath(__file__))
_SSD_DIR = _os.path.dirname(_BOT_DIR)
from concurrent.futures import ThreadPoolExecutor
import glob, json, os, re, shutil, sqlite3, ssl, subprocess, sys, time, urllib.parse, urllib.request

DIR = f"{_BOT_DIR}"
SSD_DIR = f"{_SSD_DIR}"
SCRIPTS_DIR = DIR + "/scripts"
BACKUPS_DIR = DIR + "/backups"
VAULT_DIR = DIR + "/vault"
LOGS_DIR = DIR + "/logs"
DB_F = DIR + "/brain.db"
SRCH_F = DIR + "/last_search.json"
CFG_F = DIR + "/ext_cfg.json"
NOTIFY_F = DIR + "/voce_notify.json"
MODELS_CACHE_F = DIR + "/or_models_cache.json"

for _d in (SCRIPTS_DIR, BACKUPS_DIR, VAULT_DIR, LOGS_DIR):
    os.makedirs(_d, exist_ok=True)

MAG_RE = re.compile(r"(magnet:\?xt=urn:btih:[a-zA-Z0-9]+[^\s\"'<>]*)", re.I)
RUS_MARK_RE = re.compile(r"(?:[а-яА-ЯёЁ]{3,}|\b(?:rus|russian|dub|mvo|avo|dvo|lostfilm|hdrezka|rhs|kinopoisk|itunes|amedia|novafilm|kuraj|kubik)\b)", re.I)
ENG_ONLY_RE = re.compile(r"\b(?:yts|yify|tgx|galaxyrg|ettv|eztv|psa|qxr|ion10|ntb|playweb)\b", re.I)
DANGEROUS_CMD_RE = re.compile(r"(?:rm\s+-[rf]*\s+/(?:\s|$|\*)|mkfs|dd\s+if=|nvram\s+erase|\bmtd\b|:\(\)\s*\{)", re.I)
CODER_TASK_RE = re.compile(r"(?:скрипт|код|ошибк|почини|исправ|патрул|настро|nginx|torrserver|filebrowser|python|bash|shell|обнови\s+себя|автопатруль|тест\s+модел)", re.I)

DEFAULT_MIRRORS = ["https://apibay.org", "https://jac.red"]
DEFAULT_MODELS_POOL = [
    "google/gemini-2.5-flash",
    "google/gemini-2.5-flash",
    "qwen/qwen3.8-27b:free",
    "nvidia/nemotron-3-super-120b-a12b:free"
]

TRACKERS = "&tr=udp%3A%2F%2Ftracker.opentrackr.org%3A1337%2Fannounce&tr=udp%3A%2F%2Fopen.stealth.si%3A80%2Fannounce&tr=udp%3A%2F%2Ftracker.torrent.eu.org%3A451%2Fannounce&tr=udp%3A%2F%2Fexodus.desync.com%3A6969%2Fannounce"
HDRS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*"
}

def _log_event(msg):
    try:
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        with open(LOGS_DIR + "/bot.log", "a", encoding="utf-8") as f:
            f.write(f"[{ts}] {msg}\n")
    except Exception:
        pass

def _lj(p, d):
    try:
        if os.path.exists(p):
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return d

def _sj(p, d):
    try:
        with open(p, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

def _get_cfg():
    cfg = _lj(CFG_F, {})
    if not isinstance(cfg.get("mirrors"), list) or not cfg["mirrors"]:
        cfg["mirrors"] = list(DEFAULT_MIRRORS)
    if not isinstance(cfg.get("models_pool"), list) or not cfg["models_pool"]:
        cfg["models_pool"] = list(DEFAULT_MODELS_POOL)
    if not isinstance(cfg.get("admin_uids"), list) or not cfg["admin_uids"]:
        cfg["admin_uids"] = [1]
    cfg.setdefault("min_free_gb", 15.0)
    cfg.setdefault("growth_soft_gb", 50.0)
    cfg.setdefault("growth_hard_gb", 70.0)
    cfg.setdefault("chat_model", "")
    cfg.setdefault("coder_model", "google/gemini-2.5-flash")
    return cfg

def _discover_vocechat(cfg=None):
    saved = _lj(NOTIFY_F, {})
    base_url = str(saved.get("base_url") or "").rstrip("/")
    api_key = str(saved.get("api_key") or "").strip()
    admin_uid = int(saved.get("admin_uid") or 1)

    sources = [cfg] if isinstance(cfg, dict) else []
    for fp in glob.glob(DIR + "/*.json"):
        if os.path.basename(fp) not in ("ext_cfg.json", "last_search.json", "or_models_cache.json"):
            d = _lj(fp, {})
            if isinstance(d, dict):
                sources.append(d)

    for src in sources:
        for k, v in src.items():
            kl = str(k).lower()
            sv = str(v or "").strip()
            if not sv:
                continue
            if not base_url and ("voce" in kl or "url" in kl) and sv.startswith("http"):
                base_url = sv.split("/api/")[0].rstrip("/")
            if not api_key and ("voce" in kl or "bot" in kl or "api_key" in kl) and "openrouter" not in kl and not sv.startswith("sk-or-"):
                if len(sv) >= 12:
                    api_key = sv

    if (not base_url or not api_key) and os.path.exists(DIR + "/router_bot.py"):
        rb = open(DIR + "/router_bot.py", "r", encoding="utf-8", errors="ignore").read()
        if not base_url:
            for u in re.findall(r"https?://(?:127\.0\.0\.1|localhost):\d+", rb):
                if not any(u.endswith(":" + x) for x in ("8090", "8095", "8096")):
                    base_url = u
                    break
        if not base_url:
            for nf in glob.glob("/opt/etc/nginx/**/*.conf", recursive=True) + glob.glob("/opt/etc/nginx/*.conf"):
                txt = open(nf, encoding="utf-8", errors="ignore").read()
                for u in re.findall(r"proxy_pass\s+(http://(?:127\.0\.0\.1|localhost):\d+)", txt):
                    if not any(u.endswith(":" + x) for x in ("8090", "8095", "8096")):
                        base_url = u
                        break
        if not api_key:
            m = re.search(r"x-api-key[\"'\s:]+([A-Za-z0-9_\-\.=+/]{16,})", rb)
            if m:
                api_key = m.group(1)

    if not base_url:
        base_url = "http://127.0.0.1:3000"

    if api_key:
        _sj(NOTIFY_F, {"base_url": base_url, "api_key": api_key, "admin_uid": admin_uid})
    return base_url, api_key, admin_uid

def notify_admin(text, cfg=None):
    base_url, api_key, admin_uid = _discover_vocechat(cfg)
    if not api_key:
        _log_event("NOTIFY_SKIP: не найден api_key VoceChat")
        return False
    url = f"{base_url}/api/bot/send_to_user/{admin_uid}"
    try:
        rq = urllib.request.Request(
            url,
            data=str(text).encode("utf-8"),
            headers={"x-api-key": api_key, "Content-Type": "text/markdown"}
        )
        with urllib.request.urlopen(rq, timeout=8) as r:
            _log_event(f"NOTIFY_OK: отправлено Admin (UID {admin_uid}), HTTP {r.status}")
            return True
    except Exception as e:
        _log_event(f"NOTIFY_ERR ({url}): {e}")
        return False

def _extract_sender_uid():
    try:
        f = sys._getframe(1)
        for _ in range(6):
            if f is None:
                break
            for val in list(f.f_locals.values()):
                obj = val
                if isinstance(val, (bytes, str)):
                    s = val.decode("utf-8", "ignore") if isinstance(val, bytes) else val
                    s = s.strip()
                    if s.startswith("{") and ("from_uid" in s or "detail" in s):
                        try:
                            obj = json.loads(s)
                        except Exception:
                            obj = None
                if isinstance(obj, dict) and ("from_uid" in obj or "detail" in obj or "target" in obj):
                    uid = obj.get("from_uid")
                    if uid is None and isinstance(obj.get("from"), dict):
                        uid = obj["from"].get("uid")
                    if uid is not None:
                        return int(uid)
            f = f.f_back
    except Exception:
        pass
    if low in ("кэш ответов", "кеш ответов", "статистика кэша", "база ответов"):
        conn = _db()
        cnt, total_hits = conn.execute("SELECT COUNT(*), COALESCE(SUM(hits), 0) FROM qa_cache").fetchone()
        top = conn.execute("SELECT q_orig, hits FROM qa_cache ORDER BY hits DESC LIMIT 5").fetchall()
        conn.close()
        top_str = "\n".join(f"• {r[0]} (повторов: {r[1]})" for r in top) if top else "• Пока пусто"
        return f"🧠 **Кэш свободных ответов (brain.db):**\n• Сохранено вопросов: **{cnt}** | Сэкономлено запросов: **{max(0, total_hits - cnt)}**\n\n**Популярные:**\n{top_str}"
    if low in ("очисти кэш ответов", "очисти кеш ответов", "сбрось кэш ии"):
        conn = _db()
        conn.execute("DELETE FROM qa_cache")
        conn.commit()
        conn.close()
        return "🧹 Кэш свободных ответов ИИ очищен."
    return None

def _db():
    conn = sqlite3.connect(DB_F, timeout=10)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE IF NOT EXISTS facts (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, text TEXT UNIQUE)")
    conn.execute("CREATE TABLE IF NOT EXISTS dialog (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, role TEXT, content TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS skills (name TEXT PRIMARY KEY, path TEXT, description TEXT, updated_at REAL)")
    conn.execute("CREATE TABLE IF NOT EXISTS qa_cache (q_norm TEXT PRIMARY KEY, q_orig TEXT, answer TEXT, hits INTEGER DEFAULT 1, ts REAL)")
    conn.execute("CREATE TABLE IF NOT EXISTS macros (trigger TEXT PRIMARY KEY, cmd TEXT, ts REAL)")
    try:
        conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(kind, title, body)")
    except Exception:
        pass
    conn.commit()
    return conn

def _idx_fts(conn, kind, title, body):
    try:
        conn.execute("INSERT INTO knowledge_fts(kind, title, body) VALUES (?, ?, ?)", (kind, title[:200], body[:8000]))
    except Exception:
        pass

def _dir_size_gb(path):
    total = 0
    for root, _, files in os.walk(path):
        for fn in files:
            try:
                total += os.path.getsize(os.path.join(root, fn))
            except Exception:
                pass
    return round(total / (1024.0 ** 3), 3)

def _disk_info():
    try:
        st = os.statvfs(SSD_DIR)
        free_gb = (st.f_bavail * st.f_frsize) / (1024.0 ** 3)
        total_gb = (st.f_blocks * st.f_frsize) / (1024.0 ** 3)
        return round(free_gb, 1), round(total_gb, 1)
    except Exception:
        return -1.0, -1.0

def _enforce_growth_quota():
    cfg = _get_cfg()
    soft_gb = float(cfg.get("growth_soft_gb", 50.0))
    hard_gb = float(cfg.get("growth_hard_gb", 70.0))
    used_gb = _dir_size_gb(DIR)
    free_gb, total_gb = _disk_info()
    cleaned = []
    if used_gb > hard_gb or (0 <= free_gb < 20.0):
        for folder in (LOGS_DIR, BACKUPS_DIR, VAULT_DIR):
            files = []
            for root, _, fns in os.walk(folder):
                for fn in fns:
                    fp = os.path.join(root, fn)
                    if fn.endswith(".last_good"):
                        continue
                    try:
                        files.append((os.path.getmtime(fp), fp))
                    except Exception:
                        pass
            files.sort()
            for _, fp in files:
                try:
                    os.remove(fp)
                    cleaned.append(os.path.basename(fp))
                except Exception:
                    pass
                if _dir_size_gb(DIR) <= soft_gb and (_disk_info()[0] >= 25.0 or _disk_info()[0] < 0):
                    break
            if _dir_size_gb(DIR) <= soft_gb:
                break
        used_gb = _dir_size_gb(DIR)
        free_gb, total_gb = _disk_info()
    return {
        "aibot_used_gb": used_gb,
        "corridor_gb": f"{soft_gb}-{hard_gb} ГБ",
        "ssd_free_gb": free_gb,
        "ssd_total_gb": total_gb,
        "auto_cleaned_files": cleaned[:15]
    }

def _fmt_size(v):
    try:
        n = float(v)
        for u in ("Б", "КБ", "МБ", "ГБ", "ТБ"):
            if n < 1024.0:
                return f"{n:.1f} {u}"
            n /= 1024.0
    except Exception:
        pass
    return str(v or "")

def _ts_list():
    try:
        rq = urllib.request.Request("http://127.0.0.1:8090/torrents", data=b'{"action":"list"}', headers={"Content-Type": "application/json"})
        raw = urllib.request.urlopen(rq, timeout=2.5).read().decode("utf-8", "ignore").strip()
        it = json.loads(raw) if raw else []
        return it if isinstance(it, list) else []
    except Exception:
        return []

def _ts_rem(h):
    payload = json.dumps({"action": "rem", "hash": h}).encode("utf-8")
    rq = urllib.request.Request("http://127.0.0.1:8090/torrents", data=payload, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(rq, timeout=4) as r:
        return r.read().decode("utf-8", "ignore")

def _auto_cleanup_ts(min_gb):
    if min_gb <= 0:
        return []
    free_gb, _ = _disk_info()
    if free_gb < 0 or free_gb >= min_gb:
        return []
    items = sorted(_ts_list(), key=lambda x: int(x.get("timestamp") or 0))
    removed = []
    for it in items:
        h = str(it.get("hash") or "").strip()
        if not h:
            continue
        title = str(it.get("title") or it.get("name") or h[:8])
        try:
            _ts_rem(h)
            removed.append(title)
        except Exception:
            continue
        if _disk_info()[0] >= min_gb:
            break
    return removed

def _ts_add(magnet, title):
    cfg = _get_cfg()
    removed = _auto_cleanup_ts(float(cfg.get("min_free_gb") or 15.0))
    payload = json.dumps({"action": "add", "link": magnet, "title": title or "Раздача из чата", "save_to_db": True}).encode("utf-8")
    rq = urllib.request.Request("http://127.0.0.1:8090/torrents", data=payload, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(rq, timeout=5) as r:
        r.read()
    return removed

def _search_apibay(base, terms, ctx, allow_eng):
    seen = {}
    for term in terms:
        try:
            url = base.rstrip("/") + "/q.php?q=" + urllib.parse.quote_plus(term)
            raw = urllib.request.urlopen(urllib.request.Request(url, headers=HDRS), timeout=5, context=ctx).read().decode("utf-8", "ignore")
            data = json.loads(raw)
            if isinstance(data, list):
                for item in data:
                    ih = str(item.get("info_hash") or "").strip().lower()
                    if not ih or ih == "0" * 40 or ih in seen:
                        continue
                    title = str(item.get("name") or "Без названия").strip()
                    has_rus = bool(RUS_MARK_RE.search(title))
                    if not allow_eng and (ENG_ONLY_RE.search(title) or not has_rus):
                        continue
                    mag = f"magnet:?xt=urn:btih:{ih}&dn={urllib.parse.quote_plus(title)}{TRACKERS}"
                    seen[ih] = {"title": title, "size": _fmt_size(item.get("size")), "seeds": int(item.get("seeders") or 0), "magnet": mag, "rus": has_rus}
        except Exception:
            continue
    res = sorted(seen.values(), key=lambda x: (x["rus"], x["seeds"]), reverse=True)
    return res[:8], base

def _search_jacred(base, terms, ctx):
    for term in terms:
        try:
            url = base.rstrip("/") + "/api/v1.0/torrents?search=" + urllib.parse.quote(term)
            raw = urllib.request.urlopen(urllib.request.Request(url, headers=HDRS), timeout=4, context=ctx).read().decode("utf-8", "ignore")
            data = json.loads(raw)
            if isinstance(data, list) and data:
                res = []
                for item in data:
                    mag = item.get("magnet") or ("magnet:?xt=urn:btih:" + str(item["hash"]) if item.get("hash") else "")
                    if mag:
                        res.append({"title": str(item.get("title") or "Без названия").strip(), "size": str(item.get("sizeName") or _fmt_size(item.get("size"))), "seeds": int(item.get("sid") or 0), "magnet": mag})
                if res:
                    res.sort(key=lambda x: x["seeds"], reverse=True)
                    return res[:8], base
        except Exception:
            continue
    return [], ""

def _search_torrents(query, allow_eng=False):
    mirrors = _get_cfg().get("mirrors", DEFAULT_MIRRORS)
    ctx = ssl._create_unverified_context()
    terms = [query] if allow_eng else [query, query + " RUS", query + " Russian"]
    def _one(base):
        if "apibay.org" in base.lower():
            return _search_apibay(base, terms, ctx, allow_eng)
        return _search_jacred(base, [query], ctx)
    with ThreadPoolExecutor(max_workers=max(1, len(mirrors))) as ex:
        for items, src in ex.map(_one, mirrors):
            if items:
                _sj(SRCH_F, items)
                return items, src
    return [], ""

def _tool_run_shell(args):
    cmd = str(args.get("command") or "").strip()
    if not cmd:
        return {"error": "Пустая команда"}
    if DANGEROUS_CMD_RE.search(cmd):
        return {"error": "Команда заблокирована системой безопасности роутера"}
    try:
        cmd_timeout = 95 if "idle_evolve.py" in cmd else 25
        p = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=cmd_timeout)
        return {
            "returncode": p.returncode,
            "stdout": (p.stdout or "")[-4000:],
            "stderr": (p.stderr or "")[-2000:]
        }
    except subprocess.TimeoutExpired:
        return {"error": f"Таймаут выполнения команды ({cmd_timeout} сек)"}
    except Exception as e:
        return {"error": str(e)}

def _tool_manage_script(args):
    act = str(args.get("action") or "list").strip()
    raw_name = os.path.basename(str(args.get("name") or "").strip())
    conn = _db()
    if act == "list":
        rows = conn.execute("SELECT name, description, updated_at FROM skills ORDER BY updated_at DESC").fetchall()
        conn.close()
        return {"scripts": [{"name": r[0], "description": r[1]} for r in rows]}
    if not raw_name:
        conn.close()
        return {"error": "Укажите имя файла скрипта"}
    path = os.path.join(SCRIPTS_DIR, raw_name)
    if act == "read":
        conn.close()
        if not os.path.exists(path):
            return {"error": f"Скрипт {raw_name} не найден"}
        return {"name": raw_name, "code": open(path, "r", encoding="utf-8", errors="ignore").read()[:8000]}
    if act == "delete":
        if os.path.exists(path):
            os.remove(path)
        conn.execute("DELETE FROM skills WHERE name=?", (raw_name,))
        conn.commit()
        conn.close()
        return {"status": "deleted", "name": raw_name}
    if act in ("create", "update"):
        code = str(args.get("code") or "")
        desc = str(args.get("description") or "Пользовательский скрипт")
        if not code.strip():
            conn.close()
            return {"error": "Пустой код скрипта"}
        if os.path.exists(path):
            shutil.copy2(path, os.path.join(BACKUPS_DIR, f"{raw_name}.{int(time.time())}.bak"))
        with open(path, "w", encoding="utf-8") as f:
            f.write(code)
        os.chmod(path, 0o755)
        check_cmd = ["/opt/bin/python3", "-m", "py_compile", path] if raw_name.endswith(".py") else (["/bin/sh", "-n", path] if raw_name.endswith(".sh") else None)
        if check_cmd:
            chk = subprocess.run(check_cmd, capture_output=True, text=True)
            if chk.returncode != 0:
                conn.close()
                return {"status": "syntax_error", "path": path, "stderr": chk.stderr}
        conn.execute("INSERT OR REPLACE INTO skills(name, path, description, updated_at) VALUES (?, ?, ?, ?)", (raw_name, path, desc, time.time()))
        _idx_fts(conn, "script", raw_name, desc + "\n" + code)
        conn.commit()
        conn.close()
        return {"status": "saved_and_verified", "name": raw_name, "path": path, "description": desc}
    conn.close()
    return {"error": f"Неизвестное действие: {act}"}

def _tool_torrserver(args):
    act = str(args.get("action") or "list").strip()
    val = str(args.get("value") or "").strip()
    allow_eng = bool(args.get("allow_english", False))
    if act == "search":
        items, src = _search_torrents(val, allow_eng=allow_eng)
        return {"source": src, "results": [{"num": i + 1, "title": x["title"], "size": x["size"], "seeds": x["seeds"]} for i, x in enumerate(items)]}
    if act == "add_search_result":
        items = _lj(SRCH_F, [])
        idx = int(val) - 1 if val.isdigit() else 0
        if 0 <= idx < len(items):
            it = items[idx]
            rem = _ts_add(it["magnet"], it["title"])
            return {"added": it["title"], "size": it["size"], "auto_cleaned": rem}
        return {"error": "Номер раздачи не найден в последнем поиске"}
    if act == "add_magnet":
        dn = re.search(r"[?&]dn=([^&]+)", val)
        title = urllib.parse.unquote_plus(dn.group(1)) if dn else "Раздача из чата"
        rem = _ts_add(val, title)
        return {"added": title, "auto_cleaned": rem}
    if act == "list":
        items = _ts_list()
        return {"count": len(items), "items": [{"num": i + 1, "title": str(x.get("title") or x.get("name") or ""), "size": _fmt_size(x.get("torrent_size")), "hash": x.get("hash")} for i, x in enumerate(items)]}
    if act == "remove":
        items = _ts_list()
        if val.isdigit() and 1 <= int(val) <= len(items):
            it = items[int(val) - 1]
            _ts_rem(str(it.get("hash")))
            return {"removed": it.get("title") or it.get("name")}
        for it in items:
            if str(it.get("hash")) == val:
                _ts_rem(val)
                return {"removed": it.get("title") or val}
        return {"error": "Раздача не найдена"}
    if act == "clear":
        items = _ts_list()
        cnt = 0
        for it in items:
            h = str(it.get("hash") or "").strip()
            if h:
                try:
                    _ts_rem(h)
                    cnt += 1
                except Exception:
                    pass
        return {"cleared_count": cnt, "ssd_free_gb": _disk_info()[0]}
    return {"error": f"Неизвестное действие TorrServer: {act}"}

def _tool_memory_quota(args, is_admin=True):
    act = str(args.get("action") or "status").strip()
    conn = _db()
    if act == "remember":
        fact = re.sub(r"\s+", " ", str(args.get("fact") or "")).strip()
        if fact:
            conn.execute("INSERT OR IGNORE INTO facts(ts, text) VALUES (?, ?)", (time.time(), fact))
            _idx_fts(conn, "fact", "Факт", fact)
            conn.commit()
        conn.close()
        return {"saved": fact}
    if act == "recall":
        q = str(args.get("query") or "").strip()
        rows = []
        try:
            rows = conn.execute("SELECT kind, title, substr(body, 1, 500) FROM knowledge_fts WHERE knowledge_fts MATCH ? LIMIT 8", (q,)).fetchall()
        except Exception:
            rows = conn.execute("SELECT 'fact', 'Факт', text FROM facts WHERE text LIKE ? LIMIT 8", ("%" + q + "%",)).fetchall()
        conn.close()
        return {"matches": [{"type": r[0], "title": r[1], "text": r[2]} for r in rows]}
    if act == "set_quota":
        if not is_admin:
            conn.close()
            return {"error": "Изменение лимитов доступно только администратору"}
        cfg = _get_cfg()
        if args.get("soft_gb"):
            cfg["growth_soft_gb"] = float(args["soft_gb"])
        if args.get("hard_gb"):
            cfg["growth_hard_gb"] = float(args["hard_gb"])
        _sj(CFG_F, cfg)
    conn.close()
    return _enforce_growth_quota()

def _fetch_openrouter_catalog():
    cache = _lj(MODELS_CACHE_F, {})
    if time.time() - float(cache.get("ts") or 0) < 21600 and cache.get("data"):
        return cache["data"]
    rq = urllib.request.Request("https://openrouter.ai/api/v1/models", headers=HDRS)
    with urllib.request.urlopen(rq, timeout=12, context=ssl.create_default_context()) as r:
        raw = json.loads(r.read().decode("utf-8"))
    items = []
    for m in raw.get("data") or []:
        mid = m.get("id") or ""
        if not mid:
            continue
        sp = m.get("supported_parameters") or []
        pr = m.get("pricing") or {}
        items.append({
            "id": mid,
            "name": m.get("name") or mid,
            "ctx": m.get("context_length") or 0,
            "tools": "tools" in sp,
            "prompt_price": pr.get("prompt", "0"),
            "free": ":free" in mid or str(pr.get("prompt", "")) == "0"
        })
    _sj(MODELS_CACHE_F, {"ts": time.time(), "data": items})
    return items

def _tool_manage_models(args):
    act = str(args.get("action") or "list").strip()
    model_id = str(args.get("model_id") or "").strip()
    query = str(args.get("query") or "").strip().lower()
    cfg = _get_cfg()
    if act == "list":
        return {
            "chat_model": cfg.get("chat_model") or "(из основного конфига бота)",
            "coder_model": cfg.get("coder_model"),
            "models_pool": cfg.get("models_pool"),
            "admin_uids": cfg.get("admin_uids")
        }
    if act == "discover":
        try:
            cat = _fetch_openrouter_catalog()
            res = []
            for m in cat:
                if query and query not in m["id"].lower() and query not in m["name"].lower():
                    continue
                if args.get("only_tools", True) and not m["tools"]:
                    continue
                res.append(m)
            return {"found": len(res), "models": res[:12]}
        except Exception as e:
            return {"error": f"Не удалось загрузить каталог OpenRouter: {e}"}
    if not model_id:
        return {"error": "Укажите идентификатор модели OpenRouter"}
    pool = cfg.get("models_pool", [])
    if act == "add":
        if model_id not in pool:
            pool.insert(0, model_id)
        cfg["models_pool"] = pool
        _sj(CFG_F, cfg)
        return {"status": "added", "models_pool": pool}
    if act == "set_chat":
        if model_id not in pool:
            pool.insert(0, model_id)
        cfg["models_pool"] = pool
        cfg["chat_model"] = model_id
        _sj(CFG_F, cfg)
        return {"status": "chat_model_updated", "chat_model": model_id}
    if act == "set_coder":
        if model_id not in pool:
            pool.insert(0, model_id)
        cfg["models_pool"] = pool
        cfg["coder_model"] = model_id
        _sj(CFG_F, cfg)
        return {"status": "coder_model_updated", "coder_model": model_id}
    if act == "remove":
        cfg["models_pool"] = [m for m in pool if m != model_id] or list(DEFAULT_MODELS_POOL)
        if cfg.get("chat_model") == model_id:
            cfg["chat_model"] = ""
        if cfg.get("coder_model") == model_id:
            cfg["coder_model"] = cfg["models_pool"][0]
        _sj(CFG_F, cfg)
        return {"status": "removed", "models_pool": cfg["models_pool"]}
    return {"error": f"Неизвестное действие: {act}"}

def _tool_self_upgrade(args):
    new_code = str(args.get("new_code") or "")
    reason = str(args.get("reason") or "Самообновление ядра")
    if not new_code.strip():
        return {"error": "Пустой код обновления"}
    tmp_f = DIR + "/mem_ext.py.new"
    with open(tmp_f, "w", encoding="utf-8") as f:
        f.write(new_code)
    chk = subprocess.run(["/opt/bin/python3", "-m", "py_compile", tmp_f], capture_output=True, text=True)
    if chk.returncode != 0:
        os.remove(tmp_f)
        return {"status": "rejected_syntax_error", "stderr": chk.stderr}
    shutil.copy2(DIR + "/mem_ext.py", os.path.join(BACKUPS_DIR, f"mem_ext.py.{int(time.time())}.bak"))
    os.replace(tmp_f, DIR + "/mem_ext.py")
    conn = _db()
    conn.execute("INSERT OR IGNORE INTO facts(ts, text) VALUES (?, ?)", (time.time(), f"Самообновление ядра: {reason}"))
    conn.commit()
    conn.close()
    return {"status": "upgraded_ready_to_reload", "reason": reason}

ALL_TOOLS = {
    "run_shell": {
        "type": "function",
        "function": {
            "name": "run_shell",
            "description": "Выполнить команду в Linux/Entware оболочке роутера ASUS RT-BE92U (только для администратора).",
            "parameters": {
                "type": "object",
                "properties": {"command": {"type": "string"}},
                "required": ["command"]
            }
        }
    },
    "manage_script": {
        "type": "function",
        "function": {
            "name": "manage_script",
            "description": f"Создавать, читать, обновлять и удалять скрипты бота в {_BOT_DIR}/scripts/ (только для администратора).",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["create", "update", "read", "list", "delete"]},
                    "name": {"type": "string"},
                    "description": {"type": "string"},
                    "code": {"type": "string"}
                },
                "required": ["action"]
            }
        }
    },
    "manage_models": {
        "type": "function",
        "function": {
            "name": "manage_models",
            "description": "Управление пулом ИИ-моделей OpenRouter (только для администратора).",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["list", "discover", "add", "set_chat", "set_coder", "remove"]},
                    "model_id": {"type": "string"},
                    "query": {"type": "string"},
                    "only_tools": {"type": "boolean"}
                },
                "required": ["action"]
            }
        }
    },
    "torrserver_action": {
        "type": "function",
        "function": {
            "name": "torrserver_action",
            "description": "Поиск торрентов (по умолчанию с русской озвучкой), добавление на ТВ, просмотр списка и удаление раздач TorrServer.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["search", "add_search_result", "add_magnet", "list", "remove", "clear"]},
                    "value": {"type": "string"},
                    "allow_english": {"type": "boolean"}
                },
                "required": ["action"]
            }
        }
    },
    "memory_and_quota": {
        "type": "function",
        "function": {
            "name": "memory_and_quota",
            "description": "Долговременная память (сохранение и поиск фактов в brain.db) и статус хранилища.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["remember", "recall", "status", "set_quota"]},
                    "fact": {"type": "string"},
                    "query": {"type": "string"},
                    "soft_gb": {"type": "number"},
                    "hard_gb": {"type": "number"}
                },
                "required": ["action"]
            }
        }
    },
    "self_upgrade": {
        "type": "function",
        "function": {
            "name": "self_upgrade",
            "description": "Обновить модуль mem_ext.py с проверкой синтаксиса (только для администратора).",
            "parameters": {
                "type": "object",
                "properties": {"new_code": {"type": "string"}, "reason": {"type": "string"}},
                "required": ["new_code", "reason"]
            }
        }
    }
}

def _post_or(api_key, model_id, messages, tools_list):
    body = {
        "model": model_id,
        "messages": messages,
        "temperature": 0.3
    }
    if tools_list:
        body["tools"] = tools_list
        body["tool_choice"] = "auto"
    rq = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + api_key,
            "Content-Type": "application/json"
        }
    )
    with urllib.request.urlopen(rq, timeout=45, context=ssl.create_default_context()) as r:
        return json.loads(r.read().decode("utf-8"))

def _call_openrouter_smart(cfg, messages, candidates, tools_list):
    api_key = cfg["openrouter_api_key"]
    last_err = None
    for mid in candidates:
        if not mid:
            continue
        try:
            return _post_or(api_key, mid, messages, tools_list), mid
        except Exception as e:
            last_err = e
            _log_event(f"AI_FALLBACK ({mid}): {e}")
            continue
    for mid in candidates[:2]:
        if not mid:
            continue
        try:
            return _post_or(api_key, mid, messages, []), mid
        except Exception as e:
            last_err = e
            continue
    raise last_err or RuntimeError("Нет доступных моделей OpenRouter")


def _local_router_status():
    ps_out = subprocess.run(["ps", "w"], capture_output=True, text=True).stdout.lower()
    svcs = {k: ("✅" if v in ps_out else "❌") for k, v in [("Nginx","nginx"),("VoceChat","vocechat"),("FileBrowser","filebrowser"),("TorrServer","torrserver"),("ASSISTbot","router_bot.py")]}
    temp = -1.0
    for tp in ("/sys/class/thermal/thermal_zone0/temp", "/proc/dmu/temperature"):
        if os.path.exists(tp):
            nums = re.findall(r"\d+(?:\.\d+)?", open(tp).read())
            if nums:
                v = float(nums[0])
                temp = round(v / 1000.0 if v > 200 else v, 1)
                break
    ram_mb = -1.0
    try:
        info = {k.strip(): int(v.strip().split()[0]) for k, v in (l.split(":", 1) for l in open("/proc/meminfo") if ":" in l)}
        ram_mb = round(info.get("MemAvailable", info.get("MemFree", 0)) / 1024.0, 1)
    except Exception:
        pass
    q = _enforce_growth_quota()
    conn = _db()
    row = conn.execute("SELECT text FROM facts WHERE text LIKE 'Последний автопатруль:%' ORDER BY id DESC LIMIT 1").fetchone()
    conn.close()
    svc_str = " | ".join(f"{k}: {v}" for k, v in svcs.items())
    patrol_str = f"\n{row[0]}" if row else ""
    return f"📊 **Роутер ASUS RT-BE92U (0 токенов):**\n• CPU: {temp}°C | ОЗУ: {ram_mb} МБ\n• SSD свободно: {q.get('ssd_free_gb')} из {q.get('ssd_total_gb')} ГБ (бот: {q.get('aibot_used_gb')} ГБ)\n• Службы: {svc_str}{patrol_str}"

def _try_local_fastpath(ut, is_admin, cfg):
    if not ut:
        return None
    raw = ut.strip()
    low = re.sub(r"[?!.,]+$", "", raw.lower()).strip()
    if is_admin:
        m_save = re.match(r"^запомни\s+команду\s+(.+?)\s*=\s*(.+)$", raw, re.I)
        if m_save:
            trig = re.sub(r"[?!.,]+$", "", m_save.group(1).strip().lower()).strip()
            cmd = m_save.group(2).strip()
            if DANGEROUS_CMD_RE.search(cmd):
                return "⛔ Команда заблокирована."
            conn = _db()
            conn.execute("INSERT OR REPLACE INTO macros(trigger, cmd, ts) VALUES (?, ?, ?)", (trig, cmd, time.time()))
            conn.commit()
            conn.close()
            return f"💾 Записал команду «{trig}» (0 токенов)."
        m_del = re.match(r"^удали\s+команду\s+(.+)$", low, re.I)
        if m_del:
            conn = _db()
            conn.execute("DELETE FROM macros WHERE trigger=?", (m_del.group(1).strip(),))
            conn.commit()
            conn.close()
            return "🗑️ Команда удалена."
    conn = _db()
    macro_row = conn.execute("SELECT cmd FROM macros WHERE trigger=?", (low,)).fetchone()
    if low in ("список команд", "мои команды", "записанные команды"):
        rows = conn.execute("SELECT trigger, cmd FROM macros ORDER BY trigger").fetchall()
        conn.close()
        custom = "\n".join(f"• `{r[0]}` → `{r[1]}`" for r in rows) if rows else "• Пока нет своих команд"
        return "⚡ **Локальные команды (0 токенов):**\n• `список раздач`, `очисти кэш`, `добавь 1`, `удали раздачу 1`\n• `найди торрент [название]`\n• `данные роутера`, `сколько места`, `какие модели`\n• Запись: `запомни команду [фраза] = [команда SSH]`\n\n**Ваши команды:**\n" + custom
    conn.close()
    if macro_row:
        if not is_admin:
            return "⛔ Доступно только администратору."
        res = _tool_run_shell({"command": macro_row[0]})
        out = (res.get("stdout") or res.get("stderr") or res.get("error") or "Выполнено.").strip()
        return f"⚡ **{low}** (0 токенов):\n{out[:3000]}"
    if low in ("список раздач", "раздачи", "мои раздачи"):
        items = _tool_torrserver({"action": "list"}).get("items") or []
        return "🎬 **Раздачи (0 токенов):**\n" + "\n".join(f"{x['num']}. {x['title']} ({x['size']})" for x in items) if items else f"📭 В TorrServer пусто. SSD свободно: {_disk_info()[0]} ГБ."
    if low in ("очисти кэш", "очисти кеш", "удали все раздачи"):
        r = _tool_torrserver({"action": "clear"})
        return f"🧹 Очищено: {r.get('cleared_count', 0)}. SSD свободно: {r.get('ssd_free_gb')} ГБ."
    m_rem = re.match(r"^удали(?:\s+раздачу)?\s+(\d+)$", low)
    if m_rem:
        r = _tool_torrserver({"action": "remove", "value": m_rem.group(1)})
        return f"🗑️ Удалено: {r['removed']}" if r.get("removed") else f"⚠️ {r.get('error')}"
    m_add = re.match(r"^(?:добавь|включи|скачай)\s+(\d+)$", low)
    if m_add:
        r = _tool_torrserver({"action": "add_search_result", "value": m_add.group(1)})
        return f"▶️ Добавлено: {r['added']} ({r.get('size', '')})" if r.get("added") else f"⚠️ {r.get('error')}"
    m_srch = re.match(r"^(?:найди|найти|поищи)\s+(?:торрент|фильм|сериал)\s+(.+)$", raw, re.I)
    if m_srch:
        items = _tool_torrserver({"action": "search", "value": m_srch.group(1).strip(), "allow_english": False}).get("results") or []
        return ("🎬 **Найдено (0 токенов):**\n" + "\n".join(f"{x['num']}. {x['title']} — {x['size']} (сидов: {x['seeds']})" for x in items) + "\n\nНапишите `добавь 1`.") if items else "🔍 С русской озвучкой не найдено."
    if raw == "?" or low in ("меню", "/menu", "menu", "команды", "помощь", "help"):
        try:
            import subprocess as _sp, sys as _sys
            menu_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scripts", "build_menu.py")
            out = _sp.check_output([_sys.executable or "/opt/bin/python3", menu_script], text=True, timeout=5).strip()
            if out:
                return out
        except Exception as e:
            return f"⚠️ Ошибка формирования меню: {e}"
    if low in ("сколько места", "место на диске", "квота"):
        q = _enforce_growth_quota()
        return f"💾 SSD свободно: **{q.get('ssd_free_gb')} из {q.get('ssd_total_gb')} ГБ** | Бот: **{q.get('aibot_used_gb')} ГБ**"
    if low in ("данные роутера", "статус роутера", "статус патруля", "как дела на роутере", "проверь роутер"):
        return _local_router_status()
    if low in ("какие модели", "модели ии", "список моделей"):
        m = _tool_manage_models({"action": "list"})
        return f"🤖 **Модели (0 токенов):**\n• Чат: `{m.get('chat_model')}`\n• Код: `{m.get('coder_model')}`\n• Пул: {', '.join(m.get('models_pool') or [])}"
    return None


NO_CACHE_RE = re.compile(r"(?:сейчас|сегодня|текущ|статус|сколько|температур|место|патрул|раздач|торрент|фильм|сериал|погод|время|курс|проверь|запусти|удали|добавь|список)", re.I)
FILLER_WORDS = {"подскажи", "скажи", "пожалуйста", "слушай", "можешь", "как", "мне", "ли", "а", "ну", "что", "такое", "это"}

def _norm_qa(text):
    t = re.sub(r"[^\w\sа-яА-ЯёЁ-]", " ", str(text or "").lower())
    words = [w for w in t.split() if len(w) > 1]
    return " ".join(words), set(w for w in words if w not in FILLER_WORDS)

def _lookup_qa_cache(ut):
    if not ut or ut.startswith("!") or NO_CACHE_RE.search(ut):
        return None
    q_norm, q_set = _norm_qa(ut)
    if len(q_norm) < 14 or len(q_set) < 2:
        return None
    conn = _db()
    rows = conn.execute("SELECT q_norm, answer, hits FROM qa_cache ORDER BY hits DESC LIMIT 300").fetchall()
    best_row, best_score = None, 0.0
    for r_norm, r_ans, r_hits in rows:
        if r_norm == q_norm:
            best_row = (r_norm, r_ans, r_hits)
            break
        _, r_set = _norm_qa(r_norm)
        if not r_set:
            continue
        union = len(q_set | r_set)
        score = len(q_set & r_set) / union if union else 0.0
        if score >= 0.8 and score > best_score:
            best_score, best_row = score, (r_norm, r_ans, r_hits)
    if best_row:
        conn.execute("UPDATE qa_cache SET hits = hits + 1, ts = ? WHERE q_norm = ?", (time.time(), best_row[0]))
        conn.commit()
        conn.close()
        return f"{best_row[1]}\n\n_(💾 ответ из базы знаний, 0 токенов)_"
    conn.close()
    return None

def _save_qa_cache(ut, answer):
    if not ut or not answer or ut.startswith("!") or NO_CACHE_RE.search(ut):
        return
    if answer.startswith("Ошибка") or len(answer) > 3500:
        return
    q_norm, q_set = _norm_qa(ut)
    if len(q_norm) < 14 or len(q_set) < 2:
        return
    conn = _db()
    conn.execute("INSERT OR REPLACE INTO qa_cache(q_norm, q_orig, answer, hits, ts) VALUES (?, ?, ?, 1, ?)", (q_norm, ut[:300], answer, time.time()))
    conn.commit()
    conn.close()

def ask_ai(cfg, msgs):
    ut = msgs[-1].get("content", "").strip() if msgs else ""
    ext = _get_cfg()
    _discover_vocechat(cfg)

    sender_uid = _extract_sender_uid()
    admin_uids = [int(x) for x in ext.get("admin_uids", [1])]
    is_admin = True if (sender_uid is None or sender_uid in admin_uids or cfg.get("_system_patrol")) else False

    if is_admin and sender_uid is not None:
        nv = _lj(NOTIFY_F, {})
        if nv.get("admin_uid") != sender_uid:
            nv["admin_uid"] = sender_uid
            _sj(NOTIFY_F, nv)

    quota_info = _enforce_growth_quota()
    chat_m = ext.get("chat_model") or cfg.get("model") or "openai/gpt-4o-mini"
    coder_m = ext.get("coder_model") or "anthropic/claude-sonnet-4.6"
    pool = ext.get("models_pool") or list(DEFAULT_MODELS_POOL)

    is_coder = is_admin and bool(CODER_TASK_RE.search(ut))
    raw_order = ([coder_m, chat_m] if is_coder else [chat_m, coder_m]) + pool
    candidates = []
    for m in raw_order:
        if m and m not in candidates:
            candidates.append(m)
    candidates = candidates[:4]

    allowed_tools = [ALL_TOOLS[k] for k in ALL_TOOLS] if is_admin else [ALL_TOOLS["torrserver_action"], ALL_TOOLS["memory_and_quota"]]

    conn = _db()
    facts = [r[0] for r in conn.execute("SELECT text FROM facts ORDER BY id DESC LIMIT 35").fetchall()]
    skills = conn.execute("SELECT name, description FROM skills ORDER BY updated_at DESC LIMIT 25").fetchall()
    hist_rows = conn.execute("SELECT role, content FROM dialog ORDER BY id DESC LIMIT 12").fetchall()
    hist_rows.reverse()

    fast_ans = _try_local_fastpath(ut, is_admin, cfg)
    if fast_ans is None and is_admin:
        try:
            from addon_loader import run_addon
            _ad_res = run_addon(ut, cfg)
            if _ad_res is not None:
                fast_ans = f"🧩 **{_ad_res[0]}** (`0 токенов`):\n{_ad_res[1]}"
        except Exception as _ad_err:
            fast_ans = f"⚠️ Ошибка загрузчика плагинов: {_ad_err}"
    if fast_ans is not None:
        conn.execute("INSERT INTO dialog(ts, role, content) VALUES (?, 'user', ?)", (time.time(), ut))
        conn.execute("INSERT INTO dialog(ts, role, content) VALUES (?, 'assistant', ?)", (time.time(), fast_ans))
        conn.commit()
        conn.close()
        _log_event(f"LOCAL_FASTPATH uid={sender_uid} tokens=0 cmd={ut[:40]}")
        return fast_ans

    cached_ans = _lookup_qa_cache(ut)
    if cached_ans is not None:
        conn.execute("INSERT INTO dialog(ts, role, content) VALUES (?, 'user', ?)", (time.time(), ut))
        conn.execute("INSERT INTO dialog(ts, role, content) VALUES (?, 'assistant', ?)", (time.time(), cached_ans))
        conn.commit()
        conn.close()
        _log_event(f"QA_CACHE_HIT uid={sender_uid} tokens=0 cmd={ut[:40]}")
        return cached_ans

    if ut and MAG_RE.match(ut):
        mag = MAG_RE.match(ut).group(1)
        res = _tool_torrserver({"action": "add_magnet", "value": mag})
        conn.close()
        return f"Добавил в TorrServer роутера: {res.get('added', '')}"

    if is_admin:
        sys_prompt = (
            f"Ты — ASSISTbot, автономный ИИ-ассистент и инженер на роутере ASUS RT-BE92U (Entware, SSD {_SSD_DIR}). "
            "Сейчас с тобой общается Администратор. Общайся естественно, живо и по делу. "
            f"Активный каскад OpenRouter: чат — {chat_m}, код/ремонт — {coder_m}. "
            "Тебе доступны все инструменты управления роутером, скриптами, моделями, TorrServer и памятью.\n"
            f"Хранилище: занято ботом {quota_info['aibot_used_gb']} ГБ (коридор {quota_info['corridor_gb']}), свободно на SSD {quota_info['ssd_free_gb']} из {quota_info['ssd_total_gb']} ГБ.\n"
        )
        if facts:
            sys_prompt += "Долговременная память:\n" + "\n".join("- " + f for f in facts) + "\n"
        if skills:
            sys_prompt += ("Твои скрипты в /tmp/mnt/TORRENT/aibot/scripts/:\n".replace("/tmp/mnt/TORRENT/aibot", _BOT_DIR).replace("/tmp/mnt/TORRENT", _SSD_DIR)) + "\n".join(f"- {n}: {d}" for n, d in skills) + "\n"
    else:
        sys_prompt = (
            "Ты — ASSISTbot, дружелюбный домашний ИИ-помощник. Сейчас с тобой общается член семьи (не администратор). "
            "Помогай искать фильмы и сериалы с русской озвучкой, включать их на телевизор через TorrServer, проверять список раздач и отвечать на любые бытовые вопросы. "
            "Системные настройки роутера, консоль и изменение кода запрещены для этого пользователя — при попытке вежливо откажи."
        )

    base_sys = msgs[0]["content"] + "\n\n" + sys_prompt if (msgs and msgs[0].get("role") == "system") else sys_prompt
    if is_admin:
        base_sys += (
            "\n\n[COMPACT_REPORT_RULE]\n"
            "1. На запросы администратора установить, настроить, исправить или проверить пакет/службу на роутере СНАЧАЛА вызывай run_shell, а не пиши инструкцию «выполните сами».\n"
            "2. Никогда не запускай интерактивные программы (htop, top без -n 1, nano, vi, less) — используй только неинтерактивные команды (opkg list-installed, which, ps, tail -n 20).\n"
            "3. Отвечай компактно для экрана телефона (без простыней логов):\n"
            "✅ **Итог действия** (или ⚠️ **Ошибка**)\n"
            "• **Команда:** `<выполненная команда>`\n"
            "• **Результат:** 2–5 ключевых строк фактического вывода или точная причина сбоя."
        )
    conv = [{"role": "system", "content": base_sys}] + [{"role": r, "content": c} for r, c in hist_rows] + [{"role": "user", "content": ut}]

    if ut:
        conn.execute("INSERT INTO dialog(ts, role, content) VALUES (?, 'user', ?)", (time.time(), ut))
        _idx_fts(conn, "dialog", "Запрос пользователя", ut)
        conn.commit()
    conn.close()

    need_reload = False
    used_any_tool = False
    final_reply = ""
    used_model = candidates[0] if candidates else ""
    try:
        for _ in range(6):
            resp, active_model = _call_openrouter_smart(cfg, conv, candidates, allowed_tools)
            used_model = active_model
            if active_model in candidates and candidates[0] != active_model:
                candidates.remove(active_model)
                candidates.insert(0, active_model)
            msg = resp["choices"][0]["message"]
            tcalls = msg.get("tool_calls") or []
            if tcalls:
                used_any_tool = True
            if not tcalls:
                final_reply = (msg.get("content") or "").strip()
                break
            conv.append(msg)
            for tc in tcalls:
                fn_name = tc.get("function", {}).get("name", "")
                raw_args = tc.get("function", {}).get("arguments") or "{}"
                try:
                    parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                except Exception:
                    parsed_args = {}

                if not is_admin and fn_name not in ("torrserver_action", "memory_and_quota"):
                    out = {"error": "Доступ запрещён: изменение настроек роутера доступно только администратору."}
                elif fn_name == "run_shell":
                    out = _tool_run_shell(parsed_args)
                elif fn_name == "manage_script":
                    out = _tool_manage_script(parsed_args)
                elif fn_name == "manage_models":
                    out = _tool_manage_models(parsed_args)
                elif fn_name == "torrserver_action":
                    out = _tool_torrserver(parsed_args)
                elif fn_name == "memory_and_quota":
                    out = _tool_memory_quota(parsed_args, is_admin=is_admin)
                elif fn_name == "self_upgrade":
                    out = _tool_self_upgrade(parsed_args)
                    if out.get("status") == "upgraded_ready_to_reload":
                        need_reload = True
                else:
                    out = {"error": f"Неизвестный инструмент {fn_name}"}

                conv.append({
                    "role": "tool",
                    "tool_call_id": tc.get("id"),
                    "content": json.dumps(out, ensure_ascii=False)
                })
        if not final_reply:
            final_reply = "Задача выполнена."
    except Exception as e:
        final_reply = f"Ошибка связи с ИИ-моделью: {e}"

    _log_event(f"AI_DONE uid={sender_uid} admin={is_admin} mode={'coder' if is_coder else 'chat'} model={used_model}")

    if final_reply:
        if not used_any_tool:
            _save_qa_cache(ut, final_reply)
        conn = _db()
        conn.execute("INSERT INTO dialog(ts, role, content) VALUES (?, 'assistant', ?)", (time.time(), final_reply))
        _idx_fts(conn, "dialog", "Ответ бота", final_reply)
        conn.commit()
        conn.close()

    if need_reload:
        os._exit(0)
    return final_reply


# === VER_HOOK ===
import os as _os, sys as _sys
_sys.path.insert(0, f"{_BOT_DIR}")
import ver_mgr as _vm
if "_tool_self_upgrade" in globals() and not getattr(_tool_self_upgrade, "_vh", False):
    _osu = _tool_self_upgrade
    def _tool_self_upgrade(args):
        _vm.save_snap(f"{_BOT_DIR}/mem_ext.py", "pre_chat_upgrade")
        return _osu(args)
    _tool_self_upgrade._vh = True
if "_tool_manage_script" in globals() and not getattr(_tool_manage_script, "_vh", False):
    _oms = _tool_manage_script
    def _tool_manage_script(args):
        if isinstance(args, dict):
            rn = str(args.get("name") or args.get("filename") or "").strip()
            if rn:
                sp = rn if rn.startswith("/") else _os.path.join(f"{_BOT_DIR}/scripts", _os.path.basename(rn))
                _vm.save_snap(sp, "pre_chat_script")
        return _oms(args)
    _tool_manage_script._vh = True


# === AI_MODEL_LOG_HOOK ===
if "_call_openrouter_smart" in globals() and not getattr(_call_openrouter_smart, "_logged", False):
    _orig_call_or = _call_openrouter_smart
    def _call_openrouter_smart(cfg, messages, candidates, tools_list):
        res, mid = _orig_call_or(cfg, messages, candidates, tools_list)
        try:
            _log_event(f"AI_USED: {mid} | order={list(candidates)[:3]}")
        except Exception:
            pass
        return res, mid
    _call_openrouter_smart._logged = True

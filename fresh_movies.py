#!/opt/bin/python3
import os as _os
_BOT_DIR = _os.path.dirname(_os.path.abspath(__file__))
_SSD_DIR = _os.path.dirname(_BOT_DIR)
import importlib.util, inspect, json, os, re, sys

AIBOT_DIR = f"{_BOT_DIR}"
SCRIPTS_DIR = os.path.join(AIBOT_DIR, "scripts")
IDX_MAIN = os.path.join(AIBOT_DIR, "movies_index.json")
IDX_SUB = os.path.join(SCRIPTS_DIR, "movies_index.json")

JUNK_RE = re.compile(
    r"(?:\bFB2\b|\bEPUB\b|\bPDF\b|\bDJVU\b|\bMOBI\b|\bMP3\b|\bFLAC\b|\bPC\b|"
    r"сборник\s+произведений|аудиокнига|книга|журнал|"
    r"\[S\d+|\[E\d+|\bS\d{2}\b|\bE\d{2}\b|сезон\s*\d+|серии\s*\d+|эфир\s+от|\[\d+x\d+\]|выпуск\s*\d+|"
    r"уральские\s+пельмени|ну-ка,\s*все\s+вместе|comedy\s+club|"
    r"\bCAMRip\b|\bTS\b|\bTeleSynch\b|\bTC\b|\bWP\b|звук\s+с\s+TS|экранка)",
    re.I,
)

QUERIES = [
    "2026", "2026 WEB-DL", "2026 BDRip", "2026 1080p", "2026 4K", "2026 мультфильм",
    "2025", "2025 WEB-DL", "2025 BDRip", "2025 мультфильм",
]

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


def main():
    pool = []
    for p in (IDX_SUB, IDX_MAIN):
        if os.path.isfile(p):
            try:
                _collect(json.load(open(p, encoding="utf-8")), pool)
            except Exception:
                continue

    for folder in (AIBOT_DIR, SCRIPTS_DIR):
        if os.path.isdir(folder):
            if folder not in sys.path:
                sys.path.insert(0, folder)
            for fn in sorted(os.listdir(folder)):
                if fn.endswith(".py") and not fn.startswith("bak_") and fn not in ("fresh_movies.py", "hourly_patrol.py", "idle_evolve.py", "router_bot.py", "mem_ext.py"):
                    fp = os.path.join(folder, fn)
                    try:
                        spec = importlib.util.spec_from_file_location("fm_" + fn[:-3], fp)
                        if spec and spec.loader:
                            mod = importlib.util.module_from_spec(spec)
                            spec.loader.exec_module(mod)
                            for fname, obj in vars(mod).items():
                                if callable(obj) and not fname.startswith("_") and any(
                                    k in fname.lower() for k in ("rutor", "search", "torrent", "movie", "find", "parse")
                                ):
                                    sig = inspect.signature(obj)
                                    params = list(sig.parameters.keys())
                                    if params and params[0] not in ("cfg", "config", "conf", "target", "uid"):
                                        for q in QUERIES:
                                            try:
                                                res = obj(q) if len(params) == 1 else obj(q, 40)
                                                if isinstance(res, list):
                                                    _collect(res, pool)
                                            except Exception:
                                                continue
                    except Exception:
                        continue

    cleaned, seen_m, seen_t = [], set(), set()
    for it in pool:
        title = str(it.get("title") or "").strip()
        mag = str(it.get("magnet") or it.get("link") or it.get("url") or "").strip()
        sd = int(it.get("seeds") or it.get("sid") or 0)
        pr = int(it.get("peers") or it.get("leech") or it.get("leechers") or 0)
        if title and mag.startswith("magnet:") and sd >= 10 and not JUNK_RE.search(title):
            mk = mag[:60].lower()
            tk = re.sub(r"\(\d{4}\).*", "", title).strip().lower()
            if mk not in seen_m and (tk not in seen_t):
                seen_m.add(mk)
                if tk:
                    seen_t.add(tk)
                m_yr = re.search(r"\((202[456])\)", title)
                yr = m_yr.group(1) if m_yr else ("2026" if "2026" in title else ("2025" if "2025" in title else "2024"))
                it2 = dict(it)
                it2["title"] = title
                it2["year"] = yr
                it2["magnet"] = mag
                it2["seeds"] = sd
                if not pr and it.get("pir"):
                    m_p = re.search(r"\d+", str(it["pir"]))
                    pr = int(m_p.group(0)) if m_p else 0
                it2["peers"] = pr
                cleaned.append(it2)

    cleaned.sort(key=lambda x: (x["year"] == "2026", x["year"] == "2025", x["seeds"] + x["peers"]), reverse=True)
    final_list = cleaned[:60]
    if final_list:
        for p in (IDX_MAIN, IDX_SUB):
            if os.path.isdir(os.path.dirname(p)):
                json.dump(final_list, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("FRESH_POOL_SAVED:", len(final_list))

    # === PUSH_TO_TORRSERVER ===
    try:
        import urllib.request

        def _fmt_size(val):
            if val is None or val == "":
                return ""
            if isinstance(val, (int, float)):
                if val <= 0:
                    return ""
                if val > 1024 * 1024:
                    gb = val / (1024 ** 3)
                    return f"{gb:.1f} ГБ" if gb >= 1 else f"{val / (1024 ** 2):.0f} МБ"
                return f"{val:.1f} ГБ"
            st = str(val).strip()
            st = re.sub(r"(?i)\bGB\b", "ГБ", st)
            st = re.sub(r"(?i)\bMB\b", "МБ", st)
            return st

        def _pick_int(d, keys):
            vals = []
            for k in keys:
                if k in d and d[k] is not None and str(d[k]).strip() != "":
                    m = re.search(r"\d+", str(d[k]))
                    if m:
                        vals.append(int(m.group(0)))
            return next((v for v in vals if v > 0), vals[0]) if vals else None

        def _fmt_cinema_item(idx, item):
            if not isinstance(item, dict):
                item = {"title": str(item)}
            raw_title = str(item.get("title", "")).strip()
            t = re.sub(r"^\[[^\]]+\]\s*", "", raw_title).split("|")[0].strip()
            t = re.sub(r"\s+от\s+.*$", "", t, flags=re.I).strip()

            q_tags = re.findall(
                r"\b(?:2160p|4K|1080p|720p|BDRemux|BDRip|WEB-DL|WEB-DLRip|WEBRip|HDRip|DVDRip|UHD|HDR10|DV)\b",
                t,
                flags=re.I,
            )
            qual = " ".join(dict.fromkeys(q_tags))

            m_yr = re.search(r"^(.*?\((?:19|20)\d{2}\))", t)
            name = m_yr.group(1).strip() if m_yr else re.sub(r"\[[^\]]*\]", "", t).strip()
            ym = re.search(r"\s*(\((?:19|20)\d{2}\))$", name)
            if ym:
                base_name = name[:ym.start()].strip()
                yr_part = ym.group(1)
                if base_name.count("/") >= 2:
                    parts = [p.strip() for p in base_name.split("/") if p.strip()]
                    name = f"{parts[0]} / {parts[-1]} {yr_part}"

            size_txt = ""
            for sk in ("size", "size_str", "size_gb", "filesize", "torrent_size", "length"):
                if item.get(sk):
                    size_txt = _fmt_size(item.get(sk))
                    if size_txt:
                        break
            if not size_txt:
                ms = re.search(r"(\d+(?:[.,]\d+)?)\s*(GB|ГБ|MB|МБ)\b", raw_title, flags=re.I)
                if ms:
                    size_txt = _fmt_size(f"{ms.group(1).replace(',', '.')} {ms.group(2)}")

            seeds = _pick_int(item, ("seeds", "seeders", "seeder", "seed", "s"))
            peers = _pick_int(item, ("pir", "peers", "leechers", "leecher", "leech", "p"))

            meta = []
            if qual:
                meta.append(qual)
            if size_txt:
                meta.append(f"💾 {size_txt}")
            if seeds is not None and peers is not None:
                meta.append(f"🌱 {seeds} / 👥 {peers}")
            elif seeds is not None:
                meta.append(f"🌱 {seeds}")

            tail = f" — {' | '.join(meta)}" if meta else ""
            return f"{idx}. **{name}**{tail}"

        ts_url = "http://localhost:8090/torrents"
        auto_db = f"{_BOT_DIR}/ts_auto.json"
        try:
            auto_hashes = json.load(open(auto_db, encoding="utf-8"))
            if not isinstance(auto_hashes, list):
                auto_hashes = []
        except Exception:
            auto_hashes = []

        req_list = urllib.request.Request(
            ts_url,
            data=json.dumps({"action": "list"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_list, timeout=5) as resp:
            existing = json.loads(resp.read().decode("utf-8") or "[]")
        existing_hashes = {str(x.get("hash", "")).lower() for x in existing if isinstance(x, dict)}

        bad_re = re.compile(
            r"(?i)(?:\bhd?cam\b|\bhd?ts\b|camrip|tsrip|telesynch?|telecine|workprint|\bmp3\b|\bмр3\b|\bflac\b|\bm4b\b|\bfb2\b|\bepub\b|аудиокниг)"
        )
        added_items = []
        for item in final_list:
            if len(added_items) >= 15:
                break
            title = item.get("title", "").strip()
            if not title or bad_re.search(title):
                continue
            mag = item.get("magnet", "")
            hm = re.search(r"btih:([0-9a-fA-F]{32,40})", mag)
            if not hm:
                continue
            h = hm.group(1).lower()
            if h in existing_hashes:
                continue
            payload = {
                "action": "add",
                "link": mag,
                "title": title,
                "poster": item.get("poster", ""),
                "save_to_db": True,
            }
            req_add = urllib.request.Request(
                ts_url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req_add, timeout=5) as resp:
                resp.read()
            existing_hashes.add(h)
            if h not in auto_hashes:
                auto_hashes.append(h)
            added_items.append(item)

        removed_ts = 0
        while len(auto_hashes) > 60:
            old_h = auto_hashes.pop(0)
            if old_h in existing_hashes:
                try:
                    req_rem = urllib.request.Request(
                        ts_url,
                        data=json.dumps({"action": "rem", "hash": old_h}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req_rem, timeout=5) as resp:
                        resp.read()
                    removed_ts += 1
                except Exception:
                    pass

        json.dump(auto_hashes, open(auto_db, "w", encoding="utf-8"), indent=2)
        print(f"TS_ADDED: {len(added_items)} | TS_ROTATED: {removed_ts}")

        if added_items:
            try:
                _ext = json.load(open(f"{_BOT_DIR}/ext_cfg.json", encoding="utf-8"))
                _cfg = json.load(open(f"{_BOT_DIR}/config.json", encoding="utf-8"))
                _gid = _ext.get("kinozal_gid")
                _url = (_ext.get("vocechat_url") or _cfg.get("vocechat_url") or "http://127.0.0.1:3000").rstrip("/")
                _pairs = [
                    (k.lower(), v)
                    for o in (_ext, _cfg)
                    if isinstance(o, dict)
                    for k, v in o.items()
                    if isinstance(v, str) and len(v) > 8 and not v.startswith(("sk-or-", "gsk_", "http"))
                ]
                _key = next(
                    (v for kl, v in _pairs if any(t in kl for t in ("voce", "vc_key", "vc_token", "bot_token", "bot_key"))),
                    "",
                ) or next(
                    (v for kl, v in _pairs if "key" in kl and not any(x in kl for x in ("openrouter", "groq", "tmdb", "kp", "kino", "search"))),
                    "",
                )
                if _gid is not None and _key:
                    blocks = [f"🎬 **Новые фильмы на ТВ ({len(added_items)}):**"] + [
                        _fmt_cinema_item(i, _it) for i, _it in enumerate(added_items, 1)
                    ]
                    req_vc = urllib.request.Request(
                        f"{_url}/api/bot/send_to_group/{_gid}",
                        data="\n\n".join(blocks).encode("utf-8"),
                        headers={"x-api-key": _key, "Content-Type": "text/markdown"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req_vc, timeout=8) as r_vc:
                        r_vc.read()
                    print(f"KINOZAL_SENT: {len(added_items)}")
            except Exception as e_vc:
                print("KINOZAL_ERR:", e_vc)
    except Exception as e:
        print("TS_PUSH_ERR:", e)

if __name__ == "__main__":
    main()
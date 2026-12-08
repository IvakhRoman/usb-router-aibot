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
import datetime, json, os, py_compile, re, shutil, sqlite3, sys, time, urllib.request

BASE = f"{_BOT_DIR}"
sys.path.insert(0, BASE)
import ver_mgr

STATE_F = os.path.join(BASE, "idle_evolve_state.json")
ELOG = os.path.join(BASE, "evolve.log")
BDB = os.path.join(BASE, "brain.db")
BLOG = os.path.join(BASE, "bot.log")
PLOG = os.path.join(BASE, "patrol.log")
BDIR = os.path.join(BASE, "backups")
SDIR = os.path.join(BASE, "scripts")

def log_ev(msg):
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = open(ELOG, encoding="utf-8", errors="ignore").readlines()[-199:] if os.path.isfile(ELOG) else []
    lines.append(f"[{ts}] {msg}\n")
    open(ELOG, "w", encoding="utf-8").writelines(lines)

def load_st():
    if os.path.isfile(STATE_F):
        try:
            st = json.load(open(STATE_F, encoding="utf-8"))
            st.setdefault("target_idx", 0)
            st.setdefault("history", [])
            return st
        except Exception:
            pass
    return {"last_maint_ts": 0, "last_ai_ts": 0, "target_idx": 0, "history": []}

def save_st(st):
    json.dump(st, open(STATE_F, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

def notify(text):
    try:
        import mem_ext
        if callable(getattr(mem_ext, "notify_admin", None)):
            mem_ext.notify_admin(text)
    except Exception as e:
        log_ev(f"NOTIFY_ERR: {e}")

def run_maint():
    os.makedirs(BDIR, exist_ok=True)
    acts = []
    for fn in ("router_bot.py", "mem_ext.py", "fresh_movies.py", "hourly_patrol.py", "ver_mgr.py", "idle_evolve.py"):
        fp = os.path.join(BASE, fn)
        bak = os.path.join(BDIR, fn + ".last_good")
        if not os.path.isfile(fp):
            continue
        try:
            py_compile.compile(fp, doraise=True)
            ver_mgr.save_snap(fp, "maint")
            shutil.copy2(fp, bak)
        except Exception as e:
            if os.path.isfile(bak):
                shutil.copy2(bak, fp)
                acts.append(f"откат `{fn}` ({e})")
    if os.path.isfile(BDB):
        con = sqlite3.connect(BDB)
        cur = con.cursor()
        if (cur.execute("PRAGMA integrity_check").fetchone() or [""])[0] == "ok":
            cur.execute("DELETE FROM qa_cache WHERE hits <= 1 AND ts < ?", (time.time() - 30 * 86400,))
            if cur.rowcount > 0:
                acts.append(f"очищено {cur.rowcount} записей кэша")
            con.commit()
            cur.execute("VACUUM")
        con.close()
    res = ", ".join(acts) if acts else "код, версии и brain.db в норме"
    log_ev(f"MAINT_OK: {res}")
    return res

def get_creds():
    key = os.environ.get("OPENROUTER_API_KEY", "")
    coder_mod, fallback_mod = "", "anthropic/claude-sonnet-5.5"
    for cn in ("config.json", "ext_cfg.json"):
        cp = os.path.join(BASE, cn)
        if os.path.isfile(cp):
            d = json.load(open(cp, encoding="utf-8"))
            key = key or d.get("openrouter_api_key") or d.get("api_key") or d.get("or_key") or ""
            if d.get("coder_model"):
                coder_mod = d["coder_model"]
            elif d.get("chat_model") or d.get("model"):
                fallback_mod = d.get("chat_model") or d.get("model")
    return key.strip(), (coder_mod or fallback_mod).strip()

def run_ai(maint, st):
    key, mod = get_creds()
    if not key:
        return log_ev("AI_SKIP: нет ключа OpenRouter")
    os.makedirs(SDIR, exist_ok=True)
    cands = [p for p in [os.path.join(BASE, x) for x in ("fresh_movies.py", "hourly_patrol.py", "mem_ext.py")] + [os.path.join(SDIR, x) for x in sorted(os.listdir(SDIR)) if x.endswith(".py")] if os.path.isfile(p)]
    tfp = cands[st.get("target_idx", 0) % len(cands)]
    st["target_idx"] = (st.get("target_idx", 0) + 1) % len(cands)
    trel = os.path.relpath(tfp, BASE)
    old_code = open(tfp, encoding="utf-8", errors="ignore").read()
    blog = "".join(open(BLOG, encoding="utf-8", errors="ignore").readlines()[-30:]) if os.path.isfile(BLOG) else ""
    plog = "".join(open(PLOG, encoding="utf-8", errors="ignore").readlines()[-15:]) if os.path.isfile(PLOG) else ""
    adir = os.path.join(BASE, "addons")
    os.makedirs(adir, exist_ok=True)
    prompt = (
        "Ты инженер эволюции ASSISTbot на ASUS RT-BE92U. НИКОГДА не переписывай файл целиком — только точечно дополняй или исправляй.\n"
        "Верни ТОЛЬКО JSON: {\"summary\":\"вывод\",\"goal\":\"цель\",\"patches\":[{\"find\":\"точный уникальный фрагмент из файла\",\"replace\":\"дополненный или исправленный фрагмент\"}],\"new_addon\":null или {\"filename\":\"name.py\",\"code\":\"код нового модуля\"},\"recs\":[\"совет\"]}\n"
        "Правила: 1) Каждый 'find' должен встречаться в файле РОВНО 1 раз; 2) Не удаляй существующие функции def/class и всегда добавляй import для любых новых функций; 3) Новые крупные функции выноси в new_addon (в каждом файле addons/*.py обязательны TRIGGERS = ['команда'] в нижнем регистре и def handle(text, cfg=None): return 'ответ').\n"
        f"Уже внедрено: {st.get('history', [])[-6:]}\nЛоги patrol:\n{plog}\nЛоги bot:\n{blog}\n=== ФАЙЛ {trel} ===\n{old_code[:28000]}"
    )
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=json.dumps({"model": mod, "messages": (([{"role": "system", "content": _load_skills()}] if _load_skills() else []) + ([{"role": "user", "content": prompt}])), "temperature": 0.2, "max_tokens": 8192}).encode(), headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        raw = json.loads(urllib.request.urlopen(req, timeout=90).read().decode())["choices"][0]["message"]["content"].strip()
        clean_raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw).strip()
        m_obj = re.search(r"\{.*\}", clean_raw, flags=re.S)
        if m_obj:
            clean_raw = m_obj.group(0)
        try:
            res = json.loads(clean_raw)
        except json.JSONDecodeError:
            fixed_raw = re.sub(r'\\(?!["\\/bfnrtu])', r'\\\\', clean_raw)
            res = json.loads(fixed_raw)
    except Exception as e:
        return log_ev(f"AI_ERR: {e}")

    import ast
    applied = []
    patches = res.get("patches") or []
    if isinstance(patches, list) and patches:
        ncode = old_code
        p_cnt = 0
        for p_item in patches:
            if not isinstance(p_item, dict):
                continue
            f_str = p_item.get("find")
            r_str = p_item.get("replace")
            if not isinstance(f_str, str) or not isinstance(r_str, str) or not f_str or f_str == r_str:
                continue
            hits = ncode.count(f_str)
            if hits == 1:
                ncode = ncode.replace(f_str, r_str, 1)
                p_cnt += 1
            else:
                log_ev(f"PATCH_SKIP ({trel}): hits={hits}")
        if p_cnt > 0 and ncode.strip() != old_code.strip():
            try:
                old_defs = {n.name for n in ast.walk(ast.parse(old_code)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
                new_defs = {n.name for n in ast.walk(ast.parse(ncode)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
                missing = old_defs - new_defs
                if missing:
                    log_ev(f"REJECTED ({trel}): удалены функции {sorted(missing)}")
                else:
                    ok, why = ver_mgr.validate_code(old_code, ncode)
                    if not ok:
                        log_ev(f"REJECTED ({trel}): {why}")
                    else:
                        tmp = "/tmp/ev_cand.py"
                        open(tmp, "w", encoding="utf-8").write(ncode)
                        py_compile.compile(tmp, doraise=True)
                        snap = ver_mgr.save_snap(tfp, "before_evolve")
                        shutil.move(tmp, tfp)
                        ver_mgr.save_snap(tfp, "evolve")
                        note = f"{trel} (+{p_cnt} патч.): {res.get('goal', 'улучшение')} (резерв: {snap})"
                        applied.append(note)
                        st.setdefault("history", []).append(note)
            except Exception as e:
                log_ev(f"PATCH_ERR ({trel}): {e}")

    addon = res.get("new_addon")
    if isinstance(addon, dict) and isinstance(addon.get("filename"), str) and isinstance(addon.get("code"), str):
        afn = re.sub(r"[^a-zA-Z0-9_]", "", os.path.splitext(os.path.basename(addon["filename"]))[0])
        acode = addon["code"].strip()
        if afn and acode:
            afp = os.path.join(adir, f"{afn}.py")
            if not os.path.exists(afp):
                try:
                    ast.parse(acode)
                    tmp_a = "/tmp/ev_addon.py"
                    open(tmp_a, "w", encoding="utf-8").write(acode + "\n")
                    py_compile.compile(tmp_a, doraise=True)
                    shutil.move(tmp_a, afp)
                    note = f"addons/{afn}.py: {res.get('goal', 'новый модуль')}"
                    applied.append(note)
                    st.setdefault("history", []).append(note)
                except Exception as e:
                    log_ev(f"ADDON_ERR ({afn}.py): {e}")

    rep = [f"🧬 **Эволюция ASSISTbot (`{trel}` • `{mod}`)**", f"- **Техсостояние:** {maint}", f"- **Аудит:** {res.get('summary', 'норма')}"]
    if applied:
        rep.append(f"- **Внедрено:** {'; '.join(applied)}")
        rep.append(f"- **Откат:** `откат {os.path.basename(tfp)}`")
    for r in (res.get("recs") or [])[:2]:
        rep.append(f"- 💡 {r}")
    log_ev(f"AI_AUDIT_OK [{mod}]: " + ("; ".join(applied) if applied else f"проверен {trel}"))
    notify("\n".join(rep))

def main():
    force = "--force" in sys.argv
    st, now = load_st(), time.time()
    mtimes = [os.path.getmtime(p) for p in (BLOG, BDB) if os.path.isfile(p)]
    idle = int(now - max(mtimes)) if mtimes else 99999
    if not force and (idle < 1800 or os.getloadavg()[0] >= 1.0):
        return
    maint = run_maint() if (force or now - st.get("last_maint_ts", 0) >= 7200) else None
    if maint:
        st["last_maint_ts"] = now
    if force or (idle >= 2700 and now - st.get("last_ai_ts", 0) >= 86400):
        run_ai(maint or run_maint(), st)
        st["last_ai_ts"] = now
    save_st(st)

if __name__ == "__main__":
    main()

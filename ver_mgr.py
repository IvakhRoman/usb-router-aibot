import os as _os
_BOT_DIR = _os.path.dirname(_os.path.abspath(__file__))
_SSD_DIR = _os.path.dirname(_BOT_DIR)
import ast, datetime, hashlib, os, shutil

BASE = f"{_BOT_DIR}"
HDIR = os.path.join(BASE, "backups", "history")

def sha256(fp):
    h = hashlib.sha256()
    with open(fp, "rb") as f:
        for b in iter(lambda: f.read(8192), b""):
            h.update(b)
    return h.hexdigest()

def save_snap(fp, tag="auto", keep=15):
    if not os.path.isfile(fp):
        return None
    os.makedirs(HDIR, exist_ok=True)
    stem = os.path.splitext(os.path.basename(fp))[0]
    h = sha256(fp)
    snaps = sorted([os.path.join(HDIR, x) for x in os.listdir(HDIR) if x.startswith(stem + "_") and x.endswith(".py")])
    if snaps and sha256(snaps[-1]) == h:
        return os.path.basename(snaps[-1])
    st = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    name = f"{stem}_{st}_{tag}.py"
    dst = os.path.join(HDIR, name)
    shutil.copy2(fp, dst)
    snaps.append(dst)
    for old in snaps[:-keep]:
        try:
            os.remove(old)
        except Exception:
            pass
    return name

def list_snaps():
    return sorted([x for x in os.listdir(HDIR) if x.endswith(".py")], reverse=True) if os.path.isdir(HDIR) else []

def rollback_file(fname):
    fname = os.path.basename(fname.strip())
    if not fname.endswith(".py"):
        fname += ".py"
    stem = os.path.splitext(fname)[0]
    dst = os.path.join(BASE, fname) if os.path.isfile(os.path.join(BASE, fname)) else os.path.join(BASE, "scripts", fname)
    snaps = sorted([os.path.join(HDIR, x) for x in os.listdir(HDIR) if x.startswith(stem + "_") and x.endswith(".py")]) if os.path.isdir(HDIR) else []
    if not snaps:
        return False, f"Для `{fname}` нет сохранённых версий.", False
    chosen = snaps[-1]
    if os.path.isfile(dst) and len(snaps) >= 2 and sha256(chosen) == sha256(dst):
        chosen = snaps[-2]
    shutil.copy2(chosen, dst)
    lg = os.path.join(BASE, "backups", fname + ".last_good")
    if os.path.isfile(lg):
        shutil.copy2(chosen, lg)
    return True, f"Файл `{fname}` откачен на `{os.path.basename(chosen)}`.", fname in ("router_bot.py", "mem_ext.py")

def validate_code(old_code, new_code):
    for bad in ("mkfs", "dd if=", "> /dev/", "reboot", "poweroff", "halt"):
        if bad in new_code.lower():
            return False, f"запрещённая команда: {bad}"
    if len(new_code.strip()) < max(120, int(len(old_code.strip()) * 0.65)):
        return False, "код слишком короткий (риск обрезки)"
    try:
        ot, nt = ast.parse(old_code), ast.parse(new_code)
    except Exception as e:
        return False, f"ошибка синтаксиса: {e}"
    of = {n.name for n in ot.body if isinstance(n, ast.FunctionDef)}
    nf = {n.name for n in nt.body if isinstance(n, ast.FunctionDef)}
    if of - nf:
        return False, f"удалены функции: {sorted(of - nf)}"
    return True, "OK"

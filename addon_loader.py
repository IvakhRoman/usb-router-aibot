import os as _os
_BOT_DIR = _os.path.dirname(_os.path.abspath(__file__))
_SSD_DIR = _os.path.dirname(_BOT_DIR)
import importlib.util
import inspect
import os
import re

ADDONS_DIR = f"{_BOT_DIR}/addons"
_CACHE = {}


def _load_mod(fp):
    mtime = os.path.getmtime(fp)
    cached = _CACHE.get(fp)
    if cached and cached[0] == mtime:
        return cached[1]
    name = "addon_" + os.path.splitext(os.path.basename(fp))[0]
    spec = importlib.util.spec_from_file_location(name, fp)
    if not spec or not spec.loader:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    _CACHE[fp] = (mtime, mod)
    return mod


def run_addon(raw_text, cfg=None):
    if not os.path.isdir(ADDONS_DIR):
        return None
    text = re.sub(r"^@\S+\s+", "", (raw_text or "").strip())
    if not text:
        return None
    low = text.lower()

    for fn_name in sorted(os.listdir(ADDONS_DIR)):
        if not fn_name.endswith(".py") or fn_name.startswith("_"):
            continue
        fp = os.path.join(ADDONS_DIR, fn_name)
        try:
            mod = _load_mod(fp)
            if not mod:
                continue
            triggers = getattr(mod, "TRIGGERS", None)
            handler = getattr(mod, "handle", None)
            if not isinstance(triggers, (list, tuple, set)) or not callable(handler):
                continue
            for tr in triggers:
                t_norm = str(tr).strip().lower()
                if t_norm and (low == t_norm or low.startswith(t_norm + " ")):
                    params = inspect.signature(handler).parameters
                    res = handler(text, cfg) if len(params) >= 2 else handler(text)
                    if res is not None:
                        return t_norm, str(res)
        except Exception as e:
            return fn_name, f"⚠️ Ошибка плагина `{fn_name}`: {e}"
    return None

import os
import re
import subprocess

TRIGGERS = ["системный лог", "сислог", "syslog", "лог роутера", "журнал"]

_LOG_PATHS = ("/tmp/syslog.log", "/var/log/messages", "/var/log/syslog")
_NOISE_RE = re.compile(r"\bkernel:\s*(DROP|ACCEPT)\b")
_ERR_RE = re.compile(r"\b(err|error|warn|warning|fail|failed|crit|alert|emerg|panic|oom|segfault)\b", re.I)


def _read_lines():
    for path in _LOG_PATHS:
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    return path, f.readlines()
            except Exception:
                pass
    try:
        out = subprocess.check_output(["logread"], text=True, errors="replace", timeout=3)
        return "logread", out.splitlines()
    except Exception:
        return None, []


def handle(text, cfg=None):
    src, lines = _read_lines()
    if not src:
        return "⚠️ Системный журнал не найден (`/tmp/syslog.log` или `logread`)."

    low = text.lower()
    show_all = any(w in low for w in ("все", "весь", "полн", "raw", "drop"))
    only_err = any(w in low for w in ("ошиб", "err", "warn", "сбо"))

    m = re.search(r"\b(\d{1,2})\b", low)
    limit = min(max(int(m.group(1)), 5), 50) if m else 20

    cleaned = [l.rstrip() for l in lines if l.strip()]
    if only_err:
        filtered = [l for l in cleaned if _ERR_RE.search(l)]
        mode_label = "ошибки и предупреждения"
    elif show_all:
        filtered = cleaned
        mode_label = "все записи (включая firewall)"
    else:
        filtered = [l for l in cleaned if not _NOISE_RE.search(l)]
        mode_label = "без шума firewall DROP"

    tail = filtered[-limit:]
    if not tail:
        return f"📋 **Системный лог (`{src}`, {mode_label}):** подходящих записей нет."

    body = "\n".join(tail)
    if len(body) > 3400:
        body = "...\n" + body[-3400:]

    return (
        f"📋 **Системный лог (`{src}`, последние {len(tail)}, {mode_label}):**\n"
        f"```\n{body}\n```\n"
        f"_Подсказка: `системный лог все` — с пакетами DROP, `системный лог ошибки` — только сбои._"
    )

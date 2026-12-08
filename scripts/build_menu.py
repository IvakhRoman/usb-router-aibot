import ast
import glob
import os
import re

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDONS_DIR = os.path.join(BASE_DIR, "addons")

STOP_WORDS = {
    "utf-8", "ignore", "replace", "true", "false", "none", "get", "post",
    "ok", "error", "warn", "http", "https", "json", "text", "data",
    "status", "cmdline", "comm", "proc", "tmp", "opt", "bin", "sh",
    "python3", "router_bot.py", "check_services.py", "build_menu.py",
    "меню", "команды", "помощь", "help", "menu",
}


def _extract_comment_desc(raw_text):
    for line in raw_text.splitlines()[:12]:
        s = line.strip()
        if s.startswith("#!") or "coding:" in s:
            continue
        if s.startswith("#"):
            clean = s.lstrip("#").strip(" -—:")
            if len(clean) >= 4:
                return clean
        elif s:
            break
    return ""


def _extract_triggers(tree):
    explicit = []
    inferred = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id.upper() in ("TRIGGERS", "COMMANDS", "ALIASES", "KEYWORDS"):
                    if isinstance(node.value, (ast.List, ast.Tuple, ast.Set)):
                        for elt in node.value.elts:
                            if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                                val = elt.value.strip().lower()
                                if val and val not in explicit:
                                    explicit.append(val)
        elif isinstance(node, ast.Compare):
            for comp in node.comparators:
                elts = comp.elts if isinstance(comp, (ast.List, ast.Tuple, ast.Set)) else [comp]
                for elt in elts:
                    if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                        val = elt.value.strip().lower()
                        if 2 <= len(val) <= 24 and val not in STOP_WORDS and not any(ch in val for ch in "/.\\:{}[]<>="):
                            if val not in inferred:
                                inferred.append(val)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in ("startswith", "endswith") and node.args:
                arg0 = node.args[0]
                elts = arg0.elts if isinstance(arg0, (ast.List, ast.Tuple, ast.Set)) else [arg0]
                for elt in elts:
                    if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                        val = elt.value.strip().lower()
                        if 2 <= len(val) <= 24 and val not in STOP_WORDS and not any(ch in val for ch in "/.\\:{}[]<>="):
                            if val not in inferred:
                                inferred.append(val)
    return explicit if explicit else inferred[:4]


def scan_addons():
    items = []
    if not os.path.isdir(ADDONS_DIR):
        return items
    for path in sorted(glob.glob(os.path.join(ADDONS_DIR, "*.py"))):
        fname = os.path.basename(path)
        if fname.startswith("_"):
            continue
        mod_name = os.path.splitext(fname)[0]
        try:
            raw = open(path, "r", encoding="utf-8", errors="replace").read()
            tree = ast.parse(raw, filename=fname)
            doc = ast.get_docstring(tree) or ""
            desc = doc.strip().splitlines()[0].strip() if doc.strip() else _extract_comment_desc(raw)
            triggers = _extract_triggers(tree)
            items.append((mod_name, triggers, desc))
        except Exception as e:
            items.append((mod_name, [], f"ошибка разбора ({e})"))
    return items


def main():
    lines = [
        "📋 **Меню быстрых команд (`0 токенов`):**",
        "• `система` — статус служб (Nginx, ASSISTbot, VoceChat, TorrServer, FileBrowser), ОЗУ и Swap",
        "• `железо` — температура CPU, загрузка процессора и аптайм роутера",
        "• `меню` (или `команды`, `помощь`, `?`) — актуальный список команд и плагинов",
        "",
        "🧩 **Активные плагины (`addons/`):**",
    ]
    addons = scan_addons()
    if not addons:
        lines.append("• Плагины в каталоге `addons/` пока не найдены.")
    else:
        for mod_name, triggers, desc in addons:
            trig_str = f" ({', '.join(f'`{t}`' for t in triggers)})" if triggers else ""
            desc_str = f" — {desc}" if desc else ""
            lines.append(f"• **{mod_name}**{trig_str}{desc_str}")

    lines.append("")
    lines.append("⏰ **Автоматизация:** ежечасный патруль служб + утренний дайджест в `08:00`.")
    print("\n".join(lines))


if __name__ == "__main__":
    main()

import difflib
import os
from pathlib import Path

# Русские синонимы -> английские имена/паттерны
SYNONYMS = {
    "стим": ["steam"],
    "дискорд": ["discord"],
    "телеграм": ["telegram"],
    "хром": ["chrome", "google chrome"],
    "проводник": ["explorer", "explorer.exe"],
    "блокнот": ["notepad", "notepad.exe"],
    "калькулятор": ["calculator", "calc"],
    "диспетчер задач": ["task manager", "taskmgr"],
    "вайбер": ["viber"],
    "вотсап": ["whatsapp"],
    "скайп": ["skype"],
    "зум": ["zoom"],
    "ютуб": ["youtube"],
    "фотошоп": ["photoshop"],
    "ворд": ["winword", "word"],
    "эксель": ["excel"],
    "паверпоинт": ["powerpoint"],
    "аутлук": ["outlook"],
    "браузер": ["chrome", "firefox", "msedge"],
    "яндекс": ["yandex"],
    "опера": ["opera"],
    "файрфокс": ["firefox"],
    "фаерфокс": ["firefox", "mozilla firefox"],
    "фаер фокс": ["firefox", "mozilla firefox"],
    "мозилла": ["mozilla firefox", "firefox"],
    "vscode": ["visual studio code", "code"],
    "виэскод": ["visual studio code", "code"],
    "виэскоде": ["visual studio code", "code"],
    "эдж": ["edge", "msedge"],
}

# Стандартные пути Firefox: используются, если .lnk не попал в индекс
FIREFOX_PATHS = (
    r"C:\Program Files\Mozilla Firefox\firefox.exe",
    r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe",
)

# Фонетическая транслитерация русского -> латиница.
# Сначала многосимвольные сочетания, затем одиночные буквы.
_TRANSLIT_MULTI = (
    ("кс", "x"), ("кс", "ks"),
    ("дж", "j"), ("дж", "dzh"),
    ("shader", "sh"),  # служебная пара не используется ниже
    ("шч", "shch"), ("щ", "shch"), ("щ", "sch"),
    ("ч", "ch"), ("ш", "sh"), ("ж", "zh"), ("х", "kh"), ("х", "h"),
    ("ц", "ts"), ("ю", "yu"), ("ю", "iu"), ("я", "ya"), ("я", "ia"),
    ("ё", "yo"), ("ё", "e"), ("й", "y"), ("й", "i"),
    ("ы", "y"), ("ы", "i"),
)
_TRANSLIT_SINGLE = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e",
    "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l",
    "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s",
    "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "ts", "ч": "ch",
    "ш": "sh", "щ": "shch", "ъ": "", "ы": "y", "ь": "", "э": "e",
    "ю": "yu", "я": "ya", "ё": "yo",
}
# Лёгкая фонетическая нормализация латиницы для сравнения вариантов
_PHONETIC_REPLACEMENTS = (
    ("ph", "f"), ("ck", "k"), ("sch", "sh"), ("tch", "ch"),
    ("qu", "kw"), ("x", "ks"),
)


def _transliterate_word(word: str, multi_map: dict) -> str:
    out = []
    i = 0
    text = word.lower()
    while i < len(text):
        if i + 1 < len(text) and text[i:i + 2] in multi_map:
            out.append(multi_map[text[i:i + 2]])
            i += 2
            continue
        ch = text[i]
        out.append(_TRANSLIT_SINGLE.get(ch, ch))
        i += 1
    return "".join(out)


def translit_variants(text: str):
    """
    Фонетическая транслитерация русского текста в латиницу.

    Возвращает несколько вариантов в нижнем регистре: с пробелами и без них.
    Примеры: «фаерфокс» и «фаер фокс» -> firefox / faerfoks / firefox...
    """
    cleaned = _norm(text)
    if not cleaned:
        return []

    words = cleaned.split()
    maps = []
    seen_maps = []
    for src, dst in _TRANSLIT_MULTI:
        if src == "shader":
            continue
        if len(src) == 2:
            pair = (src, dst)
            if pair not in seen_maps:
                seen_maps.append(pair)
    multi_maps = []
    for src, dst in seen_maps:
        multi_maps.append({src: dst})
    if not multi_maps:
        multi_maps = [{}]

    variants = set()
    for multi_map in multi_maps:
        translated = " ".join(_transliterate_word(w, multi_map) for w in words)
        translated = _norm(translated)
        if translated:
            variants.add(translated)
            compact = translated.replace(" ", "")
            if compact:
                variants.add(compact)

    # Дополнительные фонетические варианты для наиболее частых сочетаний
    extra = set()
    for variant in variants:
        phonetic = variant
        for src, dst in _PHONETIC_REPLACEMENTS:
            phonetic = phonetic.replace(src, dst)
        if phonetic != variant:
            extra.add(phonetic)
            extra.add(phonetic.replace(" ", ""))

    # Прямое отображение частых русскоязычных написаний
    if cleaned.replace(" ", "") in ("фаерфокс", "фаирфокс", "фаерфоксбраузер"):
        variants.update({"firefox", "mozilla firefox", "mozillafirefox"})
    if cleaned in ("фаер фокс", "фаир фокс"):
        variants.update({"firefox", "mozilla firefox", "mozillafirefox"})

    variants.update(extra)
    return sorted(v for v in variants if v)


transliterate = translit_variants

# Системные программы: ключ -> (exe для запуска, известные заголовки окна)
SYSTEM_APPS = {
    "проводник": ("explorer.exe", ["explorer", "проводник", "file explorer"]),
    "блокнот": ("notepad.exe", ["notepad", "блокнот"]),
    "калькулятор": ("calc.exe", ["calculator", "калькулятор", "calc"]),
    "диспетчер задач": ("taskmgr.exe", ["task manager", "диспетчер задач", "taskmgr"]),
}

SKIP_EXE = (
    "uninstall", "unins", "setup", "installer", "crashpad",
    "updater", "update", "redist", "vc_redist",
)

MAX_DEPTH_EXE = 4


def _norm(s: str) -> str:
    return " ".join(str(s).lower().replace("_", " ").replace("-", " ").split())


def _shortcut_dirs():
    dirs = []
    appdata = os.environ.get("APPDATA", "")
    programdata = os.environ.get("PROGRAMDATA", "")
    userprofile = os.environ.get("USERPROFILE", "")
    if appdata:
        dirs.append(os.path.join(appdata, "Microsoft", "Windows",
                                 "Start Menu", "Programs"))
    if programdata:
        dirs.append(os.path.join(programdata, "Microsoft", "Windows",
                                 "Start Menu", "Programs"))
    if userprofile:
        dirs.append(os.path.join(userprofile, "Desktop"))
        dirs.append(os.path.join(userprofile, "OneDrive", "Desktop"))
    return dirs


def _exe_dirs():
    dirs = []
    for key in ("ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(key, "")
        if base:
            dirs.append(base)
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        dirs.append(os.path.join(local, "Programs"))
        dirs.append(local)
    return [d for d in dirs if d and os.path.isdir(d)]


def _walk_limited(base, max_depth, suffixes):
    base = os.path.abspath(base)
    base_depth = base.rstrip(os.sep).count(os.sep)
    for root, dirs, files in os.walk(base):
        depth = root.rstrip(os.sep).count(os.sep) - base_depth
        if depth >= max_depth:
            dirs[:] = []
        for f in files:
            if f.lower().endswith(suffixes):
                yield os.path.join(root, f)


def _collect():
    shortcuts = {}

    def add(name, path):
        key = _norm(name)
        if key and key not in shortcuts:
            shortcuts[key] = path

    # Системные: ключ программы и все её синонимы-паттерны
    for ru, (exe, _titles) in SYSTEM_APPS.items():
        add(ru, exe)
        for alias in SYNONYMS.get(ru, []):
            add(alias, exe)

    # Стандартные пути Firefox, если ярлык не попал в индекс сканирования
    for firefox_path in FIREFOX_PATHS:
        if os.path.isfile(firefox_path):
            add("firefox", firefox_path)
            add("mozilla firefox", firefox_path)
            add("firefox.exe", firefox_path)

    # Ярлыки из меню «Пуск» и с рабочих столов
    for d in _shortcut_dirs():
        if not os.path.isdir(d):
            continue
        for full in _walk_limited(d, 6, (".lnk",)):
            add(Path(full).stem, full)

    # .exe в Program Files / LOCALAPPDATA\Programs (глубина до 4)
    for d in _exe_dirs():
        if not os.path.isdir(d):
            continue
        for full in _walk_limited(d, MAX_DEPTH_EXE, (".exe",)):
            low = os.path.basename(full).lower()
            if any(bad in low for bad in SKIP_EXE):
                continue
            add(Path(full).stem, full)
    return shortcuts


_cache = None


def get_shortcuts():
    global _cache
    if _cache is None:
        _cache = _collect()
    return _cache


def refresh_shortcuts():
    global _cache
    _cache = _collect()
    return _cache


def known_app_names():
    """Все ключи + русские синонимы — для распознавания голого имени в commands.py."""
    names = set(get_shortcuts().keys())
    names.update(SYNONYMS.keys())
    for _ru, (_exe, titles) in SYSTEM_APPS.items():
        names.update(titles)

    # Русские транслитерации известных латиницей названий:
    # «фаерфокс» должно распознаваться без жёсткого совпадения русского имени.
    extra = set()
    for name in list(names):
        if any("\u0400" <= ch <= "\u04ff" for ch in name):
            continue
        for variant in translit_variants(name):
            extra.add(variant)
    names.update(extra)
    names.update({"фаерфокс", "фаер фокс", "файрфокс", "мозилла",
                  "виэскод", "виэскоде"})
    return names


def _query_variants(cleaned: str):
    variants = [cleaned]
    variants.extend(translit_variants(cleaned))
    for ru, aliases in SYNONYMS.items():
        if cleaned == ru or cleaned in aliases:
            variants.extend([ru] + aliases)
            variants.extend(translit_variants(ru))
    return list(dict.fromkeys(_norm(v) for v in variants if v))


def find_app(query: str):
    """(название, путь) или (None, None). Подстрока + нечёткое совпадение."""
    shortcuts = get_shortcuts()
    cleaned = _norm(query)
    if not cleaned:
        return None, None
    variants = _query_variants(cleaned)

    # 1) Точное совпадение по варианту
    for v in variants:
        if v in shortcuts:
            return v, shortcuts[v]

    # 2) Подстрока в любую сторону
    for name, path in shortcuts.items():
        for v in variants:
            if v in name or name in v:
                return name, path

    # 3) Нечёткое совпадение (опечатки/транслитерация) — сравниваем все варианты
    names = list(shortcuts.keys())
    compact_names = {name.replace(" ", ""): (name, path)
                     for name, path in shortcuts.items()}
    for v in variants:
        compact_v = v.replace(" ", "")
        if compact_v in compact_names:
            return compact_names[compact_v]
        match = difflib.get_close_matches(v, names, n=1, cutoff=0.6)
        if match:
            return match[0], shortcuts[match[0]]
        compact_match = difflib.get_close_matches(
            compact_v, list(compact_names.keys()), n=1, cutoff=0.6)
        if compact_match:
            return compact_names[compact_match[0]]

    # 4) Русское название — системная программа
    for ru, (exe, _t) in SYSTEM_APPS.items():
        if cleaned == ru:
            return ru, exe
    return None, None


def launch_app(query: str) -> str:
    trigger_words = (
        "открой", "запусти", "включи", "открыть", "запустить",
        "включить", "open", "start", "run", "launch",
    )
    cleaned = _norm(query)
    # Убираем ведущие глаголы запуска
    changed = True
    while changed:
        changed = False
        for w in trigger_words:
            if cleaned == w or cleaned.startswith(w + " "):
                cleaned = cleaned[len(w):].strip()
                changed = True
    if not cleaned:
        return "Не указано название приложения"
    name, path = find_app(cleaned)
    if path:
        try:
            os.startfile(path)
        except Exception as e:
            return f'Не удалось запустить "{name}": {e}'
        return f"Открываю {name}"
    return f'Не нашёл приложение "{cleaned}" на этом компьютере'


def close_app(query: str) -> str:
    """Закрывает окна/процессы приложения по названию. Используется из commands.py."""
    cleaned = _norm(query)
    if not cleaned:
        return "Не указано, какое приложение закрыть"
    variants = _query_variants(cleaned)
    exe_names = set()
    for ru, (exe, titles) in SYSTEM_APPS.items():
        if cleaned == ru or cleaned in titles:
            exe_names.add(exe.lower())
    name, path = find_app(cleaned)
    if path and path.lower().endswith(".exe"):
        exe_names.add(os.path.basename(path).lower())
    for v in variants:
        exe_names.add(v)
        exe_names.add(v.replace(" ", "") + ".exe")
        exe_names.add(v.replace(" ", "_") + ".exe")

    closed = 0
    # 1) Закрыть окна по заголовку (win32gui)
    try:
        import win32gui
        import win32con

        def enum_handler(hwnd, _):
            nonlocal closed
            try:
                if not win32gui.IsWindowVisible(hwnd):
                    return
                title = _norm(win32gui.GetWindowText(hwnd))
                if not title:
                    return
                for v in variants:
                    if v and (v in title or title == name):
                        win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
                        closed += 1
                        break
            except Exception:
                pass

        win32gui.EnumWindows(enum_handler, None)
    except Exception:
        pass

    # 2) Завершить процессы по имени exe (psutil)
    titles_low = set()
    for ru, (_exe, titles) in SYSTEM_APPS.items():
        if cleaned == ru:
            titles_low.update(t.lower() for t in titles)
    try:
        import psutil
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                if proc.info.get("pid") == os.getpid():
                    continue
                pname = (proc.info.get("name") or "").lower()
                # explorer.exe не завершаем процессом — для него достаточно WM_CLOSE выше
                if pname == "explorer.exe":
                    continue
                if pname in exe_names or pname in titles_low:
                    proc.terminate()
                    closed += 1
            except Exception:
                continue
    except Exception:
        pass

    if closed:
        return f"Закрыл {cleaned}"
    return (f'Не нашёл открытых окон или процессов приложения '
            f'"{cleaned}" для закрытия')


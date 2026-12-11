"""Управление вкладками запущенного Firefox через Windows UI Automation."""
import os
import subprocess
import time
from urllib.parse import quote_plus

import app_launcher

try:
    import uiautomation as auto
except Exception:
    auto = None

SITE_SYNONYMS = {
    "джимини": ["gemini"], "гемини": ["gemini"],
    "ютуб": ["youtube"], "ютюб": ["youtube"], "ютьюб": ["youtube"],
    "гугл": ["google"], "дискорд": ["discord"],
    "телеграм": ["telegram"], "стим": ["steam"],
    "гитхаб": ["github"], "википедия": ["wikipedia"],
}
# Известные веб-сайты: русское/английское название -> URL.
KNOWN_SITES = {
    "ютуб": "https://www.youtube.com",
    "youtube": "https://www.youtube.com",
    "гитхаб": "https://github.com",
    "github": "https://github.com",
    "джимини": "https://gemini.google.com",
    "гемини": "https://gemini.google.com",
    "gemini": "https://gemini.google.com",
    "дискорд": "https://discord.com/app",
    "discord": "https://discord.com/app",
    "стим": "https://store.steampowered.com",
    "steam": "https://store.steampowered.com",
    "телеграм": "https://web.telegram.org",
    "telegram": "https://web.telegram.org",
    "гугл": "https://www.google.com",
    "google": "https://www.google.com",
    "чатгпт": "https://chatgpt.com",
    "chatgpt": "https://chatgpt.com",
}
# Совместимость со старым именем, использовавшимся в commands.py.
SITE_URLS = KNOWN_SITES
FIREFOX_EXE_NAMES = {"firefox.exe", "firefox"}
# Нормализация названий сайтов для закрытия вкладок: ютуба -> youtube и т.п.
SITE_CLOSE_ALIASES = {
    "ютуб": "youtube", "ютуба": "youtube", "ютюб": "youtube", "youtube": "youtube",
    "стим": "steam", "стима": "steam", "steam": "steam",
    "гитхаб": "github", "гитхаба": "github", "github": "github",
    "джимини": "gemini", "гемини": "gemini", "gemini": "gemini",
    "дискорд": "discord", "дискорда": "discord", "discord": "discord",
    "телеграм": "telegram", "телеграмма": "telegram", "telegram": "telegram",
    "гугл": "google", "гугла": "google", "google": "google",
    "чатгпт": "chatgpt", "чатгпта": "chatgpt", "chatgpt": "chatgpt",
}
# Ключевые слова поиска вкладки по домену/названию для известных сайтов.
SITE_TAB_KEYWORDS = {
    "youtube": ["youtube"],
    "github": ["github"],
    "gemini": ["gemini"],
    "discord": ["discord"],
    "steam": ["steam", "steampowered"],
    "telegram": ["telegram"],
    "google": ["google"],
    "chatgpt": ["chatgpt"],
    "wikipedia": ["wikipedia", "википедия"],
}


def _norm_text(text: str) -> str:
    return " ".join(str(text or "").lower().strip().split())


def get_known_site_url(name: str):
    """URL известного сайта по нормализованному названию или None."""
    key = _norm_text(name)
    if key in KNOWN_SITES:
        return KNOWN_SITES[key]
    if key in SITE_SYNONYMS:
        for alias in SITE_SYNONYMS[key]:
            if alias in KNOWN_SITES:
                return KNOWN_SITES[alias]
    for ru, aliases in SITE_SYNONYMS.items():
        if key in aliases and ru in KNOWN_SITES:
            return KNOWN_SITES[ru]
    return None


def _normalize_close_query(query: str) -> str:
    """
    Нормализует запрос закрытия вкладки к английскому имени сайта:
    ютуба -> youtube, стима -> steam, гитхаба -> github, джимини -> gemini.
    Для неизвестных запросов возвращает исходный (очищенный) текст.
    """
    cleaned = _norm_text(query)
    if cleaned in SITE_CLOSE_ALIASES:
        return SITE_CLOSE_ALIASES[cleaned]
    # Домен вида github.com -> github
    if "." in cleaned and " " not in cleaned:
        host = cleaned.split("/")[0]
        for suffix in (".com", ".ru", ".org", ".net", ".io", ".app", ".dev", ".co"):
            if host.endswith(suffix):
                return host[: -len(suffix)].removeprefix("www.") or cleaned
        return host.removeprefix("www.") or cleaned
    # Известный синоним через KNOWN_SITES
    url = get_known_site_url(cleaned)
    if url:
        import re as _re

        host = _re.sub(r"https?://(www\.)?", "", url).split("/")[0]
        return host.split(".")[0] or cleaned
    return cleaned


def _tab_matches_site(title: str, canonical: str) -> bool:
    """Совпадение вкладки не-YouTube с сайтом по названию или домену."""
    text = _norm_text(title)
    if not text:
        return False
    keywords = SITE_TAB_KEYWORDS.get(canonical, [canonical] if canonical else [])
    # Русские синонимы для канонического имени
    for ru, aliases in SITE_SYNONYMS.items():
        if canonical in aliases and ru:
            keywords = [*keywords, ru]
    return any(kw and kw in text for kw in keywords)


def _query_variants(query: str):
    cleaned = _norm_text(query)
    variants = {cleaned}
    variants.update(SITE_SYNONYMS.get(cleaned, []))
    for ru, aliases in SITE_SYNONYMS.items():
        if cleaned in aliases:
            variants.add(ru)
            variants.update(aliases)
    try:
        variants.update(app_launcher.translit_variants(cleaned))
    except Exception:
        pass
    return {v for v in variants if v}


def _match_title(title: str, query: str) -> bool:
    title_low = _norm_text(title)
    if not title_low:
        return False
    for variant in _query_variants(query):
        if variant and (variant in title_low or title_low in variant):
            return True
    return False


_YOUTUBE_HOME_NAMES = {"youtube", "ютуб", "ютюб", "ютьюб"}


def _clean_tab_title(title: str) -> str:
    """Очищает заголовок вкладки/окна: убирает суффикс Firefox и счётчик уведомлений."""
    import re as _re

    text = str(title or "").strip()
    # Суффикс окна Firefox: «... - Mozilla Firefox» / «... — Mozilla Firefox»
    text = _re.sub(r"\s*[-—–]\s*mozilla\s+firefox\s*$", "", text, flags=_re.I)
    text = _re.sub(r"\s*mozilla\s+firefox\s*$", "", text, flags=_re.I)
    # Префикс уведомлений вида «(1) YouTube»
    text = _re.sub(r"^\(\d+\)\s*", "", text)
    return " ".join(text.lower().split())


def _is_youtube_home_title(title: str) -> bool:
    """Строго главная страница YouTube (имя после очистки == youtube), не видео."""
    return _clean_tab_title(title) in _YOUTUBE_HOME_NAMES


def _is_youtube_home_query(query: str) -> bool:
    return _norm_text(query) in _YOUTUBE_HOME_NAMES


def _get_firefox_hwnds():
    """HWND открытых окон Firefox через psutil + заголовки окон."""
    hwnds = []
    try:
        import psutil
        import win32gui

        firefox_pids = set()
        for proc in psutil.process_iter(["pid", "name", "exe"]):
            try:
                pname = (proc.info.get("name") or "").lower()
                pexe = (proc.info.get("exe") or "").lower()
                if pname in FIREFOX_EXE_NAMES or pexe.endswith(r"\firefox.exe"):
                    firefox_pids.add(proc.info.get("pid"))
            except Exception:
                continue

        def enum_handler(hwnd, _):
            try:
                if not win32gui.IsWindowVisible(hwnd):
                    return
                _tid, wpid = win32gui.GetWindowThreadProcessId(hwnd)
                title = win32gui.GetWindowText(hwnd) or ""
                if wpid in firefox_pids or "firefox" in title.lower() \
                        or "mozilla" in title.lower():
                    if hwnd not in hwnds:
                        hwnds.append(hwnd)
            except Exception:
                return

        win32gui.EnumWindows(enum_handler, None)
    except Exception:
        pass
    return hwnds


FIREFOX_CLASS = "MozillaWindowClass"
WALK_MAX_DEPTH = 15
_last_tab_count = None


def _activate_hwnd(hwnd):
    """Активирует окно Firefox: SW_RESTORE + SetForegroundWindow (с AttachThreadInput)."""
    if not hwnd:
        return
    try:
        import ctypes
        import win32con
        import win32gui

        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        foreground = win32gui.GetForegroundWindow()
        if foreground == hwnd:
            return
        fg_tid = win32gui.GetWindowThreadProcessId(foreground, None) \
            if foreground else 0
        own_tid = ctypes.windll.kernel32.GetCurrentThreadId()
        attached = False
        try:
            if fg_tid and fg_tid != own_tid:
                attached = bool(ctypes.windll.user32.AttachThreadInput(
                    own_tid, fg_tid, True))
            win32gui.SetForegroundWindow(hwnd)
            if auto is not None:
                try:
                    auto.SetForegroundWindow(hwnd)
                except Exception:
                    pass
            try:
                win32gui.BringWindowToTop(hwnd)
            except Exception:
                pass
        finally:
            if attached:
                ctypes.windll.user32.AttachThreadInput(own_tid, fg_tid, False)
    except Exception:
        if auto is not None:
            try:
                auto.SwitchToThisWindow(hwnd, True)
            except Exception:
                pass


def _activate_window_control(win):
    hwnd = 0
    try:
        hwnd = win.NativeWindowHandle
    except Exception:
        hwnd = 0
    if hwnd:
        _activate_hwnd(hwnd)
    if auto is not None:
        try:
            win.SetFocus()
        except Exception:
            pass
        if hwnd:
            try:
                auto.SwitchToThisWindow(hwnd, True)
            except Exception:
                pass


def _collect_tab_controls(window_control):
    """
    Собирает вкладки окна Firefox через WalkControl (глубина до 15):
    TabItemControl, а также элементы внутри TabControl/ToolBarControl с именем вкладки.
    """
    tabs = []
    seen = set()
    in_tab_area = False

    def add_tab(control):
        try:
            key = control.RuntimeId
        except Exception:
            key = id(control)
        if key not in seen:
            seen.add(key)
            tabs.append(control)

    try:
        walker = auto.WalkControl(window_control, includeTop=True,
                                  maxDepth=WALK_MAX_DEPTH) if auto else []
    except Exception:
        walker = []
    for control, depth in walker:
        try:
            ctype = getattr(control, "ControlTypeName", "") or ""
            cname = getattr(control, "Name", "") or ""
        except Exception:
            continue
        if ctype == "TabItemControl":
            add_tab(control)
        elif ctype in ("TabControl", "ToolBarControl"):
            in_tab_area = True
        elif in_tab_area and ctype in ("ButtonControl", "CustomControl", "ListItemControl") \
                and cname.strip():
            # Кнопка вкладки внутри панели вкладок Firefox
            add_tab(control)
    return tabs


def _select_tab(tab):
    """Выбирает вкладку через SelectionItemPattern, иначе кликом."""
    try:
        pattern = tab.GetSelectionItemPattern()
        if pattern is not None:
            pattern.Select()
            return True
    except Exception:
        pass
    try:
        tab.Click()
        return True
    except Exception:
        pass
    try:
        tab.SetFocus()
        return True
    except Exception:
        return False


def _window_controls():
    """
    Все открытые окна верхнего уровня Firefox (ClassName == MozillaWindowClass).
    Сначала — по HWND процесса firefox.exe, затем добираем окна по классу через UIA.
    """
    controls = []
    seen_hwnds = set()

    def add_control(control):
        if control is None:
            return
        try:
            hwnd = control.NativeWindowHandle
        except Exception:
            hwnd = 0
        if hwnd and hwnd in seen_hwnds:
            return
        if hwnd:
            seen_hwnds.add(hwnd)
        controls.append(control)

    for hwnd in _get_firefox_hwnds():
        try:
            add_control(auto.ControlFromHandle(hwnd))
        except Exception:
            continue

    if auto is not None:
        # Дополнительно: все окна верхнего уровня с классом MozillaWindowClass
        try:
            root = auto.GetRootControl()
            for child in root.GetChildren() or []:
                try:
                    if getattr(child, "ClassName", "") == FIREFOX_CLASS:
                        add_control(child)
                except Exception:
                    continue
        except Exception:
            pass
        if not controls:
            try:
                win = auto.WindowControl(ClassName=FIREFOX_CLASS, searchDepth=1)
                if win.Exists(maxSearchSeconds=1):
                    add_control(win)
            except Exception:
                pass
    return controls


def find_and_switch_tab(query: str) -> bool:
    """
    Находит вкладку в любом окне Firefox и переключается на неё.
    Сначала проверяет заголовок окна (активная вкладка), затем все TabItemControl.
    """
    global _last_tab_count
    _last_tab_count = 0
    if auto is None or not str(query or "").strip():
        return False
    windows = _window_controls()
    _last_tab_count = 0
    for win in windows:
        if win is None:
            continue
        # 1) Нужная вкладка уже активна в этом окне — заголовок окна совпадает
        try:
            win_name = win.Name or ""
        except Exception:
            win_name = ""
        if win_name and _match_title(win_name, query):
            _activate_window_control(win)
            return True
        # 2) Ищем вкладку по дереву элементов окна
        _activate_hwnd(getattr(win, "NativeWindowHandle", 0))
        time.sleep(0.15)
        tabs = _collect_tab_controls(win)
        _last_tab_count += len(tabs)
        for tab in tabs:
            try:
                title = tab.Name or ""
            except Exception:
                continue
            if _match_title(title, query):
                _activate_window_control(win)
                if _select_tab(tab):
                    return True
    return False



def _firefox_exe():
    for path in getattr(app_launcher, "FIREFOX_PATHS", ()): 
        if path and os.path.isfile(path):
            return path
    try:
        _name, path = app_launcher.find_app("firefox")
    except Exception:
        path = None
    if path and os.path.isfile(path) and path.lower().endswith(".exe"):
        return path
    return None


def _open_firefox_url(url: str):
    exe = _firefox_exe()
    if exe:
        subprocess.Popen([exe, url])
    else:
        subprocess.Popen(["firefox", url])


def find_youtube_home_tab() -> bool:
    """Ищет строго главную страницу YouTube во всех окнах Firefox и переключается на неё."""
    global _last_tab_count
    _last_tab_count = 0
    if auto is None:
        return False
    for win in _window_controls():
        if win is None:
            continue
        try:
            win_name = win.Name or ""
        except Exception:
            win_name = ""
        if _is_youtube_home_title(win_name):
            _activate_window_control(win)
            return True
        _activate_hwnd(getattr(win, "NativeWindowHandle", 0))
        time.sleep(0.15)
        tabs = _collect_tab_controls(win)
        _last_tab_count += len(tabs)
        for tab in tabs:
            try:
                title = tab.Name or ""
            except Exception:
                continue
            if _is_youtube_home_title(title):
                _activate_window_control(win)
                if _select_tab(tab):
                    return True
    return False


def _press_close_tab_hotkey():
    """Ctrl+W в активном окне Firefox — закрывает только текущую вкладку."""
    try:
        import pyautogui

        pyautogui.hotkey("ctrl", "w")
        return True
    except Exception:
        pass
    try:
        import ctypes

        user32 = ctypes.windll.user32
        user32.keybd_event(0x11, 0, 0, 0)  # VK_CONTROL down
        user32.keybd_event(0x57, 0, 0, 0)  # VK_W down
        user32.keybd_event(0x57, 0, 2, 0)  # VK_W up
        user32.keybd_event(0x11, 0, 2, 0)  # VK_CONTROL up
        return True
    except Exception:
        return False


def close_tab_by_query(query: str) -> str:
    """
    Закрывает отдельную вкладку Firefox по названию сайта/видео, не закрывая браузер.
    Для главной страницы YouTube ищет вкладку со строго очищенным названием youtube.
    """
    raw_label = str(query or "").strip()
    if not raw_label:
        return 'Не нашёл открытую вкладку "" в Firefox'
    canonical = _normalize_close_query(raw_label)
    is_youtube_home = canonical == "youtube"
    is_video_query = canonical not in SITE_TAB_KEYWORDS and canonical != "youtube" \
        and not ("." in _norm_text(raw_label))
    found_title = None
    found_window = None
    found_tab = None
    if auto is not None:
        for win in _window_controls():
            if win is None:
                continue
            try:
                win_name = win.Name or ""
            except Exception:
                win_name = ""
            if is_youtube_home:
                if _is_youtube_home_title(win_name):
                    found_title, found_window = win_name, win
                    break
            elif is_video_query:
                if "youtube" in _norm_text(win_name) and _match_title(win_name, raw_label):
                    found_title, found_window = win_name, win
                    break
            else:
                if _tab_matches_site(win_name, canonical):
                    found_title, found_window = win_name, win
                    break
            _activate_hwnd(getattr(win, "NativeWindowHandle", 0))
            time.sleep(0.15)
            for tab in _collect_tab_controls(win):
                try:
                    title = tab.Name or ""
                except Exception:
                    continue
                if is_youtube_home:
                    matched = _is_youtube_home_title(title)
                elif is_video_query:
                    matched = ("youtube" in _norm_text(title)
                               and _match_title(title, raw_label))
                else:
                    matched = _tab_matches_site(title, canonical)
                if matched:
                    found_title, found_window, found_tab = title, win, tab
                    break
            if found_window is not None:
                break
    if found_window is None:
        if is_youtube_home:
            return 'Не нашёл главную вкладку YouTube в Firefox (вкладки с видео не трогаю)'
        return f'Не нашёл открытую вкладку "{raw_label}" в Firefox'
    _activate_window_control(found_window)
    if found_tab is not None:
        _select_tab(found_tab)
    time.sleep(0.12)
    _press_close_tab_hotkey()
    time.sleep(0.12)
    label = _clean_tab_title(found_title) or raw_label
    return f"Закрыл вкладку {label} в Firefox"


def open_or_switch_url(query: str, url: str) -> str:
    """Переключается на открытую вкладку либо открывает URL в Firefox."""
    label = str(query or url).strip()
    windows_found = False
    try:
        windows_found = bool(_window_controls())
    except Exception:
        windows_found = False
    try:
        if _is_youtube_home_query(query):
            # «открой ютуб» — только главная страница, не вкладки с видео
            if find_youtube_home_tab():
                return "Переключил на главную страницу YouTube"
        elif find_and_switch_tab(query):
            return f"Переключил на вкладку {label}"
    except Exception:
        pass
    _open_firefox_url(url)
    if windows_found and _last_tab_count == 0:
        return f"Открываю {label} в новой вкладке (Firefox не отдал список вкладок)"
    return f"Открыл {label} в Firefox"


def _youtube_search_url(video_query: str) -> str:
    return "https://www.youtube.com/results?search_query=" + quote_plus(video_query)


def search_or_switch_youtube(video_query: str) -> str:
    """Ищет открытый ролик YouTube во вкладках Firefox либо открывает поиск."""
    return search_and_open_youtube_video(video_query)


def _find_open_youtube_tab(query: str):
    """Ищет открытую вкладку YouTube с нужным видео; переключается на неё."""
    if auto is None:
        return None
    for win in _window_controls():
        if win is None:
            continue
        try:
            win_name = win.Name or ""
        except Exception:
            win_name = ""
        if win_name and ("youtube" in _norm_text(win_name) or "ютуб" in _norm_text(win_name)) \
                and _match_title(win_name, query):
            _activate_window_control(win)
            return win_name
        _activate_hwnd(getattr(win, "NativeWindowHandle", 0))
        time.sleep(0.15)
        for tab in _collect_tab_controls(win):
            try:
                title = tab.Name or ""
            except Exception:
                continue
            title_low = _norm_text(title)
            if ("youtube" in title_low or "ютуб" in title_low) \
                    and _match_title(title, query) and _select_tab(tab):
                return title
    return None


def _collect_controls(root, control_type=None, max_depth=40, limit=4000):
    """Итеративно собирает потомков окна Firefox (без глубокой рекурсии)."""
    found = []
    stack = [(root, 0)]
    seen = set()
    while stack and len(found) < limit:
        control, depth = stack.pop()
        if control is None or depth > max_depth:
            continue
        try:
            key = control.RuntimeId
        except Exception:
            key = id(control)
        if key in seen:
            continue
        seen.add(key)
        try:
            ctype = getattr(control, "ControlTypeName", "") or ""
        except Exception:
            ctype = ""
        if control_type is None or ctype == control_type:
            found.append(control)
        try:
            children = control.GetChildren() or []
        except Exception:
            children = []
        for child in reversed(children):
            stack.append((child, depth + 1))
    return found


def _try_open_first_youtube_result(query: str) -> bool:
    """Пытается кликнуть первый результат на открытой странице поиска YouTube."""
    if auto is None:
        return False
    time.sleep(1.2)
    for win in _window_controls():
        if win is None:
            continue
        try:
            _activate_hwnd(win.NativeWindowHandle)
        except Exception:
            pass
        time.sleep(0.3)
        # Сначала ищем ссылки с названием видео, затем любую ссылку результата
        links = _collect_controls(win, control_type="HyperlinkControl")
        candidates = []
        for link in links:
            try:
                name = link.Name or ""
            except Exception:
                continue
            if not name.strip():
                continue
            candidates.append(link)
            if _match_title(name, query):
                break
        for link in candidates:
            try:
                # Предпочитаем ссылку, похожую на заголовок видео
                link.Click()
                return True
            except Exception:
                continue
    return False


def search_and_open_youtube_video(query: str) -> str:
    """
    1) Если нужное видео уже открыто во вкладке Firefox — переключаемся.
    2) Иначе открываем поиск YouTube в Firefox и пробуем кликнуть
       первый результат через UI Automation.
    """
    query = str(query or "").strip()
    if not query:
        return "Не указано название видео для поиска"

    try:
        if _find_open_youtube_tab(query):
            return f"Переключил на видео {query}"
    except Exception:
        pass

    url = _youtube_search_url(query)
    _open_firefox_url(url)
    time.sleep(0.8)
    try:
        if _try_open_first_youtube_result(query):
            return f"Открыл видео {query} в Firefox"
    except Exception:
        pass
    return f"Открыл поиск YouTube по запросу «{query}» в Firefox. Не удалось автоматически открыть первое видео — выберите его вручную."

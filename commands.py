from collections import deque

import difflib

import os

import re

import time

import actions

import app_launcher

import browser_control

class CommandHistory:

    def __init__(self, maxlen=15):

        self.history = deque(maxlen=maxlen)

    def add(self, command, response):

        self.history.append((command, response))

    def get_last(self):

        if self.history:

            return self.history[-1]

        return None

    def __str__(self):

        if not self.history:

            return "История пуста"

        lines = ["Последние команды:"]

        for cmd, resp in self.history:

            lines.append(f"  {cmd} -> {resp}")

        return "\n".join(lines)

history = CommandHistory()

_LAUNCH_VERBS = ("открой", "запусти", "включи", "открыть", "запустить", "включить",

                 "opening", "open", "start", "run", "launch")

_CLOSE_VERB_TYPOS = {"щакрой": "закрой", "закрйо": "закрой", "закпрой": "закрой", "закррой": "закрой"}
_CLOSE_FUZZY_CUTOFF = 0.68
_FIREFOX_CLOSE_TARGETS = {"фаерфокс", "файрфокс", "firefox", "мозилла", "mozilla", "браузер", "браузера", "firefox.exe"}
_CLOSE_VERBS = ("закрой", "закрыть", "закройте", "close", "quit", "exit")

# Нормализуемые опечатки: первое слово после глагола открытия.

_OPEN_SERVICE_WORDS = ("видео", "ролик", "сайт")

_DOMAINE_SUFFIXES = (".com", ".ru", ".org", ".net", ".io", ".app", ".dev", ".co",

                     ".me", ".tv", ".info", ".biz")

_DOMAIN_RE = re.compile(r"^(?:https?://)?(?:www\.)?[a-zа-яё0-9-]+(?:\.[a-zа-яё0-9-]+)+(?:/\S*)?$")

# Чисто веб-сервисы без приоритетного десктопного приложения.

_WEB_ONLY_SITES = {"ютуб", "youtube", "гитхаб", "github", "джимини", "гемини", "gemini",

                   "гугл", "google", "чатгпт", "chatgpt"}

# Русские окончания после «сайт ...» -> базовое название.

_SITE_NAME_BASE_FORMS = {

    "дискорда": "дискорд", "стима": "стим", "гитхаба": "гитхаб", "ютуба": "ютуб",

    "телеграмма": "телеграм", "гугла": "гугл", "джимини": "джимини",

    "чатгпта": "чатгпт", "википедии": "википедия",

}

# Цели, при которых «закрой X» НЕ значит закрыть приложение X

_GENERIC_CLOSE = (

    "окно", "окна", "активное окно", "активное",

    "вкладку", "вкладки", "вкладка",

    "все", "всё", "все окна", "всё окна", "вкладку браузера",

)

# Команды редактирования/системы — не запускать как приложения по голому слову

_RESERVED = {

    "копировать", "вырезать", "вставить", "выделить всё", "выделить все",

    "отменить", "повторить", "сохранить", "найти", "новая вкладка",

    "новая", "история", "что было", "последние", "повтори",

    "громче", "тише", "без звука", "мут", "пауза", "плей",

    "выход", "стоп", "выйти", "рабочий стол",

}

SITE_URLS = dict(browser_control.KNOWN_SITES)

SITE_URLS.update({

    "википедия": "https://www.wikipedia.org",

    "wikipedia": "https://www.wikipedia.org",

})

_SITE_ALIASES = dict(SITE_URLS)

_SITE_ALIASES.update(browser_control.SITE_SYNONYMS)

def _close_word(word: str, candidates, cutoff: float = 0.72):

    """Ближайшее каноническое слово при опечатке (порог 0.72) или None."""

    word = str(word or "").strip().lower()

    if not word or len(word) < 3:

        return None

    matches = difflib.get_close_matches(word, list(candidates), n=1, cutoff=_CLOSE_FUZZY_CUTOFF if "close" in candidates or "zakroy" in candidates else cutoff)

    return matches[0] if matches else None

def _normalize_command_words(text: str) -> str:

    """

    Нормализует командные слова с опечатками:

    1-е слово — глагол открытия/закрытия; 2-е после глагола открытия —

    видео/ролик/сайт. Возвращает исправленную команду.

    """

    cleaned = " ".join(str(text or "").strip().lower().split())

    if not cleaned:

        return cleaned

    words = cleaned.split()
    if words[0] in _CLOSE_VERB_TYPOS:
        words[0] = _CLOSE_VERB_TYPOS[words[0]]
    if words[0] in _LAUNCH_VERBS:
        action = "launch"
    elif words[0] in _CLOSE_VERBS:
        action = "close"
    else:
        match = _close_word(words[0], _LAUNCH_VERBS)
        close_match = _close_word(words[0], _CLOSE_VERBS, cutoff=_CLOSE_FUZZY_CUTOFF)
        if close_match:
            match = close_match
            action = "close"
        elif match:
            action = "launch"
        else:
            action = None
        if match:
            words[0] = match
    if action == "close" and len(words) > 1 and words[1] not in _OPEN_SERVICE_WORDS:
        match = _close_word(words[1], _OPEN_SERVICE_WORDS, cutoff=_CLOSE_FUZZY_CUTOFF)
        if match:
            words[1] = match
    if action == "launch" and len(words) > 1 and words[1] not in _OPEN_SERVICE_WORDS:
        match = _close_word(words[1], _OPEN_SERVICE_WORDS)

        if match:

            words[1] = match

    return " ".join(words)

def _base_site_name(name: str) -> str:

    """дискорда -> дискорд, стима -> стим, ютуба -> ютуб (после «сайт ...»)."""

    cleaned = " ".join(str(name or "").strip().lower().split())

    return _SITE_NAME_BASE_FORMS.get(cleaned, cleaned)

def _is_domain_like(value: str) -> bool:

    cleaned = str(value or "").strip().lower()

    if not cleaned or " " in cleaned:

        return False

    if _DOMAIN_RE.match(cleaned):

        return True

    return cleaned.endswith(_DOMAINE_SUFFIXES) and "." in cleaned[:-1]

def _site_url_for(target: str):

    target = _base_site_name(target)

    if target in SITE_URLS:

        return SITE_URLS[target]

    url = None

    try:

        url = browser_control.get_known_site_url(target)

    except Exception:

        url = None

    if url:

        return url

    aliases = _SITE_ALIASES.get(target, [])

    for alias in aliases:

        if alias in SITE_URLS:

            return SITE_URLS[alias]

    for name, url in SITE_URLS.items():

        if target in browser_control.SITE_SYNONYMS.get(name, []):

            return url

    return None

def _domain_url_for(target: str):

    """URL для домена вида github.com (https:// добавляется при отсутствии)."""

    cleaned = str(target or "").strip().lower()

    if not _is_domain_like(cleaned):

        return None

    return cleaned if cleaned.startswith(("http://", "https://")) else "https://" + cleaned

def _split_site_command(rest: str):

    """«сайт дискорда» -> (True, «дискорд»); иначе (False, исходный rest)."""

    cleaned = " ".join(str(rest or "").strip().lower().split())

    if cleaned == "сайт":

        return True, ""

    if cleaned.startswith("сайт "):

        return True, _base_site_name(cleaned[len("сайт "):].strip())

    return False, cleaned

def _extract_video_query(text: str):

    """Название после «открой/включи/найди видео (ролик)», «найди в браузере» и т.п."""

    normalized = _normalize_command_words(text)

    patterns = (

        r"^(?:найди|поищи|поиск)\s+(?:видео|ролик)\s+(.+)$",

        r"^(?:открой|открыть|включи|играй|поставь|запусти)\s+(?:видео|ролик)\s+(.+)$",

        r"^(?:найди|поищи|поиск)\s+в\s+браузере\s+(.+)$",

        r"^(?:найди|поищи|поиск|открой|включи)\s+(?:на\s+)?ютуб(?:е)?\s+(.+)$",

        r"^(?:найди|поищи|поиск|открой|включи)\s+(?:на\s+)?youtube\s+(.+)$",

        r"^(?:найди|поищи|поиск)\s+(.+)$",

    )

    for pattern in patterns:

        match = re.match(pattern, normalized)

        if match:

            query = match.group(1).strip(" .:!?")

            if query and query not in ("?????", "?????", "? ????????"):

                return query

    for pattern in patterns:

        match = re.match(pattern, text)

        if match:

            query = match.group(1).strip(" .:!?")

            if query and query not in ("видео", "ролик", "в браузере"):

                return query

    return None

def _record(text, resp):

    history.add(text, resp)

    return resp

def _strip_verb(text, verbs):

    for v in verbs:

        if text == v:

            return ""

        if text.startswith(v + " "):

            return text[len(v):].strip()

    return None

def _is_known_app(text) -> bool:

    text = text.strip().lower()

    if not text or text in _RESERVED:

        return False

    if len(text) < 3:

        return False

    try:

        if text in app_launcher.known_app_names():

            return True

    except Exception:

        pass

    # Проверка фактического наличия совпадения в индексе (без запуска)

    try:

        _name, path = app_launcher.find_app(text)

        return bool(path)

    except Exception:

        return False

def _close_target_variants(target: str):

    """Синонимы и заголовки окна для цели: блокнот -> notepad, стим -> steam."""

    target = target.strip().lower()

    variants = {target}

    synonyms = getattr(app_launcher, "SYNONYMS", {})

    variants.update(synonyms.get(target, []))

    for ru, aliases in synonyms.items():

        if target in aliases:

            variants.add(ru)

            variants.update(aliases)

    for ru, (_exe, titles) in getattr(app_launcher, "SYSTEM_APPS", {}).items():

        if target == ru or target in titles:

            variants.add(ru)

            variants.update(titles)

    return {v.strip().lower() for v in variants if v and v.strip()}

def _close_app_by_name(target: str) -> str:

    """

    Закрывает конкретное приложение:

    1) открытые окна через win32gui.EnumWindows + WM_CLOSE;

    2) если окон нет — процессы через psutil (кроме помощника и explorer.exe).

    """

    target = target.strip().lower()
    allow_firefox_close = target in _FIREFOX_CLOSE_TARGETS
    variants = _close_target_variants(target)
    if not allow_firefox_close:
        variants = {v for v in variants if v not in _FIREFOX_CLOSE_TARGETS
                    and "firefox" not in v and "mozilla" not in v}

    exe_names = {v.replace(" ", "") + ".exe" for v in variants}

    exe_names.update({v for v in variants if v.endswith(".exe")})

    try:

        _name, path = app_launcher.find_app(target)

        if path and path.lower().endswith(".exe"):

            exe_names.add(os.path.basename(path).lower())

    except Exception:

        pass

    closed_windows = 0

    target_hwnds = []

    try:

        import win32gui

        import win32con

        def enum_handler(hwnd, _):

            nonlocal closed_windows

            try:

                if not win32gui.IsWindowVisible(hwnd):

                    return

                title = (win32gui.GetWindowText(hwnd) or "").strip().lower()

                if not allow_firefox_close:
                    try:
                        if win32gui.GetClassName(hwnd) == "MozillaWindowClass":
                            return
                    except Exception:
                        pass
                    if "mozilla firefox" in title:
                        return
                if title and any(v in title for v in variants):

                    win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)

                    closed_windows += 1

                    target_hwnds.append(hwnd)

            except Exception:

                pass

        win32gui.EnumWindows(enum_handler, None)

    except Exception:

        pass

    # Если WM_CLOSE не закрыл окно — завершаем именно его процесс через psutil

    if target_hwnds:

        time.sleep(0.4)

        try:

            import psutil

            import win32gui as _wg

            for hwnd in target_hwnds:

                try:

                    if _wg.IsWindow(hwnd):

                        _tid, wpid = _wg.GetWindowThreadProcessId(hwnd)

                        if wpid and wpid != os.getpid():

                            p = psutil.Process(wpid)

                            if (p.name() or "").lower() != "explorer.exe":

                                p.terminate()

                except Exception:

                    continue

        except Exception:

            pass

        return f"Закрыл {target}"

    # Окна не найдены/не закрылись — пробуем процессы psutil

    try:

        import psutil

        for proc in psutil.process_iter(["pid", "name"]):

            try:

                if proc.info.get("pid") == os.getpid():

                    continue

                pname = (proc.info.get("name") or "").lower()

                if pname == "explorer.exe":

                    continue

                if not allow_firefox_close and pname in ("firefox.exe", "firefox"):

                    continue

                if pname in exe_names:

                    proc.terminate()

                    try:

                        proc.wait(timeout=2)

                    except Exception:

                        pass

                    time.sleep(0.05)

                    return f"Закрыл {target}"

            except Exception:

                continue

    except Exception:

        pass

    return f'Не нашёл открытых окон или процессов приложения "{target}" для закрытия'

def _is_firefox_close_target(rest: str) -> bool:
    return str(rest or "").strip().lower() in _FIREFOX_CLOSE_TARGETS


def _do_close_app(text, rest):

    rest = rest.strip()
    explicit_site, _base = _split_site_command(rest)
    if explicit_site:
        return _record(text, browser_control.close_tab_by_query(_base))
    base_target = _base_site_name(rest)
    if base_target in _WEB_ONLY_SITES or _is_domain_like(rest):
        return _record(text, browser_control.close_tab_by_query(rest))

    # Общие цели сюда не должны попадать: их обрабатывают проверки ниже,

    # но оставляем страховку на случай прямого вызова.

    if rest in _GENERIC_CLOSE or any(rest.startswith(g + " ") for g in _GENERIC_CLOSE):

        if "вкладк" in rest:

            return _record(text, actions.close_tab())

        return _record(text, actions.close_active_window())

    return _record(text, _close_app_by_name(rest))

def process_command(text: str) -> str:

    text = text.strip().lower()

    text = _normalize_command_words(text)

    if not text:

        return "Пустая команда"

    # Завершение программы

    if text in ("выход", "стоп", "выйти"):

        return "__EXIT__"

    # История

    if text in ("история", "что было", "последние"):

        return str(history)

    if text == "повтори":

        last = history.get_last()

        if last:

            cmd, _resp = last

            resp = process_command(cmd)

            return f"Повтор: {cmd}" if resp != "__EXIT__" else resp

        return "Нет предыдущих команд для повтора"

    # Видео на YouTube: «открой/открйо/включи/найди видео X», «открой ролик X» и т.п.

    # ДО запуска приложений и ДО общих проверок

    video_query = _extract_video_query(text)

    if video_query and any(w in text for w in ("видео", "ролик", "в браузере", "на ютуб", "ютуб", "youtube")):

        try:

            resp = browser_control.search_and_open_youtube_video(video_query)

        except Exception as e:

            resp = f"Не удалось найти видео: {e}"

        history.add(text, resp)

        return resp

    # Сайты без глагола, домен и «ютуб»: только веб (приложение не запускаем)

    launch_rest = _strip_verb(text, _LAUNCH_VERBS)

    site_target = launch_rest.strip() if launch_rest is not None else text

    if "ютуб" in text or "youtube" in text:

        is_site_cmd = launch_rest is not None and _split_site_command(site_target)[0]

        # «открой ютуб»/«сайт ютуба» — главная страница; видео обработано выше

        if site_target in _WEB_ONLY_SITES or is_site_cmd or _site_url_for(site_target) == SITE_URLS["ютуб"]:

            resp = browser_control.open_or_switch_url("youtube", SITE_URLS["ютуб"])

            history.add(text, resp)

            return resp

    if launch_rest is None:

        domain_url = _domain_url_for(site_target)

        if domain_url:

            resp = browser_control.open_or_switch_url(site_target, domain_url)

            history.add(text, resp)

            return resp

        site_url = _site_url_for(site_target)

        if site_url:

            resp = browser_control.open_or_switch_url(site_target, site_url)

            history.add(text, resp)

            return resp

    # Громкость

    if any(w in text for w in ("без звука", "мут", "заглушить")):

        return _record(text, actions.volume_mute())

    if any(w in text for w in ("громче", "звук выше", "увеличить звук")):

        return _record(text, actions.volume_up())

    if any(w in text for w in ("тише", "звук ниже", "уменьшить звук")):

        return _record(text, actions.volume_down())

    # Медиа

    if any(w in text for w in ("стоп видео", "воспроизведение", "пауза", "плей")):

        return _record(text, actions.media_play_pause())

    # Окна — сворачивание / рабочий стол / переключение / блокировка

    if any(w in text for w in ("сверни всё", "свернуть всё", "свернуть все",

                                "сверни все", "рабочий стол")):

        return _record(text, actions.minimize_all())

    if any(w in text for w in ("сменить окно", "переключить окно", "алт таб", "сменить ок")):

        return _record(text, actions.switch_window())

    if any(w in text for w in ("заблокируй экран", "блокировка экрана", "заблокировать")):

        return _record(text, actions.lock_screen())

    # --- Закрытие ---

    # 1) Сначала конкретная цель: «закрой блокнот/стим/проводник» (ДО общих проверок)

    close_rest = _strip_verb(text, _CLOSE_VERBS)

    if close_rest is not None and close_rest.strip():

        target = close_rest.strip()

        is_generic = target in _GENERIC_CLOSE or any(target.startswith(g + " ") for g in _GENERIC_CLOSE)

        if not is_generic:

            return _do_close_app(text, target)

    # 2) Вкладка: «закрой вкладку»

    if any(w in text for w in ("закрой вкладку", "закрыть вкладку", "закрыть вкладки")) or (close_rest is not None and "вкладк" in close_rest):

        return _record(text, actions.close_tab())

    # 3) Активное окно: «закрой окно», «закрой активное окно», просто «закрой»

    #    (сюда доходят только общие цели — конкретные обработаны выше)

    if text in _CLOSE_VERBS or close_rest is not None:

        return _record(text, actions.close_active_window())

    # Буфер / редактирование

    if any(w in text for w in ("копировать", "копия")):

        return _record(text, actions.copy_text())

    if any(w in text for w in ("вырезать", "вырез")):

        return _record(text, actions.cut_text())

    if any(w in text for w in ("вставить", "вставка")):

        return _record(text, actions.paste_text())

    if any(w in text for w in ("выделить всё", "выделить все")):

        return _record(text, actions.select_all())

    if any(w in text for w in ("отменить", "отмена")):

        return _record(text, actions.undo_action())

    if "повторить" in text or text == "повтор":

        return _record(text, actions.redo_action())

    if any(w in text for w in ("сохранить", "сохранение")):

        return _record(text, actions.save_action())

    if any(w in text for w in ("найти", "поиск")) and not video_query:

        return _record(text, actions.find_action())

    if any(w in text for w in ("новая вкладка", "новая")):

        return _record(text, actions.new_tab_or_item())

    # --- Запуск приложений / сайтов по глаголу открытия ---

    rest = _strip_verb(text, _LAUNCH_VERBS)

    if rest is not None:

        rest = rest.strip()

        if not rest:

            return _record(text, "Не указано название приложения")

        explicit_site, site_name = _split_site_command(rest)

        if explicit_site:

            # «открой сайт ...»: приложение НЕ запускаем, только Firefox

            if not site_name:

                return _record(text, "Не указано название сайта")

            domain_url = _domain_url_for(site_name)

            site_url = domain_url or _site_url_for(site_name)

            if not site_url:

                site_url = "https://" + site_name if _is_domain_like(site_name) else None

            if site_url:

                resp = browser_control.open_or_switch_url(site_name, site_url)

            else:

                resp = (f'Не знаю сайт "{site_name}" — укажите домен, '

                        "например: открой сайт example.com")

            history.add(text, resp)

            return resp

        target = _base_site_name(rest) if _is_domain_like(rest) is False else rest

        domain_url = _domain_url_for(rest)

        if domain_url:

            resp = browser_control.open_or_switch_url(rest, domain_url)

            history.add(text, resp)

            return resp

        if target in _WEB_ONLY_SITES:

            site_url = _site_url_for(target)

            if site_url:

                resp = browser_control.open_or_switch_url(target, site_url)

                history.add(text, resp)

                return resp

        if _is_known_app(target):

            resp = app_launcher.launch_app(target)

            history.add(text, resp)

            return resp

        site_url = _site_url_for(target)

        if site_url:

            resp = browser_control.open_or_switch_url(target, site_url)

        else:

            resp = app_launcher.launch_app(target)

        history.add(text, resp)

        return resp

    if any(text.startswith(v + " ") for v in

           ("открой", "запусти", "включи", "открыть", "запустить", "включить")):

        resp = app_launcher.launch_app(text)

        history.add(text, resp)

        return resp

    # Голый сайт: «джимини», «ютуб» — сначала вкладка Firefox, иначе URL

    bare_site_url = _site_url_for(text)

    if bare_site_url:

        try:

            resp = browser_control.open_or_switch_url(text, bare_site_url)

        except Exception:

            resp = app_launcher.launch_app(text)

        history.add(text, resp)

        return resp

    # Голое известное приложение: «стим», «проводник», «open steam»

    if _is_known_app(text):

        resp = app_launcher.launch_app(text)

        history.add(text, resp)

        return resp

    # Неизвестная команда

    resp = "Не понял команду, попробуй ещё раз"

    history.add(text, resp)

    return resp


import webbrowser
import pyautogui
import subprocess


def open_youtube() -> str:
    webbrowser.open("https://www.youtube.com")
    return "YouTube открыт в браузере"


def close_active_window() -> str:
    pyautogui.hotkey("alt", "f4")
    return "Активное окно закрыто"


def minimize_all() -> str:
    try:
        from win32com.client import Dispatch
        Dispatch("Shell.Application").MinimizeAll()
        return "Все окна свёрнуты"
    except Exception:
        import ctypes
        VK_LWIN = 0x5B
        VK_D = 0x44
        KEYEVENTF_KEYUP = 0x0002
        user32 = ctypes.windll.user32
        user32.keybd_event(VK_LWIN, 0, 0, 0)
        user32.keybd_event(VK_D, 0, 0, 0)
        user32.keybd_event(VK_D, 0, KEYEVENTF_KEYUP, 0)
        user32.keybd_event(VK_LWIN, 0, KEYEVENTF_KEYUP, 0)
        return "Все окна свёрнуты"


def volume_up() -> str:
    pyautogui.press("volumeup")
    return "Громкость увеличена"


def volume_down() -> str:
    pyautogui.press("volumedown")
    return "Громкость уменьшена"


def volume_mute() -> str:
    pyautogui.press("volumemute")
    return "Звук отключён/включён"


def media_play_pause() -> str:
    pyautogui.press("playpause")
    return "Воспроизведение на паузе/возобновлено"


def copy_text() -> str:
    pyautogui.hotkey("ctrl", "c")
    return "Текст скопирован"


def cut_text() -> str:
    pyautogui.hotkey("ctrl", "x")
    return "Текст вырезан"


def paste_text() -> str:
    pyautogui.hotkey("ctrl", "v")
    return "Текст вставлен"


def select_all() -> str:
    pyautogui.hotkey("ctrl", "a")
    return "Всё выделено"


def undo_action() -> str:
    pyautogui.hotkey("ctrl", "z")
    return "Действие отменено"


def redo_action() -> str:
    pyautogui.hotkey("ctrl", "y")
    return "Действие повторено"


def save_action() -> str:
    pyautogui.hotkey("ctrl", "s")
    return "Сохранено"


def find_action() -> str:
    pyautogui.hotkey("ctrl", "f")
    return "Поиск открыт"


def new_tab_or_item() -> str:
    pyautogui.hotkey("ctrl", "t")
    return "Новая вкладка открыта"


def close_tab() -> str:
    pyautogui.hotkey("ctrl", "w")
    return "Вкладка закрыта"


def switch_window() -> str:
    pyautogui.hotkey("alt", "tab")
    return "Окно переключено"


def lock_screen() -> str:
    subprocess.run(["rundll32.exe", "user32.dll,LockWorkStation"], shell=True)
    return "Экран заблокирован"
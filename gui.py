import tkinter as tk
from tkinter import messagebox, scrolledtext
import actions
import app_launcher
import commands


class JarvisGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Джарвис — Локальный помощник")
        self.root.geometry("640x520")
        self.root.minsize(560, 400)

        # Поле ввода и кнопка выполнения
        input_frame = tk.Frame(root)
        input_frame.pack(pady=10, padx=10, fill=tk.X)

        tk.Label(input_frame, text="Команда:").pack(side=tk.LEFT)
        self.entry = tk.Entry(input_frame, width=50)
        self.entry.pack(side=tk.LEFT, padx=5, fill=tk.X, expand=True)
        self.entry.bind("<Return>", lambda e: self.execute())

        btn_execute = tk.Button(input_frame, text="Выполнить", command=self.execute)
        btn_execute.pack(side=tk.LEFT, padx=5)

        # Кнопки быстрого доступа
        btn_frame = tk.Frame(root)
        btn_frame.pack(pady=5, padx=10, fill=tk.X)

        quick_buttons = [
            ("Громче", actions.volume_up),
            ("Тише", actions.volume_down),
            ("Пауза/Плей", actions.media_play_pause),
            ("Свернуть всё", actions.minimize_all),
            ("Копировать", actions.copy_text),
            ("Вставить", actions.paste_text),
            ("Закрыть окно", actions.close_active_window),
            ("Обновить программы", self.refresh_apps),
        ]

        for text, cmd in quick_buttons:
            btn = tk.Button(btn_frame, text=text, width=16,
                            command=lambda c=cmd: self.quick_action(c))
            btn.pack(side=tk.LEFT, padx=2, pady=2)

        btn_help = tk.Button(btn_frame, text="Справка / Команды", width=20,
                             command=self.show_help)
        btn_help.pack(side=tk.RIGHT, padx=2, pady=2)

        # Окно лога
        tk.Label(root, text="Лог:").pack(anchor=tk.W, padx=10)
        self.log = scrolledtext.ScrolledText(root, width=70, height=18,
                                              state=tk.DISABLED, wrap=tk.WORD)
        self.log.pack(padx=10, pady=5, fill=tk.BOTH, expand=True)

        self.log_message("Джарвис готов. Введите команду и нажмите Выполнить или Enter.")

    def log_message(self, msg: str):
        self.log.config(state=tk.NORMAL)
        self.log.insert(tk.END, msg + "\n")
        self.log.config(state=tk.DISABLED)
        self.log.see(tk.END)

    def execute(self):
        text = self.entry.get().strip()
        if not text:
            return

        self.log_message(f"> {text}")
        self.entry.delete(0, tk.END)

        try:
            response = commands.process_command(text)
            if response == "__EXIT__":
                self.log_message("До встречи!")
                self.root.after(1000, self.root.destroy)
                return
            self.log_message(response)
        except Exception as e:
            self.log_message(f"Ошибка: {e}")
            messagebox.showerror("Ошибка", str(e))

    def quick_action(self, func):
        try:
            result = func()
            self.log_message(result)
        except Exception as e:
            self.log_message(f"Ошибка: {e}")
            messagebox.showerror("Ошибка", str(e))

    def refresh_apps(self):
        app_launcher.refresh_shortcuts()
        self.log_message("Список программ обновлён")
        messagebox.showinfo("Обновление", "Список программ обновлён")

    def show_help(self):
        help_text = """Доступные команды:

Ютуб: открой ютуб
Браузер: открой джимини, найди видео [название], включи ролик [название]
Звук: громче, тише, без звука, мут
Медиа: пауза, плей, стоп видео
Окна: закрой окно, сверни всё, рабочий стол, сменить окно, заблокируй экран
Буфер: копировать, вырезать, вставить, выделить всё
Редактирование: отменить, повторить, сохранить, найти
Вкладки: новая вкладка, закрой вкладку
Программы: открой [имя], запусти [имя]
История: история, что было, повтори
Выход: выход, стоп"""
        messagebox.showinfo("Справка / Команды", help_text)


def main():
    root = tk.Tk()
    JarvisGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
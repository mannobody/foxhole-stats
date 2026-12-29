"""Desktop editor for the combined activity leaderboard."""

import asyncio
from concurrent.futures import Future
from copy import copy
from datetime import datetime
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from PIL import Image, ImageTk

from .domain.categories import Category
from .gui_review import ReviewCancelled, read_for_review, review_image
from .gui_style import ACCENT, BACKGROUND, MUTED, PREVIEW, SURFACE, TEXT, configure_styles
from .integrations.warapi import War
from .rendering.announcement import announcement
from .rendering.leaderboard import build_rankings
from .rendering.summary import load_background, render_summary

ABLE_SHARD = 1
IMAGES = [("Изображения", "*.png *.jpg *.jpeg *.webp"), ("Все файлы", "*")]


def war_number(text, expected=None):
    text = text.strip()
    if not text.isdecimal() or int(text) < 1:
        raise ValueError("Введите номер войны")
    number = int(text)
    if expected is not None and number != expected:
        raise ValueError(f"Данные собраны для войны №{expected}")
    return number


class Editor:
    def __init__(self, root, args=None):
        configure_styles(root)
        self.root = root
        self.args = args
        self.expected = None
        self.rankings = {category: [] for category in Category}
        self.count = 0
        self.background = load_background(None)
        self.has_custom_background = False
        self.war = tk.StringVar(root, str(args.war) if args and args.war else "")
        self.pending = None
        self.busy = False
        self.events = Queue()
        root.title("Foxhole Stats")
        root.geometry("1080x720")
        root.minsize(700, 460)
        header = ttk.Frame(root, padding=(24, 18, 24, 12))
        header.pack(fill="x")
        ttk.Label(header, text="Сводка войны", style="Title.TLabel").pack(side="left")
        self.save_button = ttk.Button(header, text="Сохранить PNG…", style="Primary.TButton",
                                      command=self.save)
        self.save_button.pack(side="right")
        self.copy_button = ttk.Button(header, text="Копировать для Discord",
                                      command=self.copy_discord)
        self.copy_button.pack(side="right", padx=10)

        toolbar = ttk.Frame(root, padding=(24, 0, 24, 14))
        toolbar.pack(fill="x")
        ttk.Label(toolbar, text="Война №", style="Muted.TLabel").pack(side="left", padx=(0, 8))
        self.entry = ttk.Entry(toolbar, textvariable=self.war, width=6)
        self.entry.pack(side="left")
        self.import_button = ttk.Menubutton(toolbar, text="Загрузить данные")
        menu = tk.Menu(self.import_button, tearoff=False, background=SURFACE, foreground=TEXT,
                       activebackground=ACCENT, activeforeground=PREVIEW, bd=0)
        menu.add_command(label="Из Discord…", command=lambda: self.start_import(False))
        menu.add_command(label="Из Google Таблиц…", command=lambda: self.start_import(True))
        menu.add_command(label="Из файлов…", command=self.choose_players)
        self.import_button.configure(menu=menu)
        self.import_button.pack(side="left", padx=12)
        ttk.Button(toolbar, text="Изменить фон…", command=self.choose_background).pack(side="right")

        footer = ttk.Frame(root, padding=(24, 10, 24, 14))
        footer.pack(side="bottom", fill="x")
        self.players = ttk.Label(footer, style="Muted.TLabel")
        self.players.pack(side="right", padx=(12, 0))
        self.status = ttk.Label(footer, style="Muted.TLabel", wraplength=540)
        self.status.pack(side="left", fill="x", expand=True)
        self.preview = tk.Label(root, bg=PREVIEW, fg=MUTED, bd=0, width=1, height=1,
                                font="TkDefaultFont", wraplength=420)
        self.preview.pack(fill="both", expand=True, padx=24)
        self.preview.bind("<Configure>", self.schedule)
        self.war.trace_add("write", self.schedule)
        self.refresh()
        if args:
            root.after_idle(lambda: self.start_import(args.from_sheets))

    def schedule(self, *_):
        if self.pending:
            self.root.after_cancel(self.pending)
        self.pending = self.root.after(100, self.refresh)
        self.copy_button.configure(state="disabled")
        self.save_button.configure(state="disabled")

    def refresh(self):
        self.pending = None
        try:
            number = war_number(self.war.get(), self.expected)
        except ValueError:
            number = "—"
        self.players.configure(text=f"Игроков: {self.count}")
        ready = self.count and number != "—" and not self.busy
        self.save_button.configure(state="normal" if ready else "disabled")
        self.copy_button.configure(state="normal" if ready else "disabled")
        if not self.count and not self.has_custom_background:
            self.preview.configure(image="", text="Загрузите данные, чтобы увидеть сводку")
            return
        self.image = render_summary(number, self.rankings, self.background)
        thumb = self.image.copy()
        thumb.thumbnail((max(16, self.preview.winfo_width()), max(9, self.preview.winfo_height())))
        self.photo = ImageTk.PhotoImage(thumb, master=self.root)
        self.preview.configure(image=self.photo, text="")

    def start_import(self, sheets):
        from .collect import parse_args

        try:
            number = war_number(self.war.get())
        except ValueError as exc:
            self.status.configure(text=str(exc))
            self.entry.focus_set()
            return
        args = copy(self.args) if self.args else parse_args(["--war", str(number), "--gui"])
        args.war = number
        args.shard = ABLE_SHARD
        args.from_sheets = sheets
        form = ImportDialog(self.root, args)
        if form.result is None:
            return
        token, args.sync_sheets, args.start, args.end = form.result
        self.busy = True
        self.entry.configure(state="disabled")
        self.import_button.configure(state="disabled")
        self.copy_button.configure(state="disabled")
        self.save_button.configure(state="disabled")
        self.status.configure(text="Загрузка данных…")
        Thread(target=self.load, args=(args, token), daemon=True).start()
        self.root.after(50, self.poll)

    def load(self, args, token):
        from .collect import collect, from_sheets

        errors = []

        def report(message, *, file=None):
            if file is not None:
                errors.append(message)
            self.events.put(("status", message))

        def ask(function, *values):
            answer = Future()
            self.events.put(("ask", (answer, function, values)))
            return answer.result()

        def inspect(image, name, message_id):
            result = read_for_review(image)
            if result.needs_review:
                return ask(review_image, self.root, image, f"{name} · {message_id}", result)
            return result

        try:
            if args.from_sheets:
                outcome = asyncio.run(from_sheets(args, args.war, token=token))
            else:
                outcome = asyncio.run(collect(
                    args, args.war, token=token, report=report, inspect_image=inspect,
                    confirm=lambda question: ask(messagebox.askyesno, "Google Таблицы", question),
                ))
            if isinstance(outcome, tuple):
                results, names = outcome
                mentions = build_rankings(results, {uid: f"<@{uid}>" for uid in results})
                self.events.put(("loaded", (args.war, build_rankings(results, names),
                                            len(results), mentions)))
            elif errors:
                self.events.put(("error", "\n".join(errors)))
        except ReviewCancelled:
            self.events.put(("status", "Проверка отменена."))
        except Exception as exc:
            self.events.put(("error", "\n".join([str(exc), *errors])))
        finally:
            self.events.put(("done", None))

    def poll(self):
        while True:
            try:
                kind, data = self.events.get_nowait()
            except Empty:
                break
            if kind == "ask":
                answer, function, values = data
                try:
                    answer.set_result(function(*values))
                except Exception as exc:
                    answer.set_exception(exc)
            elif kind == "status":
                self.status.configure(text=data)
            elif kind == "loaded":
                self.expected, self.rankings, self.count, self.mentions = data
                self.status.configure(text=f"Данные загружены за войну №{self.expected}.")
            elif kind == "error":
                self.status.configure(text="Ошибка загрузки.")
                messagebox.showerror("Загрузка", data, parent=self.root)
            elif kind == "done":
                self.busy = False
                self.entry.configure(state="normal")
                self.import_button.configure(state="normal")
                self.schedule()
                return
        self.root.after(50, self.poll)

    def choose_background(self):
        path = filedialog.askopenfilename(title="Выберите фон сводки", filetypes=IMAGES)
        if not path:
            return
        try:
            self.background = load_background(Path(path))
        except ValueError as exc:
            messagebox.showerror("Фон", str(exc))
            return
        self.has_custom_background = True
        self.status.configure(text=Path(path).name)
        self.schedule()

    def choose_players(self):
        paths = filedialog.askopenfilenames(title="Выберите по одному снимку на игрока",
                                          filetypes=IMAGES)
        if not paths:
            return
        results, names = {}, {}
        for uid, path in enumerate(paths):
            try:
                name = simpledialog.askstring("Имя игрока", Path(path).name, parent=self.root,
                                              initialvalue=Path(path).stem)
                if name is None:
                    return
                if not name.strip():
                    raise ValueError("Укажите имя игрока")
                with Image.open(path) as source:
                    result = read_for_review(source)
                    if result.needs_review:
                        result = review_image(self.root, source, name, result)
                results[uid], names[uid] = result, name.strip()
            except ReviewCancelled:
                return
            except (OSError, ValueError, Image.DecompressionBombError) as exc:
                messagebox.showerror("Скриншот", f"{path}\n{exc}")
                return
        self.rankings = build_rankings(results, names)
        self.mentions = build_rankings(results, {
            uid: "@" + " ".join(name.split()).replace("@", "＠").replace("<", "＜")
            for uid, name in names.items()
        })
        self.count = len(results)
        self.expected = None
        self.status.configure(text="")
        self.schedule()

    def copy_discord(self):
        try:
            message = announcement(war_number(self.war.get(), self.expected), self.mentions)
            if not message:
                self.status.configure(text="Нет ненулевых результатов для награждения.")
                return
            self.root.clipboard_clear()
            self.root.clipboard_append(message)
            self.status.configure(text="Текст с @everyone скопирован. Проверьте упоминания.")
        except (ValueError, OSError, tk.TclError) as exc:
            messagebox.showerror("Discord", str(exc), parent=self.root)

    def save(self):
        number = war_number(self.war.get(), self.expected)
        path = filedialog.asksaveasfilename(title="Сохранить сводку", defaultextension=".png",
                                           initialfile=f"war-{number}.png",
                                           filetypes=[("PNG", "*.png")])
        if path:
            try:
                self.image.save(path, format="PNG")
                self.status.configure(text=f"Сохранено — {Path(path).name}")
            except OSError as exc:
                messagebox.showerror("Сохранение", str(exc))


def launch(args=None):
    root = tk.Tk()
    Editor(root, args)
    root.mainloop()
    return 0


class ImportDialog(simpledialog.Dialog):
    def __init__(self, parent, args):
        self.args = args
        super().__init__(parent, "Google Таблицы" if args.from_sheets else "Сбор из Discord")

    def body(self, container):
        self.configure(background=BACKGROUND)
        container.configure(background=BACKGROUND)
        frame = ttk.Frame(container, padding=(20, 12, 20, 4))
        frame.pack(fill="both", expand=True)
        frame.columnconfigure((0, 1), weight=1, uniform="fields")
        title = "Загрузка из Google Таблиц" if self.args.from_sheets else "Загрузка из Discord"
        ttk.Label(frame, text=title, style="Section.TLabel").grid(columnspan=2, sticky="w")
        ttk.Label(frame, text=f"Война №{self.args.war}", style="Muted.TLabel").grid(
            columnspan=2, sticky="w", pady=(2, 16))
        ttk.Label(frame, text="Токен Discord-бота").grid(row=2, column=0, columnspan=2, sticky="w")
        self.token = ttk.Entry(frame, show="•", width=48)
        self.token.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(5, 0))
        self.sync = tk.BooleanVar(frame, self.args.sync_sheets and not self.args.from_sheets)
        self.dates = []
        if not self.args.from_sheets:
            ttk.Separator(frame).grid(row=4, column=0, columnspan=2, sticky="ew", pady=16)
            ttk.Label(frame, text="Период сбора", style="Section.TLabel").grid(
                row=5, column=0, columnspan=2, sticky="w")
            ttk.Label(frame, text="Пустые поля — период по объявлениям. Для ручного ввода "
                                 "используйте ISO 8601 с часовым поясом.",
                      style="Muted.TLabel", wraplength=430).grid(
                row=6, column=0, columnspan=2, sticky="w", pady=(3, 10))
            for col, (label, stamp) in enumerate((("Начало", self.args.start), ("Конец", self.args.end))):
                inset = (0, 6) if col == 0 else (6, 0)
                ttk.Label(frame, text=label).grid(row=7, column=col, sticky="w", padx=inset)
                entry = ttk.Entry(frame, width=24)
                entry.grid(row=8, column=col, sticky="ew", padx=inset, pady=(5, 0))
                if stamp:
                    entry.insert(0, stamp.isoformat())
                self.dates.append(entry)
            ttk.Checkbutton(frame, text="Записать в Google Таблицы после проверки",
                            variable=self.sync).grid(row=9, column=0, columnspan=2,
                                                     sticky="w", pady=(14, 0))
        self.error = ttk.Label(frame, style="Error.TLabel", wraplength=430)
        self.error.grid(row=10, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self.error.grid_remove()
        return self.token

    def buttonbox(self):
        actions = ttk.Frame(self, padding=(24, 12, 24, 18))
        actions.pack(fill="x")
        ttk.Button(actions, text="Загрузить", style="Primary.TButton",
                   command=self.ok).pack(side="right")
        ttk.Button(actions, text="Отмена", command=self.cancel).pack(side="right", padx=(0, 8))
        self.bind("<Return>", self.ok)
        self.bind("<Escape>", self.cancel)

    def validate(self):
        try:
            token = self.token.get().strip()
            if not token:
                raise ValueError("Введите токен Discord-бота")
            start, end = None, None
            if any(entry.get().strip() for entry in self.dates):
                try:
                    start, end = (datetime.fromisoformat(entry.get().strip()) for entry in self.dates)
                except ValueError:
                    raise ValueError("Укажите обе даты в формате ISO 8601, "
                                     "например 2026-12-29T18:00+07:00.") from None
                War(ABLE_SHARD, self.args.war, start, end)
            self.result = token, self.sync.get(), start, end
            return True
        except ValueError as exc:
            self.error.configure(text=str(exc))
            self.error.grid()
            return False

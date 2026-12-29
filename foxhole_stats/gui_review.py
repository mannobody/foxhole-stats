"""Review uncertain journal values against the source screenshot."""

import tkinter as tk
from tkinter import ttk

from PIL import ImageTk

from .domain.categories import Category
from .domain.models import FieldResult, JournalResult
from .gui_style import BACKGROUND, ERROR, PREVIEW
from .journal import NeedsReview, recognize_journal


class ReviewCancelled(Exception):
    pass


def read_for_review(image):
    try:
        return recognize_journal(image)
    except NeedsReview as exc:
        return JournalResult(tuple(FieldResult(category, None, str(exc)) for category in Category))


def review_image(parent, image, name, result):
    fields = [field for field in result.fields if field.needs_review]
    dialog = tk.Toplevel(parent)
    dialog.configure(background=BACKGROUND)
    dialog.title("Проверка снимка")
    dialog.transient(parent)
    dialog.geometry("1000x640")
    dialog.minsize(720, 440)
    dialog.columnconfigure(0, weight=1)
    dialog.rowconfigure(1, weight=1)
    header = ttk.Frame(dialog, padding=(20, 14))
    header.grid(row=0, columnspan=2, sticky="ew")
    ttk.Label(header, text="Проверка снимка", style="Section.TLabel").pack(anchor="w")
    ttk.Label(header, text=name, style="Muted.TLabel", wraplength=670).pack(anchor="w", pady=(3, 0))

    viewport = ttk.Frame(dialog)
    viewport.grid(row=1, column=0, sticky="nsew", padx=(20, 14), pady=(0, 20))
    viewport.columnconfigure(0, weight=1)
    viewport.rowconfigure(0, weight=1)
    canvas = tk.Canvas(viewport, bg=PREVIEW, highlightthickness=0, width=1, height=1)
    canvas.grid(sticky="nsew")
    vertical = ttk.Scrollbar(viewport, orient="vertical", command=canvas.yview)
    horizontal = ttk.Scrollbar(viewport, orient="horizontal", command=canvas.xview)
    vertical.grid(row=0, column=1, sticky="ns")
    horizontal.grid(row=1, column=0, sticky="ew")
    canvas.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    fit = tk.BooleanVar(dialog, True)

    def draw(event=None):
        thumb = image.copy()
        if fit.get():
            thumb.thumbnail((max(1, canvas.winfo_width()), max(1, canvas.winfo_height())))
        canvas.photo = ImageTk.PhotoImage(thumb, master=dialog)
        canvas.delete("all")
        x = max(0, (canvas.winfo_width() - thumb.width) // 2) if fit.get() else 0
        y = max(0, (canvas.winfo_height() - thumb.height) // 2) if fit.get() else 0
        canvas.create_image(x, y, image=canvas.photo, anchor="nw")
        canvas.configure(scrollregion=(0, 0, thumb.width + 2 * x, thumb.height + 2 * y))
        if fit.get():
            canvas.xview_moveto(0)
            canvas.yview_moveto(0)

    canvas.bind("<Configure>", draw)
    form = ttk.Frame(dialog, style="Surface.TFrame", padding=16)
    form.grid(row=1, column=1, sticky="ns", padx=(0, 20), pady=(0, 20))
    form.columnconfigure(0, minsize=250)
    form.rowconfigure(5, weight=1)
    progress = ttk.Label(form, style="Muted.Surface.TLabel")
    progress.grid(row=0, sticky="w")
    title = ttk.Label(form, style="Section.Surface.TLabel", wraplength=250)
    title.grid(row=1, sticky="w", pady=(8, 4))
    reason = ttk.Label(form, style="Muted.Surface.TLabel", wraplength=250)
    reason.grid(row=2, sticky="w", pady=(0, 16))
    ttk.Label(form, text="Значение", style="Surface.TLabel").grid(row=3, sticky="w", pady=(0, 4))
    value = ttk.Entry(form)
    value.grid(row=4, sticky="ew")
    ttk.Checkbutton(form, text="Вписать снимок", style="Surface.TCheckbutton",
                    variable=fit, command=draw).grid(row=6, sticky="w", pady=(12, 12))
    index = 0

    def show_field():
        field = fields[index]
        progress.configure(text=f"Поле {index + 1} из {len(fields)}")
        title.configure(text=str(field.category))
        reason.configure(text=field.reason, foreground="")
        value.delete(0, "end")
        if field.detected is not None:
            value.insert(0, str(field.detected))
            value.selection_range(0, "end")
        value.focus_set()

    def accept(event=None):
        nonlocal index, result
        try:
            result = result.correct(fields[index].category, int(value.get().strip()))
        except ValueError:
            reason.configure(text="Введите целое неотрицательное число.", foreground=ERROR)
            return
        index += 1
        if index == len(fields):
            dialog.destroy()
        else:
            show_field()

    actions = ttk.Frame(form, style="Surface.TFrame")
    actions.grid(row=7, sticky="ew")
    ttk.Button(actions, text="Отмена", command=dialog.destroy).pack(side="left")
    ttk.Button(actions, text="Принять", style="Primary.TButton", command=accept).pack(side="right")
    dialog.bind("<Return>", accept)
    dialog.bind("<Escape>", lambda event: dialog.destroy())
    show_field()
    dialog.grab_set()
    parent.wait_window(dialog)
    if index != len(fields):
        raise ReviewCancelled()
    return result

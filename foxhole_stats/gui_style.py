"""Palette, typography and widget styles shared by the desktop windows."""

from tkinter import font as tkfont, ttk

BACKGROUND = "#171b19"
SURFACE = "#212723"
INPUT = "#191e1b"
PREVIEW = "#101411"
BORDER = "#414b43"
TEXT = "#eef0eb"
MUTED = "#b1bdb4"
ACCENT = "#bfd996"
ERROR = "#ffb3a5"


def configure_styles(root):
    available = set(tkfont.families(root))
    default = tkfont.nametofont("TkDefaultFont", root)
    family = next((name for name in ("Noto Sans", "Segoe UI", "DejaVu Sans", "Arial")
                   if name in available), default.actual("family"))
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkCaptionFont", "TkHeadingFont"):
        tkfont.nametofont(name, root).configure(family=family, size=11)

    root.configure(background=BACKGROUND)
    root.option_add("*TCombobox*Listbox.font", "TkTextFont")
    root.option_add("*TCombobox*Listbox.background", INPUT)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    root.option_add("*TCombobox*Listbox.selectForeground", PREVIEW)

    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=BACKGROUND, foreground=TEXT, bordercolor=BORDER,
                    lightcolor=BORDER, darkcolor=BORDER, troughcolor=PREVIEW)
    style.configure("Surface.TFrame", background=SURFACE)
    style.configure("Surface.TLabel", background=SURFACE)
    style.configure("Title.TLabel", font=(family, 21, "bold"))
    style.configure("Section.TLabel", font=(family, 14, "bold"))
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure("Muted.Surface.TLabel", foreground=MUTED)
    style.configure("Section.Surface.TLabel", font=(family, 14, "bold"))
    style.configure("Error.TLabel", foreground=ERROR)
    style.configure("TSeparator", background=BORDER)

    for name in ("TButton", "TMenubutton"):
        style.configure(name, padding=(13, 8), background=SURFACE, arrowcolor=TEXT,
                        focuscolor=ACCENT, relief="flat")
        style.map(name, background=[("disabled", BACKGROUND), ("pressed", BORDER),
                                    ("active", "#343e36")],
                  foreground=[("disabled", "#8d988f")])
    style.configure("Primary.TButton", background=ACCENT, foreground=PREVIEW,
                    focuscolor=PREVIEW)
    style.map("Primary.TButton", background=[("disabled", SURFACE), ("pressed", "#a9c67f"),
                                             ("active", "#cfe7ac")])

    for name in ("TEntry", "TCombobox"):
        style.configure(name, padding=(9, 7), fieldbackground=INPUT, background=SURFACE,
                        insertcolor=TEXT, arrowcolor=TEXT,
                        selectbackground=ACCENT, selectforeground=PREVIEW)
        style.map(name, fieldbackground=[("disabled", SURFACE), ("readonly", INPUT)],
                  bordercolor=[("focus", ACCENT)])
    style.configure("TCheckbutton", indicatorbackground=INPUT, indicatorforeground=PREVIEW,
                    focuscolor=ACCENT, indicatormargin=(0, 0, 8, 0))
    style.map("TCheckbutton", indicatorbackground=[("selected", ACCENT)],
              background=[("active", BACKGROUND)])
    style.configure("Surface.TCheckbutton", background=SURFACE)
    style.map("Surface.TCheckbutton", background=[("active", SURFACE)])

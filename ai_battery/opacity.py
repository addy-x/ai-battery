"""The small window for how solid the widget is: a slider and a number, applied while you move it."""
from __future__ import annotations

import ctypes
import os
import tkinter as tk

from PIL import ImageTk

from . import ring

# in %. 0 cannot be seen at all. The default is the lowest at which the widget's number keeps 4.5:1
# when a dark widget is over white (tests/test_theme.py checks it)
LOWEST, HIGHEST, DEFAULT = 0, 100, 70


def valid(value) -> int:
    """A saved or typed value as a whole number in range; the default if it is not a number."""
    try:
        return max(LOWEST, min(HIGHEST, round(float(str(value).strip().rstrip("%")))))
    except (ValueError, OverflowError):
        return DEFAULT


def typed(text: str) -> int | None:
    """The number in the box if it can be used as it is, else None (still typing, or not a number)."""
    text = text.strip().rstrip("%").strip()
    return int(text) if text.isascii() and text.isdigit() and LOWEST <= int(text) <= HIGHEST else None


class OpacityWindow:
    """`w` is the Widget: it gives the value, colours and fonts, and takes set_opacity(value, save)."""

    def __init__(self, w) -> None:
        self.w = w
        p = w.px
        self.width, self.height, self.knob = p(200), p(28), p(18)
        self.keyed = False  # the slider's focus frame shows only once the keyboard is used
        self.top = top = tk.Toplevel(w.root)
        top.withdraw()
        top.title("불투명도")
        top.resizable(False, False)
        from .app import tray_image
        self.icon = ImageTk.PhotoImage(tray_image(), master=top)
        top.iconphoto(False, self.icon)
        top.attributes("-topmost", True)
        self.cv = tk.Canvas(top, width=self.width, height=self.height, highlightthickness=2, bd=0, takefocus=1)
        self.box = tk.Entry(top, width=4, justify="right", font=w.font_s, relief="flat", highlightthickness=2, bd=2)
        self.unit = tk.Label(top, text="%", font=w.font_s)
        self.hint = tk.Label(top, text=f"{LOWEST}~{HIGHEST}% · 낮을수록 뒤가 더 비쳐요", font=w.font_s, anchor="w")
        self.cv.grid(row=0, column=0, padx=(p(14), p(8)), pady=(p(14), p(4)))
        self.box.grid(row=0, column=1, pady=(p(14), p(4)))
        self.unit.grid(row=0, column=2, padx=(p(2), p(14)), pady=(p(14), p(4)))
        self.hint.grid(row=1, column=0, columnspan=3, sticky="w", padx=p(14), pady=(0, p(12)))

        self.cv.bind("<ButtonPress-1>", self.grab)
        self.cv.bind("<B1-Motion>", lambda e: self.drag(e.x))
        self.cv.bind("<ButtonRelease-1>", lambda e: self.change(self.w.opacity(), save=True))
        for key, step in (("Left", -1), ("Down", -1), ("Right", 1), ("Up", 1), ("Prior", 5), ("Next", -5)):
            self.cv.bind(f"<{key}>", lambda e, s=step: self.change(self.w.opacity() + s, save=True))
        self.box.bind("<KeyRelease>", self.typing)
        self.box.bind("<Return>", self.entered)
        self.box.bind("<FocusOut>", self.entered)
        for key, step in (("Up", 1), ("Down", -1)):
            self.box.bind(f"<{key}>", lambda e, s=step: self.change(self.w.opacity() + s, save=True))
        top.bind("<Key>", self.key_used)
        top.bind("<Escape>", lambda e: self.close())
        top.protocol("WM_DELETE_WINDOW", self.close)

        self.show_number()
        self.paint()
        self.place()
        top.deiconify()
        self.focus()

    def focus(self) -> None:
        self.top.lift()
        self.top.focus_force()
        self.cv.focus_set()

    def place(self) -> None:
        """Just above the widget, or below it when there is no room, so both can be seen."""
        from .app import clamp, screen_area
        self.top.update_idletasks()
        p = self.w.px
        x0, y0, x1, y1 = self.w.rect
        w, h = self.top.winfo_reqwidth() + p(16), self.top.winfo_reqheight() + p(40)  # with the title bar
        area = screen_area(x0, y0, taskbar=False)
        y = y0 - h - p(8)
        if area and y < area[1]:
            y = y1 + p(8)
        x, y = clamp(x1 - w, y, w, h, area)
        self.top.geometry(f"+{x}+{y}")

    # ---- changes -------------------------------------------------------------------------------

    def change(self, value: int, save: bool) -> None:
        self.w.set_opacity(valid(value), save)
        self.show_number()
        self.paint()

    def key_used(self, _e) -> None:
        if not self.keyed:
            self.keyed = True
            self.paint()

    def grab(self, e) -> None:
        self.keyed = False
        self.cv.focus_set()
        self.drag(e.x)

    def drag(self, x: int) -> None:
        span = self.width - self.knob
        part = (self.cv.canvasx(x) - self.knob / 2) / span
        self.change(round(LOWEST + part * (HIGHEST - LOWEST)), save=False)

    def typing(self, _e) -> None:
        value = typed(self.box.get())
        if value is not None and value != self.w.opacity():
            self.w.set_opacity(value, True)
            self.paint()

    def entered(self, _e) -> None:
        """Enter, or leaving the box: 150 becomes 100; something that is not a number goes back."""
        try:
            value = valid(float(self.box.get().strip().rstrip("%")))
        except ValueError:
            value = self.w.opacity()
        self.change(value, save=True)

    def show_number(self) -> None:
        if self.box.get() != str(self.w.opacity()):
            self.box.delete(0, "end")
            self.box.insert(0, str(self.w.opacity()))

    # ---- drawing -------------------------------------------------------------------------------

    def paint(self) -> None:
        t = self.w.theme
        part = (self.w.opacity() - LOWEST) / (HIGHEST - LOWEST)
        self.image = ImageTk.PhotoImage(ring.slider(self.width, self.height, self.knob, self.w.px(4), part,
                                                    t.accent, t.track, t.bg, t.muted), master=self.top)
        edge = int(self.cv["highlightthickness"])
        self.cv.delete("all")
        self.cv.create_image(edge, edge, image=self.image, anchor="nw")
        self.top.config(bg=t.bg)
        self.cv.config(bg=t.bg, highlightbackground=t.bg,
                       highlightcolor=t.accent if self.keyed else t.bg)
        self.box.config(bg=t.fill, fg=t.text, insertbackground=t.text, highlightbackground=t.border,
                        highlightcolor=t.accent, selectbackground=t.accent, selectforeground=t.on_accent)
        self.unit.config(bg=t.bg, fg=t.text)
        self.hint.config(bg=t.bg, fg=t.muted)
        if os.name == "nt":  # a dark title bar for the dark theme (DWMWA_USE_IMMERSIVE_DARK_MODE)
            on = ctypes.c_int(t.name == "dark")
            ctypes.windll.dwmapi.DwmSetWindowAttribute(int(self.top.wm_frame(), 16), 20, ctypes.byref(on), 4)

    def close(self) -> None:
        self.w.opacity_window = None
        self.w.set_opacity(self.w.opacity(), True)
        self.top.destroy()

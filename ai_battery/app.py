"""A small see-through gauge widget for Gemini and Claude, plus a tray icon.

Collapsed: one ring per quota (5-hour remaining, number inside) with the weekly bar beside it:
Gemini, Antigravity Claude-GPT (shown once agy has reported it) and Claude. Only connected services are
shown (connection.py); without any, a few words on how to connect one.

Space with the mouse over the widget:
  tap (no mouse movement while Space is down) -> the detail panel opens and stays; tap again to close it
  hold Space and move the mouse                 -> the widget shrinks to its small form and follows the
                                                   mouse; let go of Space to drop it there
The Space press is swallowed while the mouse is over the widget, so it does not type into the app behind.
Otherwise the widget only shows: mouse clicks pass through it to whatever is behind. Only the open
detail panel takes clicks (the model and effort picker).
The widget never leaves the screen. It can sit on the taskbar, and stays above it there.
"""
from __future__ import annotations

import ctypes
import logging
import os
import queue
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from ctypes import wintypes

from PIL import ImageTk

from . import claude_usage, data, opacity, ring, theme, watch
from .connection import LOGIN, OFF, ON, Connection

APP_NAME = "AI Battery"
KEY = "#010203"  # transparent colour: the corners outside the rounded panel
RING = 32                         # ring diameter
ALPHA_OPEN = 0.97                 # the open panel is at least this solid; the small widget: opacity.py
CLAUDE_EVERY_MS = 5 * 60 * 1000   # the usage endpoint is free; every 5 minutes is plenty
MODELS_EVERY_MS = 24 * 60 * 60 * 1000  # which models agy offers
MODELS_RETRY_MS = 60 * 60 * 1000       # after a failure (at sign-in the network may not be up yet)
AGY_LOOK_MS = 60 * 1000            # whether agy was installed, or signed in or out
LOGIN_REMIND_S = 60 * 60          # "나중에" on the sign-in window: ask again after this long (seconds)
REDRAW_MS = 3000                  # re-read the files (the skill updates them after each call)
POLL_MS = 30
LEAVE_CLOSE_MS = 300  # the open panel closes once the mouse has been outside it this long
MOVE_START_PX = 6                 # mouse movement while Space is down that turns a tap into a move
EFFORT_LABEL = {"low": "Low", "medium": "Med", "high": "High", "xhigh": "XHigh"}
VK_SPACE = 0x20
HOW_TO_CONNECT = ("연결된 서비스가 없어요", "Claude: 터미널에서 claude auth login", "Gemini: 터미널에서 agy login",
                  "로그인하면 저절로 나타나요")
ALL_HIDDEN = ("켜 둔 항목이 없어요", "트레이 메뉴의 '표시할 항목'에서 켜 주세요")
SIGN_IN_AGAIN = {"gemini": "터미널에서 agy login을 실행해 주세요", "ag": "터미널에서 agy login을 실행해 주세요",
                 "claude": "트레이 메뉴에서 'Claude 다시 로그인…'을 눌러 주세요"}

log = logging.getLogger("ai_battery")


def colour(t: theme.Theme, rem: float | None, base: str) -> str:
    """The quota's own colour until it runs low."""
    if rem is None:
        return t.muted
    return t.low if rem <= 0.10 else t.warn if rem <= 0.30 else base


def pct(rem: float | None) -> str:
    return "—" if rem is None else f"{round(rem * 100)}%"


# ---- Windows helpers ---------------------------------------------------------------------------

class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def screen_area(x: int, y: int, taskbar: bool = True) -> tuple[int, int, int, int] | None:
    """(left, top, right, bottom) of the monitor nearest to (x, y), with or without its taskbar."""
    if os.name != "nt":
        return None
    u = ctypes.windll.user32
    u.MonitorFromPoint.restype = wintypes.HMONITOR
    u.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
    mon = u.MonitorFromPoint(wintypes.POINT(int(x), int(y)), 2)  # MONITOR_DEFAULTTONEAREST
    info = _MONITORINFO()
    info.cbSize = ctypes.sizeof(info)
    if not mon or not u.GetMonitorInfoW(mon, ctypes.byref(info)):
        return None
    r = info.rcMonitor if taskbar else info.rcWork
    return r.left, r.top, r.right, r.bottom


def clamp(x: int, y: int, w: int, h: int, area: tuple[int, int, int, int] | None) -> tuple[int, int]:
    if not area:
        return x, y
    left, top, right, bottom = area
    return max(left, min(x, right - w)), max(top, min(y, bottom - h))


def keep_above_taskbar(hwnd: int) -> bool:
    """Clicking the taskbar raises it over the widget. If one is above `hwnd`, put `hwnd` right on top
    of it, and no higher, so menus and other windows above the taskbar still cover the widget."""
    u = ctypes.windll.user32
    u.GetWindow.restype = wintypes.HWND
    u.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
    name = ctypes.create_unicode_buffer(64)
    above, found = u.GetWindow(hwnd, 3), None  # GW_HWNDPREV
    for _ in range(500):  # the order can change while walking it
        if not above:
            break
        u.GetClassNameW(wintypes.HWND(above), name, 64)
        if name.value in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
            found = above
        above = u.GetWindow(above, 3)
    if not found:
        return False
    after = u.GetWindow(found, 3) or -1    # HWND_TOPMOST when the taskbar is the very top
    u.SetWindowPos(hwnd, after, 0, 0, 0, 0, 0x1 | 0x2 | 0x10)  # NOSIZE, NOMOVE, NOACTIVATE
    return True


class _KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class SpaceHook:
    """Low-level keyboard hook that reports Space presses made while `wanted()` is true and swallows
    them, so the key does not reach the app behind the widget. Everything else passes through."""

    def __init__(self, wanted, events: queue.Queue) -> None:
        self.wanted, self.events = wanted, events
        self.down = False           # Space is down and was swallowed
        self.ok = False
        self._proc = None
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        u = ctypes.windll.user32
        HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        u.CallNextHookEx.restype = ctypes.c_ssize_t
        u.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
        u.SetWindowsHookExW.restype = wintypes.HHOOK
        u.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]

        def proc(code, wparam, lparam):
            try:
                if code == 0:
                    k = ctypes.cast(lparam, ctypes.POINTER(_KBDLLHOOKSTRUCT)).contents
                    if k.vkCode == VK_SPACE:
                        is_down = wparam in (0x100, 0x104)   # WM_KEYDOWN, WM_SYSKEYDOWN
                        if is_down and (self.down or self.wanted()):
                            if not self.down:               # key repeat sends more downs: report once
                                self.down = True
                                self.events.put("down")
                            return 1
                        if not is_down and self.down:
                            self.down = False
                            self.events.put("up")
                            return 1
            except Exception:  # noqa: BLE001 - a hook must never break the keyboard
                log.exception("keyboard hook")
            return u.CallNextHookEx(None, code, wparam, lparam)

        self._proc = HOOKPROC(proc)  # keep a reference, or the callback is collected
        hook = u.SetWindowsHookExW(13, self._proc, None, 0)  # WH_KEYBOARD_LL
        if not hook:
            log.warning("keyboard hook not installed; Space will not open the widget")
            return
        self.ok = True
        msg = wintypes.MSG()
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            u.TranslateMessage(ctypes.byref(msg))
            u.DispatchMessageW(ctypes.byref(msg))


# ---- widget ------------------------------------------------------------------------------------

def fonts(root) -> tuple[tuple, tuple]:
    """(bold, small), in points: Tk makes those larger with the screen by itself, so they take no px()."""
    # Segoe UI has no Hangul, so Korean fell back to another face; use one that has both
    fams = set(tkfont.families(root))
    pick = lambda *names: next((n for n in names if n in fams), "")
    face = pick("Pretendard", "Pretendard Variable", "맑은 고딕") or "Malgun Gothic"
    bold = pick("Pretendard SemiBold", "Pretendard Variable SemiBold")
    return (bold, 9) if bold else (face, 9, "bold"), (face, 8)


class Widget:
    def __init__(self) -> None:
        if os.name == "nt":
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except (AttributeError, OSError):
                pass
        self.root = tk.Tk()
        self.root.title(APP_NAME)
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-transparentcolor", KEY)
        self.root.config(bg=KEY)
        self.s = self.root.winfo_fpixels("1i") / 96
        self.cv = tk.Canvas(self.root, bg=KEY, highlightthickness=0, bd=0)
        self.cv.pack(fill="both", expand=True)
        self.font_b, self.font_s = fonts(self.root)
        self.font_n = self.font_b[0]

        self.settings = data.read_json(data.SETTINGS)
        self.theme = theme.current(self.theme_choice())
        self.watch = watch.Watch()
        self.connection = Connection()
        self.states = self.connection.states()
        self.opacity_window: opacity.OpacityWindow | None = None
        self.notify = None  # set by the tray: fn(message, title)
        self.refresh_menu = lambda: None  # set by the tray
        self.images: list[ImageTk.PhotoImage] = []  # the canvas does not keep its pictures alive
        self.open = False
        self.away = 0
        self.polls = 0
        self.sign_in_needed = self.sign_in_told = False
        self.login_needed = False          # only `claude auth login` helps (the sign-in reached its time limit)
        self.login_asked_at: float | None = None
        self.login_dialog: tk.Toplevel | None = None
        self.logging_in = False
        self.hover_only = False  # opened with Space: close when the mouse leaves
        self.rect = (0, 0, 0, 0)          # screen rect, read by the keyboard hook thread
        self.space: dict | None = None    # {'x','y','moving'} while Space is down over the widget
        self.chips: dict[int, tuple[str, str]] = {}
        self.jobs: queue.Queue = queue.Queue()
        self.keys: queue.Queue = queue.Queue()
        self.status = ""

        self.cv.bind("<ButtonPress-1>", self.press)  # only reached while the panel is open

        self.apply_alpha()
        self.draw()
        self.root.update_idletasks()
        self.click_through(True)
        if self.settings.get("hidden"):
            self.root.withdraw()
        self.hook = SpaceHook(self.pointer_over, self.keys) if os.name == "nt" else None
        self.root.after(POLL_MS, self.poll)
        self.root.after(REDRAW_MS, self.tick)
        self.refresh_claude()
        self.refresh_models()
        self.look_at_agy()

    def px(self, v: float) -> int:
        return int(round(v * self.s))

    # ---- placement -----------------------------------------------------------------------------

    def anchor(self) -> tuple[int, int]:
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        return self.settings.get("right", sw - self.px(16)), self.settings.get("bottom", sh - self.px(64))

    def place(self, w: int, h: int) -> None:
        """The bottom-right corner stays put, so opening grows up and to the left; never off screen."""
        right, bottom = self.anchor()
        x, y = clamp(right - w, bottom - h, w, h, screen_area(right - 1, bottom - 1))
        self.set_geometry(x, y, w, h)

    def set_geometry(self, x: int, y: int, w: int, h: int) -> None:
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.rect = (x, y, x + w, y + h)

    def move_to(self, x: int, y: int) -> None:
        w, h = self.rect[2] - self.rect[0], self.rect[3] - self.rect[1]
        x, y = clamp(x, y, w, h, screen_area(x + w // 2, y + h // 2))
        self.set_geometry(x, y, w, h)

    def on_taskbar(self) -> bool:
        """Does the visible widget reach outside the part of the screen the taskbar leaves free?"""
        if self.settings.get("hidden"):
            return False
        x0, y0, x1, y1 = self.rect
        area = screen_area((x0 + x1) // 2, (y0 + y1) // 2, taskbar=False)
        return bool(area) and (x0 < area[0] or y0 < area[1] or x1 > area[2] or y1 > area[3])

    def remember(self) -> None:
        self.settings["right"], self.settings["bottom"] = self.rect[2], self.rect[3]
        data.write_json(data.SETTINGS, self.settings)

    def pointer_over(self) -> bool:
        """Called from the keyboard hook thread: is the mouse over the visible widget?"""
        if self.settings.get("hidden") or (self.opacity() == 0 and not self.open):  # 0 % is as good as hidden
            return False
        pt = wintypes.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        x0, y0, x1, y1 = self.rect
        return x0 <= pt.x < x1 and y0 <= pt.y < y1

    # ---- mouse ---------------------------------------------------------------------------------

    def press(self, e) -> None:
        hit = self.cv.find_withtag("current")
        if hit and hit[0] in self.chips:
            kind, value = self.chips[hit[0]]
            self.pick(kind, value)

    def click_through(self, on: bool) -> None:
        """WS_EX_TRANSPARENT on the layered window: clicks go to the window behind it."""
        if os.name != "nt":
            return
        u = ctypes.windll.user32
        hwnd = int(self.root.wm_frame(), 16)
        u.GetWindowLongW.restype = ctypes.c_long
        style = u.GetWindowLongW(hwnd, -20)  # GWL_EXSTYLE
        style = (style | 0x80000 | 0x20) if on else ((style | 0x80000) & ~0x20)  # WS_EX_LAYERED, WS_EX_TRANSPARENT
        u.SetWindowLongW(hwnd, -20, style)

    # ---- Space ---------------------------------------------------------------------------------

    def poll(self) -> None:
        """Every POLL_MS; an error in one round is logged and the next round still comes."""
        try:
            self._poll()
        except Exception:  # noqa: BLE001 - one bad round must not freeze the widget
            log.exception("poll")
        self.root.after(POLL_MS, self.poll)

    def _poll(self) -> None:
        while not self.keys.empty():
            key = self.keys.get()
            x, y = self.root.winfo_pointerxy()
            if key == "down":
                self.space = {"x": x, "y": y, "moving": False}
            elif key == "up" and self.space:
                if self.space["moving"]:
                    self.remember()
                else:
                    self.set_open(not self.open, hover_only=True)
                self.space = None
        if self.space:
            x, y = self.root.winfo_pointerxy()
            if not self.space["moving"] and abs(x - self.space["x"]) + abs(y - self.space["y"]) >= self.px(MOVE_START_PX):
                self.space["moving"] = True
                self.set_open(False)
            if self.space["moving"]:  # the small widget follows the mouse, centred on it
                w, h = self.rect[2] - self.rect[0], self.rect[3] - self.rect[1]
                self.move_to(x - w // 2, y - h // 2)
        if self.open and self.hover_only and not self.space:  # the detail view lasts only while the mouse is on it
            self.away = 0 if self.pointer_over() else self.away + POLL_MS
            if self.away >= LEAVE_CLOSE_MS:
                self.set_open(False)
        self.polls += 1
        if self.polls % 10 == 0 and show_asked():
            self.show()
        if self.polls % 3 == 0 and os.name == "nt" and self.on_taskbar():
            keep_above_taskbar(int(self.root.wm_frame(), 16))
        while not self.jobs.empty():
            done, result = self.jobs.get()
            if done:
                done(result)
            elif callable(result):
                result()

    def set_open(self, on: bool, hover_only: bool = False) -> None:
        if on != self.open:
            self.open = on
            self.away = 0
            self.hover_only = on and hover_only
            self.apply_alpha()
            self.draw()
            self.click_through(not on)

    # ---- drawing -------------------------------------------------------------------------------

    def rounded(self, x0, y0, x1, y1, r, **kw) -> int:
        pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1,
               x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
        return self.cv.create_polygon(pts, smooth=True, **kw)

    def shown(self, quota: str) -> bool:
        return quota not in self.settings.get("hide", [])

    def visible(self) -> list[tuple[str, dict | None, str]]:
        """(quota, usage, colour) of the rings to draw. No usage for one that needs a new sign-in."""
        t = self.theme
        rows = {"gemini": (data.jam_usage, t.gemini), "ag": (data.ag_claude_usage, t.ag_claude),
                "claude": (data.claude_usage, t.claude)}
        return [(q, rows[q][0]() if self.states[q] == ON else None, rows[q][1]) for q in self.connected()]

    def connected(self) -> list[str]:
        """The connected services, without those switched off in the tray."""
        return [q for q in watch.NAMES if self.states[q] != OFF and self.shown(q)]

    def gauge(self, x: int, y: int, quota: str, usage: dict | None, base: str) -> int:
        """ADDX's mark: the 5-hour window as a ring with what is left in it, the week as a bar beside.
        Returns the width used."""
        p = self.px
        win = (usage or {}).get("windows", {})
        five, week = win.get("5h"), win.get("weekly")
        h5 = five["remaining"] if five else None
        wk = week["remaining"] if week else None
        t, d = self.theme, p(RING)
        old = watch.stale(quota, usage)
        ink = lambda rem: theme.mix(colour(t, rem, base), t.bg, 0.6) if old else colour(t, rem, base)
        self.picture(x, y, ring.ring(d, 4 * self.s, h5, ink(h5), t.track, t.bg))
        again = self.states[quota] == LOGIN
        n = "!" if again else "-" if h5 is None else str(round(h5 * 100))
        size = 7 if n == "100" else 8
        self.cv.create_text(x + d // 2, y + d // 2, text=n, font=(self.font_n, size),
                            fill=t.warn if again else t.muted if old or h5 is None else colour(t, h5, t.text))
        bh, bw = p(24), p(4)
        self.picture(x + d + p(4), y + (d - bh) // 2, ring.bar(bw, bh, wk, ink(wk), t.track, t.bg))
        return d + p(4) + bw

    def picture(self, x: int, y: int, img) -> None:
        self.images.append(ImageTk.PhotoImage(img, master=self.root))
        self.cv.create_image(x, y, image=self.images[-1], anchor="nw")

    def row(self, x: int, y: int, quota: str, usage: dict | None, base: str) -> int:
        """One row of the open panel: the gauge, then the name and the details. Returns the height used."""
        p, t = self.px, self.theme
        win = (usage or {}).get("windows", {})
        self.gauge(x, y, quota, usage, base)
        tx = x + p(RING + 18)
        self.cv.create_text(tx, y + p(6), text=watch.NAMES[quota], fill=t.text, font=self.font_b, anchor="w")
        lines = []
        for key, name in (("5h", "5시간"), ("weekly", "주간")):
            wv = win.get(key)
            if wv:
                when = "리셋됨" if wv["reset_passed"] else data.until(wv["resets_at"])
                lines.append(f"{name} {pct(wv['remaining'])}" + (f" · {when}" if when else ""))
        age = (usage or {}).get("age_min")
        if self.states[quota] == LOGIN:
            lines = ["다시 로그인이 필요해요", SIGN_IN_AGAIN[quota]]
        elif usage is None:
            lines = ["아직 읽은 값이 없어요"]
        elif age is not None:
            lines.append("방금 읽음" if age < 1 else f"{age}분 전에 읽음" if age < 120 else f"{age // 60}시간 전에 읽음")
            if watch.stale(quota, usage):
                lines[-1] += " · 오래된 값이에요"
        soon = "" if usage is None or watch.stale(quota, usage) else self.watch.forecast(quota)
        if soon:
            lines.insert(-1, soon)
        yy = y + p(22)
        for ln in lines:
            self.cv.create_text(tx, yy, text=ln, fill=t.muted, font=self.font_s, anchor="w")
            yy += p(15)
        return max(yy - y, p(RING)) + p(4)

    def chip(self, x: int, y: int, text: str, kind: str, value: str, selected: bool, enabled: bool) -> int:
        p = self.px
        tid = self.cv.create_text(0, 0, text=text, font=self.font_s)
        bb = self.cv.bbox(tid)
        self.cv.delete(tid)
        w = bb[2] - bb[0] + p(14)
        c = self.theme
        fill = c.accent if selected else c.fill
        fg = c.on_accent if selected else (c.text if enabled else c.disabled)
        r = self.rounded(x, y, x + w, y + p(20), p(6), fill=fill, outline="")
        t = self.cv.create_text(x + w // 2, y + p(10), text=text, fill=fg, font=self.font_s)
        if enabled:
            self.chips[r] = self.chips[t] = (kind, value)
        return w

    def words(self, x: int, y: int) -> int:
        """In place of the rings when there is none to draw. Returns the height used."""
        title, *lines = ALL_HIDDEN if any(s != OFF for s in self.states.values()) else HOW_TO_CONNECT
        p, t = self.px, self.theme
        self.cv.create_text(x, y + p(8), text=title, fill=t.text, font=self.font_b, anchor="w")
        for n, line in enumerate(lines):
            self.cv.create_text(x, y + p(25 + 15 * n), text=line, fill=t.muted, font=self.font_s, anchor="w")
        return p(18 + 15 * len(lines))

    def draw(self) -> None:
        p = self.px
        self.theme = t = theme.current(self.theme_choice())  # follows Windows while running
        if self.opacity_window:
            self.opacity_window.paint()
        self.cv.delete("all")
        self.images.clear()
        self.chips.clear()
        if not self.open:  # as small as it gets: the gauges side by side
            pad = p(6)
            x = pad
            if not self.connected():
                h = self.words(p(12), p(8)) + p(16)
                self.finish(self.cv.bbox("all")[2] + p(12), h, p(14))
                return
            for quota, usage, base in self.visible():
                x += self.gauge(x, pad, quota, usage, base) + p(8)
            w, h = x - p(8) + pad, p(RING) + 2 * pad
            self.finish(w, h, p(14))
            return
        w, pad = p(352), p(10)
        y = pad
        saved = data.saved_tokens()
        for quota, usage, base in self.visible():
            y += self.row(pad, y, quota, usage, base) + p(4)
        if not self.connected():
            y += self.words(pad, y) + p(4)
        y -= p(4)
        if self.states["gemini"] == OFF:  # the model and effort are agy's
            y += p(4)
            if self.status:
                self.cv.create_text(pad, y + p(6), text=self.status, fill=t.muted, font=self.font_s, anchor="w")
                y += p(16)
            self.open_panel_end(w, y, pad)
            return
        cfg = data.jam_config()
        fam, eff = data.effective(cfg)
        y += p(4)
        self.cv.create_line(pad, y, w - pad, y, fill=t.border)
        y += p(8)
        self.cv.create_text(pad, y + p(10), text="모델", fill=t.muted, font=self.font_s, anchor="w")
        x = pad + p(44)
        small = tkfont.Font(root=self.root, font=self.font_s)
        for f in data.families(cfg["models"], fam):
            if x > pad + p(44) and x + small.measure(f) + p(14) > w - pad:  # no room left: next line
                x, y = pad + p(44), y + p(24)
            x += self.chip(x, y, f, "model", f, f == fam, True) + p(4)
        y += p(26)
        self.cv.create_text(pad, y + p(10), text="에포트", fill=t.muted, font=self.font_s, anchor="w")
        x = pad + p(44)
        have = data.offered(fam, cfg["models"])
        for e in data.EFFORTS:
            x += self.chip(x, y, EFFORT_LABEL[e], "effort", e, e == eff, e in have) + p(4)
        y += p(26)
        who = "Antigravity의 Claude·GPT 몫" if data.is_claude(fam) else "Gemini 몫"
        text = self.status or f"다음 호출: {data.display_name(cfg)} ({who})"
        self.cv.create_text(pad, y + p(6), text=text, fill=t.muted, font=self.font_s, anchor="w")
        y += p(16)
        if saved["total"]:
            self.cv.create_text(pad, y + p(6), fill=t.muted, font=self.font_s, anchor="w",
                                text=f"agy가 대신 읽은 양(추정): 오늘 {data.tokens(saved['today'])} · 누적 {data.tokens(saved['total'])} 토큰")
            y += p(16)
        self.open_panel_end(w, y, pad)

    def open_panel_end(self, w: int, y: int, pad: int) -> None:
        p, t = self.px, self.theme
        self.cv.create_text(pad, y + p(6), text="Space: 열기·닫기 · Space 누른 채 움직이면 이동",
                            fill=t.muted, font=self.font_s, anchor="w")
        y += p(16)
        self.finish(w, y + pad - p(4), p(14))

    def finish(self, w: int, h: int, r: int) -> None:
        bg = self.rounded(1, 1, w - 1, h - 1, r, fill=self.theme.bg, outline=self.theme.border)
        self.cv.tag_lower(bg)
        if self.space and self.space["moving"]:  # keep it under the mouse while moving
            x, y = self.rect[0], self.rect[1]
            self.set_geometry(*clamp(x, y, w, h, screen_area(x, y)), w, h)
        else:
            self.place(w, h)

    def pick(self, kind: str, value: str) -> None:
        data.set_jam(**{kind: value})
        self.status = ""
        self.draw()

    # ---- refresh -------------------------------------------------------------------------------

    def connect(self) -> None:
        """See which services are connected now, keep it for Peddy, and read one that has just been connected."""
        before, self.states = self.states, self.connection.states()
        self.connection.save(self.states)
        if self.states == before:
            return
        log.info("connected: %s", self.states)
        new = [q for q in self.states if self.states[q] == ON != before[q]]
        if "claude" in new:
            self.refresh_claude(schedule=False, force=False)
        elif self.states["claude"] == OFF:
            self.sign_in_needed = self.login_needed = False
        if "gemini" in new:
            self.refresh_jam()
        self.refresh_menu()

    def check(self) -> None:
        """Record the readings and show what crossed 30% or 10%, or filled up again, once. A hidden
        ring still gets recorded but does not alert, nor does one that is not connected."""
        alerts = []
        for quota, usage in (("gemini", data.jam_usage()), ("ag", data.ag_claude_usage()),
                             ("claude", data.claude_usage())):
            got = self.watch.update({quota: usage})
            if self.shown(quota) and self.states[quota] == ON:
                alerts += got
        if alerts and self.settings.get("alerts", True):
            self.notify("\n".join(alerts)[:255], "AI 남은 사용량")

    def tick(self) -> None:
        if self.notify:  # the tray icon is up
            try:
                self.tell_sign_in()
                self.check()
            except Exception:  # noqa: BLE001 - an alert must never stop the widget
                log.exception("alerts")
        try:
            self.connect()
        except Exception:  # noqa: BLE001 - e.g. the disk is full; the states of before stay
            log.exception("connections")
        try:
            if not self.space:
                self.draw()
        except Exception:  # noqa: BLE001 - a bad file or a drawing error must not stop the redraws
            log.exception("redraw")
        self.root.after(REDRAW_MS, self.tick)

    def background(self, fn, done=None) -> None:
        def run():
            try:
                result = fn()
            except Exception as e:  # noqa: BLE001 - a refresh must never kill the widget
                log.exception("refresh failed")
                result = str(e)
            self.jobs.put((done, result))
        threading.Thread(target=run, daemon=True).start()

    def refresh_claude(self, schedule: bool = True, force: bool | None = None) -> None:
        def fetch():
            _, err, code = claude_usage.fetch_renewing(force=not schedule if force is None else force)
            if code == 2 and claude_usage.sign_in() == OFF:  # nothing to renew, and nothing to nag about
                self.sign_in_needed = self.login_needed = False
                return "" if schedule else claude_usage.NOT_SIGNED_IN
            self.connection.claude_answered(code)
            self.sign_in_needed = code == 2
            self.login_needed = code == 2 and err == claude_usage.LOGIN_NEEDED
            return err
        self.background(fetch, self.after_refresh)
        if schedule:
            self.root.after(CLAUDE_EVERY_MS, self.refresh_claude)

    def tell_sign_in(self) -> None:
        """When only a new sign-in helps, open the sign-in window, and again an hour after "나중에".
        Otherwise (a renewal that failed for another reason) say it once in a Windows notification.
        Both start over once reading works again."""
        if not self.sign_in_needed:
            self.sign_in_told = False
            self.login_asked_at = None
        elif self.login_needed:
            due = self.login_asked_at is None or time.monotonic() - self.login_asked_at >= LOGIN_REMIND_S
            if due and self.shown("claude") and not self.login_dialog and not self.logging_in:
                self.login_asked_at = time.monotonic()
                self.ask_login()
        elif not self.sign_in_told and self.shown("claude") and self.settings.get("alerts", True):
            self.sign_in_told = True
            self.notify(claude_usage.RENEW_FAILED, "Claude 사용량을 못 읽고 있어요")

    def ask_login(self) -> None:
        """A small window in the middle of the screen: sign in now, or later."""
        p, t = self.px, self.theme
        win = self.login_dialog = tk.Toplevel(self.root)
        win.title(APP_NAME)
        win.attributes("-topmost", True)
        win.resizable(False, False)
        win.configure(bg=t.bg, padx=p(18), pady=p(14))
        win.icon = ImageTk.PhotoImage(tray_image(), master=win)  # kept on the window, or Tk drops it
        win.iconphoto(False, win.icon)

        def close() -> None:
            self.login_dialog = None
            win.destroy()

        def go() -> None:
            close()
            self.start_login()

        tk.Label(win, text="Claude 로그인이 필요해요", font=self.font_b, bg=t.bg, fg=t.text,
                 anchor="w").pack(fill="x")
        tk.Label(win, text="로그인 기간이 끝나서 Claude 사용량을 읽지 못하고 있어요.\n"
                           "'로그인'을 누르면 창이 열리고, 브라우저에서 로그인하면 끝나요.",
                 font=self.font_s, bg=t.bg, fg=t.muted, justify="left", anchor="w").pack(fill="x", pady=(p(6), p(14)))
        row = tk.Frame(win, bg=t.bg)
        row.pack(fill="x")
        button = dict(font=self.font_s, relief="flat", bd=0, padx=p(14), pady=p(5), cursor="hand2")
        tk.Button(row, text="나중에", command=close, bg=t.fill, fg=t.text, activebackground=t.track,
                  activeforeground=t.text, **button).pack(side="right")
        tk.Button(row, text="로그인", command=go, bg=t.accent, fg=t.on_accent, activebackground=t.accent,
                  activeforeground=t.on_accent, **button).pack(side="right", padx=(0, p(6)))
        win.protocol("WM_DELETE_WINDOW", close)
        win.bind("<Escape>", lambda e: close())
        win.update_idletasks()
        w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        win.geometry(f"+{(win.winfo_screenwidth() - w) // 2}+{(win.winfo_screenheight() - h) // 3}")
        win.focus_force()

    def start_login(self) -> None:
        """Open `claude auth login` in its own window; read the usage again as soon as it closes."""
        if self.logging_in:
            return
        try:
            proc = claude_usage.login()
        except OSError as e:
            log.warning("claude auth login: %s", e)
            if self.notify:
                self.notify("claude를 찾지 못했어요. 터미널에서 claude auth login을 실행해 주세요",
                            "Claude 로그인")
            return
        self.logging_in = True

        def done(_) -> None:
            self.logging_in = False
            self.login_asked_at = time.monotonic()  # if it did not work, ask again only after a while
            self.refresh_claude(schedule=False)
        self.background(proc.wait, done)

    def refresh_jam(self) -> None:
        def read():
            err = data.refresh_jam()
            self.connection.agy_answered(err)
            return err or data.refresh_models()
        self.background(read, self.after_refresh)

    def look_at_agy(self) -> None:
        """Every AGY_LOOK_MS: ask agy only when something about it has changed."""
        def look() -> None:
            if self.connection.agy_moved():
                self.connection.agy_answered(data.refresh_models())
        self.background(look, lambda _: self.root.after(AGY_LOOK_MS, self.look_at_agy))

    def refresh_models(self) -> None:
        def ask():
            err = data.refresh_models()
            self.connection.agy_answered(err)
            return err

        def done(err) -> None:
            if err:
                log.warning("agy models: %s", err)
            self.root.after(MODELS_RETRY_MS if err else MODELS_EVERY_MS, self.refresh_models)
            if not self.space:
                self.draw()
        self.background(ask, done)

    def after_refresh(self, err) -> None:
        self.status = err or ""
        if err:
            log.warning(err)
        if not self.space:
            self.draw()

    def call(self, fn) -> None:
        """From the tray thread: run fn on the Tk thread."""
        self.jobs.put((None, fn))

    def toggle(self) -> None:
        if self.root.state() == "withdrawn":
            self.root.deiconify()
            self.click_through(not self.open)
            self.settings["hidden"] = False
        else:
            self.root.withdraw()
            self.settings["hidden"] = True
        data.write_json(data.SETTINGS, self.settings)

    def show(self) -> None:
        if self.settings.get("hidden"):
            self.toggle()

    def flip_shown(self, quota: str) -> None:
        """From the tray thread. Changed at once so the menu's tick is right; saved on the Tk thread."""
        hide = set(self.settings.get("hide", [])) ^ {quota}
        if self.can_flip(quota):
            self.settings["hide"] = sorted(hide)
            self.call(self.save_and_draw)

    def can_flip(self, quota: str) -> bool:
        """At least one stays: of those to be seen, and of all."""
        return not self.shown(quota) or self.connected() != [quota] and sum(map(self.shown, watch.NAMES)) > 1

    def theme_choice(self) -> str:
        choice = self.settings.get("theme")
        return choice if choice in theme.CHOICES else "system"

    def pick_theme(self, choice: str) -> None:
        self.settings["theme"] = choice
        self.call(self.save_and_draw)

    def opacity(self) -> int:
        return opacity.valid(self.settings.get("opacity"))

    def set_opacity(self, value: int, save: bool) -> None:
        """Seen at once; written to disk when the slider is let go."""
        self.settings["opacity"] = value
        self.apply_alpha()
        if save:
            data.write_json(data.SETTINGS, self.settings)

    def show_opacity(self) -> None:
        if self.opacity_window:
            self.opacity_window.focus()
            return
        self.set_open(False)  # the open panel is always solid, so nothing would be seen to change
        self.opacity_window = opacity.OpacityWindow(self)

    def apply_alpha(self) -> None:
        idle = self.opacity() / 100
        self.root.attributes("-alpha", max(idle, ALPHA_OPEN) if self.open else idle)

    def flip_alerts(self) -> None:
        self.settings["alerts"] = not self.settings.get("alerts", True)
        self.call(self.save_and_draw)

    def save_and_draw(self) -> None:
        data.write_json(data.SETTINGS, self.settings)
        self.apply_alpha()
        self.draw()

    def quit(self) -> None:
        self.root.destroy()


# ---- tray --------------------------------------------------------------------------------------

def tray_image():
    # the taskbar has its own light or dark mode, so the track is a see-through grey that suits both
    return ring.ring(64, 11, 0.75, theme.DARK.gemini, (142, 142, 147, 110), (0, 0, 0, 0))


def run_tray(w: Widget):
    import pystray

    from . import autostart

    def ring_item(quota: str):
        return pystray.MenuItem(lambda it: watch.NAMES[quota] + (" (연결 안 됨)" if w.states[quota] == OFF else ""),
                                lambda i, it: w.flip_shown(quota),
                                checked=lambda it: w.shown(quota),
                                enabled=lambda it: w.can_flip(quota))

    def theme_item(choice: str):
        return pystray.MenuItem(theme.CHOICES[choice], lambda i, it: w.pick_theme(choice),
                                checked=lambda it: w.theme_choice() == choice, radio=True)

    menu = pystray.Menu(
        pystray.MenuItem("위젯 보이기/숨기기", lambda i, it: w.call(w.toggle), default=True),
        pystray.MenuItem("상세 보기 열기/닫기", lambda i, it: w.call(lambda: w.set_open(not w.open))),
        pystray.MenuItem("Claude 지금 갱신", lambda i, it: w.call(lambda: w.refresh_claude(schedule=False))),
        pystray.MenuItem("Claude 다시 로그인…", lambda i, it: w.call(w.start_login)),
        pystray.MenuItem("Gemini 지금 갱신", lambda i, it: w.call(w.refresh_jam)),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("표시할 항목", pystray.Menu(*map(ring_item, watch.NAMES))),
        pystray.MenuItem("테마", pystray.Menu(*map(theme_item, theme.CHOICES))),
        pystray.MenuItem("불투명도 조절…", lambda i, it: w.call(w.show_opacity)),
        pystray.MenuItem("부족하거나 다시 차면 알림", lambda i, it: w.flip_alerts(),
                         checked=lambda it: w.settings.get("alerts", True)),
        pystray.MenuItem("Windows 시작 시 자동 실행", lambda i, it: autostart.set(not autostart.get()),
                         checked=lambda it: autostart.get()),
        pystray.MenuItem("종료", lambda i, it: (i.stop(), w.call(w.quit))),
    )
    icon = pystray.Icon("ai-battery", tray_image(), APP_NAME, menu)


    def ready(i) -> None:
        i.visible = True
        w.refresh_menu = i.update_menu
        i.update_menu()
        w.notify = i.notify  # only once the icon is up, or the first alert would be lost

    icon.run_detached(ready)
    return icon


_show_event = None  # set by a second start (from the Start menu) to bring a hidden widget back


def single_instance() -> bool:
    global _show_event
    if os.name != "nt":
        return True
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateEventW.restype = wintypes.HANDLE
    k.CreateEventW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
    _show_event = k.CreateEventW(None, False, False, "Local\\ai-battery-show")
    k.CreateMutexW(None, False, "Local\\ai-battery-widget")
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


def ask_to_show() -> None:
    if _show_event:
        ctypes.windll.kernel32.SetEvent(wintypes.HANDLE(_show_event))


def show_asked() -> bool:
    return bool(_show_event) and ctypes.windll.kernel32.WaitForSingleObject(wintypes.HANDLE(_show_event), 0) == 0


def main() -> int:
    from . import autostart
    by_windows = autostart.FLAG in sys.argv
    logging.basicConfig(filename=str(data.HOME / "ai-battery.log"), level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")
    if not single_instance():
        log.info("already running; this copy exits")
        if not by_windows:
            ask_to_show()
        return 0
    # An uncaught error anywhere ends up in the log, so a closed widget tells why. If the log ends with
    # "started" and no "stopped", the process was killed from outside (Task Manager, a parent process
    # that took its children down, sign-out) rather than crashing.
    sys.excepthook = lambda t, e, tb: log.critical("uncaught error", exc_info=(t, e, tb))
    threading.excepthook = lambda a: log.critical("uncaught error in %s", a.thread.name if a.thread else "?",
                                                  exc_info=(a.exc_type, a.exc_value, a.exc_traceback))
    log.info("started (pid %s, parent %s)", os.getpid(), os.getppid())
    w = Widget()
    w.root.report_callback_exception = lambda t, e, tb: log.error("error in a Tk callback", exc_info=(t, e, tb))
    if not by_windows:  # you started it, so let it be seen
        w.show()
    icon = run_tray(w)
    try:
        w.root.mainloop()
    finally:
        icon.stop()
        log.info("stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())

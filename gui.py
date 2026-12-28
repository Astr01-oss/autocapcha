# -*- coding: utf-8 -*-
"""Tkinter-интерфейс Captcha Bot (красно-чёрная тема, без рамки Windows)."""

import queue
import tkinter as tk
from tkinter import ttk

import config
from logger import log
from hotkey import HotkeyManager
from bot_core import BotCore
from modes import MODES, get_mode_by_id, get_default_mode
from settings_store import load_settings, save_settings
from key_hold import KeyHoldWorker

try:
    from pynput import keyboard
    HAS_PYNPUT = True
except ImportError:
    HAS_PYNPUT = False


BG_DARK = "#0b0b0b"
BG_PANEL = "#121212"
BG_INPUT = "#1a1a1a"
BG_HOVER = "#242424"
RED_MAIN = "#d90429"
RED_BRIGHT = "#ef233c"
RED_DARK = "#5c0a14"
BORDER_COLOR = "#33080d"
TEXT_MAIN = "#f2f2f2"
TEXT_DIM = "#8a8a8a"
GREEN_OK = "#2ecc71"
ORANGE = "#f39c12"


HOTKEY_CHOICES = [
    "insert", "delete", "home", "end", "page_up", "page_down",
    "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8", "f9", "f10", "f11", "f12",
    "pause", "scroll_lock", "caps_lock", "num_lock", "print_screen",
    "a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m",
    "n", "o", "p", "q", "r", "s", "t", "u", "v", "w", "x", "y", "z",
]

BACKEND_CHOICES = [
    ("auto", "Авто (pydirectinput → pyautogui)"),
    ("pydirectinput", "pydirectinput (для игр)"),
    ("pyautogui", "pyautogui (обычные приложения)"),
]
BACKEND_LABEL_BY_ID = {bid: label for bid, label in BACKEND_CHOICES}
BACKEND_ID_BY_LABEL = {label: bid for bid, label in BACKEND_CHOICES}


class RegionSelector:
    def __init__(self, master, on_done):
        self.master = master
        self.on_done = on_done
        self.sw = master.winfo_screenwidth()
        self.sh = master.winfo_screenheight()

        self.top = tk.Toplevel(master)
        self.top.overrideredirect(True)
        self.top.attributes("-topmost", True)
        try:
            self.top.attributes("-alpha", 0.40)
        except Exception:
            pass
        self.top.geometry(f"{self.sw}x{self.sh}+0+0")

        self.canvas = tk.Canvas(
            self.top, bg="#000000", highlightthickness=0, cursor="crosshair"
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.create_text(
            self.sw // 2, 42,
            text="ВЫДЕЛИТЕ ОБЛАСТЬ МЫШЬЮ   •   ESC — ОТМЕНА",
            fill=RED_BRIGHT,
            font=("Segoe UI", 13, "bold"),
        )

        self.start_x = None
        self.start_y = None
        self.rect_id = None

        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_motion)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.top.bind("<Escape>", self._cancel)

        self.top.focus_force()
        try:
            self.top.grab_set()
        except Exception:
            pass

    def _on_press(self, e):
        self.start_x, self.start_y = e.x, e.y
        if self.rect_id is not None:
            self.canvas.delete(self.rect_id)
        self.rect_id = self.canvas.create_rectangle(
            e.x, e.y, e.x, e.y, outline=RED_BRIGHT, width=3
        )

    def _on_motion(self, e):
        if self.start_x is None or self.rect_id is None:
            return
        self.canvas.coords(self.rect_id, self.start_x, self.start_y, e.x, e.y)

    def _on_release(self, e):
        if self.start_x is None:
            self._cancel()
            return
        x1 = min(self.start_x, e.x)
        y1 = min(self.start_y, e.y)
        x2 = max(self.start_x, e.x)
        y2 = max(self.start_y, e.y)
        w = x2 - x1
        h = y2 - y1
        if w < 30 or h < 30:
            self._cancel()
            return
        rel = (
            x1 / float(self.sw),
            y1 / float(self.sh),
            w / float(self.sw),
            h / float(self.sh),
        )
        self._close()
        self.on_done(rel)

    def _cancel(self, event=None):
        self._close()

    def _close(self):
        try:
            self.top.grab_release()
        except Exception:
            pass
        try:
            self.top.destroy()
        except tk.TclError:
            pass


class SettingsGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Captcha Bot")
        self.root.configure(bg=BG_DARK)
        self.root.overrideredirect(True)

        w, h = 780, 860
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2)
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.root.minsize(640, 680)

        self.settings = load_settings()

        saved_mode = get_mode_by_id(self.settings.get("mode_id", ""))
        if saved_mode is None or not saved_mode.enabled or saved_mode.handler is None:
            self.settings["mode_id"] = get_default_mode().id

        self.bot = BotCore()
        self.hotkey_manager = HotkeyManager()

        self.hotkey_var = tk.StringVar(value=self.settings.get("hotkey", "insert"))
        self.debug_var = tk.BooleanVar(value=bool(config.DEBUG))
        self.mode_var = tk.StringVar(value=self.settings["mode_id"])
        self.key_hold_var = tk.BooleanVar(value=bool(config.KEY_HOLD_ENABLED))
        backend_id = self.settings.get("key_hold_backend", "auto")
        self.backend_var = tk.StringVar(
            value=BACKEND_LABEL_BY_ID.get(backend_id, BACKEND_LABEL_BY_ID["auto"])
        )
        self.status_var = tk.StringVar(value="ОСТАНОВЛЕН")
        self.region_var = tk.StringVar(value="")

        self._closing = False
        self._capturing = False
        self._capture_listener = None
        self._queue = queue.Queue()
        self._last_running = False
        self.mode_radios = {}
        self._test_worker = None
        self._minimized = False

        self._drag_x = 0
        self._drag_y = 0

        self._setup_styles()
        self._build_ui()
        self._setup_logging()
        self._setup_hotkey()
        self._refresh_region_label()
        self._update_key_hold_state()
        self._sync_running_state(False)
        self._poll_queue()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _setup_styles(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        self.root.option_add("*TCombobox*Listbox.background", BG_INPUT)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT_MAIN)
        self.root.option_add("*TCombobox*Listbox.selectBackground", RED_MAIN)
        self.root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
        self.root.option_add("*TCombobox*Listbox.font", ("Consolas", 9))

        style.configure(
            "Red.TCombobox",
            fieldbackground=BG_INPUT,
            background=BG_INPUT,
            foreground=TEXT_MAIN,
            arrowcolor=RED_BRIGHT,
            bordercolor=BORDER_COLOR,
            lightcolor=BG_INPUT,
            darkcolor=BG_INPUT,
            selectbackground=RED_DARK,
            selectforeground=TEXT_MAIN,
            padding=4,
        )
        style.map(
            "Red.TCombobox",
            fieldbackground=[("readonly", BG_INPUT), ("disabled", BG_PANEL)],
            foreground=[("readonly", TEXT_MAIN), ("disabled", TEXT_DIM)],
            background=[("readonly", BG_INPUT), ("disabled", BG_PANEL)],
            bordercolor=[("focus", RED_MAIN), ("hover", RED_MAIN)],
            arrowcolor=[("disabled", TEXT_DIM), ("hover", RED_BRIGHT)],
        )

        style.configure(
            "TButton",
            background=BG_INPUT,
            foreground=TEXT_MAIN,
            bordercolor=BORDER_COLOR,
            lightcolor=BG_INPUT,
            darkcolor=BG_INPUT,
            focuscolor=BG_INPUT,
            font=("Segoe UI", 9, "bold"),
            padding=(12, 6),
        )
        style.map(
            "TButton",
            background=[("active", BG_HOVER), ("disabled", BG_PANEL)],
            foreground=[("active", "#ffffff"), ("disabled", TEXT_DIM)],
            bordercolor=[("active", RED_MAIN), ("focus", RED_DARK)],
        )

        style.configure(
            "Primary.TButton",
            background=RED_MAIN,
            foreground="#ffffff",
            bordercolor=RED_BRIGHT,
            lightcolor=RED_MAIN,
            darkcolor=RED_MAIN,
            focuscolor=RED_MAIN,
            font=("Segoe UI", 9, "bold"),
            padding=(14, 7),
        )
        style.map(
            "Primary.TButton",
            background=[("active", RED_BRIGHT), ("pressed", RED_DARK),
                        ("disabled", "#3a0a0e")],
            foreground=[("active", "#ffffff"), ("disabled", "#777777")],
            bordercolor=[("active", "#ff4d6d")],
        )

        style.configure(
            "Stop.TButton",
            background=BG_INPUT,
            foreground="#ff6b6b",
            bordercolor=RED_DARK,
            lightcolor=BG_INPUT,
            darkcolor=BG_INPUT,
            font=("Segoe UI", 9, "bold"),
            padding=(14, 7),
        )
        style.map(
            "Stop.TButton",
            background=[("active", RED_DARK), ("disabled", BG_PANEL)],
            foreground=[("active", "#ffffff"), ("disabled", TEXT_DIM)],
            bordercolor=[("active", RED_MAIN)],
        )

        style.configure(
            "Title.TButton",
            background="#0f0f0f",
            foreground="#aaaaaa",
            bordercolor="#0f0f0f",
            lightcolor="#0f0f0f",
            darkcolor="#0f0f0f",
            font=("Segoe UI", 10, "bold"),
            padding=(8, 2),
        )
        style.map(
            "Title.TButton",
            background=[("active", "#222222")],
            foreground=[("active", "#ffffff")],
        )

        style.configure(
            "TitleClose.TButton",
            background="#0f0f0f",
            foreground="#aaaaaa",
            bordercolor="#0f0f0f",
            lightcolor="#0f0f0f",
            darkcolor="#0f0f0f",
            font=("Segoe UI", 10, "bold"),
            padding=(8, 2),
        )
        style.map(
            "TitleClose.TButton",
            background=[("active", RED_MAIN)],
            foreground=[("active", "#ffffff")],
        )

        style.configure(
            "Red.TCheckbutton",
            background=BG_PANEL,
            foreground=TEXT_MAIN,
            focuscolor=BG_PANEL,
            font=("Segoe UI", 9),
            padding=2,
        )
        style.map(
            "Red.TCheckbutton",
            background=[("active", BG_PANEL)],
            foreground=[("active", "#ffffff"), ("disabled", TEXT_DIM)],
            indicatorcolor=[("selected", RED_BRIGHT), ("!selected", BG_INPUT)],
        )

        style.configure(
            "Red.TRadiobutton",
            background=BG_PANEL,
            foreground=TEXT_MAIN,
            focuscolor=BG_PANEL,
            font=("Segoe UI", 10, "bold"),
            padding=2,
        )
        style.map(
            "Red.TRadiobutton",
            background=[("active", BG_PANEL)],
            foreground=[("active", "#ffffff"), ("disabled", TEXT_DIM)],
            indicatorcolor=[("selected", RED_BRIGHT), ("!selected", BG_INPUT)],
        )

        style.configure(
            "Red.Vertical.TScrollbar",
            background="#3a0a0e",
            troughcolor=BG_DARK,
            bordercolor=BG_DARK,
            arrowcolor=RED_BRIGHT,
            darkcolor="#3a0a0e",
            lightcolor="#3a0a0e",
        )
        style.map(
            "Red.Vertical.TScrollbar",
            background=[("active", RED_MAIN)],
        )

    def _make_card(self, parent, title):
        outer = tk.Frame(
            parent, bg=BG_PANEL, highlightbackground=BORDER_COLOR,
            highlightthickness=1, bd=0
        )
        outer.pack(fill=tk.X, pady=(0, 10))

        header = tk.Frame(outer, bg=BG_PANEL)
        header.pack(fill=tk.X, padx=12, pady=(8, 4))

        bar = tk.Frame(header, bg=RED_MAIN, width=4, height=16)
        bar.pack(side=tk.LEFT, padx=(0, 8))
        bar.pack_propagate(False)

        tk.Label(
            header, text=title.upper(), bg=BG_PANEL, fg=RED_BRIGHT,
            font=("Segoe UI", 9, "bold")
        ).pack(side=tk.LEFT)

        body = tk.Frame(outer, bg=BG_PANEL)
        body.pack(fill=tk.BOTH, expand=True, padx=12, pady=(2, 10))
        return body

    def _build_ui(self):
        shell = tk.Frame(
            self.root, bg=BG_DARK, highlightbackground=RED_DARK,
            highlightthickness=1
        )
        shell.pack(fill=tk.BOTH, expand=True)

        title_bar = tk.Frame(shell, bg="#0f0f0f", height=36)
        title_bar.pack(fill=tk.X)
        title_bar.pack_propagate(False)

        accent = tk.Frame(title_bar, bg=RED_MAIN, width=6)
        accent.pack(side=tk.LEFT, fill=tk.Y)

        title_lbl = tk.Label(
            title_bar, text="  CAPTCHA BOT  //  CONTROL PANEL",
            bg="#0f0f0f", fg=TEXT_MAIN, font=("Consolas", 10, "bold")
        )
        title_lbl.pack(side=tk.LEFT, padx=6)

        ttk.Button(
            title_bar, text="✕", width=4, style="TitleClose.TButton",
            command=self._on_close
        ).pack(side=tk.RIGHT, padx=(0, 4), pady=4)
        ttk.Button(
            title_bar, text="—", width=4, style="Title.TButton",
            command=self._minimize
        ).pack(side=tk.RIGHT, padx=0, pady=4)

        for w in (title_bar, title_lbl):
            w.bind("<ButtonPress-1>", self._start_drag)
            w.bind("<B1-Motion>", self._on_drag)

        tk.Frame(shell, bg=RED_DARK, height=1).pack(fill=tk.X)

        main = tk.Frame(shell, bg=BG_DARK)
        main.pack(fill=tk.BOTH, expand=True, padx=14, pady=12)

        self._build_status_card(main)
        self._build_mode_card(main)
        self._build_region_card(main)
        self._build_settings_card(main)
        self._build_log_card(main)

    def _build_status_card(self, parent):
        body = self._make_card(parent, "Статус")

        row = tk.Frame(body, bg=BG_PANEL)
        row.pack(fill=tk.X)

        self.status_dot = tk.Label(
            row, text="●", bg=BG_PANEL, fg=RED_BRIGHT, font=("Segoe UI", 14)
        )
        self.status_dot.pack(side=tk.LEFT, padx=(0, 6))

        self.status_label = tk.Label(
            row, textvariable=self.status_var,
            bg=BG_PANEL, fg=RED_BRIGHT,
            font=("Consolas", 12, "bold")
        )
        self.status_label.pack(side=tk.LEFT)

        btn_row = tk.Frame(body, bg=BG_PANEL)
        btn_row.pack(fill=tk.X, pady=(10, 0))

        self.start_btn = ttk.Button(
            btn_row, text="▶  ЗАПУСТИТЬ", style="Primary.TButton",
            command=self._start_bot
        )
        self.start_btn.pack(side=tk.LEFT, padx=(0, 8))

        self.stop_btn = ttk.Button(
            btn_row, text="■  ОСТАНОВИТЬ", style="Stop.TButton",
            command=self._stop_bot
        )
        self.stop_btn.pack(side=tk.LEFT)

    def _build_mode_card(self, parent):
        body = self._make_card(parent, "Функционал бота")

        for mode in MODES:
            rb_state = "normal" if mode.enabled else "disabled"
            rb = ttk.Radiobutton(
                body,
                text=mode.name,
                value=mode.id,
                variable=self.mode_var,
                command=self._on_mode_change,
                state=rb_state,
                style="Red.TRadiobutton",
            )
            rb.pack(anchor=tk.W, pady=(2, 0))
            self.mode_radios[mode.id] = rb

            desc = tk.Label(
                body, text=mode.description,
                bg=BG_PANEL, fg=TEXT_DIM, font=("Segoe UI", 8)
            )
            desc.pack(anchor=tk.W, padx=(24, 0), pady=(0, 2))

        tk.Frame(body, bg=BORDER_COLOR, height=1).pack(fill=tk.X, pady=(8, 8))

        self.key_hold_cb = ttk.Checkbutton(
            body,
            text=self._key_hold_label(),
            variable=self.key_hold_var,
            command=self._on_key_hold_change,
            style="Red.TCheckbutton",
        )
        self.key_hold_cb.pack(anchor=tk.W)

        backend_row = tk.Frame(body, bg=BG_PANEL)
        backend_row.pack(anchor=tk.W, padx=(24, 0), pady=(8, 0))

        tk.Label(
            backend_row, text="Способ ввода:", bg=BG_PANEL, fg=TEXT_MAIN,
            font=("Segoe UI", 9)
        ).pack(side=tk.LEFT)

        self.backend_combo = ttk.Combobox(
            backend_row,
            textvariable=self.backend_var,
            values=[label for _, label in BACKEND_CHOICES],
            state="readonly",
            width=34,
            style="Red.TCombobox",
        )
        self.backend_combo.pack(side=tk.LEFT, padx=(8, 0))
        self.backend_combo.bind("<<ComboboxSelected>>", self._on_backend_change)

        self.test_btn = ttk.Button(
            backend_row, text="🧪 Тест (3 с)", command=self._test_key
        )
        self.test_btn.pack(side=tk.LEFT, padx=(8, 0))

    def _key_hold_label(self):
        return (
            f"Непрерывно нажимать клавишу «{config.KEY_HOLD_KEY.upper()}» "
            f"({config.KEY_HOLD_PRESS_SEC:g} с нажатий → "
            f"{config.KEY_HOLD_RELEASE_SEC:g} с пауза)"
        )

    def _build_region_card(self, parent):
        body = self._make_card(parent, "Область экрана")

        tk.Label(
            body, textvariable=self.region_var,
            bg=BG_PANEL, fg="#ffb3ba", font=("Consolas", 9)
        ).pack(anchor=tk.W)

        row = tk.Frame(body, bg=BG_PANEL)
        row.pack(anchor=tk.W, pady=(8, 0))

        ttk.Button(
            row, text="🖱  Выбрать область...", style="Primary.TButton",
            command=self._select_region
        ).pack(side=tk.LEFT, padx=(0, 8))

        ttk.Button(
            row, text="Сбросить", command=self._reset_region
        ).pack(side=tk.LEFT)

    def _build_settings_card(self, parent):
        body = self._make_card(parent, "Настройки")

        row = tk.Frame(body, bg=BG_PANEL)
        row.pack(fill=tk.X)

        tk.Label(
            row, text="Горячая клавиша:", bg=BG_PANEL, fg=TEXT_MAIN,
            font=("Segoe UI", 9), width=18, anchor="w"
        ).pack(side=tk.LEFT)

        self.hotkey_combo = ttk.Combobox(
            row, textvariable=self.hotkey_var,
            values=HOTKEY_CHOICES, state="readonly", width=18,
            style="Red.TCombobox",
        )
        self.hotkey_combo.pack(side=tk.LEFT)
        self.hotkey_combo.bind("<<ComboboxSelected>>", self._on_hotkey_change)

        self.capture_btn = ttk.Button(
            row, text="⌨ Захватить", width=14,
            command=self._capture_hotkey,
            state="normal" if HAS_PYNPUT else "disabled",
        )
        self.capture_btn.pack(side=tk.LEFT, padx=(8, 0))

        tk.Frame(body, bg=BORDER_COLOR, height=1).pack(fill=tk.X, pady=(10, 8))

        ttk.Checkbutton(
            body,
            text="Показывать Debug-окно (что видит бот)",
            variable=self.debug_var,
            command=self._on_debug_change,
            style="Red.TCheckbutton",
        ).pack(anchor=tk.W)

    def _build_log_card(self, parent):
        body = self._make_card(parent, "Логи")

        toolbar = tk.Frame(body, bg=BG_PANEL)
        toolbar.pack(fill=tk.X, pady=(0, 6))

        ttk.Button(
            toolbar, text="Очистить", command=self._clear_logs
        ).pack(side=tk.RIGHT)

        log_frame = tk.Frame(
            body, bg=BG_DARK, highlightbackground=BORDER_COLOR,
            highlightthickness=1
        )
        log_frame.pack(fill=tk.BOTH, expand=True)

        self.log_text = tk.Text(
            log_frame, height=10, wrap=tk.WORD,
            bg=BG_DARK, fg="#dcdcdc",
            insertbackground=RED_BRIGHT,
            selectbackground=RED_DARK, selectforeground="#ffffff",
            font=("Consolas", 9), relief=tk.FLAT, bd=0,
            padx=8, pady=6
        )
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        sb = ttk.Scrollbar(
            log_frame, orient=tk.VERTICAL,
            command=self.log_text.yview,
            style="Red.Vertical.TScrollbar",
        )
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.log_text.configure(yscrollcommand=sb.set, state=tk.DISABLED)

    def _start_drag(self, event):
        self._drag_x = event.x_root - self.root.winfo_x()
        self._drag_y = event.y_root - self.root.winfo_y()

    def _on_drag(self, event):
        x = event.x_root - self._drag_x
        y = event.y_root - self._drag_y
        self.root.geometry(f"+{x}+{y}")

    def _minimize(self):
        self._minimized = True
        try:
            self.root.overrideredirect(False)
            self.root.iconify()
        except Exception:
            pass

    def _restore_border_if_needed(self):
        if not self._minimized:
            return
        try:
            if self.root.state() == "normal":
                self._minimized = False
                self.root.after(10, lambda: self.root.overrideredirect(True))
        except Exception:
            pass

    def _poll_queue(self):
        if self._closing:
            return

        self._restore_border_if_needed()

        try:
            while True:
                kind, data = self._queue.get_nowait()
                if kind == "log":
                    self._do_append_log(data)
                elif kind == "toggle":
                    self._do_toggle_bot()
                elif kind == "hotkey":
                    self._do_apply_hotkey(data)
        except queue.Empty:
            pass

        running = self.bot.is_running()
        if running != self._last_running:
            self._last_running = running
            self._sync_running_state(running)

        self.root.after(50, self._poll_queue)

    def _sync_running_state(self, running):
        if running:
            self._set_mode_radios_enabled(False)
            self.status_var.set("РАБОТАЕТ")
            self.status_label.configure(fg=GREEN_OK)
            self.status_dot.configure(fg=GREEN_OK)
        else:
            self._set_mode_radios_enabled(True)
            self.status_var.set("ОСТАНОВЛЕН")
            self.status_label.configure(fg=RED_BRIGHT)
            self.status_dot.configure(fg=RED_BRIGHT)

    def _set_mode_radios_enabled(self, enable):
        for mode_id, rb in self.mode_radios.items():
            mode = get_mode_by_id(mode_id)
            if mode and mode.enabled:
                rb.configure(state="normal" if enable else "disabled")

    def _update_key_hold_state(self):
        mode = get_mode_by_id(self.mode_var.get())
        supports = bool(mode and mode.enabled and mode.supports_key_hold)
        state = "normal" if supports else "disabled"
        self.key_hold_cb.configure(state=state)
        self.backend_combo.configure(state="readonly" if supports else "disabled")
        self.test_btn.configure(state=state)

    def _setup_logging(self):
        for line in log.get_history():
            self._do_append_log(line)
        log.add_callback(self._on_log_line)

    def _on_log_line(self, line):
        self._queue.put(("log", line))

    def _do_append_log(self, line):
        try:
            self.log_text.configure(state=tk.NORMAL)
            self.log_text.insert(tk.END, line + "\n")
            self.log_text.see(tk.END)
            self.log_text.configure(state=tk.DISABLED)
        except tk.TclError:
            pass

    def _clear_logs(self):
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.delete("1.0", tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def _setup_hotkey(self):
        if not HAS_PYNPUT:
            log.log("[hotkey] pynput не установлен — горячая клавиша не работает")
            return
        self.hotkey_manager.set_callback(self._on_hotkey_pressed)
        self.hotkey_manager.set_hotkey(self.hotkey_var.get())

    def _on_hotkey_pressed(self):
        self._queue.put(("toggle", None))

    def _on_hotkey_change(self, event=None):
        name = self.hotkey_var.get()
        self.hotkey_manager.set_hotkey(name)
        log.log(f"[hotkey] Горячая клавиша: {name}")
        self._save()

    def _capture_hotkey(self):
        if not HAS_PYNPUT or self._capturing:
            return
        self._capturing = True
        self.hotkey_manager.stop()
        log.log("[hotkey] Нажмите любую клавишу для установки...")

        def on_press(key):
            try:
                name = HotkeyManager._key_to_name(key)
            except Exception:
                return False
            self._queue.put(("hotkey", name))
            return False

        try:
            self._capture_listener = keyboard.Listener(on_press=on_press)
            self._capture_listener.daemon = True
            self._capture_listener.start()
        except Exception as e:
            self._capturing = False
            log.log(f"[hotkey] Ошибка захвата: {e}")

    def _do_apply_hotkey(self, name):
        self._capturing = False
        self.hotkey_var.set(name)
        self.hotkey_manager.set_hotkey(name)
        log.log(f"[hotkey] Установлена клавиша: {name}")
        self._save()

    def _on_mode_change(self):
        mode = get_mode_by_id(self.mode_var.get())
        if mode is None:
            return
        if not mode.enabled:
            log.log(f"[mode] Функционал '{mode.name}' недоступен")
            return
        log.log(f"[mode] Выбран функционал: {mode.name}")
        self._update_key_hold_state()
        self._save()

    def _on_key_hold_change(self):
        config.KEY_HOLD_ENABLED = bool(self.key_hold_var.get())
        log.log(
            "[settings] Цикл нажатий клавиши: "
            + ("вкл" if config.KEY_HOLD_ENABLED else "выкл")
        )
        self._save()

    def _get_backend_id(self):
        label = self.backend_var.get()
        return BACKEND_ID_BY_LABEL.get(label, "auto")

    def _on_backend_change(self, event=None):
        backend = self._get_backend_id()
        config.KEY_HOLD_BACKEND = backend
        log.log(f"[settings] Способ ввода клавиши: {backend}")
        self._save()

    def _test_key(self):
        if self._test_worker is not None and self._test_worker.is_running():
            log.log("[test] Тест уже выполняется")
            return

        backend = self._get_backend_id()
        key = config.KEY_HOLD_KEY
        log.log(
            f"[test] Через 2 сек начнётся тест: 3 с нажатий «{key.upper()}» "
            f"(backend={backend}). Переключитесь в окно-приёмник."
        )
        self.root.after(2000, lambda: self._run_test(backend, key))

    def _run_test(self, backend, key):
        worker = KeyHoldWorker(
            key=key,
            press_sec=3.0,
            release_sec=0.3,
            interval=config.KEY_HOLD_INTERVAL,
            backend=backend,
        )
        self._test_worker = worker
        worker.start()
        self.root.after(3800, self._stop_test)

    def _stop_test(self):
        if self._test_worker is not None:
            try:
                self._test_worker.stop()
            except Exception:
                pass
            self._test_worker = None
            log.log("[test] Тест завершён")

    def _refresh_region_label(self):
        l, t, w, h = config.SEARCH_REGION_REL
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        px_l = int(l * sw)
        px_t = int(t * sh)
        px_w = int(w * sw)
        px_h = int(h * sh)
        self.region_var.set(
            f"L {l*100:.0f}%  T {t*100:.0f}%  W {w*100:.0f}%  H {h*100:.0f}%   "
            f"({px_l}×{px_t} → {px_w}×{px_h} px, экран {sw}×{sh})"
        )

    def _select_region(self):
        log.log("[region] Открыт выбор области. Выделите прямоугольник мышью.")
        RegionSelector(self.root, self._on_region_selected)

    def _on_region_selected(self, rel):
        l, t, w, h = rel
        l = round(min(max(l, 0.0), 1.0), 3)
        t = round(min(max(t, 0.0), 1.0), 3)
        w = round(min(max(w, 0.02), 1.0 - l), 3)
        h = round(min(max(h, 0.02), 1.0 - t), 3)
        config.SEARCH_REGION_REL = (l, t, w, h)
        self._refresh_region_label()
        log.log(
            f"[region] Новая область: L {l*100:.1f}%  T {t*100:.1f}%  "
            f"W {w*100:.1f}%  H {h*100:.1f}%"
        )
        self._save()

    def _reset_region(self):
        config.SEARCH_REGION_REL = tuple(config.DEFAULT_SEARCH_REGION_REL)
        self._refresh_region_label()
        log.log("[region] Область сброшена к значениям по умолчанию")
        self._save()

    def _collect_settings(self):
        return {
            "debug": bool(self.debug_var.get()),
            "hotkey": self.hotkey_var.get(),
            "mode_id": self.mode_var.get(),
            "key_hold_enabled": bool(self.key_hold_var.get()),
            "key_hold_backend": self._get_backend_id(),
            "search_region_rel": list(config.SEARCH_REGION_REL),
        }

    def _save(self):
        self.settings = self._collect_settings()
        save_settings(self.settings)

    def _do_toggle_bot(self):
        if self._closing:
            return
        if self.bot.is_running():
            self._stop_bot()
        else:
            self._start_bot()

    def _start_bot(self):
        if self.bot.is_running():
            return

        mode_id = self.mode_var.get()
        mode = get_mode_by_id(mode_id)
        if mode is None:
            log.log(f"[!] Неизвестный режим: {mode_id}")
            return
        if not mode.enabled or mode.handler is None:
            log.log(f"[!] Функционал '{mode.name}' в разработке — запуск невозможен")
            return

        config.DEBUG = bool(self.debug_var.get())
        config.KEY_HOLD_ENABLED = bool(self.key_hold_var.get())
        config.KEY_HOLD_BACKEND = self._get_backend_id()
        self._save()
        self.bot.start(mode_id=mode_id)

    def _stop_bot(self):
        if not self.bot.is_running():
            return
        self.status_var.set("ОСТАНОВКА...")
        self.status_label.configure(fg=ORANGE)
        self.status_dot.configure(fg=ORANGE)
        self.root.update_idletasks()
        self.bot.stop()

    def _on_debug_change(self):
        config.DEBUG = bool(self.debug_var.get())
        log.log(f"[settings] Debug-окно: {'вкл' if config.DEBUG else 'выкл'}")
        self._save()

    def _on_close(self):
        if self._closing:
            return
        self._closing = True
        try:
            if self._test_worker is not None:
                self._test_worker.stop()
        except Exception:
            pass
        try:
            if self.bot.is_running():
                self.bot.stop()
        except Exception:
            pass
        try:
            self.hotkey_manager.stop()
        except Exception:
            pass
        if self._capture_listener is not None:
            try:
                self._capture_listener.stop()
            except Exception:
                pass
        log.remove_callback(self._on_log_line)
        try:
            self.root.destroy()
        except tk.TclError:
            pass


def run_gui():
    root = tk.Tk()
    SettingsGUI(root)
    root.mainloop()
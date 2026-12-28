# -*- coding: utf-8 -*-
"""Цикл непрерывного нажатия клавиши с выбором backend'а."""

import threading
import time
import config
from logger import log


def _resolve_backend(preferred):
    preferred = (preferred or "auto").lower()

    if preferred in ("pydirectinput", "auto"):
        try:
            import pydirectinput  # noqa
            return "pydirectinput"
        except ImportError:
            if preferred == "pydirectinput":
                log.log("[keyhold] pydirectinput не установлен. Fallback на pyautogui.")
    if preferred in ("pyautogui", "auto"):
        try:
            import pyautogui  # noqa
            return "pyautogui"
        except ImportError:
            log.log("[keyhold] pyautogui не установлен.")
    return None


def _configure_backend(name):
    if name == "pydirectinput":
        import pydirectinput
        pydirectinput.PAUSE = 0.0
        pydirectinput.FAILSAFE = True
    elif name == "pyautogui":
        import pyautogui
        pyautogui.PAUSE = 0.0
        pyautogui.FAILSAFE = True


def _send_press(backend, key):
    if backend == "pydirectinput":
        import pydirectinput
        pydirectinput.press(key)
    elif backend == "pyautogui":
        import pyautogui
        pyautogui.press(key)


class KeyHoldWorker:
    def __init__(self, key="e", press_sec=7.0, release_sec=7.0,
                 interval=None, backend=None, name="KeyHold"):
        self.key = key
        self.press_sec = float(press_sec)
        self.release_sec = float(release_sec)
        if interval is None:
            interval = getattr(config, "KEY_HOLD_INTERVAL", 0.05)
        self.interval = max(0.01, float(interval))
        if backend is None:
            backend = getattr(config, "KEY_HOLD_BACKEND", "auto")
        self.backend = _resolve_backend(backend)
        self._name = name
        self._stop = threading.Event()
        self._paused = threading.Event()
        self._lock = threading.Lock()
        self.thread = None

    def is_running(self):
        t = self.thread
        return t is not None and t.is_alive()

    def start(self):
        if self.backend is None:
            log.log("[keyhold] Нет доступного backend'а — нажатия невозможны")
            return
        _configure_backend(self.backend)

        with self._lock:
            if self.is_running():
                return
            self._stop.clear()
            self._paused.clear()
            self.thread = threading.Thread(
                target=self._run, daemon=True, name=self._name
            )
            self.thread.start()
        log.log(
            f"[keyhold] Старт: «{self.key.upper()}» — "
            f"нажатия {self.press_sec:g} с, пауза {self.release_sec:g} с, "
            f"интервал {self.interval * 1000:.0f} мс, backend={self.backend}"
        )

    def stop(self):
        self._stop.set()
        t = self.thread
        if t is not None:
            t.join(timeout=2.0)
        self.thread = None
        log.log("[keyhold] Остановлен")

    def pause(self):
        self._paused.set()

    def resume(self):
        self._paused.clear()

    def _run(self):
        try:
            while not self._stop.is_set():
                if self._paused.is_set():
                    if self._stop.wait(0.05):
                        break
                    continue

                end = time.time() + self.press_sec
                while time.time() < end and not self._stop.is_set():
                    if self._paused.is_set():
                        break
                    try:
                        _send_press(self.backend, self.key)
                    except Exception as e:
                        log.log(f"[keyhold] Ошибка press ({self.backend}): {e}")
                        if self._stop.wait(0.5):
                            break
                        continue
                    remaining = end - time.time()
                    if remaining <= 0:
                        break
                    if self._stop.wait(min(self.interval, remaining)):
                        break

                if self._stop.is_set():
                    break
                if self._paused.is_set():
                    continue

                end = time.time() + self.release_sec
                while time.time() < end and not self._stop.is_set():
                    if self._paused.is_set():
                        break
                    if self._stop.wait(0.05):
                        break
        finally:
            pass
# -*- coding: utf-8 -*-
"""Глобальная горячая клавиша."""

from pynput import keyboard
from logger import log


class HotkeyManager:
    def __init__(self):
        self._listener = None
        self._callback = None
        self._hotkey = None
        self._running = False

    def set_hotkey(self, hotkey_name):
        self._hotkey = (hotkey_name or "").lower().strip() or None
        self._restart()

    def set_callback(self, callback):
        self._callback = callback
        self._restart()

    def _restart(self):
        self.stop()
        if self._hotkey and self._callback:
            self.start()

    def start(self):
        if self._running:
            return
        try:
            self._listener = keyboard.Listener(on_press=self._on_press)
            self._listener.daemon = True
            self._listener.start()
            self._running = True
            log.log(f"[hotkey] Слушатель запущен (клавиша: {self._hotkey})")
        except Exception as e:
            log.log(f"[hotkey] Не удалось запустить: {e}")
            self._running = False

    def stop(self):
        if self._listener:
            try:
                self._listener.stop()
            except Exception:
                pass
            self._listener = None
        self._running = False

    def _on_press(self, key):
        if not self._hotkey or not self._callback:
            return
        try:
            name = self._key_to_name(key)
            if name == self._hotkey:
                self._callback()
        except Exception as e:
            log.log(f"[hotkey] Ошибка callback: {e}")

    @staticmethod
    def _key_to_name(key):
        name = getattr(key, "name", None)
        if name:
            return name.lower()
        char = getattr(key, "char", None)
        if char:
            return char.lower()
        return str(key).lower().replace("key.", "")
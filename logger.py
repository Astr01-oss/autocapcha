# -*- coding: utf-8 -*-
"""Потокобезопасный логгер с буфером и подписчиками."""

import sys
import threading
from collections import deque
from datetime import datetime


class BotLogger:
    def __init__(self, max_size=2000):
        self._lock = threading.Lock()
        self._buffer = deque(maxlen=max_size)
        self._callbacks = []

    def add_callback(self, cb):
        with self._lock:
            if cb not in self._callbacks:
                self._callbacks.append(cb)

    def remove_callback(self, cb):
        with self._lock:
            if cb in self._callbacks:
                self._callbacks.remove(cb)

    def log(self, msg):
        ts = datetime.now().strftime("%H:%M:%S")
        line = f"[{ts}] {msg}"
        with self._lock:
            self._buffer.append(line)
            callbacks = list(self._callbacks)

        # В windowed-режиме PyInstaller sys.stdout может быть None
        if sys.stdout is not None:
            try:
                print(line)
            except Exception:
                pass

        for cb in callbacks:
            try:
                cb(line)
            except Exception:
                pass

    def get_history(self):
        with self._lock:
            return list(self._buffer)


log = BotLogger()
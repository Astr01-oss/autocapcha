# -*- coding: utf-8 -*-
"""Сохранение/загрузка настроек в settings.json рядом с exe или скриптом."""

import os
import sys
import json
import config


def get_app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


SETTINGS_PATH = os.path.join(get_app_dir(), "settings.json")

_VALID_BACKENDS = ("auto", "pydirectinput", "pyautogui")


def _defaults():
    return {
        "debug": bool(config.DEBUG),
        "hotkey": "insert",
        "mode_id": "fishing_pickaxe",
        "key_hold_enabled": bool(config.KEY_HOLD_ENABLED),
        "key_hold_backend": getattr(config, "KEY_HOLD_BACKEND", "auto"),
        "search_region_rel": list(config.DEFAULT_SEARCH_REGION_REL),
    }


def _validate(data):
    reg = data.get("search_region_rel")
    ok = isinstance(reg, (list, tuple)) and len(reg) == 4
    if ok:
        try:
            l, t, w, h = [float(x) for x in reg]
        except Exception:
            ok = False
    if not ok:
        l, t, w, h = config.DEFAULT_SEARCH_REGION_REL
    else:
        l = min(max(l, 0.0), 1.0)
        t = min(max(t, 0.0), 1.0)
        w = min(max(w, 0.02), 1.0 - l)
        h = min(max(h, 0.02), 1.0 - t)
    data["search_region_rel"] = [l, t, w, h]

    data["debug"] = bool(data.get("debug", True))
    data["key_hold_enabled"] = bool(data.get("key_hold_enabled", True))
    if not isinstance(data.get("hotkey"), str) or not data["hotkey"].strip():
        data["hotkey"] = "insert"
    if not isinstance(data.get("mode_id"), str) or not data["mode_id"]:
        data["mode_id"] = "fishing_pickaxe"
    if data.get("key_hold_backend") not in _VALID_BACKENDS:
        data["key_hold_backend"] = "auto"


def _apply(data):
    config.DEBUG = bool(data["debug"])
    config.SEARCH_REGION_REL = tuple(float(x) for x in data["search_region_rel"])
    config.KEY_HOLD_ENABLED = bool(data["key_hold_enabled"])
    config.KEY_HOLD_BACKEND = str(data["key_hold_backend"])


def load_settings():
    data = _defaults()
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
            saved = json.load(f)
        if isinstance(saved, dict):
            for k in list(data.keys()):
                if k in saved:
                    data[k] = saved[k]
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        pass
    _validate(data)
    _apply(data)
    return data


def save_settings(data):
    try:
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except OSError as e:
        try:
            print(f"[settings] Не удалось сохранить {SETTINGS_PATH}: {e}")
        except Exception:
            pass
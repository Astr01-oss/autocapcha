# -*- coding: utf-8 -*-
"""
Окно отладки: показывает, что видит бот.
TARGET — зелёный, FALLBACK — оранжевый.

Исключение из screen capture через Windows API:
  SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)  — Win10 2004+
  Окно видно на экране, но НЕ попадает в скриншоты (mss/BitBlt/PrintWindow).
  Убирает «эффект зазеркалья»: бот видит только настоящий экран.
"""

import ctypes
import sys
import cv2
import numpy as np
import config

# Windows: константы SetWindowDisplayAffinity
_WDA_NONE = 0x00000000
_WDA_MONITOR = 0x00000001
_WDA_EXCLUDEFROMCAPTURE = 0x00000011  # Windows 10 2004+ (build 19041)

DEBUG_WINDOW_NAME = "Captcha Bot Debug"

# Состояние исключения:
#   "unknown"     — ещё не пробовали (окно не создано)
#   "excluded"    — WDA_EXCLUDEFROMCAPTURE применено (лучший режим)
#   "failed"      — API не сработал (нужен Win10 2004+)
#   "unsupported" — не Windows
_exclusion_state = "unknown"


def _setup_window_exclusion():
    """
    Попытаться исключить окно отладки из screen capture.
    Вызывается после каждого imshow, пока окно не найдено или не применено.
    """
    global _exclusion_state
    if _exclusion_state in ("excluded", "failed", "unsupported"):
        return

    if not sys.platform.startswith("win"):
        _exclusion_state = "unsupported"
        return

    try:
        user32 = ctypes.windll.user32
        # Явно задаём argtypes, чтобы HWND корректно работал на 64-bit Python
        from ctypes import wintypes
        user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        user32.FindWindowW.restype = wintypes.HWND
        user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
        user32.SetWindowDisplayAffinity.restype = wintypes.BOOL

        hwnd = user32.FindWindowW(None, DEBUG_WINDOW_NAME)
        if not hwnd:
            return  # окно ещё не создано — попробуем на следующей итерации

        ok = user32.SetWindowDisplayAffinity(hwnd, _WDA_EXCLUDEFROMCAPTURE)
        if ok:
            _exclusion_state = "excluded"
            print("[debug] OK: окно отладки исключено из screen capture "
                  "(WDA_EXCLUDEFROMCAPTURE). Зеркало отключено.")
        else:
            _exclusion_state = "failed"
            print("[debug] ВНИМАНИЕ: SetWindowDisplayAffinity не сработал "
                  "(нужен Windows 10 2004+ / build 19041+). "
                  "Окно отладки будет появляться в скриншотах (эффект зеркала). "
                  "Рекомендуется установить DEBUG=False в config.py.")
    except Exception as e:
        _exclusion_state = "failed"
        print(f"[debug] Ошибка при установке исключения: {e}")


def _exclusion_label():
    return {
        "unknown": "pending",
        "excluded": "excluded from capture ✓",
        "failed": "MIRROR (WDA failed — set DEBUG=False)",
        "unsupported": "not Windows",
    }.get(_exclusion_state, "?")


def draw_debug(frame_bgr, analysis, region_offset=(0, 0)):
    vis = frame_bgr.copy()
    H, W = vis.shape[:2]

    # Окно капчи (синяя)
    if analysis.get("modal_rect"):
        mx, my, mw, mh = analysis["modal_rect"]
        cv2.rectangle(vis, (mx, my), (mx + mw, my + mh), (255, 128, 0), 2)
        cv2.putText(vis, "MODAL", (mx + 4, my + 18),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 128, 0), 1)

    # Задача (жёлтая)
    if analysis.get("task_rect"):
        tx, ty, tw, th = analysis["task_rect"]
        cv2.rectangle(vis, (tx, ty), (tx + tw, ty + th), (0, 255, 255), 2)
        cv2.putText(vis, "TASK", (tx + 4, max(15, ty - 5)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1)

    # Варианты: TARGET зелёный, FALLBACK оранжевый
    for opt in analysis.get("options", []):
        ox, oy, ow, oh = opt["rect"]
        cx, cy = opt["center"]
        txt = opt.get("text", "?")
        is_target = analysis.get("target") is opt
        is_fallback = analysis.get("fallback_target") is opt

        if is_target:
            color, thickness, label = (0, 255, 0), 2, "TARGET"
        elif is_fallback:
            color, thickness, label = (0, 165, 255), 2, "FALLBACK"
        else:
            color, thickness, label = (200, 200, 200), 1, None

        cv2.rectangle(vis, (ox, oy), (ox + ow, oy + oh), color, thickness)
        cv2.circle(vis, (cx, cy), 4, color, -1)
        cv2.putText(vis, f"[{txt}]", (ox + 6, cy + 5),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)
        if label:
            cv2.putText(vis, label, (ox + 6, oy - 4),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)

    # «Ответить» (красная)
    if analysis.get("confirm_rect"):
        bx, by, bw, bh = analysis["confirm_rect"]
        cv2.rectangle(vis, (bx, by), (bx + bw, by + bh), (0, 0, 255), 2)
        cv2.putText(vis, "CONFIRM", (bx + 4, by - 5),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)

    # Нижняя информационная панель (4 строки)
    panel_h = 120
    panel = np.zeros((panel_h, W, 3), dtype=np.uint8)
    status = analysis.get("status", "-")
    task_text = analysis.get("task_text", "")
    answer = analysis.get("answer", None)
    opt_vals = [o.get("text", "") for o in analysis.get("options", [])]
    ox, oy = region_offset

    lines = [
        f"Status: {status}   |   Frame: {W}x{H}   |   Region offset: ({ox}, {oy})",
        f"OCR task: {task_text}",
        f"Answer: {answer if answer is not None else '-'}   |   Options: {opt_vals}",
        f"Capture exclusion: {_exclusion_label()}",
    ]
    colors = [
        (255, 255, 255),
        (0, 255, 255),
        (0, 255, 0),
        (180, 180, 180) if _exclusion_state != "failed" else (0, 128, 255),
    ]
    for i, (line, col) in enumerate(zip(lines, colors)):
        cv2.putText(panel, line, (8, 25 + i * 28),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, col, 1)

    combined = np.vstack([vis, panel])

    if combined.shape[1] > config.DEBUG_MAX_WIDTH:
        scale = config.DEBUG_MAX_WIDTH / float(combined.shape[1])
        combined = cv2.resize(combined, None, fx=scale, fy=scale)

    cv2.imshow(DEBUG_WINDOW_NAME, combined)

    # После первого imshow HWND уже создан — пытаемся применить исключение.
    # Если окно ещё не готово, _setup_window_exclusion вернётся без изменений
    # и попробует снова на следующей итерации.
    _setup_window_exclusion()

    key = cv2.waitKey(1) & 0xFF
    return key
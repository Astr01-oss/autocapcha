# -*- coding: utf-8 -*-
"""
Офлайн-тест на статичном скриншоте.
Дополнительно включает OCR_DEBUG в ocr_engine для детального лога.
"""

import cv2

# Включаем debug-лог OCR до импорта движка
import ocr_engine
ocr_engine.OCR_DEBUG = True

from captcha_detector import analyze_frame

img = cv2.imread("screenshot.png")
assert img is not None, "Положи screenshot.png рядом со скриптом"

analysis = analyze_frame(img)

print("=" * 60)
print(f"found        : {analysis['found']}")
print(f"confirm_rect : {analysis['confirm_rect']}")
print(f"task_rect    : {analysis['task_rect']}")
print(f"modal_rect   : {analysis['modal_rect']}")
print(f"task_text    : {analysis['task_text']!r}")
print(f"answer       : {analysis['answer']}")
print(f"status       : {analysis['status']}")

print("\n--- Projection debug ---")
print(f"_debug_opt_zone (y1, y2, x1, x2): {analysis.get('_debug_opt_zone')}")
raw_bars = analysis.get("_debug_bars", [])
print(f"_debug_bars (кол-во = {len(raw_bars)}):")
for i, (y1, y2) in enumerate(raw_bars):
    print(f"  bar[{i}]: y={y1}..{y2}  h={y2 - y1}")

print("\n--- Options ---")
print(f"options count: {len(analysis['options'])}")
for i, o in enumerate(analysis["options"]):
    mark = " <-- TARGET" if analysis["target"] is o else ""
    print(f"  [{i}] rect={o['rect']} text={o['text']!r} value={o['value']}{mark}")

if analysis["task_rect"]:
    tx, ty, tw, th = analysis["task_rect"]
    cv2.imwrite("debug_task_crop.png", img[ty:ty + th, tx:tx + tw])
    print("\nСохранён debug_task_crop.png")
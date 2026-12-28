# -*- coding: utf-8 -*-
"""
Детекция капчи + выбор ответа.
Использует визуальную детекцию оператора и кандидатов операторов.
"""

import random
import cv2
import numpy as np
import mss
import config
from ocr_engine import (
    ocr_russian_task_robust,
    ocr_option_number,
    parse_task_candidates,
    detect_operator_visual,
)


def get_primary_monitor():
    with mss.mss() as sct:
        return sct.monitors[1]


def get_search_region():
    mon = get_primary_monitor()
    l_rel, t_rel, w_rel, h_rel = config.SEARCH_REGION_REL
    return {
        "left": int(mon["width"] * l_rel),
        "top": int(mon["height"] * t_rel),
        "width": int(mon["width"] * w_rel),
        "height": int(mon["height"] * h_rel),
    }


def grab_screen(region):
    with mss.mss() as sct:
        shot = np.array(sct.grab(region))
        return cv2.cvtColor(shot, cv2.COLOR_BGRA2BGR)


def find_confirm_button(frame_bgr):
    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(
        hsv,
        np.array(config.CONFIRM_HSV_LOW, dtype=np.uint8),
        np.array(config.CONFIRM_HSV_HIGH, dtype=np.uint8),
    )
    kernel = np.ones((5, 5), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    candidates = []
    for c in contours:
        area = cv2.contourArea(c)
        if area < config.CONFIRM_MIN_AREA:
            continue
        x, y, w, h = cv2.boundingRect(c)
        if h == 0:
            continue
        if w / float(h) >= config.CONFIRM_ASPECT_MIN:
            candidates.append((area, x, y, w, h))

    if not candidates:
        return None
    candidates.sort(reverse=True)
    _, x, y, w, h = candidates[0]
    return x, y, w, h


def find_task_region_by_color(frame_bgr, x1, y1, x2, y2):
    x1 = max(0, x1)
    y1 = max(0, y1)
    x2 = min(frame_bgr.shape[1], x2)
    y2 = min(frame_bgr.shape[0], y2)
    crop = frame_bgr[y1:y2, x1:x2]
    if crop.size == 0:
        return None

    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    sat = cv2.inRange(
        hsv,
        (0, config.TASK_COLOR_S_MIN, config.TASK_COLOR_V_MIN),
        (180, 255, 255),
    )
    margin = 5
    sat[:margin, :] = 0
    sat[:, :margin] = 0
    sat[-margin:, :] = 0
    sat[:, -margin:] = 0

    ys, xs = np.where(sat > 0)
    if len(xs) < config.TASK_COLOR_MIN_PIXELS:
        return None

    tx1, tx2 = int(xs.min()), int(xs.max())
    ty1, ty2 = int(ys.min()), int(ys.max())
    w, h = tx2 - tx1, ty2 - ty1

    if w < 30 or h < 8:
        return None
    if w > crop.shape[1] * 0.95 or h > crop.shape[0] * 0.9:
        return None

    pad = 5
    tx1 = max(0, tx1 - pad)
    ty1 = max(0, ty1 - pad)
    tx2 = min(crop.shape[1], tx2 + pad)
    ty2 = min(crop.shape[0], ty2 + pad)

    return (x1 + tx1, y1 + ty1, tx2 - tx1, ty2 - ty1)


def find_option_bars(frame_bgr, y_start, y_end, x1, x2, min_height=6):
    y_start = max(0, y_start)
    y_end = min(frame_bgr.shape[0], y_end)
    x1 = max(0, x1)
    x2 = min(frame_bgr.shape[1], x2)
    if y_end - y_start < 10 or x2 - x1 < 20:
        return []

    strip = frame_bgr[y_start:y_end, x1:x2]
    gray = cv2.cvtColor(strip, cv2.COLOR_BGR2GRAY)
    _, mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    row_count = mask.sum(axis=1).astype(np.float32) / 255.0
    if row_count.max() == 0:
        return []

    thresh = 2.0
    is_row = row_count >= thresh

    bars = []
    in_bar = False
    start = 0
    for i, flag in enumerate(is_row):
        if flag and not in_bar:
            start = i
            in_bar = True
        elif not flag and in_bar:
            if i - start >= min_height:
                bars.append((y_start + start, y_start + i))
            in_bar = False
    if in_bar and (len(is_row) - start) >= min_height:
        bars.append((y_start + start, y_start + len(is_row)))

    bars = [b for b in bars if 6 <= (b[1] - b[0]) <= 20]
    return bars


def analyze_frame(frame_bgr):
    result = {
        "found": False,
        "confirm_rect": None,
        "modal_rect": None,
        "task_rect": None,
        "task_text": "",
        "answer": None,
        "options": [],
        "target": None,
        "fallback_target": None,
        "status": "WAITING",
        "_debug_bars": [],
        "_debug_opt_zone": None,
    }

    confirm = find_confirm_button(frame_bgr)
    if confirm is None:
        return result

    bx, by, bw, bh = confirm
    result["found"] = True
    result["confirm_rect"] = confirm

    # --- Задача ---
    search_x1 = bx - int(bw * 0.05)
    search_x2 = bx + bw + int(bw * 0.05)
    search_y1 = max(0, by - int(bh * 6.5))
    search_y2 = by - int(bh * 1.5)
    task_rect = find_task_region_by_color(
        frame_bgr, search_x1, search_y1, search_x2, search_y2
    )

    if task_rect is None:
        task_top = max(0, by - int(bh * config.TASK_TOP_OFFSET_BTN))
        task_bottom = max(task_top + 10, by - int(bh * config.TASK_BOTTOM_OFFSET_BTN))
        task_left = bx + int(bw * 0.05)
        task_right = bx + bw - int(bw * 0.05)
        task_rect = (task_left, task_top, task_right - task_left, task_bottom - task_top)

    result["task_rect"] = task_rect
    tx, ty, tw, th = task_rect
    task_crop = frame_bgr[ty:ty + th, tx:tx + tw]

    text, ans = ocr_russian_task_robust(task_crop)
    result["task_text"] = text

    # Кандидаты с визуальным оператором
    visual_op = detect_operator_visual(task_crop)
    candidates = parse_task_candidates(text, visual_op=visual_op)
    if not candidates and ans is not None:
        candidates = [ans]

    # --- Варианты ---
    opt_y1 = ty + th + int(bh * config.OPTIONS_GAP_TOP_BTN)
    opt_y2 = by - int(bh * config.OPTIONS_GAP_BOTTOM_BTN)
    opt_x1 = bx + int(bw * 0.02)
    opt_x2 = bx + bw - int(bw * 0.02)
    result["_debug_opt_zone"] = (opt_y1, opt_y2, opt_x1, opt_x2)

    bars = find_option_bars(frame_bgr, opt_y1, opt_y2, opt_x1, opt_x2)
    result["_debug_bars"] = bars
    if len(bars) > config.OPTION_COUNT:
        bars = bars[-config.OPTION_COUNT:]

    options = []
    for (by1, by2) in bars:
        cell = frame_bgr[by1:by2, opt_x1:opt_x2]
        if cell.size == 0:
            continue
        num_str = ocr_option_number(cell)
        if not num_str:
            continue
        try:
            val = int(num_str)
        except ValueError:
            continue
        if not (0 <= val < 10000):
            continue
        cx = (opt_x1 + opt_x2) // 2
        cy = (by1 + by2) // 2
        options.append({
            "rect": (opt_x1, by1, opt_x2 - opt_x1, by2 - by1),
            "center": (cx, cy),
            "text": num_str,
            "value": val,
        })
    result["options"] = options

    # --- Сопоставление кандидатов с опциями ---
    target = None
    chosen_ans = candidates[0] if candidates else ans
    if candidates and options:
        option_values = {o["value"] for o in options}
        for cand in candidates:
            if cand in option_values:
                chosen_ans = cand
                for o in options:
                    if o["value"] == cand:
                        target = o
                        break
                if target is not None:
                    break

    result["answer"] = chosen_ans

    if target is not None:
        result["target"] = target
        result["status"] = "READY"
    elif options:
        if chosen_ans is not None:
            fallback = min(options, key=lambda o: abs(o["value"] - chosen_ans))
            result["fallback_target"] = fallback
            result["status"] = "NO_MATCH_FALLBACK"
        else:
            fallback = random.choice(options)
            result["fallback_target"] = fallback
            result["status"] = "PARSE_FAILED_FALLBACK"
    else:
        result["status"] = "PARSE_FAILED" if chosen_ans is None else "NO_MATCH"

    # --- modal_rect ---
    xs_all = [task_rect[0], task_rect[0] + task_rect[2], bx, bx + bw]
    ys_all = [task_rect[1], by + bh]
    for opt in options:
        ox, oy, ow, oh = opt["rect"]
        xs_all += [ox, ox + ow]
        ys_all += [oy, oy + oh]

    ml = max(0, min(xs_all) - int(bw * 0.03))
    mt = max(0, min(ys_all) - int(bh * 0.2))
    mr = min(frame_bgr.shape[1], max(xs_all) + int(bw * 0.03))
    mb = min(frame_bgr.shape[0], max(ys_all) + int(bh * 0.2))
    result["modal_rect"] = (ml, mt, mr - ml, mb - mt)

    return result
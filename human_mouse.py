# -*- coding: utf-8 -*-
"""
Человекоподобное управление мышью:
плавное движение по кривой Безье, лёгкое дрожание, короткие паузы.
Длительность движения берётся из config.MOVE_DURATION_MIN/MAX.
"""

import random
import time
import math
import pyautogui
import config

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.0


def _bezier_point(p0, p1, p2, p3, t):
    u = 1.0 - t
    x = (u**3) * p0[0] + 3 * (u**2) * t * p1[0] + 3 * u * (t**2) * p2[0] + (t**3) * p3[0]
    y = (u**3) * p0[1] + 3 * (u**2) * t * p1[1] + 3 * u * (t**2) * p2[1] + (t**3) * p3[1]
    return x, y


def human_move_to(target_x, target_y, duration=None):
    if duration is None:
        duration = random.uniform(config.MOVE_DURATION_MIN, config.MOVE_DURATION_MAX)
    duration = max(0.08, duration)  # не опускаемся до «телепорта»

    start_x, start_y = pyautogui.position()
    end_x, end_y = float(target_x), float(target_y)

    dist = math.hypot(end_x - start_x, end_y - start_y)
    offset = max(15.0, dist * 0.20)

    p0 = (start_x, start_y)
    p1 = (
        start_x + (end_x - start_x) * 0.3 + random.uniform(-offset, offset),
        start_y + (end_y - start_y) * 0.3 + random.uniform(-offset, offset),
    )
    p2 = (
        start_x + (end_x - start_x) * 0.7 + random.uniform(-offset * 0.5, offset * 0.5),
        start_y + (end_y - start_y) * 0.7 + random.uniform(-offset * 0.5, offset * 0.5),
    )
    p3 = (end_x, end_y)

    steps = max(12, int(duration * 60))
    for i in range(1, steps + 1):
        t = i / float(steps)
        if t < 0.5:
            te = 2 * t * t
        else:
            te = 1 - ((-2 * t + 2) ** 2) / 2.0
        x, y = _bezier_point(p0, p1, p2, p3, te)
        pyautogui.moveTo(x, y)
        time.sleep(duration / steps)

    # Лёгкое дрожание после прибытия (1 итерация вместо 1–3)
    for _ in range(config.JITTER_ITERATIONS):
        dx = random.randint(-2, 2)
        dy = random.randint(-2, 2)
        pyautogui.moveRel(dx, dy, duration=max(0.01, random.uniform(0.015, 0.04)))
        time.sleep(random.uniform(0.01, 0.03))


def human_click(target_x, target_y):
    human_move_to(target_x, target_y)
    time.sleep(random.uniform(0.06, 0.14))
    pyautogui.mouseDown()
    time.sleep(random.uniform(0.04, 0.10))
    pyautogui.mouseUp()
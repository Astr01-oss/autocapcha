# -*- coding: utf-8 -*-
"""Настройки бота."""

# --- Отладка ---
DEBUG = True
DEBUG_MAX_WIDTH = 1200

# --- Tesseract (используется как fallback, если нет tesseract-portable) ---
TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
TESSERACT_LANG = "rus"

# --- Область поиска капчи (в долях экрана) ---
DEFAULT_SEARCH_REGION_REL = (0.20, 0.15, 0.60, 0.70)
SEARCH_REGION_REL = DEFAULT_SEARCH_REGION_REL

# --- HSV-диапазон жёлтой кнопки «Ответить» ---
CONFIRM_HSV_LOW = (18, 80, 80)
CONFIRM_HSV_HIGH = (38, 255, 255)
CONFIRM_MIN_AREA = 1500
CONFIRM_ASPECT_MIN = 3.0

# --- Детекция текста задачи по цвету ---
TASK_COLOR_S_MIN = 60
TASK_COLOR_V_MIN = 80
TASK_COLOR_MIN_PIXELS = 30

# --- Fallback-коэффициенты ---
TASK_TOP_OFFSET_BTN = 5.10
TASK_BOTTOM_OFFSET_BTN = 4.60

# --- Поиск вариантов ---
OPTION_COUNT = 5
OPTIONS_GAP_TOP_BTN = 0.30
OPTIONS_GAP_BOTTOM_BTN = 0.20

# --- Тайминги (сек) ---
SCAN_INTERVAL = 0.5
REACTION_MIN = 0.15
REACTION_MAX = 0.35
BETWEEN_CLICKS_MIN = 0.12
BETWEEN_CLICKS_MAX = 0.25
POST_CLICK_COOLDOWN = (0.0, 0.0)

# --- Человекоподобное движение мыши ---
MOVE_DURATION_MIN = 0.15
MOVE_DURATION_MAX = 0.35
JITTER_ITERATIONS = 1

# --- Цикл нажатий клавиши ---
KEY_HOLD_ENABLED = True
KEY_HOLD_KEY = "e"
KEY_HOLD_PRESS_SEC = 7.0
KEY_HOLD_RELEASE_SEC = 7.0
KEY_HOLD_INTERVAL = 0.05
KEY_HOLD_BACKEND = "auto"  # auto | pydirectinput | pyautogui
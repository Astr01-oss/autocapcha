# -*- coding: utf-8 -*-
"""OCR-движок с автоопределением Tesseract внутри сборки."""

import os
import sys
import re
from collections import Counter
from difflib import SequenceMatcher
import cv2
import numpy as np
import pytesseract
from PIL import Image
import config

OCR_DEBUG = False


def get_bundled_resource_path(relative_path):
    if hasattr(sys, "_MEIPASS"):
        base_path = sys._MEIPASS
    else:
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)


def _configure_tesseract():
    portable_dir = get_bundled_resource_path("tesseract-portable")
    exe_path = os.path.join(portable_dir, "tesseract.exe")
    tessdata_dir = os.path.join(portable_dir, "tessdata")

    if os.path.isfile(exe_path):
        pytesseract.pytesseract.tesseract_cmd = exe_path
        if os.path.isdir(tessdata_dir):
            os.environ["TESSDATA_PREFIX"] = tessdata_dir
        return

    cmd = getattr(config, "TESSERACT_CMD", None)
    if cmd and os.path.isfile(cmd):
        pytesseract.pytesseract.tesseract_cmd = cmd


_configure_tesseract()


RU_NUMS = {
    "ноль": 0, "нуль": 0,
    "один": 1, "одна": 1, "одно": 1,
    "два": 2, "две": 2,
    "три": 3, "четыре": 4, "пять": 5, "шесть": 6, "семь": 7,
    "восемь": 8, "девять": 9, "десять": 10,
    "одиннадцать": 11, "двенадцать": 12, "тринадцать": 13,
    "четырнадцать": 14, "пятнадцать": 15, "шестнадцать": 16,
    "семнадцать": 17, "восемнадцать": 18, "девятнадцать": 19,
    "двадцать": 20, "тридцать": 30, "сорок": 40, "пятьдесят": 50,
}

_LATIN_TO_CYR = {
    "p": "р", "P": "р",
    "o": "о", "O": "о",
    "e": "е", "E": "е",
    "a": "а", "A": "а",
    "c": "с", "C": "с",
    "x": "х", "X": "х",
    "y": "у", "Y": "у",
    "k": "к", "K": "к",
    "m": "м", "M": "м",
    "t": "т", "T": "т",
    "H": "н", "h": "н",
    "B": "в", "b": "в",
    "I": "и", "i": "и",
}


def _normalize_cyr(text: str) -> str:
    t = text.lower()
    t = "".join(_LATIN_TO_CYR.get(c, c) for c in t)
    t = t.strip(" .,:;!?\"'«»‘’—–-")
    return t


def _strip_word_punct(word: str) -> str:
    return word.strip(" .,:;!?\"'«»‘’—–-")


_FUZZY_MIN_RATIO = 0.75


def word_to_num(word: str):
    if not word:
        return None
    w = _normalize_cyr(word)
    w = _strip_word_punct(w)
    if not w:
        return None
    if w in RU_NUMS:
        return RU_NUMS[w]

    best_val = None
    best_ratio = 0.0
    for key, val in RU_NUMS.items():
        ratio = SequenceMatcher(None, w, key).ratio()
        if ratio > best_ratio:
            best_ratio = ratio
            best_val = val
    if best_ratio >= _FUZZY_MIN_RATIO:
        if OCR_DEBUG:
            try:
                print(f"[fuzzy] '{w}' -> '{best_val}' (ratio={best_ratio:.2f})")
            except Exception:
                pass
        return best_val
    return None


def detect_operator_visual(img_bgr):
    if img_bgr is None or img_bgr.size == 0:
        return '+'

    h, w = img_bgr.shape[:2]
    max_ch = np.max(img_bgr, axis=2).astype(np.int16)
    bg = np.percentile(max_ch, 20)
    diff = np.clip(max_ch - bg, 0, 255).astype(np.uint8)
    _, mask = cv2.threshold(diff, 25, 255, cv2.THRESH_BINARY)

    x0 = int(w * 0.20)
    x1 = int(w * 0.65)
    region = np.zeros_like(mask)
    region[:, x0:x1] = mask[:, x0:x1]

    num, labels, stats, _ = cv2.connectedComponentsWithStats(region, 8)
    for i in range(1, num):
        x, y, ww, hh, area = stats[i]
        if hh <= 3 and ww >= 4 and area >= 6:
            return '-'
    return '+'


def parse_task_candidates(text: str, visual_op=None):
    if not text:
        return []

    t = text.lower()
    t = "".join(_LATIN_TO_CYR.get(c, c) for c in t)

    if "=" in t:
        t = t.split("=", 1)[0]

    t = t.replace("×", "*").replace("х", "*")
    t = t.replace("—", "-").replace("–", "-").replace("−", "-")
    t = re.sub(r"[^a-zа-яё0-9\s+\-*/]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()

    if OCR_DEBUG:
        try:
            print(f"[parse_task] normalized: {t!r} visual_op={visual_op!r}")
        except Exception:
            pass

    m_op = re.search(r"([+\-*/])", t)
    if visual_op in ('+', '-'):
        op = visual_op
    elif m_op:
        op = m_op.group(1)
    else:
        op = '+'

    words = re.findall(r"[а-яё]+", t)
    if len(words) < 2:
        joined = "".join(words)
        for i in range(1, len(joined)):
            a = word_to_num(joined[:i])
            b = word_to_num(joined[i:])
            if a is not None and b is not None:
                if op == '+':
                    return [a + b]
                if op == '-':
                    return [a - b, a + b] if a >= b else [a + b, a - b]
                if op == '*':
                    return [a * b]
                if op == '/' and b != 0:
                    return [a // b]
        return []

    solutions = []
    n = len(words)
    for split in range(1, n):
        left_word = "".join(words[:split])
        right_word = "".join(words[split:])
        a = word_to_num(left_word)
        b = word_to_num(right_word)
        if a is None or b is None:
            continue
        if op == '+':
            solutions.append(a + b)
        elif op == '-':
            if a >= b:
                solutions.extend([a - b, a + b])
            else:
                solutions.extend([a + b, a - b])
        elif op == '*':
            solutions.append(a * b)
        elif op == '/' and b != 0:
            solutions.append(a // b)

    seen = set()
    unique = []
    for s in solutions:
        if s not in seen:
            seen.add(s)
            unique.append(s)
    return unique


def parse_task(text: str, visual_op=None):
    cands = parse_task_candidates(text, visual_op=visual_op)
    return cands[0] if cands else None


def _prep_bg_subtract(img_bgr):
    max_ch = np.max(img_bgr, axis=2).astype(np.int16)
    bg = int(np.percentile(max_ch, 20))
    diff = np.clip(max_ch - bg, 0, 255).astype(np.uint8)
    _, th = cv2.threshold(diff, 30, 255, cv2.THRESH_BINARY)
    kernel = np.ones((2, 2), np.uint8)
    th = cv2.morphologyEx(th, cv2.MORPH_CLOSE, kernel)
    return cv2.resize(th, None, fx=3.0, fy=3.0, interpolation=cv2.INTER_CUBIC)


def _prep_bg_subtract_dilate(img_bgr):
    max_ch = np.max(img_bgr, axis=2).astype(np.int16)
    bg = int(np.percentile(max_ch, 20))
    diff = np.clip(max_ch - bg, 0, 255).astype(np.uint8)
    _, th = cv2.threshold(diff, 25, 255, cv2.THRESH_BINARY)
    kernel = np.ones((2, 3), np.uint8)
    th = cv2.dilate(th, kernel, iterations=1)
    return cv2.resize(th, None, fx=3.0, fy=3.0, interpolation=cv2.INTER_CUBIC)


def _prep_max_channel(img_bgr):
    max_ch = np.max(img_bgr, axis=2)
    inv = 255 - max_ch
    norm = cv2.normalize(inv, None, 0, 255, cv2.NORM_MINMAX)
    _, th = cv2.threshold(norm, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    kernel = np.ones((2, 2), np.uint8)
    th = cv2.morphologyEx(th, cv2.MORPH_OPEN, kernel)
    return cv2.resize(th, None, fx=3.0, fy=3.0, interpolation=cv2.INTER_CUBIC)


def _prep_gray(img_bgr):
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    inv = cv2.bitwise_not(gray)
    _, th = cv2.threshold(inv, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return cv2.resize(th, None, fx=3.0, fy=3.0, interpolation=cv2.INTER_CUBIC)


def _prep_sat_boost(img_bgr):
    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
    v = hsv[:, :, 2].astype(np.float32)
    s = hsv[:, :, 1].astype(np.float32)
    combo = (v * (s / 255.0)).astype(np.uint8)
    inv = 255 - combo
    norm = cv2.normalize(inv, None, 0, 255, cv2.NORM_MINMAX)
    _, th = cv2.threshold(norm, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return cv2.resize(th, None, fx=3.0, fy=3.0, interpolation=cv2.INTER_CUBIC)


def _prep_sat_only(img_bgr):
    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
    s = hsv[:, :, 1]
    clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(4, 4))
    s_boost = clahe.apply(s)
    inv = 255 - s_boost
    _, th = cv2.threshold(inv, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    kernel = np.ones((2, 2), np.uint8)
    th = cv2.morphologyEx(th, cv2.MORPH_OPEN, kernel)
    return cv2.resize(th, None, fx=3.0, fy=3.0, interpolation=cv2.INTER_CUBIC)


def _prep_adaptive(img_bgr):
    max_ch = np.max(img_bgr, axis=2)
    inv = 255 - max_ch
    th = cv2.adaptiveThreshold(
        inv, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY, 15, -3
    )
    return cv2.resize(th, None, fx=3.0, fy=3.0, interpolation=cv2.INTER_CUBIC)


_PREPROCESSORS = (
    _prep_bg_subtract,
    _prep_bg_subtract_dilate,
    _prep_sat_only,
    _prep_adaptive,
    _prep_max_channel,
    _prep_gray,
    _prep_sat_boost,
)


def ocr_russian_task_robust(img_bgr):
    visual_op = detect_operator_visual(img_bgr)
    best_text = ""

    for prep in _PREPROCESSORS:
        try:
            proc = prep(img_bgr)
        except Exception:
            continue

        for psm in (7, 6, 13):
            try:
                txt = pytesseract.image_to_string(
                    Image.fromarray(proc),
                    lang=config.TESSERACT_LANG,
                    config=f"--psm {psm} -c preserve_interword_spaces=1",
                ).strip()
            except Exception:
                continue

            if not txt:
                continue

            cands = parse_task_candidates(txt, visual_op=visual_op)
            if cands:
                return txt, cands[0]

            if len(txt) > len(best_text):
                best_text = txt
    return best_text, None


_LETTER_TO_DIGIT = {
    "O": "0", "o": "0", "D": "0", "Q": "0", "С": "0", "C": "0",
    "I": "1", "l": "1", "L": "1", "|": "1", "!": "1",
    "Z": "2", "z": "2",
    "E": "3", "e": "3", "З": "3",
    "A": "4", "a": "4",
    "S": "5", "s": "5",
    "G": "6", "b": "6",
    "T": "7",
    "B": "8", "В": "8",
    "g": "9", "q": "9",
}


def _map_letters_to_digits(s: str) -> str:
    return "".join(_LETTER_TO_DIGIT.get(c, c) for c in s)


def _extract_digits(raw_text: str) -> str:
    if not raw_text:
        return ""
    cleaned = re.sub(r"\s+", "", raw_text)
    mapped = _map_letters_to_digits(cleaned)
    digits = re.sub(r"\D", "", mapped)
    if 1 <= len(digits) <= 4:
        return digits
    return ""


def _tight_digit_crop(cell_bgr):
    if cell_bgr is None or cell_bgr.size == 0:
        return None

    h, w = cell_bgr.shape[:2]
    left_w = max(40, int(w * 0.40))
    left = cell_bgr[:, :left_w]

    gray = cv2.cvtColor(left, cv2.COLOR_BGR2GRAY)
    max_v = int(gray.max())
    if max_v < 50:
        return None

    for factor in (0.50, 0.35, 0.25):
        threshold = max(50, int(max_v * factor))
        _, mask = cv2.threshold(gray, threshold, 255, cv2.THRESH_BINARY)

        col_sum = mask.sum(axis=0) / 255.0
        if col_sum.max() < 1:
            continue

        is_col = col_sum >= max(0.5, col_sum.max() * 0.05)
        xs = np.where(is_col)[0]
        if len(xs) == 0:
            continue

        x1, x2 = int(xs.min()), int(xs.max())
        if x2 - x1 < 3:
            continue

        pad = max(3, int((x2 - x1) * 0.25))
        x1 = max(0, x1 - pad)
        x2 = min(left.shape[1], x2 + pad + 1)
        return left[:, x1:x2]

    return left[:, :max(12, int(left.shape[1] * 0.7))]


def _count_digit_components(tight_bgr):
    gray = cv2.cvtColor(tight_bgr, cv2.COLOR_BGR2GRAY)
    _, mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    num, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    count = 0
    for i in range(1, num):
        area = stats[i, cv2.CC_STAT_AREA]
        h = stats[i, cv2.CC_STAT_HEIGHT]
        if area >= 3 and h >= 4:
            count += 1
    return count


def ocr_option_number(cell_bgr):
    tight = _tight_digit_crop(cell_bgr)
    if tight is None:
        return ""

    h, w = tight.shape[:2]
    aspect = w / float(h) if h > 0 else 0.0
    cc = _count_digit_components(tight)
    expect_multi = (cc >= 2) or (aspect >= 1.15)

    big = cv2.resize(tight, None, fx=6.0, fy=6.0, interpolation=cv2.INTER_CUBIC)
    gray_big = cv2.cvtColor(big, cv2.COLOR_BGR2GRAY)

    variants = []
    _, th_otsu = cv2.threshold(gray_big, 0, 255,
                               cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    variants.append(th_otsu)
    _, th_fix = cv2.threshold(gray_big, 130, 255, cv2.THRESH_BINARY_INV)
    variants.append(th_fix)

    padded_variants = [
        cv2.copyMakeBorder(v, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
        for v in variants
    ]

    if OCR_DEBUG:
        try:
            print(f"[ocr_option_number] tight={w}x{h} aspect={aspect:.2f} "
                  f"cc={cc} expect_multi={expect_multi}")
        except Exception:
            pass

    results = []
    for v in padded_variants:
        pil = Image.fromarray(v)
        for psm in (10, 7, 8, 6, 13):
            try:
                txt = pytesseract.image_to_string(
                    pil, lang="eng", config=f"--psm {psm}"
                )
            except Exception:
                continue
            digits = _extract_digits(txt)
            if OCR_DEBUG:
                try:
                    print(f"    psm={psm:2d} raw={txt!r} digits={digits!r}")
                except Exception:
                    pass
            if digits and 1 <= len(digits) <= 4:
                results.append(digits)

    if not results:
        return ""

    multi = [r for r in results if len(r) >= 2]
    if expect_multi and multi:
        return Counter(multi).most_common(1)[0][0]

    if len(multi) >= 2:
        top_multi, cnt = Counter(multi).most_common(1)[0]
        if cnt >= 2:
            return top_multi

    return Counter(results).most_common(1)[0][0]
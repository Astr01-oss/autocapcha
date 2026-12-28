# -*- coding: utf-8 -*-
"""
Главный цикл бота.
Кликает target при READY, иначе fallback_target (ближайший/случайный вариант).
"""

import ctypes
import sys
import time
import random
import cv2

import config
from captcha_detector import get_search_region, grab_screen, analyze_frame
from human_mouse import human_click
from debug_view import draw_debug


def make_dpi_aware():
    if sys.platform.startswith("win"):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass


def wait_for_disappear(region, timeout=2.5, poll_interval=0.1):
    t0 = time.time()
    while time.time() - t0 < timeout:
        frame = grab_screen(region)
        analysis = analyze_frame(frame)
        if not analysis["found"]:
            return True
        time.sleep(poll_interval)
    return False


def main():
    make_dpi_aware()

    print("=" * 60)
    print("Captcha Bot запущен (ускоренный режим + fallback)")
    print(f"DEBUG = {config.DEBUG}")
    print("Выход: 'q' в окне отладки / Ctrl+C / мышь в левый верхний угол.")
    print("=" * 60)

    region = get_search_region()
    print(f"Область поиска: {region}")

    try:
        while True:
            frame = grab_screen(region)
            analysis = analyze_frame(frame)

            if config.DEBUG:
                key = draw_debug(frame, analysis,
                                 region_offset=(region["left"], region["top"]))
                if key == ord("q"):
                    print("Выход по 'q'.")
                    break

            status = analysis.get("status")

            if analysis.get("found") and status in (
                "READY",
                "NO_MATCH_FALLBACK",
                "PARSE_FAILED_FALLBACK",
            ):
                target = analysis.get("target") or analysis.get("fallback_target")
                confirm = analysis["confirm_rect"]

                if target is None:
                    time.sleep(config.SCAN_INTERVAL)
                    continue

                tx = region["left"] + target["center"][0]
                ty = region["top"] + target["center"][1]
                cx = region["left"] + confirm[0] + confirm[2] // 2
                cy = region["top"] + confirm[1] + confirm[3] // 2

                if status == "READY":
                    print(
                        f"[+] Капча: '{analysis['task_text']}' -> {analysis['answer']}. "
                        f"Клик [{target['text']}] и 'Ответить'."
                    )
                elif status == "NO_MATCH_FALLBACK":
                    print(
                        f"[~] NO_MATCH_FALLBACK: '{analysis['task_text']}' -> "
                        f"{analysis['answer']}, выбираю ближайший [{target['text']}]"
                    )
                else:
                    print(
                        f"[~] PARSE_FAILED_FALLBACK: '{analysis['task_text']}' "
                        f"-> не распарсилось, выбираю случайный [{target['text']}]"
                    )

                time.sleep(random.uniform(config.REACTION_MIN, config.REACTION_MAX))
                human_click(tx, ty)
                time.sleep(random.uniform(config.BETWEEN_CLICKS_MIN,
                                          config.BETWEEN_CLICKS_MAX))
                human_click(cx, cy)

                gone = wait_for_disappear(region, timeout=2.5)
                if not gone:
                    # Fallback мог быть неверным — даём время на новую капчу
                    print("[i] Капча не исчезла за 2.5 с, жду новую...")
                    time.sleep(1.5)
                else:
                    print("[*] Капча исчезла, продолжаю сканирование.")
            else:
                if status not in ("WAITING",):
                    print(f"[i] {status} | OCR: '{analysis.get('task_text', '')}' "
                          f"| options: {[o.get('text','') for o in analysis.get('options',[])]}")

            time.sleep(config.SCAN_INTERVAL)

    except KeyboardInterrupt:
        print("\nОстановлено пользователем.")
    finally:
        if config.DEBUG:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
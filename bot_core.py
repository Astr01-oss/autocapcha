# -*- coding: utf-8 -*-
"""Ядро бота: запуск/остановка, режимы, цикл капчи + key-hold."""

import ctypes
import sys
import time
import random
import threading
import cv2

import config
from captcha_detector import get_search_region, grab_screen, analyze_frame
from human_mouse import human_click
from debug_view import draw_debug
from logger import log
from modes import get_mode_by_id, get_default_mode
from key_hold import KeyHoldWorker


def make_dpi_aware():
    if sys.platform.startswith("win"):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass


class BotCore:
    def __init__(self):
        make_dpi_aware()
        self._lock = threading.Lock()
        self.thread = None
        self._stop_event = threading.Event()
        self.region = get_search_region()
        self.mode_id = get_default_mode().id

    def is_running(self):
        t = self.thread
        return t is not None and t.is_alive()

    def start(self, mode_id=None):
        with self._lock:
            if self.is_running():
                return False
            if mode_id is not None:
                self.mode_id = mode_id
            self.region = get_search_region()
            self._stop_event.clear()
            self.thread = threading.Thread(
                target=self._run, daemon=True, name="BotCore"
            )
            self.thread.start()

        mode = get_mode_by_id(self.mode_id)
        mode_name = mode.name if mode else self.mode_id
        log.log(f"Бот запущен (режим: {mode_name})")
        return True

    def stop(self):
        with self._lock:
            if not self.is_running():
                return
            self._stop_event.set()
            t = self.thread
        if t is not None:
            t.join(timeout=2.5)
        log.log("Бот остановлен")

    def _run(self):
        mode = get_mode_by_id(self.mode_id)
        if mode is None:
            log.log(f"[!] Неизвестный режим: {self.mode_id}")
            return
        if not mode.enabled or mode.handler is None:
            log.log(f"[!] Режим '{mode.name}' недоступен (в разработке)")
            return
        if mode.handler == "captcha":
            self._run_captcha(mode)
        else:
            log.log(f"[!] Обработчик '{mode.handler}' не реализован")

    def _run_captcha(self, mode):
        log.log(f"Режим: {mode.name} — {mode.description}")
        prev_debug = config.DEBUG
        key_worker = None
        current_backend = None

        try:
            while not self._stop_event.is_set():
                self.region = get_search_region()

                backend_now = getattr(config, "KEY_HOLD_BACKEND", "auto")
                if config.KEY_HOLD_ENABLED:
                    if (key_worker is None or not key_worker.is_running()
                            or current_backend != backend_now):
                        if key_worker is not None:
                            key_worker.stop()
                        key_worker = KeyHoldWorker(
                            key=config.KEY_HOLD_KEY,
                            press_sec=config.KEY_HOLD_PRESS_SEC,
                            release_sec=config.KEY_HOLD_RELEASE_SEC,
                            backend=backend_now,
                        )
                        key_worker.start()
                        current_backend = backend_now
                else:
                    if key_worker is not None:
                        key_worker.stop()
                        key_worker = None
                        current_backend = None

                current_debug = config.DEBUG
                if prev_debug and not current_debug:
                    try:
                        cv2.destroyAllWindows()
                        cv2.waitKey(1)
                    except Exception:
                        pass
                prev_debug = current_debug

                frame = grab_screen(self.region)
                analysis = analyze_frame(frame)

                if current_debug:
                    try:
                        key = draw_debug(
                            frame, analysis,
                            region_offset=(self.region["left"], self.region["top"]),
                        )
                        if key == ord('q'):
                            log.log("Выход по 'q' в debug-окне.")
                            break
                    except Exception as e:
                        log.log(f"[!] Ошибка debug-окна: {e}")

                status = analysis.get("status")

                if analysis.get("found") and status in (
                    "READY", "NO_MATCH_FALLBACK", "PARSE_FAILED_FALLBACK"
                ):
                    target = analysis.get("target") or analysis.get("fallback_target")
                    confirm = analysis["confirm_rect"]
                    if target is None:
                        self._stop_event.wait(timeout=config.SCAN_INTERVAL)
                        continue

                    tx = self.region["left"] + target["center"][0]
                    ty = self.region["top"] + target["center"][1]
                    cx = self.region["left"] + confirm[0] + confirm[2] // 2
                    cy = self.region["top"] + confirm[1] + confirm[3] // 2

                    if status == "READY":
                        log.log(
                            f"[+] Капча: '{analysis['task_text']}' -> "
                            f"{analysis['answer']}. Клик [{target['text']}] и 'Ответить'."
                        )
                    elif status == "NO_MATCH_FALLBACK":
                        log.log(
                            f"[~] NO_MATCH_FALLBACK: '{analysis['task_text']}' -> "
                            f"{analysis['answer']}, выбираю ближайший [{target['text']}]"
                        )
                    else:
                        log.log(
                            f"[~] PARSE_FAILED_FALLBACK: '{analysis['task_text']}' "
                            f"-> не распарсилось, выбираю случайный [{target['text']}]"
                        )

                    if key_worker is not None:
                        key_worker.pause()

                    try:
                        delay = random.uniform(config.REACTION_MIN, config.REACTION_MAX)
                        if self._stop_event.wait(timeout=delay):
                            break
                        human_click(tx, ty)

                        delay = random.uniform(
                            config.BETWEEN_CLICKS_MIN, config.BETWEEN_CLICKS_MAX
                        )
                        if self._stop_event.wait(timeout=delay):
                            break
                        human_click(cx, cy)

                        gone = self._wait_for_disappear(timeout=2.5)
                        if not gone:
                            log.log("[i] Капча не исчезла за 2.5 с, жду новую...")
                            self._stop_event.wait(timeout=1.5)
                        else:
                            log.log("[*] Капча исчезла, продолжаю сканирование.")
                    finally:
                        if key_worker is not None:
                            key_worker.resume()
                else:
                    if status not in ("WAITING",):
                        log.log(
                            f"[i] {status} | OCR: '{analysis.get('task_text', '')}'"
                        )

                self._stop_event.wait(timeout=config.SCAN_INTERVAL)

        except Exception as e:
            log.log(f"[!] Ошибка в цикле бота: {e}")
        finally:
            if key_worker is not None:
                key_worker.stop()
            if config.DEBUG:
                try:
                    cv2.destroyAllWindows()
                    cv2.waitKey(1)
                except Exception:
                    pass

    def _wait_for_disappear(self, timeout=2.5, poll_interval=0.1):
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self._stop_event.is_set():
                return False
            frame = grab_screen(self.region)
            analysis = analyze_frame(frame)
            if not analysis["found"]:
                return True
            if self._stop_event.wait(timeout=poll_interval):
                return False
        return False
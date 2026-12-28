# -*- coding: utf-8 -*-
"""Точка входа (GUI / CLI). Поддержка PyInstaller freeze_support."""

import sys
import time
import multiprocessing


def run_cli():
    from bot_core import BotCore
    from modes import MODES, get_mode_by_id, get_default_mode
    from settings_store import load_settings

    settings = load_settings()

    mode_id = None
    if "--mode" in sys.argv:
        idx = sys.argv.index("--mode")
        if idx + 1 < len(sys.argv):
            mode_id = sys.argv[idx + 1]

    if mode_id:
        mode = get_mode_by_id(mode_id)
        if mode is None:
            print(f"Неизвестный режим: {mode_id}")
            print("Доступные: " + ", ".join(m.id for m in MODES))
            return
        if not mode.enabled or mode.handler is None:
            print(f"Режим '{mode.name}' в разработке.")
            return
    else:
        saved = get_mode_by_id(settings.get("mode_id", ""))
        if saved and saved.enabled and saved.handler:
            mode = saved
        else:
            mode = get_default_mode()
        mode_id = mode.id

    print("=" * 60)
    print(f"Captcha Bot (CLI) — режим: {mode.name}")
    print(f"Область: {settings.get('search_region_rel')}")
    print(f"Key hold: {'вкл' if settings.get('key_hold_enabled') else 'выкл'}")
    print("Ctrl+C — остановить.")
    print("=" * 60)

    bot = BotCore()
    bot.start(mode_id=mode_id)
    try:
        while bot.is_running():
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nОстановка...")
    finally:
        bot.stop()


if __name__ == "__main__":
    multiprocessing.freeze_support()

    if "--cli" in sys.argv:
        run_cli()
    else:
        from gui import run_gui
        run_gui()
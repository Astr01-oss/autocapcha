# -*- coding: utf-8 -*-
"""Реестр функционалов (режимов) бота."""

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class BotMode:
    id: str
    name: str
    description: str
    handler: Optional[str] = None
    enabled: bool = True
    supports_key_hold: bool = False


MODES = [
    BotMode(
        id="fishing_pickaxe",
        name="Рыбалка/Кирка",
        description="Автоматическое прохождение капчи + цикл зажатия клавиши",
        handler="captcha",
        enabled=True,
        supports_key_hold=True,
    ),
    BotMode(
        id="coming_soon",
        name="В разработке...",
        description="Функционал появится в следующих версиях",
        handler=None,
        enabled=False,
        supports_key_hold=False,
    ),
]


def get_mode_by_id(mode_id: str) -> Optional[BotMode]:
    for m in MODES:
        if m.id == mode_id:
            return m
    return None


def get_default_mode() -> BotMode:
    for m in MODES:
        if m.enabled and m.handler:
            return m
    return MODES[0]
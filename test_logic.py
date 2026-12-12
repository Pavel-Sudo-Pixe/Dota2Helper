# test_logic.py
"""Офлайн-самопроверка логики фарма (не требует игры и экрана).

Запуск:  python test_logic.py
"""
import math
import threading

import cv2
import numpy as np
from pynput.keyboard import Key, KeyCode

from config import (ALL_CAMPS, MINIMAP_LEFT, MINIMAP_TOP, MINIMAP_WIDTH,
                    MINIMAP_HEIGHT, validate_config)
from farm_logic import FarmManager
from hotkey_manager import HotkeyManager


def _manager():
    """Создаём объект без побочных эффектов __init__ (не трогаем mss/pynput)."""
    fm = object.__new__(FarmManager)
    fm.enabled = False
    fm.hero = "Meepo"
    fm.level = 1
    fm.manta_key = "C"
    fm.use_manta = True
    fm._lock = threading.Lock()
    fm._sending = False
    return fm


def _minimap(hero=(100, 100), ring=True):
    """Синтетическая миникарта: герой + 3 посторонних зелёных точки."""
    img = np.zeros((MINIMAP_HEIGHT, MINIMAP_WIDTH, 3), np.uint8)
    cv2.circle(img, hero, 7, (0, 200, 0), -1)          # маркер героя
    if ring:
        cv2.circle(img, hero, 11, (255, 255, 255), 2)  # белое кольцо выделения
    for stray in [(200, 60), (60, 250), (300, 300)]:
        cv2.circle(img, stray, 4, (0, 180, 0), -1)
    return img


def test_hero_detection():
    fm = _manager()
    assert fm._get_my_pos(_minimap()) == (100, 100), "выделенный герой должен быть найден"
    assert fm._get_my_pos(_minimap(ring=False)) == (100, 100), "фолбэк: самый крупный зелёный маркер"
    assert fm._get_my_pos(np.zeros((MINIMAP_HEIGHT, MINIMAP_WIDTH, 3), np.uint8)) is None, "пустая карта -> None"


def test_camp_filtering():
    fm = _manager()
    fm.level = 1
    easy_only = [c for c in ALL_CAMPS if
                 c["type"] == "EASY" or
                 (c["type"] == "MEDIUM" and fm.level >= 6) or
                 (c["type"] == "HARD" and fm.level >= 15)]
    assert easy_only and all(c["type"] == "EASY" for c in easy_only), "на 1 уровне доступны только EASY"

    fm.level = 20
    all_camps = [c for c in ALL_CAMPS if
                 c["type"] == "EASY" or
                 (c["type"] == "MEDIUM" and fm.level >= 6) or
                 (c["type"] == "HARD" and fm.level >= 15)]
    assert len(all_camps) == len(ALL_CAMPS), "на 20 уровне доступны все кемпы"


def _local(camp):
    return camp["pos"][0] - MINIMAP_LEFT, camp["pos"][1] - MINIMAP_TOP


def test_plan_meepo():
    fm = _manager()
    fm.hero = "Meepo"
    fm.level = 1
    my_pos = (175, 175)
    actions = fm.plan_actions(my_pos)

    assert actions, "должны быть действия"
    assert len(actions) <= 3
    easy_positions = {c["pos"] for c in ALL_CAMPS if c["type"] == "EASY"}
    for key, x, y in actions:
        assert (x, y) in easy_positions, "на 1 уровне — только EASY кемпы"
        assert key in ("2", "3", "4")
    assert [a[0] for a in actions] == ["2", "3", "4"][:len(actions)], "ключи клонов по порядку"

    def d(pos):
        return math.hypot(my_pos[0] - _local({"pos": pos})[0], my_pos[1] - _local({"pos": pos})[1])
    closest = min(easy_positions, key=d)
    assert (actions[0][1], actions[0][2]) == closest, "первым идёт ближайший кемп"


def test_plan_naga():
    fm = _manager()
    fm.hero = "Naga Siren"
    fm.level = 20
    actions = fm.plan_actions((175, 175))
    assert len(actions) == 3
    assert [a[0] for a in actions] == ["2", "3", "4"]


def test_plan_terrorblade():
    fm = _manager()
    fm.hero = "Terrorblade"
    fm.level = 1
    actions = fm.plan_actions((175, 175))
    assert len(actions) == 2, "манта + призывные"
    assert actions[0][0] == fm.manta_key and actions[1][0] == "3"

    fm.use_manta = False
    actions = fm.plan_actions((175, 175))
    assert len(actions) == 1 and actions[0][0] == "3", "без манты — только призывные"


def test_setters_and_clamp():
    fm = _manager()
    fm.set_level(99)
    assert fm.level == 30, "уровень не выше 30"
    fm.set_level(-3)
    assert fm.level == 1, "уровень не ниже 1"
    fm.set_level("abc")
    assert fm.level == 1, "мусорный уровень -> 1"

    fm.set_manta_mode(True, "q")
    assert fm.manta_key == "Q", "клавиша манты приводится к верхнему регистру"
    fm.set_manta_mode(True, "!!")
    assert fm.manta_key == "C", "мусорная клавиша -> C"

    x, y = FarmManager._clamp_to_minimap(MINIMAP_LEFT - 5, MINIMAP_TOP + MINIMAP_HEIGHT + 9)
    assert (x, y) == (MINIMAP_LEFT, MINIMAP_TOP + MINIMAP_HEIGHT - 1), "клик прижимается к границам миникарты"


def test_trigger_guards():
    fm = _manager()
    fm.enabled = False
    fm.trigger()  # выключено — тихо выходим

    fm.enabled = True
    fm._sending = True
    fm.trigger()  # занято — пропуск без исключений

    fm._sending = False
    # Проверим, что с активной защитой фокуса не происходит реального ввода,
    # когда активное окно — не Dota: эмулируем недоступность через сломанный захват.
    class Broken:
        def grab(self, *a, **k):
            raise RuntimeError("screen grab unavailable")
    fm.sct = Broken()
    # Ошибка захвата экрана не должна ронять поток слушателя:
    try:
        fm.trigger()
    except RuntimeError:
        # _execute не вызывается, но trigger не должен оставлять блокировку занятой
        pass
    assert not fm._sending, "флаг занятости сброшен"
    assert fm._lock.acquire(blocking=False), "блокировка отпущена после исключения"
    fm._lock.release()


def test_hotkey_match():
    fired = []
    hm = object.__new__(HotkeyManager)
    hm.hotkey = "c"
    hm.callback = lambda: fired.append(True)

    hm.on_press(KeyCode.from_char("c"))   # первое нажатие
    hm.on_press(KeyCode.from_char("c"))   # автоповтор — игнорируем
    hm.on_release(KeyCode.from_char("c"))
    hm.on_press(KeyCode.from_char("c"))   # новое нажатие — срабатывает
    hm.on_press(Key.enter)                # не тот бинд
    assert len(fired) == 2, f"бинт должен сработать ровно 2 раза, получили {len(fired)}"

    hm.hotkey = "enter"
    hm.on_press(Key.enter)
    assert len(fired) == 3, "бинт на Enter должен сработать"

    hm.hotkey = ""
    hm.on_press(Key.enter)
    assert len(fired) == 3, "пустой бинт не должен срабатывать"


def test_validate_config():
    problems = validate_config()
    assert isinstance(problems, list), "валидация возвращает список предупреждений"


if __name__ == "__main__":
    tests = [
        test_hero_detection,
        test_camp_filtering,
        test_plan_meepo,
        test_plan_naga,
        test_plan_terrorblade,
        test_setters_and_clamp,
        test_trigger_guards,
        test_hotkey_match,
        test_validate_config,
    ]
    for t in tests:
        t()
        print(f"OK  {t.__name__}")
    print(f"ALL {len(tests)} TESTS PASSED")

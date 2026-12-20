import time

import pytest

from g513rgb import config
from g513rgb.engine import FRAME_S, IDLE_AFTER_S, IDLE_S, REFRESH_S, Engine
from g513rgb.protocol import DeviceNotFound


class FakeKeyboard:
    def __init__(self):
        self.calls = []
        self.fail = False

    def set_keys(self, colors):
        if self.fail:
            raise OSError(19, "No such device")
        self.calls.append(("keys", dict(colors)))

    def effect(self, *args):
        self.calls.append(("effect", args))

    def close(self):
        pass


@pytest.fixture
def setup(tmp_path):
    path = tmp_path / "config.json"
    kb = FakeKeyboard()
    statuses = []
    engine = Engine(open_device=lambda: kb, config_path=path, report=lambda ok, msg: statuses.append(ok))
    return path, kb, engine, statuses


def write(path, **kw):
    c = config.normalize({"keys": {}})
    c.update(kw)
    config.save(c, path)
    time.sleep(0.01)  # distinct mtime


def test_static_sends_once_then_refreshes(setup):
    path, kb, engine, _ = setup
    write(path)
    for i in range(5):
        engine.step(i * 0.04)
    assert len(kb.calls) == 1 and len(kb.calls[0][1]) == len(config.ALL_KEYS)
    engine.step(REFRESH_S + 1)
    assert len(kb.calls) == 2


def test_animation_only_sends_changed_keys(setup):
    path, kb, engine, _ = setup
    write(path, effects=[{"type": "blink", "keys": ["w", "a"], "period": 1000, "color": "#000000"}])
    engine.step(0.0)
    engine.step(0.6)
    assert set(kb.calls[1][1]) == {"w", "a"}


def test_config_change_is_picked_up(setup):
    path, kb, engine, _ = setup
    write(path)
    engine.step(0)
    write(path, hardware={"effect": "cycle", "color": "#ff0000", "period": 4000})
    engine.step(0.04)
    engine.step(0.08)
    assert kb.calls[-1] == ("effect", ("cycle", (255, 0, 0), 4000))
    assert sum(1 for c in kb.calls if c[0] == "effect") == 1


def test_reconnects_after_unplug(setup):
    path, kb, engine, statuses = setup
    write(path)
    engine.step(0)
    kb.fail = True
    engine.step(REFRESH_S + 1)
    assert engine.kb is None and statuses[-1] is False
    kb.fail = False
    engine.step(REFRESH_S + 1.1)  # still waiting to retry
    assert engine.kb is None
    engine.step(REFRESH_S + 10)
    assert engine.kb is kb and statuses[-1] is True


def test_missing_keyboard_reports_error(tmp_path):
    statuses = []

    def missing():
        raise DeviceNotFound("not plugged in")

    engine = Engine(open_device=missing, config_path=tmp_path / "c.json",
                    report=lambda ok, msg: statuses.append((ok, msg)))
    engine.step(0)
    assert statuses == [(False, "not plugged in")]


def test_breathing_respects_global_brightness_and_idle_sleep(setup):
    path, kb, engine, _ = setup
    write(path, brightness=50, hardware={"effect": "breathing", "color": "#00ffff", "period": 3000})
    wait_active = engine.step(0.0)
    assert wait_active == FRAME_S
    assert kb.calls[-1] == ("effect", ("breathing", (0, 128, 128), 3000))
    wait_idle = engine.step(IDLE_AFTER_S + 1.0)
    assert wait_idle == IDLE_S

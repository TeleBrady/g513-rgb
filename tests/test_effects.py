from g513rgb.config import normalize
from g513rgb.effects import is_animated, render


def cfg(effects, hardware=None):
    c = normalize({"keys": {"w": "#ffff00", "esc": "#0066ff", "z": "#808080"}})
    c["effects"] = effects
    c["hardware"] = hardware
    return c


def test_static_render_is_base_colors():
    frame = render(cfg([]), 123.4)
    assert frame["w"] == (255, 255, 0) and frame["esc"] == (0, 102, 255)


def test_blink_alternates():
    c = cfg([{"type": "blink", "keys": ["w"], "period": 1000, "color": "#000000"}])
    assert render(c, 0.25)["w"] == (255, 255, 0)
    assert render(c, 0.75)["w"] == (0, 0, 0)


def test_pulse_fades_to_second_color():
    c = cfg([{"type": "pulse", "keys": ["esc"], "period": 2000, "color": "#ffffff"}])
    assert render(c, 0)["esc"] == (0, 102, 255)
    assert render(c, 1.0)["esc"] == (255, 255, 255)


def test_rainbow_follows_key_brightness_and_moves():
    c = cfg([{"type": "rainbow", "keys": ["z"], "period": 4000, "spread": 1.0}])
    a, b = render(c, 0)["z"], render(c, 1)["z"]
    assert a != b
    assert max(a) == 128  # base #808080 -> 50% brightness


def test_layers_stack_in_order():
    c = cfg([{"type": "rainbow", "keys": ["w"], "period": 1000, "spread": 0},
             {"type": "blink", "keys": ["w"], "period": 1000, "color": "#000000"}])
    assert render(c, 0.75)["w"] == (0, 0, 0)


def test_is_animated():
    assert not is_animated(cfg([]))
    assert is_animated(cfg([{"type": "blink", "keys": ["w"], "period": 1000, "color": "#000000"}]))
    assert not is_animated(cfg([{"type": "blink", "keys": ["w"], "period": 1000, "color": "#000000"}],
                               hardware={"effect": "cycle", "color": "#ff0000", "period": 5000}))

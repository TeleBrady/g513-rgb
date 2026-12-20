from g513rgb.config import normalize
from g513rgb.effects import HW_EFFECTS, is_animated, render, render_hardware
from g513rgb.protocol import ALL_KEYS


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
    assert not is_animated(cfg([{"type": "blink", "keys": ["w"], "period": 1000, "color": "#000000",
                                 "enabled": False}]))
    assert not is_animated(cfg([{"type": "blink", "keys": ["w"], "period": 1000, "color": "#000000"}],
                               hardware={"effect": "cycle", "color": "#ff0000", "period": 5000}))


def test_wave_and_sparkle_and_muted_layer():
    c = cfg([
        {"type": "wave", "keys": ["esc", "num_enter"], "period": 2000, "color": "#0000ff", "spread": 1.0},
    ])
    frame = render(c, 0.25)
    assert frame["esc"] != frame["num_enter"]  # spatially separated keys differ

    muted = cfg([
        {"type": "blink", "keys": ["w"], "period": 1000, "color": "#000000", "enabled": False},
    ])
    assert render(muted, 0.75)["w"] == (255, 255, 0)

    sp = cfg([{"type": "sparkle", "keys": ["w", "esc", "z"], "period": 1000, "color": "#ffffff"}])
    f1 = render(sp, 0.1)
    assert f1 == render(sp, 0.1)  # deterministic
    # At least one key changes over the cycle
    samples = {render(sp, i * 0.05)["w"] for i in range(20)}
    assert len(samples) > 1


def test_global_brightness_scales_render():
    c = cfg([])
    c["brightness"] = 50
    frame = render(c, 0)
    assert frame["w"] == (128, 128, 0)
    c["brightness"] = 0
    assert render(c, 0)["w"] == (0, 0, 0)


def test_render_hardware_covers_all_effects():
    for eff in HW_EFFECTS:
        frame = render_hardware({"effect": eff, "color": "#00ffff", "period": 2000}, 0.5, brightness=100)
        assert set(frame) == set(ALL_KEYS)
        for rgb in frame.values():
            assert all(0 <= ch <= 255 for ch in rgb)
    # Breathing respects global brightness
    dim = render_hardware({"effect": "breathing", "color": "#ffffff", "period": 2000}, 1.0, brightness=50)
    assert dim["a"] == (128, 128, 128)

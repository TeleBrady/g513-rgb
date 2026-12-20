import json

from g513rgb import config
from g513rgb.protocol import ALL_KEYS


def test_defaults_cover_every_key():
    c = config.normalize({})
    assert set(c["keys"]) == set(ALL_KEYS)
    assert c["effects"] == [] and c["hardware"] is None


def test_migrates_section_format():
    c = config.normalize({"F keys": "#ff00ff", "Esc / Tab / Enter / Space": "#0066ff", "Arrows": "#00ff00"})
    assert c["keys"]["f5"] == "#ff00ff"
    assert c["keys"]["esc"] == "#0066ff"
    assert c["keys"]["up"] == "#00ff00"


def test_migrates_legacy_key_names():
    c = config.normalize({"keys": {"arrow_top": "#123456"},
                          "effects": [{"type": "blink", "keys": ["arrow_top", "bogus"], "period": 500}]})
    assert c["keys"]["up"] == "#123456"
    assert c["effects"][0]["keys"] == ["up"]
    assert c["effects"][0]["color"] == "#000000"


def test_drops_invalid_entries():
    c = config.normalize({"keys": {"a": "not a color"}, "effects": [{"type": "explode"}],
                          "hardware": {"effect": "nope"}})
    assert c["keys"]["a"] == config.DEFAULT_COLOR
    assert c["effects"] == [] and c["hardware"] is None


def test_save_load_roundtrip(tmp_path):
    path = tmp_path / "config.json"
    c = config.normalize({"keys": {"a": "#010203"}, "hardware": {"effect": "breathing", "color": "#00ffff"}})
    config.save(c, path)
    assert config.load(path) == c
    assert json.loads(path.read_text())["version"] == config.VERSION
    assert not path.with_suffix(".tmp").exists()


def test_brightness_and_profiles_roundtrip(tmp_path):
    path = tmp_path / "config.json"
    c = config.normalize({"keys": {"w": "#00ff00"}, "brightness": 150})
    assert c["brightness"] == 100
    c["brightness"] = 60
    config.save_profile(c, "Gaming")
    assert c["active_profile"] == "Gaming"
    c["keys"]["w"] = "#ff0000"
    c["brightness"] = 100
    assert config.load_profile(c, "Gaming") is True
    assert c["keys"]["w"] == "#00ff00" and c["brightness"] == 60
    config.save(c, path)
    reloaded = config.load(path)
    assert reloaded == c
    assert config.delete_profile(reloaded, "Gaming") is True
    assert reloaded["active_profile"] is None and reloaded["profiles"] == {}


def test_effect_enabled_and_new_types():
    c = config.normalize({
        "keys": {},
        "effects": [
            {"type": "wave", "keys": ["a", "a", "b"], "period": 3000, "color": "#00e1ff", "spread": 2.0,
             "enabled": False},
            {"type": "sparkle", "keys": ["c"], "period": 1500, "color": "#ffffff"},
        ],
    })
    assert len(c["effects"]) == 2
    assert c["effects"][0]["keys"] == ["a", "b"]  # deduplicated
    assert c["effects"][0]["enabled"] is False
    assert c["effects"][0]["spread"] == 2.0
    assert c["effects"][1]["enabled"] is True


def test_history_undo_redo_and_limit():
    h = config.History({"v": 0}, limit=3)
    assert not h.can_undo and not h.can_redo
    assert h.push({"v": 0}) is False  # unchanged ignored
    assert h.push({"v": 1}) is True
    assert h.push({"v": 2}) is True
    assert h.push({"v": 3}) is True  # evicts v=0 due to limit=3
    assert h.undo() == {"v": 2}
    assert h.undo() == {"v": 1}
    assert h.undo() is None
    assert h.redo() == {"v": 2}
    h.push({"v": 99})  # truncates redo branch
    assert not h.can_redo
    assert h.undo() == {"v": 2}

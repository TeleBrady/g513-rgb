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

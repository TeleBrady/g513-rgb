import pytest

from g513rgb import cli, config, presets
from g513rgb.protocol import ALL_KEYS


def test_all_builtin_presets_normalize_cleanly():
    for pid, label, desc, swatches, _ in presets.PRESETS:
        assert label and desc and len(swatches) == 4
        snap = presets.build_preset(pid)
        norm = config.normalize(snap)
        assert set(norm["keys"]) == set(ALL_KEYS)
        assert 0 <= norm["brightness"] <= 100
    with pytest.raises(ValueError):
        presets.build_preset("nonexistent")


def test_cli_brightness_presets_profiles_and_effects(monkeypatch, tmp_path, capsys):
    cfg_path = tmp_path / "config.json"
    monkeypatch.setattr(config, "CONFIG", cfg_path)
    monkeypatch.setattr(config, "LEGACY_CONFIG", tmp_path / "legacy.json")
    monkeypatch.setattr(cli, "engine_running", lambda: True)

    cli.main(["all", "112233"])
    assert config.load(cfg_path)["keys"]["a"] == "#112233"

    cli.main(["brightness", "65"])
    assert config.load(cfg_path)["brightness"] == 65
    cli.main(["brightness"])
    assert capsys.readouterr().out.strip() == "65%"

    cli.main(["add-effect", "wave", "w,a,s,d", "--color", "00ffaa", "--period", "2500", "--spread", "1.5"])
    loaded = config.load(cfg_path)
    assert len(loaded["effects"]) == 1
    assert loaded["effects"][0]["type"] == "wave"
    assert loaded["effects"][0]["keys"] == ["w", "a", "s", "d"]

    cli.main(["profile", "save", "Work"])
    capsys.readouterr()
    cli.main(["preset", "apply", "cyberpunk"])
    assert config.load(cfg_path)["keys"]["w"] == "#ffe600"
    assert config.load(cfg_path)["active_profile"] is None

    cli.main(["profile", "load", "Work"])
    assert config.load(cfg_path)["keys"]["a"] == "#112233"
    assert config.load(cfg_path)["active_profile"] == "Work"

    cli.main(["profile", "list"])
    assert "* Work" in capsys.readouterr().out

    cli.main(["status"])
    out = capsys.readouterr().out
    assert "Work" in out and "65%" in out

    cli.main(["profile", "delete", "Work"])
    assert config.load(cfg_path)["profiles"] == {}

    called = []
    monkeypatch.setattr(cli, "run", lambda: called.append(True))
    cli.main(["engine"])
    assert called == [True]

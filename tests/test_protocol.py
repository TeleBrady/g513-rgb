import pytest

from g513rgb import protocol as p


def test_key_codes_match_hid_usages():
    assert p.KEYS["a"] == 0x04
    assert p.KEYS["1"] == 0x1E
    assert p.KEYS["grave"] == 0x35
    assert p.KEYS["f1"] == 0x3A
    assert p.KEYS["up"] == 0x52
    assert p.KEYS["num_period"] == 0x63
    assert p.KEYS["menu"] == 0x65
    assert p.KEYS["ctrl_left"] == 0xE0
    assert p.KEYS["win_right"] == 0xE7


def test_resolve_key_accepts_aliases_and_case():
    assert p.resolve_key(" Arrow_Top ") == "up"
    assert p.resolve_key("del") == "delete"
    with pytest.raises(ValueError):
        p.resolve_key("nope")


def test_parse_color():
    assert p.parse_color("#ff8000") == (255, 128, 0)
    assert p.parse_color("00FF00") == (0, 255, 0)
    for bad in ("fff", "gg0000", ""):
        with pytest.raises(ValueError):
            p.parse_color(bad)


def test_key_packets_single_key():
    assert p.key_packets({}) == []
    packets = p.key_packets({"a": (255, 0, 0)})
    assert [len(x) for x in packets] == [64, 20]
    assert packets[0] == bytes.fromhex("12ff0c3a0001000e04ff0000") + bytes(52)
    assert packets[1] == bytes.fromhex("11ff0c5a") + bytes(16)


def test_key_packets_split_into_groups_of_14():
    colors = {k: (1, 2, 3) for k in p.ALL_KEYS}
    packets = p.key_packets(colors)
    keys = [x for x in packets if x[5] == 0x01]
    indicators = [x for x in packets if x[0] == 0x12 and x[5] == 0x40]
    assert len(keys) == -(-len(p.KEYS) // 14)
    assert len(indicators) == 1
    assert packets[-1][:4] == bytes.fromhex("11ff0c5a")
    sent = {x[8 + i * 4] for x in keys for i in range(14) if x[8 + i * 4]}
    assert sent == set(p.KEYS.values())


def test_effect_packet():
    pkt = p.effect_packet("breathing", (0, 255, 255), 3000)
    assert pkt == bytes.fromhex("11ff0d3c000200ffff0bb80bb800640b00000000")
    assert p.effect_packet("hwave", period_ms=5000)[13] == 1
    assert p.effect_packet("cycle", store=True)[16] == 1


def test_device_writes_packets(monkeypatch, tmp_path):
    dev = tmp_path / "hidraw"
    dev.write_bytes(b"")
    monkeypatch.setattr(p, "PACKET_GAP_S", 0)
    with p.G513(str(dev)) as kb:
        kb.set_keys({"esc": (1, 2, 3)})
    data = dev.read_bytes()
    assert len(data) == 64 + 20 and data[8:12] == bytes([0x29, 1, 2, 3])


def test_missing_device_raises(tmp_path):
    with pytest.raises(p.DeviceNotFound):
        p.G513(str(tmp_path / "missing"))

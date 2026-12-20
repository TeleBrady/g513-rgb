from g513rgb.layout import INDICATOR_DOTS, KEY_LABELS, LAYOUT, POS_X, POS_Y, SECTIONS
from g513rgb.protocol import ALL_KEYS, KEYS


def test_sections_partition_all_keys():
    seen = [k for _, _, keys in SECTIONS for k in keys]
    assert len(seen) == len(set(seen))
    assert set(seen) == set(ALL_KEYS)


def test_layout_keys_are_real_and_unique():
    names = [k for k, *_ in LAYOUT]
    assert len(names) == len(set(names)) == 104
    assert set(names) <= set(KEYS)
    assert {k for k, *_ in INDICATOR_DOTS} == {"backlight", "game", "caps", "scroll", "num"}


def test_layout_rows_do_not_overlap():
    boxes = [(x, y, x + w, y + h) for _, _, x, y, w, h in LAYOUT]
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            assert not (a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]), (a, b)


def test_positions_and_labels_cover_all_keys():
    assert set(POS_X) == set(ALL_KEYS)
    assert set(POS_Y) == set(ALL_KEYS)
    assert set(KEY_LABELS) == set(ALL_KEYS)
    assert all(isinstance(v, str) and v for v in KEY_LABELS.values())
    assert POS_Y["space"] > POS_Y["esc"]

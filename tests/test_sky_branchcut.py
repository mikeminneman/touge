import itertools
import os

import numpy as np
import pytest

from integrations import sky_branchcut as cut


def strips():
    source = []
    for labels, stride in [(range(24), 8), (range(14), 6), (cut.FAR, 6)]:
        pos = []
        indices = []
        for label in labels:
            first = len(pos)
            pos.extend(
                [[1, label * 0.001, i // 2 / (stride // 2 - 1)] for i in range(stride)]
            )
            for i in range(first, first + stride - 2, 2):
                indices.extend([i, i + 2, i + 1, i + 1, i + 2, i + 3])
        source.append({"pos": pos, "indices": indices})
    return source


def test_discard_only_complete_disconnected_and_matched_cards():
    assert cut.mesh_check(strips()).shape == (24, 2)
    damaged = strips()
    damaged[0]["indices"][0] = 8
    with pytest.raises(ValueError, match="topology"):
        cut.mesh_check(damaged)
    damaged = strips()
    damaged[2]["pos"][0][2] = 1
    with pytest.raises(ValueError, match="endpoints"):
        cut.mesh_check(damaged)
    damaged = strips()
    for vertex in damaged[0]["pos"][14 * 8 : 15 * 8]:
        vertex[0] *= -1
    with pytest.raises(ValueError, match="aligned"):
        cut.mesh_check(damaged)


def test_phase_only_selects_three_optional_cards_and_related_extras():
    angle = np.arange(24) * np.pi / 7
    tips = np.column_stack([np.cos(angle), np.sin(angle)])
    east = cut.selection(tips, 0)
    assert east == cut.selection(tips * 13, 0)
    assert not set(east) & set(cut.selection(tips, 1 << 31))
    assert set(cut.PAIRS).isdisjoint(range(14))
    assert set(cut.PAIRS.values()) <= set(cut.FREE)
    assert set(cut.FREE).isdisjoint({0, *cut.FAR})
    for group in itertools.combinations(cut.FREE, 3):
        code = cut.bits_for(group)
        assert code.bit_count() == 3 and 0 < code < 8192
    for invalid in ((2, 4), (2, 2, 6), (2, 4, 1), (0, 2, 4), (13, 12, 8)):
        with pytest.raises(ValueError, match="Invalid card"):
            cut.bits_for(invalid)


def test_horizon_requires_full_width_and_height_of_more_distant_backing():
    eye = np.zeros(3)
    root = np.array([10, 0, 0, 1, 2], float)
    edges = np.array([[1, 0], [2, 1], [2, 3]])
    strip = np.array([[20, y, 5] for y in [-3, -0.001, 0.001, 3]])
    assert cut.covers(eye, root, strip, edges)
    # Tiny disconnected hole, one exposed corner, and foreground occluder.
    assert not cut.covers(eye, root, strip, edges[[0, 2]])
    assert not cut.covers(eye, root, strip, edges[:2])
    assert not cut.covers(eye, root, strip * [1, 1, 0.95], edges)
    assert not cut.covers(eye, root, strip * [0.5, 1, 1], edges)
    assert not cut.covers(root[:3], root, strip, edges)


@pytest.mark.skipif(
    os.getenv("TOUGE_BRANCHCUT_REPLAY") != "1", reason="Private V9 packets"
)
def test_v9_distinct_eyes_and_exact_ledger():
    doc = cut.generate()
    assert cut.kit.sha(cut.ridge.encode(doc)) == cut.SHA256
    assert [row[1] for row in doc["rows"]] == [4427, 4473, 13199]
    assert sum(row[3] for row in doc["rows"]) == 2208
    assert len({row[2] for row in doc["rows"]}) == 3

"""Enforce species, owner and separation once the six reviews meet."""

import numpy as np
import pytest

from scripts import sky_sectors as ss


def plant(key="sector-c-v", model="touge_susuki_cut"):
    return [
        key,
        model,
        -128.1,
        901,
        0.1,
        0,
        0,
        0,
        1,
        1,
        1,
        1,
        0.45,
        0.55,
        "grass",
        "cut",
    ]


def test_packed_cells_handle_both_negative_axes_and_preserve_identity():
    seen = set()
    data, cells = ss.encode("c", [plant(), plant("sector-c-a", "touge_mat_leaf")], seen)
    assert cells == [[-2, -1, 2]]
    np.testing.assert_allclose(ss.xy(data), [[-128.1, -0.1]] * 2)
    assert seen == {"sector-c-v", "sector-c-a"}
    with pytest.raises(ValueError, match="repeated id"):
        ss.encode("c", [plant()], seen)
    with pytest.raises(ValueError, match="Incomplete"):
        ss.xy(data[:-1])


def test_only_approved_models_and_roles_in_their_own_section():
    for owner, row in (
        ("d", plant()),
        ("a", plant("sector-a-x")),
        ("c", plant(model="touge_susuki_crest")),
        ("c", plant(model="touge_hedge_bamboo")),
        ("c", plant(model="unknown")),
    ):
        with pytest.raises(ValueError):
            ss.encode(owner, [row], set())
    assert sum(pair[1] for pair in ss.REGISTRY.values()) == 13821


def test_spacing_rejects_both_cross_sector_and_control_clashes():
    assert ss.spacing([[0, 0], [0.2, 0]], [[1.0, 0]]) == {
        "to_existing": 0.8,
        "among_proposals": 0.2,
    }
    for point in (0.139, 0.861):
        with pytest.raises(ValueError, match="Coincident"):
            ss.spacing([[0.0, 0], [point, 0]], [[1.0, 0]])

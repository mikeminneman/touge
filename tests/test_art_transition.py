"""Reject a bad rim even when all control anchor positions match."""

import numpy as np
import pytest
import shapely as sh

from touge import art_transition as at
from touge import bank_detail
from touge import ground_art as ga


def fan():
    v = np.array(
        [[0.0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0], [5, 0, 0], [5, 5, 0]]
    )
    f = np.array([[0, 4, 5], [4, 1, 5], [1, 2, 5], [2, 3, 5], [3, 0, 5]])
    return v, f, v[:4].copy()


def test_split_perimeter_must_follow_original_oriented_line():
    v, f, r = fan()
    v[4, 2] = 0.00052
    v[3, 1] += 0.00033
    idx, receipt = at.join(v, f, r)
    assert idx.tolist() == [0, 1, 2, 3, 4]
    assert receipt["max_split_mm"] == pytest.approx(0.52)
    assert receipt["max_xyz_mm"] == pytest.approx(0.33)
    v[4, 2] = 0.00062
    with pytest.raises(ValueError, match="outside parent"):
        at.join(v, f, r)
    v[4, 2] = 0
    v[4, 0] = 11
    with pytest.raises(ValueError, match="outside parent"):
        at.join(v, f, r)


@pytest.mark.parametrize(
    "fault", ["missing", "winding", "point", "repeat", "fan", "double"]
)
def test_defective_registration_fails(fault):
    v, f, r = fan()
    if fault == "missing":
        f = f[1:]
    if fault == "winding":
        f = f[:, ::-1]
    if fault == "point":
        r[2, 2] += 0.00042
    if fault == "repeat":
        r[2] = r[1]
    if fault == "fan":
        f = np.vstack([f, f[0]])
    if fault == "double":
        f[1] = f[1, ::-1]
    with pytest.raises(ValueError):
        at.join(v, f, r)


def test_fade_keeps_every_face_touching_a_hold_clear():
    v, f, r = fan()
    road = np.array([[0, 67], [5, 67], [10, 67]], float)
    protected = np.arange(len(v)) == 0
    b, n = at.fringe(v, f, r, road, 6, protected)
    assert n["full_edge"] == 2
    assert b[[1, 2]].tolist() == [127, 127]
    assert not b[f[protected[f].any(1)]].any()
    with pytest.raises(ValueError, match="valid interior"):
        at.fringe(v, f, r, road - [0, 65], 6, protected)
    with pytest.raises(ValueError, match="outer"):
        at.edge_samples([[0, 0], [3, 3], [3, 0], [0, 3]])


def test_sparse_rejects_a_collision_or_reserved_tag():
    a = np.array([0, 127, 0, 0], dtype="u1")
    b = np.array([0, 0, 59, 1], dtype="u1")
    assert at.sparse(a, b).tolist() == [256 + 127, 512 + 128 + 59, 768 + 129]
    for wrong in (a, b[:3], b.astype(float), np.array([0, 0, 128, 0], "u1")):
        with pytest.raises(ValueError):
            at.sparse(a, wrong)


def test_lanceolate_leaf_tile_is_periodic_and_repeatable():
    a = bank_detail.bamboo(128)
    np.testing.assert_array_equal(a, bank_detail.bamboo(128))
    assert a.shape == (128, 128, 3) and a.dtype == np.uint8
    for dim in [0, 1]:
        p = np.moveaxis(a.astype(float), dim, 0)
        delta = np.abs(p - np.roll(p, 1, 0)).mean(axis=(1, 2))
        assert 0 < delta[0] < 2 * np.median(delta)
    with pytest.raises(ValueError):
        bank_detail.bamboo(300)


def test_understory_holds_whole_face_at_indeterminate_or_reserved_corner():
    xyz = np.array(
        [[7.0, -7, 0], [8, -7, 0], [8, -6, 0], [13, -7, 0], [14, -7, 0], [14, -6, 0]]
    )
    f = np.arange(6).reshape(-1, 3)
    x = np.arange(24.0)
    road = {"s": x, "xy": np.column_stack([x, x * 0]), "edges": np.full((24, 2), 2.0)}
    rule = {"guide": [1, 22], "setback": [1.0, 12.0], "fade": 2.0, "side": "right"}
    habitat = sh.box(3, -20, 19, 0)
    grid = ga.Grid.along(road["xy"])
    field = ga.empty_field(grid.size)
    field["ok"] = True
    field["middle"] = 3
    permitted = np.ones(6, dtype=bool)

    def render():
        return at.understory(
            xyz, f, road, [0, 0, 0], grid, field, habitat, rule, permitted
        )

    assert render()[1]["faces"] == 2
    permitted[1] = False
    assert render()[0].tolist() == [0, 0, 0, 127, 127, 127]
    permitted[1] = True
    field["ok"][grid.index(xyz[[1]])] = False
    assert render()[1]["faces"] == 1
    rule["side"] = "left"
    with pytest.raises(ValueError, match="candidate"):
        render()
    rule["side"] = "right"
    field["upper"] = 4
    with pytest.raises(ValueError, match="empty"):
        render()

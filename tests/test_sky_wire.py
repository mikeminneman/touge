"""Synthetic inputs only. The actual signed roadside strips stay private."""

import numpy as np
import pytest

from integrations import sky_wire as wire


def fixture():
    v = np.zeros((1, 8), dtype=wire.gv.VERTEX)
    v["xyz"][0, :4] = [[0, 5, 2], [1, 5, 2], [1, 5, 1.974], [0, 5, 1.974]]
    v["normal"][0, :4] = [0, 127, 0]
    v["slot"] = 31
    v["uv"][0, :4] = [[0, 0], [2, 0], [2, 1], [0, 1]]
    v["bgra"] = 255
    v[0, 4:] = v[0, :4]
    v["normal"][0, 4:] *= -1
    return v


def test_preserve_every_coordinate_and_second_normal():
    a = fixture()
    before = a.copy()
    data = wire.encode_quads(a)
    assert len(data) == 44
    f = np.frombuffer(data, dtype="<f4", count=10)
    np.testing.assert_array_equal(f[[0, 1, 2]], a["xyz"][0, 0])
    np.testing.assert_array_equal(f[[0, 1, 3]], a["xyz"][0, 3])
    np.testing.assert_array_equal(f[[4, 5, 6]], a["xyz"][0, 1])
    np.testing.assert_array_equal(f[[4, 5, 7]], a["xyz"][0, 2])
    np.testing.assert_array_equal(f[8:10], a["uv"][0, :2, 0])
    np.testing.assert_array_equal(
        np.frombuffer(data, dtype="i1", count=3, offset=40), a["normal"][0, 4]
    )
    assert data[-1] == 31
    np.testing.assert_array_equal(a, before)


@pytest.mark.parametrize(
    "field,k,j,value",
    [
        ("xyz", 0, 0, 0.1),
        ("xyz", 2, 2, 1.9),
        ("xyz", 2, 1, 5.1),
        ("uv", 0, 1, 0.01),
        ("uv", 2, 0, 2.1),
        ("normal", 4, 1, 127),
        ("bgra", 7, 2, 254),
        ("xyz", 2, 2, np.nan),
    ],
)
def test_changed_or_nonvertical_cables_fail(field, k, j, value):
    a = fixture()
    a[field][0, k, j] = value
    if field in ("uv", "xyz"):
        a[field][0, k + 4, j] = value
    with pytest.raises(ValueError):
        wire.encode_quads(a)


def test_changed_back_face_or_slot_fails():
    for field in ["xyz", "slot"]:
        a = fixture()
        a[field][0, 4] += 1
        with pytest.raises(ValueError):
            wire.encode_quads(a)


def group():
    return {
        "id": "road/guardrail/left/1",
        "bands": [[i, i + 1] for i in range(4)],
        "parts": [[31, i, i + 1] for i in range(4)],
    }


def test_rail_allowlist_is_explicit_and_unique():
    g = group()
    rail, n = wire.permitted([g, {"id": "path/fence"}], 8)
    assert n == 1
    np.testing.assert_array_equal(rail, [True] * 4 + [False] * 4)
    for rows in [
        [g, g],
        [{**g, "id": "utility/line"}],
        [{**g, "parts": []}],
        [{**g, "bands": g["bands"][:3]}],
    ]:
        with pytest.raises(ValueError):
            wire.permitted(rows, 8)


def test_half_quad_or_unregistered_geometry_never_joins_a_range():
    first = np.full(23, -1)
    first[[0, 4, 10, 18]] = [11, 12, 14, 16]
    assert wire.ranges(first) == [[0, 2], [30, 1], [54, 1]]
    assert wire.ranges(np.full(8, -1)) == []

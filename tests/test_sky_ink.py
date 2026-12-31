import json
import os
import zlib

import numpy as np
import pytest
from scipy.spatial import cKDTree

from integrations import sky_ink as s


def test_exact_white_strip_with_neighbour_and_reversed_host_edges():
    left = [[0, 0, 0], [1, 0, 0], [1, 0.15, 0], [0, 0.15, 0]]
    paint = np.array(left)[[[0, 1, 2], [0, 2, 3]]]
    road = np.array([[[0, 0, 0], [0, -0.1, 0], [1, 0, 0]]])
    apron = np.array([[[0, 0.15, 0], [1, 0.15, 0], [1, 0.3, 0]]])
    edges, k = s.paired({2: road, 6: paint, 11: apron})
    assert len(edges) == 4 and sorted(k) == [0, 0, 2, 11]
    with pytest.raises(ValueError, match="Ambiguous"):
        s.paired({2: road, 6: paint, 11: road})
    with pytest.raises(ValueError, match="Reversed"):
        s.paired({2: road, 6: paint[:, ::-1], 11: apron})
    with pytest.raises(ValueError, match="nonmanifold"):
        s.boundary(np.tile(paint, (3, 1, 1)))


def solve(span=0.15, *, seam=False, missing=False, angle=0.0, offset=0.0):
    x = np.linspace(-2, 2, 33)
    one = np.array([x, x * 0]).T
    other = np.array([x[::-1], x * 0 + span]).T
    edges = np.concatenate([np.stack([p[:-1], p[1:]], 1) for p in (one, other)])
    if seam:
        edges[14, 0, 1] += 0.03
    rot = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])
    host = np.repeat([2, 11], 32)
    if missing:
        host[46] = 0
    xy, t, k = s.cloud(edges @ rot, host)
    d = np.array([[0.0, offset], [0.0, span * 0.5], [0.0, span + 0.4]])
    return s.fit(d @ rot, cKDTree(xy), xy, t, k)


@pytest.mark.parametrize("angle", [0.0, 0.3, 1.57, -2.0, 3.13])
def test_signed_position_on_both_sides_of_line(angle):
    ok, coeff = solve(angle=angle)
    assert ok.all()
    np.testing.assert_allclose(coeff[:, 2], [-0.075, 0, 0.475], atol=1.0e-9)
    np.testing.assert_allclose(coeff[:, 3], -0.075)
    np.testing.assert_allclose(np.linalg.norm(coeff[:, :2], axis=1), 1.0)


def test_reject_gaps_bends_and_out_of_range_widths():
    for kw in ({"missing": True}, {"seam": True}, {"span": 0.07}, {"span": 0.275}):
        assert not solve(**kw)[0].any()


def test_same_field_on_both_sides_of_page_seams():
    nodes = np.array(
        [
            [7, 7, 0, 1, 0.1, -0.075],
            [8, 7, 0, 1, 0.1, -0.075],
            [8, 8, 0, 1, 1.1, -0.075],
        ]
    )
    data = s.pack(nodes).reshape(-1, 4)
    for x, y, *v in nodes:
        p = int(y // 8 * s.BLOCKS[0] + x // 8)
        off = data[p // 4, p % 4]
        np.testing.assert_allclose(data[int(off + 8 * (y % 8) + x % 8)], v)
    with pytest.raises(ValueError, match="Duplicate"):
        s.pack(np.vstack((nodes, nodes)))
    with pytest.raises(ValueError, match="extent"):
        s.pack(np.array([[-1, 0, 0, 1, 0, 0.1]]))


@pytest.mark.skipif(not os.environ.get("TOUGE_INK_REPLAY"), reason="private V9 replay")
def test_private_registration_is_reproducible():
    doc, payload = s.create()
    control = (s.OUT / "lab-ink.json").read_bytes()
    assert s.sha(control) in (s.BASE.parents[3] / "sky-ink.mjs").read_text()
    assert json.loads(json.dumps(doc)) == json.loads(control)
    assert s.sha(zlib.decompress(payload)) == doc["raw"]
    assert payload == (s.OUT / doc["packet"]["file"]).read_bytes()

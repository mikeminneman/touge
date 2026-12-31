import hashlib
import json
import zlib

import numpy as np
import pytest
import shapely as sh

from integrations import sky_mikuni as m
from integrations import sky_mikuni_view as camera
from touge.project import sha


def test_distinct_air_photo_outlines_and_full_island_reservation():
    bays, island = m.outlines()
    assert bays["north"].disjoint(bays["south"])
    assert np.allclose(m.local(m.ISLAND) + m.FRAME, [43592.4, -86742.2])
    assert len(bays["south"].interiors) == 1 and 47.7 < island.area < 47.8
    assert (bays["south"] & island).area == 0
    assert np.allclose((m.local((4, 10)) - m.local((1, 1))), [0.6, -1.8])
    q = m.grid()
    assert np.allclose(q[0, 0], [500.05, -4650.95])
    assert np.allclose(q[-1, -1], [589.55, -4523.05])


def test_rejects_unsupported_ground_and_sharp_changes():
    p = np.array(
        [
            [0.0, 0.0, 0.0],
            [0.3, 0.0, 0.0],
            [0.0, 0.3, 0.0],
            [0.3, 0.3, 0.0],
            [0.2, 0.3, 0.3],
        ]
    )
    assert m.grade([[0.0, 0.0], [4.0, 4.0]], p)[0].tolist() == [True, False]
    p[-1, 2] = 0.46
    assert not m.grade([[0.0, 0.0]], p)[0][0]


def test_fades_inside_never_bridges_or_fills_isolated_holes():
    r = np.zeros((50, 50), bool)
    r[10:40, 10:40] = True
    r[20, 20] = False
    r[9, 9] = True
    s = m.alpha(m.adjacent(r))
    assert not (s[~r] != 0).any()
    assert s[20, 20] == s[9, 9] == 0 and s[30, 30] == 255
    assert 0 < s[10, 25] < s[11, 25] < 255


def test_whole_texel_check_rejects_island_spill_or_registration_shift():
    shape = sh.box(500.9, -4650.1, 501.31, -4649.69)
    b = np.zeros(m.SIZE[::-1], "u1")
    b[10:13, 10:13] = 70
    empty = sh.GeometryCollection()
    assert m.retain(b, shape, empty, empty).area == pytest.approx(0.09)
    island = sh.Point(501.298, -4649.702).buffer(0.001)
    for args in (
        (shape, island, empty),
        (shape, empty, island),
        (sh.affinity.translate(shape, 0.11), empty, empty),
    ):
        with pytest.raises(ValueError, match="spill"):
            m.retain(b, *args)
    with pytest.raises(ValueError, match="footprint"):
        m.retain(b.T, shape, empty, empty)


def test_mixed_and_verge_slots_only_with_half_open_en_bounds():
    b = np.full(m.SIZE[::-1], 255, "u1")
    xy = np.array([[520.0, -4620.0]] * 39)
    result = camera.sample(xy, np.arange(39), b)
    assert np.flatnonzero(result).tolist() == [1, 12]
    xy = np.array(
        [
            [500, -4651],
            [589.599, -4523.001],
            [589.6, -4523.001],
            [500, -4523],
            [499.999, -4651],
        ]
    )
    assert camera.sample(xy, np.ones(len(xy)), b).tolist() == [255, 255, 0, 0, 0]


@pytest.mark.skipif(
    not (m.WEB / "lab-mikuni.json").exists(), reason="Local survey not generated"
)
def test_registered_pair_roundtrip_keeps_both_bays_away_from_island_and_edges():
    path = m.WEB / "lab-mikuni.json"
    assert sha(path) == m.PIN
    doc = json.loads(path.read_bytes())
    p = (m.WEB / doc["mask"]["file"]).read_bytes()
    assert hashlib.sha256(p).hexdigest() + ".bin" == doc["mask"]["file"]
    mask = np.frombuffer(zlib.decompress(p), dtype="u1").reshape(m.SIZE[::-1])
    assert hashlib.sha256(mask.tobytes()).hexdigest() == doc["raw"]
    assert m.label(mask > 0)[1] == 2
    assert np.count_nonzero(mask) == doc["cells"] == 206854
    bays, island = m.outlines()
    overlay = m.retain(
        mask, sh.union_all(list(bays.values())), island, sh.GeometryCollection()
    )
    assert overlay.distance(island) > 0.0
    assert (overlay & bays["north"]).area == pytest.approx(603.45)
    assert (overlay & bays["south"]).area == pytest.approx(1465.09)

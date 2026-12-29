"""Geometry and rejection tests without the private B43 assets."""

import numpy as np
import pytest

from integrations import toll_facades as tf
from integrations import toll_neighbours as tn
from integrations import toll_neighbours_survey as survey
from integrations import toll_stations_native as native

ORIGIN = np.array([43072.8238889594, -82134.17447920142, 907.9273217012517])


@pytest.fixture(scope="module")
def finish():
    return tf.atlas()


def test_new_atlas_has_distinct_nonoverlapping_tiles_and_gutters(finish):
    image, uv = finish
    assert image.size == (1024, 1024)
    bins = []
    for tile in uv.values():
        assert np.all((tile > 0) & (tile < 1))
        lo, hi = tile.min(0) * 1024, tile.max(0) * 1024
        assert np.all(lo // 256 == hi // 256)
        assert np.all(lo % 256 >= 6) and np.all(hi % 256 <= 250)
        bins.append(tuple(lo // 256))
    assert len(set(bins)) == len(tf.PALETTE) == 16


@pytest.mark.parametrize("name", survey.IDS)
def test_houses_place_on_authorised_roof_and_export_in_real_basis(name, finish):
    data = survey.load()
    r = data["roofs"][name]
    g = tf.House(r, data["sites"][r["site"]], finish[1])
    g.draw()
    for point in g.shape.exterior.coords:
        p = np.array(point)
        uv = p @ g.angle + g.centre
        assert abs(g.high(p) + g.level - survey.roof_z(r, uv)) < 1e-4
    key, v, f = next(g.meshes(ORIGIN))
    assert key == name and len(f) > 1000 and len(g.landings) > 0
    assert native.prepare_vertices(v, f, ORIGIN[2])[2] == 0
    assert len(np.unique(f)) == len(v)
    assert np.allclose(g.basis @ g.basis.T, np.eye(3), atol=1e-6)
    local = (v[:, :3] + ORIGIN - g.base) @ g.basis.T
    assert local[:, 2].max() >= g.high(np.zeros(2)) - 0.001
    assert local[:, 2].min() <= -1.3
    if name == "N2":
        peak = local[(local[:, 0] < -4.7) & (local[:, 2] > 3.3)]
        assert len(peak) > 0
        assert 960.83 < peak[:, 2].max() + g.level < 961.0


@pytest.mark.parametrize("role", tn.MASKS)
def test_site_masks_reject_split_and_external_faces(role):
    sites = {"hakone": {"origin_EN_m": [0, 0]}, "minami": {"origin_EN_m": [400, 0]}}
    n, s = tn.MASKS[role]
    tri = np.zeros((n + s, 3, 3))
    tri[n:, :, 0] = 400
    selection = tn.masks(tri, sites, role)
    assert selection["hakone"].sum() == n and selection["minami"].sum() == s
    assert not np.any(selection["hakone"] & selection["minami"])
    for change in (slice(1), slice(None)):
        damaged = tri.copy()
        damaged[0, change, 0] = 200
        with pytest.raises(ValueError, match="stale"):
            tn.masks(damaged, sites, role)


def test_concrete_areas_need_continuous_terrain_and_cap_above_every_corner():
    rim = np.array([[[0.0, 0.0, 0.04], [1, 0, 0.04], [1, 1, 0.04], [0, 1, 0.04]]])
    ground = rim[0, [[0, 1, 3], [1, 2, 3]]].copy()
    ground[:, :, 2] = 0
    assert tn.landing_check(rim, ground) == pytest.approx(0.04)
    for damaged in (ground[:1], np.vstack([ground, ground[:1]])):
        with pytest.raises(ValueError, match="terrain"):
            tn.landing_check(rim, damaged)
    for z in (0.033, 0.05, -0.68):
        damaged = ground.copy()
        damaged[1, 1, 2] = z
        with pytest.raises(ValueError, match="contact"):
            tn.landing_check(rim, damaged)

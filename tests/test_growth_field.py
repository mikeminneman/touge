"""Small public fixtures for the private Skyline growth pipeline."""

import shutil
from types import SimpleNamespace

import numpy as np
import pytest
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from integrations import growth_banks as banks
from integrations import growth_blend as blend
from integrations import growth_field as field
from integrations import growth_fit as fit
from integrations import growth_habitat as habitat
from integrations import growth_hedges as hedges
from integrations import growth_mats as mats
from integrations import growth_mix as mix
from integrations import growth_mow as mow
from integrations import growth_openings as oc
from integrations import growth_sites as sites
from integrations import growth_surface as surface
from integrations import growth_verge as verge
from integrations import growth_weave as weave
from integrations.growth_audit_source import transforms
from touge.project import sha


@pytest.mark.parametrize("tier", range(3))
def test_signed_tiles_are_stable_at_the_seam(tier):
    cells = np.array([[-1, -1], [0, -1], [0, 0], [-1, 0]])
    whole = sites.tile_points(cells, tier)
    individual = np.vstack([sites.tile_points([cell], tier) for cell in cells])
    assert np.array_equal(whole, individual)
    assert set(map(tuple, whole)) == set(
        map(tuple, sites.tile_points(cells[::-1], tier))
    )
    assert np.all(
        np.floor(whole / sites.TILE) == np.repeat(cells, sites.PITCH[tier] ** 2, axis=0)
    )
    assert not cKDTree(whole).query_pairs(0.13 * sites.TILE / sites.PITCH[tier])


@pytest.mark.skipif(
    not surface.DOTNET.exists() and not shutil.which("dotnet"), reason="Needs .NET 10"
)
def test_triangle_sampler_rejects_multivalued_ground(tmp_path):
    p = np.array([[-2, -2], [2, -2], [2, 2], [-2, 2]], float)
    xyz = np.c_[p, 100 + 0.2 * p[:, 0] - 0.15 * p[:, 1]]
    faces = np.array([[0, 1, 2], [0, 2, 3]])
    extra = xyz.copy()
    extra[:, 2] += 0.03
    with surface.open_surface(
        {"grass": (xyz, faces), "rock": (extra, faces[:1])}, tmp_path
    ) as query:
        values = query([[-2, 2], [-1, 0], [0, 1], [1, 1.1]], True)
        assert np.allclose(
            values,
            [
                [99.3, 0.2, -0.15, 2],
                [99.8, 0.2, -0.15, 2],
                [99.85, 0.2, -0.15, 2],
                [100.035, 0.2, -0.15, 2],
            ],
        )
        assert np.isnan(query([[0, 0], [1, -1], [2, 2], [2.01, 1]])).all()
        with pytest.raises(ValueError, match="finite"):
            query([[1, np.nan]])
        assert query(np.empty((0, 2)), True).shape == (0, 4)


@pytest.mark.parametrize("plant", [*hedges.PLANTS, *mats.PLANTS])
def test_original_fans_have_complete_uv_and_stem_lods(plant):
    kit = hedges if plant in hedges.PLANTS else mats
    last = 10_000
    for lod in range(3):
        shape = kit.model(plant, lod)
        assert shape == kit.model(plant, lod)
        vertices = np.array(shape["pos"])
        uv = np.array(shape["uv"])
        tris = np.array(shape["indices"]).reshape(-1, 3)
        assert len(tris) < last
        last = len(tris)
        assert np.array_equal(np.unique(tris), np.arange(len(vertices)))
        assert (vertices[:, 2] < 0).any() and (vertices[:, 2] > 0).any()
        assert len(uv) == len(vertices) and (uv > 0).all() and (uv < 1).all()
        assert not np.ptp(np.floor(uv[tris] * 2), axis=1).any()
        a, b, c = vertices[tris].transpose(1, 0, 2)
        assert (np.linalg.norm(np.cross(b - a, c - a), axis=1) > 1e-7).all()


def test_rounded_ir_keeps_signed_enu_and_both_width_axes(tmp_path):
    row = np.zeros(1, dtype=fit.ROW)
    row["pivot"] = 21.125
    row["site"] = 0
    row["width"] = 0.99
    row["scale"] = 0.46
    row["radius"] = 0.92
    row["role"] = "Skirt"
    row["high"] = 21.225
    rot = field.gf.tangent(np.array([[0.4, -0.15]]), np.array([0.72]))
    row["quat"] = Rotation.from_matrix(rot).as_quat()
    file = tmp_path / "test.jsonl"
    xy = np.array([[12.75, -7.41]])
    verge.save(file, row, [0.28], {"xy": xy})
    packed = next(mix.records(file))
    result = transforms([packed[2:12]])[0]
    assert np.allclose(result[:3], [12.75, -7.41, 21.125 + field.control.ORIGIN[2]])
    basis = (rot[0] * [0.99, 0.28, 0.46]) * np.array([[1], [-1], [1]])
    assert np.allclose(result[3:].reshape(3, 3), basis.T, atol=2e-8)
    assert packed[1] == "touge_mat_skirt" and packed[14:] == ["grass", "mow"]


def test_real_foot_contact_uses_south_sign_and_rejects_gap():
    xy = np.array([[2.0, -4.0]])
    slope = np.array([[0.24, -0.07]])
    flat = lambda p: p @ slope[0]
    base = flat(xy)
    matrix = field.gf.tangent(slope, np.array([0.0]))
    feet = np.array([[0.3, -0.2, -0.05], [0.0, 0.4, -0.05]])
    a, b = fit.contact(flat, xy, base, matrix, feet)
    assert np.allclose(a, b) and a[0] > 0.05
    a, b = fit.contact(
        lambda p: np.where(p[:, 1] < -4, np.nan, flat(p)), xy, base, matrix, feet
    )
    assert np.isnan(a + b).all()


@pytest.mark.parametrize("plant", mats.PLANTS)
def test_mats_account_for_all_vertices_after_crossfall(plant):
    points = np.vstack([mats.model(plant, lod)["pos"] for lod in range(3)]) * 0.01
    xy = np.array([[2.0, -1.0]])
    w, scale, across = np.array([0.83]), np.array([0.85]), np.array([0.34])

    def plane(pts):
        return pts[:, 0] * 0.15 - pts[:, 1] * 0.10

    result = weave.fit_mats(
        plane, points, xy, w, scale, np.array([0.5]), plane(xy)[:, None], across=across
    )
    ok, pivot, q, limits, minimum, maximum = result
    assert (
        ok[0] and pivot[0] < plane(xy)[0] and minimum[0] > 0.005 and maximum[0] < 0.173
    )
    rotated = Rotation.from_quat(q[0]).apply(points * [w[0], across[0], scale[0]])
    assert limits[0, 0] == pytest.approx(
        np.linalg.norm(rotated[:, :2], axis=1).max() + 0.015
    )
    assert limits[0, 1] == pytest.approx(rotated[:, 2].min() - 0.015)
    assert limits[0, 2] == pytest.approx(rotated[:, 2].max() + 0.015)
    invalid = weave.fit_mats(
        lambda p: np.full(len(p), np.nan),
        points,
        xy,
        w,
        scale,
        np.array([0.5]),
        plane(xy)[:, None],
    )
    assert not invalid[0][0]


def test_plant_envelope_includes_buried_tips():
    plant = SimpleNamespace(radius_m=0.6, height_m=0.1, bottom_m=-0.4)
    tilt = Rotation.from_euler("x", 0.66)
    r, b, t = fit.bounds(
        np.array([0]), tilt.as_matrix()[:, 2][None, :], np.ones(1), np.ones(1), plant
    )
    rim = np.arange(37) * np.pi / 18
    for h in (-0.4, 0.1):
        p = tilt.apply(
            np.c_[0.6 * np.cos(rim), 0.6 * np.sin(rim), np.full(len(rim), h)]
        )
        assert np.linalg.norm(p[:, :2], axis=1).max() < r[0]
        assert b[0] < p[:, 2].min() <= p[:, 2].max() < t[0]


def test_exclude_duplicate_anchors_prefer_tallest():
    xy = np.array([[1.0, 1.0], [0.99, 1.0], [1.0, 1.0], [3.0, 1.0]])
    picked = banks.select(xy, np.ones(4), np.arange(4.0))
    assert picked.tolist() == [False, False, True, True]
    assert not len(banks.select(xy[:0], np.ones(0), np.ones(0)))


def test_intersecting_rays_never_promote_to_cleared():
    sky = np.array([[[0.0, 0, 0], [100.0, 0, 10]], [[0.0, 0.6, 0], [100.0, 0, 10]]])
    water = np.array([[[0.0, 5.0, 2.0], [30.0, 5.0, 2.0]]])
    xy = np.array([[10.0, 0.0], [10.0, 0.26], [10.0, 5.0], [10.0, 11.0]])
    rows = np.zeros(len(xy), dtype=fit.ROW)
    rows["low"] = 0.5
    rows["high"] = 2.1
    rows["radius"] = 0.09
    status = oc.classify(0.0, xy, rows, sky, water, np.array([True, False]))
    assert status.tolist() == [1, 2, 3, 0]
    assert not np.any(oc.classify(0.0, xy, rows, sky, water, np.zeros(2, bool)) == 1)


def test_thickets_need_direct_support_and_permission():
    data = {
        "xy": np.zeros((6, 2)),
        "guide": np.full(6, 500.0),
        "timed": np.full(6, 250.0),
        "left": np.ones(6, bool),
        "habitat": np.array(["wood"] * 5 + ["managed"]),
        "pavement_m": np.full(6, 4.0),
        "soft_m": np.full(6, 4.0),
        "hard_m": np.full(6, 4.0),
        "terrain": np.zeros((6, 4)),
        "residual": np.zeros(6),
        "obs": np.full((6, 4), 7),
    }
    data["timed"][1] = 20.0
    data["residual"][2] = np.nan
    data["obs"][3, 2] = 2
    data["soft_m"][4] = 0.2
    assert habitat.supported(data, np.full(6, 2.0)).tolist() == [
        True,
        False,
        False,
        False,
        False,
        False,
    ]
    assert not habitat.supported(data, np.full(6, 0.45)).any()


def test_staggered_verge_follows_both_edges():
    bounds = np.array([[[-4.0, 0.0], [4.0, 0.0]], [[-4.0, 14.0], [4.0, 14.0]]])
    a = mow.scatter(bounds)
    assert np.array_equal(a, mow.scatter(bounds))
    assert (np.abs(a[:, 0]) > 4.0).all()
    assert not np.array_equal(a[a[:, 0] < 0, 1], a[a[:, 0] > 0, 1])
    along, across, height, yaw = verge.sizes(
        np.array([[0.43, 0.1]]), np.array([0.9]), np.array([0.3]), np.array([0.5]), 0
    )
    assert along > across > 0 and 0.31 < height < 0.55
    assert abs(0.43 * np.cos(yaw[0]) - 0.1 * np.sin(yaw[0])) < 1e-10


def test_blend_rejects_wrong_or_repeated_inputs(tmp_path):
    file = tmp_path / "layer.jsonl"
    file.write_bytes(b"one\ntwo\n")
    reg = tmp_path / "ticket.json"
    layer = mix.layer("example", file, {})
    mix.put(reg, {"layers": [layer]})
    assert blend.registered(reg, sha(reg))["layers"] == [layer]
    with pytest.raises(ValueError, match="parent"):
        blend.registered(reg, "0" * 64)
    mix.put(reg, {"layers": [layer, layer]})
    with pytest.raises(ValueError, match="altered"):
        blend.registered(reg, sha(reg))
    mix.put(reg, {"layers": [layer]})
    file.write_bytes(b"wrong")
    with pytest.raises(ValueError, match="altered"):
        blend.registered(reg, sha(reg))


def test_filter_exact_bytes_no_truncated_mask(tmp_path):
    p = tmp_path / "raw"
    p.write_bytes(b"one\ntwo\nthree\n")
    assert mix.subset(p, tmp_path / "picked", [True, False, True]) == 2
    assert (tmp_path / "picked").read_bytes() == b"one\nthree\n"
    with pytest.raises(ValueError):
        mix.subset(p, tmp_path / "wrong", [True])

"""Regional terrain, registration and private-package checks without any downloads."""

import importlib.util
from pathlib import Path

import numpy as np
import pytest
import shapely as sh
from PIL import Image
from scipy.spatial.transform import Rotation

from touge import horizon

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("vista", ROOT / "integrations/horizon.py")
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


def test_projected_shore_east_of_pilot_and_water_registration():
    lake, level, fields = horizon.read_lake(
        ROOT / "routes/hakone.lake.geojson", [43047.205, -84760.753]
    )
    assert 970 < lake.bounds[0] < 975 and -5095 < lake.bounds[1] < -5080
    assert level == 723 and "OpenStreetMap" in fields["attribution"]
    assert lake.area == pytest.approx(7.0434e6, rel=0.0001)
    slabs = []
    for _, strip, t in adapter.water_transforms(lake, level, [500, 926, -378]):
        local = np.array(strip["line"])
        local = np.vstack([local, local[::-1] - [0, strip["height_m"], 0]])
        ir = Rotation.from_quat(t["rotation"]).apply(local) + t["position"]
        assert np.allclose(ir[:, 1], level, atol=1e-6)
        slabs.append(sh.Polygon(ir[:, [0, 2]] * [1, -1]))
    union = sh.union_all(slabs)
    assert lake.difference(union).area < 0.01
    assert abs(sum(p.area for p in slabs) - union.area) < 0.01
    assert union.area < lake.area * 1.15


def test_terrarium_tile_join_and_refuse_missing_cache(tmp_path, monkeypatch):
    for col, h in [(12, 823), (13, 825)]:
        rgb = np.tile([128 + h // 256, h % 256, 128], (256, 256, 1)).astype("u1")
        Image.fromarray(rgb).save(tmp_path / f"{col}_9.png")
    xy = np.array([[13 - 0.5 / 256, 9.5], [13, 9.5], [13 + 0.5 / 256, 9.5]])
    monkeypatch.setattr(horizon, "tile_xy", lambda point: point)
    values, sources = horizon.regional_heights(tmp_path, xy, fetch=False)
    np.testing.assert_allclose(values, [823.5, 824.5, 825.5])
    assert sorted(sources) == ["12/12/9", "12/13/9"]
    with pytest.raises(FileNotFoundError):
        horizon.regional_heights(tmp_path, xy + 1, fetch=False)


def test_original_boundary_reused_and_seam_damage_rejected():
    xy = sh.get_coordinates(sh.segmentize(sh.box(-231, -174, 198, 120), 4).exterior)[
        :-1
    ]
    rim = np.c_[xy, 810 + 0.03 * xy[:, 0]].astype("<f4")

    def dem(p):
        return np.full(len(p), 820.0), {}

    v, f, summary = horizon.build(rim, [0, 0], dem, extent=4608)
    assert summary["triangles"] == len(f) and len(f) < 600_000
    horizon.validate_rim(v, f, rim)
    with pytest.raises(ValueError, match="boundary"):
        damaged = v.copy()
        damaged[9, 2] += 0.03
        horizon.validate_rim(damaged, f, rim)
    with pytest.raises(ValueError, match="seam"):
        horizon.validate_rim(v, f[~(f == 3).any(axis=1)], rim)
    with pytest.raises(ValueError, match="near surveyed"):
        horizon.build(rim, [0, 0], dem, sh.box(-10, -10, 10, 10), 800, extent=4608)


def test_water_affects_only_background():
    lake = sh.box(0, 0, 100, 100)
    xy = np.array([[-125, 50], [-3, 50], [5, 50], [50, 50], [101, 50], [301, 50]])
    z = np.array([630, 645, 771, 891, 737, 820.0], float)
    horizon._waterbed(z, xy, lake, 723)
    assert z[0] == 630 and z[-1] == 820
    assert z[1] > 723 and z[2] < 723 and z[3] < 723 and z[4] > 723
    assert np.array_equal(adapter.ripples(), adapter.ripples())


def test_verify_horizon_rejects_wrong_counts_and_absent_water():
    stage = {
        "id": "pass",
        "validation": {
            "horizon": {
                "triangles": 450,
                "water_strips": 2,
                "lake_level_m": 800,
                "albedo_sha256": "abc",
                "atlas_source": "procedural",
            }
        },
    }
    vista = {
        "source_triangles": 450,
        "triangles": 440,
        "dropped_under_ground": 10,
        "nearest_to_centreline_m": 62,
        "uv": "TEXCOORD_0",
        "albedo_sha256": "abc",
    }
    objects = {
        "strip:" + adapter.TEXTURE: f"8 triangles, {adapter.TEXTURE} through a MIC"
    }
    report = {
        "stage": "pass",
        "options": {"visuals_vista": True},
        "cell": {
            "visuals": {
                "vista": vista,
                "objects": objects,
                "materials": ["MI_touge_vista"],
            }
        },
    }
    assert adapter.verify(stage, report)["lake_triangles"] == 8
    for field, value in [
        ("source_triangles", 410),
        ("triangles", 439),
        ("nearest_to_centreline_m", 2),
        ("albedo_sha256", "stale"),
        ("uv", "world"),
    ]:
        old = vista[field]
        vista[field] = value
        with pytest.raises(ValueError):
            adapter.verify(stage, report)
        vista[field] = old
    materials = report["cell"]["visuals"]["materials"]
    materials[0] = "MI_Terrain9MatBlend1001"
    with pytest.raises(ValueError, match="host-projected"):
        adapter.verify(stage, report)
    materials[0] = "MI_touge_vista"
    objects.clear()
    with pytest.raises(ValueError, match="lake"):
        adapter.verify(stage, report)


def test_sightline_uses_the_same_registered_region_as_the_builder(monkeypatch):
    stage = {
        "id": "skylineReverse",
        "validation": {"horizon": {"lake_sha256": "stale"}},
    }
    monkeypatch.setattr(adapter.terrain_ir, "_read", lambda _: (stage, None, None))
    with pytest.raises(ValueError, match="Stale lake"):
        adapter.sightlines(ROOT)
    stage["id"] = "../skyline"
    with pytest.raises(ValueError, match="Invalid stage"):
        adapter.sightlines(ROOT)


def test_sightline_can_be_blocked_on_either_side():
    def low(x, y):
        return np.ma.array(np.zeros_like(x))

    def ridge(x, y):
        return np.ma.array(110 * ((x > 10) & (x < 30)))

    result = adapter.sample_views(
        np.array([0, 0, 100]),
        np.array([0, 1]),
        np.array([[500, 500], [-500, 500]]),
        50,
        ridge,
        low,
    )
    assert result["heading_deg"] == 0 and len(result["targets"]) == 1
    hit = result["targets"][0]
    assert hit["bearing_deg"] == 315 and hit["right_deg"] == -45
    assert hit["range_m"] == pytest.approx(707.1)


def test_cover_check_catches_an_overhang_hidden_by_the_one_metre_mask():
    plan = np.array(
        [
            [10, 10],
            [310, 10],
            [310, 310],
            [10, 310],
            [50, 50],
            [50, 250],
            [250, 50],
            [-200, 50],
        ],
        dtype="f4",
    )
    faces = np.array([[4, 5, 6], [4, 5, 7]])
    good = adapter.cover_estimate(plan, faces, 4)
    counts = {"dropped_under_ground": 1, "vertices_sunk_under_ground": 2}
    adapter.validate_cover(good, counts)
    with pytest.raises(ValueError, match="Unconfirmed"):
        adapter.validate_cover(good, dict(counts, dropped_under_ground=0))
    # 9 cm beyond the boundary, but still in a covered metre cell. Triangle
    # counts alone would fail to detect the sliver removed outside the rim.
    plan[4, 0] = 1
    bad = adapter.cover_estimate(plan, faces, 4)
    assert bad["uncovered_m2"] > 0
    with pytest.raises(ValueError, match="beyond"):
        adapter.validate_cover(bad, counts)


def test_adaptive_uv_roundtrip_and_registered_projected_colour():
    extent, size = 4608, 256
    a = horizon._offsets(size, extent)
    uv = horizon.colour_uv(np.c_[a, -a], [0, 0], extent)
    expected = (np.arange(size) + 0.5) / size
    np.testing.assert_allclose(uv[2:-2, 0], expected[2:-2], atol=1e-7)
    assert np.array_equal(uv[:, 0], uv[:, 1]) and (0 < uv.min() < uv.max() < 1)
    assert a[129] - a[128] < a[15] - a[14]

    # Off-centre geometry and a nonzero projected origin catch sign errors
    # as well as textures that drift into the host placement frame.
    origin = np.array([43000, -84000])
    centre = np.array([-140, 570])
    vertices = np.array(
        [
            [-extent, -extent, 800],
            [extent, -extent, 800],
            [extent, extent, 800],
            [-extent, extent, 800],
        ]
    )
    vertices[:, :2] += centre
    faces = np.array([[0, 1, 2], [0, 2, 3]])
    rim = vertices.copy()
    rim[:, :2] = (rim[:, :2] - centre) // 16 + centre
    lake = sh.box(1100, -2300, 2700, -900)

    def colour(batch):
        assert batch.ndim == 2 and batch.shape[1] == 2
        x, y = (batch - origin - centre).T
        return np.c_[200 * (x > 0), 200 * (y > 0), x * 0].astype("u1")

    args = (vertices, faces, rim, lake, size)
    uv, rgb = horizon.colour_layer(*args, sampler=colour, origin=origin)
    assert uv[0, 0] < uv[1, 0] and uv[1, 1] > uv[2, 1]
    preview = np.asarray(horizon.atlas_overview(rgb, extent, size=128))
    assert preview[12, 110].tolist() == [200, 200, 0]
    assert preview[12, 20].tolist() == [0, 200, 0]
    assert preview[100, 90].tolist() == [42, 78, 90]
    assert np.array_equal(
        horizon.colour_layer(*args)[1], horizon.colour_layer(*args)[1]
    )
    with pytest.raises(ValueError, match="RGB"):
        horizon.colour_layer(*args, sampler=lambda batch: batch, origin=origin)


def test_private_builder_refuses_modified_upstream_source(tmp_path):
    spec = importlib.util.spec_from_file_location(
        "horizon_builder", ROOT / "integrations/horizon_builder.py"
    )
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    src = tmp_path / "original/tools/acr-ref/Visuals.cs"
    src.parent.mkdir(parents=True)
    src.write_text("modified", encoding="utf-8")
    with pytest.raises(ValueError, match="Unknown Visuals.cs"):
        helper.prepare(tmp_path / "original", tmp_path / "scratch")
    assert not (tmp_path / "scratch").exists()
    assert src.read_text(encoding="utf-8") == "modified"


def test_half_uv_diagnostic_separates_rendering_error_from_bad_registration():
    xy = np.array([[121, 202], [129, 202], [129, 210]], dtype=float)
    faces = np.array([[0, 1, 2]])
    uv = horizon.colour_uv(xy, [0, 0], 12288)
    good = adapter.uv_error(xy, uv, faces, [0, 0], 12288)
    bad = adapter.uv_error(xy, uv[:, ::-1], faces, [0, 0], 12288)
    assert 0 < good["0-512"] < 2
    assert bad["0-512"] > 300

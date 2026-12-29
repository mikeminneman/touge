"""Protect camera openings, provenance and both sides of a joined survey."""

import json
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

from touge import scenery


@pytest.fixture
def corridor(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "integrations")
    )
    import verge_corridor

    return verge_corridor


def test_sightline_frame_and_stage_binding(corridor, tmp_path):
    file = tmp_path / "peak.json"
    hashes = {"stage.json": "a", "collision.glb": "b", "tree-review.json": "c"}
    info = {
        "frame": "road",
        "sha256": hashes,
        "target_EN_m": [41000, -83000],
        "target_height_m": 2222,
    }
    file.write_text(json.dumps(info), encoding="utf8")
    with pytest.raises(ValueError, match="another frame"):
        corridor._targets(file, [], "another", hashes.copy())
    with pytest.raises(ValueError, match="another frame"):
        corridor._targets(file, [], "road", {**hashes, "tree-review.json": "stale"})
    points = corridor._targets(file, [(40000, -83100, 2240)], "road", hashes)
    assert points.tolist() == [[40000, -83100, 2240], [41000, -83000, 2222]]
    with pytest.raises(ValueError, match="absolute"):
        corridor._targets(None, [(10, np.nan, 2000)], "road", hashes)


def test_peak_rays_respect_cylinder_spread_range_and_height(corridor):
    # Plan bearing is due east. The sightline rises ~1 m at 10 m range.
    target = np.array([1000, 0, 101.32])
    eye = np.array([[0, 0, 1.32]])
    xy = np.array([[10, 0], [10, 0.65], [10, 0.9], [10, 0], [-10, 0], [1030, 0]])
    top = np.array([3, 3, 3, 1.5, 3, 120])
    result = corridor._sightline(eye, target, xy, top, np.full(len(xy), 0.5))
    assert result.tolist() == [False, False, True, True, True, True]
    # A reverse approach uses the same eye and target. Rotating this test
    # across the bearing wrap must not affect occlusion.
    flip = [-1, -1, 1]
    again = corridor._sightline(
        eye * flip, target * flip, xy * flip[:2], top, np.full(len(xy), 0.5)
    )
    np.testing.assert_array_equal(again, result)
    assert corridor._sightline(eye, target, xy[:0], top[:0], np.empty(0)).size == 0


def test_openings_change_sides_and_junctions_use_guide_not_clock(corridor):
    s = np.array([12.0, 12, 24, 24, 24, 41, 42])
    guide = s + 250
    left = np.array([False, True, False, True, False, False, False])
    bank = np.array([False, False, False, False, True, True, False])
    gaps = {"right": [(10, 16)], "left": [(25, 30)]}
    ok = corridor._thresholds(
        s, guide, np.full(7, 0.35), left, bank, gaps, [(306, 329, "island")]
    )
    assert ok.tolist() == [False, True, True, False, True, False, False]


def test_missing_or_excluded_zones_do_not_default_to_woodland(corridor):
    def zone(x, label):
        return {
            "geometry": sh.geometry.mapping(
                scenery._geographic(sh.box(43000 + x, -84000, 43001 + x, -83999))
            ),
            "properties": {"vegetation": label},
        }

    zones = [
        zone(0, "市街地"),
        zone(1, corridor.GRASS[0]),
        zone(2, corridor.WOOD[0]),
        zone(3, corridor.verge_sites.LOW_COVER[0]),
    ]
    xy = np.array([[x + 0.3, 0.4] for x in (0, 1, 1, 2, 2, 3, 4, 4)])
    near = np.array([True, False, True, False, True, False, False, True])
    kind = np.array([1, 0, 2, 1, 2, 1, 0, 1])
    ok, _ = corridor._vegetation(zones, np.array([43000, -84000, 900]), xy, kind, near)
    assert ok.tolist() == [False, True, False, False, True, True, False, True]


def test_uphill_is_separate_from_rail_band_and_channels(corridor):
    grid = np.array([[[0, -1, 0], [0, 1, 0]], [[20, -1, 0], [20, 1, 0]]], float)
    cables = [np.array([[0, -2, 0], [20, -2, 0]])]
    channels = {
        "d": {"category": "drainage_channel", "samples": [[0, 0, 5, 0], [3, 3, 5, 0]]}
    }
    xy = np.array([[2, 5], [7, 5], [9, 3], [11, 0], [13, -2.2], [15, -3], [17, -3]])
    ok, _, _ = corridor._clearance(
        grid,
        cables,
        channels,
        np.zeros(3),
        xy,
        np.full(7, 0.25),
        np.array([2, 2, 1, 0, 0, 1, 2]),
        np.array([True, True, True, False, False, False, False]),
    )
    assert ok.tolist() == [False, True, False, False, False, True, False]


def test_roof_exclusion_uses_local_east_south_and_full_plant_radius(corridor):
    stage = {
        "objects": {"templates": {}, "instances": []},
        "gates": [{"left": [100, 900, 100], "right": [100, 900, 120]}],
    }
    origin = np.array([43000, -82000, 900])
    xy = np.array([[2, -12], [2, 12], [6.74, -12], [6.76, -12], [100, -100]])
    radius = np.full(len(xy), 0.25)
    original = corridor._furniture(stage, origin, xy, radius)
    assert original.tolist() == [True, True, True, True, False]
    roof = {"id": "A", "eaves_xz": [[0, 10], [5, 10], [5, 15], [0, 15], [0, 10]]}
    stage["validation"] = {
        "landmarks": {"enabled": True, "buildings": 1, "roofs": [roof]}
    }
    keep = corridor._furniture(stage, origin, xy, radius)
    assert keep.tolist() == [False, True, False, True, False]


def test_landmark_strips_require_unique_closed_valid_footprints(corridor):
    spec = {"texture": "touge_landmark_wall.dds"}
    stage = {
        "objects": {
            "templates": {"wall": {"acr_strip": spec}},
            "instances": [{"template": "wall"}],
        },
        "gates": [{"left": [100, 900, 100], "right": [100, 900, 120]}],
    }
    args = (stage, np.zeros(3), np.zeros((1, 2)), np.ones(1))
    with pytest.raises(ValueError, match="Unregistered landmark"):
        corridor._furniture(*args)
    roof = {"id": "A", "eaves_xz": [[0, 0], [5, 0], [0, 5], [5, 5]]}
    metadata = {"enabled": True, "buildings": 2, "roofs": [roof, roof]}
    stage["validation"] = {"landmarks": metadata}
    with pytest.raises(ValueError, match="duplicate"):
        corridor._furniture(*args)
    metadata.update(buildings=1, roofs=[roof])
    with pytest.raises(ValueError, match="eaves"):
        corridor._furniture(*args)
    roof["eaves_xz"].append([0, 0])
    with pytest.raises(ValueError, match="footprint"):
        corridor._furniture(*args)


def test_optional_fixture_covers_arm_but_preserves_concave_corner(corridor):
    stage = {
        "objects": {"templates": {}, "instances": []},
        "gates": [{"left": [100, 900, 100], "right": [100, 900, 120]}],
        "validation": {"fixtures": {"items": []}},
    }
    xy = np.array([[5, -11], [5, 11], [2.59, -14], [2.61, -14], [7, -11]])
    args = (stage, np.array([43000, -82000, 900]), xy, np.full(len(xy), 0.25))
    assert corridor._furniture(*args).all()
    # All panel, stem and arm extents are already included in this IR loop.
    loop = [[0, 10], [6, 10], [6, 12], [2, 12], [2, 16], [0, 16], [0, 10]]
    items = stage["validation"]["fixtures"]["items"]
    items.append({"footprint_xz": loop})
    keep = corridor._furniture(*args)
    assert keep.tolist() == [False, True, False, True, True]
    items.append({"footprint_xz": [[6, 10], [8, 10], [7, 12], [6, 10]]})
    assert not corridor._furniture(*args)[-1]


@pytest.mark.parametrize(
    "loop",
    [
        [[1, 2], [3, 4], [1, 4], [1, 3]],
        [[1, 2], [3, np.nan], [1, 4], [1, 2]],
        [[1, 2], [3, 2], [5, 2], [1, 2]],
    ],
)
def test_invalid_fixture_footprint_is_rejected(corridor, loop):
    stage = {
        "objects": {"templates": {}, "instances": []},
        "gates": [{"left": [100, 900, 100], "right": [100, 900, 120]}],
        "validation": {"fixtures": {"items": [{"footprint_xz": loop}]}},
    }
    with pytest.raises(ValueError, match="fixture"):
        corridor._furniture(stage, np.zeros(3), np.zeros((1, 2)), np.ones(1))


def test_five_foot_samples_reject_flat_aprons_and_below_ground_wire(corridor):
    vertices = np.array([[0, 0, 0], [30, 0, 0], [0, 30, 0], [30, 30, 0]], float)
    terrain = (vertices, np.array([[0, 1, 2], [2, 3, 1]]))
    bottom = [np.array([[4, 4, -0.25], [6, 4, 0.12]])]
    xy = np.array([[5, 5], [14, 5], [15, 5], [11, 12], [13, 14]])
    keep, z, margin, count, worst = corridor._attach(
        terrain,
        bottom,
        xy,
        np.full(5, 0.3),
        np.full(5, 0.45),
        np.array([1, 1, 0, -0.1, -0.6]),
        np.array([False, False, False, True, True]),
    )
    assert keep.tolist() == [False, True, False, False, True]
    assert count == 1 and worst.tolist() == [[0, 4, 4, -0.25]]
    assert not z.any() and margin[0] < 5


def test_profile_is_replayable_subset_independent_of_order(corridor):
    rng = np.random.default_rng(41)
    kind = rng.integers(0, 3, 2000)
    seeds = rng.integers(1, 2**24, 2000)
    xy = rng.random((2000, 2)) * 500
    full = corridor._profile("mixed", kind, seeds, xy)
    lean = corridor._profile("lean", kind, seeds, xy)
    assert full.all() and 0 < lean.sum() < full.sum() / 2
    np.testing.assert_array_equal(
        corridor._profile("lean", kind[::-1], seeds[::-1], xy[::-1]), lean[::-1]
    )
    with pytest.raises(ValueError, match="profile"):
        corridor._profile("dense", kind, seeds, xy)

"""The island is a visual proposal. Use only source files and synthetic IR."""

import itertools
import sys
import tomllib
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from integrations import fixtures, island
finally:
    sys.path.pop(0)


def config(part):
    return tomllib.loads(
        (ROOT / f"routes/skyline.{part}.toml").read_text(encoding="utf8")
    )


CFG = config("island")


def test_exactly_one_named_median_replaced_without_editing_default():
    old = config("plazas")
    assert not island.verify_island({"validation": {}}, {})["enabled"]
    new = island.replace_median(old, CFG)
    assert len(old["median"]) == 5 and len(new["median"]) == 4
    assert all(m["start"] != 4978 for m in new["median"])
    assert new["gate"] == old["gate"] and new["divider"] == old["divider"]
    with pytest.raises(ValueError, match="median"):
        island.replace_median(new, CFG)
    with pytest.raises(ValueError, match="median"):
        island.replace_median({**old, "median": old["median"] * 2}, CFG)


def test_measured_and_reviewed_profiles_remain_separate():
    p, shape = island.outline(CFG)
    raw = np.array(CFG["rim"])
    assert sh.Polygon(raw[:, :2]).area == pytest.approx(77.982, abs=0.001)
    assert shape.area == pytest.approx(77.08, abs=0.004)
    np.testing.assert_array_equal(p[:, [0, 2]], raw[:, [0, 2]])
    assert np.max(p[:, 1] - raw[:, 1]) == pytest.approx(0.287)
    with pytest.raises(ValueError, match="setback"):
        island.outline({**CFG, "setback": [[1, 1.2]]})


def test_recheck_full_road_not_only_sampled_anchor_distances():
    _, plan = island.outline(CFG)
    assert island.lane_clearance(plan, sh.box(0, -2, 22, -0.02)) == pytest.approx(0.32)
    with pytest.raises(ValueError, match="lane"):
        island.lane_clearance(plan, sh.box(0, -1, 22, 0.05))
    with pytest.raises(ValueError, match="lane"):
        island.lane_clearance(plan, sh.box(8, -2, 8.2, 15))


@pytest.mark.parametrize("role", ["kerb", "grass"])
def test_original_textures_reproduce(role):
    t = island.texture(role)
    assert t.shape == (128, 128, 3) and t.dtype == np.uint8
    np.testing.assert_array_equal(t, island.texture(role))


def test_courses_match_full_shared_edge_and_kerb_closes_every_corner():
    _, plan = island.outline(CFG)
    rows = list(island.courses(CFG, plan))
    for (_, p, d, _), (_, q, _, _) in itertools.pairwise(rows):
        first = p + d
        left = max(first[0, 0], q[0, 0])
        right = min(first[-1, 0], q[-1, 0])
        assert right > left
        u = np.linspace(left, right, 75)
        np.testing.assert_allclose(
            np.interp(u, first[:, 0], first[:, 2]),
            np.interp(u, q[:, 0], q[:, 2]),
            rtol=0,
            atol=1e-8,
        )
    surfaces = []
    for _, line, delta, _ in island.geometry(CFG):
        if np.linalg.norm(delta[:2]) > 0:
            surfaces.append(sh.Polygon(np.vstack([line, line[::-1] + delta])[:, :2]))
    assert plan.symmetric_difference(sh.union_all(surfaces)).area < 1e-7


def test_island_cannot_open_when_grass_rows_are_missing(monkeypatch):
    monkeypatch.setattr(island, "courses", lambda *_: [])
    with pytest.raises(ValueError, match="Open"):
        list(island.geometry(CFG))


def test_check_each_independent_kerb_reference_and_local_burial():
    p, _ = island.outline(CFG)
    rim = p[:, [0, 2, 1]]
    floor = rim[:, 1] - 0.191
    assert island.check_lip(rim, floor, CFG["review"]) == [0.191] * 3
    for survey in ["lp", "mms"]:
        with pytest.raises(ValueError, match=survey):
            island.check_lip(rim, floor, {**CFG["review"], survey: [0.20, 0.11, 0.20]})
    floor[8] += 0.19
    with pytest.raises(ValueError, match="buried"):
        island.check_lip(rim, floor, CFG["review"])


def test_verify_apron_faces_not_selected_under_island():
    review = {"sections": [[0], [1], [2]], "lp": [0.2] * 3, "mms": [0.2] * 3}
    summary = {"rim_x_y_z": [[0, 1.2, 0], [1, 1.2, 0], [0, 1.2, 1]], "review": review}
    v = np.array(
        [[-1.0, 1.0, -1.0], [3.0, 1.0, -1.0], [-1.0, 1.0, 3.0], [3.0, 1.0, 3.0]]
    )
    f = np.array([[0, 1, 2], [1, 3, 2]])
    assert island.check_surface(summary, v, f, [1])["display_kerb_m"] == [0.2] * 3
    with pytest.raises(ValueError, match="apron"):
        island.check_surface(summary, v, f, [0])


def test_branch_inset_excludes_only_its_own_faces():
    review = {"sections": [[0], [1], [2]], "lp": [0.2] * 3, "mms": [0.2] * 3}
    summary = {"rim_x_y_z": [[0, 1.2, 0], [1, 1.2, 0], [0, 1.2, 1]], "review": review}
    v = np.array(
        [
            [-1.0, 1.0, -1.0],
            [3.0, 1.0, -1.0],
            [-1.0, 1.0, 3.0],
            [3.0, 1.0, 3.0],
            [-0.006, 1.0, 0.0],
            [-0.006, 1.0, 1.0],
            [-0.4, 1.0, 0.5],
        ]
    )
    f = np.array([[0, 1, 2], [1, 3, 2], [4, 5, 6]])

    def test_faces(ids):
        return island.check_surface(summary, v, f, [1, 2], branch_faces=ids)

    assert test_faces([2])["branch_clearance_m"] == 0.006
    assert test_faces([2])["prior_clearance_m"] > 0.05
    for ids in ([], [1], [2, 2], [0], [1, 2]):
        with pytest.raises(ValueError, match="apron"):
            test_faces(ids)
    v[4, 0] = -0.0049
    with pytest.raises(ValueError, match="inset"):
        test_faces([2])
    v[4, 0] = 0.15
    with pytest.raises(ValueError, match="inset"):
        test_faces([2])


def test_only_reviewed_sign_feet_fit_inside_raised_grass():
    p, _ = island.outline(CFG)
    settings = config("fixtures")
    settings["origin"] = [43072.0, -82134.0]
    ref = {"crs": "EPSG:6676", "easting": 43072.0, "northing": -82134.0}
    offset, basis = island.frame(ROOT / "routes/skylines.geojson", CFG, ref)
    plan = sh.Polygon(island.world(p, offset, basis)[:, [0, 2]])
    allowed = island.supports(CFG, settings, offset, basis, plan)
    assert set(allowed) == {"K4", "K5"}
    assert allowed["K4"]["top_z_m"] == [850.196, 850.19]
    summary = {"supports": allowed, "footprint_xz": sh.get_coordinates(plan).tolist()}
    item = next(i for i in settings["fixture"] if i["id"] == "K5")
    b = np.array(item["supports"]) - [43072.0, -82134.0, 0]
    b = b[:, [0, 2, 1]] * [1, 1, -1]
    profile = np.array(item["profile"])[:, [0, 2, 1]]
    assert fixtures.island_obstacle(summary, item, b, profile) == []
    assert fixtures.island_obstacle(summary, {"id": "other"}, b, profile) == [plan]
    with pytest.raises(ValueError, match="buried"):
        fixtures.island_obstacle(summary, item, b, profile - [0, 1.8, 0])
    with pytest.raises(ValueError, match="Moved"):
        fixtures.island_obstacle(summary, item, b + [0.05, 0, 0], profile)
    item["supports"][0][0] += 10
    with pytest.raises(ValueError, match="sign"):
        island.supports(CFG, settings, offset, basis, plan)


def example():
    roles = ("grass", "kerb")
    records = [
        {
            "id": island.PREFIX + k,
            "template": island.PREFIX + k,
            "transform": {"position": [1.0, 1.0, 6.0]},
        }
        for k in roles
    ]
    paths = {r: f"render/{island.PREFIX}{r}.dds" for r in roles}
    templates = {
        island.PREFIX + r: {
            "decor": True,
            "source": island.SOURCE,
            "bodies": [{"shapes": []}],
            "acr_strip": {"line": [[0, 0, 0], [0.1, 0, 0]], "texture": paths[r]},
        }
        for r in roles
    }
    obj = {"instances": records, "templates": templates}
    summary = {
        "enabled": True,
        "collision": False,
        "side_clearance_m": 0.32,
        "footprint_xz": [[1, 6], [5, 6], [5, 9], [1, 9], [1, 6]],
        "strips": 2,
        "triangles": dict.fromkeys(roles, 4),
        "strip_sha256": island.strip_digest(obj),
    }
    stage = {
        "objects": obj,
        "id": "stage",
        "validation": {"island": summary},
        "centreline": [[0, 0, 0], [10, 0, 0]],
    }
    visuals = {
        "templates": dict.fromkeys(templates, "strip"),
        **{"strip:" + p: f"4 triangles, {p} through a MIC" for p in paths.values()},
    }
    report = {
        "stage": "stage",
        "placement": {"tx": 0, "tz": 0, "theta_deg": 0, "cx": 0, "cz": 0, "dy": 0},
        "cell": {
            "replay_cameras": {
                "count": 1,
                "cameras": [{"location": [900, 1200, 350], "at_m": 9}],
            },
            "visuals": {"objects": visuals},
        },
    }
    return stage, report


def test_verify_asset_count_integrity_and_no_collision():
    stage, report = example()
    assert island.verify_island(stage, report)["replay_plan_clearance_m"] == 4.0
    stage["objects"]["instances"][0]["transform"]["position"][1] += 0.09
    with pytest.raises(ValueError, match="geometry"):
        island.verify_island(stage, report)
    stage, report = example()
    stage["objects"]["templates"][island.PREFIX + "grass"]["bodies"][0][
        "shapes"
    ].append({})
    with pytest.raises(ValueError, match="collider"):
        island.verify_island(stage, report)
    stage, report = example()
    report["cell"]["visuals"]["objects"].pop(f"strip:render/{island.PREFIX}kerb.dds")
    with pytest.raises(ValueError, match="Untextured"):
        island.verify_island(stage, report)

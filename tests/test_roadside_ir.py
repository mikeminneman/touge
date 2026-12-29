"""Visual roadside strips exercise the private adapter without external assets."""

import importlib.util
from pathlib import Path

import numpy as np
import pytest
import shapely as sh
from scipy.spatial.transform import Rotation

from touge.survey import INV

spec = importlib.util.spec_from_file_location(
    "roadside", Path(__file__).resolve().parents[1] / "integrations/roadside.py"
)
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)


def generate(category="guardrail", distance=0.5, **props):
    path = np.array(
        [[0, 903, distance], [3, 902.8, distance], [8, 902.5, distance]], dtype=float
    )
    feature = {
        "id": "test",
        "properties": {
            "category": category,
            "height_m": 0.69 if category == "guardrail" else 2.0,
            "confidence": 0.5,
            **props,
        },
    }
    road = sh.box(-50, -7, 50, 0)
    return rs._geometry(feature, path, path[:, 1], road, road.buffer(0.08))


def test_world_coordinate_sign_and_override_line():
    origin = {"easting": 43100, "northing": -84500, "crs": "EPSG:6676"}
    lon, lat = INV.transform([43100, 43103], [-84502, -84504])
    line = {
        "type": "LineString",
        "coordinates": [[lon[0], lat[0], 886.1], [lon[1], lat[1], 887.2]],
    }
    feature = {"geometry": line, "properties": {}}
    expected = [[0, 886.1, 2], [3, 887.2, 4]]
    np.testing.assert_allclose(rs._world(feature, origin), expected, atol=0.003)
    override = {"geometry": {"type": "Point"}, "properties": {"footprint": line}}
    np.testing.assert_allclose(rs._world(override, origin), expected, atol=0.003)
    with pytest.raises(ValueError):
        rs._world(feature, origin | {"crs": "EPSG:4326"})


def test_rail_posts_and_profile_follow_survey():
    record, parts = generate()
    assert record["status"] == "placed" and record["posts"] == 4
    assert [p[0] for p in parts] == ["cable"] * 4 + ["post"] * 4
    for _, path, delta, _ in parts[:4]:
        assert path[-1, 1] - path[0, 1] == pytest.approx(-0.50)
        assert delta[1] == pytest.approx(-0.026)
        assert np.all(np.diff(path[:, 0]) > 0)
    for _, path, delta, _ in parts[4:]:
        assert np.allclose(path[0], path[-1]) and len(path) == 9
        assert -delta[1] > 0.69
    assert generate(asset="roadside/w_beam")[1][0][0] == "beam"


def test_sloped_wall_shares_the_same_toe_and_stays_off_pavement():
    record, parts = generate("retaining_wall", batter=0.4)
    assert record["status"] == "placed" and record["posts"] == 0
    assert {x[0] for x in parts} == {"curb", "blocks", "cap"}
    for role, points, delta, _ in parts:
        assert min(points[:, 2]) > 0.08 and min((points + delta)[:, 2]) > 0.08
        if role == "blocks":
            assert delta[2] / delta[1] == pytest.approx(0.4)
        if role == "curb" and delta[1] < 0:
            assert np.all((points + delta)[:, 1] < 903)


@pytest.mark.parametrize(
    ("category", "patch", "reason"),
    [
        ("guardrail", {"distance": 0.1}, "pavement_clearance"),
        ("guardrail", {"distance": 16}, "outside_corridor"),
        ("guardrail", {"asset": "unverified"}, "unsupported_asset"),
        ("guardrail", {"height_m": 4}, "rail_height"),
        ("retaining_wall", {"batter": -0.4}, "wall_batter"),
        ("retaining_wall", {"heights_m": [2, 2]}, "wall_height"),
    ],
)
def test_unsupported_features_are_explained(category, patch, reason):
    record, parts = generate(category, **patch)
    assert not parts and record["status"] == reason


def test_strip_rotation_matches_signed_extrusion_and_adds_no_collision():
    _record, parts = generate("retaining_wall", batter=0.45)
    for i, (role, points, delta, repeat) in enumerate(parts):
        tpl, inst = rs._strip(f"band{i}", role, points, delta, repeat)
        tran = inst["transform"]
        rotation = Rotation.from_quat(tran["rotation"])
        s = tpl["acr_strip"]
        rebuilt = rotation.apply(s["line"]) + tran["position"]
        down = rotation.apply([0, -s["height_m"], 0])
        np.testing.assert_allclose(rebuilt, points, atol=0.000002)
        np.testing.assert_allclose(down, delta, atol=0.000002)
        assert tpl["decor"] and not tpl["bodies"][0]["shapes"]


def test_degenerate_and_between_station_crossings():
    road = sh.box(2.8, -1, 3.2, 1)
    path = np.array([[0.0, 0, 0], [6.0, 0, 0]])
    f = {"id": "bad", "properties": {"category": "guardrail", "confidence": 0.3}}
    for tested in (path, np.zeros_like(path)):
        _, parts = rs._geometry(f, tested, np.zeros(2), road, road.buffer(0.08))
        assert not parts
    with pytest.raises(ValueError, match="Degenerate"):
        rs._strip("bad", "cable", np.zeros((2, 3)), rs.UP, 1)


def test_textures_have_deterministic_weathering_and_compatible_dimensions():
    for role in ("cable", "beam", "blocks", "curb", "post", "cap"):
        first = rs.texture(role)
        assert first.dtype == np.uint8 and first.shape[0] == first.shape[1]
        assert first.shape[2] == 3 and first.std() > 3
        np.testing.assert_array_equal(first, rs.texture(role))
    assert rs.texture("blocks").mean() < rs.texture("post").mean()


def test_report_rejects_lost_templates_collision_and_fallback_materials():
    key = rs.PREFIX + "test"
    tpl, inst = rs._strip(key, *generate()[1][0])
    expected = 4 * (len(tpl["acr_strip"]["line"]) - 1)
    stage = {
        "id": "test",
        "validation": {"roadside": {"triangles": {"cable": expected}, "strips": 1}},
        "objects": {"templates": {key: tpl}, "instances": [inst]},
    }
    rel = tpl["acr_strip"]["texture"]
    visual = {
        "templates": {key: "strip"},
        "strip:" + rel: f"{expected} triangles, {rel} through a MIC",
    }
    report = {"stage": "test", "cell": {"visuals": {"objects": visual}}}
    assert rs.verify_roadside(stage, report)["strips"] == 1
    for field in ("templates", "strip:" + rel):
        existing = visual.pop(field)
        with pytest.raises(ValueError):
            rs.verify_roadside(stage, report)
        visual[field] = existing
    tpl["acr_strip"]["line"].append([0.0, 0.0, 0.0])
    with pytest.raises(ValueError, match="triangle counts"):
        rs.verify_roadside(stage, report)
    tpl["acr_strip"]["line"].pop()
    tpl["bodies"][0]["shapes"].append({"kind": "box"})
    with pytest.raises(ValueError, match="collider"):
        rs.verify_roadside(stage, report)


def test_pooled_utility_report_preserves_the_roadside_inventory(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "integrations")
    )
    templates = {}
    instances = []
    report = {"templates": {}}
    counts = {"cap": 4, "cable": 4}
    extra = {"cap": 200, "cable": 552}
    for role, count in counts.items():
        key = rs.PREFIX + role
        templates[key], instance = rs._strip(
            key, role, np.array([[0.0, 2.0, 0.0], [1.0, 2.0, 0.0]]), -rs.UP, 1
        )
        instances.append(instance)
        report["templates"][key] = "strip"
        rel = templates[key]["acr_strip"]["texture"]
        report["strip:" + rel] = f"{count + extra[role]} triangles, {rel} through a MIC"
    stage = {
        "id": "test",
        "objects": {"templates": templates, "instances": instances},
        "validation": {
            "roadside": {"triangles": counts, "strips": 2},
            "utility": {"triangles": extra},
        },
    }
    data = {"stage": "test", "cell": {"visuals": {"objects": report}}}
    assert rs.verify_roadside(stage, data) == {
        "triangles": {"cap": 4, "cable": 4},
        "strips": 2,
    }
    extra["cable"] -= 4
    with pytest.raises(ValueError, match="roadside section"):
        rs.verify_roadside(stage, data)
    extra["cable"] += 4
    counts["cable"] += 4
    with pytest.raises(ValueError, match="triangle counts"):
        rs.verify_roadside(stage, data)


def test_trim_stops_tracking_each_terrain_ripple():
    s = np.arange(0.0, 18.5, 0.5)
    grade = 870 - s * 0.066
    np.testing.assert_allclose(rs._curb_grade(s, grade), grade, atol=1e-9)
    noise = 0.065 * (-1) ** np.arange(len(s))
    base = np.column_stack((s, grade, np.ones_like(s)))
    floor = grade + 0.14 + noise
    parts = rs._wall(
        base, np.full(len(s), 2.0), 0.4, np.tile([0.0, 0.0, 1.0], (len(s), 1)), floor
    )
    first = [line for role, line, delta, _ in parts if role == "curb" and delta[1] < 0]
    assert len(first) == 1 and len(first[0]) == len(s)
    assert np.abs(np.diff(first[0][:, 1], 2)).max() < 0.025
    # Coping and masonry still follow the original supported panel heights.
    wall = next(line for role, line, _, _ in parts if role == "blocks")
    # The last vertex forms a 7 cm lap into the next panel.
    np.testing.assert_allclose(wall[:-1, 1], floor[: len(wall) - 1] - 0.06 + 2)
    np.testing.assert_array_equal(base[:, 1], grade)


def rail_candidate(start, end, z=0.6, **changes):
    x = np.arange(start, end + 1, dtype=float)
    observed = np.column_stack((x, np.zeros_like(x), np.full_like(x, z)))
    p = {
        "category": "guardrail",
        "side": "right",
        "method": "raised_return_trace",
        "confidence": 0.56,
        "height_m": 0.7,
        "stations_m": x.tolist(),
        "margin_m": [z] * len(x),
        "outward": [[0, -1]] * len(x),
        "preview": False,
        "partial_preview": True,
        "conflicts": ["pavement_clearance"],
        "override": False,
    }
    return {"id": f"rail_{start}", "properties": p | changes}, observed


def place(pair, road=None, shift=False, anchors=None):
    feature, observed = pair
    visual = rs._visual_path(feature["properties"], observed, shift)
    if road is None:
        road = sh.box(-50, -7, 50, 0)
    return rs._placement(
        feature,
        observed,
        visual,
        np.zeros(len(observed)),
        road,
        road.buffer(0.08),
        anchors if anchors is not None else {},
    )


def test_partial_rail_never_spans_an_unsafe_chord():
    road = sh.union(sh.box(-50, -7, 50, 0), sh.box(7.3, -1, 7.7, 0.43))
    record, parts = place(rail_candidate(0, 15), road)
    assert [(s["start_m"], s["end_m"]) for s in record["segments"]] == [(0, 7), (8, 15)]
    assert record["omitted_m"] == 1 and record["length_m"] == 14
    for role, line, _, _ in parts:
        if role == "cable":
            assert line[:, 0].max() <= 7 or line[:, 0].min() >= 8
    # A manual change requires the entire chosen line to be valid.
    assert not place(
        rail_candidate(0, 15, override=True, preview=True), road, shift=True
    )[1]
    assert not place(rail_candidate(0, 3))[1]


def test_outward_rail_offset_opt_in_preserves_evidence_and_hard_limits():
    pair = rail_candidate(10, 16, -0.4)
    observed = pair[1].copy()
    assert not place(pair)[1]
    record, parts = place(pair, shift=True)
    assert (
        record["offset_max_m"] == 0.68
        and record["clearance_m"] == 0.28
        and record["observed_clearance_m"] == 0
    )
    assert np.allclose(parts[0][1][:, 2], 0.28)
    np.testing.assert_array_equal(pair[1], observed)
    assert not place(rail_candidate(0, 8, -0.55), shift=True)[1]
    for flag in [
        {"override": True},
        {"partial_preview": False},
        {"conflicts": ["pavement_clearance", "sparse_trace"]},
    ]:
        tested = rail_candidate(0, 8, 0.12, **flag)
        assert not rs._partial(tested[0]["properties"])
        assert not place(tested, shift=True)[1]
    with pytest.raises(ValueError, match="Invalid rail clearance evidence"):
        place(rail_candidate(0, 8, -0.2, outward=[[0, 3]] * 9), shift=True)


def test_shared_anchor_heights_preserve_manual_edits_and_survive_missing_neighbor():
    anchors = {}
    left = rail_candidate(0, 6, height_m=0.56)
    right = rail_candidate(12, 18, height_m=0.8)
    _, a = place(left, anchors=anchors)
    _, b = place(right, anchors=anchors)
    gap = rail_candidate(
        6, 12, method="raised_return_continuation", anchor_ids=["rail_0", "rail_12"]
    )
    item, c = place(gap, anchors=anchors)
    assert item["posts"] == 1 and item["segments"][0]["shared_posts"] == 2
    for i in range(4):
        np.testing.assert_allclose(c[i][1][0], a[i][1][-1])
        np.testing.assert_allclose(c[i][1][-1], b[i][1][0])
    assert place(gap)[0]["posts"] == 3
    gap[0]["properties"].update(override=True, height_m=0.72, stations_m=None)
    edited, parts = place(gap, anchors=anchors)
    assert edited["posts"] == 3 and edited["segments"][0]["start_m"] is None
    np.testing.assert_allclose(parts[0][1][:, 1], 0.72 * 0.31)

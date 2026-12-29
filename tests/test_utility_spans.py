"""Offline utility registration, line support, render cost and replay regressions."""

import copy
import sys
import tomllib
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from integrations import utility_spans as us
finally:
    sys.path.pop(0)

CFG = tomllib.loads((ROOT / "routes/skyline.utility.toml").read_text("utf8"))


def observation():
    cfg = {
        "flights": [12, 13],
        "pole": [
            {"foot": [x, 0.0, 100.0], "cap_m": 111.0, "hits": [11, 11]}
            for x in [0.0, 30.0]
        ],
        "wire": [
            {
                "i": 0,
                "offset_m": [0.0, 0.0],
                "level_m": [110.0, 110.0],
                "sag_m": 1.0,
                "hits": [40, 40],
            }
        ],
    }
    rows = []
    for f in cfg["flights"]:
        for x in (0.0, 30.0):
            rows.append([x, 0.0, 100.0, 2, f])
            rows.extend([[x, 0.05, 100.0 + z, 1, f] for z in range(1, 12)])
        for t in np.linspace(0.05, 0.95, 40):
            rows.append([30 * t, 0.0, 110.0 - 4 * t * (1 - t), 1, f])
    return cfg, np.asarray(rows)


def surveyed(cfg):
    feet = np.asarray([p["foot"] for p in cfg["pole"]], float)
    offset = np.r_[feet[0, :2], 0.0]
    paths = [us.acr._ir(us.curve(feet[:, :2], w) - offset, 0.0) for w in cfg["wire"]]
    return us.acr._ir(feet - offset, 0.0), paths


def test_repeatable_flights_and_vertical_support():
    cfg, pts = observation()
    result = us.detect(cfg, pts)
    assert result == us.detect(cfg, pts[::-1])
    assert result["wires"][0]["hits"] == [40, 40]
    assert result["wires"][0]["fit_error_bounds_m"] == [0.0, 0.0]
    assert result["poles"][0]["vertical_bins"] == 11


@pytest.mark.parametrize(
    "change", ["ground", "top", "duplicate", "strip", "gap", "attachment", "offset"]
)
def test_refuse_guessed_support(change):
    cfg, pts = observation()
    if change == "ground":
        pts[pts[:, 3] == 2, 2] += 0.04
    if change == "top":
        cfg["pole"][0]["cap_m"] += 0.3
    if change == "duplicate":
        cfg["wire"] *= 2
    if change == "strip":
        pts[pts[:, 4] == 13, 4] = 12
    if change == "attachment":
        pts[pts[:, 2] == 110.0, 2] = 109.49
    if change == "gap":
        keep = ~((pts[:, 0] > 9) & (pts[:, 0] < 17))
        cfg["wire"][0]["hits"] = [40 - int((~keep).sum() / 2)] * 2
        pts = pts[keep]
    if change == "offset":
        cfg["wire"][0]["offset_m"][0] = 0.14
    with pytest.raises(ValueError):
        us.detect(cfg, pts)


def test_guide_registration_support_counts_and_hold():
    guide = ROOT / "routes" / (CFG["guide"] + ".geojson")
    assert us.project.sha(guide) == CFG["guide_sha256"]
    assert us.project.sha(guide.with_suffix(".lanes.toml")) == CFG["lanes_sha256"]
    line = us.survey.route(guide)
    for item in CFG["pole"]:
        assert line.project(us.sh.Point(item["foot"][:2])) == pytest.approx(
            item["guide_m"], abs=0.001
        )
    assert "CC BY 4.0" in CFG["credit"]
    shown = us.approved(CFG)
    assert [sum(p["hits"]) for p in shown["pole"]] == [33, 46, 30, 30]
    assert [sum(w["hits"]) for w in shown["wire"]] == [131, 88, 143, 58, 89, 132, 68]
    assert len(CFG["pole"]) == 5 and len(CFG["wire"]) == 10
    with pytest.raises(ValueError, match="terminal"):
        us.approved({**CFG, "last_drawn_pole": 5})


def test_budget_seated_wire_ends_and_chord_error():
    cfg = us.approved(CFG)
    roots, paths = surveyed(cfg)
    selection, counts = us.generate(cfg, roots, paths)
    assert us.generate(cfg, roots, paths) == (selection, counts)
    assert counts == {"cap": 200, "cable": 552} and len(selection) == 21
    assert all(
        t["decor"] and not any(b["shapes"] for b in t["bodies"])
        for t, _ in selection.values()
    )
    for path, wire in zip(paths, cfg["wire"], strict=True):
        assert wire["sag_m"] / (len(path) - 1) ** 2 <= 0.01
        if wire["i"] == 2:
            assert np.linalg.norm(
                (path[-1] - roots[-1])[[0, 2]]
            ) + us.WIRE / 2 < us.RADIUS * np.cos(np.pi / 8)
    paths[-1][-1, 0] += 0.7
    with pytest.raises(ValueError, match="attachment"):
        us.generate(cfg, roots, paths)


def test_pole_seating_and_marker_reserve():
    root = np.array([[0.0, 1.0, 0.0]])
    ground = np.array(
        [[-2.0, 1.0, -2.0], [2.0, 1.0, -2.0], [2.0, 1.0, 2.0], [-2.0, 1.0, 2.0]]
    )
    f = np.array([[0, 1, 2], [2, 3, 0]])
    assert us._contacts(root, ground, f) == [0.0]
    with pytest.raises(ValueError, match="terrain"):
        us._contacts(root, ground - 0.2 * us.UP, f)
    with pytest.raises(ValueError, match="marker"):
        us._markers(root, np.array([[0.35, 0.0]]), 0.12)


def test_crossing_checks_whole_cells_and_existing_furniture():
    cfg, _ = observation()
    roots, paths = surveyed(cfg)
    draw, _ = us.generate(cfg, roots, paths)
    grid = np.array([[[11.0, 100.0, z], [19.0, 100.0, z]] for z in (-6.0, 6.0)])
    line = np.array([[2.0, 101.0, -3.0], [3.0, 101.0, -3.0]])
    template, placed = us.roadside._strip("prior", "post", line, -us.UP, 1.0)
    stage = {
        "objects": {"templates": {"prior": template}, "instances": [placed]},
        "centreline": [[15.0, 100.0, -6.0], [15.0, 100.0, 6.0]],
        "gates": [
            {"distance": 0, "left": [19.0, 100.0, -6.0], "right": [11.0, 100.0, -6.0]}
        ],
    }
    out = us.clearance(stage, grid, roots, draw)
    assert out["overhead_m"] == pytest.approx(9.0 - us.WIRE / 2)
    # Neither end of this wide cell lies beneath the wire. A point-only
    # test would miss the raised surface across its interior.
    with pytest.raises(ValueError, match="Low utility wire"):
        us.clearance(stage, grid + 4 * us.UP, roots, draw)
    placed["transform"]["position"] = roots[0].tolist()
    with pytest.raises(ValueError, match="furniture"):
        us.clearance(stage, grid, roots, draw)


def test_no_optional_layer_no_effect(tmp_path):
    assert us.add_utility(tmp_path, tmp_path) == {"enabled": False}
    assert us.verify_utility({"validation": {}}, {}) == {"enabled": False}
    base = {"roadside": {"triangles": {"cap": 6, "cable": 12}}}
    assert us.combined_totals(base) == {"cap": 6, "cable": 12}
    with pytest.raises(ValueError, match="pooled"):
        us.combined_totals({**base, "utility": {"triangles": {"cap": 3, "post": 4}}})


def example():
    cfg = us.approved(CFG)
    roots, paths = surveyed(cfg)
    draw, counts = us.generate(cfg, roots, paths)
    objects = {
        "templates": {k: t for k, (t, _) in draw.items()},
        "instances": [v for _, v in draw.values()],
    }
    meta = {
        "roadside": {"triangles": {"cap": 200, "cable": 12}, "scenery_sha256": "ok"},
        "utility": {
            "enabled": True,
            "collision": False,
            "strips": len(draw),
            "triangles": counts,
            "strip_sha256": us._digest(draw),
            "furniture_sha256": us._digest({}),
            "scenery_sha256": "ok",
            "roots": roots.tolist(),
        },
    }
    stage = {
        "id": "example",
        "objects": objects,
        "validation": meta,
        "centreline": [[10, 920, 0], [10, 920, 5]],
    }
    visuals = {"templates": dict.fromkeys(draw, "strip")}
    for role, value in us.combined_totals(meta).items():
        path = f"render/touge_side_{role}.dds"
        visuals["strip:" + path] = f"{value} triangles, {path} through a MIC"
    report = {
        "stage": "example",
        "placement": dict.fromkeys(["tx", "tz", "cx", "cz", "dy", "theta_deg"], 0.0),
        "cell": {
            "visuals": {"objects": visuals},
            "replay_cameras": {
                "count": 1,
                "cameras": [{"at_m": 0, "location": [800, 0, 92100]}],
            },
        },
    }
    return stage, report


def test_reject_camera_near_shaft_even_if_ray_misses_visible_faces():
    stage, report = example()
    assert us.verify_utility(stage, report)["clear_replay_rays"] == 1
    report["cell"]["replay_cameras"]["cameras"][0]["location"] = [-100, 35, 92100]
    with pytest.raises(ValueError, match="sightline"):
        us.verify_utility(stage, report)


@pytest.mark.parametrize(
    "change", ["solid", "loss", "move", "aggregate", "duplicate", "hidden", "furniture"]
)
def test_refuse_inventory_drift(change):
    stage, report = example()
    obj = stage["objects"]
    tpl = obj["templates"][obj["instances"][0]["template"]]
    recorded = report["cell"]["visuals"]["objects"]
    if change == "solid":
        tpl["bodies"][0]["shapes"].append({})
    if change == "loss":
        obj["instances"].pop()
    if change == "move":
        obj["instances"][-1]["transform"]["position"][1] -= 0.01
    if change == "aggregate":
        del recorded["strip:render/touge_side_cap.dds"]
    if change == "duplicate":
        obj["instances"].append(obj["instances"][0])
    if change == "hidden":
        del stage["validation"]["utility"]
    if change == "furniture":
        obj["templates"]["new"] = copy.deepcopy(tpl)
        obj["instances"].append({"template": "new", "id": "new"})
    with pytest.raises(ValueError):
        us.verify_utility(stage, report)


def test_fence_can_share_the_cable_section_without_adding_utility_shares():
    base = {
        "roadside": {"triangles": {"cable": 4, "cap": 8}},
        "path_fence": {"triangles": {"cable": 24}},
    }
    assert us.combined_totals(base) == {"cable": 28, "cap": 8}
    assert us.combined_totals(
        {**base, "utility": {"triangles": {"cable": 12, "cap": 4}}}
    ) == {"cable": 40, "cap": 12}
    for bad in [{"cap": 1}, {"cable": 0}, {"cable": True}, {}]:
        with pytest.raises(ValueError, match="path fence"):
            us.combined_totals({**base, "path_fence": {"triangles": bad}})

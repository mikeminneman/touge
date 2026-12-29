"""Measured and inferred pedestrian rail geometry, source and registration checks."""

import copy
import sys
import tomllib
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from integrations import path_fence as pf
finally:
    sys.path.pop(0)

CFG = tomllib.loads((ROOT / "routes/skyline.path-fence.toml").read_text("utf8"))
ORIGIN = {"easting": 43590.0, "northing": -85215.0, "crs": "EPSG:6676"}


def geometry(mode):
    return pf._local(pf._runs(CFG, mode), ORIGIN)


def test_measured_subset_and_real_material():
    measured, low = pf.generate(geometry("measured"))
    survey, high = pf.generate(geometry("survey"))
    assert {k: survey[k] for k in measured} == measured
    assert len(measured) == 40 and low == {"cable": 960}
    assert len(survey) == 122 and high == {"cable": 2928}
    assert all(
        t["decor"]
        and not any(b["shapes"] for b in t["bodies"])
        and t["acr_strip"]["texture"] == pf.MATERIAL
        for t, _ in survey.values()
    )
    assert len(pf._shape(geometry("survey")).geoms) == 2
    measured_roots, upper, lower = geometry("measured")[0]
    first = CFG["measured"][0]
    assert np.allclose(
        measured_roots[0],
        [first[1] - ORIGIN["easting"], first[3], ORIGIN["northing"] - first[2]],
    )
    assert np.allclose(upper[:, 1] - lower[:, 1], 0.43, atol=0.045)
    # The two measured terminal centres must remain inside the projected rail ends.
    for i in range(1, len(upper)):
        key = pf.PREFIX + f"0_{len(upper) - 1 - i:04d}_upper"
        quads = next(pf.utility._quads({key: survey[key]}))
        assert np.allclose(quads[:, 0].mean(0), upper[i - 1], atol=2e-6, rtol=0)
        assert np.allclose(quads[:, 3].mean(0), upper[i], atol=2e-6, rtol=0)


@pytest.mark.parametrize(
    "fault", ["break", "gap", "duplicate", "inverted", "height", "nan", "mode", "pitch"]
)
def test_reject_bad_run(fault):
    cfg = copy.deepcopy(CFG)
    if fault == "break":
        cfg["break_m"][0] -= 0.1
    if fault == "gap":
        cfg["join"].pop(2)
    if fault == "duplicate":
        cfg["join"].append(cfg["measured"][0])
    if fault == "inverted":
        cfg["south"].reverse()
    if fault == "height":
        cfg["measured"][3][-1] += 0.1
    if fault == "nan":
        cfg["measured"][1][2] = float("nan")
    if fault == "pitch":
        cfg["measured"][5][1] += 0.3
    with pytest.raises(ValueError):
        pf._runs(cfg, "off" if fault == "mode" else "survey")


def synthetic():
    def point(x):
        return [x, x, 0.0, 6.0, 6.8, 6.37]

    cfg = {
        "measured": [point(6.5), point(7.8)],
        "south": [point(0.0), point(1.3)],
        "join": [point(3.9), point(5.2)],
        "break_m": [1.8, 3.2],
        "lp_strips": [10, 11],
    }
    rows = []
    for x in (0.0, 1.3, 3.9, 5.2, 6.5, 7.8):
        rows.extend(
            [x + dx, y, 6.0, 2.0, 10.0]
            for dx in (-0.1, 0, 0.1)
            for y in (-0.2, -0.1, 0.1, 0.2)
        )
    for x in (0.0, 3.9, 5.2):
        rows.extend([x + 0.1 * j, 0.0, 6.8, 1, 10 + j % 2] for j in range(1, 7))
    mobile = []
    for x in (6.5, 7.8):
        mobile.extend([x, pf.POST, z] for z in np.linspace(6.51, 6.65, 45))
    for z, r, count in [(6.8, pf.UPPER, 210), (6.37, pf.LOWER, 115)]:
        mobile.extend([x, r, z] for x in np.linspace(6.7, 7.6, count))
    cfg["support"] = {
        "posts": [45, 45],
        "upper": [210],
        "lower": [115],
        "air_upper": [6] * 3,
        "air_lower": [0] * 3,
        "air_strips": [2] * 3,
    }
    return cfg, np.array(rows), np.array(mobile)


def test_separate_source_support_even_without_lower_lp_hits():
    cfg, air, mobile = synthetic()
    assert pf._evidence(cfg, pf._runs(cfg, "survey"), air, mobile) == cfg["support"]
    measured = pf._evidence(cfg, pf._runs(cfg, "measured"), air, mobile)
    assert measured["air_upper"] == [] and measured["lower"] == [115]


@pytest.mark.parametrize(
    "fault", ["missing", "flight", "ground", "smooth", "mobile", "sparse", "radius"]
)
def test_detect_wrong_or_incomplete_survey(fault):
    cfg, air, mobile = synthetic()
    if fault == "missing":
        air = air[air[:, 3] != 2]
    if fault == "flight":
        air[:, 4] = 10
        cfg["support"]["air_strips"] = [1] * 3
    if fault == "ground":
        air[air[:, 3] == 2, 2] += 0.05
    if fault == "smooth":
        air[-1, 2] -= 0.20
    if fault == "mobile":
        mobile = mobile[:-1]
    if fault == "sparse":
        mobile = mobile[:-20]
        cfg["support"]["lower"] = [95]
    if fault == "radius":
        mobile[mobile[:, 2] == 6.8, 1] += 0.025
    with pytest.raises(ValueError, match="ground|support"):
        pf._evidence(cfg, pf._runs(cfg, "survey"), air, mobile)


def test_ground_and_opening():
    cfg, _, _ = synthetic()
    local = pf._local(pf._runs(cfg, "survey"), {"easting": 0.0, "northing": 0.0})
    ground = np.array(
        [[-1.0, 6.0, -2.0], [10.0, 6.0, -2.0], [10.0, 6.0, 2.0], [-1.0, 6.0, 2.0]]
    )
    faces = np.array([[0, 1, 2], [0, 2, 3]])
    assert pf._contacts(local, ground, faces)["min_lower_clearance_m"] > 0.30
    with pytest.raises(ValueError, match="terrain"):
        pf._contacts(local, ground, faces[:1])
    ground[:, 1] -= 0.27
    assert pf._contacts(local, ground, faces, collision=True)[
        "outside_display_tolerance"
    ]
    with pytest.raises(ValueError, match="terrain"):
        pf._contacts(local, ground, faces)
    ground[:, 1] -= 0.1
    with pytest.raises(ValueError, match="terrain"):
        pf._contacts(local, ground, faces, collision=True)
    grid = ground[[0, 1, 3, 2]].reshape(2, 2, 3)
    with pytest.raises(ValueError, match="road reserve"):
        pf._pavement(grid, local)


def stage():
    mode = "measured"
    strips, counts = pf.generate(geometry(mode))
    data = {
        "id": "skyline",
        "coordinates": {"origin": ORIGIN},
        "sources": {"attribution": [CFG["credit"]]},
        "objects": {
            "templates": {k: t for k, (t, _) in strips.items()},
            "instances": [i for _, i in strips.values()],
        },
    }
    stamp = pf._review(data)[1]
    data["validation"] = {
        "roadside": {"triangles": {"cable": 40}, "scenery_sha256": "scene"},
        "utility": {"triangles": {"cable": 16}},
        "path_fence": {
            "enabled": True,
            "collision": False,
            "source_sha256": stamp,
            "scenery_sha256": "scene",
            **pf._summary(CFG, mode, pf._runs(CFG, mode)),
            "support": pf._expected(CFG, False),
            "furniture_sha256": pf.utility._digest({}),
            "strip_sha256": pf.utility._digest(strips),
            "triangles": counts,
            "strips": len(strips),
        },
    }
    report = {
        "stage": "skyline",
        "cell": {
            "visuals": {
                "objects": {
                    "templates": dict.fromkeys(strips, "strip"),
                    "strip:"
                    + pf.MATERIAL: f"1016 triangles, {pf.MATERIAL} through a MIC",
                }
            }
        },
    }
    return data, report


def test_disabled_optional():
    assert pf.verify_path_fence({"validation": {}}, {}) == {"enabled": False}
    data, report = stage()
    del data["validation"]["path_fence"]
    with pytest.raises(ValueError, match="Unregistered"):
        pf.verify_path_fence(data, report)


@pytest.mark.parametrize("kind", ["gate", "utility", "stem"])
def test_midspan_obstruction(kind, monkeypatch):
    cfg, _, _ = synthetic()
    local = pf._local(pf._runs(cfg, "measured"), {"easting": 0.0, "northing": 0.0})
    crossing = 7.15
    easting = crossing if kind == "utility" else 19.0
    name = pf.utility.PREFIX + "arm"
    template, item = pf.roadside._strip(
        name,
        "cable",
        np.array([[easting, 6.4, -1.0], [easting, 6.4, 1.0]]),
        np.array([0.0, 0.1, 0.0]),
        0.5,
    )
    obj = {"templates": {name: template}, "instances": [item]}
    if kind == "stem":
        obj["templates"]["tree"] = {}
        obj["instances"].append(
            {"template": "tree", "transform": {"position": [crossing, 7.0, 0.0]}}
        )
    gate = crossing if kind == "gate" else 20.0
    monkeypatch.setattr(
        pf.marker_builder, "gate_points", lambda _: [(0, "left", [gate, 6.0, 0.0])]
    )
    with pytest.raises(ValueError, match=kind):
        pf._clearance({"objects": obj}, local)


@pytest.mark.parametrize(
    "fault",
    [
        "lost",
        "collision",
        "shift",
        "status",
        "copy",
        "support",
        "unpooled",
        "credit",
        "origin",
    ],
)
def test_fails_closed_on_changed_build(fault):
    data, report = stage()
    assert pf._registered(data)
    items = data["objects"]
    receipt = data["validation"]["path_fence"]
    if fault == "lost":
        report["cell"]["visuals"]["objects"]["templates"].popitem()
    if fault == "collision":
        next(iter(items["templates"].values()))["bodies"][0]["shapes"].append("box")
    if fault == "shift":
        items["instances"][0]["transform"]["position"][0] += 0.3
        receipt["strip_sha256"] = pf.utility._digest(pf.selection(items))
    if fault == "status":
        receipt["inferred_posts"] = 9
    if fault == "copy":
        items["instances"].append(items["instances"][0])
    if fault == "support":
        receipt["support"]["upper"] = []
    if fault == "unpooled":
        data["validation"].pop("utility")
    if fault == "credit":
        data["sources"]["attribution"] = []
    if fault == "origin":
        data["coordinates"]["origin"] = dict(ORIGIN, easting=43590.1)
    with pytest.raises(ValueError, match="path fence|Path fence"):
        pf.verify_path_fence(data, report)

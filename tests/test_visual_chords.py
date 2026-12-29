"""Two-sided cable knots, full-span gate and continuous terrain guards."""

import copy
import hashlib
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

from touge import survey


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import roadside, visual_chords

    return roadside, visual_chords


def control(modules, *, xshift=0.03, bump=0.02):
    rs, vc = modules
    uid = "lp/test/cable"
    prefix = "touge_side_" + hashlib.sha256(uid.encode()).hexdigest()[:15]
    base = np.array([[0.0, 100.0, 0.0], [1.0, 100 + bump, xshift], [2.0, 100.0, 0.0]])
    parts = rs._rail(base, 0.7, False, np.full(3, 100.0))
    keys = [prefix + "_" + str(i) for i in range(len(parts))]
    obj = {"templates": {}, "instances": []}
    for key, part in zip(keys, parts, strict=True):
        template, instance = rs._strip(key, *part)
        obj["templates"][key] = template
        obj["instances"].append(instance)
    axis = [[-1, 100, -2], [3, 100, -2]]
    stage = {
        "objects": obj,
        "centreline": axis,
        "gates": [{"left": [x, 100, -1], "right": [x, 100, -3]} for x, _, _ in axis],
        "coordinates": {
            "origin": {"crs": "EPSG:6676", "easting": 43000, "northing": -83000}
        },
        "validation": {
            "roadside": {
                "statuses": {"placed": 1},
                "posts": 2,
                "strips": len(parts),
                "triangles": {"cable": 32, "post": 64},
                "metres": {"guardrail": 2.001},
            }
        },
    }
    segment = {
        "start_m": 0,
        "end_m": 2,
        "offset_max_m": 0.0,
        "clearance_m": 0.5,
        "length_m": 2.001,
    }
    row = {
        "id": uid,
        "prefix": prefix,
        "segments": [segment],
        "asset": "roadside/guardrail",
        "category": "guardrail",
        "posts": 2,
        "status": "placed",
        "strips": len(parts),
        "length_m": 2.001,
    }
    lon, lat = survey.INV.transform(base[:, 0] + 43000, -83000 - base[:, 2])
    feature = {
        "id": uid,
        "properties": {
            "asset": row["asset"],
            "category": row["category"],
            "stations_m": [0.0, 1.0, 2.0],
            "method": "raised_return_trace",
            "preview": True,
        },
        "geometry": {"coordinates": np.c_[lon, lat].tolist()},
    }
    surface = (
        np.array([[-1, 100, -2], [-1, 100, 2], [3, 100, -2], [3, 100, 2]], float),
        np.array([[0, 1, 2], [2, 1, 3]]),
    )
    kw = {
        "stage": stage,
        "rows": [row],
        "features": {uid: feature},
        "road": sh.box(-2, -4, 4, -0.5),
        "display": surface,
        "collision": surface,
        "markers_xz": [[1.0, 0.6]],
        "marker_radius": 0.117,
    }
    return vc, kw


def test_remove_only_knots_keep_end_posts_and_register(modules):
    vc, kw = control(modules)
    raw = copy.deepcopy(kw["stage"])
    before = copy.deepcopy(kw["rows"])
    edits, result = vc.plan(**kw)
    assert result["bays"] == 1 and result["two_sided_triangles_saved"] == 16
    assert raw == kw["stage"] and before == kw["rows"]
    assert vc.plan(**kw) == (edits, result)
    rows = vc.apply(kw["stage"], edits)
    assert kw["rows"] == before
    assert rows[0]["segments"][0]["offset_max_m"] == pytest.approx(0.03)
    assert kw["stage"]["validation"]["roadside"]["triangles"] == {
        "cable": 16,
        "post": 64,
    }
    templates = kw["stage"]["objects"]["templates"]
    for key, v in raw["objects"]["templates"].items():
        spec = v["acr_strip"]
        if "cable" in spec["texture"]:
            spec["line"] = [spec["line"][0], spec["line"][-1]]
        assert templates[key] == v
    with pytest.raises(ValueError, match="control changed"):
        vc.apply(kw["stage"], edits)


@pytest.mark.parametrize(
    "case",
    [
        "road",
        "gate",
        "sign",
        "island",
        "marker",
        "trees",
        "manual",
        "wire",
        "corner",
        "radius",
        "height",
    ],
)
def test_no_unverified_bay_adjustments(modules, case):
    vc, kw = control(
        modules,
        xshift=0.055 if case == "radius" else 0.03,
        bump=0.061 if case == "height" else 0.02,
    )
    meta = kw["stage"]["validation"]
    ring = list(sh.box(0.92, 0.19, 1.02, 0.45).exterior.coords)
    if case == "road":
        kw["road"] = sh.box(-2, -4, 4, -0.249)
    if case == "gate":
        kw["stage"]["gates"][0]["left"][2] = 0.0
    if case == "sign":
        meta["fixtures"] = {"items": [{"footprint_xz": ring}]}
    if case == "island":
        meta["island"] = {"enabled": True, "footprint_xz": ring}
    if case == "marker":
        kw["markers_xz"] = [[1.0, -0.11]]
    if case == "trees":
        kw["obstacles"] = [sh.Point(1, 0.1)]
    if case == "manual":
        next(iter(kw["features"].values()))["properties"]["override"] = True
    if case in ("wire", "corner"):
        # Utility coordinates in IR X,Y,Z. Include a future pole near the cable
        # or a wire passing well above it. Make the plan exclusion conservative.
        x = 0.85 if case == "corner" else 5.0
        wire = (
            np.array([[1, 112, -1], [1, 112, 1]])
            if case == "wire"
            else np.array([[5, 112, 0], [5, 112, 1]])
        )
        kw["obstacles"] = vc.utility_exclusions(
            [[x, 100, 0.36]], [("wire", wire, [0, -0.04, 0], 1)], 0.17
        )
    before = copy.deepcopy(kw["stage"])
    edits, result = vc.plan(**kw)
    assert result["bays"] == 0
    assert vc.apply(kw["stage"], edits) == kw["rows"]
    assert kw["stage"] == before


@pytest.mark.parametrize("name", ["display", "collision"])
def test_unseen_ridge_between_nodes_rejects_both_surfaces(modules, name):
    vc, kw = control(modules)
    # A 4 mm high-ground sliver intersects the straight chord at 1.231 m.
    v = np.array(
        [
            [x, 100 + rise, z]
            for x, rise in [(-1, 0), (1.229, 0), (1.231, 0.29), (1.233, 0), (3, 0)]
            for z in [-0.001, 0.001, 0.5]
        ]
    )
    faces = []
    for i in (0, 3, 6, 9):
        for j in (i, i + 1):
            faces.extend([[j, j + 1, j + 3], [j + 3, j + 1, j + 4]])
    # High return ends immediately to the side of the straight chord.
    v[v[:, 2] > 0.01, 1] = 100.0
    kw[name] = (v, np.asarray(faces))
    _, result = vc.plan(**kw)
    assert result["rejects"] == {name: 1}


def test_clearance_crossover_between_knots(modules):
    _, vc = modules
    # Both endpoints pass. At the interior ten-centimetre threshold the
    # proposed line is lower than the old one and must still be rejected.
    assert not vc._clear(np.array([[0.0, 0.2]]), np.array([[0.0, 0.11]]))
    assert vc._clear(np.array([[0.0, 0.2]]), np.array([[0.02, 0.19]]))


def test_shared_edge_rejects_missing_and_double_ground(modules):
    vc, kw = control(modules)
    v, f = kw["display"]
    a = np.array([[-1.0, 2.0]])
    b = np.array([[3.0, -2.0]])
    assert len(vc._knots(a, b, (v, f))[0]) == 2
    with pytest.raises(ValueError, match="Conflicting"):
        vc._knots(a, b, (np.vstack([v, v + [0, 0.005, 0]]), np.vstack([f, f + 4])))
    with pytest.raises(ValueError, match="ground|Gap"):
        vc._knots(a, b + [0.2, 0], (v, f))


def test_stale_roads_and_attached_utilities_are_not_rewritten(modules):
    vc, kw = control(modules)
    edits, _ = vc.plan(**kw)
    kw["stage"]["validation"]["utility"] = {"enabled": True}
    with pytest.raises(ValueError, match="control changed"):
        vc.apply(kw["stage"], edits)
    with pytest.raises(ValueError, match="before utility"):
        vc.plan(**kw)


@pytest.mark.parametrize("change", ["mask", "review", "count"])
def test_stale_selection_and_review_leave_all_strands_intact(modules, change):
    vc, kw = control(modules)
    edits, _ = vc.plan(**kw)
    before = copy.deepcopy(kw["stage"])
    if change == "mask":
        edits = replace(edits, strips=edits.strips[1:])
    elif change == "review":
        edits = replace(edits, review=b"[]")
    else:
        edits = replace(edits, removed=edits.removed - 4)
    with pytest.raises(ValueError, match="control changed"):
        vc.apply(kw["stage"], edits)
    assert kw["stage"] == before


def test_coincident_neighbour_post_cannot_replace_a_missing_anchor(
    modules, monkeypatch
):
    vc, kw = control(modules)
    runs, posts, walls = vc.rails._decode(kw["stage"], kw["rows"], kw["features"])
    _, centre, size = posts[-1]
    changed = [*posts[:-1], ("lp/other/cable", centre, size)]
    monkeypatch.setattr(vc.rails, "_decode", lambda *_: (runs, changed, walls))
    with pytest.raises(ValueError, match="posts do not match"):
        vc.plan(**kw)

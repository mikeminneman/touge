"""Geographic and material controls for the standalone cable review."""

import hashlib
import json
import sys
import tomllib
import zipfile
from pathlib import Path

import laspy
import numpy as np
import pytest

from touge import project, road, roadside, width

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from scripts import cable_depth as study
finally:
    sys.path.pop(0)


def fit():
    s = np.arange(0, 24.5, 0.5)
    return {
        "s": s,
        "xy": np.c_[s, np.zeros_like(s)],
        "arc": s,
        "z": 100 + 0.01 * s,
        "bank": s * 0,
        "crown": s * 0,
        "edges": np.full((len(s), 2), 3.5),
        "line": np.full((len(s), 2), 3.1),
        "flags": np.ones(len(s), bool),
    }


def surface():
    # A crest at x=1 hidden between the two endpoints of a horizontal cable.
    v = np.array([[x, 100 + (x == 1), y] for x in (0, 1, 2) for y in (-2, 2)], float)
    faces = np.array([[0, 2, 1], [1, 2, 3], [2, 4, 3], [3, 4, 5]])
    return v, faces


def strands():
    xs = np.array([0.0, 2.0])
    return np.stack(
        [np.c_[xs, xs * 0 + z, xs * 0] for z in (100.2, 100.3, 100.4, 100.5)]
    )


def ride(reverse=False):
    path = np.zeros((3, 8))
    path[:, 1] = [0, 1, 2]
    path[:, 7] = [2, 1, 0] if reverse else [0, 1, 2]
    return {"path": path}


def test_intermediate_crest_has_two_real_crossings():
    mesh = surface()
    distances, guide, _, z, levels = study._profiles(
        strands(), {"display": mesh, "collision": mesh}, ride()
    )
    gap = z[:, 3] - levels["display"]
    assert gap.min() == pytest.approx(-0.5)
    assert np.array_equal(levels["display"], levels["collision"])
    assert study._crossings(distances, guide, gap, [0, 2]) == [
        {"viewer_m": [0.5, 1.5], "length_m": 1.0}
    ]
    with pytest.raises(ValueError, match="support"):
        study._crossings(distances, guide, gap, [0.8, 2])


def test_ride_and_transformed_post_order_are_fixed():
    with pytest.raises(ValueError, match="projection"):
        study._profiles(strands(), {"display": surface()}, ride(reverse=True))
    with pytest.raises(ValueError, match="Collapsed"):
        study._profiles(strands()[:, [0, 0]], {"display": surface()}, ride())


@pytest.mark.parametrize("case", ["open", "overlap"])
def test_missing_or_double_ground_is_never_interpolated(case):
    v, f = surface()
    if case == "open":
        f = f[:-1]
    else:
        v = np.vstack((v, v + [0, 0.02, 0]))
        f = np.vstack((f, f + 6))
    with pytest.raises(ValueError, match="Gap|Missing|Conflicting"):
        study._profiles(strands(), {"display": (v, f)}, ride())


def test_section_distinguishes_classification_both_flights_and_grade():
    r = fit()
    pts = np.array(
        [
            [0.9, 0.02, 100.4, 2, 146, 1, 1],
            [1.1, -0.05, 100.3, 1, 147, 1, 2],
            [1.55, 0.02, 100.2, 2, 146, 1, 1],
        ]
    )
    mesh = surface()
    row = study._section(
        np.array([1.0, 0]),
        1.0,
        np.arange(4) * 0.1 + 100.2,
        r,
        {"display": mesh, "collision": mesh},
        np.zeros(2),
        pts,
        [lambda xy: xy[:, 0] * 0 + 100],
    )
    assert row["display"] == row["collision"] == pytest.approx(101)
    assert row["n0"] == 1
    assert row["points"] == [
        [0.02, 100.401, 146, 2, 1, 1],
        [-0.05, 100.299, 147, 1, 1, 2],
    ]
    with pytest.raises(ValueError, match="Unbounded"):
        study._section(
            np.array([1.0, 0]),
            1.0,
            np.arange(4) * 0.1 + 100.2,
            r,
            {"display": mesh, "collision": mesh},
            np.zeros(2),
            pts,
            [lambda xy: np.full(len(xy), np.nan)],
        )


def test_half_metre_cache_first_tie_and_closest():
    points = np.array(
        [[0.125, 0.25, 1], [0.375, 0.25, 2], [0.53, 0.25, 3], [0.74, 0.25, 4]]
    )
    assert study._cache(points)[:, 2].tolist() == [1, 4]
    assert study._cache(points[::-1])[:, 2].tolist() == [2, 4]


@pytest.mark.parametrize(
    "case", ["origin", "frame", "direction", "archive", "project", "crs"]
)
def test_stale_or_wrong_coordinate_dependencies(case):
    stage = {
        "id": "example",
        "coordinates": {
            "origin": {"easting": 900, "northing": 500, "crs": "EPSG:6676"}
        },
        "direction": "forwards",
    }
    cfg = {"archive": 31, "frame": "fr", "project": "example"}
    archive = {**cfg, "origin": [900, 500, 30]}
    ride_meta = dict(archive)
    assert study._check_frame(stage, archive, ride_meta, cfg).tolist() == [900, 500]
    if case == "origin":
        ride_meta["origin"] = [900, 500.02, 30]
    elif case == "direction":
        stage["direction"] = "reverse"
    elif case == "crs":
        stage["coordinates"]["origin"]["crs"] = "EPSG:4326"
    else:
        archive[case] = None
    with pytest.raises(ValueError, match="archive"):
        study._check_frame(stage, archive, ride_meta, cfg)


def test_paths_are_resolved_against_the_manifest_and_all_geometry_is_bound(tmp_path):
    prep = tmp_path / "sample"
    (prep / "render").mkdir(parents=True)
    files = ["stage.json", "collision.glb", "render/touge_approach_surface.glb"]
    for key in files:
        (prep / key).write_bytes(key.encode())
    arch = {"hashes": {key: project.sha(prep / key) for key in files}}
    path = tmp_path / "paths.json"
    path.write_text(json.dumps({"prepared": "sample"}))
    assert study._prepared(path, arch) == prep
    for key in files:
        (prep / key).write_bytes(b"wrong geometry")
        with pytest.raises(ValueError, match="archive geometry"):
            study._prepared(path, arch)
        (prep / key).write_bytes(key.encode())


def test_count_order_and_identity_of_strands_and_posts(monkeypatch):
    token = "sample"
    prefix = "touge_side_" + hashlib.sha256(token.encode()).hexdigest()[:15]
    row = {
        "prefix": prefix,
        "category": "guardrail",
        "id": token,
        "posts": 2,
        "strips": 6,
        "status": "placed",
        "segments": [{}],
        "omitted_m": 0,
    }
    cfg = {"candidate": token}
    stage = {
        "objects": {
            "instances": [
                {"template": prefix + "_" + str(j), "transform": {}} for j in range(6)
            ]
        }
    }
    cables = strands()

    def strip(obj, transforms, key):
        i = int(key.split("_")[-1])
        if i < 4:
            return "cable", cables[i], cables[i] - 0.026
        return "post", np.repeat([[2 * (i - 4), 101.0, 0]], 3, axis=0), None

    monkeypatch.setattr(study.rail_occlusion, "_strip", strip)
    assert study._strands(stage, row, cfg)[0].shape == (4, 2, 3)
    cables[1, 1, 2] += 0.003
    with pytest.raises(ValueError, match="strand"):
        study._strands(stage, row, cfg)
    stage["objects"]["instances"].append(stage["objects"]["instances"][0])
    with pytest.raises(ValueError, match="duplicate"):
        study._strands(stage, row, cfg)


def test_reads_real_las_structure_only_under_the_registered_hash(tmp_path):
    source = laspy.LasData(laspy.LasHeader(point_format=3, version="1.2"))
    source.x = np.array([1.0, 2.0, 80.0])
    source.y = np.array([1.0, 1.0, 1.0])
    source.z = np.array([2.0, 3.0, 4.0])
    source.classification = np.array([1, 2, 2])
    source.point_source_id = np.array([146, 147, 146])
    source.number_of_returns = np.array([1, 2, 1])
    source.return_number = np.array([1, 2, 1])
    path = tmp_path / "raw/2019/LP/Ground/08/MF/80/08MF8069.zip"
    path.parent.mkdir(parents=True)
    raw = tmp_path / "08MF8069.las"
    source.write(raw)
    with zipfile.ZipFile(path, "w") as z:
        z.write(raw, raw.name)
    config = {"sheet": "08MF8069", "ground_sha256": project.sha(path)}
    sample = np.zeros((2, 2))
    pts = study._points(tmp_path, config, sample)
    assert pts[:, 2:].tolist() == [[2, 1, 146, 1, 1], [3, 2, 147, 2, 2]]
    with pytest.raises(ValueError, match="Changed airborne"):
        study._points(tmp_path, {**config, "ground_sha256": "stale"}, sample)
    with pytest.raises(ValueError, match="Invalid airborne"):
        study._points(tmp_path, {**config, "sheet": "../local"}, sample)


def test_replays_true_support_and_rejects_a_shifted_base(monkeypatch):
    r = fit()
    rows = np.arange(15, 28)
    off = np.full(len(r["s"]), np.nan)
    off[rows] = 4.5
    base = np.zeros_like(off)
    rise = np.full_like(off, 0.55)
    cfg = {"section_frame": width.frame_id(r), "base_sample_m": 10}
    feature = roadside._feature(
        r,
        cfg["section_frame"],
        road.frame(r["xy"])[1],
        1,
        rows,
        off,
        r["z"],
        rise,
        anchors={},
    )
    points = np.array([[10.0, 4.31, 100.1, 2, 146, 1, 1]] * 4)
    monkeypatch.setattr(
        study.margins,
        "_project",
        lambda *args: (np.arange(4), np.full(4, 20), np.full(4, 4.31), np.zeros(4)),
    )
    monkeypatch.setattr(roadside, "_sparse_rail", lambda *a: (off, base, rise))
    _, _, info = study._trace(r, feature, points, cfg)
    assert info["support"] == 4 and info["roadward_cm"] == [19.0, 19.0]
    points[0, 3] = 1
    with pytest.raises(ValueError, match="footing"):
        study._trace(r, feature, points, cfg)
    points[0, 3] = 2
    base[rows] = 0.1
    with pytest.raises(ValueError, match="detector"):
        study._trace(r, feature, points, cfg)


def test_local_export_separates_measurements_from_presentation(tmp_path):
    payload = {
        "frame": "local",
        "stations": [{"top": 54.302, "points": [[0.1, 44.17]]}],
    }
    study.write(tmp_path, payload)
    assert json.loads((tmp_path / "evidence.json").read_bytes()) == payload
    assert (tmp_path / "index.html").read_bytes() == study.PAGE.read_bytes()
    text = study.PAGE.read_text("utf8")
    assert "fetch('./evidence.json'" in text and "54.302" not in text
    assert str(tmp_path) not in text and "__OBSERVATIONS__" not in text
    assert {f.name for f in tmp_path.iterdir()} == {"evidence.json", "index.html"}
    with pytest.raises(ValueError):
        study.write(tmp_path, {"bad": float("nan")})
    assert json.loads((tmp_path / "evidence.json").read_bytes()) == payload


def test_review_window_binds_the_documented_bay():
    cfg = tomllib.loads(study.CONFIG.read_text(encoding="utf8"))
    assert cfg["archive"] == 31 and cfg["posts"] == [10, 11]
    assert cfg["survey_range_m"] == [6185.0, 6188.0]
    assert cfg["section_frame"] in cfg["candidate"]

"""A synthetic stage where guide, survey, centreline and clock distances differ."""

import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest

from touge import acr, project, survey, terrain_ir, width

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from scripts import skyline_timing as timing
finally:
    sys.path.pop(0)


def _road():
    station = np.arange(0.0, 500.5, 0.5)
    x = 1.06 * station + 0.20 * np.sin(0.25 * station)
    line = np.column_stack([x, np.zeros_like(x), x * 0.03])
    vertices = line[:, None] + np.linspace(-3, 3, 7)[None, :, None] * [0, 1, 0.04]
    origin = np.array([43000.0, -82000.0, 900.0])
    mesh = {
        "vertices": vertices.reshape(-1, 3),
        "origin": origin,
        "centerline": line,
        "station": station,
        "widths": np.full(len(x), 6.0),
    }
    # Guide knots are deliberately off mesh rows. A conversion retaining
    # only gates or only mesh rows will miss the sharp local guide bend.
    arc = np.r_[0.0, 140.0, 140.25, 140.5, 250.0, 500.0]
    guide = np.r_[0.0, 142.0, 142.12, 142.50, 256.0, 511.0]
    road = {"arc": arc, "s": guide, "xy": origin[:2] + np.column_stack([arc, arc * 0])}
    return mesh, road


@pytest.fixture
def example(tmp_path):
    mesh, road = _road()
    data = tmp_path / "data/processed/skyline"
    data.mkdir(parents=True)
    np.savez(data / "mesh.npz", **mesh)
    np.savez(data / "road.npz", **road)
    route = tmp_path / "routes/skylines.geojson"
    survey.write_json(
        route, {"type": "LineString", "coordinates": [[139, 35], [139, 35.01]]}
    )
    export = tmp_path / "build/skyline/stage"
    acr.export_stage(
        export,
        mesh["vertices"],
        terrain_ir._faces(len(mesh["station"]), 7),
        mesh["centerline"],
        mesh["widths"],
        origin=mesh["origin"],
        stage_id="skyline",
    )
    checks = tmp_path / "checks"
    ir = checks / "ir/TougeSkylinePilot"
    shutil.copytree(export, ir)
    # An upstream scenery edit can change the stage digest without changing
    # gate positions. Registration still has to verify the full prepared file.
    stage = timing._read(ir / "stage.json")
    stage["objects"] = {"instances": [], "templates": {}}
    survey.write_json(ir / "stage.json", stage)
    frame = width.frame_id(road)
    survey.write_json(
        data / "generation.json",
        {
            "project": "skyline",
            "guide": "skylines.geojson",
            "frame": frame,
            "inputs_sha256": {"skylines.geojson": project.sha(route)},
            "artifacts_sha256": {
                p.relative_to(tmp_path).as_posix(): project.sha(p)
                for p in (
                    data / "mesh.npz",
                    data / "road.npz",
                    export / "stage.json",
                    export / "collision.glb",
                )
            },
        },
    )
    survey.write_json(checks / "report.json", {"ok": True})
    manifest = checks / "paths.json"
    survey.write_json(
        manifest,
        {
            "id": "TougeSkylinePilot",
            "prepared": "ir/TougeSkylinePilot",
            "report": "report.json",
        },
    )
    site = tmp_path / timing.SITE
    station = mesh["station"]
    values = np.column_stack(
        [
            station,
            mesh["centerline"],
            mesh["widths"],
            np.zeros((len(station), 2)),
            np.interp(station, road["arc"], road["s"]),
        ]
    )
    survey.write_json(
        site / "ride/index.json",
        {
            "project": "skyline",
            "guide": "skylines",
            "frame": frame,
            "origin": mesh["origin"].tolist(),
            "path": values[::4].round(5).tolist(),
        },
    )
    survey.write_json(
        site / "history/b7/index.json",
        {
            "project": "skyline",
            "archive": 7,
            "frame": frame,
            "origin": mesh["origin"].tolist(),
            "length": stage["length_m"],
            "hashes": {
                "mesh.npz": project.sha(data / "mesh.npz"),
                "road.npz": project.sha(data / "road.npz"),
                "stage.json": project.sha(ir / "stage.json"),
                "collision.glb": project.sha(ir / "collision.glb"),
                "report": project.sha(checks / "report.json"),
            },
        },
    )
    return manifest


def test_distinct_axes_and_all_clock_anchors(example, tmp_path):
    result = timing.timing(example, 7, tmp_path)
    stage = timing._read(example.parent / "ir/TougeSkylinePilot/stage.json")
    source = timing._read(tmp_path / "build/skyline/stage/stage.json")
    assert (
        result["gates"] == timing.gate_signature(source) == timing.gate_signature(stage)
    )
    assert result["stage_sha256"] == project.sha(
        example.parent / "ir/TougeSkylinePilot/stage.json"
    )
    assert result["collision_sha256"] == project.sha(
        example.parent / "ir/TougeSkylinePilot/collision.glb"
    )
    assert result["frame"] == width.frame_id(_road()[1])
    assert result["guide_length_m"] == 511.0 and result["total_distance_m"] > 529.0
    guide, elapsed = np.asarray(result["samples"]).T
    assert np.all(np.diff(guide) > 0) and np.all(np.diff(elapsed) > 0)
    assert elapsed[0] < 0 < result["length_m"] < elapsed[-1]
    assert [c["type"] for c in result["clocks"]] == ["start", "time", "time", "finish"]
    assert result["clocks"][0]["timed_m"] == 0
    assert result["clocks"][-1]["timed_m"] == result["length_m"]
    for c in result["clocks"]:
        assert [c["guide_m"], c["timed_m"]] in result["samples"]
        assert len({c["ride_m"], c["guide_m"], c["gate_m"], c["timed_m"]}) == 4
    mesh, road = _road()
    gate_rows = np.array(stage["validation"]["gate_rows"])
    gate_s = np.interp(mesh["station"][gate_rows], road["arc"], road["s"])
    assert np.isin(gate_s, guide).all()
    probe = np.union1d(mesh["station"], road["arc"])
    exact = (
        np.interp(probe, mesh["station"], mesh["centerline"][:, 0])
        - result["clocks"][0]["gate_m"]
    )
    values = np.interp(np.interp(probe, road["arc"], road["s"]), guide, elapsed)
    assert np.max(abs(values - exact)) == pytest.approx(result["max_error_m"])
    assert result["max_error_m"] <= 0.01
    assert str(tmp_path) not in json.dumps(result, allow_nan=False)


@pytest.mark.parametrize(
    "target",
    [
        "checks/report.json",
        "checks/ir/TougeSkylinePilot/stage.json",
        "checks/ir/TougeSkylinePilot/collision.glb",
        "routes/skylines.geojson",
        "data/processed/skyline/mesh.npz",
        "data/processed/skyline/road.npz",
        "build/skyline/stage/stage.json",
        "build/skyline/stage/collision.glb",
    ],
)
def test_stale_files_rejected(target, example, tmp_path):
    p = tmp_path / target
    p.write_bytes(p.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="Archive|Stale"):
        timing.timing(example, 7, tmp_path)


@pytest.mark.parametrize(
    "field", ["frame", "origin", "height", "guide", "stripe", "reversed"]
)
def test_rejects_mismatched_ride(example, tmp_path, field):
    p = tmp_path / timing.SITE / "ride/index.json"
    ride = timing._read(p)
    if field == "frame":
        ride["frame"] = "unknown"
    elif field == "origin":
        ride["origin"][0] += 0.01
    elif field == "reversed":
        ride["path"].reverse()
    else:
        ride["path"][4][{"height": 3, "guide": 7, "stripe": 0}[field]] += 0.01
    survey.write_json(p, ride)
    with pytest.raises(ValueError, match="ride|Viewer"):
        timing.timing(example, 7, tmp_path)


@pytest.mark.parametrize(
    "fault",
    [
        "distance",
        "id",
        "row",
        "width",
        "crossing",
        "edge",
        "clock",
        "split",
        "forward",
        "finish",
        "collision",
    ],
)
def test_rejects_invalid_gates_even_after_rehash(example, tmp_path, fault):
    stage, doc, raw = terrain_ir._read(example.parent / "ir/TougeSkylinePilot")
    xyz, _ = terrain_ir._arrays(doc, raw, 0, acr.CODE)
    mesh, road = _road()
    ride = timing._read(tmp_path / timing.SITE / "ride/index.json")
    index = timing._read(tmp_path / timing.SITE / "history/b7/index.json")
    g = stage["gates"][3]
    if fault == "distance":
        g["distance"] += 0.015
    if fault == "id":
        g["id"] = 2
    if fault == "row":
        stage["validation"]["gate_rows"][3] += 1
    if fault == "width":
        g["width"] += 0.1
    if fault == "edge":
        g["right"][2] += 0.02
    if fault == "crossing":
        g["crossing"][0] += 0.02
    if fault == "clock":
        stage["timing"][2]["distance_from_start"] += 0.001
    if fault == "split":
        stage["timing"][2]["split_id"] = 1
    if fault == "forward":
        stage["timing"][0]["forward"][0] *= -1
    if fault == "finish":
        stage["length_m"] += 0.5
    if fault == "collision":
        xyz = xyz.copy()
        xyz[8, 2] += 0.01
        stage["validation"]["position_sha256"] = acr._position_digest(xyz)
    with pytest.raises(ValueError):
        timing._mapping(stage, mesh, road, xyz, ride, index)


def test_rejects_an_archive_with_another_clock(example, tmp_path):
    p = example.parent / "ir/TougeSkylinePilot/stage.json"
    stage = timing._read(p)
    stage["timing"][1]["gate"] += 1
    survey.write_json(p, stage)
    path = tmp_path / timing.SITE / "history/b7/index.json"
    index = timing._read(path)
    index["hashes"]["stage.json"] = project.sha(p)
    survey.write_json(path, index)
    with pytest.raises(ValueError, match="Prepared timing"):
        timing.timing(example, 7, tmp_path)


def test_cli_preserves_existing_site_feed_on_stale_replay(
    example, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    argv = ["skyline_timing.py", str(example), "--archive", "7"]
    monkeypatch.setattr(sys, "argv", argv)
    timing.main()
    path = timing.SITE / "timing.json"
    previous = path.read_bytes()
    timing.main()
    assert path.read_bytes() == previous
    for out in [example, timing.SITE / "ride/other.json", Path("data/new.json")]:
        monkeypatch.setattr(sys, "argv", argv + ["--output", str(out)])
        with pytest.raises(ValueError):
            timing.main()
    monkeypatch.setattr(sys, "argv", argv)
    (example.parent / "report.json").write_text("stale")
    with pytest.raises(ValueError, match="report"):
        timing.main()
    assert path.read_bytes() == previous

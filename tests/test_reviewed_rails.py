"""Rerun reviewed airborne bands in a small linked survey. No game or network."""

import json
import sqlite3
from contextlib import closing

import numpy as np
import pytest
import shapely as sh

from touge import link_scenery, project, reviewed_rails, scenery, survey, width


def setup(root, side="right", case=""):
    full = root / "data" / "processed" / "route"
    src = full.parent / "ridge"
    full.mkdir(parents=True)
    src.mkdir()
    (root / "routes").mkdir()
    arc = np.linspace(0, 18, 91)
    xy = np.column_stack((43000 + arc, np.full_like(arc, -85000)))
    edges = np.full_like(xy, 3.5)
    if case == "clearance":
        edges[40, 0] = 4.45
    frame = width.frame_id({"xy": xy})
    for folder in (src, full):
        np.savez(
            folder / "road.npz",
            xy=xy,
            s=arc,
            arc=arc,
            edges=edges,
            z=900 + arc * 0.04,
            bank=np.full_like(arc, 0.05),
            crown=np.full_like(arc, -0.002),
            flags=arc > 10,
        )
    # Two 12 m windows overlap over six metres. A beam begins and ends inside.
    sign = 1 if side == "left" else -1
    cloud = []
    for s in np.arange(0.1, 18, 0.2):
        for dist, h, cls in ((4.5, 0.68, 1), (4.48, 0.0, 2), (4.92, -0.04, 2)):
            if cls == 1 and (s < 1 or s > 17 or (case == "gap" and 6 < s < 7.1)):
                continue
            if cls == 2 and dist > 4.8 and case == "bank":
                h = 0.74
            if cls == 2 and dist < 4.8 and case == "hole" and 7 < s < 9:
                continue
            z = (
                900
                + 0.04 * s
                + sign * 0.05 * dist
                - 0.002 * (dist**2 - (dist - 3.5) ** 2)
                + h
            )
            cloud.append((43000 + s, -85000 + sign * dist, z, cls))
    rows = np.array(cloud)
    np.savez(
        src / "cloud.npz",
        p=rows[:, :3],
        cls=rows[:, 3].astype("u1"),
        intensity=np.ones(len(rows)),
    )
    scenery.write_collection(src, link_scenery._overrides(src), [], [])
    path = root / "routes" / "route.rails.toml"
    plan = f'''frame = "{frame}"

[[beam]]
source_project = "ridge"
source_frame = "{frame}"
side = "{side}"
windows = [0, 1]
limits_m = [1.09, 16.91]
upper_hits = {int((rows[:, 3] == 1).sum())}
photo_review = "Unconfirmed pale stripe, offset 0.2 m"
'''
    path.write_text(plan, encoding="utf8")
    return full, src, path


def records(folder):
    return json.loads((folder / "scenery.geojson").read_bytes())["features"]


@pytest.mark.parametrize("side", ["right", "left"])
def test_review_uses_actual_extent_ground_and_direction_and_keeps_overrides(
    tmp_path, side
):
    full, src, path = setup(tmp_path, side)
    digest = project.input_hashes(path.with_name("route.geojson"), {})
    assert digest[path.name] == project.sha(path)
    link_scenery.generate(full, [src])
    (f,) = records(full)
    p = f["properties"]
    assert p["source_project"] == "ridge" and p["source_frame"] == p["frame"]
    assert p["side"] == side and p["preview"] and p["provisional"]
    assert p["flagged_width_rows"] > 0 and p["review_warnings"]
    assert p["confidence"] == 0.25 and p["asset"] == "roadside/guardrail"
    assert p["echo_rows"] == len(p["echo_stations_m"]) == 80
    assert p["beam_evidence"]["evidence"] == "isolated_band"
    assert p["start_m"] == 1.1 and p["end_m"] == 16.9
    assert p["minimum_margin_m"] == 1.0 and p["height_m"] == 0.68
    xyz = np.array(f["geometry"]["coordinates"])
    east, north = survey.FWD.transform(*xyz[:, :2].T)
    s = np.array(p["stations_m"])
    np.testing.assert_allclose(east, 43000 + s, atol=0.001, rtol=0)
    sign = 1 if side == "left" else -1
    np.testing.assert_allclose(north, -85000 + sign * 4.5, atol=0.001, rtol=0)
    np.testing.assert_allclose(
        xyz[:, 2],
        900 + 0.04 * s + sign * 0.05 * 4.5 - 0.002 * (4.5**2 - 1),
        atol=0.001,
        rtol=0,
    )
    edits = link_scenery._overrides(full)
    survey.write_json(edits, {f["id"]: {"preview": False, "note": "Inspect the crest"}})
    for _ in range(2):
        assert link_scenery.generate(full, [src])["unmatched_overrides"] == []
        (resolved,) = records(full)
        q = resolved["properties"]
        assert resolved["id"] == f["id"] and not q["preview"]
        assert (
            q["note"] == "Inspect the crest"
            and q["review_warnings"] == p["review_warnings"]
        )
        with closing(sqlite3.connect(full / "scenery.sqlite")) as db:
            (detected,) = db.execute("SELECT properties FROM detections").fetchone()
            assert json.loads(detected)["preview"]
    assert records(src) == []
    path.unlink()
    assert link_scenery.generate(full, [src])["unmatched_overrides"] == [f["id"]]
    assert not records(full) and edits.is_file()


@pytest.mark.parametrize(
    "case,match",
    [
        ("gap", "internal gaps"),
        ("bank", "isolated beam support"),
        ("hole", "Missing local ground"),
        ("clearance", "pavement clearance"),
        ("stale", "route frame"),
        ("source", "source frame"),
        ("bounds", "limits"),
        ("shift", "endpoints"),
        ("duplicate", "overlap"),
        ("omitted", "overlap"),
        ("wrong_side", "isolated beam support"),
        ("changed_hits", "changed rail returns"),
        ("sparse", "consecutive"),
        ("unreviewed", "imagery review"),
    ],
)
def test_invalid_review_fails_before_replacing_existing_inventory(
    tmp_path, case, match
):
    full, src, path = setup(tmp_path, case=case)
    text = path.read_text(encoding="utf8")
    if case == "stale":
        text = text.replace('frame = "', 'frame = "bad', 1)
    if case == "source":
        text = text.replace('source_frame = "', 'source_frame = "bad')
    if case == "bounds":
        text = text.replace("16.91", "18.05")
    if case == "shift":
        text = text.replace("16.91", "17.91")
    if case == "wrong_side":
        text = text.replace('side = "right"', 'side = "left"')
    if case == "changed_hits":
        text = text.replace("upper_hits = 80", "upper_hits = 81")
    if case == "sparse":
        text = text.replace("[0, 1]", "[0, 2]")
    if case == "unreviewed":
        text = text.replace("Unconfirmed pale stripe, offset 0.2 m", "")
    if case == "duplicate":
        text += "\n" + text[text.index("[[beam]]") :]
    if case == "omitted":
        ll = np.column_stack(survey.INV.transform([43004, 43010], [-85004.5, -85004.5]))
        f = scenery.candidate(
            "lp/roadside/original",
            "guardrail",
            sh.LineString(np.c_[ll, [900, 900]]),
            scenery.LIDAR,
            0.4,
            scenery.LIDAR_CREDIT,
        )
        edits = link_scenery._overrides(src)
        survey.write_json(edits, {f["id"]: {"skip": True}})
        scenery.write_collection(src, edits, [f], [])
    path.write_text(text, encoding="utf8")
    previous = full / "scenery.geojson"
    previous.write_text("earlier inventory")
    with pytest.raises(ValueError, match=match):
        link_scenery.generate(full, [src])
    assert (
        previous.read_text() == "earlier inventory"
        and not (full / "scenery.sqlite").exists()
    )


@pytest.mark.parametrize("case, count", [("", 1), ("gap", 2)])
def test_measurement_reports_distinct_runs_without_editing(tmp_path, case, count):
    full, src, path = setup(tmp_path, case=case)
    previous = path.read_bytes()
    data = reviewed_rails.measure(full, src, "right", [0, 1])
    assert data["source_project"] == src.name and data["windows"] == [0, 1]
    assert data["frame"] == data["source_frame"]
    assert len(data["runs"]) == count
    assert all(r["max_spacing_m"] <= 1 for r in data["runs"])
    if count == 1:
        assert data["runs"][0]["upper_hits"] == 80
    assert path.read_bytes() == previous
    assert not (full / "scenery.geojson").exists()

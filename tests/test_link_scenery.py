"""Geographic evidence stays put as the station frame and road width change."""

import json

import numpy as np
import pytest
import shapely as sh

from touge import link_scenery, scenery, survey, width


def fit(root, name="full", start=0, end=30, offset=0.0, half=3.0):
    folder = root / "data" / "processed" / name
    folder.mkdir(exist_ok=True, parents=True)
    (root / "routes").mkdir(exist_ok=True)
    s = np.arange(start, end + 1, dtype=float)
    x = 43000 + 1.5 * s - 0.5 * np.maximum(5 - s, 0)
    xy = np.c_[x, np.full(len(s), -85000 + offset)]
    np.savez(
        folder / "road.npz", s=s, arc=x - x[0], xy=xy, edges=np.full_like(xy, half)
    )
    return folder, width.frame_id({"xy": xy})


def point(s):
    key = f"lp/peak/{s}/test"
    return scenery.candidate(
        key,
        "tree",
        sh.Point(survey.INV.transform(43000 + 1.5 * s, -84994)),
        scenery.LIDAR,
        0.7,
        scenery.LIDAR_CREDIT,
        method="canopy_peak",
        height_m=14,
        ground_z_m=900,
    )


def trace(frame, gutter=False):
    xy = np.c_[43000 + 1.5 * np.arange(11, 15), np.full(4, -84996.5)]
    geo = np.column_stack(survey.INV.transform(*xy.T))
    arc = [1.5, 3, 4.5, 6]
    depth = np.full(4, 900)
    if gutter:
        fields = {
            "samples": np.c_[arc, xy, depth].tolist(),
            "length_m": 4.5,
            "holdout_windows": 3,
            "holdout_dips": 2,
        }
    else:
        fields = {
            "stations_m": arc,
            "outward": [[0, 1]] * 4,
            "margin_m": [0.5] * 4,
            "echo_stations_m": arc[1:-1],
        }
    return scenery.candidate(
        "lp/channel/example" if gutter else "lp/roadside/example",
        "drainage_channel" if gutter else "guardrail",
        sh.LineString(np.c_[geo, depth]),
        scenery.LIDAR,
        0.65,
        scenery.LIDAR_CREDIT,
        side="left",
        frame=frame,
        preview=not gutter,
        **fields,
    )


def save(folder, items, patch=None):
    edits = link_scenery._overrides(folder)
    if patch is not None:
        survey.write_json(edits, patch)
    scenery.write_collection(folder, edits, items, [])


def resolved(folder):
    doc = json.loads((folder / "scenery.geojson").read_bytes())
    return {f["id"]: f for f in doc["features"]}


def test_transfer_rebases_stations_and_not_geography(tmp_path):
    full, combined = fit(tmp_path, offset=0.1)
    source, frame = fit(tmp_path, "north", 10, 16)
    save(source, [trace(frame), trace(frame, True)])
    old = resolved(source)
    result = link_scenery.generate(full, [source])
    new = resolved(full)
    assert result["frame"] == combined
    assert result["categories"] == {"drainage_channel": 1, "guardrail": 1}
    assert (full / "scenery.sqlite").is_file()
    assert old == resolved(source)
    for uid, f in new.items():
        assert f["geometry"] == old[uid]["geometry"]
        assert f["properties"]["source_frame"] == frame
        assert f["properties"]["frame"] == combined
    p = new["lp/roadside/example"]["properties"]
    assert p["stations_m"] == [19, 20.5, 22, 23.5]
    assert [p["start_m"], p["end_m"]] == [19, 23.5]
    assert p["echo_stations_m"] == [20.5, 22]
    assert p["margin_m"] == [0.4] * 4 and p["preview"]
    d = new["lp/channel/example"]["properties"]
    assert [x[0] for x in d["samples"]] == p["stations_m"]
    assert d["holdout_windows"] == 3 and d["holdout_dips"] == 2 and not d["preview"]


def test_clearance_change_can_only_disqualify(tmp_path):
    full, _ = fit(tmp_path, half=3.4)
    source, frame = fit(tmp_path, "north", 10, 16)
    rail = trace(frame)
    save(source, [rail])
    link_scenery.generate(full, [source])
    p = resolved(full)[rail["id"]]["properties"]
    assert "linked_pavement_clearance" in p["conflicts"] and not p["preview"]
    rail["properties"]["preview"] = False
    save(source, [rail])
    fit(tmp_path, half=2.5)
    link_scenery.generate(full, [source])
    assert not resolved(full)[rail["id"]]["properties"]["preview"]


def test_overlap_respects_section_exclusions_and_full_stage_edits(tmp_path):
    full, _ = fit(tmp_path)
    a, _ = fit(tmp_path, "north", 10, 16)
    b, _ = fit(tmp_path, "south", 16, 23)
    key = point(16)["id"]
    skip = point(17)["id"]
    save(a, [point(9), point(16), point(17)], {skip: {"skip": True}})
    save(b, [point(16), point(17)], {key: {"asset": "tree/reviewed", "note": "keep"}})
    survey.write_json(link_scenery._overrides(full), {key: {"height_m": 16}})
    for _ in range(2):
        r = link_scenery.generate(full, [a, b])
        assert r["outside_intervals"] == r["duplicates"] == r["section_skips"] == 1
        records = resolved(full)
        assert records.keys() == {key}
        p = records[key]["properties"]
        assert p["override"] and p["source_override"] and p["source_project"] == "south"
        assert (
            p["height_m"] == 16
            and p["asset"] == "tree/reviewed"
            and p["note"] == "keep"
        )
    link_scenery._overrides(b).unlink()
    with pytest.raises(ValueError, match="stale scenery edits"):
        link_scenery.generate(full, [a, b])


@pytest.mark.parametrize(
    "issue", ["frame", "station", "side", "generated", "sample", "shift"]
)
def test_stale_survey_cannot_be_relabelled(tmp_path, issue):
    source, frame = fit(tmp_path, "north", 10, 16)
    full, _ = fit(tmp_path, offset=13 if issue == "shift" else 0)
    gutter = trace(frame, True)
    p = gutter["properties"]
    if issue == "station":
        p["samples"][2][0] += 0.01
    if issue == "frame":
        p["frame"] = "another-road"
    if issue == "side":
        p["side"] = "right"
    if issue == "sample":
        p["samples"][1][2] += 1
    save(source, [gutter])
    if issue == "generated":
        survey.write_json(source / "scenery.geojson", {"features": []})
    with pytest.raises(ValueError):
        link_scenery.generate(full, [source])
    assert not (full / "scenery.geojson").exists()

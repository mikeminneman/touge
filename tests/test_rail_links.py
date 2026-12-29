"""Measured cable links keep original source endpoints and never synthesize posts."""

import json
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

from touge import link_scenery, project, rail_links, scenery, survey, width


def setup(root, case=""):
    folder = root / "data" / "processed" / "route"
    source = folder.parent / "ridge"
    source.mkdir(parents=True)
    folder.mkdir()
    (root / "routes").mkdir()
    arc = np.arange(0, 10.1, 0.2)
    xy = np.c_[43000 + arc, np.full_like(arc, -85000)]
    frame = width.frame_id({"xy": xy})
    for target in (folder, source):
        np.savez(
            target / "road.npz",
            s=arc,
            arc=arc,
            xy=xy,
            edges=np.full_like(xy, 3.5),
            z=np.full_like(arc, 900.0),
            bank=np.zeros_like(arc),
            crown=np.zeros_like(arc),
            flags=arc > 4,
        )
    pts = []
    for x in np.arange(4.1, 6, 0.2):
        for h, d, cls in [(0.637, 0, 1), (0, 0, 2), (-0.05, 0.4, 2)]:
            if case == "gap" and cls == 1 and x > 4.5:
                continue
            pts.append([43000 + x, -85004.5 - d, 900 + h, cls])
    p = np.array(pts)
    np.savez(
        source / "cloud.npz",
        p=p[:, :3],
        cls=p[:, 3].astype("u1"),
        intensity=np.ones(len(p)),
    )
    records = []
    for uid, s in [("first", [1.25, 4.0]), ("last", [6.0, 8.75])]:
        ll = np.column_stack(
            survey.INV.transform(43000 + np.array(s), [-85004.5, -85004.5])
        )
        records.append(
            scenery.candidate(
                uid,
                "guardrail",
                sh.LineString(np.c_[ll, [900, 900]]),
                scenery.LIDAR,
                0.6,
                scenery.LIDAR_CREDIT,
                side="right",
                source_project="ridge",
                source_frame=frame,
                frame=frame,
                preview=True,
                method="raised_return_trace",
                asset="roadside/guardrail",
                height_m=0.7,
                start_m=s[0],
                end_m=s[-1],
                stations_m=s,
                margin_m=[1, 1],
                outward=[[0, -1], [0, -1]],
            )
        )
    path = root / "routes" / "route.rail_links.toml"
    link = f"""
[[link]]
source_project = "ridge"
source_frame = "{frame}"
side = "right"
anchor_ids = ["first","last"]
stations_m = [4.0,6.0]
upper_hits = 10
photo_review = "Pale, uncertain line"
"""
    if case == "duplicate":
        link += link
    if case == "wrong_frame":
        link = link.replace(frame, "stale")
    if case == "reversed":
        link = link.replace('"first","last"', '"last","first"')
    if case == "count":
        link = link.replace("hits = 10", "hits = 11")
    if case == "anchor":
        records.pop()
    if case == "material":
        records[-1]["properties"]["asset"] = "roadside/w_beam"
    if case == "withheld":
        records[-1]["properties"]["preview"] = False
    if case == "edited":
        records[-1]["properties"]["override"] = True
    path.write_text(f'frame = "{frame}"\n' + link, encoding="utf8")
    return folder, records, path


def test_link_rechecks_source_and_yields_normal_scenery_with_manual_edits(tmp_path):
    folder, records, path = setup(tmp_path)
    target = link_scenery._load(folder)
    before = json.dumps(records)
    (f,) = rail_links.detect(path, folder, target, records, [], {})
    assert json.dumps(records) == before
    p = f["properties"]
    assert p["anchor_ids"] == ["first", "last"] and p["method"] == "measured_rail_link"
    assert p["echo_rows"] == 10 and p["max_spacing_m"] == 0.2 and p["preview"]
    assert p["flagged_width_rows"] > 0 and p["review_warnings"]
    assert f["geometry"]["coordinates"] == (
        records[0]["geometry"]["coordinates"][-1],
        records[1]["geometry"]["coordinates"][0],
    )
    (edited,) = rail_links.detect(
        path, folder, target, records, [], {"first": {"skip": True}}
    )
    assert not edited["properties"]["preview"] and edited["properties"][
        "conflicts"
    ] == ["edited_anchor"]
    assert f["id"] == edited["id"]
    edits = link_scenery._overrides(folder)
    survey.write_json(edits, {f["id"]: {"preview": False, "note": "defer"}})
    output = scenery.write_collection(folder, edits, records + [f], [])
    assert (
        not output["features"][-1]["properties"]["preview"]
        and not output["unmatched_overrides"]
    )
    assert path.name in project.input_hashes(path.with_name("route.geojson"), {})


@pytest.mark.parametrize(
    "case",
    [
        "duplicate",
        "wrong_frame",
        "reversed",
        "count",
        "anchor",
        "material",
        "withheld",
        "edited",
        "gap",
        "competing",
    ],
)
def test_link_requires_current_supported_unique_and_authorized_anchors(tmp_path, case):
    folder, records, path = setup(tmp_path, case)
    reserved = [{**records[0], "id": "hidden"}] if case == "competing" else []
    with pytest.raises(ValueError):
        rail_links.detect(
            path, folder, link_scenery._load(folder), records, reserved, {}
        )


def test_wide_chord_never_extrapolates_across_an_extra_post(tmp_path):
    folder, records, path = setup(tmp_path)
    # Both IDs and station limits are still present but the second terminal
    # has moved beyond one post spacing. Refuse before reading the survey.
    ll = records[1]["geometry"]["coordinates"]
    far = (*survey.INV.transform(43007.1, -85004.5), 900.0)
    records[1]["geometry"]["coordinates"] = (far, ll[-1])
    with pytest.raises(ValueError, match="one supported post span"):
        rail_links.detect(path, folder, link_scenery._load(folder), records, [], {})


@pytest.fixture
def adapters(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "integrations")
    )
    import rail_occlusion
    import roadside

    return roadside, rail_occlusion


def emitted(rs, parts):
    ends = []
    for i, part in enumerate(parts):
        if part[0] != "cable":
            continue
        tpl, inst = rs._strip(f"sample_{i}", *part)
        ends.append(
            np.asarray(tpl["acr_strip"]["line"])[[0, -1]]
            + inst["transform"]["position"]
        )
    return np.stack(ends)


@pytest.mark.parametrize(
    "issue", ["", "skip", "intrusion", "moved", "material", "stale", "edit"]
)
def test_connections_match_all_emitted_endpoints_without_extra_posts(
    tmp_path, adapters, issue
):
    rs, audit = adapters
    folder, records, path = setup(tmp_path)
    target = link_scenery._load(folder)
    (link,) = rail_links.detect(path, folder, target, records, [], {})
    origin = {"crs": "EPSG:6676", "easting": 43000.0374217, "northing": -85000.9238412}
    pavement = sh.box(-1, -5, 12, 2.0)
    forbid = pavement.buffer(0.08)
    anchors = {}
    ends = {}
    features = {f["id"]: f for f in records + [link]}
    for f in records:
        x = rs._world(f, origin)
        rec, parts = rs._placement(f, x, x, x[:, 1], pavement, forbid, anchors)
        assert rec["status"] == "placed" and rec["posts"] == 2
        ends[f["id"]] = emitted(rs, parts)
    x = rs._world(link, origin)
    ground = np.full(41, 900.0)
    moved = x.copy()
    if issue == "skip":
        del ends["first"]
    if issue == "intrusion":
        ground[19] = 900.22
    if issue == "moved":
        moved[:, 2] += 0.03
    if issue == "material":
        link["properties"]["asset"] = "roadside/w_beam"
    if issue == "stale":
        ends["first"][1, -1, 1] += 0.05
    if issue == "edit":
        link["properties"]["override"] = True
    result, parts = rs._placement(
        link, x, moved, x[:, 1], pavement, forbid, anchors, ends, ground
    )
    if issue:
        assert not parts and result["status"] != "placed"
        return
    assert len(parts) == 4 and result["posts"] == 0
    (seg,) = result["segments"]
    assert seg["shared_posts"] == 2 and seg["offset_max_m"] == 0
    high = emitted(rs, parts)
    left, right = ends["first"], ends["last"]
    np.testing.assert_allclose(high[:, 0], left[:, -1], atol=1e-9, rtol=0)
    np.testing.assert_allclose(high[:, -1], right[:, 0], atol=1e-9, rtol=0)
    rails = [
        ("first", 0, {}, left, None),
        ("last", 0, {}, right, None),
        (link["id"], 0, seg, high, None),
    ]
    (checked,) = audit._link_checks(rails, features, [])
    assert checked["max_gap_m"] < 1e-7
    with pytest.raises(ValueError, match="duplicate"):
        audit._link_checks(rails, features, [(link["id"], None, None)])
    high[2, 0, 1] += 0.003
    with pytest.raises(ValueError, match="Discontinuous"):
        audit._link_checks(rails, features, [])

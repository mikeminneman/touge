import json
import sqlite3
from contextlib import closing

import numpy as np
import pytest
import shapely as sh

from touge.scenery import (
    candidate,
    canopy_candidates,
    canopy_grid,
    dimensions,
    generate,
    osm_category,
    procedural,
    resolve,
)
from touge.survey import INV, write_json


def test_canopy_ground_correction_and_roof_exclusion():
    # A crown on sloping terrain, plus an isolated 25 m outlier.
    xy = np.indices((25, 25)).reshape(2, -1).T + 0.5
    ground = np.column_stack([xy, 800 + xy[:, 1] * 0.2])
    d = np.linalg.norm(xy - 12.5, axis=1)
    high = ground[d <= 5].copy()
    high[:, 2] += 15 - d[d <= 5]
    points = np.vstack([ground, np.repeat(high, 4, axis=0), [2.5, 2.5, 825.5]])
    cls = np.where(np.arange(len(points)) < len(ground), 2, 1)
    grid = canopy_grid(points, cls)
    objects = list(canopy_candidates(grid, sh.Polygon()))
    peaks = [f for f in objects if f["properties"]["category"] == "tree"]
    assert len(peaks) == 1
    p = peaks[0]["properties"]
    assert p["height_m"] == pytest.approx(14, abs=0.5)
    assert p["ground_z_m"] == pytest.approx(802.5, abs=0.2)
    assert 0 < p["confidence"] < 1
    assert not any(
        f["properties"]["category"] == "tree"
        for f in canopy_candidates(grid, sh.box(8, 8, 16, 16))
    )
    assert canopy_grid(points, np.ones_like(cls)) is None
    assert canopy_grid(points, np.full_like(cls, 2)) is None


def test_overrides_and_video_survive_rebuild(tmp_path):
    path = tmp_path / "corrections.json"
    uid = "osm/node/19"
    record = {
        "type": "Feature",
        "id": "node/19",
        "geometry": {"type": "Point", "coordinates": [138.98, 35.23]},
        "properties": {
            "tags": {"barrier": "gate"},
            "clipped": False,
            "source_url": "test",
        },
    }
    write_json(tmp_path / "osm.geojson", {"features": [record]})
    geom = {"type": "Point", "coordinates": [138.981, 35.231]}
    write_json(
        path,
        {
            uid: {"geometry": geom, "heading_deg": 30, "asset": "gate/bamboo"},
            "old": {"skip": True},
        },
    )
    generate(tmp_path, path)
    snapshot = (tmp_path / "scenery.geojson").read_bytes()
    db_path = tmp_path / "scenery.sqlite"
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute(
            "INSERT INTO video_frames(sequence_id,frame_ms) VALUES ('reference',172)"
        )
    result = generate(tmp_path, path)
    assert snapshot == (tmp_path / "scenery.geojson").read_bytes()
    assert result["unmatched_overrides"] == ["old"]
    f = result["features"][0]
    assert list(f["geometry"]["coordinates"]) == geom["coordinates"]
    assert f["properties"]["override"] and f["properties"]["asset"] == "gate/bamboo"
    with closing(sqlite3.connect(db_path)) as db:
        assert db.execute("SELECT frame_ms FROM video_frames").fetchone() == (172,)
        raw = db.execute("SELECT geometry_wgs84 FROM detections").fetchone()[0]
        assert json.loads(raw) == record["geometry"]
        assert db.execute("SELECT COUNT(*) FROM overrides").fetchone() == (2,)
    write_json(path, {uid: {"skip": True}})
    assert generate(tmp_path, path)["features"] == []


def test_marking_preserves_line(tmp_path):
    line = sh.LineString([(138.98, 35.23), (138.9801, 35.231)])
    marking = candidate("paint-a", "road_marking", line, "photo", 0.77, "test credit")
    write_json(tmp_path / "markings.geojson", {"features": [marking]})
    found = generate(tmp_path, tmp_path / "edits.json")["features"][0]
    assert found["geometry"] == marking["geometry"]
    assert found["properties"]["asset"] == "road/paint"
    with pytest.raises(ValueError):
        resolve(marking, {"confidence": 1})
    with pytest.raises(ValueError):
        resolve(marking, {"heading_deg": 360})


def test_geometry_and_category():
    assert osm_category({"barrier": "guard_rail"}) == "guardrail"
    assert osm_category({"power": "pole"}) == "utility_pole"
    assert osm_category({"barrier": "retaining_wall"}) == "retaining_wall"
    assert osm_category({"waterway": "ditch"}) == "drainage"
    assert osm_category({"natural": "cliff"}) == "rock_face"
    assert osm_category({"building": "no"}) is None
    dims = dimensions(sh.box(5, 10, 8, 19))
    assert dims == {"width_m": 3, "depth_m": 9, "heading_deg": 0}


def test_proposals_avoid_mapped_road_and_cloud():
    def geographic(geometry):
        return sh.geometry.mapping(
            sh.transform(geometry, INV.transform, interleaved=False)
        )

    vegetation = [
        {
            "geometry": geographic(sh.box(43000, -82400, 43100, -82300)),
            "properties": {
                "naturalness": "植林地",
                "source_year": "2004",
                "legend": "植林",
            },
        }
    ]
    road = [
        {
            "geometry": geographic(sh.LineString([(43050, -82400), (43050, -82300)])),
            "properties": {"tags": {"highway": "secondary"}},
        }
    ]
    proposals = list(procedural(vegetation, road, sh.Polygon()))
    assert len(proposals) > 0
    assert proposals == list(procedural(vegetation, road, sh.Polygon()))
    assert not list(procedural(vegetation, road, sh.box(42999, -82401, 43101, -82299)))
    assert not list(procedural(vegetation, [], sh.Polygon()))

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from pyproj import Geod
from shapely.geometry import shape


def test_hakone_track_consistency():
    base = Path(__file__).resolve().parents[1] / "routes"
    geo = json.loads((base / "hakone.geojson").read_bytes())
    track = ET.parse(base / "hakone.gpx")
    points = [
        [float(p.get("lon")), float(p.get("lat"))] for p in track.findall(".//{*}trkpt")
    ]
    assert points == geo["geometry"]["coordinates"]
    assert shape(geo["geometry"]).is_simple
    assert len(points) > 300
    p = geo["properties"]
    assert "OpenStreetMap" in p["source"] and "odbl" in p["license"]
    assert [m["node"] for m in p["landmarks"]] == [390300165, 392681416, 3805273008]
    geod = Geod(ellps="WGS84")
    for m in p["landmarks"]:
        assert m["distance_m"] == pytest.approx(
            geod.line_length(*zip(*points[: m["index"] + 1])), abs=0.01
        )
    assert 9900 < p["length_m"] < 10200

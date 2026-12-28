"""Offline fixtures for source assembly and compressed mobile surveys."""

import io
import zipfile
from pathlib import Path

import laspy
import numpy as np
import pytest
import shapely as sh


@pytest.fixture(autouse=True)
def scripts_path(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))


def test_directed_ways_share_real_node():
    from osm_route import assemble

    def way(index, ids):
        return {
            "type": "way",
            "id": index,
            "tags": {"highway": "secondary"},
            "nodes": ids,
            "geometry": [{"lat": 35, "lon": 138 + i / 1000} for i in ids],
        }

    data = {
        "elements": [way(10, [2, 1]), way(11, [2, 3])],
        "osm3s": {"timestamp_osm_base": "fixture"},
    }
    spec = {"ways": [-10, 11], "landmarks": [{"node": 1}, {"node": 3}]}
    assert len(assemble(spec, data)["geometry"]["coordinates"]) == 3
    data["elements"][1]["nodes"][0] = 88
    with pytest.raises(ValueError, match="Disconnected"):
        assemble(spec, data)
    data["elements"][0]["tags"]["oneway"] = "yes"
    with pytest.raises(ValueError, match="Wrong direction"):
        assemble(spec, data)


def test_woodland_relation_preserves_holes():
    from fetch_features import geometry

    def ring(lo, hi):
        return {
            "type": "way",
            "geometry": [
                {"lon": x, "lat": y} for x, y in sh.box(lo, lo, hi, hi).exterior.coords
            ],
        }

    forest = geometry(
        {
            "type": "relation",
            "tags": {"type": "multipolygon", "natural": "wood"},
            "members": [ring(0, 10), ring(3, 7)],
        }
    )
    assert forest.area == 84
    assert not forest.contains(sh.Point(5, 5))


def test_las_chunks_and_crc(tmp_path, monkeypatch):
    import extract_mms

    las = laspy.LasData(laspy.LasHeader(point_format=3, version="1.2"))
    las.X = np.arange(2500, dtype=np.int32)
    las.classification = np.arange(2500, dtype=np.uint16) % 4 + 2
    buf = io.BytesIO()
    las.write(buf)
    archive = tmp_path / "test.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as out:
        out.writestr("test.las", buf.getvalue())
    monkeypatch.setattr(extract_mms, "CHUNK", 1003)
    pairs = list(extract_mms.records(archive, archive.stat().st_size, False))
    assert len(pairs) > 1
    assert np.array_equal(np.concatenate([batch["X"] for h, batch in pairs]), las.X)
    # Change the central directory CRC, leaving the payload intact.
    blob = bytearray(archive.read_bytes())
    blob[blob.rindex(b"PK\x01\x02") + 16] ^= 1
    archive.write_bytes(blob)
    with pytest.raises(ValueError, match="validation failed"):
        list(extract_mms.records(archive, archive.stat().st_size, False))


def test_occupied_cells_and_ground_counts(tmp_path):
    from extract_mms import occupancy

    path = tmp_path / "points.npz"
    np.savez(
        path, p=np.array([[0, 1, 5], [0.1, 1.3, 8], [1, 5, 6]]), cls=np.array([2, 4, 3])
    )
    counts = occupancy(path, sh.LineString([(0, 0), (10, 0)]))
    assert counts["4"]["returns"] == 2
    assert counts["4"]["class_2"] == 1
    assert counts["4"]["occupied_cells"] == 1
    assert counts["8"]["occupied_cells"] == 2

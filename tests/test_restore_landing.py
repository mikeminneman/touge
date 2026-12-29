"""The landing operation changes only reviewed, unprotected display cavities."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest

from touge import acr, aprons, project

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from integrations import restore_landing as landing
finally:
    sys.path.pop(0)


def sample():
    x, y = np.meshgrid(np.arange(7), np.arange(7))
    v = np.c_[x.ravel(), (100 + x / 16 + y / 8).ravel(), -y.ravel()].astype("<f4")
    f = []
    for r in range(6):
        for c in range(6):
            p = 7 * r + c
            f.extend([[p, p + 1, p + 8], [p, p + 8, p + 7]])
    f = np.asarray(f, dtype=np.uint32)
    # Two faces originally cover a missing physical vertex. One neighboring
    # anchor was incorrectly elevated by simplification.
    points = np.vstack([v, [[2.5, 100.46875, -2.5]]]).astype("<f4")
    faces = np.vstack([f, [[24, 23, 49], [23, 16, 49]]]).astype(np.uint32)
    faces[28:30] = [[16, 17, 49], [17, 24, 49]]
    v[16, 1] += 0.03125
    changed = np.flatnonzero(np.any(f == 16, axis=1))
    final = np.r_[changed, len(f), len(f) + 1]
    site = {
        "anchors": [
            [2, 2, 100.40625],
            [3, 2, 100.4375],
            [3, 3, 100.5625],
            [2, 3, 100.5],
        ],
        "restore": [0],
        "insert": [[2.5, 2.5, 100.46875]],
        "old_faces": [[0, 1, 2], [0, 2, 3]],
        "new_faces": [[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]],
        "max_slope_deg": 10,
        "max_dihedral_deg": 1,
        "before_sha256": landing._audit(v, f, changed)[2]["fan_sha256"],
        "after_sha256": landing._audit(points, faces, final)[2]["fan_sha256"],
    }
    return v, f, np.array([0, 71]), (points, faces), [0, 0], site


def test_registered_repair_is_local_and_order_independent():
    v, f, protected, source, origin, site = sample()
    original = (v.copy(), f.copy())
    points, faces, stats = landing._apply(v, f, protected, source, origin, site)
    acr._check_faces(points, faces)
    assert stats["added_triangles"] == 2
    assert stats["restored"] == 1
    assert stats["before"]["area_m2"] == stats["after"]["area_m2"]
    for a, b in zip((points, faces), source, strict=True):
        np.testing.assert_array_equal(a, b)
    np.testing.assert_array_equal(v, original[0])
    np.testing.assert_array_equal(f, original[1])
    np.testing.assert_array_equal(points[faces[protected]], v[f[protected]])
    _, _, again = landing._apply(
        v[::-1], 48 - f[::-1], 71 - protected, source, origin, site
    )
    assert again == stats


def test_interpolation_only_at_registered_horizontal_positions():
    v, _f, _, _, _, _ = sample()
    base = v[[0, 1, 8, 7]]
    got = landing._original(
        base,
        np.array([[0, 1, 2], [0, 2, 3]]),
        base[[2]],
        np.array([[0.5, -0.5], [0.4, -0.8]]),
    )
    np.testing.assert_allclose(got, [100.09375, 100.125])
    with pytest.raises(ValueError, match="Missing original"):
        landing._original(
            base, np.array([[0, 1, 2]]), base[[2]], np.array([[0.5, -1.5]])
        )


@pytest.mark.parametrize(
    "case,message",
    [
        ("winding", "Folded"),
        ("missing", "Open landing seam"),
        ("duplicate", "Non-manifold"),
        ("stale", "Stale landing"),
        ("slope", "slope"),
        ("peak", "peak"),
        ("drift", "displaced"),
        ("unsupported", "displaced"),
        ("protected", "protected"),
        ("neighbor", "protected"),
        ("digest", "Unregistered landing result"),
    ],
)
def test_fail_closed(case, message):
    v, f, protected, source, origin, site = sample()
    if case == "winding":
        site["new_faces"][0].reverse()
    elif case == "missing":
        f = np.delete(f, 17, axis=0)
    elif case == "duplicate":
        site["new_faces"][0] = site["new_faces"][1]
    elif case == "stale":
        v[9, 1] += 0.0001
    elif case == "slope":
        site["max_slope_deg"] = 4
    elif case == "peak":
        source[0][16, 1] += 1
    elif case == "drift":
        v[16, 2] += 0.001
    elif case == "unsupported":
        site["insert"][0][2] += 0.03
    elif case == "protected":
        protected = np.array([28])
    elif case == "neighbor":
        protected = np.array([14])
    elif case == "digest":
        site["after_sha256"] = "0" * 64
    with pytest.raises(ValueError, match=message):
        landing._apply(v, f, protected, source, origin, site)


def test_public_entry_binds_frame_and_original_channel(tmp_path, monkeypatch):
    v, f, protected, source, origin, site = sample()
    cfg = {
        "stage": "sample",
        "area": "bank",
        "frame": "locked",
        "station_m": 55.0,
        "credit": "synthetic",
        "site": [dict(site, name="small")],
        "crs": "EPSG:6676",
        "origin_en": origin,
    }
    stage = {
        "id": "sample",
        "coordinates": {
            "origin": {"crs": "EPSG:6676", "easting": 0, "northing": 0},
            "axes": "x east, y up, z south (metres)",
            "frame": "Projected offsets, absolute survey elevation",
        },
    }
    (tmp_path / "stage.json").write_text(json.dumps(stage))
    raw = tmp_path / "collision.glb"
    raw.write_bytes(b"original")
    cfg["collision_sha256"] = project.sha(raw)
    route = tmp_path / "routes"
    route.mkdir()
    (route / "sample.landing.toml").write_bytes(b"fixture\r\n")
    monkeypatch.setattr(landing.apron, "ROOT", tmp_path)
    monkeypatch.setattr(landing.apron, "glb", lambda path: ())
    monkeypatch.setattr(landing.terrain_ir, "_arrays", lambda *args: source)
    monkeypatch.setattr(landing.aprons, "read", lambda path: cfg)

    def run(sites=("small",)):
        return landing.repair(tmp_path, v, f, protected, sites)

    _, _, receipt = run()
    assert json.loads(json.dumps(receipt))["added_vertices"] == 1
    assert not receipt["collision"] and not run(())[2]["enabled"]
    assert raw.read_bytes() == b"original"
    with pytest.raises(ValueError, match="Unknown"):
        run(("small", "large"))
    cfg["origin_en"] = [1, 0]
    with pytest.raises(ValueError, match="frame"):
        run()
    cfg["origin_en"] = origin
    raw.write_bytes(b"different")
    with pytest.raises(ValueError, match="Stale landing collision"):
        run()


def test_skyline_review_is_registered_but_not_a_default():
    cfg = aprons.read(ROOT / "routes" / "skyline.landing.toml")
    branch = aprons.read(ROOT / "routes" / "skyline.branch.toml")
    for key in ("area", "station_m", "frame", "stage"):
        assert cfg[key] == branch[key]
    assert [s["name"] for s in cfg["site"]] == ["spur", "continuation"]
    assert [len(s["insert"]) for s in cfg["site"]] == [3, 2]
    assert "CC BY 4.0" in cfg["credit"]
    assert "Guide © OpenStreetMap" in cfg["credit"]
    for site in cfg["site"]:
        assert len(site["new_faces"]) == len(site["old_faces"]) + 2 * len(
            site["insert"]
        )

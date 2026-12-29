import hashlib
from copy import deepcopy

import numpy as np
import pytest
import shapely as sh

from scripts import divider_trial as study


def run(a, b):
    rows = []
    for s in np.arange(a, b + 0.01, 0.5):
        rows.append(
            {
                "s": s,
                "lo": -0.5,
                "hi": 0.5,
                "v": 0,
                "right_xy": [s, -0.26],
                "left_xy": [s, 0.26],
                "center_xy": [s, 0],
                "spread_m": 0.03,
                "rise_m": 0.14,
                "strips": [140, 141],
                "n_ground": 21,
            }
        )
    return {"start": a, "end": b, "count": len(rows), "anchors": rows}


def sample():
    return {
        "schema": "touge.departure.v1",
        "epsg": 6676,
        "trial": True,
        "width_m": 0.52,
        "step_m": 0.5,
        "protected_gaps": [[2, 3]],
        "count": 6,
        "runs": [run(1, 2), run(3, 4)],
    }


def test_two_independent_footprints():
    d = study.footprint(sample(), np.array([1, 0, 0]))
    assert d.area == pytest.approx(1.04)
    assert d.bounds == (0, -0.26, 3, 0.26)
    assert not d.intersects(sh.box(1.01, -0.5, 1.99, 0.5))


@pytest.mark.parametrize(
    "change",
    [
        {"n_ground": 3},
        {"spread_m": 0.2},
        {"rise_m": 0.01},
        {"strips": [141, 141]},
        {"v": 0.3},
        {"left_xy": [1, 0]},
        {"center_xy": [1, 0.1]},
        {"right_xy": [1, np.nan]},
        {"s": 2},
    ],
)
def test_refuse_bad_anchor(change):
    d = sample()
    d["runs"][0]["anchors"][0].update(change)
    with pytest.raises(ValueError):
        study.footprint(d, np.zeros(3))


@pytest.mark.parametrize(
    "change",
    [
        {"protected_gaps": []},
        {"count": 10},
        {"epsg": 4326},
        {"step_m": 1},
        {"trial": False},
    ],
)
def test_refuse_mismatched_header(change):
    with pytest.raises(ValueError):
        study.footprint({**sample(), **change}, np.zeros(3))


def test_clip_each_plane_and_leave_prior_paving():
    poly = sh.box(0.2, 0.2, 1.5, 0.8)
    xyz = np.array([[0, 0, 2], [1, 0, 3], [0, 1, 2], [1, 1, 3.3]], float)
    fs = np.array([[0, 1, 2], [1, 3, 2]])
    original = deepcopy(xyz)
    apron = [sh.box(1, 0, 3, 1)]
    road = [sh.box(0, 1.5, 3, 4)]
    flat, m = study.drape(xyz, fs, poly, apron, road)
    assert np.array_equal(xyz, original)
    assert m["displayed_m2"] == pytest.approx(0.48)
    assert m["apron_preserved_m2"] == pytest.approx(0.30)
    assert m["min_clearance_m"] == pytest.approx(0.7)
    assert m["surface_faces"] == 2
    assert flat.dtype == np.float32 and flat.shape == (m["triangles"] * 3, 8)
    x, y, z = flat[:, :3].T
    assert np.allclose(z, 2 + x + 0.3 * np.maximum(0, x + y - 1))
    assert np.all(flat[:, 5] > 0) and np.max(x) <= 1


@pytest.mark.parametrize("fault", ["short", "deck", "overlap", "double", "outside"])
def test_require_full_single_layer_support(fault):
    xyz = np.array([[0, 0, 2], [1, 0, 2], [0, 1, 2], [1, 1, 2]], float)
    fs = np.array([[0, 1, 2], [1, 3, 2]])
    poly = sh.box(0.2, 0.2, 1.5, 0.8)
    road = [sh.box(0, 1, 2, 3) if fault == "deck" else sh.box(0, 3, 2, 4)]
    a = {"short": 1.1, "overlap": 0.9}.get(fault, 1)
    if fault == "double":
        fs = np.repeat(fs, 2, axis=0)
    if fault == "outside":
        poly = sh.box(3, 0, 4, 1)
    with pytest.raises(ValueError):
        study.drape(xyz, fs, poly, [sh.box(a, 0, 2, 1)], road)


def test_proxy_requires_bidirectional_match_in_isolation():
    p = np.array(
        [
            [0.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [1.0, 1.0, 0.0],
            [1.0, 0.0, 0.0],
            [3.0, 3.0, 3.0],
        ]
    )
    f = np.array([[0, 1, 2], [0, 2, 3]])
    assert study.find_proxy(p, f, p[:4] + 1e-5, 2) == [0, 1]
    with pytest.raises(ValueError, match="shared"):
        study.find_proxy(p, np.vstack([f, [3, 2, 4]]), p[:4], 2)
    with pytest.raises(ValueError, match="corner"):
        study.find_proxy(p, f, p, 2)
    with pytest.raises(ValueError):
        study.find_proxy(p, f, p[:4] + 0.01, 2)


def test_file_integrity_and_range(tmp_path):
    path = tmp_path / "mask.bin"
    blob = np.zeros((3, 8), dtype="<f4").tobytes() + np.arange(3, dtype="<u4").tobytes()
    path.write_bytes(blob)
    item = {
        "name": "mask",
        "file": "mask.bin",
        "sha256": hashlib.sha256(blob).hexdigest(),
        "vertices": 3,
        "indices": 3,
    }
    assert study.read(tmp_path, item)[1].tolist() == [[0, 1, 2]]
    for mismatch in [{"vertices": 1}, {"file": "../mask.bin"}, {"indices": 4}]:
        with pytest.raises(ValueError):
            study.read(tmp_path, {**item, **mismatch})
    path.write_bytes(blob[:-1] + b"x")
    with pytest.raises(ValueError, match="changed"):
        study.read(tmp_path, item)


def test_signed_input_must_replay_the_survey_in_full(monkeypatch):
    d = sample()
    d["flagged_stations"] = [1.5]
    monkeypatch.setattr(study.review_median, "review", lambda *args: d)
    raw = (study.json.dumps(d, indent=2) + "\n").encode()
    assert study.reviewed_anchors(raw)["flagged_stations"] == [1.5]
    for changed in (
        raw.replace(b"1.5", b"1.6"),
        raw.replace(b"strips", b"extra"),
        raw.rstrip(),
    ):
        with pytest.raises(ValueError, match="Stale"):
            study.reviewed_anchors(changed)

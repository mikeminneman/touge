"""Portable route-edge screen with synthetic geometry and a tiny local LP archive."""

import io
import json
import sys
import zipfile
from pathlib import Path

import laspy
import numpy as np
import pytest
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from scripts import edge_review as edge
finally:
    sys.path.pop(0)


def samples():
    station = np.arange(6) * 0.2 + 125.0
    rim = np.array(
        [
            [[44200.0 + i * 0.2, -88653.0, 100.0], [44200.0 + i * 0.2, -88647.0, 100.0]]
            for i in range(6)
        ]
    )
    return station, rim


def patch(yz):
    v = np.array([[x, y - 88650, z] for y, z in yz for x in (44199, 44202)], float)
    f = np.vstack(
        [np.array([[0, 1, 2], [2, 1, 3]]) + 2 * i for i in range(len(yz) - 1)]
    )
    return v, f


def fake_stage(folder, data):
    station, rim = samples()
    mesh = patch([(-4, 98), (-3, 100), (3, 100), (4, 98)])
    return (
        {"stage": "example"},
        station,
        rim,
        (mesh[0], mesh[1][[0, 1, 4, 5]]),
        (mesh[0], mesh[1][2:4]),
    )


def test_projected_guide_registers_the_entire_rim():
    station, rim = samples()
    model = {
        "s": np.array([125.0, 125.2, 126.0]),
        "arc": np.array([0.0, 0.5, 1.0]),
        "xy": np.array([[44200.0, -88650.0], [44200.5, -88650.0], [44201.0, -88650.0]]),
        "width": np.full(3, 6.0),
        "z": np.full(3, 100.0),
        "bank": np.zeros(3),
        "crown": np.zeros(3),
    }
    s, error = edge._register(rim, model)
    assert error < 1e-9
    assert np.allclose(s, [125.0, 125.08, 125.16, 125.36, 125.68, 126.0])
    with pytest.raises(ValueError, match="stations"):
        edge._register(rim, {**model, "s": station[[0, 2, 1]]})
    for bad in [rim[:, ::-1], rim + [0.01, 0, 0], rim + [0, 0, 0.01]]:
        with pytest.raises(ValueError, match="rims"):
            edge._register(bad, model)


def test_screen_short_runs_thresholds_and_omitted_gaps():
    levels = np.zeros((35, 2, 3))
    levels[[1, 2, 3, 4, 12, 21, 22, 23, 24], 1] = [-0.21, -0.21, -0.41]
    levels[6:11, 0] = [-0.02, -0.36, -0.41]
    levels[12:18, 0] = [-0.20, -0.35, -0.60]
    levels[19:27, 0] = [-0.31, -0.40, -0.40]
    levels[27:, 0] = [-0.01, -0.20, -0.42]
    runs = edge._runs(levels)
    assert [(k, ids.tolist()) for k, ids in runs] == [
        (1, [1, 2, 3, 4, 12]),
        (0, [6, 7, 8, 9, 10]),
    ]


def test_wrong_side_offset_and_nearest_unflagged_are_rejected():
    _, rim = samples()
    left = np.tile([0.0, 1.0], (len(rim), 1))
    tree = cKDTree(rim[:, :, :2].reshape(-1, 2))
    ground = np.array(
        [
            [44200.0 + i * 0.2, -88653.0 - off, 100.0, k]
            for k, (i, off) in enumerate(
                [(2, 0.15), (2, 0.33), (1, -0.12), (5, 0.1), (4, 0.1), (-6, 0.2)]
            )
        ]
    )
    hits, rows, site = edge._pairs(rim, left, tree, [(0, np.arange(5))], ground)
    assert hits[:, 3].tolist() == [0, 4]
    assert rows.tolist() == [2, 4]
    assert site.tolist() == [0, 0]


def test_incomplete_footprint_cannot_stand_in_for_valid_contact():
    ground = np.array([[44200.2, -88653.01, 100.0, 22.0]])
    with pytest.raises(ValueError, match="footprint"):
        edge._compare(ground, np.array([[0.0, 1.0]]), [patch([(-4, 98), (-3, 100)])])


def test_measured_collision_pairing_and_signed_tyre_statistic(tmp_path, monkeypatch):
    monkeypatch.setattr(edge, "_control", fake_stage)
    header = laspy.LasHeader(point_format=3, version="1.2")
    las = laspy.LasData(header)
    # Two independent strip IDs, a duplicate hit, one non-ground and one distant hit.
    las.x = np.array([44200.2] * 4 + [44250.0])
    las.y = np.full(5, -88653.15)
    las.z = np.array([99.98, 99.98, 99.98, 104.0, 100.0])
    las.classification = np.array([2, 2, 2, 1, 2])
    las.point_source_id = np.array([22, 22, 23, 23, 24])
    src = tmp_path / "raw/2019/LP/Ground/08/MF/91/08MF9150.zip"
    src.parent.mkdir(parents=True)
    buf = io.BytesIO()
    las.write(buf, do_compress=False)
    with zipfile.ZipFile(src, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("08MF9150.las", buf.getvalue())
    report = edge.review(tmp_path, tmp_path)
    assert len(report["lp_sha256"]["08MF9150"]) == 64
    right, left = report["sites"]
    assert right["side"] == "right" and right["severity"] == "review"
    assert (right["observations"], right["rows"], right["covered_rows"]) == (2, 6, 1)
    assert right["surface_median_m"] == pytest.approx(0.28)
    assert right["p90_m"] == pytest.approx(0.075)
    assert right["median_m"] == pytest.approx(0.075)
    assert left["severity"] == "no_data" and left["observations"] == 0
    assert left["missing_sheets"] == []
    assert left["surface_median_m"] is None and left["p90_m"] is None


def test_absent_sheet_is_explicit_and_output_does_not_clobber(tmp_path, monkeypatch):
    monkeypatch.setattr(edge, "_control", fake_stage)
    out = tmp_path / "local review.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "edge_review",
            str(tmp_path / "ir"),
            "--data",
            str(tmp_path),
            "--output",
            str(out),
        ],
    )
    edge.main()
    result = json.loads(out.read_bytes())
    assert result["lp_sha256"] == {"08MF9150": None}
    for site in result["sites"]:
        assert (
            site["severity"] == "no_data"
            and site["observations"] == site["covered_rows"] == 0
        )
        assert all(
            site[k] is None
            for k in ("median_m", "p90_m", "surface_median_m", "surface_p90_m")
        )
        assert site["missing_sheets"] == ["08MF9150"]
    with pytest.raises(ValueError, match="new report"):
        edge.main()
    for folder in ("raw", "processed", "ir"):
        sys.argv[-1] = str(tmp_path / folder / "bad.json")
        with pytest.raises(ValueError, match="outside"):
            edge.main()


def test_missing_probe_blocks_an_incomplete_screen(tmp_path, monkeypatch):
    def broken(folder, data):
        meta, station, rim, (v, f), deck = fake_stage(folder, data)
        return meta, station, rim, (v, f[:2]), deck

    monkeypatch.setattr(edge, "_control", broken)
    with pytest.raises(ValueError, match="Missing terrain"):
        edge.review(tmp_path, tmp_path)


def test_priority_and_signed_quantiles():
    idx = np.arange(20)

    def site(n, missing):
        return edge._site(
            (0, idx),
            idx * 0.2,
            idx[:n],
            np.linspace(-0.3, 0.2, n),
            np.full(n, 0.25),
            missing,
        )

    measured = site(20, [])
    assert measured["severity"] == "high"
    assert measured["median_m"] == pytest.approx(-0.05)
    assert measured["p90_m"] == pytest.approx(0.15)
    assert site(19, [])["severity"] == "review"
    assert site(20, ["08MF9150"])["severity"] == "review"


def test_two_different_heights_are_not_one_surface():
    a, f = patch([(-4, 98), (-3, 100)])
    surface = edge.Contact(np.vstack([a[f], a[f] + [0, 0, 0.03]]))
    with pytest.raises(ValueError, match="Ambiguous"):
        edge._height(surface, np.array([[44200.0, -88653.02]]))

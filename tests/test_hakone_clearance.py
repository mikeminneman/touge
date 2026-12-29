"""Synthetic tests for the offline Hakone through-corridor audit."""

import sys
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

from touge import project, road, survey

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from scripts import hakone_clearance as audit
    from scripts import hakone_cross_sections as hx
finally:
    sys.path.pop(0)


@pytest.fixture
def frame():
    s = np.arange(0.0, 1000.0, 0.5)
    z = np.zeros_like(s)
    return hx.Frame(
        {
            "s": s,
            "xy": np.c_[s, z],
            "edges": np.c_[z + 3, z + 3],
            "z": z,
            "bank": z,
            "crown": z,
        }
    )


def band(left, right, z=0.0):
    v = np.array(
        [[750, left, z], [870, left, z], [870, right, z], [750, right, z]], float
    )
    return v, np.array([[0, 1, 2], [0, 2, 3]])


def sample():
    return {
        "station_m": 780.0,
        "survey": {"centre_m": -5.5, "inner_m": -5.0, "rise_m": 0.16},
        "strips": {"1": -5.5, "2": -5.48},
        "holds": [],
    }


def survey_strip():
    off = np.arange(-10.0, -0.5, 0.02)
    residual = 0.006 * off + 0.18 * (abs(off + 5.5) < 0.5)
    return off, residual


def test_crest_over_sloped_ground():
    off, z = survey_strip()
    result = hx.crest(off, z)
    assert result["centre_m"] == pytest.approx(-5.5, abs=0.055)
    assert result["width_m"] == pytest.approx(1.0, abs=0.055)
    assert result["rise_m"] == pytest.approx(0.18, abs=0.012)
    assert min(result["support"]) >= 20


@pytest.mark.parametrize("mode", ["one_sided", "low", "missing", "spike"])
def test_no_crest_from_weak_proxies(mode):
    off, z = survey_strip()
    if mode == "one_sided":
        z[off <= -6] += 0.18
    if mode == "low":
        z *= 0.15
    if mode == "missing":
        keep = abs(off + 5.5) > 1.0
        off, z = off[keep], z[keep]
    if mode == "spike":
        z = np.where(abs(off + 5.5) < 0.05, 0.21, 0.0)
    assert hx.crest(off, z) is None


def test_strips_hold_without_filling_or_inferring():
    y, z = survey_strip()
    points = np.zeros((len(y), 6))
    points[:, 5] = 142
    first, second = hx.sections([770.0, 781.0], points, np.full_like(y, 770.0), y, z)
    assert first["survey"] and len(first["strips"]) == 1
    assert first["holds"] == ["fewer than two strip profiles"]
    assert second["survey"] is None and second["holds"]


def test_replay_uses_original_guide_and_both_extents(frame):
    line = sh.LineString([[0.0, 0.0], [1000.0, 0.0]])
    lane = {
        "start": 530,
        "end": 920,
        "source": "synthetic",
        "anchors": [[530, 0, 3, 3], [750, 0, 3, 3], [920, 0, 3, 3]],
    }
    frame.fit["xy"] = road.smooth(survey.stations(line, frame.s), 5)
    frame.fit["edges"] = road.smooth(frame.fit["edges"], 5)
    check = frame.check_anchors(line, lane)
    assert check["max_right_width_change_m"] < 1e-6
    frame.fit["edges"][1570, 1] += 0.001
    with pytest.raises(ValueError, match="lane anchors"):
        frame.check_anchors(line, lane)


def test_body_sweep_exposes_corner_departure():
    points = np.array([[776.0, 0], [777.0, 0], [778.0, 0]])
    assert audit.body_check(points, sh.box(760, -3, 800, 3)) == pytest.approx(2.0)
    with pytest.raises(ValueError, match="vehicle body"):
        audit.body_check(points, sh.box(760, -3, 780, 3))


def test_deck_and_crest_remain_distinct(frame):
    row = sample()
    terrain = [band(-3, 3), band(-9, -3)]
    paths = {"spline": sh.LineString([[750.0, 0], [870.0, 0]])}
    audit.compare_sections(
        frame, [row], np.zeros(2), terrain, band(-4.25, -3.75, 0.19), terrain, paths
    )
    assert row["offset_m"] == pytest.approx(1.5)
    assert row["visual"]["height_m"] == pytest.approx(0.19)
    assert row["visual"]["collision_bits"] == 2
    assert row["survey"]["collision_rise_m"] == 0.0
    assert row["axis_clearance_m"] == 5.0
    assert row["survey_clearance_m"] == 2.0
    assert row["hypothetical_52cm_clearance_m"] == pytest.approx(2.24)
    assert audit.summarize([row])["paired"] == 1


def test_kerb_over_deck_is_rejected(frame):
    with pytest.raises(ValueError, match="Kerb inside"):
        audit.compare_sections(
            frame,
            [sample()],
            np.zeros(2),
            [band(-3, 3)],
            band(-3.4, -2.9, 0.18),
            [],
            {},
        )


def test_elevated_returns_flagged_but_not_classified(frame):
    p = np.array(
        [
            [765.0, -1.2, 0.65, 1, 500, 141],
            [766.0, -1.4, 0.5, 1, 600, 142],
            [767.0, -1.2, 0.03, 2, 300, 142],
            [765.0, -6, 0.8, 1, 550, 141],
        ]
    )
    q, y = frame.project(p)
    paths = {
        "spline": sh.LineString([[750.0, 0], [860.0, 0]]),
        "chords": sh.LineString([[750.0, 0], [860.0, 0]]),
    }
    report = audit.elevated(
        p, q, y, p[:, 2], sh.box(750, -3, 870, 3), paths, [band(-3, 3)], np.zeros(2)
    )
    assert report["samples"] == report["over_tsd"] == 2
    assert report["classes"] == [1] and report["strip_counts"] == {"141": 1, "142": 1}
    assert report["min_axis_m"]["spline"] == pytest.approx(1.2)
    assert "unknown" in report["warning"]


def test_comparison_rejects_collision_and_evidence_drift():
    row = {**sample(), "deck_right_m": -3.0, "deck_left_m": 3.0, "offset_m": 1.2}
    ref = {
        "archive": 37,
        "registration": {"collision_sha256": "one"},
        "sections": [row, {**row, "station_m": 780.5}],
    }
    change = deepcopy(ref)
    change["sections"][0]["survey"]["display_bits"] = 8
    change["sections"][0]["offset_m"] = 0.03
    del change["sections"][1]["offset_m"]
    result = audit.compare_reference(ref, change)
    assert result["lost_m"] == [780.5] and result["common"] == 1
    assert result["after_abs_offset_m"]["max"] == 0.03
    change["registration"]["collision_sha256"] = "two"
    with pytest.raises(ValueError, match="collision"):
        audit.compare_reference(ref, change)
    change = deepcopy(ref)
    change["sections"][0]["survey"]["centre_m"] += 0.1
    with pytest.raises(ValueError, match="coverage"):
        audit.compare_reference(ref, change)


def test_geometry_inventory_fails_closed(tmp_path):
    v, f = band(-4.0, -3.5)
    archive = np.zeros((4, 8), dtype="<f4")
    archive[:, :3] = v
    path = tmp_path / "kerb.bin"
    path.write_bytes(archive.tobytes() + f.astype("<u4").tobytes())
    item = {
        "name": "kerb",
        "vertices": 4,
        "indices": 6,
        "sha256": project.sha(path),
        "file": path.name,
    }
    view = {"meshes": [item], "origin": [0, 0, 0]}
    rect = np.array([[752, -10], [876, 0]])
    p, t = audit._archive(tmp_path, view, rect, "kerb")
    assert np.array_equal(p, v) and np.array_equal(t, f)
    path.write_bytes(b"stale")
    with pytest.raises(ValueError, match="Stale viewer"):
        audit._archive(tmp_path, view, rect, "kerb")


def test_between_station_contact_rejected(frame):
    deck = sh.box(753, -3, 864, 3)
    assert audit.kerb_geometry(frame, band(-4, -3.5), deck)[
        "min_edge_m"
    ] == pytest.approx(0.5)
    # A protruding triangle reaches into the lane between the half-metre cuts.
    v = np.array([[775.05, -3.42, 0.10], [775.25, -2.98, 0.10], [775.45, -3.42, 0.10]])
    with pytest.raises(ValueError, match="kerb touches"):
        audit.kerb_geometry(frame, (v, np.array([[0, 1, 2]])), deck)


def test_hypothetical_lane_position_is_not_observed_contact():
    xy = np.array([[1.0, 0.0], [1.5, 0.0], [2.0, 0.0]])
    test = sh.Point(1.5, -1.25)
    assert not sh.covers(audit._bodies(xy), test).any()
    assert sh.covers(audit._bodies(xy, 0.40), test).all()


def test_edge_trace_keeps_weak_or_missing_return_support(frame, monkeypatch):
    def flat(paths, coords):
        return np.full((*coords.shape[:-1], 3), 120, dtype=np.uint8)

    monkeypatch.setattr(hx.survey, "orthophoto", flat)
    pts = np.zeros((1, 6))
    trace = hx.edge_trace(
        frame, [], pts, np.array([762.0]), np.zeros(1), np.zeros(1), band(-2.1, -1.96)
    )
    assert len(trace) == 80
    assert all(r["photo_contrast"] == 0 and r["laser_ratio"] is None for r in trace)


def test_crest_photometry_fails_on_missing_sheet(frame, monkeypatch):
    def holes(paths, coords):
        return np.zeros((*coords.shape[:-1], 3), dtype=np.uint8)

    monkeypatch.setattr(hx.survey, "orthophoto", holes)
    with pytest.raises(ValueError, match="Missing orthophoto"):
        hx.context(frame, [], [sample()])


def test_other_projected_strips_do_not_erase_a_hold(frame):
    row = sample()
    row["holds"].append("low relative rise")
    terrain = [band(-3, 3), band(-9, -3)]
    audit.compare_sections(
        frame,
        [row],
        np.zeros(2),
        terrain,
        band(-5.8, -5.2, 0.1),
        terrain,
        {"spline": sh.LineString([[750.0, 0], [870.0, 0]])},
    )
    assert row["holds"] == ["low relative rise"]
    assert audit.summarize([row])["pairs_without_local_holds"] == 0


def test_plot_outputs_only_an_explicit_local_chart(frame, monkeypatch, tmp_path):
    def synthetic(paths, coords):
        return np.full((*coords.shape[:-1], 3), 130, dtype=np.uint8)

    monkeypatch.setattr(hx.survey, "orthophoto", synthetic)
    q = np.array([772.5, 823.0])
    survey_data = audit.plot.collect(
        frame,
        [],
        q,
        np.array([-5.0, -6.0]),
        np.array([0.13, 0.12]),
        [band(-10, 10)],
        np.zeros(2),
        audit._probe,
        np.array([False, False]),
    )
    rows = []
    for x in q:
        rows.append(
            {
                "station_m": float(x),
                "deck_right_m": -3.0,
                "deck_left_m": 3.0,
                "survey": {"centre_m": -5.5},
                "visual": {"centre_m": -4.0, "width_m": 0.5, "top_m": 0.19},
                "offset_m": 1.5,
                "holds": [],
            }
        )
    model = {
        "archive": 1,
        "sections": rows,
        "summary": {"support": 2},
        "credit": "Synthetic data",
        "paths": {"spline": {"min_sample_body_margin_m": 0.5}},
        "interior_elevated": None,
    }
    target = tmp_path / "chart.png"
    audit.plot.render(target, model, survey_data)
    assert target.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert list(tmp_path.iterdir()) == [target]

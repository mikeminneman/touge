"""Synthetic source-ID separation and conservative manual-review gates."""

import json
import zipfile
from pathlib import Path

import laspy
import numpy as np
import pytest

from touge import project, scenery, survey, width


@pytest.fixture
def faces(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "integrations")
    )
    import rail_faces

    return rail_faces


def _points():
    rows = []
    for source, shift in ((14, 0.025), (145, -0.025)):
        for s in np.arange(0.25, 8, 0.5):
            for z in np.arange(0.1, 1.6, 0.1):
                rows.append((s, 0.35 * (z - 0.7) + shift, z, 2, source))
            rows.append((s, -0.32, -0.17, 2, source))
            rows.append((s, shift, 0.7, 1, source))
    return np.array(rows)


@pytest.fixture
def case(faces):
    return {
        "side": "left",
        "start_m": 120,
        "end_m": 128,
        "length_m": 8,
        "hidden_m": 1.3,
        "protected": False,
        "mobile_catalogue": {"08MF8089": {"2019": False}},
        "ortho": {"lit": 0.9, "bright": 0.02, "nearby_bright": 0.04},
        "evidence": faces._evidence(_points(), 8),
    }


def test_matched_faces_can_propose_deferral_only(faces, case):
    stats = case["evidence"]
    assert stats["aligned"] == stats["upper"] == 32
    assert all(s["fit"]["held_p90_m"] < 1e-6 for s in stats["sources"])
    proposal = faces._proposal(case)
    assert set(proposal) == {"preview", "note"} and proposal["preview"] is False
    assert "32/32" in proposal["note"]


def test_combining_source_ids_can_simulate_a_lower_bed(faces):
    points = _points()
    # A different acquisition has ground at the apparent beam position.
    extra = [[s, 0, 0, 2, 146] for s in np.arange(0.25, 8, 0.5)]
    evidence = faces._evidence(np.vstack([points, extra]), 8)
    for source in evidence["sources"][:2]:
        assert source["same_source_bed"] == 0
        assert source["any_source_bed"] == 16


def test_separate_support_same_source_blocks_suggestion(faces, case):
    extra = [[s, 0, 0, 2, f] for s in np.arange(0.25, 8, 0.5) for f in (14, 145)]
    case["evidence"] = faces._evidence(np.vstack([_points(), extra]), 8)
    assert "separate_support_possible" in faces._holds(case)
    assert faces._proposal(case) is None


def test_upper_points_cannot_train_the_face(faces, case):
    points = _points()
    points[points[:, 3] == 2, 2] = 0
    stats = faces._evidence(points, 8)
    assert stats["upper"] == 32 and stats["aligned"] == 0
    case["evidence"] = stats
    assert faces._proposal(case) is None


def test_single_source_and_off_face_returns_stay_unresolved(faces, case):
    p = _points()
    case["evidence"] = faces._evidence(p[p[:, -1] == 145], 8)
    assert "no_repeated_source_faces" in faces._holds(case)
    p[p[:, 3] == 1, 1] = 0.15
    case["evidence"] = faces._evidence(p, 8)
    assert "face_does_not_explain_echoes" in faces._holds(case)


def test_fit_rejects_isolated_cross_section_and_sparse_or_dense_input(faces):
    h = np.linspace(0.1, 1.5, 20)
    assert faces._fit(np.zeros(20), h, 0.3 * h) is None
    assert faces._fit(h[:6], h[:6], h[:6]) is None
    dense = np.ones(2001)
    assert faces._fit(dense, dense, dense) is None
    assert faces._fit(h, h, 0.8 * h) is None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("protected", True),
        ("hidden_m", 0),
        ("mobile_catalogue", {}),
        ("mobile_catalogue", {"08MF8089": {"2020": False}}),
        ("mobile_catalogue", {"08MF8089": {"2019": True}}),
        ("ortho", {"lit": 0.1, "bright": 0, "nearby_bright": 0}),
        ("ortho", {"lit": 1, "bright": 0.45, "nearby_bright": 0.45}),
        ("ortho", {"lit": 1, "bright": 0, "nearby_bright": 0.5}),
    ],
)
def test_manual_protection_and_ambiguous_imagery_veto_proposal(
    faces, case, field, value
):
    case[field] = value
    assert faces._proposal(case) is None


def test_sheet_boundary_filter_and_source_ids(faces, tmp_path):
    xy = np.array([[43599.8, -85450], [43600.1, -85450]])
    assert faces._sheets(xy) == ["08MF8048", "08MF8049"]
    cloud = laspy.create(point_format=3, file_version="1.2")
    cloud.x = np.array([43599.78, 43599.65, 43500])
    cloud.y = np.array([-85450.1, -85450.2, -85450])
    cloud.z = np.array([950.1, 951.25, 948])
    cloud.classification = [2, 1, 2]
    cloud.point_source_id = [14, 145, 15]
    las = tmp_path / "08MF8048.las"
    cloud.write(las)
    tile = las.with_suffix(".zip")
    with zipfile.ZipFile(tile, "w") as archive:
        archive.write(las, las.name)
    rows = faces._read_sheet(tile, xy)
    np.testing.assert_allclose(rows[:, 2:], [[950.1, 2, 14], [951.25, 1, 145]])
    np.testing.assert_allclose(
        rows[:, :2], [[43599.78, -85450.1], [43599.65, -85450.2]]
    )


def test_missing_ortho_and_index_are_not_negative_evidence(faces, tmp_path):
    frame = {"xy": np.array([[43400.0, -85400]]), "normal": np.array([[0.0, 1.0]])}
    assert faces._image(tmp_path, frame)["lit"] == 0
    key = "08MF8048"
    assert faces._mobile(tmp_path, [key]) == {key: {}}
    index = tmp_path / "index" / "2019_MMS_Ground_08_MF_80.json"
    survey.write_json(index, {key: {"key": "observed"}})
    assert faces._mobile(tmp_path, [key]) == {key: {"2019": True}}


def test_registration_rejects_shifted_linked_or_stale_rows(faces, tmp_path):
    xy = np.array([[43400.0, -85400.0], [43408.0, -85400.0]])
    np.savez(tmp_path / "road.npz", xy=xy, arc=[0.0, 8.0])
    frame = width.frame_id({"xy": xy})
    coords = np.c_[np.column_stack(survey.INV.transform(*xy.T)), [900.0, 900.0]]
    props = {
        "side": "left",
        "frame": frame,
        "stations_m": [0, 8],
        "start_m": 0,
        "end_m": 8,
        "asset": "roadside/guardrail",
        "category": "guardrail",
        "source": scenery.LIDAR,
        "method": "raised_return_trace",
    }
    feature = {
        "id": "r1",
        "properties": props,
        "geometry": {"coordinates": coords.tolist()},
    }
    path = tmp_path / "scenery.geojson"
    survey.write_json(path, {"features": [feature]})
    row = {
        **props,
        "id": "r1",
        "length_m": 8.0,
        "offset_max_m": 0,
        "plan_deviation_m": 0,
        "display": {"fully_clear_m": 0},
    }
    audit = {
        "source": scenery.LIDAR,
        "stage": tmp_path.name,
        "frame": frame,
        "scenery_sha256": project.sha(path),
        "segments": [row],
        "measured_links": [],
    }
    selected, excluded = faces._register(tmp_path, audit)
    assert not excluded and not selected[0][2]
    line = selected[0][1]
    q = faces._local(line, np.array([[43404.0, -85399.8, 900.5, 1, 5]]))
    np.testing.assert_allclose(q, [[4, 0.2, 0.5, 1, 5]], atol=1e-5)
    audit["measured_links"] = [{"anchor_ids": ["r1"]}]
    assert faces._register(tmp_path, audit)[0][0][2]
    row["offset_max_m"] = 0.3
    assert faces._register(tmp_path, audit) == ([], ["r1"])
    path.write_text(json.dumps({"features": []}))
    with pytest.raises(ValueError, match="Mismatched"):
        faces._register(tmp_path, audit)

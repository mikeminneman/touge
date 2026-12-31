"""Synthetic section tests. Never depend on the private preview cache."""

import io
import zipfile

import numpy as np
import pytest

from integrations import sector_b as plan
from integrations import sector_b_audit as audit
from integrations import sector_b_fit as fit
from integrations import sector_b_review as review
from integrations import sector_b_surface as land
from touge import ground_art as ga


def test_half_open_side_ownership_and_paired_notes():
    notes = review.observations()
    assert [(p["m"], p["side"]) for p in notes] == review.addresses()
    assert len(notes) == 92
    assert audit.address(
        np.array([2200, 2249.999, 2250, 4499.99]), np.array([0, 1, 0, 1])
    ).tolist() == [0, 1, 2, 91]
    for t, s in ((2199, 0), (4500, 1), (2400, 2), (np.nan, 1)):
        with pytest.raises(ValueError, match="Outside"):
            audit.address(np.array([t]), np.array([s]))
    with pytest.raises(ValueError):
        review.observations(review.NOTES.replace("2200|open", "2250|open", 1))


def test_capture_pair_rejects_camera_and_registration_drift(tmp_path, monkeypatch):
    monkeypatch.setattr(review, "SWEEP", tmp_path)
    views = []
    for name in ("v9", "lab"):
        f = tmp_path / name / "2500-L.jpg"
        f.parent.mkdir()
        f.write_bytes(b"synthetic")
        views.append(
            {
                "guide": 2700.0,
                "strata": 3,
                "plants": 5,
                "w": 982,
                "h": 552,
                "sha256": review.sha(f),
            }
        )
    row = {
        "m": 2500,
        "side": "L",
        "file": f.name,
        "views": views,
        "yaw": -31,
        "pitch": -7,
        "height": 1.4,
        "lateral": -1.45,
        "fov": 94,
    }
    review.verify_pair(row, 2500, "L")
    with pytest.raises(ValueError, match="Camera mismatch"):
        review.verify_pair({**row, "yaw": 31}, 2500, "L")
    with pytest.raises(ValueError, match="Camera address"):
        review.verify_pair(row, 2500, "R")
    views[1]["plants"] += 1
    with pytest.raises(ValueError, match="Different underlying"):
        review.verify_pair(row, 2500, "L")
    f.write_bytes(b"stale")
    with pytest.raises(ValueError, match="Stale capture"):
        review.verify_pair(row, 2500, "L")


def test_empty_site_respects_hidden_optional_hold_and_canopy():
    floor = np.zeros(6, np.int32)
    sites = {
        "signals": np.full(6, 15),
        "trial": [5, 5, 5, 4, 5, 5],
        "reason": floor,
        "main_flags": floor,
        "all_flags": np.array([0, 4, 1, 0, 8, 16]),
        "main_seen": np.ones(6, bool),
        "main_blade": floor > 0,
        "all_blade": np.array([0, 0, 1, 0, 0, 0], bool),
        "habitat": np.full(6, 2),
        "offset": np.full(6, 5),
    }
    sites["trial"] = np.asarray(sites["trial"])
    flags = audit.masks(sites)
    assert flags["understudy"].tolist() == [True, False, True, False, True, False]
    assert flags["paired_gap"].tolist() == [True, False, False, False, True, True]
    # Trial holds stay unavailable even on bare-looking ground.
    assert flags["view_hold"].tolist() == [False, False, False, True, False, False]


def test_low_and_middle_repeats_never_borrow_from_neighbours():
    z = np.array(
        [0.15, 0.27, 0.79, 0.2, 0.8, 0.9, 1.1, 3.9, 4.0, 0.3, 0.7, 1.0, 2.0, 5.0, 6.0]
    )
    cells = np.array([0] * 9 + [1] * 6)
    expected = np.array([[0.2, 0.9], [0.0, 0.0]])
    assert np.allclose(audit.repeats(cells, z, 2), expected)
    assert np.allclose(audit.repeats(cells[::-1], z[::-1], 2), expected)


def test_streaming_rebuild_uses_only_registered_owner_and_slope(tmp_path):
    file = tmp_path / "crop.npz"
    points = np.array(
        [
            [0.6, 0.5, 10.4],
            [1.1, 0.5, 12.0],
            [0.6, 0.5, 10.5],
            [0.3, 0.5, 12.8],
            [0.5, 0.5, 19.0],
        ]
    )
    np.savez_compressed(file, p=points, cls=np.array([1, 1, 2, 1, 1], "u1"))
    index = ga.Grid(np.array([0, 0]), np.array([[0]], int))
    ids = index.index(points[:2])
    obs = ga.empty_field(2)
    obs["owner"] = [1, 2]
    obs["height"] = 10
    obs["u"] = 1
    cell, height = audit.read_support(file, 1, obs, ids, index, batch=2)
    assert cell.tolist() == [0, 0] and np.allclose(height, [0.3, 3])
    with (
        zipfile.ZipFile(file) as z,
        z.open("cls.npy") as fp,
        pytest.raises(ValueError, match="Wrong LP layout"),
    ):
        audit.stream_header(fp, "f4", ())
    with pytest.raises(ValueError):
        audit.stream_header(io.BytesIO(b"invalid"), "f4", ())


def tile(delta=0.0, upper=12):
    # Triangles of opposite winding. Exact shared diagonal y=1-x.
    mesh = np.array(
        [[[0, 0, 10], [1, 0, 11], [0, 1, 12]], [[0, 1, 12], [1, 1, 13], [1, 0, 11]]],
        float,
    )
    mesh[1, :, 2] += delta
    return land.Terrain(mesh, np.array([1, upper]))


def test_packed_terrain_seams_on_one_lattice_and_negative_gap_controls():
    xy = np.array([[0.25, 0.125], [0.25, 0.75], [0.99, 0.99], [1.01, 0.1]])
    floor, g = tile().sample(xy)
    assert np.allclose(floor[:3], [10.5, 11.75, 12.97], atol=1e-11, rtol=0)
    assert np.allclose(g[:3], [1, 2])
    assert np.isnan(floor[3])
    assert np.isnan(tile(0.031).sample(xy)[0][1])
    assert np.isnan(tile(upper=5).sample(xy)[0][1:3]).all()
    with pytest.raises(ValueError, match="Invalid contact"):
        tile().sample(np.array([[np.nan, 2]]))


def test_driver_finite_chord_keeps_elevated_crossings_and_rejects_true_hits():
    lines = np.array([[[0, 0, 0], [10, 0, 10]]], float)
    xy = np.array([[5, 0.25], [5, 0.26], [5, 0], [11, 0], [-0.3, 0]])
    lo = np.array([5, 5, 2, 10, 0])
    flags = land.road_hits(lines, xy, np.full(5, 0.25), lo, lo + 0.1, margin=0)
    assert flags.tolist() == [True, False, False, False, False]
    with pytest.raises(ValueError, match="Invalid eye"):
        land.road_hits(np.zeros_like(lines), xy, np.full(5, 0.25), lo, lo + 0.1)


def test_bend_window_screens_inside_edge_even_above_an_actual_eye_ray():
    station = np.linspace(0, 60, 61)
    v = np.empty((len(station), 13, 2))
    v[:, :, 0] = station[:, None]
    v[:, :, 1] = abs(station[:, None] - 30) + np.arange(-6, 7) * 0.1
    xy = np.array([[30, 24], [30, 33], [30, -0.9]])
    hulls = land.road_windows(v, station, xy)
    hits = land.envelope_hits(hulls, xy, np.full(3, 0.2))
    assert hits.tolist() == [True, False, True]
    with pytest.raises(ValueError):
        land.envelope_hits(hulls, xy, np.full(3, 5))
    with pytest.raises(ValueError):
        land.road_windows(v, station[::-1], xy)


def test_root_clearance_uses_species_not_tilted_bbox_height():
    assert fit.stem_kind("touge_mat_leaf") == 0
    assert fit.stem_kind("acrmg_decor_highgrass_01") == 1
    assert fit.stem_kind("touge_hedge_bamboo") == 2
    assert fit.stem_kind("acrmg_decor_silverbirch11") == 3
    with pytest.raises(ValueError):
        fit.stem_kind("unknown")
    old = np.zeros((4, 6))
    old[:, 0] = [0.4, 0.6, 0.81, 1.15]
    old[:, 3] = [1.5, 1.0, 0.8, 7.0]
    old[:, 5] = [0, 1, 2, 3]
    d = fit.previous(np.array([[0, 0], [0.3, 0]]), old)
    assert fit.separation(d, np.ones(2, bool)).tolist() == [True, False]


def test_roundtrip_preserves_absolute_height_and_detects_floating_foot():
    rows = np.zeros(1, dtype=fit.banks.field.fit.ROW)
    rows["role"] = "Leaf"
    rows["width"] = rows["scale"] = 1
    rows["quat"] = [0, 0, 0, 1]
    rows["radius"] = 0.115
    rows["low"] = -0.025
    rows["high"] = 0.215
    rows["embed_min"] = rows["embed_max"] = 0.01
    data = {
        "xy": np.array([[3.0, 4.0]]),
        "observed": np.array([[0.4, 0]]),
        "floor": np.array([audit.Z]),
        "residual": np.array([0]),
    }
    kit = {"Leaf": np.array([[0.1, 0, -0.01], [-0.1, 0, 0.2]])}

    def flat(xy):
        return np.zeros(len(xy))

    line = plan.records(data, rows)[0]
    assert line[:2] == ["sector-b-300000_400000", "touge_mat_leaf"]
    assert abs(line[3] - audit.Z) < 1e-7 and line[4] == -4
    plan.inspect(data, rows, plan.as_json(line), flat, kit)
    with pytest.raises(ValueError, match="Mismatched pose"):
        plan.decode(plan.as_json([*line[:4], 4, *line[5:]]), data, rows)
    with pytest.raises(ValueError, match="Floating"):
        plan.inspect(data, rows, plan.as_json(line), lambda xy: flat(xy) - 0.02, kit)
    with pytest.raises(ValueError, match="Duplicate"):
        plan.records(data, np.repeat(rows, 2))


def test_output_must_be_fresh_and_pinned(tmp_path, monkeypatch):
    file = tmp_path / "plants.jsonl"
    file.write_bytes(b"unchanged")
    with pytest.raises(ValueError, match="fresh"):
        plan.generate(tmp_path)
    assert file.read_bytes() == b"unchanged"
    monkeypatch.setattr(audit, "PINS", {"plants.jsonl": "stale"})
    monkeypatch.setattr(audit, "ROOT", tmp_path)
    with pytest.raises(ValueError, match="Changed parent"):
        audit.registered()

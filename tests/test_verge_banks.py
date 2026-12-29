"""Protect surveyed bank placement when the displayed apron changes."""

import copy
import json
from pathlib import Path

import numpy as np
import pytest

from touge.project import sha


@pytest.fixture
def banks(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import verge_banks

    return verge_banks


def _write(file, data):
    file.write_text(json.dumps(data), encoding="utf8")


def _pair(folder):
    preview = folder / "index.json"
    base = {
        "project": "demo",
        "frame": "f",
        "axes": "ENU",
        "origin": [42000, -81000, 900],
        "length": 100,
    }
    index = {
        **base,
        "surface": "visual",
        "hashes": {"stage.json": "shared", "render/touge_apron.json": "new"},
        "meshes": [{"name": "touge_apron"}],
    }
    _write(preview, index)
    pair = {
        **base,
        "total": 200,
        "seed": 1,
        "hashes": {"stage.json": "shared", "index.json": sha(preview)},
        "windows_guide_m": [],
        "runs": [{"id": "right-bank"}],
        "targets": [[20000, -71000, 3776]],
        "sites": [[4, 7, 2, 0.4, 0.6, 0, 99, 30.5, 0]],
        "stats": {"counts": [1, 0, 0]},
    }
    for profile in ("lean", "mixed"):
        _write(folder / (profile + ".json"), {**pair, "profile": profile})
    return index, pair


def test_preview_hash_and_apron_required_even_with_same_stage(banks, tmp_path):
    index, pair = _pair(tmp_path)
    banks._registered_pair(tmp_path, tmp_path)
    del index["hashes"]["render/touge_apron.json"]
    _write(tmp_path / "index.json", index)
    with pytest.raises(ValueError, match="original nested pair"):
        banks._registered_pair(tmp_path, tmp_path)
    pair["hashes"]["index.json"] = sha(tmp_path / "index.json")
    for profile in ("lean", "mixed"):
        _write(tmp_path / (profile + ".json"), {**pair, "profile": profile})
    with pytest.raises(ValueError, match="registered apron faces"):
        banks._registered_pair(tmp_path, tmp_path)


def test_reject_mismatched_frames_roots_and_repeat_augmentation(banks, tmp_path):
    _, pair = _pair(tmp_path)
    for change in ({"bank_trial": {}}, {"frame": "old"}, {"targets": []}):
        _write(tmp_path / "mixed.json", {**pair, "profile": "mixed", **change})
        with pytest.raises(ValueError, match="original nested"):
            banks._registered_pair(tmp_path, tmp_path)
    pair["sites"][0][2] += 0.02
    _write(tmp_path / "mixed.json", {**pair, "profile": "mixed"})
    with pytest.raises(ValueError, match="subset"):
        banks._registered_pair(tmp_path, tmp_path)


def test_trimmed_partition_must_preserve_positions_and_topology(banks):
    vertices = np.array([[100, 100, 1], [0, 0, 4], [1, 0, 5], [0, 1, 6]], float)
    faces = np.array([[1, 3, 2]])
    packed = vertices[1:].astype("<f4")
    triangles = np.array([[0, 2, 1]])
    banks._same_mesh((packed, triangles), vertices, faces)
    with pytest.raises(ValueError, match="partition"):
        banks._same_mesh((packed, triangles[:, ::-1]), vertices, faces)
    with pytest.raises(ValueError, match="partition"):
        banks._same_mesh((packed + [0, 0, 0.01], triangles), vertices, faces)


def _display(banks, tmp_path, monkeypatch, painted=True):
    """A divided apron, with one triangle each of grass and gutter outside."""
    from integrations import approach_paint, gutter_builder

    index = {"hashes": {}, "meshes": []}
    files = ["touge_gutter.json", "touge_gutter.dds", gutter_builder.SURFACE]
    if painted:
        files.extend(["touge_approach_paint.json", approach_paint.SURFACE])
    (tmp_path / "render").mkdir()
    for file in files:
        path = tmp_path / "render" / file
        path.write_bytes(file.encode())
        index["hashes"]["render/" + file] = sha(path)
    vertices = np.array(
        [[x, 900, z] for z in (0, 20) for x in (0, 20, 40)], dtype="<f4"
    )
    faces = np.array([[0, 3, 4], [0, 4, 1], [1, 4, 5], [1, 5, 2]])
    xyz = banks.vc.stage_preview.local(vertices, 900)
    paving = np.array([0] if painted else [0, 1])
    gutter, white = np.array([2]), np.array([1])
    base = vertices, faces, paving, gutter
    layers = {"touge_apron": paving, "touge_gutter": gutter, "ground": [3]}
    if painted:
        index["approach_paint"] = {
            "sha256": index["hashes"]["render/touge_approach_paint.json"],
            "triangles": 1,
        }
        layers["touge_approach_paint"] = white
        monkeypatch.setattr(approach_paint, "read_surface", lambda _: (*base, white))
    else:
        monkeypatch.setattr(gutter_builder, "read_surface", lambda _: base)
    for layer, ids in layers.items():
        v, f = banks.vc.stage_preview.packed(xyz, faces[ids])
        file = tmp_path / (layer + ".bin")
        file.write_bytes(v.tobytes() + f.tobytes())
        index["meshes"].append(
            {
                "name": layer,
                "file": file.name,
                "vertices": len(v),
                "indices": f.size,
                "sha256": sha(file),
            }
        )
    terrain = banks.vc.verge_sites._mesh(tmp_path, index, "ground")
    return tmp_path, tmp_path, index, terrain, [0, 0, 900]


@pytest.mark.parametrize("painted", [False, True])
def test_protected_paving_includes_white_faces_and_setback(
    banks, tmp_path, monkeypatch, painted
):
    args = _display(banks, tmp_path, monkeypatch, painted)
    xyz, faces, ids = banks._partition(*args)
    assert xyz[1].tolist() == [20, 0, 0] and ids.tolist() == [0, 1]
    assert faces[ids].tolist() == [[0, 3, 4], [0, 4, 1]]
    # The first two roots are >5 m from asphalt when the second face is white.
    xy = np.array([[17, -2], [17, 5], [17, 5.001], [2, -17]])
    hits = banks._apron_hits(*args[:3], xy, np.ones(len(xy)))
    assert set(hits) == {0, 1, 3}


@pytest.mark.parametrize("fault", ["mesh", "receipt", "surface", "layer", "count"])
def test_bad_approach_partition_rejected(banks, tmp_path, monkeypatch, fault):
    args = _display(banks, tmp_path, monkeypatch)
    index = args[2]
    if fault == "mesh":
        # Rehash a plausible white stream that duplicates the asphalt face.
        layer = index["meshes"][-1]
        path = tmp_path / layer["file"]
        path.write_bytes((tmp_path / "touge_apron.bin").read_bytes())
        layer["sha256"] = sha(path)
    elif fault == "receipt":
        index["approach_paint"]["sha256"] = "stale"
    elif fault == "surface":
        (tmp_path / "render/touge_approach_surface.glb").write_bytes(b"stale")
    elif fault == "layer":
        index["meshes"].pop()
    else:
        index["approach_paint"]["triangles"] += 1
    with pytest.raises(ValueError, match="approach|partition"):
        banks._partition(*args)


def test_each_gate_requires_original_returns_in_plan_and_height(banks):
    rng = np.random.default_rng(61)
    points = rng.normal(size=(320, 3))
    old = np.vstack((points, points + [100, 300, 1]))
    centers = np.array([[0, 0], [100, 300]])
    banks._overlap(old, old[::-1], centers)
    with pytest.raises(ValueError, match="Insufficient"):
        banks._overlap(old, points, centers)
    new = old.copy()
    new[320:, 2] += 0.002
    with pytest.raises(ValueError, match="does not match"):
        banks._overlap(old, new, centers)


def test_upright_rough_returns_need_nearby_supported_ground(banks):
    xy = np.array([[0, 0]], float)
    axis = np.linspace(-0.5, 0.5, 6)
    coords = np.stack(np.meshgrid(axis, axis), axis=-1).reshape(-1, 2)
    ground = np.column_stack((coords, 0.1 * coords[:, 0]))
    growth = ground.copy()
    growth[:, 2] += np.linspace(0.3, 1.4, len(ground))

    def check(points=ground, high=growth, level=0.0):
        labels = np.repeat([2, 1], [len(points), len(high)])
        keep, _ = banks._observed(
            xy, np.array([level]), np.vstack((points, high)), labels
        )
        return bool(keep[0])

    assert check()
    assert not check(level=0.2)
    assert not check(high=ground + [0, 0, 1.4])
    assert not check(high=growth[:10])
    assert not check(points=ground[:4])
    assert not check(points=ground * [1, 0, 1])
    assert not check(points=ground + [12, 9, 0])


def test_group_budget_rejects_isolated_sites_and_honors_masks(banks):
    xy = np.array(
        [[x * 0.7, y * 0.7] for x in range(7) for y in range(6)] + [[100, 100]]
    )
    k = np.arange(len(xy)) % 2
    valid = np.ones(len(xy), bool)
    valid[1::4] = False
    r = np.full(len(xy), 0.48)
    a, g = banks._select_groups(xy, r, k, 51, valid, 120)
    assert (a, g) == banks._select_groups(xy, r, k, 51, valid, 120)
    assert a and len(a) == len(set(a)) and valid[a].all() and len(xy) - 1 not in a
    assert all(3 <= len(p) <= 8 for p in g)
    assert (6 + k[a] * 4).sum() <= 120
    assert banks._select_groups(xy, r, k, 51, valid, 10) == ([], [])


def test_augment_preserves_existing_sites_and_gap_metadata(banks, tmp_path):
    _, base = _pair(tmp_path)
    base["stats"].update(
        {
            "by_km": [1],
            "banks": [1, 0, 0],
            "left": [0, 0, 0],
            "right": [1, 0, 0],
            "gaps": {"right": [[4, 7]]},
            "evidence": {"low": 1},
            "proposed": 20,
            "mixed": 1,
            "sightline_exclusions": 0,
            "min_road_m": 4,
            "min_cable_m": 3,
            "min_buried_m": None,
        }
    )
    base["sources"] = []
    original = copy.deepcopy(base)
    extra = [[4, 9, 2, 0.6, 1.1, 1, 66, 15, 0]]
    fill = {
        "counts": [0, 1, 0],
        "left": [0, 0, 0],
        "right": [0, 1, 0],
        "proposed": 10,
        "evidence": {"low_lp": 1},
        "sightline_exclusions": 1,
        "min_road_m": 12,
        "min_cable_m": 35,
        "min_buried_m": None,
    }
    results = banks._augment(base, base, extra, {}, [], fill, np.array([30.0]))
    assert base == original
    for name in ("lean", "mixed"):
        d = results[name]
        assert d["sites"] == extra + base["sites"]
        assert d["stats"]["counts"] == [1, 1, 0]
        assert d["stats"]["gaps"] == original["stats"]["gaps"]
        assert d["stats"]["min_buried_m"] is None
    assert results["fill"]["sites"] == extra

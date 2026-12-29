"""Synthetic grade, gutter and courtyard checks independent of the game and survey."""

from pathlib import Path

import numpy as np
import pytest

from touge.project import sha


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import (
        gutter_builder,
        verge_banks,
        verge_corridor,
        visual_footprint,
    )

    return gutter_builder, verge_banks, verge_corridor, visual_footprint


def test_footprint_rotates_in_east_north_up_and_uses_individual_scales(modules):
    foot = modules[-1]
    sites = [[20, 4, 2, 1, 1, 2], [20, 4, 2, 1, 1, 2]]
    points, heights = foot.corners(sites, [1, 0.6], [0, np.pi / 2])
    assert heights == pytest.approx([1.605, 0.963])
    assert points[0, 0] == pytest.approx([20.7575, 3.1725])
    assert points[1, 0] == pytest.approx([20 + 0.8275 * 0.6, 4 + 0.7575 * 0.6])


@pytest.mark.parametrize(
    "slope,ok", [(0, True), (0.9, True), (1.2, False), (-1.2, False)]
)
def test_steep_corners_and_missing_soil_are_rejected(modules, slope, ok):
    foot = modules[-1]
    v = np.array([[-1, -1, 0], [-1, 1, 0], [1, -1, 0], [1, 1, 0]], float)
    v[:, 2] = slope * v[:, 0]
    f = np.array([[0, 2, 1], [2, 3, 1]])
    sites = [[0, 0, 0, 0.5, 0.4, 0], [0, 0.95, 0, 0.5, 0.4, 0]]
    assert foot.seated((v, f), sites, [1, 1], [0, 0], 0.02).tolist() == [ok, False]


def test_island_excludes_interior_and_radius_on_south_side_only(modules):
    corridor = modules[2]
    island = {
        "enabled": True,
        "footprint_xz": [[0, 8], [5, 8], [5, 11], [0, 11], [0, 8]],
    }
    stage = {
        "objects": {"templates": {}, "instances": []},
        "gates": [{"left": [100, 920, 0], "right": [120, 920, 0]}],
        "validation": {"island": island},
    }
    xy = np.array([[1, -10], [1, 10], [5.54, -9], [5.56, -9]])
    args = stage, np.zeros(3), xy, np.full(len(xy), 0.2)
    assert corridor._furniture(*args).tolist() == [False, True, False, True]
    island["footprint_xz"].pop()
    with pytest.raises(ValueError, match="island"):
        corridor._furniture(*args)


def test_gutter_and_vertical_shell_use_radius_aware_distances(
    modules, tmp_path, monkeypatch
):
    foot = modules[-1]
    points = np.array([[0, 0, 0], [0, 1, 0], [0, 1, 1], [1, 0, 0]], float)
    mesh = points, np.array([[0, 1, 2], [0, 1, 3]])
    xy = np.array([[0.25, 0.25], [-0.54, 0.2], [-0.56, 0.2]])
    (tmp_path / "render").mkdir()
    (tmp_path / "render/touge_gutter.json").touch()
    index = {"meshes": [{"name": "touge_gutter"}]}
    monkeypatch.setattr(foot.verge_sites, "_mesh", lambda *_: mesh)
    args = {"validation": {}}, tmp_path, tmp_path, index, xy, np.full(3, 0.2)
    keep, checks = foot.exclusion(*args)
    assert keep.tolist() == [False, False, True]
    assert checks["gutter"] == pytest.approx([-0.2, 0.34, 0.36])
    index["meshes"] = []
    with pytest.raises(ValueError, match="gutter"):
        foot.exclusion(*args)


def test_grove_inputs_cannot_be_substituted(modules, tmp_path, monkeypatch):
    foot = modules[-1]
    key = "render/touge_grove.glb"
    (tmp_path / "render").mkdir()
    (tmp_path / key).write_bytes(b"different")
    index = {"meshes": [{"name": "touge_grove"}], "hashes": {key: "old"}}
    meta = {"validation": {"grove": {"glb_sha256": "old"}}}
    monkeypatch.setattr(foot.verge_sites, "_mesh", lambda *_: (None, None))
    with pytest.raises(ValueError, match="Grove assets"):
        foot.exclusion(meta, tmp_path, tmp_path, index, np.zeros((1, 2)), np.zeros(1))


def test_display_must_match_disjoint_fully_registered_material_subsets(
    modules, tmp_path, monkeypatch
):
    gutter, banks, _, _ = modules
    (tmp_path / "render").mkdir()
    keys = [
        "render/touge_gutter.json",
        "render/touge_gutter.dds",
        "render/" + gutter.SURFACE,
    ]
    for key in keys:
        (tmp_path / key).write_bytes(key.encode())
    index = {
        "meshes": [{"name": "touge_gutter"}],
        "hashes": {k: sha(tmp_path / k) for k in keys},
    }
    xyz = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0], [2, 0, 0]], float)
    v = xyz[:, [0, 2, 1]] * [1, 1, -1]
    f = np.array([[0, 1, 2], [1, 3, 2], [1, 4, 3]])
    ids = np.array([2])
    monkeypatch.setattr(gutter, "read_surface", lambda _: (v, f, np.array([1]), ids))

    def mesh(name):
        used, mapped = np.unique(
            f[{"ground": 0, "touge_apron": 1, "touge_gutter": 2}[name]],
            return_inverse=True,
        )
        return xyz[used], mapped.reshape(1, 3)

    monkeypatch.setattr(banks.vc.verge_sites, "_mesh", lambda p, i, name: mesh(name))
    args = tmp_path, tmp_path, index, mesh("ground"), [0, 0, 0]
    assert banks._partition(*args)[2].tolist() == [1]
    ids[0] = 1
    with pytest.raises(ValueError, match="overlaps"):
        banks._partition(*args)
    ids[0] = 0
    with pytest.raises(ValueError, match="partition"):
        banks._partition(*args)
    ids[0] = 2
    (tmp_path / keys[2]).write_bytes(b"new")
    with pytest.raises(ValueError, match="Stale gutter"):
        banks._partition(*args)

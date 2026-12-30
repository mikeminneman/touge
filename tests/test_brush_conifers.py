"""Shape, winding and LOD checks for the two procedural conifers."""

from pathlib import Path

import numpy as np
import pytest
import trimesh


@pytest.fixture
def build(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations.brush_conifers import build

    return build


def _check_shells(xyz, colors, faces):
    assert xyz.shape == colors.shape and xyz.shape[1] == faces.shape[1] == 3
    assert np.isfinite(xyz).all() and np.all((0 <= colors) & (colors <= 1))
    assert np.issubdtype(faces.dtype, np.integer)
    np.testing.assert_array_equal(np.unique(faces), np.arange(len(xyz)))
    assert xyz[:, 2].min() == 0 and (xyz == 0).all(axis=1).any()
    mesh = trimesh.Trimesh(xyz, faces, process=False)
    assert mesh.is_watertight and mesh.is_winding_consistent
    assert mesh.area_faces.min() > 1e-6
    # Checking total volume alone would miss an inverted individual shoot.
    parts = trimesh.graph.connected_component_labels(
        mesh.face_adjacency, node_count=len(faces)
    )
    a, b, c = mesh.triangles.transpose(1, 0, 2)
    volumes = np.bincount(parts, np.einsum("ij,ij->i", a, np.cross(b, c)) / 6)
    assert (volumes > 0).all()


@pytest.mark.parametrize(
    ("species", "variant", "height"),
    [("sugi", 0, 16.8), ("sugi", 1, 14.7), ("hinoki", 0, 13.4), ("hinoki", 1, 15.3)],
)
def test_conifer_pivot_crown_and_branch_skeleton_survive_lod(
    build, species, variant, height
):
    fine = build(species, variant, 0)
    coarse = build(species, variant, 1)
    for lod, model in enumerate([fine, coarse]):
        _check_shells(*model)
        for before, again in zip(model, build(species, variant, lod), strict=True):
            np.testing.assert_array_equal(before, again)
        xyz = model[0]
        assert xyz[:, 2].max() == pytest.approx(height)
        # Keep the pointed sugi distinct from the broader hinoki upper tier.
        radius = np.linalg.norm(xyz[:, :2], axis=1)
        top = np.percentile(radius[xyz[:, 2] > 0.8 * height], 95) / np.percentile(
            radius, 95
        )
        assert (top < 0.56) if species == "sugi" else (top > 0.56)

    assert len(fine[2]) <= 5200 and len(coarse[2]) <= 720
    assert len(coarse[2]) < len(fine[2]) * 0.16
    near, far = fine[0], coarse[0]
    np.testing.assert_array_equal(near[near[:, 2].argmax()], far[far[:, 2].argmax()])
    # Attachments and primary tips match exactly even when the silhouette
    # packets change. An extra random draw at just one LOD breaks this.
    assert len(set(map(tuple, near)) & set(map(tuple, far))) >= 100


@pytest.mark.parametrize(
    "args", [("cedar", 0, 0), ("sugi", 2, 0), ("hinoki", 1, -1), ("sugi", 0, True)]
)
def test_unknown_conifer_shapes_fail_closed(build, args):
    with pytest.raises(ValueError, match="sugi or hinoki"):
        build(*args)

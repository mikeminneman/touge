from pathlib import Path

import numpy as np
import pytest
import trimesh


@pytest.fixture
def build(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations.brush_shrubs import build

    return build


@pytest.mark.parametrize("species", ["skimmia", "holly"])
@pytest.mark.parametrize("variant", [0, 1])
def test_evergreen_shape_colour_and_detail_transition(build, species, variant):
    levels = []
    for lod in (0, 1):
        xyz, rgb, faces = build(species, variant, lod)
        repeat = build(species, variant, lod)
        for original, again in zip((xyz, rgb, faces), repeat, strict=True):
            np.testing.assert_array_equal(original, again)
        assert xyz.shape == rgb.shape and xyz.shape[1] == faces.shape[1] == 3
        assert np.isfinite(xyz).all() and np.all((0 <= rgb) & (rgb <= 1))
        assert np.issubdtype(faces.dtype, np.integer)
        np.testing.assert_array_equal(np.unique(faces), np.arange(len(xyz)))
        assert -0.015 < xyz[:, 2].min() < 0
        assert 0.25 < xyz[:, 2].max() < 0.45
        assert (rgb[:, 1] > rgb[:, 0]).mean() > 0.85
        width = np.ptp(xyz[:, :2], axis=0).mean()
        if species == "skimmia":
            assert width > xyz[:, 2].max() * 1.5
        else:
            assert width < xyz[:, 2].max()

        # A stem is a solid tapered tube. Each leaf is one open surface.
        # Inspect original triangles without welding or repairing either.
        mesh = trimesh.Trimesh(xyz, faces, process=False)
        assert mesh.is_winding_consistent and mesh.area_faces.min() > 1e-9
        parts = mesh.split(only_watertight=False, repair=False)
        stems = [part for part in parts if part.is_watertight]
        leaves = [part for part in parts if not part.is_watertight]
        assert len(stems) >= 20 and all(stem.volume > 0 for stem in stems)
        assert len(leaves) >= (150 if species == "skimmia" else 300)
        assert all((leaf.face_normals[:, 2] > 0).all() for leaf in leaves)
        levels.append((mesh, leaves))

    (near, blades), (far, kites) = levels
    assert len(far.faces) < len(near.faces) * 0.25
    assert len(near.faces) < (4200 if species == "skimmia" else 7800)
    assert len(blades) == len(kites)
    np.testing.assert_allclose(far.bounds, near.bounds, atol=0.003)
    # Conserving area limits brightness changes as foliage switches detail.
    assert sum(leaf.area for leaf in kites) == pytest.approx(
        sum(leaf.area for leaf in blades), rel=0.12
    )


@pytest.mark.parametrize(
    "args",
    [("pine", 0, 1), ("holly", -1, 0), ("skimmia", 1, 2), ("holly", True, 0)],
)
def test_invalid_shrub_requests_fail(build, args):
    with pytest.raises(ValueError, match="Expected"):
        build(*args)

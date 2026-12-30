"""Registration, GLB readback and budget controls for original vegetation."""

import io
from pathlib import Path

import numpy as np
import pytest
import trimesh


@pytest.fixture
def plants(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import brush_assets

    return brush_assets


@pytest.mark.parametrize(
    "species", ["bamboo", "susuki", "skimmia", "holly", "sugi", "hinoki"]
)
def test_original_mesh_readback(plants, species):
    artist = plants.PLANTS[species][0]
    for form in (0, 1):
        counts = []
        for lod in (0, 1):
            pts, rgb, faces = artist.build(species, form, lod)
            data = plants.glb(species, pts, rgb, faces)
            counts.append(len(faces))
            scene = trimesh.load(io.BytesIO(data), file_type="glb", process=False)
            (mesh,) = scene.geometry.values()
            assert mesh.visual.material.name == species
            assert mesh.visual.material.doubleSided
            assert np.array_equal(mesh.faces, faces)
            assert np.allclose(mesh.vertices, pts[:, [0, 2, 1]] * [1, 1, -1], atol=1e-6)
            assert np.all(mesh.area_faces > 0)
            assert pts[:, 2].min() <= 0.001
        assert counts[0] > 2 * counts[1]


def test_registered_pose_envelope_and_negative_controls(plants):
    root = [10, 20, 30.0, 1.1, 1.3, 2, 12953, 11300.1]
    row = [10, 20, 29.98, 1.01, 1.25, 2, 12953, "bamboo", 0.15, -0.2]
    geometry = [plants.brush_grasses.build("bamboo", 0, k)[0] for k in (0, 1)]

    def select(rows):
        return plants.poses({"sites": [root]}, rows, geometry, 1)

    pose = select([row])[0]
    for points in geometry:
        fitted = plants.transform(points, pose)
        assert np.linalg.norm(fitted[:, :2] - root[:2], axis=1).max() < root[3]
        assert row[2] - 0.25 < fitted[:, 2].min() < root[2]
        assert fitted[:, 2].max() < root[2] + root[4]
    for col, wrong in [(2, 30.1), (5, 1), (6, 12952), (7, "wood"), (9, 0.4)]:
        bad = row.copy()
        bad[col] = wrong
        with pytest.raises(ValueError):
            select([bad])


def test_unchanged_historical_parent_gate(plants):
    from integrations import minami_control

    for stamp, n in plants.minami_plan.BRUSH_PARENTS.items():
        assert plants.minami_plan.parent_size(stamp) == n
        other = stamp[:-1] + ("0" if stamp[-1] != "0" else "1")
        assert plants.minami_plan.parent_size(other) == 1417
        assert plants.minami_plan.parent_size(None) == 1417
        group = {
            "count": 16,
            "lod0_triangles": minami_control.minami_native.TRIS,
            "trees": 16,
            "parent_sha256": stamp,
            "crowns_sha256": plants.visual_native.digest(list(range(16))),
        }
        data = {
            "minami": group,
            "build": {"minami_trees": 16, "infill": 24, "trees": 16, "ground_cover": n},
            "trees": list(range(16)),
        }
        cost = {"minami": {"group": group}}
        assert minami_control.archive(data, cost) == 16
        group["parent_sha256"] = other
        with pytest.raises(ValueError, match="Archived Minami"):
            minami_control.archive(data, cost)
        data["build"]["ground_cover"] = 1417
        assert minami_control.archive(data, cost) == 16


def test_corrupt_model_refused(plants):
    p, c, f = plants.brush_grasses.build("bamboo", 0, 1)
    f[3] = [1, 2, 1]
    with pytest.raises(ValueError, match="Collapsed"):
        plants.glb("bamboo", p, c, f)
    c[0] = np.nan
    with pytest.raises(ValueError, match="Invalid"):
        plants.glb("bamboo", p, c, f)

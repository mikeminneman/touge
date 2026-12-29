"""Synthetic two-sided strips and a pooled median, independent of private files."""

import numpy as np
import pytest

from integrations import stage_preview as pv
from integrations import toll_kerb as kerb
from scripts import exit_kerb_geometry as geom


@pytest.fixture
def panels():
    parts = {}
    for n, x in [(64, 100), (66, 102)]:
        p = np.array(
            [
                [0.0, 0.0, 0.0],
                [2.02, 0.04, 0.0],
                [2.02, 0.04, 1.18],
                [0.0, 0.0, 1.18],
                [0.0, 0.0, 0.0],
            ]
        )
        parts[n] = p + [x, 958.7 + 0.04 * (n == 66), 438]
        parts[n + 1] = parts[n][:2]
    return geom.positions(kerb.register(), parts)


@pytest.fixture
def preview(panels):
    # 625 independent quads, two windings, then a pooled 653-face median mesh.
    quad = np.array([[0, 0, 0], [1, 0, 0], [1, 0, -1], [0, 0, -1]], dtype=float)
    vertices = (quad + np.arange(625)[:, None, None] * [1.5, 0, 0]).reshape(-1, 3)
    uv = np.tile([[0.0, 0.0], [0.5, 0], [0.5, 1], [0, 1]], (625, 1))
    v, f, tex = pv.double_sided([(vertices, uv)])
    v, f = pv.packed(v, f, tex)
    rng = np.random.default_rng(64)
    v = np.vstack((v, rng.random((601, 8), dtype=np.float32)))
    median = 5000 + (np.arange(653 * 3, dtype="<u4") % 601)
    f = np.vstack((f.reshape(-1, 3), median.reshape(-1, 3)))
    target = [*range(200, 220), *range(1450, 1470)]
    old = (v[f[target], :3], v[f[target], 6:])
    protected = np.delete(f, target, axis=0)
    patch = geom.new_mesh(panels, 907.0)
    pins = {
        "protected": geom.digest(v[protected]),
        "candidate": geom.digest(patch[0][patch[1]]),
    }
    return v, f, old, patch, pins


def test_noncontiguous_preview_slots_and_unchanged_pooled_median(preview):
    v, f, _, patch, _ = preview
    before = v[f]
    (vertices, faces), receipt = kerb.replacement_preview(*preview)
    assert np.array_equal(before, v[f])
    assert (vertices.shape, faces.shape) == ((5765, 8), (3337, 3))
    assert vertices.dtype == "<f4" and faces.dtype == "<u4"
    indices = [*range(200, 220), *range(1450, 1470)]
    assert receipt["source_indices"] == indices
    assert np.array_equal(vertices[faces[:-224]], np.delete(before, indices, axis=0))
    assert np.array_equal(vertices[faces[-224:]], patch[0][patch[1]])


@pytest.mark.parametrize(
    "mode", ["missing_back", "protected_normal", "median_uv", "shift", "candidate"]
)
def test_reject_unregistered_preview_changes(preview, mode):
    v, f, _, patch, _ = preview
    if mode == "missing_back":
        f[1450] = f[1449]
    elif mode == "protected_normal":
        v[f[199, 1], 3] += 0.01
    elif mode == "median_uv":
        v[f[-1, 0], 6] += 0.02
    elif mode == "shift":
        f[[199, 200]] = f[[200, 199]]
    else:
        patch[0][0, 1] += 0.001
    with pytest.raises(ValueError):
        kerb.replacement_preview(*preview)


def test_native_ir_positions_uv_and_ue_winding(panels):
    v, f = geom.new_mesh(panels, 907.0)
    p, idx, n, uv = kerb.native_patch(panels, (v, f), 907.0)
    np.testing.assert_array_equal(idx, f)
    np.testing.assert_array_equal(uv, v[:, 6:])
    np.testing.assert_allclose(
        pv.local(p.astype(float), 907.0), v[:, :3], rtol=0, atol=0.00004
    )
    np.testing.assert_allclose(n[:, [0, 2, 1]] * [1, -1, 1], v[:, 3:6])
    assert kerb.check_winding((p, idx, n, uv)) < -0.98
    for panel in panels:
        geom.connectivity(panel, panel.pts.astype(np.float32).astype(float))
    # Native storage has separate vertices for the opposite winding of each panel.
    count = len(panels[0].pts)
    np.testing.assert_array_equal(p[:count], p[count : count * 2])
    np.testing.assert_array_equal(uv[:count], uv[count : count * 2])
    np.testing.assert_allclose(n[:count], -n[count : count * 2], atol=1e-6)


@pytest.mark.parametrize("mode", ["wrong_z", "uv", "flip", "normal", "missing_vertex"])
def test_reject_kerb_registration_and_native_convention_drift(panels, mode):
    v, f = geom.new_mesh(panels, 907.0)
    if mode == "uv":
        v[0, 6] += 0.001
    elif mode == "flip":
        f[0] = f[0, ::-1]
    elif mode == "normal":
        v[0, 3:6] *= -1
    elif mode == "missing_vertex":
        f[0, 0] = 244
    with pytest.raises(ValueError):
        kerb.native_patch(panels, (v, f), 907.001 if mode == "wrong_z" else 907.0)


def test_reject_new_profile_or_wrong_archive(tmp_path, monkeypatch):
    path = tmp_path / "kerb.toml"
    path.write_bytes(kerb.review.REGISTER.read_bytes().replace(b"\r\n", b"\n"))
    monkeypatch.setattr(kerb.review, "REGISTER", path)
    assert kerb.register()["ids"] == [64, 65, 66, 67]
    path.write_bytes(path.read_bytes().replace(b"45", b"44"))
    with pytest.raises(ValueError, match="register"):
        kerb.build(tmp_path)
    monkeypatch.undo()
    monkeypatch.setattr(kerb.route_signs, "ARCHIVE", tmp_path)
    (tmp_path / "index.json").write_text("{}")
    with pytest.raises(ValueError, match="archive"):
        kerb.build(tmp_path)

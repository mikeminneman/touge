"""Projection selects the nearer terrain and preserves interpolated survey coordinates."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from scripts import check_verge
finally:
    sys.path.pop(0)


def test_perspective_depth_and_uv():
    camera = {
        "frame_px": [100, 100],
        "eye_enh_m": [0, 0, 0],
        "orientation_deg": [0, 0, 0],
        "focal_px": 20,
    }
    # Three equal perspective weights at the centre. The second vertex is
    # twice as far forward, so its world weight must be half the others.
    v = np.zeros((3, 8))
    v[:, :3] = [[-1, 1, -1], [2, 2, -2], [0, 1, 2]]
    v[:, 6:] = [[0, 0], [1, 0], [0, 1]]
    tri = np.array([[0, 1, 2], [0, 0, 0]])
    coords = np.array([[50, 50], [0, 0]])
    buf = np.full((2, 10), np.inf)
    for factor in [3, 1, 2, -1]:
        points = v.copy()
        points[:, :3] *= factor
        check_verge.accumulate(buf, coords, camera, points, tri, factor)
    np.testing.assert_allclose(buf[0, :5], [1.2, 1, 0, 1.2, 0], atol=1e-9)
    np.testing.assert_allclose(buf[0, 8:], [0.2, 0.4])
    assert np.isinf(buf[1]).all()


def test_mesh_rejects_missing_or_changed_vertex_payload(tmp_path):
    spec = {"file": "a.bin", "vertices": 3, "indices": 3, "sha256": "0" * 64}
    for data in [bytes(108), bytes(96)]:
        (tmp_path / spec["file"]).write_bytes(data)
        with pytest.raises(ValueError, match="Mismatched"):
            check_verge.mesh(tmp_path, spec, 0)

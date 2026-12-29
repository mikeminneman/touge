import numpy as np
import pytest
import trimesh
from PIL import ImageFont

from integrations import branch_panel as panel


@pytest.fixture
def build(monkeypatch):
    # Exercise atlas dimensions and arrow position on machines without a JP font.
    monkeypatch.setattr(panel, "_font", lambda: ImageFont.load_default(size=96))
    return panel.parts()


def test_branch_arrow_reads_left_from_eastern_approach(build):
    image, quads = build
    xyz, uv = quads[0]
    assert image.mode == "RGB" and image.size == (1024, 1024)
    assert np.allclose(xyz.mean(0), [43589.952, -85216.120, 851.650])
    assert np.allclose(xyz[0], [43590.068, -85216.405, 852.103], atol=0.001, rtol=0)
    assert np.allclose(xyz[1], [43589.781, -85215.865, 852.103], atol=0.001, rtol=0)
    assert xyz[0, 2] > xyz[3, 2] and uv[0, 1] < uv[3, 1]
    assert uv[0, 0] < uv[1, 0] and xyz[0, 0] > xyz[1, 0]
    # Above the shaft the arrowhead is on the left. No secondary instruction.
    assert image.getpixel((24 + 155, 56 + 770))[0] > 200
    assert image.getpixel((24 + 348, 56 + 770))[0] < 50
    assert image.getpixel((24 + 528, 56 + 812))[0] < 50


def test_panel_and_support_are_closed_facing_outward(build):
    _, quads = build
    assert len(quads) == 20
    for xyz, uv in quads:
        assert xyz.shape == (4, 3) and uv.shape == (4, 2)
        assert np.isfinite(xyz).all() and np.all((0 < uv) & (uv < 1))
    for solid in (quads[:6], quads[6:]):
        xyz = np.stack([p for p, _ in solid])
        faces = xyz[:, [[0, 3, 2], [2, 1, 0]], :]
        v, ids = np.unique(faces.reshape(-1, 3), axis=0, return_inverse=True)
        mesh = trimesh.Trimesh(v, ids.reshape(-1, 3), process=False)
        assert mesh.is_volume
        assert mesh.euler_number == 2


def test_extend_foot_only_and_reject_floating_support(build):
    _, quads = build
    _, lower = panel.parts(base_z=849.40)
    assert all(np.array_equal(a[0], b[0]) for a, b in zip(quads[:6], lower[:6]))
    for (a, _), (b, _) in zip(quads[6:14], lower[6:14]):
        assert np.array_equal(a[:2], b[:2])
        assert np.allclose(a[2:, 2] - b[2:, 2], 0.30)
    for bad in (np.nan, 0.0, panel.GROUND, panel.GROUND + 1):
        with pytest.raises(ValueError, match="local ground"):
            panel.parts(bad)

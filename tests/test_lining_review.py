from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from integrations import lining_review as review
from touge.project import sha


def pose(angle=66):
    return {"theta_deg": angle, "cx": -233.37, "cz": 3885.12, "tx": 1.12, "tz": -582.22}


@pytest.mark.parametrize("angle", [0, 66, -180, -31])
def test_native_plan_plane_is_preserved_modulo_whole_tiles(angle):
    placement = pose(angle)
    m = np.array(review.planes(placement))
    s, c = np.sin(np.radians(angle)), np.cos(np.radians(angle))
    for e, n in ((12, 4.5), (0, 0), (-13, -10009.35)):
        dx = e - placement["cx"]
        dz = -n - placement["cz"]
        expected = (
            np.array(
                [c * dx + s * dz + placement["tx"], -s * dx + c * dz + placement["tz"]]
            )
            / 2
        )
        diff = [e, n, 1] @ m - expected
        np.testing.assert_allclose(diff, np.round(diff), atol=1e-9)
    np.testing.assert_allclose(m[:2] @ m[:2].T, np.eye(2) * 0.25, atol=1e-12)
    assert ((0 <= m[2]) & (m[2] < 1)).all()


def test_bad_placement():
    with pytest.raises(ValueError, match="placement"):
        review.planes({**pose(), "cx": np.nan})


def test_white_meshes_exclude_amber_bands_and_pin_the_tile(tmp_path: Path, monkeypatch):
    tile = tmp_path / review.white_finish.TILE
    tile.parent.mkdir()
    Image.new("RGB", (128, 128), (151, 154, 161)).save(tile)
    monkeypatch.setattr(review.white_finish, "TEXTURE", sha(tile))
    info = {"texture_sha256": sha(tile), "triangles": 61}

    def mesh(name, count):
        return {
            "name": name,
            "kind": "paint",
            "color": review.white_finish.TINT,
            "indices": 3 * count,
        }

    rows = [
        mesh("paint", 40),
        mesh("touge_flank", 23),
        mesh("touge_approach_paint", 21),
    ]
    result = review.export(tmp_path, tmp_path, pose(), info, rows)
    assert result["layers"] == ["paint", "touge_approach_paint"]
    assert sha(tmp_path / result["texture"]) == result["texture_sha256"]
    with pytest.raises(ValueError, match="Mismatched"):
        review.export(tmp_path, tmp_path, pose(), info, rows[:-1])
    tile.write_bytes(b"different")
    with pytest.raises(ValueError, match="Mismatched"):
        review.export(tmp_path, tmp_path, pose(), info, rows)

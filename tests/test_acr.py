"""A banked, ascending synthetic road. No game install or data downloads."""

import json

import numpy as np
import pytest

from touge.acr import export_stage, validate


def road():
    s = np.arange(541.0)
    line = np.column_stack((s, s * 0, 0.03 * s))
    width = np.linspace(6, 8, len(s))
    offset = width[:, None] * np.linspace(-0.5, 0.5, 7)
    v = line[:, None, :] + offset[:, :, None] * [0, 1, 0.04]
    ids = np.arange(offset.size).reshape(offset.shape)[:-1, :-1].ravel()
    faces = np.vstack([ids[:, None] + tri for tri in ([0, 7, 1], [1, 7, 8])])
    return v.reshape(-1, 3), faces, line, width


def test_banked_stage(tmp_path):
    path = export_stage(tmp_path, *road(), origin=(-76000, -82000, 905), attribution=[])
    ir = json.loads(path.read_text(encoding="utf-8"))
    assert ir["centreline"][0] == [0, 905, 0]
    assert np.allclose(ir["gates"][0]["right"], [0, 904.88, 3])
    assert np.allclose(ir["gates"][0]["left"], [0, 905.12, -3])
    assert ir["gates"][-1]["width"] == 8
    assert 30 < ir["coordinates"]["start_geo"]["lat"] < 40
    assert ir["collision"]["meshes"][0]["gltf_material"] == "TSD+"
    result = validate(path)
    assert result["max_gate_error_m"] < 0.0001
    assert result["triangles"] == 540 * 6 * 2
    assert result["approach_m"] + result["length_m"] + result["runoff_m"] == 540
    assert result["warnings"] == []
    other = export_stage(tmp_path / "second", *road(), origin=(-76000, -82000, 905), attribution=[])
    for file in ("stage.json", "collision.glb"):
        assert (other.parent / file).read_bytes() == (path.parent / file).read_bytes()


@pytest.mark.parametrize(
    "part", ["header", "timing", "bounds", "gate", "material", "stop", "note", "missing"]
)
def test_corrupt_stage_fails(tmp_path, part):
    path = export_stage(tmp_path, *road())
    ir = json.loads(path.read_text(encoding="utf-8"))
    match part:
        case "header":
            ir["version"] = 1
        case "timing":
            ir["timing"][1]["gate"] = -1
        case "bounds":
            ir["collision"]["bounds"]["min"][0] += 1
        case "gate":
            ir["gates"][0]["left"][2] *= -1
        case "material":
            ir["collision"]["meshes"][0]["acr_asset_path"] = "bad"
        case "stop":
            ir["triggers"][0]["position"] = [0, 0, 0]
        case "note":
            ir["pacenotes"]["tokens"] = [{"kind": "corner", "call": 1, "subcall": 1, "gate_distance": -1}]
        case "missing":
            del ir["total_distance_m"]
    path.write_text(json.dumps(ir), encoding="utf-8")
    with pytest.raises(ValueError):
        validate(tmp_path)


def test_inverted_winding_rejected(tmp_path):
    v, faces, line, widths = road()
    with pytest.raises(ValueError, match="upward"):
        export_stage(tmp_path, v, faces[:, ::-1], line, widths)

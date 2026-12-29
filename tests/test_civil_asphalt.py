import hashlib
import json
from copy import deepcopy

import numpy as np
import pytest
from PIL import Image

from integrations import civil_asphalt as finish
from integrations import civil_asphalt_native as native
from touge.asphalt import EDGE, ROAD, STYLE


def test_repeatable_preview_at_two_metres(tmp_path):
    receipt = finish.write_asphalt(tmp_path)
    assert receipt == json.loads((tmp_path / "civil-asphalt.json").read_bytes())
    path = tmp_path / receipt["texture"]
    assert receipt["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert receipt["tile_m"] == 2.0 and receipt["pixels"] == 1024
    pixels = np.asarray(Image.open(path))
    assert pixels.dtype == np.uint8 and pixels.shape == (1024, 1024, 3)
    assert np.array_equal(pixels, finish.texture()[0])
    assert 0.34 < receipt["coarse_fraction"] < 0.42
    assert 0.12 < receipt["fine_fraction"] < 0.20
    assert np.allclose(receipt["mean_rgb"], [68, 68, 69], atol=0.5)
    # Allow normal inter-texel variation at the cut, reject abrupt brightness
    # steps or duplicate rows. The last mip should not shimmer like grit.
    for axis in (0, 1):
        diff = np.abs(pixels.astype(int) - np.roll(pixels, 1, axis))
        assert 0.8 < np.take(diff, 0, axis).mean() / diff.mean() < 1.2
    grey = pixels[:, :, 1]
    assert 9 < grey.std() < 14
    assert grey.reshape(32, 32, 32, 32).mean(axis=(1, 3)).std() < 3.5


def test_a_single_grain_continues_across_both_axes():
    class AtOrigin:
        @staticmethod
        def uniform(low, high, n):
            return np.full(n, low)

        @staticmethod
        def normal(mean, sd, n):
            return np.full(n, mean)

    mask, _ = finish._aggregate(AtOrigin(), 32, np.ones(2), 12, 13, 1 / 32**2)
    assert mask[0, 0] == mask[-1, 0] == mask[0, -1] == mask[-1, -1] == 1
    assert mask[:, 16].sum() == mask[16, :].sum() == 0
    assert np.array_equal(mask[:7, 0], mask[[0, -1, -2, -3, -4, -5, -6], 0])


def test_native_hook_requires_one_material_path_and_keeps_the_uv():
    code = "prior();" + native.HOOK + "next();"
    updated = native.adapt(code)
    assert native.SHA256 in updated
    assert updated.index("SHA256.HashData") < updated.index("roadMat = MatPath")
    assert "road.Collision" in updated
    assert "road.Uv" not in updated and "road.Pos" not in updated
    assert updated.endswith(native.HOOK + "next();")
    for bad in (updated, "", code + code):
        with pytest.raises(ValueError):
            native.adapt(bad)


def _pair():
    parent = {
        "stage": "skyline",
        "checks": {"fail": []},
        "baked": {"dr2_cropped": 0, "dr2_triangles_per_material": {"TSD+": 8}},
        "options": {
            "additive": True,
            "visuals_style": STYLE,
            "visuals_textured": True,
        },
        "cell": {
            "visuals": {
                "road": "10 vertices, 4 triangles",
                "sections": ["dummy", "terrain", "road", "road:edge_" + STYLE],
                "materials": ["default", "ground", ROAD, EDGE],
                "textured": {"uv0_within_tolerance": 1, "road_vertices": 10},
                "road_edges": {
                    "strips": [
                        {"name": "road:edge_" + STYLE, "material": EDGE, "triangles": 2}
                    ]
                },
                "triangles_total": 12,
                "touge_surface_sha256": "a" * 64,
            }
        },
    }
    candidate = deepcopy(parent)
    visual = candidate["cell"]["visuals"]
    visual["materials"][2] = native.SLOT
    visual[native.LAYER] = {
        "sha256": native.SHA256,
        "mips": 12,
        "parent": ROAD,
        "slot": 2,
    }
    return parent, candidate


def test_native_receipt_only_accepts_the_road_slot():
    parent, candidate = _pair()
    assert native.verify(parent, candidate)["road"] == native.SLOT
    assert parent == _pair()[0]
    visual = candidate["cell"]["visuals"]
    for change in (
        {"sections": [*visual["sections"], "road"]},
        {"materials": ["default", native.SLOT, native.SLOT, EDGE]},
        {"triangles_total": 11},
        {"textured": {"uv0_within_tolerance": 0.97, "road_vertices": 10}},
        {"touge_surface_sha256": "b" * 64},
        {"road_edges": {}},
        {native.LAYER: {**visual[native.LAYER], "sha256": "stale"}},
        {native.LAYER: {**visual[native.LAYER], "mips": 11}},
    ):
        trial = deepcopy(candidate)
        trial["cell"]["visuals"].update(change)
        with pytest.raises(ValueError):
            native.verify(parent, trial)
    with pytest.raises(ValueError):
        native.verify(parent, {**candidate, "checks": {"fail": ["broken"]}})
    with pytest.raises(ValueError):
        native.verify(parent, {**candidate, "baked": {"dr2_cropped": 1}})

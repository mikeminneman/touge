"""CPU shape and source regression tests for shared bank projection."""

import json
import subprocess
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def spread(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT))
    from integrations import sector_e_cutface_spread

    return sector_e_cutface_spread


def test_small_variant_preserves_both_older_shaders_and_gates():
    check = """
import {createHash} from "node:crypto";
import {cutfaceShader as a,cutfaceShaderFine as b,cutfaceShaderSmall as c,buildCutfaceTile}
  from "./site/sky-cutface.mjs";
const sum=s=>createHash("sha256").update(s).digest("hex");
const mask=s=>s.slice(s.indexOf("vec3 rgb"),s.indexOf("float h=pos.z"));
const lighting=s=>s.slice(s.indexOf("  vec2 f=vec2(dot(face.xy,ax)"));
console.log(JSON.stringify([sum(a),sum(b),sum(c),sum(buildCutfaceTile().data),mask(c)===mask(b),
lighting(c)===lighting(b),c]));
"""
    a, b, c, t, mask, lighting, source = json.loads(
        subprocess.check_output(["node", "--input-type=module", "-e", check], cwd=ROOT)
    )
    assert a == "4e14b84f8c9025acd692471069967ef71c20abde37ec9a75e47bf4059e360034"
    assert b == "b18339ab7d3334f66a98e3b79008c0b1d930bc3f42a2e11ead685cb006b3c010"
    assert c == "1d107491c0becf271ea2663135aaecca06505c4d197fb1ede0e04ac9137683c4"
    assert t == "e5c9a9bc734456ffb5d5067dd17dddbf135b4ba1185c1a8046203d3440581573"
    assert mask and lighting
    assert "vec3 cutFaceSmall(" in source
    assert source.count("textureGrad(cutfaceTex,") == 2
    assert "uniform " not in source and "dFdx(" not in source


@pytest.mark.parametrize("plane", [0, 1])
def test_cross_zero_and_period_boundary_no_flip_or_jump(spread, plane):
    tile = 1 / spread.SCALE[plane]
    points = np.array(
        [
            [0.0, 0.0],
            [tile, 0.0],
            [0.0, -tile],
            [-tile, tile],
            [3265.3, -105.8],
            [-5052.0, 54.0],
        ]
    )
    value, jac = spread.uv(plane, points)
    assert np.all(np.linalg.det(jac) > 0.65 * spread.SCALE[plane] ** 2)
    for k, step in enumerate(np.eye(2) * 0.00001):
        left = spread.uv(plane, points - step)[0]
        right = spread.uv(plane, points + step)[0]
        assert np.allclose((left + right) / 2, value, rtol=0, atol=1e-9)
        assert np.allclose((right - left) / 0.00002, jac[:, :, k], rtol=0, atol=8e-8)
    # A per-cell phase offset would break interpolation at the origin.
    broken = value.copy()
    broken[0, 0] += 0.25
    assert not np.allclose((left + right) / 2, broken, rtol=0, atol=1e-9)


def test_phase_separates_both_axes(spread):
    for plane in spread.report():
        assert 0.70 < plane["neutral_size_vs_fine"] < 0.78
        assert plane["min_relative_determinant"] > 0.65
        assert np.max(np.abs(plane["lag_xy"])) < 0.05

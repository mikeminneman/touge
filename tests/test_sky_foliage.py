"""Small, synthetic leaf diagnostics without a game or WebGL context."""

import shutil
import subprocess

import numpy as np
import pytest

from integrations import sky_foliage as f
from integrations import sky_foliage_capture as cap


def shade(rgb, depth=20, height=0.8, sun=f.SUN, beam=1.0, axis=(0, 1, 0)):
    colour = np.atleast_2d(np.array(rgb, dtype=float))
    count = len(colour)
    v = np.array(axis) * np.broadcast_to(depth, (count,))[:, None]
    h = np.broadcast_to(height, (count,))
    return f.grade(colour, v, h, beam, sun)


def test_clear_fog_estimate_round_trip():
    d = np.array([0.25, 16.0, 59.0, 241.0, 345.0, 721.0, 982.0])
    leaf = np.tile([0.29, 0.38, 0.22], (len(d), 1))
    target = f.sky.atmosphere(leaf, d)
    result = f.invert(target, d)
    np.testing.assert_allclose(result, leaf, atol=2e-4)


def test_neutral_earth_sky_unchanged():
    rgb = np.array(
        [[0, 0, 0], [0.44, 0.44, 0.44], [0.42, 0.48, 0.61], [0.516, 0.42, 0.13]]
    )
    np.testing.assert_array_equal(shade(rgb), rgb)
    np.testing.assert_array_equal(shade(rgb, 250), rgb)


def test_luminous_yellow_green_keeps_a_highlight():
    rgb = np.array([[0.41, 0.46, 0.23], [0.26, 0.32, 0.18], [0.14, 0.17, 0.115]])
    out = shade(rgb)
    assert (out[:, 1] > out[:, 0]).all()
    assert (out[:, 1] > out[:, 2]).all()
    assert (np.diff(out @ f.sky.LUMA) < 0).all()
    assert (out[0, 1] - out[0, 2]) < (rgb[0, 1] - rgb[0, 2]) * 0.72
    assert abs((out[-1] - rgb[-1]) @ f.sky.LUMA) < 0.01


def test_no_step_at_shadow_or_tree_lod_changes():
    rgb = np.tile([0.33, 0.38, 0.17], (2, 1))
    for k in (36, 42, 60, 65, 124, 172, 245):
        a, b = shade(rgb, [k - 0.0002, k + 0.0002])
        np.testing.assert_allclose(a, b, atol=1e-6)


def test_region_and_angle_response():
    rgb = np.tile([0.33, 0.42, 0.21], (2, 1))
    high = [0.18, 0.97]
    near = shade(rgb, 20, high)
    far = shade(rgb, 165, high)
    np.testing.assert_allclose(near[0], near[1])
    assert (far[0] < far[1]).all() and far[1] @ f.sky.LUMA < near[1] @ f.sky.LUMA
    assert far[1, 2] / far[1, 1] > near[1, 2] / near[1, 1]
    sunward = shade(rgb, 30, high, sun=f.LOW, axis=f.LOW)
    assert sunward[1] @ f.sky.LUMA > near[1] @ f.sky.LUMA
    assert shade(rgb, 30, high, beam=0.2)[1] @ f.sky.LUMA >= near[1] @ f.sky.LUMA


def test_fine_retains_highlight_and_reduces_teal_in_shadow():
    colours = np.array([[0.41, 0.46, 0.23], [0.19, 0.24, 0.16]])
    delta = np.array([[16.0, 2.0, 0.0], [40.0, 2.0, 0.0]])
    h = np.array([0.75, 0.6])
    first = f.grade(colours, delta, h, 1.0, f.SUN)
    fine = f.grade(colours, delta, h, 1.0, f.SUN, True)
    assert fine[0] @ f.sky.LUMA > first[0] @ f.sky.LUMA
    assert fine[1, 0] / fine[1, 2] > first[1, 0] / first[1, 2]
    assert fine[0, 1] - fine[0, 2] < 0.17


def test_weather_inputs_finite_and_order_independent():
    rng = np.random.default_rng(10)
    v = rng.uniform(-500, 500, (500, 3))
    c = rng.uniform(0, 0.9, (500, 3))
    h = rng.uniform(0, 1, 500)
    for sun in [f.SUN, f.LOW, f.sky.SUN]:
        for beam in [0.0, 0.74, 1.0]:
            colour = f.grade(c, v, h, beam, sun)
            assert np.all((colour >= 0) & (colour <= 1))
            np.testing.assert_array_equal(
                colour, f.grade(c[::-1], v[::-1], h[::-1], beam, sun)[::-1]
            )


def test_draws_must_match_in_all_four_pairs():
    group = [
        {"i": 6, "j": j, "plants": [5, 21], "calls": 7, "t": 2821} for j in range(8)
    ]
    assert cap.controls(group)["t"] == 2821
    with pytest.raises(ValueError, match="lighting pair"):
        cap.controls(group[:-1])
    for field, replacement in [
        ("i", 15),
        ("plants", [4, 22]),
        ("calls", 5),
        ("t", 2819),
    ]:
        with pytest.raises(ValueError, match="geometry"):
            cap.controls(group[:-1] + [{**group[-1], field: replacement}])


@pytest.mark.parametrize(
    "m,x,y", [(6, 525, 189), (6, 470, 113), (6, 418, 442), (6, 74, 277), (15, 140, 251)]
)
def test_reject_summit_sky_road_wall_or_lake_change(m, x, y):
    before = np.zeros((564, 1002, 3), dtype="u1")
    after = before.copy()
    after[y, x, 2] = 1
    with pytest.raises(ValueError, match="changed"):
        cap.measure(before, after, None, m)


def test_reject_changed_registration():
    with pytest.raises(ValueError, match="camera"):
        f.series_pin({6: "0" * 64})
    with pytest.raises(ValueError, match="Insufficient pixels"):
        f.boxes([np.zeros(9)] * 6, (0, 0, 20, 20))


@pytest.mark.skipif(
    not shutil.which("node"), reason="Node needed to assemble browser source"
)
def test_shared_shader_placement():
    subprocess.run(
        [
            "node",
            "--input-type=module",
            "-e",
            r"""
import assert from "node:assert/strict";
import {control,plantFragment,groundFragment} from "./site/growth-shaders.mjs";
import {viewState} from "./site/growth-model.mjs";
import {foliageShader,foliageShaderFine} from "./site/sky-foliage.mjs";
import {createHash} from "node:crypto";
const digest=value=>createHash("sha256").update(value).digest("hex");
assert.equal(digest(foliageShader),"d757f15e230ac923efab35959a217f2fe3fe4a0e5731c364ed2644f464bbe751");
assert.equal(digest(foliageShaderFine),"330744ba214c27c156a1634ff1001c51e52c96fcc4a2cfc640b564511f428faf");
assert.equal(viewState("",true).foliage,false);
assert.equal(viewState("foliage=1",false).foliage,false);
assert.equal(viewState("foliage=1",true).foliage,true);
assert.doesNotMatch(foliageShader,/\b(texture|sampler|discard|uniform|depthOnly|weatherMode)\b/);
assert.ok(plantFragment.includes(foliageShader));
assert.doesNotMatch(control.plantFragment+groundFragment,/foliageGrade/);
const main=plantFragment.slice(plantFragment.indexOf("void main()")).replace(/\s+/g,"");
assert.match(main,/if\(foliageStudy&&natural&&uv.y>=0\.&&uv.y<\.75&&gl_FragCoord.x>=divider\)rgb=warmerTips\?foliageWarm\([^)]+\):foliageGrade/);
const sequence=["if(depthOnly)","rgb=transmitted(","rgb=warmerTips?",":foliageGrade(","pixel=vec4(atmosphere(","weatherPath("];
let prior=-1;
for(const needle of sequence){
  const now=main.indexOf(needle);assert.ok(now>prior);prior=now;
}
""",
        ],
        check=True,
    )

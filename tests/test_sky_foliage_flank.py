"""Proof of the fitted footprint, horizon holds and soft material transitions."""

import shutil
import subprocess

import numpy as np
import pytest

from integrations import sky_foliage_flank as f

CENTRE = np.array([-280.0, -2070.0])
AXES = np.array([290.0, 210.0])
SUN = np.array([0.6, 0.0, 0.8])
EYE = np.array([-280.0, -2670.0, 0.0])


def test_empty_camera_seed_rejected():
    n = 1056 * 594
    with pytest.raises(ValueError, match="mid-range"):
        f.seed({"slot": np.zeros(n), "dist": np.full(n, 500.0)})


def test_hold_every_failed_cell():
    vegetation = [35, 68, 34]
    colours = np.array(
        [vegetation] * 5 + [[42, 43, 45], [129, 159, 130], [74, 80, 75]], dtype="u1"
    )
    scl = np.array([4, 5, 4, 4, 4, 4, 4, 4])
    road = np.array([72.0, 78.0, 71.99, np.nan, 100.0, 101.0, 85.0, 91.0])
    blocked = np.arange(8) == 4
    assert f.accepted(colours, scl, road, blocked).tolist() == [True] + [False] * 7


def test_fit_shrinks_and_requires_complete_lattice():
    axes = np.array([80.0, 80.0])
    xy = f.lattice(CENTRE, axes)
    ok = ~((xy == CENTRE + [75.5, 0.5]).all(1))
    result, used, steps = f.fit(xy, ok, CENTRE, axes)
    np.testing.assert_array_equal(result, [70, 70])
    assert [x["rejected"] for x in steps] == [1, 0] and np.all(ok[used])
    # The lattice includes an exterior guard. An adjacent failed cell must also shrink.
    edge = ~((xy == CENTRE + [80.5, 0.5]).all(1))
    assert f.fit(xy, edge, CENTRE, axes)[2] == steps
    with pytest.raises(ValueError, match="supported"):
        f.fit(xy, np.zeros_like(ok), CENTRE, axes)
    for wrong, mask in ((xy[:, ::-1], ok), (xy[:-1], ok[:-1]), (xy, ok.astype(int))):
        with pytest.raises(ValueError, match="grid"):
            f.fit(wrong, mask, CENTRE, axes)


def test_eastern_side_requires_continuous_ground_and_upper_returns():
    axis = np.repeat(np.arange(-30, -17) * 10 + 5.0, 100)
    obs = np.ones((len(axis), 4), int)
    assert f.evidence(axis, obs) == -300.0
    obs[:150] = 0
    obs[200:206, 3] = 0
    assert f.evidence(axis, obs) == -270.0
    # A high cell next to missing ground is no substitute for contiguity.
    for invalid in (np.r_[0:400, 500:1300], np.arange(901)):
        with pytest.raises(ValueError, match="contiguous"):
            f.evidence(axis[invalid], obs[invalid])
    obs[50, 3] = 1
    with pytest.raises(ValueError, match="register"):
        f.evidence(axis, obs)


def render(x, dist=600.0, normal=(0.0, 1.0, 0.0)):
    p = np.column_stack(
        [np.atleast_1d(x), np.full(np.size(x), -2070.0), np.zeros(np.size(x))]
    )
    rgb = np.full_like(p, 0.34)
    return f.shade(
        rgb,
        p,
        np.broadcast_to(normal, p.shape),
        np.broadcast_to(dist, (len(p),)),
        SUN,
        EYE,
    )


def test_screen_and_range_fade():
    assert render([]).shape == (0, 3)
    assert np.all(render([-900, -570, 10, 2100]) == 0.34)
    y = render([-280.0] * 4, [116.0, 600.0, 1430.0, 45000.0])
    assert (y[[0, 2, 3]] == 0.34).all() and np.all(y[1] < 0.34)
    for east in (-570, -270, -190, 10):
        np.testing.assert_allclose(*render([east - 0.0001, east + 0.0001]), atol=2e-5)
    for depth in (116, 218, 595, 875, 965, 1430):
        np.testing.assert_allclose(
            *render([-160.0] * 2, [depth - 0.001, depth + 0.001]), atol=1e-5
        )
    # Edge-on faces attenuate small boughs even under the same amount of sun.
    assert not np.allclose(render([-160]), render([-160], normal=(-1.0, 0.0, 0.0)))


def test_reject_moved_shader_or_unsupported_fit():
    data = {
        "centre": CENTRE,
        "axes": AXES,
        "edge": -270.0,
        "attempts": [{"rejected": 0}],
        "guide_min_m": 79.0,
    }
    source = f.SHADER.read_text(encoding="utf8")
    f.validate(data, source)
    for mutation in (
        {"edge": -280.0},
        {"axes": AXES + 1},
        {"centre": CENTRE[::-1]},
        {"guide_min_m": 71.99},
        {"attempts": [{"rejected": 1}]},
    ):
        with pytest.raises(ValueError, match="extent"):
            f.validate(data | mutation, source)
    with pytest.raises(ValueError, match="shader"):
        f.validate(data, source.replace("-270.", "-290."))


@pytest.mark.skipif(not shutil.which("node"), reason="Node needed for GLSL assembly")
def test_shader_footprint_is_terrain_only():
    subprocess.run(
        [
            "node",
            "--input-type=module",
            "-e",
            r"""
import assert from "node:assert/strict";
import {control,groundFragment,plantFragment} from "./site/growth-shaders.mjs";
import {viewState} from "./site/growth-model.mjs";
import {flankShader,flankShaderFine} from "./site/sky-flank.mjs";
assert.equal(viewState("",true).flank,false);
assert.equal(viewState("flank=1",false).flank,false);
assert.equal(viewState("flank=1",true).flank,true);
assert.doesNotMatch(flankShader+flankShaderFine,/\b(texture|sampler\w*|uniform|discard|time)\b/);
assert.doesNotMatch(flankShaderFine,/\b(eye|gl_FragCoord)\b/);
assert.ok(groundFragment.includes(flankShaderFine.replace("vec3 skyFlank(","vec3 skyFlankFine(")));
assert.ok(groundFragment.includes(flankShader));
assert.doesNotMatch(control.groundFragment+plantFragment,/skyFlank/);
const main=groundFragment.slice(groundFragment.indexOf("void main()")).replace(/\s+/g,"");
assert.match(main,/if\(flankStudy&&woodland&&slot==38&&gl_FragCoord.x>=divider\)pixel.rgb=roundFlank\?skyFlankFine\([^)]+\):skyFlank\(/);
assert.ok(main.indexOf("=skyDistance(")<main.indexOf("=roundFlank?"));
assert.ok(main.indexOf("=roundFlank?")<main.indexOf("=weatherPath("));
""",
        ],
        check=True,
    )

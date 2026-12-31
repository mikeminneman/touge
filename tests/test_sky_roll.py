"""All model inputs here are the original procedural Touge assets."""

import json
import struct
import subprocess
from copy import deepcopy

import numpy as np
import pytest

from integrations import (
    growth_mats,
    sky_roll,
    sky_roll_view,
    sky_tufts,
    susuki_height,
    sward,
)


@pytest.fixture(scope="module")
def originals():
    models = {
        26 + i: growth_mats.model(name, 0) for i, name in enumerate(growth_mats.PLANTS)
    }
    models.update({0: sward.mesh(0), 2: susuki_height.shape("Cut", 0)})
    x = json.loads(
        subprocess.run(
            ["node", "--input-type=module", "-e", sky_tufts.LOADER, "--", "fine"],
            input=json.dumps(models).encode(),
            capture_output=True,
            check=True,
        ).stdout
    )
    fine = x["kit"]
    return models, fine, sky_roll.rolled(fine)


@pytest.mark.parametrize("model", sky_tufts.ELIGIBLE)
def test_registered_blades_match_all_handoff_triangles_and_roots(originals, model):
    models, control, close = originals
    fine, rolled = control[str(model)], close[str(model)]
    rest, full, faces = sky_roll.paired(rolled, fine)
    points, old_faces = sky_tufts.fan(fine)
    original = sky_tufts.wind.shape(models[model])[0]
    initial, expected = sky_tufts.validate(original, points, old_faces)
    final, bases = sky_tufts.validate(original, full, faces)
    assert len(faces) <= 280 and len(full) <= 360 and len(faces) > len(old_faces)
    np.testing.assert_array_equal(bases, expected)
    assert len(bases) == 4 and min(initial, final) > sky_tufts.LIMIT + 0.01
    for weight in (0.05, 0.5, 0.9):
        positions = rest * (1 - weight) + full * weight
        _, feet = sky_tufts.validate(original, positions, faces)
        np.testing.assert_array_equal(feet, bases)
    result = sky_roll.angles(model, fine, rest, full, np.ones((1, 3)))
    assert result["rolled"]["p50_p95_max_deg"][2] < 37
    assert result["fine"]["p50_p95_max_deg"][0] > result["rolled"]["p50_p95_max_deg"][0]
    assert result["stems"] == {0: 40, 2: 40, 26: 32, 27: 12, 28: 32}[model]


def test_no_altered_weight_or_drift_at_ground(originals):
    _, control, close = originals
    x = deepcopy(close["27"])
    x["roll"][1] += 0.0001
    with pytest.raises(ValueError, match="anchor"):
        sky_roll.paired(x, control["27"])
    x = deepcopy(close["27"])
    x["vertices"][5] += 0.01
    with pytest.raises(ValueError, match="Handoff"):
        sky_roll.paired(x, control["27"])


def test_intermediate_turn_fold_fails_even_if_both_end_normals_agree():
    a = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]]], float)
    with pytest.raises(ValueError, match="joint"):
        sky_roll.continuity(a, -a)
    with pytest.raises(ValueError, match="joint"):
        sky_roll.continuity(a, a[:, ::-1])
    b = a.copy()
    b[:, 1] = 0
    assert not sky_roll.continuity(b, a).any()


def test_swept_clearance_finds_intermediate_obstruction_between_disjoint_poses():
    rows = np.zeros(1, sky_tufts.wind.INSTANCE)
    rows["q"][:, 3] = 32767
    rows["size"] = 1
    rows["model"] = 26
    rows["xyz"][0] = [4.0, 0, 0]
    a = np.array([[0, 0.1, 0.1], [0, 0.2, 0.1], [0, 0.2, 0.3]])
    b = a * [1, -1, 1]
    f = np.array([[0, 1, 2]])
    rays = np.array([[[0, 0, 900.2], [12, 0, 900.2]]])
    indices = np.array([[0, 0]])

    def check(source, target, held=False):
        return sky_roll.roll_lines(
            26, rows, np.array([held]), source, target, f, rays, indices, 900.0
        )

    assert check(a, a) == check(b, b) == 1
    with pytest.raises(ValueError, match="road"):
        check(a, b)
    assert check(a, b, True) == 0
    rows["xyz"][0, 0] = 10.1
    assert check(a, b) == 0


def test_camera_proxy_tracks_both_versions_and_every_coverage_threshold():
    src = sky_roll_view.instrument()
    assert "Pair(inst,m,d,kind);" in src
    assert "if(d>=10.01f)" in src
    assert "amount=1-Smooth(6,10,d)" in src
    assert "Opaque(st,-slot-1,26)" in src
    assert "Opaque(Q uv,int kind,int cutoff=40)" in src
    assert "Feather(local,st)>.5f" in src


def test_separate_original_buffer_must_still_match(tmp_path, originals):
    _, control, _ = originals
    fine = control["28"]
    p = np.array(fine["vertices"], "<f4").reshape(-1, 6)
    f = np.array(fine["indices"], "<i4")
    src = tmp_path / "additional.bin"
    src.write_bytes(
        struct.pack("<iii", 12, len(p), len(f) // 3) + p[:, :5].tobytes() + f.tobytes()
    )
    sky_roll_view.verify_fine(src, {"28": fine})
    with pytest.raises(ValueError, match="Missing comparison"):
        sky_roll_view.verify_fine(src, control)
    q = deepcopy(fine)
    q["vertices"][4] += 0.1
    with pytest.raises(ValueError, match="differs"):
        sky_roll_view.verify_fine(src, {"28": q})


def test_actual_near_far_draws_honour_holds_and_cache(originals):
    models, _, _ = originals
    script = """
    import fs from "node:fs";
    import {rollStudy} from "./site/sky-roll.mjs";
    import {tuftHolds} from "./site/sky-tufts.mjs";
    const s=JSON.parse(fs.readFileSync(0,"utf8"));
    const draw=rollStudy([s[26],s[27],s[28]],s,mesh=>(bin,report)=>{
      report.upload.push([!!mesh.roll,bin.count,bin.version]);
      return mesh.indices.length/3*bin.count;
    });
    const bins=Array.from({length:51},()=>({count:0,data:new Float32Array()}));
    bins[1]={count:5,data:new Float32Array(80)};
    const seed=[...tuftHolds.get(0)][0]/4294967296;
    for(const [i,[x,pin,r]]of [[2,seed,1],[3,.4,-1],[7,.3,1],[14,.2,1],[45,.1,1]].entries())
      bins[1].data.set([x,0,0,pin,0,0,0,1,1,1,1,r,.7,0,0,-1],16*i);
    const plants={bins};
    function render(x){
      const r={calls:0,triangles:0,upload:[]};
      draw({eye:[x,0,0]},plants,r,x);return r;
    }
    process.stdout.write(JSON.stringify([render(0),render(0),render(6)]));
    """
    a, b, c = json.loads(
        subprocess.run(
            ["node", "--input-type=module", "-e", script],
            input=json.dumps(models).encode(),
            check=True,
            capture_output=True,
        ).stdout
    )
    assert a == b and a["upload"] == [[True, 1, 1], [False, 1, 1]]
    assert c["upload"] == [[True, 2, 2]]
    assert a["triangles"] == 400 and c["triangles"] == 560
    assert a["tufts"] == c["tufts"] == 2 and a["rolled"] == 1 and c["rolled"] == 2

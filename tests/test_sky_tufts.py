"""Original procedural assets and synthetic metre-scale probes only."""

import json
import subprocess

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from integrations import growth_mats, susuki_height, sward
from integrations import sky_tufts as study
from integrations import sky_tufts_pairs as pairs
from integrations import sky_tufts_view as view


@pytest.fixture(scope="module", params=["mixed", "fine"])
def originals(request):
    shapes = {
        26 + i: growth_mats.model(name, 0) for i, name in enumerate(growth_mats.PLANTS)
    }
    shapes.update({0: sward.mesh(0), 2: susuki_height.shape("Cut", 0)})
    data = json.loads(
        subprocess.run(
            ["node", "--input-type=module", "-e", study.LOADER, "--", request.param],
            input=json.dumps(shapes).encode(),
            capture_output=True,
            check=True,
        ).stdout
    )
    data["variant"] = request.param
    return shapes, data


def instance():
    r = np.zeros(1, study.wind.INSTANCE)
    r["size"] = [1, 1, 1, 1, 1]
    r["model"] = 26
    r["q"][:, 3] = 32767
    return r


@pytest.mark.parametrize("model", study.ELIGIBLE)
def test_original_species_are_rooted_inside_the_correct_volume(originals, model):
    source, data = originals
    native = study.wind.shape(source[model])[0]
    p, f = study.fan(data["kit"][str(model)])
    margin, feet = study.validate(native, p, f)
    assert len(feet) == 4 and len(f) <= 144
    extent = {26: 0.023, 27: 0.028, 28: 0.019, 0: 0.034, 2: 0.036}[model]
    np.testing.assert_allclose(np.linalg.norm(feet[:, :2], axis=1), extent, rtol=1e-6)
    if data["variant"] == "fine":
        assert len(f) == {26: 96, 27: 132, 28: 96, 0: 120, 2: 120}[model]
        tip = np.asarray(data["kit"][str(model)]["vertices"]).reshape(-1, 6)
        assert tip[tip[:, 2] > 0, 5].max() < 1.30
    assert margin > study.LIMIT + 0.006
    assert len(f) < len(data["old"]["indices"]) // 3
    bad = p.copy()
    bad[bad[:, 2] > 0, 0] += 3
    with pytest.raises(ValueError, match="3-D"):
        study.validate(native, bad, f)
    lifted = p.copy()
    lifted[lifted[:, 2] < 0, 2] += 0.001
    with pytest.raises(ValueError, match="Detached"):
        study.validate(native, lifted, f)


def test_floating_leaf_disallowed_even_interior_to_hull(originals):
    source, data = originals
    p, f = study.fan(data["kit"]["27"])
    src = study.wind.shape(source[27])[0]
    with pytest.raises(ValueError, match="Unrooted"):
        study.validate(
            src,
            np.vstack((p, [[0, 0, 0.1], [0.01, 0, 0.1], [0, 0.01, 0.1]])),
            np.vstack((f, len(p) + np.arange(3))),
        )


def test_exact_bases_need_unique_terrain_support_below_surface():
    feet = np.array([[0.02, 0, -0.058], [0, 0.02, -0.058]])
    assert study.contact(instance(), feet, lambda x: np.zeros(len(x))) == pytest.approx(
        0.058
    )
    for invalid in [np.nan, -0.0581, -0.0571]:
        with pytest.raises(ValueError, match="exposed"):
            study.contact(
                instance(), feet, lambda _, value=invalid: np.array([0, value])
            )


def test_wind_limiter_contains_nonuniform_rotated_instances():
    random = np.random.default_rng(3301)
    rotation = Rotation.random(500, random_state=random)
    scale = random.uniform([0.12, 0.15, 0.13], [1.8, 1.8, 1.8], size=(500, 3))
    offset = random.normal(size=(500, 3)) * 0.035
    offset[0] = 0
    reach = np.linalg.norm(offset, axis=1)
    limited = (
        offset
        * np.minimum(1, study.LIMIT * scale.min(1) / np.maximum(1e-7, reach))[:, None]
    )
    local = rotation.inv().apply(limited * [1, -1, 1]) / scale
    assert np.max(np.linalg.norm(local, axis=1)) <= study.LIMIT + 1e-12
    assert not np.any(limited[0])


def test_hold_must_match_exactly_once_after_seed_packing():
    rows = np.repeat(instance(), 2)
    rows["seed"] = [2300123000, 2300123001]
    rounded = int(np.float32(rows["seed"][0]))
    with pytest.raises(ValueError, match="Non-unique"):
        study.overlay_holds(rows, [(26, rounded)])
    rows["model"][1] = 27
    assert study.overlay_holds(rows, [(26, rounded)]).tolist() == [True, False]
    with pytest.raises(ValueError, match="Non-unique"):
        study.overlay_holds(rows, [(0, rounded)])


def test_reject_road_crossing_at_any_visible_fade():
    rows = instance()
    rows["xyz"][0] = [16, 0, 0]
    p = np.array([[0, 0.1, -0.1], [0, -0.1, -0.1], [0, 0, 0.17]])
    f = np.array([[0, 1, 2]])
    eyes = np.array([[[0, 0, 900.05], [30, 0, 900.05]]])
    hits = np.array([[0, 0]])

    def probe(held):
        return study.test_lines(26, rows, np.array([held]), p, f, eyes, hits, 900)

    with pytest.raises(ValueError, match="road"):
        probe(False)
    assert probe(True) == 0
    rows["xyz"][0, 1] = 0.5
    assert probe(False) == 1
    rows["xyz"][0, 0] = 18.02
    assert probe(False) == 0


def test_one_draw_per_material_and_pose_no_changes_to_source(originals):
    shapes, data = originals
    program = """
      import fs from "node:fs";
      import assert from "node:assert/strict";
      import {tuftStudy,tuftProfiles} from "./site/sky-tufts.mjs";
      const shapes=JSON.parse(fs.readFileSync(0,"utf8"));
      const bins=Array.from({length:75},()=>({count:0,data:new Float32Array(16)}));
      for(const [id,j] of tuftProfiles){
        bins[j].data.set([2,3,1,.4,0,0,0,1,.6,.7,.4,1,.6,id,0,-1]);bins[j].count++;
      }
      const before=structuredClone(bins);
      const versions=[];
      const draw=tuftStudy([shapes[26],shapes[27],shapes[28]],shapes,
        shape=>bin=>{versions.push(bin.version);return bin.count*shape.indices.length/3},
        process.argv.includes("fine"));
      const plants={bins};
      for(const pose of [1,1,2]){
        const report={calls:0,triangles:0};
        draw({eye:[0,0,0]},plants,report,pose);
        assert.equal(report.calls,5);assert.equal(report.tufts,5);
        assert.equal(report.triangles,report.tuftTriangles);
        assert.equal(report.triangles,process.argv.includes("fine")?564:569);
      }
      assert.deepEqual(versions,[...Array(10).fill(1),...Array(5).fill(2)]);
      assert.deepEqual(bins,before);
    """
    subprocess.run(
        ["node", "--input-type=module", "-e", program, "--", data["variant"]],
        input=json.dumps(shapes).encode(),
        check=True,
    )


def test_driver_probe_stays_registered_and_protects_partial_fade(monkeypatch):
    code = view.instrument()
    assert "contacts.Add" in code and "if(solid)fresh[i]" in code
    monkeypatch.setattr(
        view.view, "CAMERA", view.view.CAMERA.replace("if(slot<0) {", "other")
    )
    with pytest.raises(ValueError, match="rasterizer"):
        view.instrument()


def test_hardware_measurement_uses_union_of_pixels_and_signed_differences():
    control = np.zeros((24, 18, 3), np.uint8) + 100
    broad = control.copy()
    broad[0, :] = 0
    fine = control.copy()
    fine[1:3, :, 1] = 109
    result = pairs.compare([control, broad, fine])
    assert result["shared"] == 54
    assert result["mixed"]["over32"] == 18
    assert result["fine"]["over8"] == 36 and result["fine"]["over32"] == 0
    with pytest.raises(ValueError, match="No affected"):
        pairs.compare([control, control, control])
    with pytest.raises(ValueError, match="camera"):
        pairs.delta(control, control[1:])


def test_aggregate_samples_use_a_common_lower_interior():
    control = np.zeros((48, 96, 3), np.int16) + 70
    grain = control.copy()
    grain[::2, ::2] += 12
    result = pairs.compare([control, control, grain, control, grain])
    assert result["samples"] == 48 * 96 // 2
    assert result["variants"][2]["grain_rms"] > 1
    assert result["variants"][1]["grain_rms"] < 0.01
    with pytest.raises(ValueError, match="No confident"):
        pairs.compare([control] * 5)

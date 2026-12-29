"""Independent survey and topology checks, without the external builder or raw tiles."""

import copy
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

from touge import paint_ir

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import vermilion as module
finally:
    sys.path.pop(0)


def synthetic_panel():
    # Forward east with an intense 60 cm transverse band to the driver's left.
    u, x = np.meshgrid(np.arange(-40, 41) * 0.05, np.arange(-29, 30) * 0.1)
    u = u.ravel()
    x = x.ravel()
    held = (np.arange(len(x)) % 5) == 1
    i = np.where((abs(u) <= 0.30) & (x > 0), 13500.0, 6000.0)
    d = {
        "s": 10 + u,
        "p": np.c_[10 + u, x, np.zeros(len(x))],
        "hold": held,
        "i": i,
        "x": x,
        "z": np.zeros(len(x)),
    }
    rgb = np.full((100, 63, 3), 82, dtype="u1")
    rgb[49:52, 32:, 0] = 129
    rgb[50, 32:, 0] = 132
    d["rgb"] = rgb
    axis = np.array([10.0, 0]), np.array([1.0, 0.0]), np.array([0.0, 1.0])
    run = {"guide_m": [0, 20], "project": "test", "lateral_m": [0.5, 2.4]}
    return d, axis, run


def test_observed_geometry_and_both_sides_of_the_panel():
    data, axis, run = synthetic_panel()
    row = module._evidence(axis, data, 10.0, run)
    assert abs(row["guide_m"] - 10) < 0.03
    assert row["photo_m"] == 10
    assert row["support"]["held"]["ratio"] > 2
    assert row["support"]["opposite"]["ratio"] == 1
    assert row["support"]["outer"]["red_contrast"] == 48
    assert row["support"]["inner"]["red_contrast"] == 48
    assert sh.Polygon(row["corners_en_m"]).area == pytest.approx(0.95)
    assert module._digest(row) == module._digest(json.loads(json.dumps(row)))


@pytest.mark.parametrize(
    "fault",
    [
        "held",
        "before",
        "after",
        "inner",
        "outer",
        "opposite",
        "elevation",
        "shift",
        "inside_photo",
        "outside_photo",
        "opposite_photo",
    ],
)
def test_no_detection_from_one_source_or_empty_gaps(fault):
    d, axis, run = synthetic_panel()
    x, u, i = d["x"], d["s"] - 10, d["i"]
    if fault == "held":
        i[d["hold"]] = 6000
    elif fault == "before":
        i[(x > 0) & (u < -0.76)] = 13500
    elif fault == "after":
        i[(x > 0) & (u > 0.76)] = 13500
    elif fault == "inner":
        i[x < 1.5] = 6000
    elif fault == "outer":
        i[x > 1.4] = 6000
    elif fault == "opposite":
        i[(x < 0) & (abs(u) < 0.3)] = 13500
    elif fault == "elevation":
        d["z"][:] = 0.09
    elif fault == "inside_photo":
        d["rgb"][:, :46] = 82
    elif fault == "outside_photo":
        d["rgb"][:, 45:] = 82
    elif fault == "opposite_photo":
        d["rgb"][49:52, :31, 0] = 130
    else:
        d["rgb"] = np.roll(d["rgb"], 6, axis=0)
    with pytest.raises(ValueError):
        module._evidence(axis, d, 10.0, run)


def test_holdout_cannot_complete_a_missing_sequence():
    ticks = np.arange(20, 320)
    samples = ticks / 20
    i = np.where(abs((ticks + 30) % 60 - 30) < 5, 13500.0, 6000.0)
    d = {"x": np.ones(len(i)), "s": samples, "i": i, "hold": np.zeros(len(i), bool)}
    run = {"guide_m": [0, 16], "review_m": [2, 13], "count": 4}
    assert module._centres(d, run) == pytest.approx([3, 6, 9, 12], abs=0.05)
    d["hold"][abs(samples - 9) < 0.4] = True
    with pytest.raises(ValueError, match="sequence"):
        module._centres(d, run)


def mesh():
    v = np.array(
        [
            [x, 910 + 0.02 * x - 0.035 * z + 0.004 * x * x, z]
            for z in range(10)
            for x in range(-4, 5)
        ],
        dtype="<f4",
    )
    white = []
    asphalt = []
    for j in range(9):
        for k in range(8):
            a = 9 * j + k
            dst = white if k == 3 else asphalt
            dst.extend([[a, a + 9, a + 10], [a, a + 10, a + 1]])
    return v, np.asarray(asphalt, "<u4"), np.asarray(white, "<u4"), (10, 9)


def place():
    return {"cx": 0, "cz": 0, "theta_deg": 0, "tx": 0, "tz": 0, "dy": 0}


def panels():
    return [sh.box(0.68, y, 2.48, y + 0.48) for y in (2.12, 5.23)]


def test_sparse_transfer_restores_all_undirected_pairs_and_the_exact_paint():
    v, f, p, shape = mesh()
    base = paint_ir.verify_edges(np.vstack([f, p]), shape)
    patch, info = module.split(v, f, p, shape, panels(), place())
    blob = module.flank.encode(v, f, patch)
    decoded = module.flank.decode(blob, v, f)
    assert all(np.array_equal(decoded[key], part) for key, part in patch.items())
    out, tarmac, red = module._preview(v, f, patch, v, f)
    assert np.array_equal(out[: len(v)], v)
    assert info["white_clearance_m"] == pytest.approx(0.68)
    assert info["max_plane_error_m"] <= 0.0001
    assert len(red) == info["triangles"]
    assert (
        len(red) + len(tarmac) - len(f)
        == 2 * (len(out) - len(v))
        == info["added_triangles"]
    )
    assert paint_ir.verify_edges(np.vstack([tarmac, red, p]), shape) == base + 3 * (
        len(out) - len(v)
    )
    assert info["open_interior_edges"] == 0
    assert info["area_m2"] == pytest.approx(0.48 * 1.8 * 2, abs=0.0001)
    assert module.uv(out, place(), out[0])[0] == pytest.approx([0, 0])
    with pytest.raises(ValueError, match="seam"):
        paint_ir.verify_edges(np.vstack([tarmac, red[:-1], p]), shape)


@pytest.mark.parametrize(
    "fault", ["trim", "white", "duplicate", "world", "hole", "inverted"]
)
def test_panel_split_rejects_rim_winding_and_registration_drift(fault):
    v, f, p, shape = mesh()
    masks = panels()
    placement = place()
    if fault == "trim":
        masks[0] = sh.box(0.45, 2.12, 3.38, 2.65)
    elif fault == "white":
        masks[0] = sh.box(-0.3, 2.12, 2.32, 2.65)
    elif fault == "duplicate":
        masks.append(masks[0])
    elif fault == "world":
        placement["world"] = {"min_x": 0, "min_z": 0, "max_x": 2, "max_z": 4}
    elif fault == "hole":
        f = f[1:]
    else:
        f[3] = f[3, ::-1]
    with pytest.raises(ValueError):
        module.split(v, f, p, shape, masks, placement)


@pytest.mark.parametrize("fault", ["old", "duplicate", "reordered", "valid"])
def test_preview_can_follow_an_unrelated_earlier_split(fault):
    v, f, p, shape = mesh()
    patch, _ = module.split(v, f, p, shape, panels(), place())
    parent = patch["replace"][0]
    v1 = np.vstack([v, [4, 900, 5]])
    f1 = f.copy()
    if fault == "old":
        v1[f[parent, 0], 1] += 0.001
    elif fault == "duplicate":
        f1 = np.vstack([f1, f1[parent]])
    elif fault == "reordered":
        f1[parent] = np.roll(f1[parent], 1)
    else:
        v2, f2, red = module._preview(v, f, patch, v1, f1[::-1])
        assert np.array_equal(v2[: len(v1)], v1)
        assert len(red) > 0 and len(v) not in f2 and len(v) not in red
        return
    with pytest.raises(ValueError):
        module._preview(v, f, patch, v1, f1)


def receipt():
    d = {
        k: "a" * 64
        for k in (
            "sha256",
            "surface_sha256",
            "binary_sha256",
            "texture_sha256",
            "stage_sha256",
        )
    }
    return {
        **d,
        "stage": "test",
        "placement": place(),
        "layer": "touge_gutter",
        "previous": "touge_center_dashes",
        "input_road": 125,
        "output_road": 132,
        "matched_parents": 5,
        "source_triangles": 5,
        "placed_triangles": 17,
        "triangles": 5,
        "added_triangles": 12,
        "added_vertices": 6,
        "added_road_records": 6,
        "retired_road_records": 0,
        "strip_records": 5,
        "wrapped_road_records": 124,
        "wrapped_strip_records": 6,
        "checked_after_wrap": True,
        "collision_changed": False,
        "road_corners_sha256": "a" * 64,
        "corners_sha256": "b" * 64,
        "minimum_placed_area_mm2": 1.1,
        "minimum_up_component": 0.8,
    }


def report(info):
    visuals = {
        module.LAYER: copy.deepcopy(info),
        "materials": ["MI_" + module.LAYER],
        "sections": [module.SECTION],
        "road": "132 triangles",
        "touge_gutter_surface_sha256": info["surface_sha256"],
    }
    return {"stage": "test", "placement": place(), "cell": {"visuals": visuals}}


def test_matching_control_allows_only_registered_later_flank():
    info = receipt()
    r = report(info)
    visual = r["cell"]["visuals"]
    assert module.transition({}, 50) == 50
    assert module.signature({}) is None
    assert module.transition(visual, 125) == 132
    assert module._verify(info, r) == info
    digest = module.signature(visual)
    visual[module.flank.LAYER] = {
        "input_road": 132,
        "output_road": 189,
        "checked_after_wrap": True,
        "collision_changed": False,
    }
    visual["road"] = "189 triangles"
    assert module._verify(info, r) == info
    assert digest == module.signature(visual)
    visual[module.LAYER]["binary_sha256"] = "c" * 64
    assert digest != module.signature(visual)
    with pytest.raises(ValueError):
        module._verify(info, r)


@pytest.mark.parametrize(
    "fault",
    [
        "input_road",
        "output_road",
        "matched_parents",
        "placed_triangles",
        "strip_records",
        "added_triangles",
        "triangles",
        "wrapped_strip_records",
        "checked_after_wrap",
        "collision_changed",
        "material",
        "placement",
    ],
)
def test_bad_report(fault):
    info = receipt()
    r = report(info)
    visuals = r["cell"]["visuals"]
    if fault == "material":
        visuals["materials"][0] = "MI_touge_flank"
    elif fault == "placement":
        r["placement"]["tz"] += 0.002
    else:
        visuals[module.LAYER][fault] = {
            "wrapped_strip_records": 1,
            "checked_after_wrap": False,
            "collision_changed": True,
        }.get(fault, 99)
    with pytest.raises(ValueError):
        module._verify(info, r)


@pytest.mark.parametrize("carrier", ["gutterGround", "approachGround", "taperGround"])
@pytest.mark.parametrize("flanked", [False, True])
def test_runtime_order_and_dry_accounting(carrier, flanked):
    reference = receipt()
    text = f"""
    var glb = new Glb({carrier});
    RoadUv.Apply(ir, pl, cfg, road);
    var edgeStrips = edges?.Cut(
    r["touge_center_dashes"] = forkPaint.Transfer(
    """
    if flanked:
        text += """
        var flankFile = Path.Combine(ir.Dir, "render", "touge_flank.bin");
        var flank = new TougeFlank(flankFile, hash, pl, road, linings["RoadLine"].Section, 125);
        """
    text += """
    int terrainMat = Mat(ground, "terrain"), roadMat = Mat(ground, "road");
    var mats = new List<int> { 0, terrainMat, roadMat, postsMat, Mat("materials", "gates") };
    if (UvWrap.Apply(
    """
    if flanked:
        text += "flank.Finish();"
    text += 'r["sections"] = sectionNames;'
    updated = module.adapt(text, reference)
    assert (
        updated.index("forkPaint.Transfer(")
        < updated.index("new TougeVermilion(")
        < updated.index("UvWrap.Apply")
    )
    assert updated.index("UvWrap.Apply") < updated.index("vermilion.Finish(")
    if flanked:
        assert updated.index("new TougeVermilion(") < updated.index("new TougeFlank(")
        assert 'linings["RoadLine"].Section, 132);' in updated
        assert updated.index("flank.Finish();") < updated.index(
            "vermilion.Finish(true);"
        )
        with pytest.raises(ValueError, match="reference"):
            module.adapt(text.replace("125);", "126);"), reference)
    with pytest.raises(ValueError):
        module.adapt(updated, reference)


def test_new_helper_cannot_rewrite_shared_upstream(tmp_path, monkeypatch):
    source = module._helper()
    assert "internal sealed class TougeVermilion" in source
    assert "wrapped_strip_records" in source and "Digest(true)" in source
    target = tmp_path / "Visuals.cs"
    target.write_text("not a private mirror")
    with pytest.raises(ValueError):
        module.patch(target, receipt())
    assert target.read_text() == "not a private mirror"
    monkeypatch.setattr(module.flank, "HELPER", target)
    with pytest.raises(ValueError, match="Unreviewed"):
        module._helper()

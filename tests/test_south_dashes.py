"""Southern white transfer. Synthetic independent channels, no survey or builder required."""

import hashlib
import json
import sys
import tomllib
from pathlib import Path

import numpy as np
import pytest

from touge import paint_ir, visual_grid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import south_dashes as dash
finally:
    sys.path.pop(0)

SHA = "b" * 64
LIMITS = [[a, a + 4.6, a + 0.2, a + 4.8] for a in [7, 17, 27]]
PLACEMENT = {"cx": 0, "cz": 0, "tx": 6, "tz": 0, "dy": -15, "theta_deg": 0}
PINS = dict.fromkeys(
    ("reference_sha256", "report_sha256", "inputs_sha256", "proof_sha256"), SHA
)


def samples():
    s = np.arange(200) * 0.2
    photo = np.full(s.shape, 45.0)
    ratio = np.full(s.shape, 1.9)
    for a, b, c, d in LIMITS:
        photo[round(a * 5) : round(b * 5)] = 5
        ratio[round(c * 5) : round(d * 5)] = 1
    return {
        "lo": 0,
        "photo": photo,
        "ratio": ratio,
        "observed": np.ones_like(s, bool),
        "held_ratio": ratio.copy(),
        "held_s": s,
    }


def grid():
    s = np.arange(81) * 0.5
    x = np.repeat(s, 5)
    offset = np.tile([-1.2, -0.1, 0, 0.1, 1.2], len(s))
    v = np.column_stack([x, 16 + 0.03 * x - 0.01 * offset, -offset]).astype("<f4")
    f = visual_grid._faces(len(s), 5)
    white = np.isin((f % 5).min(axis=1), [1, 2])
    fit = {"xy": np.c_[s, np.zeros_like(s)], "s": s, "flags": np.ones(len(s), bool)}
    return fit, (v, f[~white], f[white]), (len(s), 5)


def observe(monkeypatch, data):
    fit, arrays, shape = grid()
    config = {"frame": "local", "band": [{"limits_m": LIMITS, "range_m": [0, 40]}]}
    monkeypatch.setattr(dash.dash_evidence, "profiles", lambda *args: (fit, data))
    windows = dash._observe(None, config, arrays, shape, np.zeros(2))
    v, _, p = arrays
    ids = [i for w in windows for i in w["faces"]]
    band = config["band"][0]
    band["evidence_sha256"] = dash._digest(windows)
    band["positions_sha256"] = hashlib.sha256(v[p[ids]].tobytes()).hexdigest()
    return config, windows, arrays, shape


@pytest.fixture
def registered(tmp_path, monkeypatch):
    config, _, arrays, shape = observe(monkeypatch, samples())
    _, f, p = arrays
    root = tmp_path / "routes"
    root.mkdir()
    band = config["band"][0]
    register = root / "sample.south-dashes.toml"
    register.write_text(
        'stage="sample"\nframe="local"\ncredit="synthetic"\n[[band]]\n'
        + "".join(f"{k} = {json.dumps(value)}\n" for k, value in band.items()),
        encoding="utf8",
    )
    stage = tmp_path / "sample"
    (stage / "render").mkdir(parents=True)
    meta = {
        "coordinates": {"origin": {"easting": 0, "northing": 0}},
        "validation": {"columns": shape[1]},
    }
    (stage / "stage.json").write_text(json.dumps(meta))
    (stage / "render/touge_surface.json").write_text(
        json.dumps({"road": {"retained_rows": shape[0]}})
    )
    prior = {
        "stage": "sample",
        "stage_sha256": dash.project.sha(stage / "stage.json"),
        "collision_sha256": SHA,
        "collision_changed": False,
        "surface_sha256": SHA,
        "layer": "touge_gutter",
        "sha256": SHA,
        "input_paint": len(p),
        "triangles": 1,
        "faces": [0],
        "open_interior_edges": 0,
        "paired_edges": paint_ir.verify_edges(np.vstack([f, p]), shape),
    }
    monkeypatch.setattr(dash, "ROOT", tmp_path)
    monkeypatch.setattr(dash.center_dashes, "check", lambda *args: (prior, arrays))
    info = dash.prepare(
        stage, stage, input_road=1000, placement=PLACEMENT, provenance=PINS
    )
    return stage, info, prior, arrays, shape


def test_late_transfer_preserves_row_caps_and_every_ordered_corner(registered):
    stage, info, prior, (v, f, p), shape = registered
    assert dash.check(stage) == info
    assert info["groups"] == 1 and info["dash_length_m"] == 12
    assert info["windows"][0]["caps_m"] == [7.5, 11.5]
    assert info["windows"][0]["flagged_samples"] > 0
    assert (
        info["added_vertices"]
        == info["added_triangles"]
        == info["open_interior_edges"]
        == 0
    )
    assert info["wrapped_removed_paint_records"] > info["removed_paint_records"] > 0
    asphalt, white = dash.fork_paint.partition(f, p, prior["faces"])
    out, rest = dash.read_surface(stage, v, asphalt, white)
    assert np.array_equal(out[: len(asphalt)], asphalt)
    assert np.array_equal(out[len(asphalt) :], p[info["source_faces"]])
    assert np.array_equal(
        rest, np.delete(p, sorted(prior["faces"] + info["source_faces"]), axis=0)
    )
    assert paint_ir.verify_edges(np.vstack([out, rest]), shape) == prior["paired_edges"]
    assert not set(prior["faces"]).intersection(info["source_faces"])
    assert (
        dash.summary(info)["windows"][0]["flagged_samples"]
        == info["windows"][0]["flagged_samples"]
    )


@pytest.mark.parametrize("issue", ["missing", "holdout", "photo", "intensity"])
def test_no_gap_from_silence_or_one_contradictory_channel(monkeypatch, issue):
    data = samples()
    if issue == "missing":
        data["observed"][45] = False
    if issue == "holdout":
        data["held_ratio"][37:57] = 1.9
    if issue == "photo":
        data["photo"][44] = 40
    if issue == "intensity":
        data["ratio"][44] = 1.75
    with pytest.raises(ValueError):
        observe(monkeypatch, data)


@pytest.mark.parametrize("edit", ["caps", "flag", "moved", "different_point", "width"])
def test_mask_rejects_shifted_or_notched_evidence(monkeypatch, edit):
    cfg, windows, (v, _, p), _ = observe(monkeypatch, samples())
    item = windows[1]
    if edit == "different_point":
        v[p[item["faces"][0], 0], 1] += 0.001
    elif edit == "moved":
        item["faces"][0] += 1
    elif edit == "flag":
        item["flagged_samples"] = 0
    elif edit == "caps":
        item["caps_m"][0] -= 1
        cfg["band"][0]["evidence_sha256"] = dash._digest(windows)
    else:
        item["widths_m"][0] = 0.12
        cfg["band"][0]["evidence_sha256"] = dash._digest(windows)
    with pytest.raises(ValueError):
        dash._reviewed(cfg, windows, v, p)


@pytest.mark.parametrize(
    "limits",
    [
        LIMITS[:2],
        LIMITS + LIMITS,
        [*LIMITS, [57, 61, 57, 61]],
        [*LIMITS, [37, 41, 38, 41]],
    ],
)
def test_no_phase_extrapolation_or_isolated_dashes(limits):
    with pytest.raises(ValueError):
        dash._sequences(limits)


@pytest.mark.parametrize("ids", [[3, 5], [4, 4], [2, 0], [-1, 2], [2, 8]])
def test_duplicate_prior_or_invalid_original_face(ids):
    with pytest.raises(ValueError):
        dash.remap(np.arange(24).reshape(-1, 3), [3], ids)


def test_preview_rejects_reordered_white_and_shifted_source(registered):
    stage, _, prior, (v, f, p), _ = registered
    a, w = dash.fork_paint.partition(f, p, prior["faces"])
    with pytest.raises(ValueError, match="preview"):
        dash.read_surface(stage, v, a, w[::-1])
    with pytest.raises(ValueError, match="preview"):
        dash.read_surface(stage, v + 0.01, a, w)


def test_stale_register_and_conflicting_stage(registered):
    stage, info, _, _, _ = registered
    with pytest.raises(ValueError, match="Missing southern"):
        dash.review(stage, {})
    with pytest.raises(ValueError, match="reference"):
        dash.prepare(stage, stage, input_road=1000, placement=PLACEMENT, provenance={})
    path = stage / dash.REGISTER
    data = json.loads(path.read_bytes())
    data["faces"] = [i + 1 for i in info["faces"]]
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Stale southern"):
        dash.check(stage)


def receipt(info):
    row = {
        k: info[k]
        for k in (
            "sha256",
            "input_road",
            "output_road",
            "input_paint",
            "output_paint",
            "triangles",
            "corners_sha256",
            "removed_paint_records",
            "wrapped_removed_paint_records",
        )
    }
    row.update(
        checked_corners=3 * info["input_paint"],
        checked_after_wrap=True,
        collision_changed=False,
        wrapped_road_records=2000,
        added_road_records=12,
        planar_fallbacks=0,
    )
    return {
        dash.LAYER: row,
        "touge_center_dashes": {"sha256": SHA},
        "touge_gutter_surface_sha256": SHA,
    }


def test_control_with_registered_downstream_white(registered):
    stage, info, *_ = registered
    visual = receipt(info)
    assert dash.review(stage, visual) == info
    assert dash.transition(visual, 1000) == info["output_road"]
    assert dash.paint(visual, info["input_paint"]) == info["output_paint"]
    assert dash.transition({}, 999) == 999 and dash.paint({}, 66) == 66
    with pytest.raises(ValueError):
        dash.paint(visual, info["input_paint"] + 1)
    with pytest.raises(ValueError):
        dash.transition(visual, 999)


@pytest.mark.parametrize(
    ("key", "bad"),
    [
        ("output_road", 500),
        ("planar_fallbacks", -1),
        ("checked_corners", 12),
        ("wrapped_removed_paint_records", 0),
        ("corners_sha256", "bad"),
        ("checked_after_wrap", False),
        ("collision_changed", True),
    ],
)
def test_report_requires_exact_ledger(registered, key, bad):
    visual = receipt(registered[1])
    visual[dash.LAYER][key] = bad
    with pytest.raises(ValueError):
        dash.transition(visual, 1000)


def hooks(approach, flank):
    text = """
var forkPath = Path.Combine(ir.Dir, "render", "touge_center_dashes.json");
if (prim.Material == "RoadLine") forkPaint.Observe(target, t / 3);
RoadUv.Apply(ir, pl, cfg, road);
var edgeStrips = edges?.Cut(
r["touge_center_dashes"] = forkPaint.Transfer(
"""
    if approach:
        text += 'r["touge_approach_paint"] = new JsonObject'
    if flank:
        text += """
var flankFile = Path.Combine(ir.Dir, "render", "touge_flank.bin");
new TougeFlank(linings["RoadLine"].Section, 1000);
"""
    return (
        text
        + """
int terrainMat = Mat(ground, "terrain"), roadMat = Mat(ground, "road");
if (UvWrap.Apply(
r["sections"] = sectionNames;
"""
    )


@pytest.mark.parametrize("approach", [False, True])
@pytest.mark.parametrize("flank", [False, True])
def test_adapter_observes_raw_and_moves_only_post_edge_faces(
    registered, approach, flank
):
    info = {**registered[1], "approach_sha256": SHA if approach else None}
    source = hooks(approach, flank)
    text = dash.adapt(source, info)
    assert (
        text.index("southPaint.Observe(")
        < text.index("edges?.Cut(")
        < text.index("forkPaint.Transfer(")
        < text.index("southPaint.Transfer(")
        < text.index("UvWrap.Apply(")
        < text.index("southPaint.Finish(")
    )
    if approach:
        assert text.index('r["touge_approach_paint"]') < text.index(
            "southPaint.Transfer("
        )
    if flank:
        assert text.index("southPaint.Transfer(") < text.index("new TougeFlank(")
        assert f'linings["RoadLine"].Section, {info["output_road"]});' in text
    for invalid in (
        source.replace("edges?.Cut(", "edges?.Skip("),
        text,
        source + "new TougeVermilion(",
        hooks(not approach, flank),
    ):
        with pytest.raises(ValueError):
            dash.adapt(invalid, info)


def test_helper_shares_the_original_checked_transfer():
    helper = dash._helper()
    assert "if (raw.Contains(face))" in helper
    assert "if (mask.Contains(i / 3))" in helper
    assert "seen.SetEquals(selected)" in helper
    assert "checked(3 * incoming)" in helper
    assert "Wrapped(paint) - Wrapped(rest)" in helper
    assert "TougeForkPaint" not in helper


def test_reviewed_southern_sequences_are_separate_from_previous_trial():
    cfg = tomllib.loads(
        (dash.ROOT / "routes/skyline.south-dashes.toml").read_text(encoding="utf8")
    )
    bands = cfg["band"]
    assert sum(dash._sequences(b["limits_m"]) for b in bands) == 27
    limits = [row for b in bands for row in b["limits_m"]]
    assert len(limits) == 211
    assert sum(11449 <= x[0] < 11574 for x in limits) == 7
    assert not any(
        8220 <= x[0] <= 8446 or 9947 <= x[0] <= 10009 or 12800 <= x[0] <= 13120
        for x in limits
    )


def test_exact_corner_and_wrap_proof_with_approach(registered, monkeypatch):
    _, base, _, _, _ = registered
    info = {
        **base,
        "approach_sha256": SHA,
        "input_paint": base["input_paint"] + 9,
        "output_paint": base["output_paint"] + 9,
    }
    visual = receipt(info)
    visual[dash.center_dashes.LAYER].update(
        input_paint=base["source_paint"],
        output_paint=base["input_paint"],
        triangles=1,
        output_road=base["input_road"],
        collision_changed=False,
    )
    visual[dash.APPROACH] = {
        "input_paint": base["input_paint"],
        "output_paint": info["input_paint"],
        "triangles": 9,
        "collision_changed": False,
        "sha256": SHA,
    }
    white = {
        "name": "terrain:lining_paint",
        "tile_m": 2,
        "triangles": info["output_paint"],
    }
    visual["native_ground"] = {"sections": [white]}
    report = {"stage": "sample", "placement": PLACEMENT, "cell": {"visuals": visual}}
    monkeypatch.setattr(
        dash.fork_paint,
        "final_road",
        lambda v, n: dash.transition(v, n) == info["output_road"],
    )
    assert dash.verify_info(info, report) == info
    visual[dash.APPROACH]["input_paint"] += 1
    with pytest.raises(ValueError):
        dash.verify_info(info, report)
    visual[dash.APPROACH]["input_paint"] -= 1
    for key, bad in (
        ("corners_sha256", "3" * 64),
        ("wrapped_removed_paint_records", info["wrapped_removed_paint_records"] + 1),
    ):
        row = visual[dash.LAYER]
        old = row[key]
        row[key] = bad
        with pytest.raises(ValueError):
            dash.verify_info(info, report)
        row[key] = old


def test_one_ring_includes_preserved_white_adjacency():
    _, (v, _, p), _ = grid()
    # Adjacent facets use the same vertex on either side of the wrap plane.
    mask = np.flatnonzero((v[p, 0] >= 7).all(1) & (v[p, 0] <= 12).all(1)).tolist()
    proof = dash._records(v, p, [0], mask, PLACEMENT)
    uv = ((v[p, 0] + np.float32(6)) * 100).astype("<f4") / np.float32(200)
    offsets = np.rint(uv.mean(axis=1) / 16).astype(int)
    keys = np.column_stack([p.ravel(), offsets.repeat(3)]).reshape(-1, 3, 2)
    before = keys[1:].reshape(-1, 2)
    after = np.delete(keys, [0, *mask], axis=0).reshape(-1, 2)
    assert proof["wrapped_removed_paint_records"] == len(
        np.unique(before, axis=0)
    ) - len(np.unique(after, axis=0))
    v[p[mask[2], 0], 1] += 0.01
    assert (
        proof["corners_sha256"]
        != dash._records(v, p, [0], mask, PLACEMENT)["corners_sha256"]
    )

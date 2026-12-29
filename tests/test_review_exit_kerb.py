"""Synthetic island, lane and terrain. No survey, package or installed game required."""

import sys
import tomllib
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from scripts import exit_kerb_demo as view
    from scripts import exit_kerb_geometry as cap
    from scripts import review_exit_kerb as review
finally:
    sys.path.pop(0)


@pytest.fixture
def cfg():
    return tomllib.loads(review.REGISTER.read_text("utf8"))


def box(index):
    x = index - 64
    return np.array(
        [
            [x, 10.0, 0],
            [x + 2.02, 10.0, 0],
            [x + 2.02, 10.0, 1.18],
            [x, 10.0, 1.18],
            [x, 10.0, 0],
        ]
    )


@pytest.fixture
def parts():
    return {j: box(j - j % 2)[: 2 if j % 2 else 5] for j in range(62, 68)}


@pytest.fixture
def panels(cfg, parts):
    return cap.positions(cfg, parts)


@pytest.fixture
def lane():
    station = np.arange(-4.0, 8.0, 0.2)
    grid = np.empty((len(station), 3, 3))
    grid[:, :, 0] = station[:, None]
    grid[:, :, 1] = 9.83
    grid[:, :, 2] = [4.48, 2.98, 1.48]
    return grid, station


def source(panel):
    floor = panel.top.copy()
    floor[:, :, 1] -= 0.019
    return floor


def test_top_coverage_and_hidden_base(cfg, parts, panels, lane):
    checks = cap.inspect_panels(panels, cfg, parts, lane[0])
    assert min(c["side_gap_m"] for c in checks) == pytest.approx(0.30)
    assert sum(c["sunk_edges"] for c in checks) == 32
    assert sum(c["closed_edges"] for c in checks) == 152
    for p in panels:
        stats = cap.check_ground(p, source(p))
        assert stats["control_mm"][0] < -20
        assert stats["trial_mm"] == pytest.approx([19, 19])
        assert stats["sunk_mm"] > 400
    assert max(item["max_stagger_mm"] for item in cap.joints(panels, parts[62])) < 1
    v, f = cap.new_mesh(panels, 7.0)
    assert v.shape == (244, 8) and f.shape == (224, 3)
    assert np.allclose(np.linalg.norm(v[:, 3:6], axis=1), 1)


@pytest.mark.parametrize(
    "row,col,change", [(2, 0, -1), (3, 2, 46), (1, 2, 12), (4, 6, 1)]
)
def test_growth_guard(cfg, parts, row, col, change):
    cfg["lift_mm"][row][col] = change
    with pytest.raises(ValueError, match="growth"):
        cap.positions(cfg, parts)


@pytest.mark.parametrize("key", ["degenerate", "gap", "winding", "uv", "footprint"])
def test_corrupt_display_guard(cfg, parts, panels, lane, key):
    p = panels[0]
    if key == "degenerate":
        p.faces[2, 1] = p.faces[2, 2]
    if key == "gap":
        p.pts[p.top_n, 1] -= 0.0005
    if key == "winding":
        p.faces[3] = p.faces[3, ::-1]
    if key == "uv":
        p.uv[0, 1] += 0.001
    if key == "footprint":
        p.pts[:, 2] += 0.001
    with pytest.raises(ValueError):
        cap.inspect_panels(panels, cfg, parts, lane[0])


def test_contact_holes_and_overlap(panels):
    p = panels[0]
    s = source(p)
    for broken in [s[1:], np.vstack((s, s[-1:]))]:
        with pytest.raises(ValueError, match="contact cells"):
            cap.check_ground(p, broken)


def test_local_intrusion_guard(panels):
    p = panels[1]
    s = source(p)
    s[:, :, 1] += 0.012
    with pytest.raises(ValueError, match="penetration"):
        cap.check_ground(p, s)


def test_excessive_gap_refused(panels):
    p = panels[0]
    s = source(p)
    s[(s[:, :, 0] > 1.99) & (s[:, :, 2] > 0.99), 1] -= 0.095
    with pytest.raises(ValueError, match="shoulder gap"):
        cap.check_ground(p, s)


def test_existing_high_gap_unchanged(panels):
    p = panels[0]
    s = source(p)
    s[s[:, :, 0] < 0.01, 1] -= 0.105
    result = cap.check_ground(p, s)
    assert result["control_mm"][1] == pytest.approx(124)
    assert result["trial_mm"][1] == pytest.approx(124)
    assert result["active_mm"] == pytest.approx(19)


def test_bad_joint_refused(parts, panels):
    panels[1].pts[:, 1] += 0.004
    with pytest.raises(ValueError, match="overlap"):
        cap.joints(panels, parts[62])


def test_bad_lane_refused(cfg, parts, panels, lane):
    lane[0][:, :, 2] -= 0.04
    with pytest.raises(ValueError, match="Pavement"):
        cap.inspect_panels(panels, cfg, parts, lane[0])


def test_registration_includes_individual_flights(panels, lane):
    rows = np.repeat([[3.0, 0.48, 10.037, 2.0, 10.0, 141.0]], 219, axis=0)
    rows[7:33, 5] = 142
    rows[33:, 5] = 143
    rows[52:, 3] = 1
    stats = cap.evidence(panels, rows, *lane)
    assert stats["ground"] == 52 and stats["unidentified"] == 167
    assert stats["trial_median_p95_mm"][0] < stats["control_median_p95_mm"][0]
    for bad in [
        rows[:-1],
        np.where(np.arange(6) == 5, 142.0, rows),
        rows + [0, 0, 0.05, 0, 0, 0],
    ]:
        with pytest.raises(ValueError):
            cap.evidence(panels, bad, *lane)


def synthetic_stage(parts):
    objects = {"templates": {}, "instances": []}

    def add(name, line, height, rotation=(0, 0, 0, 1)):
        strip = {
            "texture": "render/touge_plaza_kerb.dds",
            "height_m": height,
            "repeat_m": 1.8,
            "line": review.Rotation.from_quat(rotation).inv().apply(line),
        }
        objects["templates"][name] = {
            "decor": True,
            "bodies": [{"shapes": []}],
            "source": "Touge visual plaza proposal",
            "acr_strip": strip,
        }
        tr = {"position": [0, 0, 0], "rotation": rotation, "scale": [1, 1, 1]}
        objects["instances"].append({"id": name, "template": name, "transform": tr})

    add("before", np.zeros((96, 3)), 0.5)
    for n, p in parts.items():
        rotation = [-1.0, 0.0, 0.0, 1.0] if n % 2 else [0.0, 0.0, 0.0, 1.0]
        add(f"touge_plaza_{n:04d}", p, 1.18 if n % 2 else 0.56, rotation)
    add("after", np.zeros((571, 3)), 0.5)
    return {"objects": objects}


@pytest.mark.parametrize(
    "change",
    ["solid", "renamed", "duplicate", "shifted", "material", "omitted", "foot"],
)
def test_refuse_stale_parent(parts, change):
    stage = synthetic_stage(parts)
    obj = stage["objects"]
    item = next(i for i in obj["instances"] if i["id"] == "touge_plaza_0064")
    template = obj["templates"][item["template"]]
    median = {"omitted_templates": []}
    if change == "solid":
        template["bodies"][0]["shapes"].append("unexpected")
    elif change == "renamed":
        item["id"] = "renamed"
    elif change == "duplicate":
        obj["instances"].append(deepcopy(item))
    elif change == "shifted":
        item["transform"]["position"][2] = 0.10
    elif change == "material":
        template["acr_strip"]["texture"] = "new.dds"
    elif change == "omitted":
        median["omitted_templates"].append(item["id"])
    else:
        template["acr_strip"]["height_m"] = 0.54
    with pytest.raises(ValueError):
        review.registered(stage, median, 7.0)


def test_exact_replacement_and_protected_uv(parts, panels):
    _, old, prior, ranges = review.registered(
        synthetic_stage(parts), {"omitted_templates": []}, 7.0
    )
    assert ranges["touge_plaza_0064"] == [400, 16]
    xyz, uv = old
    verts = np.empty((80, 8), dtype="<f4")
    verts[:, :3] = xyz.reshape(20, 6, 3)[:, [0, 1, 2, 5]].reshape(80, 3)
    verts[:, 3:6] = 0
    verts[:, 6:] = uv.reshape(20, 6, 2)[:, [0, 1, 2, 5]].reshape(80, 2)
    # Distinct vertex ranges for the two windings, as in the local preview.
    ii = np.arange(0, 80, 4)[:, None]
    f = (ii + [0, 1, 2, 0, 2, 3]).reshape(-1, 3)
    for idx in range(10, 20):
        selected = xyz[2 * idx : 2 * idx + 2]
        vals = uv[2 * idx : 2 * idx + 2]
        verts[4 * idx : 4 * idx + 4, :3] = selected.reshape(6, 3)[[2, 1, 0, 3]]
        verts[4 * idx : 4 * idx + 4, 6:] = vals.reshape(6, 2)[[2, 1, 0, 3]]
    f[20:] = f[20:, ::-1]
    extra = np.zeros((3, 8), dtype="<f4")
    extra[:, :3] = prior[0]
    vertices = np.vstack((extra, verts))
    faces = np.vstack(([0, 1, 2], f + 3))
    patch = cap.new_mesh(panels, 7.0)
    pins = {"protected": cap.digest(extra), "candidate": cap.digest(patch[0][patch[1]])}
    result = cap.replace_material(vertices, faces, old, patch, pins)
    assert result["delta"] == 184 and result["unchanged"] == 1
    for k, columns in [(0, (0, 4, 7)), (3, (0, 7))]:
        for column in columns:
            changed = vertices.copy()
            changed[k, column] += 0.02
            with pytest.raises(ValueError):
                cap.replace_material(changed, faces, old, patch, pins)
    with pytest.raises(ValueError):
        cap.replace_material(vertices, np.vstack((faces, faces[1])), old, patch, pins)
    modified = patch[0].copy()
    modified[0, 7] += 0.01
    with pytest.raises(ValueError):
        cap.replace_material(vertices, faces, old, (modified, patch[1]), pins)


def test_opposing_surfaces_and_off_screen():
    pose = (np.zeros(3), np.eye(3))
    front = np.array([[-0.01, -0.01, 1], [0.01, -0.01, 1], [0, 0.01, 1.0]])
    scene = np.stack((front * 2, front, front * 0.01, front + [1, 0, 0]))
    face, depth = view.raster(scene, pose)
    assert face[270, 480] == 1 and depth[270, 480] == pytest.approx(1)
    assert set(np.unique(face)) == {-1, 1}


def test_lane_camera_and_margin():
    path = [[s, s, 0, 0, 3, 0, 0, s] for s in range(739, 770)]
    ride = {"path": path, "single_lane": [[740, 760]]}
    eye, basis = view.camera(ride, 754)
    assert np.allclose(eye, [754, 0, 1.4])
    assert np.allclose(basis @ basis.T, np.eye(3))
    with pytest.raises(ValueError):
        view.camera(ride, 765)


def test_estimate_rejects_over_budget():
    v = {
        "objects": {
            "strip:render/touge_plaza_kerb.dds": "40 triangles, render/touge_plaza_kerb.dds through a MIC"
        },
        "triangles_total": 2999999,
    }
    with pytest.raises(ValueError, match="budget"):
        review.accounting(v, {"original": 40, "delta": 184}, {})


def test_generated_report_is_standalone(cfg):
    proof = {
        "archive": 37,
        "fit": {
            "flights": {},
            "station_m": [757, 759],
            "ground": 52,
            "rise_iqr_mm": [0, 205, 0],
            "control_median_p95_mm": [35, 70],
            "trial_median_p95_mm": [13, 50],
        },
        "estimated_cost": {"projected": 1184, "control": 1000},
        "sections": {
            "display": [{"trial_mm": [10, 12]}],
            "collision": [{"active_mm": 90, "control_mm": [-18, 155]}],
        },
        "material": {"unchanged": 200, "delta": 184},
        "credit": cfg["credit"],
        "exposure_m2": 1.5,
    }
    img = np.full((48, 64), 3, dtype="u1")
    mask = np.zeros_like(img, bool)
    mask[25, 20] = True
    frames = {m: (img, img, mask, np.zeros_like(mask)) for m in view.CAMERAS}
    text = view.page(proof, frames, "<svg></svg>")
    parser = HTMLParser()
    parser.feed(text)
    parser.close()
    assert text.count('type="radio"') == len(frames) and text.count("checked>") == 2
    assert text.count('class="pair frame') == 4 and text.count("<svg") == 9
    assert all(k not in text for k in ["<script", "src=", "file://", "://", "<img"])
    assert "VIRTUAL SHIZUOKA" in text


def test_overlaps_count_only_exposed_ground(parts):
    vertices = np.array(
        [[-1.0, 10.02, -1.0], [5.0, 10.02, -1.0], [5.0, 10.02, 2.0], [-1.0, 10.02, 2.0]]
    )
    floor = vertices[[[0, 1, 2], [0, 2, 3]]]
    assert cap.overlap(parts, floor).area == pytest.approx(4.02 * 1.18)
    parts[66][:, 1] += 0.03
    assert cap.overlap(parts, floor).area == pytest.approx(2 * 1.18)
    parts[64][:, 1] += 0.03
    assert cap.overlap(parts, floor).is_empty


def test_displaced_camera_rejected():
    station = np.arange(730.0, 780.0)
    grid = np.zeros((len(station), 3, 3))
    grid[:, :, 0] = station[:, None]
    grid[:, :, 1] = 100.0
    ride = {
        "path": [[s, s, 0, 0, 3, 0, 0, s] for s in station],
        "single_lane": [[740, 760]],
        "origin": [100, 0, 100],
    }
    assert list(view.lane_positions(ride, grid, station)) == list(view.CAMERAS)
    grid[:, :, 1] += 0.003
    with pytest.raises(ValueError, match="Ride camera"):
        view.lane_positions(ride, grid, station)


def test_bad_mesh_filename(tmp_path):
    index = {"meshes": [{"name": "ground", "file": "../unknown.bin"}]}
    with pytest.raises(ValueError, match="local preview"):
        review.mesh(tmp_path, index, "ground")
    index["meshes"] *= 2
    with pytest.raises(ValueError, match="duplicate mesh"):
        review.mesh(tmp_path, index, "ground")
    with pytest.raises(ValueError, match="Local manifest"):
        review.local(tmp_path, "//server/path")

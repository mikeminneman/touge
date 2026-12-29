"""No private assets are required for course registration and split checks."""

import sys
import tomllib
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from integrations import island_finish as finish
    from integrations import skyline_preview
finally:
    sys.path.pop(0)


@pytest.fixture
def inputs():
    cfg, plan = [
        tomllib.loads((ROOT / "routes" / f"skyline.{name}.toml").read_text("utf8"))
        for name in ("island-finish", "island")
    ]
    anchor, basis = finish.island.frame(
        ROOT / "routes/skylines.geojson",
        plan,
        {
            "crs": "EPSG:6676",
            "easting": 43072.8238889594,
            "northing": -82134.17447920142,
        },
    )
    installed = finish.island.outline(plan)[1]
    signs = {
        "fixture": {
            "supports_xz": (
                np.array([[5.8, 3.4], [4.25, 5.61]]) @ basis + anchor
            ).tolist()
        }
    }
    return plan, installed, cfg, anchor, basis, signs


def test_registered_shell_is_closed_and_repeatable(inputs):
    v, uv, t, n, gap = finish._geometry(*inputs)
    assert len(v) == 1773 and n == 1468 and len(t) == 2852
    assert 0.002 < gap < 0.006
    assert len(uv) == len(v)
    second = finish._geometry(*inputs)
    assert all(
        np.array_equal(x, y) for x, y in zip((v, uv, t, n, gap), second, strict=True)
    )
    # Every top edge has two opposite incident faces after adding the skirt.
    edge = np.stack([t, np.roll(t, -1, axis=1)], axis=-1).reshape(-1, 2)
    top = np.max(t[:n])
    incident = {(int(i), int(j)) for i, j in edge}
    assert all((j, i) in incident for i, j in incident if max(i, j) <= top)
    f = finish.preview_mesh((v, uv, t), 907.927)
    assert len(f[1]) == 5704 and np.array_equal(f[1][len(t) :] - len(v), t[:, ::-1])


def test_no_weld_with_open_or_inverted_geometry(inputs):
    v, _, t, n, _ = finish._geometry(*inputs)
    xy = v[:, ::2].astype(float) * [1, -1]
    with pytest.raises(ValueError, match="turf"):
        finish._closed(xy, np.delete(t[:n], n // 2, axis=0))
    broken = t[:n].copy()
    broken[0] = broken[0, ::-1]
    with pytest.raises(ValueError, match="turf"):
        finish._closed(xy, broken)


@pytest.mark.parametrize("change", ["depth", "support", "number", "lip", "course"])
def test_refuse_unreviewed_shape(inputs, change):
    _, _, cfg, _, _, s = inputs
    if change == "depth":
        cfg["tuck_m"] = 0.04
    if change == "support":
        s["fixture"]["supports_xz"] = [[0, 0]]
    if change == "number":
        cfg["top_triangles"] += 1
    if change == "lip":
        cfg["tuck_m"] = 0.001
    if change == "course":
        cfg["course_range_m"][1] += 0.01
    with pytest.raises(ValueError, match="turf|Turf|island sign"):
        finish._geometry(*inputs)


def test_setback_selection_respects_whole_faces_and_protections():
    v = np.asarray(
        [
            [0.0, 2.0, 0.0],
            [1.0, 2.0, 0.0],
            [0.0, 2.0, 1.0],
            [1.0, 2.0, 1.0],
            [2.0, 2.0, 1.0],
            [2.0, 2.0, 0.0],
        ]
    )
    f = np.array([[0, 1, 2], [1, 3, 2], [3, 4, 1], [1, 4, 5]])
    groups = {"unresolved": {"faces": [1]}, "rim": {"faces": [3]}}
    pins = {k + "_sha256": finish._digest(v[f[g["faces"]]]) for k, g in groups.items()}
    cfg = dict(pins, faces=1, setback_sha256=finish._digest(v[f[:1]]))
    protected = [np.array([2])]
    args = (
        v,
        f,
        protected,
        groups,
        {"rim": list(sh.box(-0.2, -0.2, 1.1, 1.1).exterior.coords)},
        sh.box(0.3, -0.1, 1.0, 1.0),
        cfg,
        np.zeros(2),
        np.eye(2),
    )
    ids, area, total = finish._setback(*args)
    assert ids.tolist() == [0] and 0 < area < 0.5 and total == 3
    branch = {"branch_review": {"groups": groups}}
    assert finish._reviewed_groups(branch) == groups
    branch["slip_review"] = {"sections": [{"groups": {"rim": {"faces": [0]}}}]}
    held = finish._reviewed_groups(branch)
    assert held["rim"] == groups["rim"] and held["access_0_rim"]["faces"] == [0]
    with pytest.raises(ValueError, match="setback"):
        finish._setback(*args[:3], held, *args[4:])
    protected.append(np.array([1]))
    with pytest.raises(ValueError, match="unresolved"):
        finish._setback(*args)
    protected[-1] = np.array([0])
    with pytest.raises(ValueError, match="setback"):
        finish._setback(*args)


def fixture():
    info = {
        "grass": 5704,
        "input_grass": 4816,
        "vertices": 1773,
        "top": 1468,
        "setback": 123,
        "input_ground": 300,
        "ground": 177,
        "collision_changed": False,
        "approach_sha256": None,
    }
    for k in (
        "sha256",
        "binary_sha256",
        "surface_sha256",
        "stage_sha256",
        "grass_sha256",
        "kerb_sha256",
    ):
        info[k] = "a" * 64
    return info


def test_mask_and_geometry_budgets():
    info = fixture()
    visuals = {
        finish.LAYER: dict(info),
        "sections": [finish.SECTION],
        "materials": ["MI_strip_touge_island_kerb"],
        "objects": {
            "strip:" + finish.GRASS: f"5704 triangles, {finish.GRASS} through a MIC"
        },
    }
    finish._balance(info, visuals)
    for key in ("grass", "setback", "ground", "collision_changed", "surface_sha256"):
        with pytest.raises(ValueError, match="island finish"):
            finish._balance(info, {**visuals, finish.LAYER: {**info, key: None}})
    with pytest.raises(ValueError):
        finish._balance(info, {**visuals, "materials": ["wrong"]})


def test_optional_adapter_and_manifest_are_strict(tmp_path):
    info = fixture()
    text = f'''ApronHash(gutterGround) != "{info["surface_sha256"]}"
    var glb = new Glb(gutterGround);
    if (gutterMap != null) Array.Fill(gutterMap, -1);
    else target = pave ? apron : originalTarget;
    if (opt.Ground == "render") (terrain, r["ground"])
    new[] {{ terrain, road, apron, gutter }}
    AddStripSections(ir, objSecs, sections, mats, sectionNames, dr2, MatPath, Mat("object_materials", "concrete"), objRep);'''
    changed = finish.adapt(text, info)
    assert "islandFaces.Remove(t / 3)" in changed
    assert "islandRemaining != 177" in changed
    assert "objSecs[grassKey] = islandGrass" in changed
    for bad in ("", changed, text + text):
        with pytest.raises(ValueError):
            finish.adapt(bad, info)
    with pytest.raises(ValueError):
        finish.adapt(text, {**info, "setback": 121})
    assert skyline_preview.review_island_finish(tmp_path, {}, {}) is None
    with pytest.raises(ValueError):
        skyline_preview.review_island_finish(tmp_path, {"island_finish": True}, {})


def test_manifest_and_payload_cannot_be_rewritten(tmp_path, monkeypatch):
    (tmp_path / "render").mkdir()
    monkeypatch.setattr(
        finish, "_plan", lambda _: ({"faces": [7, 13]}, b"trial", None, None)
    )
    info = finish.prepare(tmp_path)
    assert info["sha256"] == finish.replay(tmp_path)[0]["sha256"]
    with pytest.raises(ValueError, match="Repeated"):
        finish.prepare(tmp_path)
    (tmp_path / "render" / finish.TIN).write_bytes(b"different")
    with pytest.raises(ValueError, match="Stale"):
        finish.replay(tmp_path)
    (tmp_path / "render" / finish.TIN).write_bytes(b"trial")
    (tmp_path / "render" / finish.MANIFEST).write_text('{"faces":[9,13]}')
    with pytest.raises(ValueError, match="Stale"):
        finish.replay(tmp_path)

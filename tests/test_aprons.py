"""Ground-only paving, immutable road seams and opt-in render checks."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest
import shapely as sh
from scipy.spatial import cKDTree

from touge import acr, aprons, project, terrain, terrain_ir, visual_grid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from integrations import apron, horizon_builder, render_builder
finally:
    sys.path.pop(0)


def ring():
    inner = np.array([[0, 0], [1, 0], [1, -1], [0, -1]], float)
    outer = inner * 9 + [-4, 4]
    x, z = np.vstack([inner, outer, (inner + outer) / 2]).T
    points = np.c_[x, 10 + x * 0.05, z].astype("<f4")
    grid = points[[[0, 3], [1, 2]]]
    faces = []
    for a, b in [(0, 8), (8, 4)]:
        for i in range(4):
            j = (i + 1) % 4
            faces.extend([[b + i, b + j, a + i], [a + i, b + j, a + j]])
    return points, np.asarray(faces, dtype="<u4"), grid


def test_conforming_refinement_retains_both_rims_and_original_planes():
    v, f, road = ring()
    edge = sh.LineString([[-3, 1], [4, 1]])
    points, triangles, report = aprons.refine(v, f, 8, [edge])
    np.testing.assert_array_equal(points[: len(v)], v)
    terrain_ir._check_tin(road, points, triangles, 4)
    assert report["added_vertices"] > 0
    assert report["max_height_error_m"] < 1e-5
    assert len(triangles) - len(f) == 2 * (len(points) - len(v))
    assert np.allclose(10 + points[:, 0] * 0.05, points[:, 1])
    with pytest.raises(ValueError, match="Unpaired"):
        aprons.refine(v, f[:-1], 8, [sh.LineString([[-3, 2], [-3, -2]])])
    moved = points.copy()
    moved[0, 1] += 0.03
    with pytest.raises(ValueError, match="attachment gap"):
        terrain_ir._check_tin(road, moved, triangles, 4)


@pytest.mark.parametrize("mask", range(8))
def test_subdivision_preserves_triangle_coverage_for_every_edge_pattern(mask):
    corners = np.array([[0, 0], [3, 0], [0, 2]])
    points = np.vstack([corners, (corners + np.roll(corners, -1, axis=0)) * 0.5])
    split = np.array([[i + 3 if mask & (1 << i) else -1 for i in range(3)]])
    faces, parents = aprons.subdivide(np.array([[0, 1, 2]]), split)
    parts = sh.polygons(points[faces])
    assert len(parts) == 1 + mask.bit_count() and not parents.any()
    assert sh.is_ccw(sh.get_exterior_ring(parts)).all()
    assert sh.area(parts).sum() == 3 and sh.union_all(parts).equals(sh.Polygon(corners))


def test_conservative_classification_retains_shadows_and_rejects_vertical_obstacles():
    ground = np.array([[i * 0.1, j * 0.1, 0] for i in range(11) for j in range(11)])
    tri = np.array([[[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]])

    def score(color=(140, 142, 133), raised=(), pts=ground):
        return aprons.classify(tri, np.array([color]), pts, np.array(raised))[0]

    assert score() == "supported"
    assert score((32, 78, 78)) == "shadow"
    assert score((65, 148, 50)) == "ortho_reject"
    assert score((0, 0, 0)) == "ortho_reject"
    assert score(raised=[[0.3, 0.3, 1]]) == "raised"
    assert score(pts=ground + [2, 0, 0]) == "no_ground"
    tri[0, 2, 2] = 0.20
    assert score() == "steep"


def test_roof_requires_both_sides_and_consistent_elevation():
    line = sh.LineString([[0, 0], [40, 0]])
    at = aprons.frame(line)
    points = np.array([[x, y, 42] for x in (7, 23) for y in (0, 0.1, -0.1, 0.2)], float)

    def probe(p):
        return aprons.under_roof(
            line,
            at,
            [10, 20],
            np.array([[15, 0, 42], [15, 0, 43]]),
            p,
            cKDTree(p[:, :2]),
        ).tolist()

    assert probe(points) == [True, False]
    assert probe(points[:4]) == [False, False]


def test_reviewed_blue_shadow_still_requires_ground_and_obstacle_checks():
    tri = np.array([[[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]])
    rgb = np.array([[31, 58, 76]])
    points = np.array([[i * 0.1, j * 0.1, 0] for i in range(11) for j in range(11)])

    def classify(ground=points, raised=(), **options):
        return aprons.classify(tri, rgb, ground, np.array(raised), **options)[0]

    assert classify() == "ortho_reject"
    assert classify(shadow_blue_excess=21) == "shadow"
    assert classify(points + [0, 0, 0.20], shadow_blue_excess=21) == "no_ground"
    assert classify(raised=[[0.3, 0.3, 1]], shadow_blue_excess=21) == "raised"
    with pytest.raises(ValueError, match="shadow range"):
        classify(shadow_blue_excess=99)


def test_north_toll_divider_is_continuously_reserved_between_measured_ends():
    _, at, areas = aprons.outlines(ROOT / "routes/skyline.aprons.toml")
    north = next(area for area in areas if area["id"] == "hakone-toll")
    cuts = sh.union_all([area for _, area in north["cuts"]])
    station = np.arange(715.5, 731.01, 0.25)
    offset = np.interp(station, [715.5, 731.0], [-2, -2.45])
    assert sh.contains_xy(cuts, *at(station, offset).T).all()
    for side in (-1, 1):
        assert not sh.contains_xy(cuts, *at(station, offset + side * 1.1).T).any()


def test_manual_outlines_follow_guide_and_stop_at_splits():
    _, at, areas = aprons.outlines(ROOT / "routes/skyline.aprons.toml")
    assert [x["id"] for x in areas] == ["hakone-toll", "kojiri", "hakonepass-toll"]
    assert all(x["cuts"] and x["bounds"].is_valid for x in areas)
    with pytest.raises(ValueError, match="limits"):
        aprons.polygon([[30, -1, 1], [10, -2, 3]], at, [0, 100])
    with pytest.raises(ValueError, match="limits"):
        aprons.polygon([[10, -1, 1], [30, -2, 16]], at, [0, 100])


def test_disconnected_flecks_cannot_link_across_one_point():
    faces = np.array([[0, 1, 2], [2, 1, 3], [3, 4, 5]])
    assert aprons.connected(faces, [1.7, 0.31, 1.5]).tolist() == [True, True, False]


def test_ortho_uses_source_cache_outside_repository(monkeypatch, tmp_path):
    work = tmp_path / "build"
    work.mkdir()
    monkeypatch.chdir(work)
    monkeypatch.setattr(aprons, "__file__", str(tmp_path / "src/touge/aprons.py"))
    path = tmp_path / "data/raw/2019/LP/Ortho/08/MF/70/08MF7047.zip"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"sample")
    monkeypatch.setattr(
        aprons.survey, "tiles", lambda _: {"08MF7047": sh.box(0, 0, 4, 4)}
    )

    def sample(paths, xy):
        assert paths == [path]
        return np.full((len(xy), 3), 88)

    monkeypatch.setattr(aprons.survey, "orthophoto", sample)
    inventory = {}
    rgb = aprons.photos(np.array([[1, 1], [2, 2]]), inventory)
    assert (rgb == 88).all() and inventory == {"08MF7047": project.sha(path)}


@pytest.mark.parametrize("compact", [False, True])
def test_reader_checks_surface_hashes_and_packing_preserves_road_and_paint(
    tmp_path, compact
):
    v, f, grid = ring()
    doc = {
        "meshes": [
            {"primitives": [{"material": i, "attributes": {}} for i in range(3)]}
        ],
        "materials": [{"name": acr.CODE}, {"name": "GRS+"}, {"name": "RoadLine"}],
        "buffers": [{}],
    }
    blob = visual_grid._encode(
        doc,
        v,
        f,
        terrain.perimeter(grid),
        np.array([[0, 1, 2]], "<u4"),
        np.array([[2, 3, 0]], "<u4"),
    )
    root = tmp_path / "render"
    root.mkdir()
    collision = tmp_path / "collision.glb"
    original = tmp_path / "stage.json"
    original.write_text("{}")
    collision.write_bytes(blob)
    src = root / "touge_surface.glb" if compact else collision
    if compact:
        src.write_bytes(blob)
    layer = root / apron.SURFACE
    points, tris, stats = aprons.refine(v, f, 8, [sh.LineString([[0, -2], [5, -2]])])
    apron.write_surface(src, layer, points, tris)
    assert collision.read_bytes() == blob
    for i, material in [(0, acr.CODE), (2, "RoadLine")]:
        old = terrain_ir._arrays(*apron.glb(src), i, material)
        new = terrain_ir._arrays(*apron.glb(layer), i, material)
        assert all(np.array_equal(a, b) for a, b in zip(old, new, strict=True))
    preview = root / "touge_apron.glb"
    preview.write_bytes(apron.preview(points, tris[:2]))
    info = {
        "enabled": True,
        "collision_changed": False,
        "source_faces": len(f),
        "refinement": stats,
        "triangles": 2,
        "faces": [0, 1],
        "surface": src.name,
        "surface_sha256": project.sha(src),
        "stage_sha256": project.sha(original),
        "collision_sha256": project.sha(collision),
        "outputs": {".glb": project.sha(preview)},
        "refined_sha256": project.sha(layer),
    }
    (root / "touge_apron.json").write_text(json.dumps(info))
    vertices, actual, ids = apron.read_surface(tmp_path)
    assert np.array_equal(vertices, points) and np.array_equal(actual, tris)
    assert ids.tolist() == [0, 1]
    layer.write_bytes(blob)
    with pytest.raises(ValueError, match="Stale"):
        apron.read_surface(tmp_path)


def test_adapter_rejects_shared_sources_and_disabled_projects(tmp_path):
    src = tmp_path / "Visuals.cs"
    src.write_text("unchanged")
    no_op = apron.prepare(tmp_path, tmp_path / "unconfigured")
    assert not no_op["enabled"]
    apron.patch(src, no_op)
    with pytest.raises(ValueError, match="private"):
        apron.patch(src, {"enabled": True})
    assert src.read_text() == "unchanged"


def test_report_requires_correct_visual_slot_count_and_surface(tmp_path):
    root = tmp_path / "render"
    root.mkdir()
    layer = root / apron.LAYER
    for path in [
        tmp_path / "collision.glb",
        tmp_path / "stage.json",
        root / apron.SURFACE,
        *(layer.with_suffix(ext) for ext in (".glb", ".geojson", ".dds")),
    ]:
        path.write_bytes(path.name.encode("ascii"))
    info = {
        "stage": "skyline",
        "collision_changed": False,
        "triangles": 2,
        "faces": [0, 1],
        "areas": [],
        "settings_sha256": project.sha(ROOT / "routes/skyline.aprons.toml"),
        "stage_sha256": project.sha(tmp_path / "stage.json"),
        "collision_sha256": project.sha(tmp_path / "collision.glb"),
        "surface_sha256": project.sha(tmp_path / "collision.glb"),
        "refined_sha256": project.sha(root / apron.SURFACE),
        "outputs": {
            ext: project.sha(layer.with_suffix(ext))
            for ext in (".glb", ".geojson", ".dds")
        },
    }
    layer.with_suffix(".json").write_text(json.dumps(info))
    visuals = {
        "sections": [apron.SECTION],
        "materials": ["MI_touge_apron"],
        "touge_apron_sha256": project.sha(layer.with_suffix(".json")),
        "touge_apron_surface_sha256": info["refined_sha256"],
        "touge_apron_triangles": 2,
    }
    report = {"stage": "skyline", "cell": {"visuals": visuals}}
    assert apron.verify(tmp_path, report)["triangles"] == 2
    for key, bad in [
        ("touge_apron_triangles", 1),
        ("materials", ["MI_posts"]),
        ("touge_apron_surface_sha256", "0" * 64),
    ]:
        with pytest.raises(ValueError, match="Missing apron"):
            apron.verify(
                tmp_path,
                {"stage": "skyline", "cell": {"visuals": {**visuals, key: bad}}},
            )
    (tmp_path / "collision.glb").write_bytes(b"altered")
    with pytest.raises(ValueError, match="Stale"):
        apron.verify(tmp_path, report)


@pytest.mark.parametrize("compact", [False, True])
def test_private_hooks_bind_only_to_selected_render_grid(compact):
    path = ROOT / ".work/acr/ACRMapGenerator/builder/tools/acr-ref/Visuals.cs"
    if not path.is_file():
        pytest.skip("Optional local ACRMapGenerator sources absent")
    text = horizon_builder.adapt(path.read_text(encoding="utf8"))
    if compact:
        text = render_builder.adapt(text, "a" * 64, "b" * 64)
    info = {
        "surface": "touge_surface.glb" if compact else "collision.glb",
        "triangles": 12,
        "sha256": "c" * 64,
        "surface_sha256": "a" * 64,
        "outputs": {".dds": "d" * 64},
        "refined_sha256": "f" * 64,
        "collision_changed": False,
    }
    updated = apron.adapt(text, info)
    assert updated.count("new Glb(apronGround)") == 1
    assert 'prim.Material == "GRS+"' in updated
    assert "apronFaces.Remove(t / 3)" in updated
    with pytest.raises(ValueError, match="different surface"):
        apron.adapt(updated, info)

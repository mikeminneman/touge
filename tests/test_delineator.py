"""Procedural appearance trials retain the registered safety envelope."""

import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from integrations import delineator, marker_builder, skyline_preview
    from scripts import stage_recipe
finally:
    sys.path.pop(0)


def markers():
    # Positive south at the first pair, positive east at the second.
    gates = [
        {"left": [4, 98, 0], "right": [-4, 98, 0]},
        {"left": [12, 99, 6], "right": [12, 99, 14]},
    ]
    positions = [[4.17, 98, 0], [-4.17, 98, 0], [12, 99, 5.83], [12, 99, 14.17]]
    return {"gates": gates}, {
        "posts": [{"gate": i // 2, "position": p} for i, p in enumerate(positions)]
    }


def test_direction_lid_clearance_and_triangle_budget(tmp_path):
    stage, plan = markers()
    pts, faces, uv = delineator.preview(stage, plan, 90)
    assert pts.shape == (80, 3) and faces.shape == (40, 3)
    roots = np.array([[4.17, 0, 8], [-4.17, 0, 8], [12, -5.83, 9], [12, -14.17, 9]])
    rel = pts.reshape(4, 20, 3) - roots[:, None]
    assert np.allclose(rel.mean(axis=1)[:, :2], 0)
    assert np.all(np.linalg.norm(rel[:, :, :2], axis=2) < 0.058)
    assert np.allclose(rel[:, :, 2].min(axis=1), -0.3)
    assert np.allclose(rel[:, :, 2].max(axis=1), 1.2)
    tri = pts[faces]
    normals = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    normals = normals.reshape(4, 10, 3)
    assert np.allclose(normals[:, 0], [0, 0, 1])
    assert np.allclose(normals[:2, 2], [0, 1, 0])
    assert np.allclose(normals[2:, 2], [-1, 0, 0])
    centers = tri.mean(axis=1).reshape(4, 10, 3)
    assert np.all(
        (normals * (centers - roots[:, None, :] - [0, 0, 0.45])).sum(axis=2) > 0.034
    )
    assert np.all(
        (uv.reshape(4, 5, 4, 2)[:, :, :, 0] < 0.5).all(axis=-1)
        == [False, True, False, False, False]
    )
    items = []
    skyline_preview.save(
        tmp_path, None, items, "touge_delineator", "post", pts, faces, uv
    )
    assert items[0]["indices"] == 120
    with Image.open(tmp_path / items[0]["texture"]) as texture:
        assert np.array_equal(np.asarray(texture), delineator.atlas()[:, :, :3])
    stage["gates"][1]["right"] = stage["gates"][1]["left"]
    with pytest.raises(ValueError, match="gate"):
        delineator.preview(stage, plan, 90)


def test_no_lens_on_cap_or_side_and_no_emission():
    pixels = delineator.atlas()
    assert np.array_equal(pixels, delineator.atlas())
    assert pixels.shape == (256, 64, 4)
    assert np.all(pixels[:, :, 3] == 255)
    assert pixels[23, 15, 0] > pixels[23, 47, 0] > pixels[23, 9, 0]
    assert pixels[165, 47, 0] > pixels[234, 47, 0]
    levels = list(delineator.levels())
    assert [x.shape[:2] for x in levels] == [
        (256, 64),
        (128, 32),
        (64, 16),
        (32, 8),
        (16, 4),
    ]
    assert sum(x.size // 8 for x in levels) == 10912


def test_existing_clearance_volume_and_material_required():
    spec = delineator.finish()
    vis = {
        "edge_posts": 502,
        "sections": ["dummy", "terrain", "road", "posts"],
        "materials": ["a", "b", "c", "MI_posts"],
        "touge_post_width_m": 0.15,
    }
    assert delineator.manifest({}, vis) is None
    run = {
        "marker_finish": True,
        "markers": "plan.json",
        "marker_finish_sha256": spec["sha256"],
    }
    with pytest.raises(ValueError):
        delineator.manifest(run, vis)
    vis[delineator.TAG] = spec
    assert delineator.manifest(run, vis) == spec
    for extra in [
        {"edge_posts": 0},
        {"materials": []},
        {"touge_post_width_m": 0.09},
        {"sections": ["posts"]},
        {delineator.TAG: {**spec, "depth_m": 0.08}},
    ]:
        with pytest.raises(ValueError, match="marker finish"):
            delineator.manifest(run, {**vis, **extra})
    for extra in [
        {"marker_finish": False},
        {"marker_finish_sha256": "0" * 64},
        {"markers": None},
    ]:
        with pytest.raises(ValueError):
            delineator.manifest({**run, **extra}, vis)


def test_recipe_requirements_and_no_change_by_default():
    assert stage_recipe._options({"slim_markers": True}) == {"SlimMarkers": None}
    assert stage_recipe._options({"slim_markers": True, "marker_finish": True}) == {
        "SlimMarkers": None,
        "MarkerFinish": None,
    }
    with pytest.raises(ValueError, match="slim_markers"):
        stage_recipe._options({"marker_finish": True})
    with pytest.raises(ValueError, match="slim marker placement"):
        delineator.adapt("")
    with pytest.raises(ValueError, match="finish hook"):
        delineator.adapt("pl.ToUe(TougeMarkers[" * 2)


def test_pinned_builder_keeps_location_checks_and_verifies_face_uv(tmp_path):
    upstream = ROOT / ".work/acr/ACRMapGenerator/builder/tools/acr-ref/Visuals.cs"
    if not upstream.is_file():
        pytest.skip("Optional local ACRMapGenerator sources absent")
    src = marker_builder.horizon_builder.adapt(upstream.read_text("utf8"))
    posts = [{"edge": [4, 98, 0], "position": [4.17, 98, 0]}]
    old = marker_builder.adapt(src, posts, "a" * 64, [[1, 2, 3]])
    test = tmp_path / "Visuals.cs"
    test.write_text(old, "utf8")
    delineator.patch(tmp_path / "app.csproj")
    new = test.read_text("utf8")
    assert new.count("pl.ToUe(TougeMarkers[") == 2
    assert new.count("if (TougeOpenings.Contains(") == 2
    assert new.count("TougeMarker(") == 2 and "AddBox(posts," not in new
    assert 'dr2.Mic("posts"' in new and "TougeCheckMarkers(posts," in new
    assert "count != TougeMarkers.Count" in new and "isPosts ? 0" in new
    assert "Touge marker inside road corridor" in new and "worst < 1" in new
    assert (tmp_path / "TougeMarker.cs").read_bytes() == delineator.HELPER.read_bytes()
    for altered in [
        new,
        old.replace("var posts = secs[3];", ""),
        old + "var posts = secs[3];",
    ]:
        with pytest.raises(ValueError, match="finish hook"):
            delineator.adapt(altered)

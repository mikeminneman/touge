"""Local apron extension must preserve shared edges, registrations and evidence."""

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

from touge import acr, aprons, project

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import branch_apron as branch
finally:
    sys.path.pop(0)

FRAME = np.zeros(2), np.array([[1.0, 0], [0, -1.0]])


def surface():
    x, y = np.meshgrid(np.arange(5.0), np.arange(4.0))
    v = np.c_[x.ravel(), (850.0 + x * 0.02 + y * 0.04).ravel(), -y.ravel()].astype(
        "<f4"
    )
    f = []
    for i in range(3):
        for j in range(4):
            p = i * 5 + j
            f.extend([[p, p + 1, p + 6], [p, p + 6, p + 5]])
    return v, np.array(f, dtype=np.int32)


def boundary(f):
    edges = np.stack([f, np.roll(f, -1, axis=1)], axis=-1).reshape(-1, 2)
    counts = Counter(map(tuple, edges))
    assert max(counts.values()) == 1
    return {(a, b) for a, b in counts if (b, a) not in counts}


def test_shared_cuts_change_neither_rim_nor_previous_paving():
    p, f = surface()
    paved = np.array([0, 1])
    mask = sh.box(0.4, 0.3, 3.7, 2.8)
    v, g, rows, error = branch._refine(p, f, paved, mask, FRAME)
    assert len(g) > len(f)
    assert len(g) - len(f) == 2 * (len(v) - len(p))
    np.testing.assert_array_equal(g[paved], f[paved])
    np.testing.assert_array_equal(v[: len(p)], p)
    assert boundary(g) == boundary(f)
    acr._check_faces(v, g)
    assert error < 0.001
    np.testing.assert_allclose(
        v[:, 1], 850 + v[:, 0] * 0.02 - v[:, 2] * 0.04, atol=0.0002, rtol=0
    )
    again = branch._refine(p, f, paved, mask, FRAME)
    for a, b in zip((v, g, rows), again[:3], strict=True):
        np.testing.assert_array_equal(a, b)
    assert branch._contact(v[g].astype(float), p[f].astype(float)) < 0.001


def test_face_digest_survives_reindexing_only():
    p, f = surface()

    def fingerprint(points, faces):
        return branch._candidates(
            points, faces, np.arange(len(faces)), [], sh.box(-1, -1, 5, 4), FRAME
        )[2]

    ref = fingerprint(p, f)
    assert fingerprint(p, f[::-1]) == ref
    assert fingerprint(p, f[:, ::-1]) != ref
    p[2, 1] += 0.01
    assert fingerprint(p, f) != ref


def test_crossed_diagonals_catch_hidden_mismatch_despite_identical_corners():
    # Both triangulations use the identical vertices. At the centre, only
    # the diagonal from the raised corner carries that height.
    p = np.array(
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.24, -1.0], [0.0, 0.0, -1.0]]
    )
    a = np.array([[0, 1, 2], [2, 3, 0]])
    b = np.array([[0, 1, 3], [3, 1, 2]])
    with pytest.raises(ValueError, match="height mismatch"):
        branch._contact(p[a], p[b])
    p[2, 1] = 0.12
    assert branch._contact(p[a], p[b]) == pytest.approx(0.06)
    with pytest.raises(ValueError, match="collision coverage"):
        branch._contact(p[a], p[b[:1]])
    with pytest.raises(ValueError, match="collision coverage"):
        branch._contact(p[a], p[b[[0, 1, 1]]])


def test_link_requires_a_shared_edge():
    faces = np.array([[0, 1, 2], [1, 3, 2], [2, 3, 4], [4, 5, 6], [7, 8, 9]])
    assert branch._linked(faces, np.array([0]), np.arange(1, 5)).tolist() == [
        True,
        True,
        False,
        False,
    ]
    with pytest.raises(ValueError, match="Non-manifold"):
        branch._linked(np.vstack([faces, [1, 2, 7]]), np.array([0]), np.array([1, 5]))


def evidence():
    cfg = {
        "mobile": {"indices": [1], "faces": 1, "radius_m": 0.06, "residual_m": 0.078}
    }
    shape = sh.box(0, 0, 1, 1)
    lip = sh.box(0, 0, 1.1, 1)
    polys = np.array(
        [sh.box(1.2 + 0.1 * i, 0.2, 1.28 + 0.1 * i, 0.3) for i in range(5)]
    )
    polys[3] = sh.box(1.02, 0.2, 1.05, 0.3)
    status = np.array(["supported", "ortho_reject", "raised", "supported", "no_ground"])
    low = np.array([True, False, True, True, True])
    return status, low, polys, lip, shape, cfg


def test_no_silent_promotion_of_mixed_or_setback_faces():
    assert branch._roles(*evidence()).tolist() == [
        "survey",
        "mobile",
        "mixed",
        "setback",
        "unresolved",
    ]


@pytest.mark.parametrize(
    "change",
    [
        {"indices": [-1]},
        {"indices": [5]},
        {"indices": [1, 1], "faces": 2},
        {"radius_m": 0.071},
        {"residual_m": 0.101},
        {"indices": [0]},
        {"indices": [3]},
    ],
)
def test_bad_mobile_support_is_rejected(change):
    args = evidence()
    args[-1]["mobile"].update(change)
    with pytest.raises(ValueError, match="mobile"):
        branch._roles(*args)


def test_road_overlap_and_unlinked_faces_are_retained_as_warnings():
    status, low, polys, lip, shape, cfg = evidence()
    faces = np.array([[0, 1, 2], [1, 3, 2], [2, 3, 4], [3, 4, 5], [4, 5, 6], [6, 7, 8]])
    rim = np.array([False, False, True, False, False])
    roles = np.array(["survey", "mobile", "rim", "detached", "unresolved"], dtype="S12")
    cfg.update(max_area_m2=1.0, roles_sha256=branch.apron_review._hash(roles))
    args = (
        cfg,
        polys,
        np.arange(1, 6),
        faces,
        np.array([0]),
        status,
        low,
        lip,
        shape,
        rim,
    )
    add, groups, gap = branch._decide(*args)
    assert add.tolist() == [1, 2]
    assert groups["rim"]["faces"] == [3] and groups["rim"]["status"] == {"raised": 1}
    assert groups["detached"]["faces"] == [4]
    assert gap == pytest.approx(0.2)
    cfg["roles_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="Unreviewed"):
        branch._decide(*args)


def test_registered_support_and_frame_guards(monkeypatch):
    root = branch.apron.ROOT / "routes"
    path = root / "skyline.branch.toml"
    cfg = aprons.read(path)
    plan = aprons.read(root / "skyline.island.toml")
    _, installed = branch.island.outline(plan)
    prior = aprons.read(root / "skyline.apron-review.toml")
    stage = {
        "id": "skyline",
        "validation": {
            "fixtures": {
                "enabled": True,
                "collision": False,
                "source_sha256": cfg["fixtures_sha256"],
            },
            "island": {
                "footprint_xz": (sh.get_coordinates(installed) * [1, -1]).tolist(),
                "supports": {
                    "K4": {"supports_xz": [[5.6, -3.5]]},
                    "K5": {"supports_xz": [[4.2, -5.6]]},
                },
            },
        },
    }
    monkeypatch.setattr(
        branch.apron_review,
        "_registered",
        lambda *_: (
            prior,
            project.sha(root / "skyline.apron-review.toml"),
            np.zeros(2),
            np.zeros(2),
            np.eye(2),
            {},
            plan,
        ),
    )
    assert branch._registered(stage)[1] == project.sha(path)
    stage["validation"]["island"]["supports"]["K5"]["supports_xz"] = [[999, 4]]
    with pytest.raises(ValueError, match="displaced"):
        branch._registered(stage)
    prior["frame"] = "stale"
    with pytest.raises(ValueError, match="Unregistered"):
        branch._registered(stage)


def test_changed_lp_source_stops_before_geometry(tmp_path, monkeypatch):
    monkeypatch.setattr(branch.apron, "ROOT", tmp_path)
    tile = tmp_path / "data/raw/2019/LP/Ground/08/MF/80/08MF8048.zip"
    tile.parent.mkdir(parents=True)
    tile.write_bytes(b"changed")
    with pytest.raises(ValueError, match="Stale LP"):
        branch._sources(None, {"lp": {"08MF8048": "stale"}}, tmp_path)


def test_map_withholds_every_rejected_role():
    points, faces = surface()
    groups = {role: {"faces": [i], "m2": 0.5} for i, role in enumerate(branch.ROLES)}
    features = branch._features(groups, points, faces, np.zeros(2), "site")
    labels = {
        f["properties"]["role"]: f["properties"]["display_paving"] for f in features
    }
    assert {role for role, used in labels.items() if not used} == {
        "branch_rim",
        "branch_detached",
        "branch_unresolved",
    }
    assert len(labels) == len(groups)


@pytest.mark.parametrize(
    "change", ["preview", "metadata", "gutter", "repeat", "surface"]
)
def test_prepare_rejects_stale_or_out_of_order_input(tmp_path, monkeypatch, change):
    monkeypatch.setattr(branch.apron, "ROOT", tmp_path)
    render = tmp_path / "render"
    for folder in (render, tmp_path / "routes", tmp_path / "junctions"):
        folder.mkdir()
    cfg = {"area": "square", "review_sha256": "review"}
    monkeypatch.setattr(
        branch, "_registered", lambda *_: (cfg, "settings", *([None] * 7))
    )
    stage = tmp_path / "stage.json"
    stage.write_text('{"id":"test"}')
    cloud = tmp_path / "junctions/cloud.npz"
    cloud.write_bytes(b"cloud")
    source = tmp_path / "routes/test.aprons.toml"
    source.write_text("area='square'")
    layer = render / branch.apron.LAYER
    preview = layer.with_suffix(".glb")
    preview.write_bytes(b"preview")
    collision = tmp_path / "collision.glb"
    collision.write_bytes(b"surface")
    surface = render / branch.apron.SURFACE
    surface.write_bytes(b"refined")
    saved = {
        "material_review": {"area": "square", "settings_sha256": "review"},
        "settings_sha256": project.sha(source),
        "ground_sha256": project.sha(cloud),
        "outputs": {".glb": project.sha(preview)},
        "enabled": True,
        "collision_changed": False,
        "surface": collision.name,
        "surface_sha256": project.sha(collision),
        "stage_sha256": project.sha(stage),
        "collision_sha256": project.sha(collision),
        "refined_sha256": project.sha(surface),
    }
    if change == "repeat":
        saved["branch_review"] = {}
    path = layer.with_suffix(".json")
    path.write_text(json.dumps(saved))
    info = {**saved, "sha256": project.sha(path)}
    if change == "preview":
        preview.write_bytes(b"changed")
    if change == "metadata":
        info["sha256"] = "changed"
    if change == "gutter":
        (render / "touge_gutter.json").write_text("{}")
    message = "intact reviewed apron"
    if change == "surface":
        monkeypatch.setattr(branch.apron_edges, "verify", lambda *_: None)
        monkeypatch.setattr(branch.apron, "surface", lambda *_: (None, None, None))
        surface.write_bytes(b"changed")
        message = "Stale apron display surface"
    with pytest.raises(ValueError, match=message):
        branch.prepare(tmp_path, tmp_path, info)
    assert json.loads(path.read_bytes()) == saved

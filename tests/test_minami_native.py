"""Synthetic wet-stage replay. No installed assets or generator required."""

import hashlib
import json
import math
import sys
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path.cwd())]
try:
    from integrations import minami_native as group
    from integrations import minami_plan
finally:
    del sys.path[:2]

native = group.native
BIRCH = native.STAND_TEMPLATE
GRASS = native.PALETTE[0][0]
SHORT = "acrmg_decor_blackpine03"
TALL = "acrmg_decor_blackpine06"
ORIGIN = [45000.25, -82000.75, 902.25]
FOLDER = Path(__file__).resolve().parents[1]


def _write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf8")


def _hash(blob):
    return hashlib.sha256(blob).hexdigest()


def _quat(yaw):
    # Independent axis/angle equivalent of the pinned generator.
    y = math.sqrt(max(0, (1 - math.cos(yaw)) / 2))
    w = math.copysign(math.sqrt(max(0, (1 + math.cos(yaw)) / 2)), math.sin(yaw))
    if w < -0.5:
        y, w = -y, -w
    return [0.0, round(y, 6), 0.0, round(w, 6)]


def _template(key, source, shapes, mesh, *, decor):
    assert source == group.SOURCE and not shapes and decor
    t = group._template(key)
    assert t["acr_render"] == mesh
    return t


def _game_mesh(path):
    return {
        "mesh": path,
        "material": None,
        "lod": 0,
        "transform": {
            "position": [0.0, 0.0, 0.0],
            "rotation": [0.0, 0.0, 0.0, 1.0],
            "scale": None,
            "matrix": None,
        },
    }


IR = SimpleNamespace(yaw_quat=_quat, template=_template, game_mesh=_game_mesh)


def _write_proxies(target, meshes):
    # Byte identity here includes order, dimensions and triangle count.
    _write(target, [(name, mesh[0], len(mesh[2])) for name, mesh in meshes.items()])


def _catalog():
    result = {
        p.name: SimpleNamespace(
            path=p.path, height=p.top, hx=p.hx, hy=p.hy, tris=p.triangles
        )
        for p in group.PINES.values()
    }
    result["Silverbirch11"] = SimpleNamespace(path=native.STAND_MESH)
    return result


def _rows():
    for i in range(16):
        key = TALL if i < 11 else SHORT
        pine = group.PINES[key]
        x, y, z = 5.0 + 8 * i, -32.25, 1.05555555 + i
        scale = 0.63
        yield {
            "id": f"minami_{i:016x}",
            "template": key,
            "position": [x, y, z],
            "scale": scale,
            "height": pine.top * scale,
            "radius": max(pine.hx, pine.hy) * scale,
            "guard": [
                x,
                y,
                z - 0.6,
                z + scale * pine.top + 0.7,
                pine.radial * scale + 0.2,
            ],
        }


@pytest.fixture
def wet(monkeypatch):
    # Mock only the reader's independent survey proofs. The attachment still
    # checks the document hash, placements, guards, costs and live prior files.
    monkeypatch.setattr(minami_plan, "read_plan", lambda doc: doc["plan"])
    catalog = _catalog()
    monkeypatch.setattr(group, "_exporters", lambda: (catalog, _write_proxies, IR))
    monkeypatch.setattr(
        group.trees, "_proxy", lambda mesh: (mesh.path, None, range(40), None)
    )
    monkeypatch.setattr(native, "_proxy", lambda kind: (kind, None, range(80), None))
    with TemporaryDirectory(dir=FOLDER) as temp:
        root = Path(temp)
        (root / "render").mkdir()
        companion, parent = root / "companion.json", root / "parent.json"
        meta = {}
        obj = {
            "templates": {
                BIRCH: {
                    "decor": True,
                    "acr_render": _game_mesh(native.STAND_MESH),
                    "bodies": [{"shapes": []}],
                },
                "strip": {"acr_strip": {"texture": "locked"}},
                GRASS: {
                    "decor": True,
                    "acr_render": _game_mesh(native.REFERENCES[GRASS][0]),
                },
            },
            "render": {"file": group.GLB, "prototypes": 2, "triangles": 120},
            "instances": [
                {"id": "existing", "template": BIRCH},
                {"id": "strip", "template": "strip"},
            ],
            "instances_total": 1442,
            "instances_in_corridor": 1442,
            "scenery": {"ground_cover": 1417},
        }
        stage = {
            "objects": obj,
            "id": "skyline",
            "validation": meta,
            "sources": {"attribution": ["old"]},
            "gates": [{"crossing": [0, ORIGIN[2], 0]}],
            "coordinates": {
                "origin": {
                    "crs": "EPSG:6676",
                    "easting": ORIGIN[0],
                    "northing": ORIGIN[1],
                }
            },
        }
        for key in native.INPUTS:
            (root / key).write_bytes(key.encode())
        meshes = group._proxies(obj, catalog)
        _write_proxies(root / group.GLB, {BIRCH: meshes[BIRCH]})
        inputs = {k: group.sha(root / k) for k in native.INPUTS}
        _write_proxies(root / group.GLB, meshes)
        sites = [[float(i), 0.0, 2.0, 0.42, 0.35, 0, i, 0, 0] for i in range(1417)]
        stems = [
            {
                "position": [-float(i), 1.0, 2.0],
                "scale": 0.7,
                "support_fraction": 1.0,
                "pavement_margin_m": 8.0,
                "min_peak_distance_m": 9.0,
                "radius_m": 1.8,
                "envelope_m": 3.0,
            }
            for i in range(24)
        ]
        common = {
            "project": "skyline",
            "origin": ORIGIN,
            "frame": "locked",
            "inputs": inputs,
            "preview_sha256": "a" * 64,
        }
        details = {
            "templates": {GRASS: 1417},
            "lod0_triangles": 1417 * 97,
            "site_id": native.SITE_ID,
            "surface_sha256": "1" * 64,
            "apron_sha256": "2" * 64,
            "gutter_sha256": "4" * 64,
            "approach_sha256": "5" * 64,
            "tapered_surface_sha256": "6" * 64,
            "profile": "lean",
            "tall": True,
            "proposals_sha256": "3" * 64,
        }
        p = dict(
            **common,
            **details,
            axes="ENU",
            sites=sites,
            stand={
                "stats": {"added": 24, "lod0_triangles": 24 * 1280},
                "template": BIRCH,
                "stems": stems,
                "source_sha256": "a" * 64,
            },
        )
        obj["instances"].extend(native._attach_stand(stage, p, IR))
        plants = [
            native._instance(
                site, ORIGIN[2], GRASS, native.fit(site, True)[1], IR, stable_sites=True
            )
            for site in sites
        ]
        obj["instances"].extend(plants)
        meta["native_cover"] = dict(
            **details,
            instances=len(plants),
            instances_sha256=native.digest(plants),
            plan_sha256=native.digest(p),
        )
        _write(root / "stage.json", stage)
        _write(parent, {"plan": p, "plan_sha256": native.digest(p)})
        doc = dict(
            **common,
            scheme="minami-canopy-v1",
            sources=["old", "new"],
            surfaces={k: details[k] for k in minami_plan.SURFACES},
            parent_sha256=native.digest(p),
            parent_file_sha256=group.sha(parent),
            lod0_triangles=46316,
            templates={SHORT: 5, TALL: 11},
            instances=list(_rows()),
        )
        _write(companion, {"plan": doc, "plan_sha256": native.digest(doc)})
        yield root, companion, parent


def _read(path):
    return json.loads(path.read_bytes())


def _pair(folder):
    return ((folder / "stage.json").read_bytes(), (folder / group.GLB).read_bytes())


def test_attach_and_verify_preserves_prior_section_and_control(wet, monkeypatch):
    folder, companion, parent = wet
    old = _pair(folder)
    before = json.loads(old[0])
    pins = [group.sha(f) for f in (companion, parent)]
    receipt = group.attach(*wet)
    output = _pair(folder)
    after = json.loads(output[0])
    o = after["objects"]
    assert receipt["registration"] == _read(companion)
    assert after["validation"][group.GROUP] == receipt
    assert all(after["validation"][k] == v for k, v in before["validation"].items())
    assert after["sources"]["attribution"] == ["old", "new"]
    assert o["instances"][:-16] == before["objects"]["instances"]
    assert list(o["templates"]) == [BIRCH, "strip", GRASS, TALL, SHORT]
    assert o["instances_total"] == 1458 and len(o["instances"]) == 1459
    assert o["scenery"]["procedural_trees"] == 24 and o["scenery"]["minami_trees"] == 16
    assert o["render"] == {"file": group.GLB, "prototypes": 4, "triangles": 200}
    assert [r[0] for r in json.loads(output[1])] == [BIRCH, GRASS, TALL, SHORT]
    assert receipt["lod0_triangles"] == 46316 and receipt["templates"] == {
        SHORT: 5,
        TALL: 11,
    }
    for row, item, proxy in zip(
        _rows(), o["instances"][-16:], receipt["preview"], strict=True
    ):
        x, y, z = row["position"]
        t = item["transform"]
        assert item["id"] == row["id"]
        assert t["position"] == [x, round(ORIGIN[2] + z - 0.1, 6), -y]
        assert t["scale"] == [0.63] * 3 and not t["matrix"]
        assert proxy == [x, y, z - 0.1, row["height"], row["radius"]]
        assert t["rotation"] == _quat(
            native._identity([x, y, z], row["template"], False)[1]
        )
        assert o["templates"][item["template"]]["bodies"][0]["shapes"] == []
    assert pins == [group.sha(f) for f in (companion, parent)]
    with pytest.raises(ValueError, match="Duplicate"):
        group.attach(*wet)
    assert _pair(folder) == output
    for f, blob in zip(("stage.json", group.GLB), old, strict=True):
        (folder / f).write_bytes(blob)
    assert group.attach(*wet) == receipt and _pair(folder) == output
    monkeypatch.setattr(
        group, "_exporters", lambda: pytest.fail("unexpected generator import")
    )
    assert group.verify_group(after) == 16


@pytest.mark.parametrize(
    "fault",
    [
        "stage",
        "cover",
        "stand",
        "parent",
        "glb",
        "dry",
        "late_input",
        "prior",
        "input",
        "height",
        "origin",
        "guard",
        "below",
        "above",
        "wrong_scale",
        "wrong_id",
        "duplicate",
        "catalogue",
        "too_late",
        "frame",
        "surface",
    ],
)
def test_reject_bad_registration_before_replacing_any_output(wet, monkeypatch, fault):
    folder, companion, parent = wet
    stage = _read(folder / "stage.json")
    doc = _read(companion)
    p = doc["plan"]
    row = p["instances"][0]
    if fault == "stage":
        stage["coordinates"]["origin"]["northing"] += 1
    elif fault == "cover":
        stage["validation"]["native_cover"]["plan_sha256"] = "0" * 64
    elif fault == "stand":
        stage["objects"]["instances"][5]["transform"]["scale"][0] += 1
    elif fault == "parent":
        parent.write_bytes(parent.read_bytes() + b" ")
    elif fault == "glb":
        (folder / group.GLB).write_bytes(b"bad")
    elif fault == "dry":
        monkeypatch.setattr(
            group.trees, "_proxy", lambda mesh: (mesh.path + "!", None, range(40), None)
        )
    elif fault == "late_input":
        catalog, writer, module = group._exporters()

        def changed(out, meshes):
            writer(out, meshes)
            if TALL in meshes:
                (folder / "collision.glb").write_bytes(b"changed during projection")

        monkeypatch.setattr(group, "_exporters", lambda: (catalog, changed, module))
    elif fault == "prior":
        items = stage["objects"]["instances"]
        items[-1]["transform"]["position"][0] += 1
        stage["validation"]["native_cover"]["instances_sha256"] = native.digest(
            items[-1417:]
        )
    elif fault == "input":
        (folder / "collision.glb").write_bytes(b"moved")
    elif fault == "height":
        row["height"] += 0.1
    elif fault == "origin":
        p["origin"][2] += 0.1
    elif fault == "guard":
        row["guard"][-1] = row["radius"]
    elif fault == "below":
        row["guard"][2] = row["position"][2] - 0.10
    elif fault == "above":
        row["guard"][3] = row["position"][2] + row["height"] - 0.10
    elif fault == "wrong_scale":
        row["scale"] = True
    elif fault == "wrong_id":
        row["id"] = "stand_" + "9" * 16
    elif fault == "duplicate":
        row["id"] = p["instances"][1]["id"]
    elif fault == "catalogue":
        group._exporters()[0]["Blackpine03"].tris += 1
    elif fault == "too_late":
        (folder / native.SURFACE).write_bytes(b"surface")
    elif fault == "frame":
        p["frame"] = "wrong"
    elif fault == "surface":
        p["surfaces"]["surface_sha256"] = "0" * 64
    doc["plan_sha256"] = native.digest(p)
    _write(companion, doc)
    _write(folder / "stage.json", stage)
    before = _pair(folder)
    with pytest.raises(ValueError):
        group.attach(*wet)
    assert _pair(folder) == before


def test_omitted_taper_fails_both_parent_and_planted_receipt(wet):
    folder, companion, parent = wet
    doc = _read(companion)
    p = doc["plan"]
    del p["surfaces"]["tapered_surface_sha256"]
    doc["plan_sha256"] = native.digest(p)
    stage = _read(folder / "stage.json")
    with pytest.raises(ValueError, match="parent file or registration"):
        group._parent(stage, p, parent)
    group.attach(*wet)
    stage = _read(folder / "stage.json")
    rec = stage["validation"][group.GROUP]
    rec["registration"] = doc
    rec["plan_sha256"] = doc["plan_sha256"]
    rec["digest"] = native.digest({k: v for k, v in rec.items() if k != "digest"})
    with pytest.raises(ValueError, match="matching planted control"):
        group.verify_group(stage)


def test_null_taper_does_not_require_a_pin():
    body = {"surface_sha256": "a" * 64, "tapered_surface_sha256": None}
    assert group._surfaces(body) == {"surface_sha256": body["surface_sha256"]}


def test_reject_moved_or_relabeled_group_even_after_refreshing_digests(wet):
    group.attach(*wet)
    stage = _read(wet[0] / "stage.json")
    for fault in (
        "reorder",
        "pose",
        "yaw",
        "preview",
        "amount",
        "matrix",
        "material",
        "shapes",
        "receipt",
        "prefix",
        "parent",
        "credit",
        "counts",
        "render",
    ):
        s = deepcopy(stage)
        obj = s["objects"]
        rec = s["validation"][group.GROUP]
        tail = obj["instances"]
        t = tail[-1]["transform"]
        if fault == "reorder":
            tail[-1], tail[-2] = tail[-2], tail[-1]
        elif fault == "pose":
            t["position"][1] += 0.1
        elif fault == "yaw":
            t["rotation"][3] *= -1
        elif fault == "preview":
            rec["preview"][0][0] += 1
        elif fault == "amount":
            obj["scenery"]["minami_trees"] = 0
        elif fault == "matrix":
            t["matrix"] = [0.0] * 16
        elif fault == "material":
            obj["templates"][SHORT]["acr_render"]["material"] = "other"
        elif fault == "shapes":
            obj["templates"][TALL]["bodies"][0]["shapes"] = [{"kind": "box"}]
        elif fault == "receipt":
            rec["registration"]["plan"]["instances"][1]["radius"] += 0.1
        elif fault == "prefix":
            tail[0]["id"] = "changed"
        elif fault == "parent":
            s["validation"]["native_cover"]["plan_sha256"] = "3" * 64
        elif fault == "credit":
            s["sources"]["attribution"].pop()
        elif fault == "counts":
            obj["instances_total"] += 1
        elif fault == "render":
            obj["render"]["prototypes"] -= 1
        rec["instances_sha256"] = native.digest(tail[-16:])
        rec["digest"] = native.digest({k: v for k, v in rec.items() if k != "digest"})
        with pytest.raises(ValueError):
            group.verify_group(s)


def test_unregistered_group_is_never_silently_ignored():
    original = {
        "id": "skyline",
        "objects": {"templates": {}, "instances": [], "scenery": {}},
        "validation": {},
    }
    assert group.verify_group(original) == 0
    assert group.verify_group({"id": "other", "objects": None}) == 0
    for marker in (
        "key",
        "alias",
        "instance",
        "unmapped",
        "scenery",
        "receipt",
        "hash",
        "unknown",
    ):
        s = deepcopy(original)
        obj = s["objects"]
        if marker == "key":
            obj["templates"][SHORT] = {}
        elif marker == "alias":
            obj["templates"]["other"] = {
                "acr_render": {"mesh": group.PINES[SHORT].path.lower()}
            }
        elif marker == "instance":
            obj["instances"] = [{"id": "minami_x", "template": "other"}]
        elif marker == "unmapped":
            obj["instances"] = [{"id": "other", "template": "minami_x"}]
        elif marker == "scenery":
            obj["scenery"]["minami_trees"] = 0
        elif marker == "receipt":
            s["validation"][group.GROUP] = None
        elif marker == "hash":
            s["validation"]["minami_plan_sha256"] = "0" * 64
        elif marker == "unknown":
            s["validation"]["native_cover"] = {"minami_hash": "0" * 64}
        with pytest.raises(ValueError):
            group.verify_group(s)
    original["id"] = "hakone"
    original["objects"]["templates"][SHORT] = {
        "acr_render": {"mesh": group.PINES[SHORT].path}
    }
    original["objects"]["instances"].append({"id": "tree_A", "template": SHORT})
    assert group.verify_group(original) == 0


def test_non_skyline_legacy_tree_audit_without_instance_ids():
    stage = {
        "id": "test",
        "validation": {"trees": {"statuses": {"placed": 1}}},
        "objects": {
            "instances": [{"template": "tree"}],
            "templates": {"tree": {"decor": True, "bodies": [{"shapes": []}]}},
        },
    }
    assert group.verify_group(stage) == 0


def test_non_skyline_comparison_with_position_only():
    stage = {
        "id": "test",
        "objects": {"instances": [{"position": [1, 0, 0]}], "templates": {}},
    }
    assert group.verify_group(stage) == 0


@pytest.mark.parametrize(
    "failure", ["transient", "persistent", "proxy_edit", "stage_edit"]
)
def test_minami_recovery_keeps_the_last_good_proxy(wet, monkeypatch, failure):
    folder = wet[0]
    stage, glb = folder / "stage.json", folder / group.GLB
    before = _pair(folder)
    replace = Path.replace
    attempts = []
    pauses = []
    monkeypatch.setattr(group, "sleep", pauses.append)

    def fail(source, target):
        if target == stage:
            if failure == "proxy_edit":
                glb.write_bytes(b"other proxy")
            if failure == "stage_edit":
                stage.write_bytes(b"other stage")
            raise PermissionError("stage blocked")
        if target == glb and source.name == "previous.glb":
            attempts.append(source)
            if failure == "persistent" or len(attempts) < 3:
                raise PermissionError("busy mesh")
        return replace(source, target)

    monkeypatch.setattr(Path, "replace", fail)
    if failure == "transient":
        with pytest.raises(PermissionError, match="stage blocked"):
            group.attach(*wet)
        assert len(attempts) == 3 and len(pauses) == 2
        assert _pair(folder) == before
        assert not list(folder.glob("minami-*"))
        return
    with pytest.raises(group.RollbackError, match="Original mesh kept") as error:
        group.attach(*wet)
    (saved,) = folder.glob("minami-*/previous.glb")
    assert str(saved) in str(error.value)
    assert saved.read_bytes() == before[1]
    assert stage.read_bytes() == (
        b"other stage" if failure == "stage_edit" else before[0]
    )
    if failure == "persistent":
        assert len(attempts) == 5 and len(pauses) == 4
        assert isinstance(error.value.__cause__, PermissionError)
    else:
        assert not attempts and not pauses
        if failure == "proxy_edit":
            assert glb.read_bytes() == b"other proxy"


def test_rollback_glb_on_stage_replace_failure(wet, monkeypatch):
    folder = wet[0]
    before = _pair(folder)
    replace = Path.replace

    def fail(source, target):
        if target == folder / "stage.json":
            raise PermissionError("simulated failure")
        return replace(source, target)

    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(PermissionError, match="simulated"):
        group.attach(*wet)
    assert _pair(folder) == before


@pytest.mark.parametrize("key", [SHORT, TALL])
def test_later_lod_union_checked_independently(key):
    row = next(
        item
        for item in minami_plan._profiles(minami_plan._register())
        if item["template"] == key
    )
    plan = {"origin": minami_plan._register()["origin"], "instances": [row]}
    group._poses(plan)
    # A crown envelope matching the first LOD alone is too small.
    row["guard"][-1] = (7.0 if key == SHORT else 5.7) * row["scale"]
    with pytest.raises(ValueError, match="outside registered guard"):
        group._poses(plan)

"""Append a registered Minami group to an already planted Stage IR.

The companion contains unsunk ENU roots. Only the two reference templates and
original proxy geometry are written. Receipt checks need no generator package.
"""

import hashlib
import json
import math
import re
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from time import sleep
from typing import NamedTuple

from touge.acr import _require
from touge.project import sha

if __package__:
    from . import minami_plan, trees, visual_native_check
    from . import visual_native as native
else:
    import minami_plan
    import trees
    import visual_native as native
    import visual_native_check


class Pine(NamedTuple):
    name: str
    top: float
    hx: float
    hy: float
    triangles: int
    count: int
    radial: float
    below: float
    above: float

    @property
    def path(self):
        return "/Game/Foliage/Trees/Blackpine/SM_" + self.name


# Conservative per-LOD swept bounds about the pivot, including diagnostic rounding.
# A distant card may determine the vertical minimum even when its radius is small.
PINES = {
    "acrmg_decor_blackpine03": Pine(
        "Blackpine03", 15.4, 5.0, 4.7, 1858, 5, 7.15, 0.15, 15.45
    ),
    "acrmg_decor_blackpine06": Pine(
        "Blackpine06", 18.4, 3.8, 4.1, 3366, 11, 5.81, 0.25, 18.55
    ),
}
COUNTS = {key: pine.count for key, pine in PINES.items()}
TOTAL = sum(COUNTS.values())
TRIS = sum(p.count * p.triangles for p in PINES.values())
SOURCE = "Touge Minami canopy"
GROUP = "minami_canopy"
GLB = "render/objects.glb"
COUNTERS = ("instances_total", "instances_in_corridor")


def _read(document):
    p = minami_plan.read_plan(document)
    _require(
        set(document) == {"plan", "plan_sha256"}
        and native.digest(p)
        == document["plan_sha256"]
        == native.digest(document["plan"])
        and p["scheme"] == "minami-canopy-v1"
        and p["project"] == "skyline"
        and p["templates"] == COUNTS
        and len(p["instances"]) == TOTAL
        and Counter(row["template"] for row in p["instances"]) == COUNTS
        and p["lod0_triangles"] == TRIS,
        "Unexpected Minami registration, counts or budget",
    )
    return p


def _template(key):
    """Exact empty-body contract, independent of the generator at review time."""
    return {
        "acr_render": {
            "mesh": PINES[key].path,
            "material": None,
            "lod": 0,
            "transform": {
                "position": [0.0, 0.0, 0.0],
                "rotation": [0.0, 0.0, 0.0, 1.0],
                "scale": None,
                "matrix": None,
            },
        },
        "decor": True,
        "source": SOURCE,
        "renderables": [key],
        "inactive_subentities": 0,
        "constraints": 0,
        "bodies": [
            {"sub_entity": key, "static": True, "renderable": key, "shapes": []}
        ],
    }


def _yaw(yaw):
    """Match the pinned exporter's sign convention and six-place rounding."""
    y, w = math.sin(yaw / 2), math.cos(yaw / 2)
    if 1 + 2 * math.cos(yaw) > 0 and w < 0:
        y, w = -y, -w
    return [0.0, round(y, 6), 0.0, round(w, 6)]


def _poses(p, rotation=_yaw):
    instances, preview = [], []
    z0 = p["origin"][2]
    for row in p["instances"]:
        key = row["template"]
        pine = PINES[key]
        x, y, z = row["position"]
        gx, gy, low, high, radius = row["guard"]
        scale, h, r = row["scale"], row["height"], row["radius"]
        _require(
            all(
                type(v) in (int, float) and math.isfinite(v)
                for v in (x, y, z, gx, gy, low, high, radius, scale, h, r)
            )
            and re.fullmatch("minami_[0-9a-f]{16}", row["id"])
            and 0.55 <= scale <= 1.3
            and h == pine.top * scale
            and r == max(pine.hx, pine.hy) * scale,
            "Invalid Minami reference dimensions or ID",
        )
        seat = round(z0 + z - 0.10, 6)
        _require(
            (gx, gy) == (x, y)
            and pine.radial * scale < radius
            and low < seat - z0 - pine.below * scale
            and seat - z0 + pine.above * scale < high,
            "Minami reference outside registered guard",
        )
        _, yaw = native._identity(row["position"], key, False)
        instances.append(
            {
                "id": row["id"],
                "template": key,
                "kind": "basic",
                "tag": None,
                "transform": {
                    "position": [x, seat, -y],
                    "rotation": rotation(yaw),
                    "scale": [scale] * 3,
                    "matrix": None,
                },
            }
        )
        preview.append([x, y, z - 0.10, h, r])
    return instances, preview


def _surfaces(parent):
    """All present display passes must be bound, including an optional taper."""
    return {k: parent[k] for k in minami_plan.SURFACES if parent.get(k) is not None}


def _bind(stage, p):
    origin = stage["coordinates"]["origin"]
    obj, meta = stage["objects"], stage["validation"]
    cover = meta["native_cover"]
    plants = [i for i in obj["instances"] if i["id"].startswith("verge_")]
    _require(
        stage["id"] == p["project"]
        and origin["crs"] == "EPSG:6676"
        and [origin["easting"], origin["northing"], stage["gates"][0]["crossing"][1]]
        == p["origin"]
        and cover["plan_sha256"] == p["parent_sha256"]
        and p["surfaces"] == _surfaces(cover)
        and len(plants)
        == cover["instances"]
        == obj["scenery"]["ground_cover"]
        == minami_plan.parent_size(p["parent_sha256"])
        and native.digest(plants) == cover["instances_sha256"]
        and visual_native_check.verify_stand(stage)
        == obj["scenery"]["procedural_trees"]
        == 24,
        "Minami requires the matching planted control",
    )


def _record(document, items, preview, obj):
    """Reconstruct the original counters without interpreting strip counts."""
    p = document["plan"]
    base = {k: obj[k] - TOTAL for k in COUNTERS}
    _require(
        all(type(n) is int and n >= 0 for n in base.values()),
        "Invalid pre-existing object totals",
    )
    info = {
        "registration": document,
        "parent_sha256": p["parent_sha256"],
        "plan_sha256": document["plan_sha256"],
        "instances": TOTAL,
        "instances_sha256": native.digest(items),
        "templates": COUNTS.copy(),
        "lod0_triangles": TRIS,
        "preview": preview,
        "prior_counts": base,
        "prior_instances_sha256": native.digest(obj["instances"][:-TOTAL]),
        "prior_templates_sha256": native.digest(
            [(k, v) for k, v in obj["templates"].items() if k not in PINES]
        ),
        "proxies": obj["render"].copy(),
    }
    return {**info, "digest": native.digest(info)}


def _verify(stage):
    meta = stage.get("validation", {})
    obj = stage.get("objects") or {}
    templates, items = obj.get("templates", {}), obj.get("instances", [])
    scenery = obj.get("scenery", {})
    skyline = stage.get("id") == "skyline"
    paths = {pine.path.casefold() for pine in PINES.values()}
    keys = {
        k
        for k, t in templates.items()
        if k.startswith("minami_")
        or t.get("source") == SOURCE
        or (
            skyline
            and (
                k.casefold() in PINES
                or str((t.get("acr_render") or {}).get("mesh")).casefold() in paths
            )
        )
    }
    group = [
        i
        for i in items
        if i.get("id", "").startswith("minami_")
        or i.get("template", "").startswith("minami_")
        or i.get("template", "") in keys
        or (skyline and i.get("template", "").casefold() in PINES)
    ]
    for block, allowed in (
        (stage, ()),
        (meta, (GROUP,)),
        (obj, ()),
        (scenery, ("minami_trees",)),
        (meta.get("native_cover", {}), ()),
        (meta.get("native_canopy", {}), ()),
    ):
        _require(
            not any(k.startswith("minami_") and k not in allowed for k in block),
            "Orphan Minami metadata",
        )
    if GROUP not in meta:
        _require(
            not keys and not group and "minami_trees" not in scenery,
            "Unregistered Minami objects",
        )
        return 0
    info = meta[GROUP]
    document = info["registration"]
    p = _read(document)
    _bind(stage, p)
    expected, preview = _poses(p)
    _require(
        keys == PINES.keys()
        and all(
            native.digest(templates[k]) == native.digest(_template(k)) for k in keys
        )
        and list(templates)[-2:] == list(dict.fromkeys(i["template"] for i in expected))
        and len({i["id"] for i in items}) == len(items)
        and group == items[-TOTAL:]
        and native.digest(group) == native.digest(expected)
        and type(scenery["minami_trees"]) is int
        and scenery["minami_trees"] == TOTAL
        and all(stage["sources"]["attribution"].count(c) == 1 for c in p["sources"])
        and native.digest(info)
        == native.digest(_record(document, expected, preview, obj)),
        "Changed Minami reference group, preview or evidence",
    )
    return TOTAL


def verify_group(stage: dict) -> int:
    """Verify the appended group without loading any generator assets."""
    try:
        return _verify(stage)
    except (AttributeError, KeyError, TypeError, IndexError, OverflowError) as exc:
        raise ValueError("Malformed Minami stage or companion") from exc


def _proxies(obj, catalog):
    """Recover original order, with separate low-cover and tree factories."""
    lookup = {mesh.path: mesh for mesh in catalog.values()}
    kinds = {key: i for i, (key, *_) in enumerate(native.PALETTE)}
    meshes = {}
    for key, tpl in obj["templates"].items():
        if "acr_strip" in tpl:
            continue
        path = tpl["acr_render"]["mesh"]
        if key in kinds:
            _require(path == native.REFERENCES[key][0], "Wrong cover mesh")
            meshes[key] = native._proxy(kinds[key])
        else:
            _require(path in lookup, "Unknown original tree")
            meshes[key] = trees._proxy(lookup[path])
    return meshes


def _parent(stage, p, path):
    raw = path.read_bytes()
    source = json.loads(raw)
    body = source["plan"]
    _require(
        hashlib.sha256(raw).hexdigest() == p["parent_file_sha256"]
        and native.digest(body) == source["plan_sha256"] == p["parent_sha256"]
        and p["surfaces"] == _surfaces(body)
        and all(
            body[k] == p[k]
            for k in ("origin", "frame", "project", "inputs", "preview_sha256")
        )
        and body["axes"] == "ENU",
        "Minami parent file or registration changed",
    )
    _bind(stage, p)
    cover = stage["validation"]["native_cover"]
    _require(
        {
            "templates",
            "lod0_triangles",
            "surface_sha256",
            "apron_sha256",
            "profile",
            "tall",
            "proposals_sha256",
        }
        <= cover.keys()
        and all(
            body[k] == v
            for k, v in cover.items()
            if k not in ("instances", "instances_sha256", "plan_sha256")
        )
        and all(
            (k in cover) == (k in body)
            for k in (
                "gutter_sha256",
                "approach_sha256",
                "tapered_surface_sha256",
                "site_id",
            )
        ),
        "Stale planted surface or proposal",
    )
    return body


def _check_ordinary(stage, body, module):
    """The original plan hash must describe the actual ordered wet-stage tail."""
    obj = stage["objects"]
    scratch = {
        "validation": {},
        "objects": {"templates": obj["templates"], "scenery": {}},
    }
    items = native._attach_stand(scratch, body, module)
    for site in body["sites"]:
        key, scale = native.fit(site, body["tall"])
        items.append(
            native._instance(
                site,
                body["origin"][2],
                key,
                scale,
                module,
                stable_sites=body.get("site_id") == native.SITE_ID,
            )
        )
    _require(
        len(items) == 24 + minami_plan.parent_size(native.digest(body))
        and scratch["validation"]["native_canopy"]
        == stage["validation"]["native_canopy"]
        and native.digest(items) == native.digest(obj["instances"][-len(items) :]),
        "Planted objects disagree with the parent",
    )


def _files(prepared, inputs):
    names = set(native.INPUTS)
    for key in (native.CAMERAS, "render/touge_grove.glb", "render/touge_grove.dds"):
        if (prepared / key).exists():
            names.add(key)
    _require(
        inputs.keys() == names
        and all(sha(prepared / k) == inputs[k] for k in names - {"stage.json", GLB}),
        "Stale Minami stage inputs",
    )


def _exporters():
    from acr_map_generator.export import game_assets, gltf, ir_objects

    return game_assets.MORE_TREES, gltf.write_glb_meshes, ir_objects


class RollbackError(RuntimeError):
    """The current stage may be inconsistent. Keep the last known-good mesh."""


@contextmanager
def _work_area(prepared):
    # The backup must survive unwinding if the filesystem refuses the restore.
    scratch = TemporaryDirectory(dir=prepared, prefix="minami-", delete=False)
    try:
        yield Path(scratch.name)
    except RollbackError:
        raise
    except BaseException:
        scratch.cleanup()
        raise
    else:
        scratch.cleanup()


def _restore(backup, glb, written_hash, stage_path, before):
    """Retry a briefly locked replacement, never overwrite an intervening edit."""
    delays = (0, 0.05, 0.1, 0.2, 0.4)
    for attempt, delay in enumerate(delays):
        if delay:
            sleep(delay)
        try:
            if stage_path.read_bytes() != before or sha(glb) != written_hash:
                raise OSError("Stage or proxy changed during recovery")
            backup.replace(glb)
            return
        except PermissionError:
            if attempt == len(delays) - 1:
                raise


def _attach(prepared, companion, parent):
    _require(
        not any(
            (prepared / k).exists()
            for k in (
                native.SURFACE,
                native.APRON,
                native.GUTTER,
                native.APPROACH,
                native.TAPERED,
                "render/touge_apron.json",
            )
        ),
        "Apply Minami before display surfaces",
    )
    stage_path, glb = prepared / "stage.json", prepared / GLB
    before, previous = stage_path.read_bytes(), glb.read_bytes()
    stage = json.loads(before)
    _require(verify_group(stage) == 0, "Duplicate Minami group")
    encoded = companion.read_bytes()
    document = json.loads(encoded)
    p = _read(document)
    body = _parent(stage, p, parent)
    _files(prepared, p["inputs"])
    obj = stage["objects"]
    catalog, writer, module = _exporters()
    _check_ordinary(stage, body, module)
    meshes = _proxies(obj, catalog)
    with _work_area(prepared) as tmp:
        out = tmp / "objects.glb"
        dry = {k: v for k, v in meshes.items() if k not in native.REFERENCES}
        writer(out, dry)
        _require(sha(out) == p["inputs"][GLB], "Changed dry tree proxies")
        writer(out, meshes)
        render = obj["render"]
        _require(
            out.read_bytes() == previous
            and render["file"] == GLB
            and render["prototypes"] == len(meshes)
            and render["triangles"] == sum(len(m[2]) for m in meshes.values()),
            "Changed planted proxies or render inventory",
        )
        extra, preview = _poses(p, module.yaw_quat)
        for key in dict.fromkeys(row["template"] for row in extra):
            pine = PINES[key]
            mesh = catalog[pine.name]
            _require(
                (mesh.path, mesh.height, mesh.hx, mesh.hy, mesh.tris)
                == (pine.path, pine.top, pine.hx, pine.hy, pine.triangles),
                "Changed Minami catalogue",
            )
            obj["templates"][key] = module.template(
                key, SOURCE, [], module.game_mesh(mesh.path), decor=True
            )
            meshes[key] = trees._proxy(mesh)
        obj["instances"].extend(extra)
        for key in COUNTERS:
            obj[key] += TOTAL
        render.update(
            prototypes=len(meshes), triangles=sum(len(m[2]) for m in meshes.values())
        )
        obj["scenery"]["minami_trees"] = TOTAL
        credits = stage["sources"]["attribution"]
        credits.extend(c for c in p["sources"] if c not in credits)
        info = _record(document, extra, preview, obj)
        stage["validation"][GROUP] = info
        _require(verify_group(stage) == TOTAL, "Missing Minami references")
        writer(out, meshes)
        target = tmp / "stage.json"
        target.write_text(
            json.dumps(stage, ensure_ascii=False, allow_nan=False, indent=2),
            encoding="utf8",
        )
        _files(prepared, p["inputs"])
        _require(
            stage_path.read_bytes() == before
            and glb.read_bytes() == previous
            and companion.read_bytes() == encoded
            and sha(parent) == p["parent_file_sha256"],
            "Inputs changed during Minami attachment",
        )
        backup = tmp / "previous.glb"
        backup.write_bytes(previous)
        written_hash = sha(out)
        out.replace(glb)
        try:
            target.replace(stage_path)
        except BaseException:
            try:
                _restore(backup, glb, written_hash, stage_path, before)
            except BaseException as exc:
                raise RollbackError(
                    f"Minami rollback failed. Stop this build. Original mesh kept at {backup}"
                ) from exc
            raise
    return info


def attach(prepared: Path, companion: Path, parent: Path) -> dict:
    """Append after ordinary planting, before producing the display passes."""
    try:
        return _attach(prepared, companion, parent)
    except (AttributeError, KeyError, TypeError, IndexError, OverflowError) as exc:
        raise ValueError("Malformed Minami stage, input plan or catalogue") from exc

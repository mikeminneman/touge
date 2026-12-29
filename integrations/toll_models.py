"""Rebuild switchable, non-collision Skyline toll stations in the pinned B43 frame."""

import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh
import trimesh

from integrations import civil_signs, toll_checks, toll_sightlines
from integrations import route_signs as rs
from integrations.toll_architecture import layout
from integrations.toll_finish import atlas
from integrations.toll_geometry import Station
from scripts.civil_study import export_scene
from touge.acr import _require
from touge.project import sha

REGISTER = Path("routes/skyline.toll-survey.json")
PIN = "550798931cf706a5bd26bce6ed96e89ccf3ba7b4fbb89e41f373d3e9d5a9dba3"
EXPORT = Path("build/skyline/toll-models")
OUTPUT = rs.SITE / "toll-models"
PARENTS = {
    "hakone": {
        "sand": 32,
        "glazing": 20,
        "roof": 20,
        "steel": 148,
        "hazard": 80,
        "route_signs": 48,
    },
    "minami": {
        "mist": 20,
        "glazing": 20,
        "roof": 20,
        "steel": 144,
        "hazard": 80,
        "route_signs": 360,
    },
}


def store(folder, name, texture, v, f, group=None):
    data = folder / (name + ".bin")
    data.write_bytes(v.astype("<f4").tobytes() + f.astype("<u4").tobytes())
    return {
        "name": name,
        "kind": "fixture",
        "group": group,
        "file": data.name,
        "sha256": sha(data),
        "vertices": len(v),
        "indices": f.size,
        "triangles": f.size // 3,
        "texture": texture,
        "texture_sha256": sha(folder / texture),
    }


def selection(gate, role, tri, station):
    """Select complete triangles in station coordinates. Retain the kerb tip markers."""
    limit = (8 if gate == "hakone" else 4) if role == "hazard" else 14
    relative = (tri - station.base) @ station.basis.T
    inside = (abs(relative) < [limit, 11, 11]).all(2)
    _require(
        np.array_equal(inside.any(1), inside.all(1)), "Replacement splits a B43 face"
    )
    mask = inside.all(1)
    _require(
        int(mask.sum()) == PARENTS[gate][role], "Changed toll proxy or lettering group"
    )
    return mask


def cuts(mask):
    edges = np.flatnonzero(np.diff(np.r_[False, mask, False].astype(int)))
    return edges.reshape(-1, 2).tolist()


def variants(folder, scene, stations):
    root = rs.SITE / "route-signs"
    previous = json.loads((root / "index.json").read_bytes())
    _require(
        previous["archive_sha256"] == civil_signs.ARCHIVE_PIN
        and previous["frame"] == rs.FRAME
        and previous["origin"] == scene["origin"]
        and previous["meshes"][0]["sha256"]
        == "eca3ae45b35ed4865ff073c3500f52a1f43b63f10190be77aa6584396caa2529",
        "Wrong sign parent",
    )
    models = {}
    plan = {}
    for role in sorted(set().union(*PARENTS.values())):
        signs = role == "route_signs"
        parent = role if signs else "touge_plaza_" + role
        record = next(
            m for m in (previous if signs else scene)["meshes"] if m["name"] == parent
        )
        base = root if signs else rs.ARCHIVE
        path = base / record["file"]
        tex = record["texture"]
        _require(
            sha(path) == record["sha256"]
            and sha(base / tex) == record["texture_sha256"],
            "Changed toll parent",
        )
        shutil.copyfile(base / tex, folder / tex)
        n = record["vertices"]
        v = np.fromfile(path, "<f4", 8 * n).reshape(n, 8)
        f = np.fromfile(path, "<u4", offset=32 * n).reshape(-1, 3)
        tri = v[f, :3].astype(float) + scene["origin"]
        masks = {
            name: selection(name, role, tri, g)
            for name, g in stations.items()
            if role in PARENTS[name]
        }
        _require(
            np.max(np.sum(list(masks.values()), axis=0)) == 1,
            "Overlapping replacements",
        )
        plan[parent] = {
            "sha256": record["sha256"],
            "triangles": len(f),
            "remove_ranges": {k: cuts(m) for k, m in masks.items()},
        }
        models[parent] = (v, f, tex, masks)
    result = {}
    for option in ("hakone", "minami", "both"):
        replace = []
        meshes = []
        for parent, (v, f, tex, masks) in models.items():
            if option != "both" and option not in masks:
                continue
            if parent != "route_signs":
                replace.append(parent)
            mask = (
                np.logical_or.reduce(list(masks.values()))
                if option == "both"
                else masks[option]
            )
            if not mask.all():
                idx, order = np.unique(f[~mask].ravel(), return_inverse=True)
                retained = store(
                    folder,
                    "toll_" + option + "_" + parent,
                    tex,
                    v[idx],
                    order,
                    "retained",
                )
                meshes.append(retained)
        result[option] = {"replace": replace, "meshes": meshes}
    return result, plan


def export(folder, export_dir, stem, specs, station=None):
    target = export_dir / (stem + ".glb")
    count = export_scene(folder, {"meshes": []}, {"meshes": specs}, target)
    if station is not None:
        # Convert the registered derivative to a separate, convenient authoring pivot.
        scene = trimesh.load_scene(target, process=False)
        a = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]])
        matrix = np.eye(4)
        matrix[:3, :3] = (
            a
            @ np.array([station["forward"] + [0], station["left"] + [0], [0, 0, 1]])
            @ a.T
        )
        matrix[:3, 3] = -matrix[:3, :3] @ a @ station["origin"]
        for geom in scene.geometry.values():
            geom.apply_transform(matrix)
        scene.export(target)
    check = trimesh.load_scene(target, process=False)
    _require(
        sum(len(geom.faces) for geom in check.geometry.values()) == count
        and all(
            geom.visual.uv is not None
            and geom.visual.material.baseColorTexture is not None
            and np.isfinite(geom.vertices).all()
            for geom in check.geometry.values()
        ),
        "Invalid toll export",
    )
    if station is not None:
        _require(abs(check.bounds).max() < 16, "Bad local toll pivot")
    return {
        "file": target.name,
        "sha256": sha(target),
        "triangles": count,
        "bytes": target.stat().st_size,
        "axes": "canopy forward, up, right"
        if station is not None
        else "B43 local east, up, south",
    }


def footprint_wkt(group):
    # Retain all digits. Independent string rounding can collapse
    # holes and leave invalid zero-width rings in the artist's registration.
    _require(sh.is_valid(group) and group.area > 0, "Invalid model footprint")
    text = sh.to_wkt(group, rounding_precision=-1)
    restored = sh.from_wkt(text)
    _require(
        sh.is_valid(restored)
        and not restored.is_empty
        and abs(group.area - restored.area) < 0.0001
        and sh.area(sh.symmetric_difference(group, restored)) < 0.0002,
        "Toll footprint changed during serialization",
    )
    return text


def build(folder, exports):
    _require(
        sha(rs.ARCHIVE / "index.json") == civil_signs.ARCHIVE_PIN
        and sha(REGISTER) == PIN,
        "Changed toll survey or archive",
    )
    scene = json.loads((rs.ARCHIVE / "index.json").read_bytes())
    ref = json.loads(REGISTER.read_bytes())
    civil = json.loads((rs.SITE / "civil/index.json").read_bytes())
    _require(
        scene["frame"] == rs.FRAME == civil["frame"]
        and scene["origin"] == civil["origin"]
        and civil["archive_sha256"] == civil_signs.ARCHIVE_PIN
        and scene["axes"] == civil["axes"] == "ENU",
        "Wrong B43 placement",
    )
    origin = np.array(scene["origin"])
    image, tiles = atlas()
    texture = "toll_finish.png"
    image.save(folder / texture)
    gates = {name: Station(x, tiles) for name, x in ref["gates"].items()}
    choices, plan = variants(folder, scene, gates)
    stations = {}
    assets = []
    footprints = []
    for name, g in gates.items():
        centre, size = layout(g, name)
        parts = {}
        specs = []
        for key, v, f in g.meshes(origin):
            spec = store(folder, f"toll_{name}_{key}", texture, v, f, key)
            specs.append(spec)
            parts[key] = (v[:, :3].astype(float) + origin - g.base)[f]
        audit = toll_checks.check(name, g, parts, scene, civil)
        sight = toll_sightlines.audit(name, np.vstack(list(parts.values())) + g.base)
        _require(sight["clear"], "Obscured toll sightline")
        for key, tri in parts.items():
            low = tri[tri[:, :, 2].min(1) < 3.50]
            if not len(low):
                continue
            group = sh.union_all(toll_checks.project(low + g.base))
            footprints.append(
                {
                    "site": name,
                    "group": key,
                    "geometry": footprint_wkt(group),
                }
            )
        entry = dict(
            origin=(g.base - origin).tolist(),
            forward=g.basis[0, :2].tolist(),
            left=g.basis[1, :2].tolist(),
            ground=g.grade.tolist(),
            length=g.roof["length_m"],
            width=g.roof["width_m"],
            rise=float(g.top(0, 0)),
            yaw=g.roof["yaw_deg"],
            cabin=centre,
            cabinSize=size,
            meshes=specs,
            inferred="Cabin, equipment, frame, island fit and underside details are visual estimates.",
            count=sum(m["triangles"] for m in specs),
            survey=ref["gates"][name],
            roof_lift_m=0,
            sightlines=sight,
            **audit,
        )
        stations[name] = entry
        for variant in (name, "both"):
            choices[variant]["meshes"].extend(specs)
        assets.append(export(folder, exports, name + "-registered", specs))
        assets.append(export(folder, exports, name + "-toll", specs, entry))
        assets.append(
            export(
                folder,
                exports,
                name + "-booth",
                [m for m in specs if m["group"] == "booth"],
                entry,
            )
        )
    assets.append(
        export(
            folder,
            exports,
            "skyline-toll-stations",
            [m for entry in stations.values() for m in entry["meshes"]],
        )
    )
    footprint = exports / "footprints.json"
    footprint.write_text(
        json.dumps(
            {
                "frame": rs.FRAME,
                "coordinates": "EPSG:6676 east north metres, WKT. Model projections below 3.5 m above local datum, no paving or collision.",
                "parts": footprints,
            },
            indent=2,
        )
        + "\n",
        encoding="utf8",
    )
    return {
        "project": "skyline",
        "version": 1,
        "archive": 43,
        "archive_sha256": civil_signs.ARCHIVE_PIN,
        "frame": rs.FRAME,
        "origin": scene["origin"],
        "axes": "ENU",
        "collision_changed": False,
        "stations": stations,
        "variants": choices,
        "replacements": plan,
        "triangle_ranges": "Zero-based [start, end) on each named archived mesh or CE.007 signs.",
        "assets": assets,
        "register_sha256": PIN,
        "footprints_sha256": sha(footprint),
        "sources": scene["sources"],
        "credit": ref["credit"],
        "limits": "Visual models only. See docs/TOLL_MODELS.md. Preserve B43 kerbs, noses and through lane. Review proposed footprints separately before package integration.",
    }


def generate():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    EXPORT.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=OUTPUT) as tmp, TemporaryDirectory(dir=EXPORT) as out:
        folder, exports = Path(tmp), Path(out)
        report = build(folder, exports)
        index = folder / "index.json"
        index.write_text(
            json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
            encoding="utf8",
        )
        shutil.copyfile(index, exports / "skyline-toll-stations.json")
        for base, destination in ((exports, EXPORT), (folder, OUTPUT)):
            for path in sorted(base.iterdir(), key=lambda p: p == index):
                path.replace(destination / path.name)
    return {
        k: [v["count"], v["clearance"], v["setback"], v["sightlines"]["clear"]]
        for k, v in report["stations"].items()
    }


if __name__ == "__main__":
    print(generate())

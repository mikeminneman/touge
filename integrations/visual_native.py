"""Plan decorative ground cover against a finished control and replay before paving.

Sites are proposals in local ENU metres with the survey's original Z. A plan
is valid only on the matching stage. No game assets are read or embedded.
"""

import argparse
import hashlib
import json
import math
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh
import trimesh
from scipy.spatial import cKDTree

from touge.acr import _require
from touge.project import sha

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if __package__:
    from .visual_native_check import REFERENCES
else:
    from visual_native_check import REFERENCES

# Pinned exporter scenery.GROUND_COVER nominal horizontal half-extents and
# height. GroundCover paths without RVT colour or material substitutions.
PALETTE = (
    ("acrmg_decor_grasstall_01", 0.35, 0.36, 0.31),
    ("acrmg_decor_willow_01", 0.46, 0.45, 0.50),
    ("acrmg_decor_highgrass_01", 0.80, 1.10, 1.40),
)
SINK = 0.02
INPUTS = (
    "stage.json",
    "collision.glb",
    "tree-review.json",
    "roadside-review.json",
    "render/objects.glb",
)
STAND_TEMPLATE = "acrmg_decor_silverbirch11"
STAND_MESH = "/Game/Foliage/Trees/Silverbirch/SM_Silverbirch11"
SURFACE = "render/touge_surface.glb"
APRON = "render/touge_apron_surface.glb"
GUTTER = "render/touge_gutter_surface.glb"
APPROACH = "render/touge_approach_surface.glb"
TAPERED = "render/touge_tapered_surface.glb"
CAMERAS = "replay/cameras.json"
SITE_ID = "xy-template-v1"


def digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def _identity(row, key, stable_sites):
    """Keep a root's identity when other rail runs are inserted or reordered."""
    stamp = digest([SITE_ID, key, *row[:2]] if stable_sites else row)
    return "verge_" + stamp[:16], 2 * math.pi * int(stamp[16:24], 16) / 2**32


def fit(site, tall):
    """Reserve 1 cm per catalog axis and 15 mm for placement error."""
    r, h, kind = site[3:6]
    if kind == 2 and not tall:
        return None
    key, hx, hy, top = PALETTE[kind]
    limit = min(1.6, (r - 0.015) / math.hypot(hx + 0.01, hy + 0.01), h / (top + 0.01))
    s = math.floor(limit * 100000) / 100000
    if s < 0.55 or s * top < 0.6 * h or s * math.hypot(hx, hy) < 0.6 * r:
        return None
    return key, s


def _records(rows):
    a = np.asarray(rows, dtype=float)
    _require(
        a.ndim == 2
        and a.shape[1] == 9
        and len(a) > 0
        and np.isfinite(a).all()
        and (a[:, 3:5] > 0).all()
        and (np.diff(a[:, 7]) >= 0).all()
        and all(type(row[5]) is int and row[5] in range(len(PALETTE)) for row in rows)
        and len({(r[0], r[1]) for r in rows}) == len(rows),
        "Missing, duplicate or malformed plant records",
    )
    return a


def _registered(doc, index, hashes, prepared, preview):
    pins = doc["bank_trial"]["pins"]
    _require(
        doc["profile"] in ("lean", "mixed")
        and doc["targets"]
        and doc["axes"] == "ENU"
        and all(
            doc[k] == index[k] for k in ("project", "frame", "origin", "axes", "length")
        )
        and all(doc["hashes"].get(k) == v for k, v in hashes.items())
        and sha(preview / "index.json") == doc["hashes"]["index.json"]
        and index["hashes"][SURFACE] == sha(prepared / SURFACE)
        and pins["apron"]
        == index["hashes"]["render/touge_apron.json"]
        == sha(prepared / "render/touge_apron.json")
        and pins["refined"] == sha(prepared / APRON),
        "Stale planting survey, preview or paving",
    )


def _separate(a, eligible):
    """Leave overlapping foliage but reject nearly coincident roots."""
    xy, r = a[:, :2], a[:, 3]
    tree = cKDTree(xy)
    search = r.max()
    keep = np.zeros(len(xy), dtype=bool)
    allowed = eligible.copy()
    for i in np.argsort(a[:, 6], kind="stable"):
        if allowed[i]:
            keep[i] = True
            j = np.array(tree.query_ball_point(xy[i], search))
            close = np.linalg.norm(xy[j] - xy[i], axis=1) < 0.5 * (r[j] + r[i])
            allowed[j[close]] = False
    return keep


def _select(doc, path, origin, tall, *, check_feet=False):
    from integrations import verge_corridor as vc

    fitted = [row for row in doc["sites"] if fit(row, tall)]
    a = _records(fitted)
    s = np.arange(np.ceil(path[0, 0]), path[-1, 0], 1.0)
    samples = np.column_stack([np.interp(s, path[:, 0], c) for c in path[:, 1:].T])
    eye = np.vstack((vc._camera(path), samples + [0, 0, 1.32]))
    ok = np.ones(len(fitted), bool)
    height = a[:, 4]
    if check_feet:
        from integrations.visual_footprint import BOUNDS

        # The reported full height can exceed the original catalog fit. Use
        # that entire span over the pivot, allowing for readback rounding.
        sizes = BOUNDS[a[:, 5].astype(int)]
        scales = np.array([fit(row, tall)[1] for row in fitted])
        height = np.maximum(height, sizes[:, 2] * scales - SINK + 0.005)
        _require(
            (
                np.linalg.norm(sizes[:, :2], axis=1) * 0.5 * scales + 0.005 <= a[:, 3]
            ).all(),
            "Native box exceeds reserved radius",
        )
    for target in vc._targets(None, doc["targets"], doc["frame"], {}):
        ok &= vc._sightline(eye, target - origin, a[:, :2], a[:, 2] + height, a[:, 3])
    keep = _separate(a, ok)
    stats = {
        "eyes": len(eye),
        "fitted": len(fitted),
        "sightline_skips": int((~ok).sum()),
        "spacing_skips": int((ok & ~keep).sum()),
    }
    return [fitted[i] for i in np.flatnonzero(keep)], stats


def _check_sites(
    stage,
    prepared,
    preview,
    index,
    doc,
    sites,
    features,
    axis,
    path,
    origin,
    grid,
    terrain,
):
    from integrations import verge_banks
    from integrations import verge_corridor as vc

    a = _records(sites)
    xy, z, r, _h, k = a[:, :2], *a[:, 2:6].T
    xyz, faces, paving = verge_banks._partition(
        prepared, preview, index, terrain, origin
    )
    root, _ = vc.verge_sites._surface(*terrain, xy)
    diff = np.abs(z - root)
    _require(
        (diff <= 0.000006).all()
        and np.allclose(
            vc.verge_sites._station(path, xy), a[:, 7], atol=0.00051, rtol=0
        ),
        "Moved root or timed station",
    )
    rows = vc._read(prepared / "roadside-review.json")
    runs, lines, *_ = vc._cables(stage, rows, features, origin, axis)
    runs.extend(
        {"id": side + "-bank", "side": side, "method": "uphill_bank"}
        for side in vc.SIDES
    )
    baseline = [
        {k: v for k, v in row.items() if k not in ("min_edge_m", "worst_timed_m")}
        for row in doc["runs"]
    ]
    _require(
        runs == baseline and np.isin(a[:, 8], np.arange(len(runs))).all(),
        "Unknown or stale placement corridor",
    )
    clear, pavement, cable = vc._clearance(
        grid, lines, features, origin, xy, r, k, a[:, 8] >= len(lines)
    )
    points = sh.points(xy)
    obstacles = sh.STRtree(sh.polygons(xyz[faces[paving], :2]))
    (j, _), distance = obstacles.query_nearest(
        points, all_matches=False, return_distance=True
    )
    gates = vc.stage_preview.local(
        [g[p] for g in stage["gates"] for p in ("crossing", "left", "right")], origin[2]
    )
    gate = cKDTree(gates[:, :2]).query(xy)[0]
    _require(
        clear.all()
        and len(j) == len(r)
        and (distance - r[j] > 4).all()
        and (gate + r <= 44).all()
        and vc._furniture(stage, origin, xy, r).all(),
        "Native cover overlaps protected ground or exceeds park clearance",
    )
    return {
        "max_root_error_m": float(diff.max()),
        "min_pavement_m": float(pavement.min()),
        "min_cable_m": float(cable.min()),
        "min_paving_m": float((distance - r[j]).min()),
    }


def plan(
    prepared,
    folder,
    preview,
    proposals,
    *,
    tall=False,
    stable_sites=False,
    check_feet=False,
    green_banks=False,
    bank_ceiling=16000,
):
    from integrations import verge_corridor as vc
    from integrations import visual_footprint as footprint

    doc = vc._read(proposals)
    index = vc._read(preview / "index.json")
    stage, hashes, _, features, path, axis, origin, grid, terrain = vc._inputs(
        prepared, folder, preview
    )
    _registered(doc, index, hashes, prepared, preview)
    _records(doc["sites"])
    sites, checks = _select(doc, path, origin, tall, check_feet=check_feet)
    a = _records(sites)
    keep, distances = footprint.exclusion(
        stage, prepared, preview, index, a[:, :2], a[:, 3]
    )
    if distances:
        checks["obstacle_skips"] = int((~keep).sum())
        checks["obstacle_rejections"] = [
            digest(sites[i]) for i in np.flatnonzero(~keep)
        ]
    if check_feet:
        choices = [fit(row, tall) for row in sites]
        yaw = [
            _identity(r, k, stable_sites)[1]
            for r, (k, _) in zip(sites, choices, strict=True)
        ]
        seated = footprint.seated(terrain, sites, [s for _, s in choices], yaw, SINK)
        checks["footprint_skips"] = int((keep & ~seated).sum())
        checks["footprint_rejections"] = [
            digest(sites[i]) for i in np.flatnonzero(keep & ~seated)
        ]
        keep &= seated
    _require(keep.any(), "No supported sites after footprint checks")
    for name, distance in distances.items():
        checks["min_" + name + "_m"] = float(distance[keep].min())
    sites = [sites[i] for i in np.flatnonzero(keep)]
    if green_banks:
        from integrations.visual_banks import PREMIUM, allowance, remix

        _require(
            tall and stable_sites and check_feet,
            "Green banks require tall, stable, foot-checked sites",
        )
        cap = allowance(doc, bank_ceiling)
        sites, changes = remix(sites, doc["runs"], terrain, cap)
        checks["green_banks"] = changes
        checks["green_bank_lod0"] = {
            "proposal_triangles": doc.get("undergrowth", {}).get("lod0_triangles", 0),
            "premium": len(changes) * PREMIUM,
            "swap_limit": cap,
            "total_limit": bank_ceiling,
        }
    checks.update(
        _check_sites(
            stage,
            prepared,
            preview,
            index,
            doc,
            sites,
            features,
            axis,
            path,
            origin,
            grid,
            terrain,
        )
    )
    counts = Counter(fit(row, tall)[0] for row in sites)
    payload = {
        "project": doc["project"],
        "origin": doc["origin"],
        "frame": doc["frame"],
        "sources": doc["sources"],
        "axes": doc["axes"],
        "inputs": {k: sha(prepared / k) for k in INPUTS},
        "preview_sha256": hashes["index.json"],
        "proposals_sha256": sha(proposals),
        "surface_sha256": sha(prepared / SURFACE),
        "apron_sha256": sha(prepared / APRON),
        "profile": doc["profile"],
        "tall": tall,
        "checks": checks,
        "sites": sites,
        "templates": dict(counts),
        "lod0_triangles": sum(REFERENCES[key][1] * n for key, n in counts.items()),
        "targets": doc["targets"],
    }
    if stable_sites:
        payload["site_id"] = SITE_ID
    if "gutter" in distances:
        payload["gutter_sha256"] = sha(prepared / GUTTER)
    if (prepared / APPROACH).is_file():
        _require("gutter" in distances, "Missing gutter under approach paint")
        payload["approach_sha256"] = sha(prepared / APPROACH)
    if (prepared / TAPERED).is_file():
        _require("approach_sha256" in payload, "Missing approach under median")
        payload["tapered_surface_sha256"] = sha(prepared / TAPERED)
    if "camera" in stage["validation"].get("utility", {}):
        pin = sha(prepared / CAMERAS)
        _require(
            stage["validation"]["utility"]["camera"]["plan_sha256"] == pin,
            "Stale utility camera",
        )
        payload["inputs"][CAMERAS] = pin
    if "grove" in distances:
        payload["inputs"].update(
            {
                key: sha(prepared / key)
                for key in ("render/touge_grove.glb", "render/touge_grove.dds")
            }
        )
    return {"plan_sha256": digest(payload), "plan": payload}


def allow_refined(data, prepared, trial):
    """Pin one alternate stage with a byte-verified relief-only change."""
    p = _read_plan(data, prepared)
    stage = json.loads((prepared / "stage.json").read_bytes())
    h = stage["validation"]["horizon"]
    report = json.loads((trial / "report.json").read_bytes())
    control, row = (report["profiles"][k] for k in ("lean", "refined"))
    _require(
        report["stage_sha256"] == p["inputs"]["stage.json"]
        and report["collision_sha256"] == p["inputs"]["collision.glb"]
        and h["relief"]["profile"] == "lean"
        and control["mesh_sha256"] == h["vista_sha256"]
        and control["albedo_sha256"] == h["albedo_sha256"]
        and control["relief"] == h["relief"]
        and row["relief"]["profile"] == "refined"
        and row["relief"]["core_faces"] == h["relief"]["core_faces"]
        and row["mesh_sha256"] == sha(trial / "refined/vista.glb")
        and row["albedo_sha256"] == sha(trial / "refined/touge_vista.dds"),
        "Refined variant does not match the control",
    )
    (layer,) = [r for r in stage["render"] if r.get("kind") == "vista"]
    mesh = trimesh.load_scene(trial / "refined/vista.glb", process=False).geometry[
        "vista"
    ]
    pts = mesh.vertices.astype("<f4")
    layer["bounds"] = {
        "min": pts.min(0).round(3).tolist(),
        "max": pts.max(0).round(3).tolist(),
    }
    layer["triangles"] = h["triangles"] = row["triangles"]
    h["relief"] = row["relief"]
    h["source_tiles"].update(row["relief"]["tiles"])
    h["vista_sha256"] = row["mesh_sha256"]
    h["albedo_sha256"] = row["albedo_sha256"]
    p["refined_stage_digest"] = digest(stage)
    return {"plan": p, "plan_sha256": digest(p)}


def _read_plan(data, prepared):
    p = data["plan"]
    _require(
        digest(p) == data["plan_sha256"]
        and p["axes"] == "ENU"
        and p["targets"]
        and p["sources"]
        and type(p["tall"]) is bool,
        "Changed native plant plan",
    )
    observed = {k: sha(prepared / k) for k in INPUTS}
    if "site_id" in p:
        _require(p["site_id"] == SITE_ID, "Unknown plant identity scheme")
    if "gutter_sha256" in p:
        pin = p["gutter_sha256"]
        _require(
            isinstance(pin, str)
            and len(pin) == 64
            and all(c in "0123456789abcdef" for c in pin)
            and (not (prepared / GUTTER).exists() or sha(prepared / GUTTER) == pin),
            "Stale planting gutter surface",
        )
    elif (prepared / GUTTER).exists():
        raise ValueError("Missing planting gutter surface")
    if "approach_sha256" in p:
        pin = p["approach_sha256"]
        _require(
            "gutter_sha256" in p
            and isinstance(pin, str)
            and len(pin) == 64
            and all(c in "0123456789abcdef" for c in pin)
            and (not (prepared / APPROACH).exists() or sha(prepared / APPROACH) == pin),
            "Stale planting approach surface",
        )
    elif (prepared / APPROACH).exists():
        raise ValueError("Missing planting approach surface")
    if "tapered_surface_sha256" in p:
        pin = p["tapered_surface_sha256"]
        _require(
            "approach_sha256" in p
            and isinstance(pin, str)
            and len(pin) == 64
            and all(c in "0123456789abcdef" for c in pin)
            and (not (prepared / TAPERED).exists() or sha(prepared / TAPERED) == pin),
            "Stale planting median surface",
        )
    elif (prepared / TAPERED).exists():
        raise ValueError("Missing planting median surface")
    if (prepared / CAMERAS).exists():
        observed[CAMERAS] = sha(prepared / CAMERAS)
    for key in ("render/touge_grove.glb", "render/touge_grove.dds"):
        if (prepared / key).exists():
            observed[key] = sha(prepared / key)
    if (
        "refined_stage_digest" in p
        and observed["stage.json"] != p["inputs"]["stage.json"]
    ):
        stage = json.loads((prepared / "stage.json").read_bytes())
        h = stage["validation"]["horizon"]
        _require(
            h["relief"]["profile"] == "refined"
            and digest(stage) == p["refined_stage_digest"]
            and sha(prepared / "render/vista.glb") == h["vista_sha256"]
            and sha(prepared / "render/touge_vista.dds") == h["albedo_sha256"],
            "Unregistered stage or alternate relief",
        )
        observed["stage.json"] = p["inputs"]["stage.json"]
    _require(
        p["inputs"] == observed,
        "Different stage or tree prototypes, regenerate the planting plan",
    )
    _records(p["sites"])
    choices = [fit(row, p["tall"]) for row in p["sites"]]
    _require(
        all(choices)
        and Counter(c[0] for c in choices) == p["templates"]
        and sum(REFERENCES[c[0]][1] for c in choices) == p["lod0_triangles"],
        "Invalid native cover fit or budget",
    )
    return p


def _proxy(kind):
    # Original, inexpensive envelope for the private object's GLB. The
    # additive report must demonstrate that no proxy entered the road mesh.
    _, hx, hy, top = PALETTE[kind]
    model = trimesh.creation.icosphere(subdivisions=1)
    model.apply_scale([hx, top * 0.5, hy])
    model.apply_translation([0, top * 0.5, 0])
    return model.vertices, model.vertex_normals, model.faces, "verge_proxy"


def _instance(row, z0, key, scale, ir_objects, *, stable_sites=False):
    name, yaw = _identity(row, key, stable_sites)
    x, y, z = row[:3]
    return {
        "id": name,
        "template": key,
        "kind": "basic",
        "tag": None,
        "transform": {
            "position": [x, round(z0 + z - SINK, 6), -y],
            "rotation": ir_objects.yaw_quat(yaw),
            "scale": [scale] * 3,
            "matrix": None,
        },
    }


def _attach_stand(stage, p, module):
    """Keep procedural infill separate from the observed tree review."""
    if "stand" not in p:
        return []
    stand = p["stand"]
    obj = stage["objects"]
    tpl = obj["templates"][STAND_TEMPLATE]
    _require(
        stand["template"] == STAND_TEMPLATE
        and tpl["acr_render"]["mesh"] == STAND_MESH
        and tpl["decor"]
        and not any(b["shapes"] for b in tpl["bodies"])
        and 0 < len(stand["stems"]) == stand["stats"]["added"] <= 100
        and stand["stats"]["lod0_triangles"] == 1280 * len(stand["stems"]),
        "Unexpected canopy template or count",
    )
    extra, preview = [], []
    for stem in stand["stems"]:
        x, y, z = stem["position"]
        scale = stem["scale"]
        _require(
            0.55 <= scale <= 1.3
            and stem["support_fraction"] >= 0.90
            and stem["pavement_margin_m"] > 3
            and stem["min_peak_distance_m"] > 6.5
            and 0 < stem["radius_m"] <= stem["envelope_m"]
            and stem["envelope_m"] >= math.hypot(2.71, 2.31) * scale,
            "Unsupported canopy infill",
        )
        item = _instance([x, y, z], p["origin"][2], STAND_TEMPLATE, scale, module)
        item["id"] = item["id"].replace("verge_", "stand_")
        item["transform"]["position"][1] = round(p["origin"][2] + z - 0.10, 6)
        extra.append(item)
        preview.append([x, y, z - 0.1, 10.2 * scale, stem["radius_m"]])
    stage["validation"]["native_canopy"] = {
        "instances_sha256": digest(extra),
        "preview": preview,
        "template": STAND_TEMPLATE,
        "instances": len(extra),
        "source_sha256": stand["source_sha256"],
    }
    obj["scenery"]["procedural_trees"] = len(extra)
    return extra


def attach(prepared, plant_plan):
    """Fresh prepare_stage output only, before compact, marker and apron passes."""
    from acr_map_generator.export import game_assets, gltf, ir_objects

    if __package__:
        from .trees import _proxy as tree_proxy
    else:
        from trees import _proxy as tree_proxy

    _require(
        not any(
            (prepared / k).exists() for k in (SURFACE, APRON, "render/touge_apron.json")
        ),
        "Apply cover before generating registered surfaces",
    )
    data = json.loads(plant_plan.read_bytes())
    p = _read_plan(data, prepared)
    stage = json.loads((prepared / "stage.json").read_bytes())
    obj = stage["objects"]
    templates = obj["templates"]
    coord = stage["coordinates"]["origin"]
    _require(
        stage["id"] == p["project"]
        and coord["crs"] == "EPSG:6676"
        and [coord["easting"], coord["northing"]] == p["origin"][:2]
        and "native_cover" not in stage["validation"]
        and not (templates.keys() & REFERENCES.keys()),
        "Wrong origin or duplicate native planting",
    )
    catalog = {m.path: m for m in game_assets.MORE_TREES.values()}
    meshes = {
        k: tree_proxy(catalog[t["acr_render"]["mesh"]])
        for k, t in templates.items()
        if "acr_strip" not in t
    }
    with TemporaryDirectory(dir=prepared) as scratch:
        tmp = Path(scratch)
        gltf.write_glb_meshes(tmp / "objects.glb", meshes)
        _require(
            sha(tmp / "objects.glb") == p["inputs"]["render/objects.glb"],
            "Could not reproduce existing proxies exactly",
        )
        items = []
        for row in p["sites"]:
            key, scale = fit(row, p["tall"])
            if key not in templates:
                templates[key] = ir_objects.template(
                    key,
                    "Touge procedural undergrowth",
                    [],
                    ir_objects.game_mesh(REFERENCES[key][0]),
                    decor=True,
                )
                meshes[key] = _proxy(row[5])
            items.append(
                _instance(
                    row,
                    p["origin"][2],
                    key,
                    scale,
                    ir_objects,
                    stable_sites=p.get("site_id") == SITE_ID,
                )
            )
        extra = _attach_stand(stage, p, ir_objects)
        obj["instances"].extend(extra)
        obj["instances"].extend(items)
        _require(
            len({it["id"] for it in obj["instances"]}) == len(obj["instances"]),
            "Duplicate object IDs",
        )
        obj["render"].update(
            prototypes=len(meshes), triangles=sum(len(m[2]) for m in meshes.values())
        )
        for key in ("instances_total", "instances_in_corridor"):
            obj[key] += len(items) + len(extra)
        obj["scenery"].update(ground_cover=len(items), ground_cover_colliders=0)
        credits = stage["sources"]["attribution"]
        credits.extend(c for c in p["sources"] if c not in credits)
        record = {
            k: p[k]
            for k in (
                "templates",
                "lod0_triangles",
                "surface_sha256",
                "apron_sha256",
                "profile",
                "tall",
                "proposals_sha256",
            )
        }
        for key in (
            "site_id",
            "gutter_sha256",
            "approach_sha256",
            "tapered_surface_sha256",
        ):
            if key in p:
                record[key] = p[key]
        record.update(
            plan_sha256=data["plan_sha256"],
            instances=len(items),
            instances_sha256=digest(items),
        )
        stage["validation"]["native_cover"] = record
        gltf.write_glb_meshes(tmp / "objects.glb", meshes)
        (tmp / "stage.json").write_text(
            json.dumps(stage, ensure_ascii=False, allow_nan=False, indent=2),
            encoding="utf8",
        )
        (tmp / "objects.glb").replace(prepared / "render/objects.glb")
        (tmp / "stage.json").replace(prepared / "stage.json")
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("prepared", "folder", "preview", "proposals"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--allow-refined", type=Path)
    parser.add_argument("--stable-sites", action="store_true")
    parser.add_argument("--check-feet", action="store_true")
    parser.add_argument(
        "--tall",
        action="store_true",
        help="Fit tall grass to supported scrub envelopes",
    )
    args = vars(parser.parse_args())
    out = args.pop("out")
    trial = args.pop("allow_refined")
    result = plan(**args)
    if trial:
        result = allow_refined(result, args["prepared"], trial)
    out.parent.mkdir(exist_ok=True, parents=True)
    with out.open("x", encoding="utf8") as stream:
        json.dump(
            result, stream, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        )
    print(result["plan_sha256"], result["plan"]["templates"], result["plan"]["checks"])

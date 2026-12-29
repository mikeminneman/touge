"""Read-only audit of B38 Hakone apron holds beside the departure proxy."""

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import shapely as sh

from touge import acr, aprons, project, terrain_ir
from touge.acr import _require
from touge.terrain import perimeter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import apron, tapered_median
finally:
    sys.path.pop(0)

# This is a historical comparison. An exact match is mandatory. A new
# observation or control requires a fresh review including the display masks.
CONTROL = {
    "stage.json": "0ffe363501b3a91c61c7325cad18874d422bc2f350f18387e7b6da7fa5f609a2",
    "collision.glb": "eb76f47b2bc29c2f20256203da35877393d9ae4d19a8ca8a82a39d5d4ac3eb56",
    "render/touge_surface.json": "fd840386c618d1c452cf4802271c34e2299c3431417345c8077fae0f525c8fb6",
    "render/touge_apron.json": "fb327dcdf51c74c1435393eb570265af6eeaa7909c47a5a7c825f12a18d09ced",
    "render/touge_tapered_median.json": "218f07c0baa8c3a985fee8cf2e9acddc2f484298d62b1fa725e19e9bb2ca8faa",
    "render/touge_tapered_surface.glb": "8c74ca27c83ba1e7c0c3d79b53c7566909fa2296f97dc5f918b26971abeca1bf",
}
FIT_SHA256 = "5fa3f535d83d57d6ffa392f603d6a153d55a1b6a9fd2aa9ebe884647762a043c"
PROXY = [f"touge_plaza_{n:04d}" for n in range(250, 334)]
WINDOW = [759.0, 857.0, -5.5, 3.5]
# Ascending face IDs, zero-based GRS+ indices, original ordered corners.
REVIEWED = {
    "protected_split": "2c9c5e7e4d3f8252880cceab93d641fabeda7efc53b44c92c197d3917d198c64",
    "protected_raised": "c91a3d0f12d18afb2a55acde7966652b895caf4dd563f4e8455d125493d3d69b",
    "proxy_affected": "a537050800b88601b6b306a38ed91531081c15e9246f643a3cb8a54e29ef0460",
    "underlying_ordinary": "23962d184bb8e2b65d514a30ecc741161a841faebc1d17403dc3272e73bed4b3",
    "connected_material_only": "f1a715b687a1fe381db3d6a7097d5288677ce1c4099e2d7de3266a8cb5cd7ab1",
    "connected_strict": "d4189661f20553b72be026c33fa6b1e067bc0143344aeb11eb135a0fe5f4a4c1",
    "residual_contact": "e4188754de2e739654acc1192d9822122d729ebd7d7fb47fd9d8b5500a97c346",
}


def _load(path):
    return json.loads(path.read_bytes())


def _registered(stage_dir, fit):
    for key, digest in CONTROL.items():
        path = stage_dir / key
        _require(path.is_file() and project.sha(path) == digest, "Expected B38 " + key)
    _require(project.sha(fit) == FIT_SHA256, "Stale departure fit")
    return _load(stage_dir / "stage.json"), _load(fit)


def _xz(xy, origin):
    return (np.asarray(xy) - origin) * [1, -1]


def _proposal(at, origin, fit):
    core, lip = [], []
    for run in fit["runs"]:
        rows = run["anchors"]
        s = np.array([a["s"] for a in rows])
        sides = []
        for edge in ("right_xy", "left_xy"):
            sides.append(_xz([a[edge] for a in rows], origin))
        core.append(sh.Polygon(np.vstack([sides[0], sides[1][::-1]])))
        low, high = [
            _xz(at(s, np.array([a[k] for a in rows])), origin) for k in ("lo", "hi")
        ]
        lip.append(sh.Polygon(np.vstack([low, high[::-1]])))
    _require(
        all(g.is_valid for g in [*core, *lip])
        and len(core) == 2
        and not core[0].intersects(core[1])
        and not lip[0].intersects(lip[1]),
        "Crossed survey gap",
    )
    return sh.union_all(core), sh.union_all(lip)


def _decks(stage_dir, stage):
    _, _, grid, _ = apron.surface(stage_dir, stage)
    v, _ = terrain_ir._arrays(*apron.glb(stage_dir / "collision.glb"), 0, acr.CODE)
    meta = stage["validation"]
    rows = meta["gate_rows"][-1] + 1
    full = v[: rows * meta["columns"]].reshape(rows, meta["columns"], 3)
    _require(
        acr._position_digest(full) == meta["position_sha256"], "Stale collision deck"
    )
    decks = [sh.Polygon(perimeter(g)[:, [0, 2]]) for g in (grid, full)]
    _require(all(x.is_valid for x in decks), "Invalid B38 deck")
    return decks


def _obstructions(stage, scene, v, triangles):
    obj = stage["objects"]
    items = obj["instances"]
    old = [i for i in items if i["template"] in PROXY]
    rest = [i for i in items if i["template"] not in PROXY]
    _require([i["template"] for i in old] == PROXY, "Missing departure templates")

    def test(instances, scenery):
        model = {**stage, "objects": {**obj, "instances": instances}}
        tree = apron.obstacles(model, scenery, v)
        indices, _ = tree.query(triangles, predicate="dwithin", distance=0.02)
        mask = np.zeros(len(triangles), bool)
        mask[indices] = True
        return mask

    before = test(items, scene)
    proxy = test(old, {"features": []})
    remaining = test(rest, scene)
    _require(np.array_equal(before, proxy | remaining), "Obstacle partition changed")
    return proxy, remaining


def _survey(stage_dir, stage, at, line, area, origin, window):
    path = Path("data/processed/skyline")
    settings = Path("routes/skyline.aprons.toml")
    scene = path / "scenery.geojson"
    source = path / "junctions/cloud.npz"
    receipt = _load(stage_dir / "render/touge_apron.json")
    _require(
        project.sha(settings) == receipt["settings_sha256"]
        and project.sha(scene) == stage["validation"]["roadside"]["scenery_sha256"]
        and project.sha(source) == receipt["ground_sha256"],
        "Stale B38 surface sources",
    )
    v, f, old_paving = apron.read_surface(stage_dir)
    world = v[:, [0, 2, 1]].astype(float) * [1, -1, 1] + [*origin, 0]
    tiles = {}
    with np.load(source) as cloud:
        indices, _, survey, _ = aprons.inspect(
            area, line, at, world, f, cloud["p"], cloud["cls"], tiles
        )
    _require(
        all(receipt["tiles"][k] == value for k, value in tiles.items()),
        "Unregistered ortho",
    )
    box = np.array(window.bounds).reshape(2, 2)
    near = np.all((world[:, :2] >= box[0] - 8) & (world[:, :2] <= box[1] + 8), axis=1)
    local = np.flatnonzero(near[f].any(1))
    ids = local[sh.intersects(sh.polygons(world[f[local], :2]), window)]
    polygons = sh.polygons(world[f[ids], :2])
    mask = sh.covers(area["bounds"], polygons)
    split = sh.intersects(sh.union_all([g for _, g in area["cuts"]]), polygons)
    inside = mask & ~split
    _require(np.array_equal(np.isin(ids, indices), inside), "Survey selection changed")
    labels = np.full(len(ids), "outside", dtype="<U18")
    labels[split] = "split"
    labels[inside] = survey[np.searchsorted(indices, ids[inside])]
    proxy, remaining = _obstructions(
        stage, _load(scene), v, sh.polygons(v[f[ids]][:, :, [0, 2]])
    )
    _require(
        not np.any(np.isin(ids[inside & (proxy | remaining)], old_paving)),
        "Previously paved obstacle",
    )
    return ids, f[ids], v[f[ids]], labels, proxy, remaining, tiles


def _terminal(stage_dir, ids, indices, xyz):
    v, f, p, g, w, c = tapered_median.read_surface(stage_dir)
    _require(
        np.array_equal(f[ids], indices) and np.array_equal(v[indices], xyz),
        "Moved or remapped terrain faces",
    )
    island = _load(stage_dir / "render/touge_island_finish.json")["faces"]
    role = np.full(len(ids), "ground", dtype="<U12")
    for key, faces in [
        ("apron", p),
        ("gutter", g),
        ("white", w),
        ("concrete", c),
        ("island", island),
    ]:
        hit = np.isin(ids, faces)
        _require(np.all(role[hit] == "ground"), "Conflicting terminal masks")
        role[hit] = key
    return role


def _edge(a, b):
    return (min(a, b), max(a, b))


def _adjacency(f, xy, selected, apron_mask):
    """Exact shared indices. A touching corner does not connect two patches."""
    index = defaultdict(list)
    paved = set()
    lengths = {}
    for k in np.flatnonzero(selected | apron_mask):
        for i in range(3):
            edge = _edge(f[k, i], f[k, i - 1])
            if apron_mask[k]:
                paved.add(edge)
            else:
                index[edge].append(k)
                lengths[edge] = float(np.linalg.norm(xy[k, i] - xy[k, i - 1]))
    next_to = defaultdict(list)
    shared = np.zeros(len(selected))
    for edge, members in index.items():
        _require(
            len(members) + int(edge in paved) <= 2, "Non-manifold candidate boundary"
        )
        if edge in paved:
            shared[members[0]] += lengths[edge]
        if len(members) == 2:
            i, j = members
            next_to[i].append(j)
            next_to[j].append(i)
    todo = set(np.flatnonzero(selected))
    groups = []
    while todo:
        start = min(todo)
        todo.remove(start)
        component = []
        stack = [start]
        while stack:
            i = stack.pop()
            component.append(i)
            for other in next_to[i]:
                if other in todo:
                    stack.append(other)
                    todo.remove(other)
        groups.append(np.array(sorted(component)))
    return groups, shared


def _overlap(faces, deck):
    hits = sh.intersects(deck, faces)
    result = np.zeros(len(faces))
    result[hits] = sh.area(sh.intersection(faces[hits], deck))
    return result


def _groups(ids, xyz, f, faces, paving, mask, deck, collision, core, lip):
    components, shared = _adjacency(f, xyz[:, :, [0, 2]].astype(float), mask, paving)
    labels = np.full(len(ids), -1, int)
    joined = np.zeros(len(ids), bool)
    records = []
    for n, ix in enumerate(components):
        labels[ix] = n
        shape = sh.union_all(faces[ix])
        length = float(shared[ix].sum())
        joined[ix] = length > 0
        overlap = shape.intersection(collision)
        coords = sh.get_coordinates(overlap)
        peak = (
            float(sh.distance(deck.boundary, sh.points(coords)).max())
            if len(coords)
            else 0.0
        )
        records.append(
            {
                "component": n,
                "ids": ids[ix].tolist(),
                "count": len(ix),
                "area_m2": shape.area,
                "shared_apron_m": length,
                "shared_display_road_m": shape.boundary.intersection(
                    deck.boundary
                ).length,
                "core_gap_m": shape.distance(core),
                "lip_gap_m": shape.distance(lip),
                "display_overlap_m2": shape.intersection(deck).area,
                "collision_overlap_m2": overlap.area,
                "max_rim_residual_m": peak,
            }
        )
    return records, labels, joined


def _summary(ids, xyz, areas, select):
    return {
        "count": int(select.sum()),
        "ids": ids[select].tolist(),
        "area": float(areas[select].sum()),
        "tri_sha256": hashlib.sha256(
            np.ascontiguousarray(xyz[select], dtype="<f4").tobytes()
        ).hexdigest(),
    }


def _audit(ids, f, xyz, labels, proxy, remaining, role, deck, collision, core, lip):
    _require(
        len(ids) > 0
        and (np.diff(ids) > 0).all()
        and f.shape == (len(ids), 3)
        and xyz.shape == (len(ids), 3, 3)
        and np.isfinite(xyz).all(),
        "Expected ordered B38 terrain faces",
    )
    faces = sh.polygons(xyz[:, :, [0, 2]])
    areas = sh.area(faces)
    _require((areas > 0).all(), "Invalid terrain triangle")
    inside = ~np.isin(labels, ["split", "outside"])
    previous = inside & (proxy | remaining)
    ordinary = inside & proxy & ~remaining & (labels == "supported")
    touch = sh.intersects(core, faces)
    rise = sh.intersects(lip, faces)
    on_road = _overlap(faces, deck)
    on_contact = _overlap(faces, collision)
    material = ordinary & (role == "ground") & ~touch & (on_road == 0)
    strict = material & (on_contact == 0)
    versions = {}
    masks = {
        "proxy_affected": proxy,
        "protected_split": labels == "split",
        "protected_raised": labels == "raised",
        "previous_obstacle": previous,
        "proxy_obstacle": inside & proxy,
        "only_proxy": inside & proxy & ~remaining,
        "other_obstacle": inside & remaining,
        "underlying_ordinary": ordinary,
        "excluded_proxy_split": proxy & (labels == "split"),
        "underlying_raised": proxy & (labels == "raised"),
        "core_contact": ordinary & touch,
        "measured_lip_contact": ordinary & rise,
        "terminal_reserved": ordinary & (role != "ground"),
        "display_overlap": ordinary & (on_road > 0),
        "collision_overlap": ordinary & (on_contact > 0),
    }
    component = {}
    for name, test in (("material_only", material), ("strict", strict)):
        groups, index, joined = _groups(
            ids, xyz, f, faces, role == "apron", test, deck, collision, core, lip
        )
        versions[name] = groups
        component[name] = index
        masks["screened_" + name] = test
        masks["connected_" + name] = joined
    masks["connected_ordinary"] = masks["connected_strict"]
    masks["residual_contact"] = masks["connected_material_only"] & (on_contact > 0)
    records = []
    for j, idx in enumerate(ids):
        controls = []
        if labels[j] != "supported":
            controls.append(str(labels[j]))
        if not proxy[j]:
            controls.append("no_proxy_hold")
        if remaining[j]:
            controls.append("remaining_obstacle")
        if role[j] != "ground":
            controls.append("reserved_" + role[j])
        if touch[j]:
            controls.append("core_contact")
        if on_road[j] > 0:
            controls.append("display_deck")
        if material[j] and not masks["connected_material_only"][j]:
            controls.append("no_material_apron_edge")
        if on_contact[j] > 0:
            controls.append("collision_rim_residual")
        if strict[j] and not masks["connected_strict"][j]:
            controls.append("no_strict_apron_edge")
        if rise[j]:
            controls.append("estimated_lip_contact")
        records.append(
            {
                "id": int(idx),
                "indices": f[j].tolist(),
                "xyz": xyz[j].tolist(),
                "area_m2": float(areas[j]),
                "role": str(role[j]),
                "survey": str(labels[j]),
                "prior_obstacle": bool(previous[j]),
                "reason": controls[0] if controls else "screened",
                "controls": controls,
                "component": int(component["material_only"][j]),
                "strict_component": int(component["strict"][j]),
                "collision_overlap_m2": float(on_contact[j]),
                "display_overlap_m2": float(on_road[j]),
            }
        )
    return {
        "groups": {
            name: _summary(ids, xyz, areas, mask) for name, mask in masks.items()
        },
        "components": versions,
        "faces": records,
    }


def review(stage_dir, fit_path):
    stage, fit = _registered(stage_dir, fit_path)
    ref = stage["coordinates"]["origin"]
    origin = np.array([ref["easting"], ref["northing"]])
    _require(ref["crs"] == "EPSG:6676" and stage["id"] == "skyline", "Unexpected axes")
    line, at, areas = aprons.outlines(Path("routes/skyline.aprons.toml"))
    area = next(a for a in areas if a["id"] == "hakone-toll")
    a, b, lo, hi = WINDOW
    s = np.linspace(a, b, int((b - a) * 4) + 2)
    window = sh.Polygon(
        np.vstack([at(s, np.full_like(s, lo)), at(s, np.full_like(s, hi))[::-1]])
    )
    core, lip = _proposal(at, origin, fit)
    ids, f, xyz, labels, proxy, remaining, tiles = _survey(
        stage_dir, stage, at, line, area, origin, window
    )
    role = _terminal(stage_dir, ids, f, xyz)
    # Clip only outside the comparison window to bound polygon intersection work.
    local = sh.Polygon(_xz(sh.get_coordinates(window.exterior), origin)).buffer(12)
    deck, collision = [r.intersection(local) for r in _decks(stage_dir, stage)]
    _require(
        sh.covers(local, sh.multipoints(xyz[:, :, [0, 2]].reshape(-1, 2))),
        "Window clipped a face",
    )
    report = _audit(
        ids, f, xyz, labels, proxy, remaining, role, deck, collision, core, lip
    )
    for name, digest in REVIEWED.items():
        _require(
            report["groups"][name]["tri_sha256"] == digest,
            "Changed B38 comparison " + name,
        )
    manifest = _load(stage_dir / "render/touge_apron.json")
    return {
        "schema": "touge.proxy-review.v1",
        "control": "B38",
        "trial": True,
        "frame": "GRS+ primitive 1. Zero-based terrain triangle IDs in ascending order.",
        "axes": "Stage IR x east, y up (original survey elevation), z south. Metres. Horizontal origin below.",
        "origin": ref,
        "window": WINDOW,
        "hash_format": "IR XYZ corners in index order, little-endian float32, ascending face ID",
        "sha256": {
            **CONTROL,
            "fit": FIT_SHA256,
            "settings": manifest["settings_sha256"],
            "ground": manifest["ground_sha256"],
            "scenery": stage["validation"]["roadside"]["scenery_sha256"],
            "original_display": manifest["surface_sha256"],
            "original_apron": manifest["refined_sha256"],
            "scripts/review_proxy.py": project.sha(Path(__file__)),
        },
        "surface_sha256": CONTROL["render/touge_tapered_surface.glb"],
        "ortho": tiles,
        "counterfactual_templates": PROXY,
        "credit": aprons.CREDIT,
        "limits": [
            "A projection study only. No changes to the stage, collision, materials or holds.",
            "Material-only uses the displayed boundary. Strict also rejects every positive collision overlap.",
            "Shared edges require exact vertex IDs. The measured lip remains an independent warning.",
            "The amber tip and other attached shapes are included in the hypothetical removal.",
        ],
        **report,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "stage", type=Path, help="Original prepared B38 stage directory"
    )
    parser.add_argument(
        "--fit", type=Path, required=True, help="Registered Hakone median JSON"
    )
    parser.add_argument(
        "--output", type=Path, required=True, help="New private JSON file"
    )
    args = parser.parse_args()
    _require(
        args.output.suffix.lower() == ".json" and not args.output.exists(),
        "Write a new report.json",
    )
    _require(
        not any(
            args.output.resolve().is_relative_to(p.resolve())
            for p in (
                args.stage,
                Path("routes"),
                Path("data/raw"),
                Path("data/processed"),
            )
        ),
        "Keep the report outside the stage and survey",
    )
    result = review(args.stage, args.fit)
    text = json.dumps(
        result, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf8", newline="\n") as stream:
        stream.write(text + "\n")


if __name__ == "__main__":
    main()

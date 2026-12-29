"""Assign existing display faces to the apron finish. No height or collision edits."""

import argparse
import hashlib
import json
import tomllib
from pathlib import Path

import numpy as np
import shapely as sh

from integrations import apron, stage_preview, verge_sites
from touge import aprons, project, terrain_ir
from touge.acr import _require
from touge.terrain import perimeter

SURFACE = "render/touge_extended_surface.glb"
LAYERS = {"ground", "touge_apron", "touge_plaza_kerb", "touge_plaza_nose"}
REVIEW_SHA256 = "ec112231656fa19faadbd6cd6d3f079abfd51e194f44f2647a5b44e19547564e"


def select(triangles, bounds, window, kerbs, paved, kerb_limit):
    """Entire faces only. The kerb exception applies only at positive overlap."""
    inside = sh.covered_by(triangles, bounds)
    selected = inside & sh.covered_by(triangles, window)
    if paved is not None:
        # A gap can meet the road on one side and separate strips on the other.
        rings = [sh.Polygon(r) for part in sh.get_parts(paved) for r in part.interiors]
        if rings:
            selected |= inside & sh.covered_by(triangles, sh.union_all(rings))
    if kerb_limit:
        _require(0 < kerb_limit <= 0.40, "Unreviewed kerb reach")
        nearby = np.flatnonzero(~selected & sh.intersects(triangles, kerbs))
        touched = triangles[nearby]
        hit = sh.area(sh.intersection(touched, kerbs)) > 0
        corners = sh.get_coordinates(touched).reshape(-1, 4, 2)[:, :3]
        within = sh.distance(kerbs, sh.points(corners)).max(axis=1) <= kerb_limit
        selected[nearby] = hit & within & sh.covered_by(touched, window)
    return selected


def runs(ids):
    """Sorted half-open triangle ranges, independent of byte and index offsets."""
    a = np.asarray(ids)
    _require(
        a.ndim == 1
        and a.dtype.kind in "iu"
        and len(a)
        and a[0] >= 0
        and np.all(a[1:] > a[:-1]),
        "Expected ordered unique triangle IDs",
    )
    return [
        [int(group[0]), int(group[-1]) + 1]
        for group in np.split(a, np.flatnonzero(np.diff(a) != 1) + 1)
    ]


def _keys(xyz):
    return np.ascontiguousarray(xyz, dtype="<f4").reshape(-1, 9).view("V36").ravel()


def match_faces(positions, faces, wanted):
    """Resolve ordered corners to the final display TIN, never to collision."""
    lower, upper = wanted.min((0, 1)), wanted.max((0, 1))
    near = np.all((positions >= lower) & (positions <= upper), axis=1)
    ids = np.flatnonzero(near[faces].all(axis=1))
    keys = _keys(positions[faces[ids]])
    targets = _keys(wanted)
    order = keys.argsort()
    left = np.searchsorted(keys[order], targets)
    right = np.searchsorted(keys[order], targets, side="right")
    _require(np.all(right - left == 1), "Missing, reversed or ambiguous display face")
    out = ids[order[left]]
    _require(len(np.unique(out)) == len(out), "Repeated display face")
    return out


def partition(grass, paving, selected):
    """Transfer final surface IDs between two material lists for a new export."""
    grass, paving, selected = map(np.asarray, (grass, paving, selected))
    for a in (grass, paving, selected):
        runs(a)
    mask = np.isin(grass, selected)
    _require(
        mask.sum() == len(selected) and not np.intersect1d(grass, paving).size,
        "Only unassigned grass can become paving",
    )
    return grass[~mask], np.sort(np.r_[paving, selected])


def transfer(prepared, review, grass, paving):
    """Opt-in, in-memory assignment for the terminal terrain material pass.

    Input and output arrays are face IDs of the final GRS+ primitive. The
    caller has already removed all paint, gutters, kerbs and reserved faces.
    """
    raw = review.read_bytes()
    _require(hashlib.sha256(raw).hexdigest() == REVIEW_SHA256, "Wrong toll review")
    data = json.loads(raw)
    _require(
        all(
            project.sha(prepared / key) == value
            for key, value in data["inputs"].items()
        ),
        "Changed toll parent",
    )
    selected = np.concatenate([np.arange(a, b) for a, b in data["surface"]])
    _require(
        len(selected) == sum(row["count"] for row in data["gates"]),
        "Incomplete toll surface register",
    )
    return partition(np.sort(grass), np.sort(paving), selected)


def _local(mesh, bounds, origin):
    vertices, faces = mesh
    lo, hi = np.array(bounds.bounds).reshape(2, 2)
    en = vertices[:, :2] + origin[:2]
    close = np.all((en > lo - 8) & (en < hi + 8), axis=1)
    ids = np.flatnonzero(close[faces].any(axis=1))
    return ids, sh.polygons(en[faces[ids]])


def generate(prepared, preview, config):
    register = tomllib.loads(config.read_text(encoding="utf8"))
    route = config.name.split(".")[0]
    source = config.with_name(route + ".aprons.toml")
    plaza = config.with_name(route + ".plazas.toml")
    index = json.loads((preview / "index.json").read_bytes())
    layers = {
        row["name"]: row["sha256"] for row in index["meshes"] if row["name"] in LAYERS
    }
    _require(
        index["project"] == route
        and index["axes"] == "ENU"
        and index["surface"] == "visual"
        and index["frame"] == register["frame"]
        and index["origin"] == register["origin"]
        and layers == register["layers"]
        and set(layers) == LAYERS
        and project.sha(source) == register["aprons_sha256"]
        and project.sha(plaza) == register["plazas_sha256"]
        and set(register["inputs"]) == {SURFACE, "stage.json", "collision.glb"}
        and all(
            index["hashes"].get(name) == digest == project.sha(prepared / name)
            for name, digest in register["inputs"].items()
        ),
        "Toll review does not match the displayed survey",
    )
    origin = np.array(index["origin"])
    _, at, regions = aprons.outlines(source)
    areas = {r["id"]: r for r in regions}
    meshes = {k: verge_sites._mesh(preview, index, k) for k in LAYERS}
    stage = json.loads((prepared / "stage.json").read_bytes())
    _, _, grid, _ = apron.surface(prepared, stage)
    deck = sh.Polygon(perimeter(grid)[:, [0, 2]] * [1, -1] + origin[:2])
    _require(deck.is_valid, "Invalid through lane")
    points, faces = terrain_ir._arrays(
        *apron.glb(prepared / SURFACE), 1, terrain_ir.GRASS
    )
    xyz = stage_preview.local(points, origin[2]).astype("<f4")
    v, f = meshes["ground"]
    report = []
    all_ids = []
    all_tin = []
    for gate in register["gate"]:
        region = areas[gate["id"]]
        lo, hi = gate["window_m"]
        _require(
            region["roof"] and lo < region["roof"][0] < region["roof"][1] < hi,
            "Gate window must contain a registered toll roof",
        )
        window = aprons.polygon([[lo, -14, 14], [hi, -14, 14]], at, (lo, hi))
        bounds = region["bounds"]
        ids, triangles = _local(meshes["ground"], bounds, origin)
        shapes = []
        for key in ("touge_plaza_kerb", "touge_plaza_nose"):
            _, p = _local(meshes[key], window, origin)
            shapes.extend(p[(sh.area(p) > 0) & sh.intersects(p, window)])
        _require(len(shapes) > 0, "Missing booth islands")
        kerbs = sh.union_all(shapes)
        local_deck = deck.intersection(sh.box(*bounds.buffer(20).bounds))
        paved = None
        if gate["fill_enclosed"]:
            _, ap = _local(meshes["touge_apron"], bounds, origin)
            paved = local_deck | sh.union_all(ap)
        take = select(triangles, bounds, window, kerbs, paved, gate["kerb_limit_m"])
        chosen = ids[take]
        area = sh.area(triangles[take]).sum()
        _require(
            len(chosen) == gate["count"] and abs(area - gate["area_m2"]) < 1e-6,
            f"Recheck {gate['id']} surface registration",
        )
        _require(
            sh.area(sh.intersection(triangles[take], local_deck)).sum() < 1e-7,
            "Toll finish overlaps the displayed road",
        )
        if paved is not None:
            filled = paved | sh.union_all(triangles[take])
            _require(
                not sh.get_num_interior_rings(sh.get_parts(filled)).any(),
                "Unresolved paving holes",
            )
        corners = v[f[chosen]]
        tin = match_faces(xyz, faces, corners)
        report.append(
            {
                "id": gate["id"],
                "count": len(chosen),
                "area_m2": round(float(area), 6),
                "ordered_sha256": hashlib.sha256(_keys(corners).tobytes()).hexdigest(),
            }
        )
        all_ids.extend(chosen)
        all_tin.extend(tin)
    return {
        "version": 1,
        "project": route,
        "frame": index["frame"],
        "origin": index["origin"],
        "layers": layers,
        "inputs": register["inputs"],
        "credit": register["credit"],
        "gates": report,
        "ground": runs(sorted(all_ids)),
        "surface": runs(sorted(all_tin)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path)
    parser.add_argument("preview", type=Path)
    parser.add_argument(
        "--config", type=Path, default=Path("routes/skyline.toll-paving.toml")
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    plan = generate(args.prepared, args.preview, args.config)
    data = (
        json.dumps(plan, separators=(",", ":"), ensure_ascii=False, sort_keys=True)
        + "\n"
    ).encode()
    if args.out.exists():
        _require(
            args.out.read_bytes() == data, "Output already contains another review"
        )
    else:
        with args.out.open("xb") as out:
            out.write(data)
    print(hashlib.sha256(data).hexdigest(), len(data), plan["gates"])


if __name__ == "__main__":
    main()

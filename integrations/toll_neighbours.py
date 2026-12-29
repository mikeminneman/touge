"""Paired visual revision of the five roadside buildings and Hakone name."""

import hashlib
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh

from integrations import route_signs as rs
from integrations import toll_checks as checks
from integrations import (
    toll_detail,
    toll_facades,
    toll_lettering,
    toll_sightlines,
)
from integrations import toll_models as models
from integrations import toll_neighbours_survey as survey
from integrations import toll_stations_native as native
from touge.acr import _require
from touge.project import sha

OUT = rs.SITE / "toll-neighbours"
EXPORT = Path("build/skyline/toll-neighbours")
MASKS = {"clay": (108, 0), "siding": (128, 164), "slate": (324, 328)}
SITES = ("hakone", "minami")


def masks(tri, sites, role):
    groups = {}
    for site, expected in zip(SITES, MASKS[role], strict=True):
        origin = sites[site]["origin_EN_m"]
        inside = np.linalg.norm(tri[:, :, :2] - origin, axis=2) < 60
        full = inside.all(1)
        _require(
            np.array_equal(inside.any(1), full) and full.sum() == expected,
            "Split or stale landmark group",
        )
        groups[site] = full
    _require(np.all(sum(groups.values()) == 1), "Unknown landmark faces")
    return groups


def variants(folder, scene, sites, additions):
    result = {key: {"replace": [], "meshes": []} for key in (*SITES, "both")}
    cuts = {}
    for role in MASKS:
        name = "touge_landmark_" + role
        spec = next(m for m in scene["meshes"] if m["name"] == name)
        path = rs.ARCHIVE / spec["file"]
        texture = spec["texture"]
        _require(
            sha(path) == spec["sha256"]
            and sha(rs.ARCHIVE / texture) == spec["texture_sha256"],
            "Changed landmark model",
        )
        shutil.copyfile(rs.ARCHIVE / texture, folder / texture)
        n = spec["vertices"]
        v = np.fromfile(path, "<f4", n * 8).reshape(-1, 8)
        f = np.fromfile(path, "<u4", offset=32 * n).reshape(-1, 3)
        groups = masks(v[f, :3] + scene["origin"], sites, role)
        cuts[name] = {
            "sha256": spec["sha256"],
            "triangles": len(f),
            "remove_ranges": {key: models.cuts(mask) for key, mask in groups.items()},
        }
        for key, row in result.items():
            chosen = np.ones(len(f), bool) if key == "both" else groups[key]
            if chosen.any():
                row["replace"].append(name)
                if not chosen.all():
                    idx, seq = np.unique(f[~chosen], return_inverse=True)
                    spec = models.store(
                        folder, f"toll_{key}_{name}", texture, v[idx], seq, "retained"
                    )
                    row["meshes"].append(spec)
    for key, row in result.items():
        for site in SITES:
            if key in (site, "both"):
                row["meshes"].extend(additions[site])
    return result, cuts


def corrected(folder, scene, gate, old):
    picture, tiles = models.atlas()
    texture = "toll_finish.png"
    path = models.OUTPUT / texture
    # Compare both the raster and original fascia geometry before replacement.
    g = models.Station(gate, tiles)
    models.layout(g, "hakone")
    meta = next(m for m in old["meshes"] if m["group"] == "roof")
    origin = np.array(scene["origin"])
    _, before, faces = next(g.meshes(origin))
    _require(
        meta["name"] == "toll_hakone_roof"
        and sha(path) == meta["texture_sha256"]
        and hashlib.sha256(
            before.astype("<f4").tobytes() + faces.astype("<u4").tobytes()
        ).hexdigest()
        == meta["sha256"],
        "Changed parent lettering or model",
    )
    from PIL import Image

    with Image.open(path) as other:
        _require(np.array_equal(picture, other), "Changed gate atlas artwork")
    shutil.copyfile(path, folder / texture)
    receipt = toll_lettering.apply(g)
    _, v, f = next(g.meshes(origin))
    _require(
        np.array_equal(v[: len(before), :6], before[:, :6])
        and np.array_equal(f[: len(faces)], faces)
        and len(f) == 5728,
        "Shifted original roof",
    )
    spec = models.store(folder, "toll_hakone_inscription", texture, v, f, "roof")
    return spec, receipt


def extract(folder, scene, origin, keys):
    found = []
    for key in keys:
        v, f = rs.read_mesh(folder, scene, key)
        keep = (np.linalg.norm(v[:, :2] - origin, axis=1) < 70)[f].any(1)
        found.append(v[f[keep]])
    return np.vstack(found)


def landing_check(panels, ground):
    top = panels[:, [[0, 1, 2], [2, 3, 0]]].reshape(-1, 3, 3)
    a, b = checks.project(top), checks.project(ground)
    i, j = sh.STRtree(b).query(a, predicate="intersects")
    projected = sh.intersection(a[i], b[j])
    _require(
        len(i) > 0 and abs(sh.area(projected).sum() - sh.area(a).sum()) < 1e-5,
        "Missing landing terrain",
    )
    xy, ids = sh.get_coordinates(projected, return_index=True)
    delta = checks.surface_at(top[i[ids]], xy) - checks.surface_at(ground[j[ids]], xy)
    _require(
        delta.min() > 0.009 and delta.max() < 0.70,
        f"Landing contact error {delta.min():.4f} to {delta.max():.4f} m",
    )
    return float(delta.min())


def coverage(house, surface, origin):
    # Sample the whole wall base at <=0.5 m spacing, including the steps.
    wall = house.wall.exterior
    line = sh.get_coordinates(sh.segmentize(wall, 0.5))
    points = line @ house.basis[:2, :2] + house.base[:2]
    i, j = sh.STRtree(checks.project(surface)).query(
        sh.points(points), predicate="intersects"
    )
    _require(len(np.unique(i)) == len(points), "Incomplete forecourt")
    z = checks.surface_at(surface[j], points[i]) - house.level
    _require(z.min() > -1.32 and z.max() < 1.22, "Foundation misses terrain")
    panels = (np.asarray(house.landings) @ house.basis + (house.base - origin)).astype(
        "<f4"
    ) + origin
    return {
        "samples": len(points),
        "low_m": float(z.min()),
        "high_m": float(z.max()),
        "landing_gap_m": landing_check(panels, surface),
    }


def triangle_data(root, spec, origin):
    path = root / spec["file"]
    _require(sha(path) == spec["sha256"], "Unregistered neighbour mesh")
    n = spec["vertices"]
    v = np.fromfile(path, "<f4", n * 8).reshape(-1, 8)
    f = np.fromfile(path, "<u4", offset=32 * n).reshape(-1, 3)
    _, _, splits = native.prepare_vertices(v, f, origin[2])
    _require(splits == 0 or spec["group"] == "fittings", "Folded building faces")
    return v[f, :3] + origin


def check(folder, scene, records, models_index, added, houses):
    results = {}
    origin = scene["origin"]
    civil_dir = rs.SITE / "civil"
    civil = json.loads((civil_dir / "index.json").read_bytes())
    for key, extra in added.items():
        site = records["sites"][key]
        o = site["origin_EN_m"]
        ground = extract(rs.ARCHIVE, scene, o, ["ground"])
        road = extract(rs.ARCHIVE, scene, o, ["road"])
        paint = extract(
            rs.ARCHIVE,
            scene,
            o,
            ["paint", "touge_flank", "touge_vermilion", "touge_approach_paint"],
        )
        revised = extract(civil_dir, civil, o, ["paint", "civil_yellow", "civil_40"])
        _require(
            np.array_equal(road, extract(civil_dir, civil, o, ["road"])),
            "Stale civil lane",
        )
        originals = models_index["stations"][key]["meshes"]
        gate = [
            triangle_data(models.OUTPUT, spec, origin)
            for spec in originals
            if not (key == "hakone" and spec["group"] == "roof")
        ]
        others = {}
        for spec in extra:
            tri = triangle_data(folder, spec, origin)
            if spec["group"] == "roof":
                gate.append(tri)
            else:
                others[spec["group"]] = tri
        g = np.vstack(gate)
        overhead = checks.gap(g, road)
        _require(
            abs(overhead - models_index["stations"][key]["clearance"]) < 1e-4,
            "Changed booth clearance",
        )
        footprint = sh.union_all(checks.project(g))
        site_checks = {}
        prev = []
        for name, tri in others.items():
            outline = sh.union_all(checks.project(tri))
            gap = float(sh.distance(footprint, outline))
            _require(
                gap > 0.5 and all(sh.distance(a, outline) > 0.1 for a in prev),
                "Overlapping buildings or gate",
            )
            prev.append(outline)
            lane = checks.setback(tri, road)
            _require(lane > 1.5, "Encroachment on lane")
            site_checks[name] = {
                "lane_gap_m": lane,
                "paint_gap_m": checks.setback(tri, np.vstack([paint, revised])),
                "gate_gap_m": gap,
                "terrain": coverage(houses[name], ground, origin),
            }
        sight = toll_sightlines.audit(key, np.vstack([g, *others.values()]))
        _require(sight["clear"], "New sightline obstruction")
        results[key] = {
            "overhead_m": overhead,
            "sightlines": sight,
            "buildings": site_checks,
        }
    return results


def build(folder, exports):
    scene, parent = toll_detail.sources(rs.ARCHIVE, models.OUTPUT)
    rec = survey.load()
    _require(sha(models.REGISTER) == models.PIN, "Changed survey parent")
    ref = json.loads(models.REGISTER.read_bytes())
    for key in SITES:
        for field in ("origin_EN_m", "forward_EN", "left_EN"):
            _require(
                np.allclose(
                    rec["sites"][key][field],
                    ref["gates"][key][field],
                    atol=1e-7,
                    rtol=0,
                ),
                "Wrong building frame",
            )
    image, tiles = toll_facades.atlas()
    texture = "toll_yard.png"
    image.save(folder / texture)
    houses = {}
    added = {key: [] for key in SITES}
    for name, r in rec["roofs"].items():
        key = "hakone" if name.startswith("N") else "minami"
        h = toll_facades.House(r, rec["sites"][key], tiles)
        houses[name] = h
        h.draw()
        _, v, f = next(h.meshes(np.array(scene["origin"])))
        added[key].append(
            models.store(folder, "toll_" + name.lower(), texture, v, f, name)
        )
    sign, receipt = corrected(
        folder, scene, ref["gates"]["hakone"], parent["stations"]["hakone"]
    )
    added["hakone"].append(sign)
    options, plan = variants(folder, scene, rec["sites"], added)
    results = check(folder, scene, rec, parent, added, houses)
    assets = []
    for key, parts in added.items():
        homes = [m for m in parts if m["group"] != "roof"]
        assets.append(models.export(folder, exports, key + "-buildings", homes))
        # Assembled review models use the original gate hardware at its own pivot in the common frame.
        joint = list(parts)
        for m in parent["stations"][key]["meshes"]:
            if key == "hakone" and m["group"] == "roof":
                continue
            shutil.copyfile(models.OUTPUT / m["file"], folder / m["file"])
            joint.append(m)
        assets.append(models.export(folder, exports, key + "-ensemble", joint))
        for m in joint[len(parts) :]:
            (folder / m["file"]).unlink()
    report = {
        k: parent[k]
        for k in (
            "version",
            "project",
            "archive",
            "archive_sha256",
            "origin",
            "frame",
            "axes",
            "collision_changed",
            "credit",
        )
    }
    report.update(
        model_manifest_sha256=toll_detail.MODEL,
        roof_register_sha256=sha(survey.REGISTER),
        variants=options,
        replacements=plan,
        checks=results,
        lettering=receipt,
        assets=assets,
        interpretation="Visual interpretation. Wall openings, colours, thresholds and fixtures are estimates. No physical surface changes.",
    )
    return report


def generate():
    OUT.mkdir(parents=True, exist_ok=True)
    EXPORT.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=OUT) as tmp, TemporaryDirectory(dir=EXPORT) as ex:
        folder, exports = Path(tmp), Path(ex)
        report = build(folder, exports)
        for path in exports.iterdir():
            path.replace(EXPORT / path.name)
        for path in folder.iterdir():
            path.replace(OUT / path.name)
        target = folder / "index.json"
        target.write_text(
            json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
            encoding="utf8",
            newline="\n",
        )
        target.replace(OUT / target.name)
    return report


if __name__ == "__main__":
    data = generate()
    print(json.dumps(data["checks"], indent=2))

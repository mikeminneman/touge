"""Replay an opt-in island display proposal against one matched local preview."""

import argparse
import json
import struct
import sys
import tomllib
import zipfile
from pathlib import Path

import laspy
import numpy as np
import shapely as sh
from scipy.spatial.transform import Rotation

from touge import project, survey
from touge.acr import _require as need

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from integrations import (
        gutter_extension,
        median_review,
        plaza,
        skyline_preview,
    )
    from integrations import stage_preview as pv
    from scripts import exit_kerb_demo as demo
    from scripts import exit_kerb_geometry as geom
finally:
    sys.path.pop(0)
REGISTER = ROOT / "routes/skyline.exit-kerb.toml"
NAMES = [f"touge_plaza_{n:04d}" for n in range(62, 68)]
KERB = "touge_plaza_kerb"


def read(path):
    return json.loads(path.read_bytes())


def exact(path, pin):
    need(project.sha(path) == pin, "Changed survey, mesh or archive input")


def local(parent, value):
    need(
        isinstance(value, str) and not value.startswith(("//", "\\\\")),
        "Local manifest required",
    )
    return (parent / value).resolve(strict=True)


def raw_returns(foot, origin, lp):
    # Bound-memory replay from the original classed point cloud.
    x, y = origin[:2]
    a, b, c, d = foot.bounds
    take = []
    with zipfile.ZipFile(lp) as z, z.open("08MF7057.las") as f, laspy.open(f) as src:
        for points in src.chunk_iterator(250000):
            xx = np.asarray(points.x) - x
            zz = y - np.asarray(points.y)
            mask = (xx >= a) & (xx <= c) & (zz >= b) & (zz <= d)
            ix = np.flatnonzero(mask)
            ix = ix[sh.contains_xy(foot, xx[ix], zz[ix])]
            if len(ix):
                take.append(
                    np.c_[
                        xx[ix],
                        zz[ix],
                        np.asarray(points.z)[ix],
                        np.asarray(points.classification)[ix],
                        points.intensity[ix],
                        points.point_source_id[ix],
                    ]
                )
    need(take, "No registered airborne returns")
    return np.vstack(take)


def patch_tin(path, foot):
    """Read only a neighbourhood of the native GRS+ triangles, in Stage IR coordinates."""
    with path.open("rb") as file:
        magic, v, size, js, kind = struct.unpack("<5I", file.read(20))
        need(
            magic == 0x46546C67
            and v == 2
            and size == path.stat().st_size
            and kind == 0x4E4F534A,
            "Invalid GLB",
        )
        header = json.loads(file.read(js))
        size, kind = struct.unpack("<II", file.read(8))
        offset = file.tell()
        need(
            kind == 0x004E4942 and offset + size == path.stat().st_size, "Wrong buffer"
        )

    def buf(i, dtype, typ):
        a = header["accessors"][i]
        b = header["bufferViews"][a["bufferView"]]
        need(
            a["componentType"] == typ
            and "byteStride" not in b
            and b["buffer"] == 0
            and a.get("byteOffset", 0) == 0
            and b["byteLength"] % 12 == 0,
            "Unsupported buffer layout",
        )
        return np.memmap(
            path,
            dtype,
            mode="r",
            offset=offset + b.get("byteOffset", 0),
            shape=(b["byteLength"] // 12, 3),
        )

    prim = [
        p
        for m in header["meshes"]
        for p in m["primitives"]
        if header["materials"][p["material"]]["name"] == "GRS+"
    ]
    need(len(prim) == 1, "Expected one surveyed shoulder")
    v = buf(prim[0]["attributes"]["POSITION"], "<f4", 5126)
    f = buf(prim[0]["indices"], "<u4", 5125)
    x, z = foot.centroid.coords[0]
    near = (abs(v[:, 0] - x) < 10) & (abs(v[:, 2] - z) < 10)
    road = header["meshes"][0]["primitives"][0]
    need(
        header["materials"][road["material"]]["name"] == "TSD+",
        "Wrong road registration",
    )
    return v[f[near[f].any(1)]].astype(float), buf(
        road["attributes"]["POSITION"], "<f4", 5126
    )


def mesh(view, index, name):
    rows = [r for r in index["meshes"] if r["name"] == name]
    need(len(rows) == 1, "Unknown or duplicate mesh")
    row = rows[0]
    need(
        Path(row["file"]).name == row["file"] and row["file"].endswith(".bin"),
        "Expected local preview mesh",
    )
    path = view / row["file"]
    exact(path, row["sha256"])
    n = row["vertices"]
    verts = np.memmap(path, "<f4", mode="r", shape=(n, 8))
    faces = np.memmap(path, "<u4", mode="r", offset=32 * n).reshape(-1, 3)
    need(faces.size == row["indices"], "Bad preview topology")
    return verts, faces


def preview_tin(view, index, foot):
    v, f = mesh(view, index, "ground")
    x, z = foot.centroid.coords[0]
    near = (abs(v[:, 0] - x) < 10) & (abs(v[:, 1] + z) < 10)
    return (v[f[near[f].any(1)], :3] + [0, 0, index["origin"][2]])[:, :, [0, 2, 1]] * [
        1,
        1,
        -1,
    ]


def registered(stage, median, z0):
    objects = stage["objects"]
    parts = {}
    strips = []
    ranges = {}
    count = 0
    need(
        set(NAMES).isdisjoint(median["omitted_templates"]),
        "Parent strips suppressed by median",
    )
    for inst in objects["instances"]:
        name = inst["id"]
        tpl = objects["templates"][inst["template"]]
        spec = tpl.get("acr_strip", {})
        hits = name in NAMES or inst["template"] in NAMES
        same = spec.get("texture") == f"render/{KERB}.dds"
        if hits:
            need(
                name == inst["template"]
                and same
                and tpl["decor"] is True
                and not any(b["shapes"] for b in tpl["bodies"])
                and tpl["source"] == "Touge visual plaza proposal"
                and spec["repeat_m"] == 1.8,
                "Wrong plaza role or physics",
            )
            n = int(name[-4:])
            tr = inst["transform"]
            need(
                n not in parts
                and tr["scale"] == [1, 1, 1]
                and len(spec["line"]) == (5 if n % 2 == 0 else 2),
                "Unexpected strip layout",
            )
            r = Rotation.from_quat(tr["rotation"])
            parts[n] = r.apply(spec["line"]) + tr["position"]
            down = r.apply([0, -spec["height_m"], 0])
            if n % 2 == 0:
                need(
                    np.array_equal(down, [0.0, -0.56, 0.0])
                    and np.array_equal(parts[n][0], parts[n][-1]),
                    "Open or changed base",
                )
            else:
                wall = parts[n - 1]
                need(
                    np.allclose(parts[n], wall[:2], rtol=0, atol=2e-6)
                    and np.allclose(parts[n] + down, wall[[3, 2]], rtol=0, atol=2e-6),
                    "Top and walls disagree",
                )
            strips.append(pv.strip_quads(spec, tr, z0))
            if n >= 64:
                ranges[name] = [count, 4 * (len(spec["line"]) - 1)]
        if same:
            count += 4 * (len(spec["line"]) - 1)
    need(
        list(parts) == list(range(62, 68))
        and count == 2720
        and list(ranges.values()) == [[400, 16], [416, 4], [420, 16], [436, 4]],
        "Missing or reordered plaza template",
    )

    def expanded(items):
        v, f, uv = pv.double_sided(items)
        return v.astype("<f4")[f], uv.astype("<f4")[f]

    return parts, expanded(strips[2:]), expanded(strips[:2])[0], ranges


def registration(manifest, index, ride, version, cfg):
    """Only use file and report controls, without opening or modifying any game package."""
    run = read(manifest)
    root = manifest.parent
    job = local(root, run["prepared"])
    report = local(root, run["report"])
    pins = index["hashes"]
    src = cfg["source"]
    exact(report, pins["report"])
    exact(job / "stage.json", pins["stage.json"])
    doc = read(report)
    stage = read(job / "stage.json")
    skyline_preview.review_checks(doc, reference=False)
    need(
        index["archive"] == version
        and doc["stage"]
        == stage["id"]
        == index["project"]
        == ride["project"]
        == cfg["project"]
        == "skyline"
        and index["frame"] == ride["frame"] == cfg["frame"]
        and index["origin"] == ride["origin"]
        and stage["coordinates"]["axes"] == "x east, y up, z south (metres)"
        and doc["options"]["package_root"].split("/")[-1] == run["id"]
        and doc["options"]["additive"] is True
        and not doc["checks"]["fail"],
        "Unmatched stage, preview or release",
    )
    o = stage["coordinates"]["origin"]
    need(
        o["crs"] == "EPSG:6676"
        and index["origin"][:2] == [o["easting"], o["northing"]],
        "Different survey frame",
    )
    visuals = doc["cell"]["visuals"]
    median = median_review.registration(job, visuals, run)
    need(
        median and median["sha256"] == pins[median_review.REGISTER],
        "Expected the registered median",
    )
    extra = gutter_extension.registration(job, visuals, run)
    terrain = median_review.SURFACE
    if extra:
        terrain = "render/" + gutter_extension.SURFACE
        need(
            extra["sha256"] == pins["render/" + gutter_extension.MANIFEST],
            "Unmatched extended lining",
        )
    for layer, source in [
        ("collision.glb", "collision"),
        (f"render/{KERB}.dds", "material"),
    ]:
        need(src[source] == pins[layer], "Unregistered physical or material source")
        exact(job / layer, pins[layer])
    need(
        index["hashes"][terrain] == (extra or median)["surface_sha256"],
        "Wrong final display ground",
    )
    plaza.verify_plazas(stage, doc, median=median)
    need(
        stage["validation"]["plazas"]["source_sha256"] == src["settings"],
        "Stale plaza dimensions",
    )
    cost = read(manifest.with_suffix(".cost.json"))
    need(
        cost["stage"] == stage["id"]
        and cost["collision_sha256"] == src["collision"]
        and cost["builder"]["merged_triangles"] == visuals["triangles_total"]
        and cost["builder"]["sections"] == len(visuals["sections"]),
        "Wrong visual cost receipt",
    )
    return job, doc, stage, median, terrain


def support(road, metadata, source, pins, cfg):
    for key in ("mesh.npz", "road.npz"):
        exact(source / key, pins[key])
    rows = metadata["gate_rows"][-1] + 1
    columns = metadata["columns"]
    with np.load(source / "mesh.npz") as m, np.load(source / "road.npz") as r:
        station = np.interp(m["station"], r["arc"], r["s"])
    need(
        len(station) == rows and columns > 1 and np.all(np.diff(station) > 0),
        "Unregistered station order",
    )
    adjacent = abs(station - 749) < 65
    grid = road[: rows * columns].reshape(rows, columns, 3)[adjacent].astype(float)
    chain = station[adjacent]
    need(
        geom.digest(grid.astype("<f8")) == cfg["source"]["grid"]
        and geom.digest(chain.astype("<f8")) == cfg["source"]["station"],
        "Different through route",
    )
    return grid, chain


def accounting(visuals, material, ranges):
    count = material["original"]
    need(
        visuals["objects"][f"strip:render/{KERB}.dds"]
        == f"{count} triangles, render/{KERB}.dds through a MIC",
        "Wrong source material",
    )
    total = visuals["triangles_total"]
    trial = total + material["delta"]
    need(0 < total < trial <= 3_000_000, "Out of visual budget")
    return {
        "control": total,
        "projected": trial,
        "headroom": 3_000_000 - trial,
        "sections": len(visuals["sections"]),
        "procedural_objects": visuals["objects"]["triangles"],
        "projected_objects": visuals["objects"]["triangles"] + material["delta"],
        "expected_strip_start_and_count": ranges,
    }


def generate(manifest, version):
    cfg = tomllib.loads(REGISTER.read_text("utf8"))
    need(
        cfg["schema"] == "touge/review/exit-kerb/1"
        and cfg["section"] == KERB
        and cfg["ids"] == [64, 65, 66, 67]
        and cfg["lift_limit_mm"] == 45
        and cfg["warning"].strip()
        and cfg["credit"].strip(),
        "Unknown register",
    )
    site = Path("site/generated/projects/skyline")
    ride = read(site / "ride/index.json")
    view = site / "history" / f"b{version}"
    index = read(view / "index.json")
    pins = index["hashes"]
    source = cfg["source"]
    job, report, stage, median, terrain = registration(
        manifest, index, ride, version, cfg
    )
    route = Path("routes/skyline.plazas.toml")
    exact(route, source["settings"])
    control = tomllib.loads(route.read_text("utf8"))
    exact(Path("routes/skylines.geojson"), control["guide_sha256"])
    exact(Path("routes/skylines.lanes.toml"), control["lanes_sha256"])
    origin = index["origin"]
    parts, old, prior, ranges = registered(stage, median, origin[2])
    foot = geom.footprint(parts)
    surfaces = {}
    surfaces["collision"], road = patch_tin(job / "collision.glb", foot)
    surfaces["display"], _ = patch_tin(job / terrain, foot)
    surfaces["preview"] = preview_tin(view, index, foot)
    grid, chain = support(
        road, stage["validation"], Path("data/processed/skyline"), pins, cfg
    )
    panels = geom.positions(cfg, parts)
    guards = geom.inspect_panels(panels, cfg, parts, grid)
    sections = {
        role: [geom.check_ground(p, tin) for p in panels]
        for role, tin in surfaces.items()
    }
    joints = geom.joints(panels, parts[62])
    rounding = geom.check_placement(panels, report["placement"], surfaces)
    lp = survey.RAW / "2019/LP/Ground/08/MF/70/08MF7057.zip"
    exact(lp, source["lp"])
    data = raw_returns(foot, origin, lp)
    need(
        geom.digest(data.astype("<f8")) == source["raw"], "Different island survey crop"
    )
    fit = geom.evidence(panels, data, grid, chain)
    patch = geom.new_mesh(panels, origin[2])
    kerb = mesh(view, index, KERB)
    need(
        next(r["sha256"] for r in index["meshes"] if r["name"] == KERB)
        == source["kerb"],
        "Different kerb mesh",
    )
    material = geom.replace_material(*kerb, old, patch, source)
    cost = accounting(report["cell"]["visuals"], material, ranges)
    cover = geom.overlap(parts, surfaces["preview"])
    need(1.49 < cover.area < 1.50, "Different kerb exposure")
    proof = {
        "schema": cfg["schema"],
        "archive": version,
        "warning": cfg["warning"],
        "credit": cfg["credit"],
        "control_report": pins["report"],
        "stage": pins["stage.json"],
        "collision": pins["collision.glb"],
        "display": pins[terrain],
        "register": project.sha(REGISTER),
        "ground_archive": source["lp"],
        "guards": guards,
        "joints": joints,
        "rounding": rounding,
        "material": material,
        "estimated_cost": cost,
        "sections": sections,
        "fit": fit,
        "exposure_m2": cover.area,
        "packaged": False,
    }
    assets, proof["other"] = demo.views(
        demo.lane_positions(ride, grid, chain),
        index,
        lambda k: mesh(view, index, k),
        old[0],
        prior,
        patch,
        panels,
        foot,
        cover,
    )
    proof["views"] = {
        str(m): {
            "covered": int(was.sum()),
            "remaining": int(now.sum()),
            "changed": int((a != b).sum()),
        }
        for m, (a, b, was, now) in assets.items()
    }
    return proof, assets, demo.evidence_diagram(parts, data, cover, grid, chain)


def jsonify(value):
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError("Unexpected report data")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="Local paths.json")
    parser.add_argument(
        "--version", type=int, required=True, help="Matching archived preview number"
    )
    parser.add_argument(
        "--out", type=Path, required=True, help="New or previous review directory"
    )
    args = parser.parse_args()
    out = args.out.resolve()
    need(
        not out.exists()
        or (
            out.is_dir()
            and all(
                child.name in {"index.html", "review.json"} and not child.is_symlink()
                for child in out.iterdir()
            )
            and (
                not (out / "review.json").is_file()
                or read(out / "review.json").get("schema") == "touge/review/exit-kerb/1"
            )
            and (not (out / "index.html").exists() or (out / "review.json").is_file())
        ),
        "Use an empty directory or existing exit-kerb review",
    )
    proof, assets, plan = generate(local(Path.cwd(), str(args.manifest)), args.version)
    html = demo.page(proof, assets, plan)
    text = json.dumps(proof, default=jsonify, indent=2, allow_nan=False, sort_keys=True)
    out.mkdir(parents=True, exist_ok=True)
    (out / "review.json").write_text(text + "\n", encoding="utf8")
    (out / "index.html").write_text(html, encoding="utf8")
    print(
        "Private analytical review, B" + str(args.version),
        proof["material"]["delta"],
        "additional proposed visual triangles",
    )


if __name__ == "__main__":
    main()

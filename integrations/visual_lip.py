"""Review one downhill crown against two registered planting passes.

LP observations enter as EPSG:6676 E,N and original survey Z metres.
The proposed root is procedural. No stem or tree species is asserted.
"""

import argparse
import json
import math
import sys
import tomllib
import zipfile
from pathlib import Path

import laspy
import numpy as np
import shapely as sh

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from integrations import stage_preview, verge_sites, visual_fringe, visual_planting
from integrations import visual_native as native
from touge import scenery, survey, terrain_ir
from touge.acr import _require
from touge.project import sha


def _read(path):
    return json.loads(path.read_bytes())


def _samples(cfg, en):
    """Retain source-strip IDs when clipping a survey patch across a sheet edge."""
    result = []
    for key, pin in sorted(cfg["sheets"].items()):
        source = survey.fetch(key, "Ground")
        _require(sha(source) == pin, "Changed opening survey")
        with (
            zipfile.ZipFile(source) as archive,
            archive.open(key + ".las") as raw,
            laspy.open(raw) as las,
        ):
            for row in las.chunk_iterator(300000):
                xy = np.column_stack([row.x, row.y])
                keep = np.all(abs(xy - en) < 10, axis=1)
                if np.any(keep):
                    clip = row[keep]
                    result.append(
                        np.c_[
                            xy[keep], clip.z, clip.classification, clip.point_source_id
                        ]
                    )
    _require(result, "No returns at opening")
    return np.vstack(result)


def _soil(ground):
    _require(len(ground) >= 6, "Insufficient soil near landing")
    x = np.c_[ground[:, :2], np.ones(len(ground))]
    y = ground[:, 2]
    fit, _, rank, _ = np.linalg.lstsq(x, y, rcond=None)
    error = abs(x @ fit - y)
    good = error < max(0.06, np.median(error) * 2.5)
    _require(rank == 3 and good.sum() >= 5, "Unresolved root plane")
    fit, _, rank, _ = np.linalg.lstsq(x[good], y[good], rcond=None)
    inside = abs(x @ fit - y) < 0.10
    _require(
        rank == 3 and inside.sum() >= 5 and len(np.unique(ground[inside, 4])) >= 2,
        "Unconfirmed local plane",
    )
    return fit


def _probe(points, en, display):
    delta = points[:, :2] - en
    ground = points[
        (points[:, 3] == 2) & (np.linalg.norm(delta, axis=1) <= 0.78)
    ].copy()
    ground[:, :2] -= en
    a, b, z = _soil(ground)
    slope = math.degrees(math.atan(math.hypot(a, b)))
    _require(abs(z - display) < 0.20 and slope < 36, "Unseated or steep return")
    high = points[
        (points[:, 3] == 1)
        & (points[:, 2] >= z + 4)
        & (points[:, 2] < z + 45)
        & np.all((delta >= -0.5) & (delta < 0.5), axis=1)
    ]
    flights, counts = np.unique(high[:, 4], return_counts=True)
    tops = sorted(
        float(np.percentile(high[high[:, 4] == f, 2], 95)) for f in flights[counts >= 3]
    )
    _require(len(tops) >= 2, "A single flight cannot establish crown height")
    base, _, dist, height, seen = scenery.canopy_grid(points[:, :3], points[:, 3])
    i, j = np.floor(en).astype(int) - base.astype(int)
    _require(
        2 <= i < len(height) - 2
        and 2 <= j < height.shape[1] - 2
        and seen[i, j]
        and dist[i, j] < 2,
        "Missing ground or canopy neighbourhood",
    )
    middle = float(np.median(height[i - 2 : i + 3, j - 2 : j + 3]))
    limit = min(tops[-2] - display, middle, float(height[i, j]))
    _require(limit >= 5.62, "No continuous elevated canopy")
    return {
        "height_m": limit,
        "ground_delta_m": float(display - z),
        "slope_deg": slope,
        "flight_p95_m": [h - display for h in tops],
        "median_5m": middle,
        "local_top_m": float(height[i, j]),
    }


def _mapped(path, stamp, en, radius):
    _require(sha(path) == stamp, "Changed mapped approach")
    offsets = []
    for f in _read(path)["features"]:
        kind = f["properties"].get("tags", {}).get("highway")
        if not kind or f["geometry"]["type"] not in ("LineString", "MultiLineString"):
            continue
        geometry = scenery._project(sh.geometry.shape(f["geometry"]))
        walk = kind in ("footway", "path", "steps", "pedestrian")
        offsets.append((walk, geometry.distance(sh.Point(en)) - radius))
    paths, roads = (
        min((d for category, d in offsets if category == label), default=-1.0)
        for label in (True, False)
    )
    _require(paths > 2 and roads > 4, "Mapped path or road inside opening margin")
    return {"paths_m": paths, "roads_m": roads}


def _contact(display, collision, root, radius, h):
    """Check 24 radial directions, including a generous 18 cm stress radius."""
    a = np.arange(24) * np.pi / 12
    circles = np.array([0.10, 0.18, radius * 0.5, radius])
    rings = circles[:, None, None] * np.c_[np.cos(a), np.sin(a)]
    xy = np.vstack([root[:2], root[:2] + rings.reshape(-1, 2)])
    z, gradient = verge_sites._surface(*display, xy)
    v, _ = verge_sites._surface(*collision, xy)
    seat = root[2] - 0.10
    error = float(np.max(abs(z[:49] - v[:49])))
    buried = float(z[1:49].min() - seat)
    branch = float(seat + 0.28 * h - z[49:].max())
    slope = math.degrees(math.atan(float(gradient[0])))
    _require(
        abs(z[0] - root[2]) < 0.0001
        and slope < 36
        and buried > 0.015
        and branch > 0.25
        and error < 0.15,
        "Trunk or branches unsupported on registered slope",
    )
    return {
        "buried_m": buried,
        "branch_m": branch,
        "collision_error_m": error,
        "slope_deg": slope,
    }


def _pair(parent, trial, group_sha):
    """Require two separately checked extensions of the identical dry plan."""
    a, b = parent["stand"], trial["stand"]
    p, q = a["fringe"], b["fringe"]
    _require(
        {k: v for k, v in parent.items() if k != "stand"}
        == {k: v for k, v in trial.items() if k != "stand"}
        and all(p[k] == q[k] for k in ("parent_sha256", "report_sha256", "files"))
        and "opening" not in a
        and a["template"] == b["template"] == native.STAND_TEMPLATE
        and p["added"] >= 1
        and q["added"] == 1
        and q["config_sha256"] == group_sha
        and 1 < len(a["stems"]) < 100
        and a["stems"][: -p["added"]] == b["stems"][:-1]
        and b["stems"][:-1],
        "Opening requires the same checked parent, origin and existing stand",
    )
    row = b["stems"][-1].copy()
    xy = np.array(row["position"][:2])
    gap = min(np.linalg.norm(xy - r["position"][:2]) for r in a["stems"])
    _require(gap > 6.51, "Existing fringe too close to new root")
    row["min_peak_distance_m"] = min(row["min_peak_distance_m"], float(gap))
    return row


def _resize(row, limit):
    # Earlier park, furniture, summit and pavement tests used the larger
    # envelope. Keep those conservative margins and only reduce scale.
    scale = min(float(row["scale"]), math.floor(limit / 10.2 * 1e5) / 1e5)
    radius = math.hypot(2.71, 2.31) * scale + 0.02
    _require(
        0.55 <= scale <= 1.30 and radius <= row["envelope_m"] + 1e-9,
        "Opening enlarged the registered tree",
    )
    row.update(scale=scale, envelope_m=radius, radius_m=min(2.75, 3.06 * scale))
    return row


def assess(manifest, preview, survey_dir, parent, group, config, routes):
    prepared, pins = visual_planting._control(manifest, preview, survey_dir)
    first = _read(parent)
    plan = native._read_plan(first, prepared)
    trial = native._read_plan(_read(group), prepared)
    cfg = tomllib.loads(config.read_text("utf8"))
    index = _read(preview / "index.json")
    en = visual_fringe._cells(cfg, index, 1)[0]
    row = _pair(plan, trial, sha(config))
    origin = np.array(plan["origin"])
    root = np.array(row["position"])
    _require(
        len(cfg["cells_en"]) == 1
        and plan["preview_sha256"] == pins["index"]
        and trial["stand"]["fringe"]["report_sha256"] == pins["report"]
        and np.allclose(en, root[:2] + origin[:2], rtol=0, atol=1e-6),
        "Changed cell or unregistered planting preview",
    )
    z = float(root[2] + origin[2])
    evidence = _probe(_samples(cfg, en), en, z)
    _resize(row, evidence["height_m"])
    h = 10.2 * row["scale"]
    r = row["envelope_m"]
    data = {
        "trees": [
            {
                "en": en.tolist(),
                "seat": z - 0.10,
                "top": z - 0.10 + h,
                "radius": r,
                "proxy": row["radius_m"],
            }
        ]
    }
    stage, doc, buf = terrain_ir._read(prepared)
    hashes = plan["inputs"] | {
        k: pins[k] for k in ("mesh.npz", "scenery.geojson", "road.npz")
    }
    region, _ = visual_fringe.vc._register_routes(stage, routes, hashes)
    mapped = _mapped(
        survey_dir.parent / region / "osm.geojson", cfg["osm_sha256"], en, r
    )
    v, f = terrain_ir._arrays(doc, buf, 1, terrain_ir.GRASS)
    contact = _contact(
        verge_sites._mesh(preview, index, "ground"),
        (stage_preview.local(v, origin[2]), f),
        root,
        r,
        h,
    )
    _require(
        abs(contact["slope_deg"] - evidence["slope_deg"]) < 12,
        "Inconsistent survey and display slope",
    )
    note = {
        "observed": evidence,
        "contact": contact,
        "map": mapped,
        "parent": first["plan_sha256"],
        "trial": native.digest(trial),
        "config": sha(config),
        "sources": plan["sources"],
    }
    stand = plan["stand"]
    stand["stems"].append(row)
    size = len(stand["stems"])
    stand["stats"].update(added=size, lod0_triangles=1280 * size)
    return data, note, plan, prepared, pins, cfg


def _check_gate(gate, cfg):
    lo, hi = cfg["protect"]
    end = cfg["through"]
    views = gate["views"]
    samples = {(m["guide"], m["role"]): m for m in views}
    keys = {(hi, "right"), (hi, "high")}
    for i in range(lo, end + 1):
        keys.add(
            (
                i,
                "reference"
                if i == cfg["reference"]
                else "motion"
                if i > hi
                else "band",
            )
        )
    _require(
        gate["type"] == "touge/lake-opening/1"
        and gate["margin"] >= 0.25
        and lo <= cfg["reference"] <= hi < end
        and samples.keys() == keys
        and len(views) == len(keys)
        and gate["pass"]
        and not gate["review"]
        and all(
            samples[k]["pixels"] > 0
            for k in ((hi, "right"), (hi, "high"), (cfg["reference"], "reference"))
        ),
        "Incomplete or failed lake register",
    )
    for v in views:
        counts = v["losses"]
        _require(
            len(counts) == 4
            and all(0 <= n <= v["pixels"] for n in counts)
            and (
                (v["padded"] == 0 and max(counts) == 0)
                if v["role"] != "motion"
                else 20 * max(counts) <= v["pixels"]
            ),
            "Screened opening or excessive loss along the approach",
        )


def generate(
    manifest,
    preview,
    survey_dir,
    parent,
    group,
    config,
    archive,
    ride,
    out,
    *,
    routes=Path("routes"),
    plan_out=None,
):
    """Fit an optional tree, retaining original sites, and run the camera gate."""
    import subprocess
    from tempfile import TemporaryDirectory

    _require(
        not out.exists() and (plan_out is None or not plan_out.exists()),
        "Choose a new output",
    )
    idx = archive / "index.json"
    ride_file = ride / "index.json"
    files = {p: sha(p) for p in (idx, ride_file, parent, group, config)}
    stage = _read(idx)
    current = _read(preview / "index.json")
    _require(
        stage["hashes"] == current["hashes"]
        and stage["meshes"] == current["meshes"]
        and stage["origin"] == current["origin"]
        and stage["trees"] == current["trees"],
        "Different stage archive",
    )
    data, note, plan, prepared, pins, cfg = assess(
        manifest, preview, survey_dir, parent, group, config, routes
    )
    script = Path(__file__).resolve().parents[1] / "scripts/lake_opening.mjs"
    root = out.parent
    root.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=root) as tmp:
        folder = Path(tmp)
        proposal = folder / "proposal.json"
        report = folder / "report.json"
        proposal.write_text(json.dumps(data, allow_nan=False), encoding="utf8")
        subprocess.run(
            [
                "node",
                "--v8-pool-size=1",
                str(script),
                str(archive),
                str(ride),
                str(proposal),
                str(report),
                "--reference",
                str(cfg["reference"]),
                "--band",
                ":".join(map(str, cfg["protect"])),
                "--through",
                str(cfg["through"]),
                "--motion",
                "1",
            ],
            check=True,
        )
        gate = _read(report)
        _check_gate(gate, cfg)
        _require(
            gate["proposal"] == sha(proposal)
            and gate["index"] == files[idx]
            and gate["ride"] == files[ride_file]
            and all(sha(p) == s for p, s in files.items())
            and visual_planting._control(manifest, preview, survey_dir)
            == (prepared, pins),
            "Changed controls during opening pass",
        )
        plan["stand"]["opening"] = {**note, "report": sha(report)}
        result = {"plan": plan, "plan_sha256": native.digest(plan)}
        native._read_plan(result, prepared)
        guide = _read(ride_file)
        lo, hi = cfg["protect"][0], cfg["through"]
        lane = [r for r in guide["path"] if lo - 14 <= r[7] <= hi + 14]
        _require(
            lane[0][7] <= lo - 8
            and lane[-1][7] >= hi + 8
            and any(a <= lo and b >= hi for a, b in guide["single_lane"]),
            "The opening study needs a complete single-lane camera interval",
        )
        model = {
            "path": lane,
            "gate": gate,
            "evidence": note,
            "rows": data["trees"],
            "digest": result["plan_sha256"],
            "protect": cfg["protect"],
            "reference": cfg["reference"],
        }
        with out.open("x", encoding="utf8") as stream:
            json.dump(
                model,
                stream,
                allow_nan=False,
                ensure_ascii=False,
                separators=(",", ":"),
            )
        if plan_out:
            with plan_out.open("x", encoding="utf8") as stream:
                json.dump(
                    result,
                    stream,
                    allow_nan=False,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
    return model["digest"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "manifest",
        "preview",
        "survey_dir",
        "parent",
        "group",
        "config",
        "archive",
        "ride",
        "out",
    ):
        parser.add_argument(name, type=Path)
    parser.add_argument("--routes", type=Path, default=Path("routes"))
    parser.add_argument("--plan-out", type=Path)
    print("Opening candidate", generate(**vars(parser.parse_args())))

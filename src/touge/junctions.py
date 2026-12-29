"""Construct one continuous road from registered surveys and reviewed lane paths."""

import argparse
import itertools
import json
import re
import tomllib
from pathlib import Path

import numpy as np
from scipy.interpolate import PchipInterpolator

from . import (
    acr,
    corridor,
    link_survey,
    pass_preview,
    project,
    road,
    seams,
    survey,
    width,
)


def toml(path):
    return tomllib.loads(path.read_text(encoding="utf8"))


def anchors(lane, stations):
    pairs = np.asarray(lane["anchors"], float)
    if (
        pairs.ndim != 2
        or pairs.shape[1] != 4
        or len(pairs) < 3
        or not np.isfinite(pairs).all()
        or not lane["source"].strip()
        or np.any(np.diff(pairs[:, 0]) <= 0)
        or pairs[0, 0] != lane["start"]
        or pairs[-1, 0] != lane["end"]
        or np.any(pairs[:, 2:] < 1.35)
        or np.any(pairs[:, 2:] > 7)
        or max(abs(pairs[:, 1])) > 12
    ):
        raise ValueError("Review ordered lane anchors, clearances and source")
    return PchipInterpolator(pairs[:, 0], pairs[:, 1:], extrapolate=False)(
        np.clip(stations, *pairs[[0, -1], 0])
    )


def windows(sources, lanes, length):
    """Require complete unambiguous guide coverage. Endpoints may be shared."""
    pieces = [(l["start"], l["end"], l) for l in lanes]
    for p in sources:
        with np.load(p / "road.npz") as r:
            s = r["s"]
            pieces.append((float(s[0]), float(s[-1]), p))
    cursor = 0
    joins = []
    previous = None
    for a, b, source in sorted(pieces, key=lambda x: x[0]):
        if abs(cursor - a) > 0.001 or a >= b:
            raise ValueError(f"Uncovered or overlapping guide at {cursor} m")
        if isinstance(previous, Path) and isinstance(source, Path):
            joins.append((a, a))
        previous = source
        cursor = b
    if abs(cursor - length) > 0.01:
        raise ValueError("Incomplete guide coverage")
    return sorted(joins + [(l["start"], l["end"]) for l in lanes])


def weight(s, a, b, reach):
    t = np.clip(1 - np.maximum(a - s, s - b) / reach, 0, 1)
    return t**3 * (10 - 15 * t + 6 * t**2)


def build(line, sources, lanes, options, raw):
    length = line.length
    windows_m = windows(sources, lanes, length)
    s = np.r_[np.arange(0, length - 0.1, 0.5), length]
    xy = survey.stations(line, s)
    normal = road.frame(road.smooth(xy, 10))[1]
    edges = np.zeros_like(xy)
    stripes = np.zeros_like(xy)
    model = {"s": s, "xy": xy, "edges": edges, "line": stripes}
    values = ("z", "bank", "crown")
    for k in values:
        model[k] = np.zeros_like(s)
    for k in ("missing", "flags"):
        model[k] = np.zeros(len(s), bool)
    reach = options["transition_m"]
    if not 12 <= reach <= 30:
        raise ValueError("Registration requires 12 to 30 m of transition")
    blend = sum(weight(s, a, b, reach) for a, b in windows_m)
    if any(b + 2 * reach > c for (_, b), (c, _) in itertools.pairwise(windows_m)):
        raise ValueError("Overlapping transition windows")
    for key in ("roofs", "single_lane"):
        end = -1
        for a, b in options[key]:
            if not (end < a < b and any(x <= a and b <= y for x, y in windows_m)):
                raise ValueError(f"Review {key} against the lane windows")
            end = b
    checks = []
    for folder in sources:
        with np.load(folder / "road.npz") as r:
            ids = np.searchsorted(s, r["s"])
            if not np.array_equal(s[ids], r["s"]):
                raise ValueError("Guide samples must use the same half-metre frame")
            for k in (*values, "xy", "edges", "line", "missing", "flags"):
                model[k][ids] = r[k]
            old_s = np.interp(r["distance"], r["arc"], r["s"])
            keep = np.interp(old_s, s, blend) == 0
            checks.append(r["ground"][keep])
    for item in lanes:
        select = (s >= item["start"]) & (s <= item["end"] + 0.01)
        path = anchors(item, s[select])
        xy[select] = survey.stations(line, s[select]) + normal[select] * path[:, :1]
        edges[select] = path[:, 1:]
        stripes[select] = edges[select] - 0.16
    # Localize the registration to the connector and its overlap. Leave
    # existing survey positions and surface polynomials elsewhere untouched.
    for v in [xy, edges, stripes]:
        v += blend[:, None] * (road.smooth(v, 5) - v)
    if np.any(edges <= 0) or not all(
        np.isfinite(v).all() for v in [xy, edges, stripes]
    ):
        raise ValueError("Missing lane limits")
    with np.load(raw) as c:
        ground = c["p"][c["cls"] == 2]
    model["fit_edges"] = stripes.copy()
    arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
    model["arc"] = arc
    model["width"] = edges.sum(1)
    model["linked"] = blend > 0
    model["flags"] |= blend > 0
    detail = []
    for a, b in windows_m:
        # Pad before fitting. Discard the outer estimates in the overlap.
        idx = np.flatnonzero((s >= a - reach - 14) & (s <= b + reach + 14))
        block = xy[idx]
        near = (
            (ground[:, :2] >= block.min(0) - 9) & (ground[:, :2] <= block.max(0) + 9)
        ).all(1)
        roofs = [(x, y) for x, y in options["roofs"] if a <= x <= y <= b]
        fit = road.fit(
            {
                "xy": block,
                "s": s[idx],
                "poor": np.zeros(len(idx), bool),
                "width": stripes[idx].sum(1),
                "fit_edges": stripes[idx],
            },
            ground[near],
            roofs=roofs,
        )
        w = weight(s[idx], a, b, reach)
        for k in values:
            model[k][idx] += w * (fit[k] - model[k][idx])
        model["missing"][idx] |= fit["missing"] & (w > 0)
        checks.append(fit["ground"][np.interp(fit["distance"], fit["arc"], w) > 0])
        detail.append(
            {
                "start": a,
                "end": b,
                "support": int((fit["samples"] > 0).sum()),
                "missing": int((fit["missing"] & (w > 0)).sum()),
            }
        )
    ground = np.vstack(checks)
    ix, along, y = road.project(xy, ground)
    model.update(
        ground=ground, distance=arc[ix] + along, offset=y, test=road.holdout(ground)
    )
    model["single_lane"] = np.array(options["single_lane"])
    return model, detail


def plan(name):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", name):
        raise ValueError("Use a simple project name")
    path = Path("routes") / (name + ".geojson")
    config = toml(path.with_suffix(".toml"))
    guide = project.guide_path(path, config)
    manifest = guide.with_suffix(".stages.toml")
    settings = toml(manifest)
    lanes = guide.with_suffix(".lanes.toml")
    if project.sha(guide) != settings["guide_sha256"]:
        raise ValueError("Stale guide for lane registration")
    ids = settings["projects"]
    if (
        not ids
        or name in ids
        or len(ids) != len(set(ids))
        or not all(re.fullmatch(r"[a-zA-Z0-9_-]+", p) for p in ids)
    ):
        raise ValueError("Choose distinct local source projects")
    rows = toml(lanes)["lane"]
    if len(rows) != len(settings["review"]):
        raise ValueError("Match every review window to one lane")
    for item, window in zip(rows, settings["review"], strict=True):
        anchors(item, [item["start"]])
        if item["start"] != window["start"] or item["end"] != window.get(
            "end", item["end"]
        ):
            raise ValueError("Lane bounds differ from reviewed survey windows")
    inputs = project.input_hashes(path, config)
    inputs.update({p.name: project.sha(p) for p in (manifest, lanes)})
    props = path.with_suffix(".plazas.toml")
    if props.exists():
        design = toml(props)
        if (
            design["guide"] != guide.stem
            or design["guide_sha256"] != inputs[guide.name]
            or design["lanes_sha256"] != inputs[lanes.name]
        ):
            raise ValueError("Recheck plaza clearance against the updated lane paths")
        inputs[props.name] = project.sha(props)
    return {
        "project": name,
        "guide": guide.name,
        "projects": ids,
        "lanes": [row["id"] for row in rows],
        "inputs_sha256": inputs,
    }


def verify(name):
    record = plan(name)
    folder = Path("data/processed") / name
    saved = corridor.read_json(folder / "generation.json")
    if any(saved[key] != value for key, value in record.items()):
        raise ValueError("Regenerate the connected road after changing its inputs")
    for file, digest in saved["artifacts_sha256"].items():
        if project.sha(Path(file)) != digest:
            raise ValueError(f"Regenerate the connected road after changes to {file}")
    return saved


def assemble(name):
    record = plan(name)
    config = toml(Path("routes") / (name + ".toml"))
    guide = Path("routes") / record["guide"]
    settings = toml(guide.with_suffix(".stages.toml"))
    lanes = guide.with_suffix(".lanes.toml")
    sources = [Path("data/processed") / p for p in record["projects"]]
    frames = {}
    artifacts = {}
    for folder in sources:
        local = Path("routes") / (folder.name + ".geojson")
        cfg = toml(local.with_suffix(".toml"))
        receipt = corridor.read_json(folder / "generation.json")
        if project.guide_path(local, cfg) != guide or not corridor.same_build_inputs(
            local, cfg, receipt["inputs_sha256"]
        ):
            raise ValueError(f"Stale survey inputs for {folder.name}")
        with np.load(folder / "road.npz") as r:
            frames[folder.name] = width.frame_id(r)
            if (
                frames[folder.name]
                != corridor.read_json(folder / "report.json")["width_review"]["frame"]
            ):
                raise ValueError(f"Stale registration for {folder.name}")
        for file in (folder / "road.npz", folder / "scenery.geojson"):
            artifacts[file.as_posix()] = project.sha(file)
    folder = Path("data/processed") / name
    raw = link_survey.inputs(guide, settings, sources, folder)
    line = survey.route(guide)
    opts = config["connection"]
    print("Fitting junctions", flush=True)
    model, detail = build(line, sources, toml(lanes)["lane"], opts, raw)
    print(detail, flush=True)
    m = road.mesh(model, opts["spacing"], opts["across"])
    np.savez(folder / "road.npz", **model)
    np.savez(folder / "mesh.npz", **m)
    metrics, _ = road.check(model, m)
    metrics["transitions"] = detail
    print("Road", metrics, flush=True)
    metrics["smoothness"] = seams.grid_steps(m, transverse_reference=0.2)
    metrics["sheet_crossings"] = seams.borders(model, m)
    stage = Path("build") / name / "stage"
    acr.export_stage(
        stage,
        m["vertices"],
        m["faces"],
        m["centerline"],
        m["widths"],
        stage_id=name,
        name=config["stage"]["name"],
        origin=m["origin"],
        **project.identity(name, config["stage"]),
    )
    metrics["ir"] = acr.validate(stage)
    print("Road grid", metrics["ir"], flush=True)
    from . import link_scenery

    metrics["scenery"] = link_scenery.generate(folder, sources)
    print("Scenery", metrics["scenery"], flush=True)
    metrics["frame"] = width.frame_id(model)
    survey.write_json(folder / "report.json", metrics)
    for file in (
        raw,
        folder / "road.npz",
        folder / "mesh.npz",
        folder / "scenery.geojson",
        folder / "report.json",
        stage / "stage.json",
        stage / "collision.glb",
    ):
        artifacts[file.as_posix()] = project.sha(file)
    record.update(frames=frames, artifacts_sha256=artifacts, frame=metrics["frame"])
    survey.write_json(folder / "generation.json", record)
    return metrics


def overlay(line, model):
    """Project each edge onto the same viewing normals as the aerial strip."""
    ds = line.length / round(line.length / 0.2)
    s = (np.arange(round(line.length / 0.2)) + 0.5) * ds
    origin = survey.stations(line, s)
    tangents, normals = road.frame(road.smooth(origin, 8 / ds))
    n = road.frame(model["xy"])[1]
    columns = [model["s"], model["arc"]]
    for side, sign in enumerate((-1, 1)):
        p = model["xy"] + sign * n * model["edges"][:, side, None]
        lo = np.maximum(0, np.searchsorted(s, model["s"] - 18))
        hi = np.minimum(len(s) - 1, np.searchsorted(s, model["s"] + 18))
        for _ in range(9):
            mid = (lo + hi) // 2
            ahead = np.sum((p - origin[mid]) * tangents[mid], axis=1) > 0
            hi = np.where(ahead, hi, mid)
            lo = np.where(ahead, mid, lo)
        x, y = [np.sum((p - origin[u]) * tangents[u], axis=1) for u in (lo, hi)]
        t = np.clip(np.divide(x, x - y, out=np.zeros_like(x), where=x != y), 0, 1)
        d0, d1 = [np.sum((p - origin[u]) * normals[u], axis=1) for u in (lo, hi)]
        columns.extend([s[lo] + t * (s[hi] - s[lo]), d0 + t * (d1 - d0)])
    return np.column_stack(columns).round(4).tolist()


def publish(name):
    record = verify(name)
    folder = Path("data/processed") / name
    cfg = toml(Path("routes") / (name + ".toml"))
    guide = Path("routes") / (cfg["guide"] + ".geojson")
    report = corridor.read_json(folder / "report.json")
    dest = Path("site/generated/projects") / name / "ride"
    with np.load(folder / "road.npz") as r:
        if width.frame_id(r) != report["frame"]:
            raise ValueError("Stale joined survey")
        warnings = []

        def mark(a, b, reason):
            x, y = np.interp([a, b], r["s"], r["arc"])
            warnings.append({"start": float(x), "end": float(y), "reason": reason})

        for i, j in width.intervals(r["flags"]):
            mark(r["s"][i], r["s"][j - 1], "Survey review")
        for i, j in width.intervals(r["missing"]):
            mark(r["s"][i], r["s"][j - 1], "Interpolated elevation")
        for item in report["transitions"]:
            a, b = item["start"], item["end"]
            mark(a - 5, b + 5, "Reviewed lane path" if b > a else "Shared survey join")
        rows = overlay(survey.route(guide), r)
    survey.write_json(
        folder / "width-audit.json",
        {"summary": {"frame": report["frame"]}, "runs": warnings},
    )
    ride = pass_preview.export(folder, dest)
    doc = {
        "project": name,
        "frame": ride["frame"],
        "coordinates": corridor.read_json(guide)["geometry"]["coordinates"],
        "ir": report["ir"],
        "rows": rows,
        "roofs": cfg["connection"]["roofs"],
    }
    doc["frames"] = record["frames"]
    temp = dest / "linked.json.part"
    temp.write_text(
        json.dumps(doc, allow_nan=False, separators=(",", ":")), encoding="utf8"
    )
    temp.replace(dest / "linked.json")
    print("Full survey ride", len(ride["path"]), len(ride["gutters"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", nargs="?", default="skyline")
    parser.add_argument("--site", action="store_true")
    parser.add_argument("--view-only", action="store_true")
    args = parser.parse_args()
    if not args.view_only:
        assemble(args.name)
    if args.site or args.view_only:
        publish(args.name)

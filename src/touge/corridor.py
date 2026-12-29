"""Publish independent forward stages against one projected route."""

import argparse
import json
import math
import re
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree
from shapely.ops import substring

from . import acr, notes, pass_preview, project, survey, width


def samples(road, mesh, section):
    # Each fit sample has both a station on the original map (s) and on the
    # registered stripe (arc). Neither is distance since the ACR start gate.
    s, arc = road["s"], road["arc"]
    if (
        not np.isclose(s[0], section["start"], rtol=0)
        or not np.isclose(s[-1], section["start"] + section["length"], rtol=0)
        or np.any(np.diff(s) <= 0)
        or np.any(np.diff(arc) <= 0)
        or arc[0] != 0
        or abs(arc[-1] - mesh["station"][-1]) > 1e-5
    ):
        raise ValueError("Stage bounds or forward station frame changed")
    grade = np.interp(arc, mesh["station"], mesh["grade"]) * 100
    return (
        np.column_stack((s, arc, road["z"], road["width"], grade, road["flags"]))
        .round(4)
        .tolist()
    )


def read_json(path):
    return json.loads(path.read_bytes())


def compare_ends(a, b):
    """Compare right edge, midpoint and left edge in one projected frame."""
    samples = [row[[0, len(row) // 2, -1]] for row in (a, b)]
    delta = samples[1] - samples[0]
    return {
        "columns": [len(a), len(b)],
        "xy_distance_m": np.linalg.norm(delta[:, :2], axis=1).round(5).tolist(),
        "delta_z_m": delta[:, 2].round(5).tolist(),
        "same_row": np.array_equal(a, b),
    }


def boundaries(sections, ends):
    return [
        {
            "station_m": a["end"],
            "from": a["id"],
            "to": b["id"],
            **compare_ends(ends[a["id"]][1], ends[b["id"]][0]),
        }
        for a in sections
        for b in sections
        if a["end"] == b["start"]
    ]


def same_build_inputs(path, config, recorded):
    # Section notes can be updated after generation. Check their frame and
    # published copy separately, keeping every geometry input in this check.
    book = path.with_suffix(".sections.json").name
    current = project.input_hashes(path, config)
    previous = recorded.copy()
    for inputs in (current, previous):
        inputs.pop(book, None)
    return previous == current


def publish_section(path, guide, folder, stage, site):
    config = tomllib.loads(path.with_suffix(".toml").read_text(encoding="utf8"))
    generation = read_json(folder / "generation.json")
    if (
        project.guide_path(path, config) != guide
        or generation["project"] != path.stem
        or not same_build_inputs(path, config, generation["inputs_sha256"])
        or generation["export_sha256"]
        != {name: project.sha(stage / name) for name in ("stage.json", "collision.glb")}
    ):
        raise ValueError(
            f"Regenerate {path.stem} against the selected guide and inputs"
        )
    spec = read_json(stage / "stage.json")
    ir = acr.validate(stage)
    report = read_json(folder / "report.json")
    if spec["id"] != path.stem or ir != report["ir"] or ir["open_interior_edges"]:
        raise ValueError("Unmatched or cracked stage export")
    pages = site / "projects" / path.stem
    with np.load(folder / "road.npz") as road, np.load(folder / "mesh.npz") as mesh:
        xyz = acr._ir(mesh["vertices"], mesh["origin"][2])
        if acr._position_digest(xyz) != spec["validation"]["position_sha256"]:
            raise ValueError("Preview mesh differs from exported collision")
        frame = width.frame_id(road)
        rows = samples(road, mesh, config["section"])
        ends = mesh["vertices"].reshape(len(mesh["station"]), -1, 3)[[0, -1]]
        ends = ends + mesh["origin"]
    if frame != report["width_review"]["frame"]:
        raise ValueError("Stale width summary")
    if not (pages / "width.html").is_file() or not (pages / "sections.html").is_file():
        raise ValueError("Run generate with --site to include local review pages")
    book, _ = notes.load(path, folder)
    if book["frame"] != frame or book != read_json(pages / "generated/sections.json"):
        raise ValueError("Refresh local notes for this road frame")
    pass_preview.export(folder, pages / "ride")
    return {
        "id": path.stem,
        "frame": frame,
        "name": config["stage"]["name"],
        "start": rows[0][0],
        "end": rows[-1][0],
        "timed_m": ir["length_m"],
        "approach_m": ir["approach_m"],
        "road_m": ir["total_distance_m"],
        "cracks": ir["open_interior_edges"],
        "preview": "pass.html?project=" + path.stem,
        "samples": rows,
    }, ends


def support(line, runs, cloud):
    """Probe class 2 returns near the guide without inferring road heights."""
    with np.load(cloud) as data:
        ground = data["p"][data["cls"] == 2, :2]
    tree = cKDTree(ground)
    result = []
    for run in runs:
        a, b = run["start"], run.get("end", line.length)
        if not 0 <= a < b <= line.length:
            raise ValueError("Review bounds outside the guide")
        s = np.arange(a, b, dtype=float)
        s += np.minimum(1.0, b - s) / 2
        xy = survey.stations(line, s)
        tangent = survey.stations(line, s + 0.1) - survey.stations(line, s - 0.1)
        normal = tangent[:, ::-1] * [-1, 1] / np.linalg.norm(tangent, axis=1)[:, None]
        probes = xy[:, None] + normal[:, None] * np.array([1.8, 0, -1.8])[None, :, None]
        counts = tree.query_ball_point(probes, 0.75, return_length=True)
        result.append({**run, "end": b, "counts": counts.tolist()})
    return result


def inspect_gaps(guide, settings):
    if project.sha(guide) != settings["guide_sha256"]:
        raise ValueError("Review gap annotations against this guide")
    line = survey.route(guide)
    runs = settings["review"]
    parts = [substring(line, r["start"], r.get("end", line.length)) for r in runs]
    tiles = survey.tiles(sh.union_all([part.buffer(22) for part in parts]))
    xy = np.vstack(
        [
            survey.stations(
                part, np.linspace(0, part.length, math.ceil(part.length) + 1)
            )
            for part in parts
        ]
    )
    paths = [survey.fetch(code, "Ground") for code in tiles]
    with TemporaryDirectory() as tmp:
        survey.crop_batches(project.batches(paths), xy, 22, Path(tmp))
        return support(line, runs, Path(tmp) / "cloud.npz")


def publish(name, *, check_gaps=False):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", name):
        raise ValueError("Expected a guide ID")
    guide = Path("routes") / (name + ".geojson")
    settings = tomllib.loads(
        guide.with_suffix(".stages.toml").read_text(encoding="utf8")
    )
    site = Path("site/generated")
    result = {
        "guide_m": survey.route(guide).length,
        "route": read_json(guide),
        "pilot": settings["pilot"],
        "sections": [],
    }
    ids = settings["projects"]
    if len(set(ids)) != len(ids) or any(
        not re.fullmatch(r"[a-zA-Z0-9_-]+", key) for key in ids
    ):
        raise ValueError("Use unique local project IDs")
    ends = {}
    for key in ids:
        folder = Path("data/processed") / key
        if not (folder / "generation.json").is_file():
            print(key, "guide only")
            continue
        item, ends[key] = publish_section(
            guide.with_name(key + ".geojson"),
            guide,
            folder,
            Path("build") / key / "stage",
            site,
        )
        print(key, round(item["road_m"], 2), "m of road")
        result["sections"].append(item)
    result["boundaries"] = boundaries(result["sections"], ends)
    if settings.get("review"):
        if project.sha(guide) != settings["guide_sha256"]:
            raise ValueError("Review gap annotations against this guide")
        cache = Path("data/processed") / (name + ".support.json")
        key = project.sha(guide.with_suffix(".stages.toml"))
        if check_gaps:
            review = inspect_gaps(guide, settings)
            cache.parent.mkdir(parents=True, exist_ok=True)
            survey.write_json(cache, {"key": key, "review": review})
        report = read_json(cache) if cache.exists() else {}
        result["review"] = (
            report["review"] if report.get("key") == key else settings["review"]
        )
    dest = site / (name + ".json")
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = dest.with_suffix(".json.part")
    temp.write_text(
        json.dumps(result, allow_nan=False, separators=(",", ":")), encoding="utf8"
    )
    temp.replace(dest)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("guide", help="Guide with sibling .stages.toml")
    parser.add_argument(
        "--inspect-gaps",
        action="store_true",
        help="Probe ground in the configured review windows",
    )
    args = parser.parse_args()
    publish(args.guide, check_gaps=args.inspect_gaps)

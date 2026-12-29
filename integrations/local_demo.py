"""Refresh the local pilot demo with verified placements and source evidence."""

import argparse
import hashlib
import json
import shutil
from collections import Counter
from pathlib import Path

import numpy as np
from horizon import sightlines, verify
from horizon_map import map_data
from roadside import verify_roadside
from roadside_demo import render_samples
from trees import verify_trees

from touge.rail_review import alignment, coverage
from touge.references import import_photos
from touge.survey import write_json


def publish(prepared, report, generated):
    stage = json.loads((prepared / "stage.json").read_bytes())
    if stage["id"] != "hakone":
        raise ValueError("This demo describes the forward pilot")
    digest = hashlib.sha256((generated / "scenery.geojson").read_bytes()).hexdigest()
    trees = stage["validation"]["trees"]
    if trees["scenery_sha256"] != digest:
        raise ValueError(
            "Refresh the site from the same scenery before showing placements"
        )
    report = json.loads(report.read_bytes())
    summary = verify_trees(stage, report)
    review = json.loads((prepared / "tree-review.json").read_bytes())
    states = {row["id"]: row["status"] for row in review}
    if len(states) != len(review) or Counter(states.values()) != trees["statuses"]:
        raise ValueError("Tree review disagrees with prepared stage")
    write_json(
        generated / "tree-review.json",
        {"scenery_sha256": digest, "states": states, **summary},
    )
    if "roadside" not in stage["validation"]:
        shutil.copy2(prepared / "menu/art.png", generated / "survey-art.png")
        return
    structures = verify_roadside(stage, report)
    verified = verify(stage, report)
    rows = json.loads((prepared / "roadside-review.json").read_bytes())
    scenery = json.loads((generated / "scenery.geojson").read_bytes())
    by_id = {f["id"]: f["properties"] for f in scenery["features"]}
    if (
        len({r["id"] for r in rows}) != len(rows)
        or Counter(r["status"] for r in rows) != structures["statuses"]
        or structures["scenery_sha256"] != digest
    ):
        raise ValueError("Inconsistent roadside decisions")
    for row in rows:
        props = by_id[row["id"]]
        for key in (
            "method",
            "inferred",
            "echo_rows",
            "side",
            "start_m",
            "end_m",
            "height_m",
            "confidence",
            "conflicts",
            "source",
        ):
            row[key] = props.get(key)
    _, menu = import_photos(Path.cwd(), "hakone", site=True)
    if menu["sha256"] != stage["validation"]["menu_photo"]["sha256"]:
        raise ValueError("Rebuild after changing the reference photo")
    shutil.copy2(prepared / "menu/art.png", generated / "location-art.png")
    metrics = stage["validation"]["horizon"]
    albedo = prepared / "render/touge_vista.dds"
    if hashlib.sha256(albedo.read_bytes()).hexdigest() != metrics["albedo_sha256"]:
        raise ValueError("Background changed since packaging")
    shutil.copyfile(
        prepared / "render/touge_vista.png", generated / "terrain-material.png"
    )
    with np.load(Path("data/processed") / stage["id"] / "mesh.npz") as mesh:
        timed = coverage(rows, alignment(stage, mesh))
    width = json.loads((generated / "width.json").read_bytes())
    data = {
        "frame": width["frame"],
        "coverage": timed,
        "satellite": metrics.get("satellite"),
        "atlas_bounds": metrics["atlas_bounds_en_m"],
        "summary": structures,
        "horizon": {**verified, "span_m": stage["validation"]["horizon"]["span_m"]},
        "samples": render_samples(prepared, generated),
        "rows": rows,
        "geo": map_data(prepared, stage),
        "sightlines": sightlines(prepared),
    }
    write_json(generated / "roadside-review.json", data)
    print(
        f"Refreshed {len(states)} trees and {len(rows)} roadside decisions in {generated}"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("prepared", type=Path)
    p.add_argument("report", type=Path)
    args = p.parse_args()
    publish(args.prepared, args.report, Path("site/generated"))

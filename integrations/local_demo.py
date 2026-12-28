"""Refresh the local pilot demo with verified tree decisions and original survey art."""

import argparse
import hashlib
import json
import shutil
from collections import Counter
from pathlib import Path

from trees import verify_trees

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
    summary = verify_trees(stage, json.loads(report.read_bytes()))
    review = json.loads((prepared / "tree-review.json").read_bytes())
    states = {row["id"]: row["status"] for row in review}
    if len(states) != len(review) or Counter(states.values()) != trees["statuses"]:
        raise ValueError("Tree review disagrees with prepared stage")
    write_json(
        generated / "tree-review.json",
        {"scenery_sha256": digest, "states": states, **summary},
    )
    shutil.copy2(prepared / "menu/art.png", generated / "survey-art.png")
    print(f"Refreshed {len(states)} tree decisions and survey art in {generated}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("prepared", type=Path)
    p.add_argument("report", type=Path)
    args = p.parse_args()
    publish(args.prepared, args.report, Path("site/generated"))

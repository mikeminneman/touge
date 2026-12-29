"""Publish a private screenshot selection and its original guardrail decisions locally."""

import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path

import numpy as np

from touge.rail_review import alignment, coverage
from touge.survey import write_json


def publish(manifest, baseline, prepared, generated, *, archive_only=False):
    doc = json.loads(manifest.read_bytes())
    stage = json.loads((prepared / "stage.json").read_bytes())
    old = json.loads((baseline / "roadside-review.json").read_bytes())
    frame = json.loads((baseline / "width.json").read_bytes())["frame"]
    if doc["frame"] != frame or doc["project"] != stage["id"]:
        raise ValueError("Drive observations are in another project or frame")
    digest = hashlib.sha256((baseline / "scenery.geojson").read_bytes()).hexdigest()
    if (
        not digest
        == stage["validation"]["roadside"]["scenery_sha256"]
        == old["summary"]["scenery_sha256"]
    ):
        raise ValueError("Drive and survey snapshots disagree")
    with np.load(baseline / "mesh.npz") as mesh:
        axis = alignment(stage, mesh)
    key = doc["id"]
    if not re.fullmatch(r"drive[0-9]+", key):
        raise ValueError("Use a local drive ID such as drive03")
    selected = []
    for i, shot in enumerate(doc["shots"], 1):
        path = Path(shot["file"])
        if (
            path.suffix.lower() not in {".jpg", ".png"}
            or hashlib.sha256(path.read_bytes()).hexdigest() != shot["sha256"]
        ):
            raise ValueError(f"Capture {i} changed")
        distance = shot.get("timed_m")
        station = None
        if distance is not None:
            if not 0 <= distance <= axis[2]:
                raise ValueError("Timed observation outside drive")
            station = round(float(np.interp(distance, axis[0], axis[1])), 1)
        filename = f"{key}/{i:02d}{path.suffix.lower()}"
        selected.append(
            {
                "src": "generated/" + filename,
                "timer": shot["timer"],
                "note": shot["note"],
                "timed_m": distance,
                "station_m": station,
            }
        )
    (generated / key).mkdir(parents=True, exist_ok=True)
    for shot, record in zip(doc["shots"], selected, strict=True):
        shutil.copyfile(
            shot["file"], generated / record["src"].removeprefix("generated/")
        )
    write_json(
        generated / key / "review.json",
        {
            "title": doc["title"],
            "frame": frame,
            "shots": selected,
            "coverage": coverage(old["rows"], axis),
        },
    )
    if not archive_only:
        shutil.copyfile(
            generated / key / "review.json", generated / "drive-review.json"
        )
    print("Local drive observations", len(selected))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for argument in ("manifest", "baseline", "prepared"):
        parser.add_argument(argument, type=Path)
    parser.add_argument(
        "--archive-only", action="store_true", help="Keep the existing primary gallery"
    )
    args = parser.parse_args()
    publish(
        args.manifest,
        args.baseline,
        args.prepared,
        Path("site/generated"),
        archive_only=args.archive_only,
    )

"""Add ACRMapGenerator's draft pace notes to an isolated copy of a Touge stage."""

import json
import shutil
import sys
from pathlib import Path

import numpy as np
from acr_map_generator.export.pacenotes import make_pacenotes

from touge.acr import validate


def prepare(source: Path, target: Path):
    print(validate(source))
    stage = json.loads((source / "stage.json").read_text(encoding="utf-8"))
    line = np.array(stage["road_line"])
    plan = np.column_stack([line[:, 0], -line[:, 2]])
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(plan, axis=0), axis=1))]
    s *= stage["total_distance_m"] / s[-1]
    start, finish = (stage["timing"][i]["distance"] for i in (0, -1))
    notes = make_pacenotes(plan, s, start, finish, 0.0, z=line[:, 1], gentle=True)
    stage["pacenotes"] = notes
    stage["sources"]["credit"] = (
        "Pace notes made with ACR Map Generator, awaiting driver review"
    )
    stage["sources"]["url"] = "https://github.com/icq4ever/ACRMapGenerator"
    target.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(source / "collision.glb", target / "collision.glb")
    text = json.dumps(stage, ensure_ascii=False, allow_nan=False, indent=2)
    (target / "stage.json").write_text(text, encoding="utf-8")
    validate(target)
    print(f"Prepared {len(notes['tokens'])} draft pace note tokens in {target}")


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))

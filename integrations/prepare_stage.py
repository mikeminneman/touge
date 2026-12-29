"""Prepare a private builder input with draft pace notes and terrain strips."""

import json
import shutil
import sys
import tomllib
from pathlib import Path

import numpy as np
from acr_map_generator.export import difficulty
from acr_map_generator.export.pacenotes import make_pacenotes
from horizon import add_horizon
from plaza import add_plazas
from roadside import add_roadside
from trees import add_trees

from touge.acr import validate
from touge.asphalt import apply_asphalt
from touge.paint_ir import add_paint
from touge.preview import prepare as prepare_preview
from touge.references import import_photos
from touge.terrain import from_survey
from touge.terrain_ir import add_terrain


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
    builder = Path(difficulty.__file__).resolve().parents[3] / "builder"
    print("Asphalt", apply_asphalt(stage, builder))
    stage["difficulty"] = {**(difficulty.of(stage) or {}), **stage["difficulty"]}
    stage["sources"]["credit"] = (
        "Pace notes made with ACR Map Generator, awaiting driver review"
    )
    stage["sources"]["url"] = "https://github.com/icq4ever/ACRMapGenerator"
    target.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(source / "collision.glb", target / "collision.glb")
    text = json.dumps(stage, ensure_ascii=False, allow_nan=False, indent=2)
    (target / "stage.json").write_text(text, encoding="utf-8")
    validate(target)
    cloud = (
        Path(__file__).resolve().parents[1]
        / "data"
        / "processed"
        / source.parent.name
        / "cloud.npz"
    )
    terrain, support = from_survey(target, cloud)
    print("Terrain sampling", support)
    print("Terrain joins", add_terrain(target, terrain))
    print(
        "Paint",
        add_paint(target, cloud.parent, reverse=stage["id"].endswith("Reverse")),
    )
    print("Trees", add_trees(target, cloud.parent))
    config = cloud.parents[3] / "routes" / (cloud.parent.name + ".toml")
    settings = (
        tomllib.loads(config.read_text(encoding="utf8")) if config.is_file() else {}
    )
    allow = settings.get("stage", {}).get("allow_rail_offset", False)
    if type(allow) is not bool:
        raise ValueError("stage.allow_rail_offset must be a boolean")
    print("Roadside", add_roadside(target, cloud.parent, allow_rail_offset=allow))
    print("Plazas", add_plazas(target, cloud.parent))
    print("Horizon", add_horizon(target, cloud.parent))
    photo = import_photos(cloud.parents[3], cloud.parent.name, menu_only=True)
    print("Menu preview", prepare_preview(target, cloud, photo))
    print(f"Prepared {len(notes['tokens'])} draft pace note tokens in {target}")


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))

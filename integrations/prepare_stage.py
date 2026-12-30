"""Prepare a private builder input with draft pace notes and terrain strips."""

import argparse
import json
import shutil
import tomllib
from pathlib import Path

import numpy as np
from acr_map_generator.export import difficulty
from acr_map_generator.export.pacenotes import make_pacenotes
from horizon import add_horizon
from landmarks import add_landmarks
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
from touge.visual import PROFILES
from touge.visual_relief import PROFILES as RELIEF_PROFILES


def prepare(
    source: Path,
    target: Path,
    *,
    ridge="source",
    walls="source",
    relief="off",
    foothills=False,
    fixtures=False,
    sign_finish=False,
    path_fence: str | None = None,
    utility_spans=False,
    utility_camera_control: Path | None = None,
    grove=False,
    canopy_shade=False,
    grove_detail=False,
    leaf_strength=0.93,
    island=False,
    plant_plan: Path | None = None,
    minami_stand: Path | None = None,
    coping_control: Path | None = None,
    graded_coping=False,
    chord_control: Path | None = None,
):
    if graded_coping and coping_control is None:
        raise ValueError("Graded coping requires a registered dry coping control")
    if minami_stand is not None and plant_plan is None:
        raise ValueError("Minami stand requires the matching parent planting plan")
    if sign_finish and not fixtures:
        raise ValueError("Sign finish needs the registered Skyline fixtures")
    if utility_camera_control is not None and not utility_spans:
        raise ValueError("Utility camera control requires utility spans")
    if canopy_shade and not (
        grove and foothills and ridge == "balanced" and relief != "off"
    ):
        raise ValueError("Canopy shade needs the registered grove and regional relief")
    if grove_detail and not grove:
        raise ValueError("Grove detail needs a registered grove")
    if leaf_strength != 0.93 and not grove_detail:
        raise ValueError("Leaf strength requires grove detail")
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
    print(
        "Roadside",
        add_roadside(target, cloud.parent, allow_rail_offset=allow, walls=walls),
    )
    print("Plazas", add_plazas(target, cloud.parent, island=island))
    print("Landmarks", add_landmarks(target, cloud.parent))
    if fixtures:
        from fixtures import add_fixtures

        placed = add_fixtures(target, cloud.parent)
        if not placed.get("enabled"):
            raise ValueError("No registered fixtures for this project")
        print("Surveyed fixtures", placed)
    print(
        "Horizon",
        add_horizon(
            target,
            cloud.parent,
            profile=ridge,
            relief=relief,
            sheets=support["tiles"] if foothills else None,
            canopy_shade=canopy_shade,
        ),
    )
    if grove:
        from grove_layer import add_grove

        print(
            "Distant forest",
            add_grove(
                target, cloud.parent, detail=grove_detail, strength=leaf_strength
            ),
        )
    photo = import_photos(cloud.parents[3], cloud.parent.name, menu_only=True)
    print("Menu preview", prepare_preview(target, cloud, photo))
    if coping_control is not None:
        from coping_control import apply as fit_walls

        print(
            "Wall coping",
            fit_walls(target, cloud.parent, coping_control, graded=graded_coping),
        )
    if chord_control is not None:
        from chord_control import apply as fit_cables

        result = fit_cables(
            target,
            cloud.parent,
            chord_control,
            path_fence=path_fence,
            utility=utility_spans,
            utility_camera=utility_camera_control is not None,
        )
        print("Checked cable intervals", result["bays"])
    if path_fence is not None:
        from path_fence import add_path_fence

        print("Path fence", add_path_fence(target, cloud.parent, path_fence))
    if utility_spans:
        # The coping control pins the previous unplanted stage. Its wall
        # adjustment precedes utility clearance and the planting snapshot.
        from utility_spans import add_utility

        if utility_camera_control is None:
            placed = add_utility(target, cloud.parent)
        else:
            from integrations.utility_camera import install

            placed = install(source, target, cloud.parent, utility_camera_control)
        if not placed.get("enabled"):
            raise ValueError("No registered utility spans for this project")
        print("Surveyed utility lines", placed)
    if plant_plan is not None:
        from visual_native import attach

        print("Ground cover", attach(target, plant_plan))
        if minami_stand is not None:
            import minami_native

            stand = minami_native.attach(target, minami_stand, plant_plan)
            print(
                "Minami canopy", stand["instances"], "references", stand["plan_sha256"]
            )
    if sign_finish:
        from sign_finish import apply as finish_signs

        print("Sign finish", finish_signs(target))
    print(f"Prepared {len(notes['tokens'])} draft pace note tokens in {target}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--ridge", choices=PROFILES, default="source")
    parser.add_argument(
        "--walls", choices=(*PROFILES, "weathered", "compact"), default="source"
    )
    parser.add_argument("--relief", choices=RELIEF_PROFILES, default="off")
    parser.add_argument("--foothills", action="store_true")
    parser.add_argument("--fixtures", action="store_true")
    parser.add_argument("--sign-finish", action="store_true")
    parser.add_argument("--path-fence", choices=("measured", "survey"))
    parser.add_argument("--utility-spans", action="store_true")
    parser.add_argument("--utility-camera-control", type=Path)
    parser.add_argument("--grove", action="store_true")
    parser.add_argument("--canopy-shade", action="store_true")
    parser.add_argument("--grove-detail", action="store_true")
    parser.add_argument(
        "--leaf-strength", type=float, choices=(0.73, 0.93), default=0.93
    )
    parser.add_argument("--island", action="store_true")
    parser.add_argument("--plant-plan", type=Path)
    parser.add_argument("--minami-stand", type=Path)
    parser.add_argument("--coping-control", type=Path)
    parser.add_argument("--graded-coping", action="store_true")
    parser.add_argument("--chord-control", type=Path)
    prepare(**vars(parser.parse_args()))

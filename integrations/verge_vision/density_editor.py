"""Unreal Editor process. Thin only the private low layer and never save the level."""

import hashlib
import importlib.util
import json
from pathlib import Path


def module(name, script):
    spec = importlib.util.spec_from_file_location(name, script)
    ref = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ref)
    return ref


def main(ue):
    root = Path(
        ue.Paths.convert_relative_path_to_full(ue.Paths.project_dir())
    ).resolve()
    if (
        root.name != "studio"
        or root.parent.parent.name != "vision"
        or not (root / "request.json").is_file()
    ):
        raise ValueError("Expected a private comparison copy")
    verify = module(
        "validate_field", Path(__file__).resolve().parents[1] / "susuki_editor.py"
    )
    base = module("base_field", root / "Scripts/bootstrap.py")
    spec = verify.read(root / "request.json")
    study = root / "Study"
    poses = verify.read(study / "poses.json")
    groups = verify.read(study / "groups.json")
    report = verify.read(study / "report.json")
    actors = ue.get_editor_subsystem(ue.EditorActorSubsystem)
    ue.AssetRegistryHelpers.get_asset_registry().wait_for_completion()
    world = ue.get_editor_subsystem(ue.UnrealEditorSubsystem).get_editor_world()
    verify.require(
        world.get_path_name().split(".")[0] == "/Game/Minami/L_Mature"
        and ue.SystemLibrary.get_engine_version().startswith("5.6.1-"),
        "Wrong studio",
    )
    subset = spec["subset"]
    verify.require(
        0 < len(subset) <= len(groups["Cover"])
        and set(subset) <= set(groups["Cover"])
        and len(set(subset)) == len(subset),
        "Unregistered root",
    )
    cover = [
        c
        for a in actors.get_all_level_actors()
        if a.get_actor_label() == "Susuki Cover"
        for c in a.get_components_by_class(ue.HierarchicalInstancedStaticMeshComponent)
    ]
    (component,) = cover
    component.clear_instances()
    component.add_instances(
        [base.transform(ue, poses[i]) for i in subset], False, True, False
    )
    groups["Cover"] = subset
    fields = verify.validate(
        ue, base, actors, poses, {"Susuki " + k: v for k, v in groups.items()}, report
    )
    out = root.parent / spec["run"]
    verify.require(
        out.parent == root.parent and not out.exists(), "Preserve comparison"
    )
    verify.render(ue, world, actors, out, report, fields)
    with (out / "receipt.json").open("x") as file:
        json.dump(
            {
                "roots": len(subset),
                "request": hashlib.sha256(
                    (root / "request.json").read_bytes()
                ).hexdigest(),
            },
            file,
        )


if __name__ == "__main__":
    import unreal

    main(unreal)

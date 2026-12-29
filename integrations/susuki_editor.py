"""UE 5.6.1 editor entry point for an isolated pair of Minami maps."""

import hashlib
import importlib.util
import json
from pathlib import Path


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_bytes())


def build(ue, base, actors, study, groups, poses):
    levels = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
    assets = ue.get_editor_subsystem(ue.EditorAssetSubsystem)
    new = base.DEST + "/L_Mature"
    require(not assets.does_asset_exist(new), "Mature map already exists")
    require(levels.new_level_from_template(new, base.LEVEL), "Could not copy Minami")
    tools = ue.AssetToolsHelpers.get_asset_tools()
    (host,) = [
        a
        for a in actors.get_all_level_actors()
        if a.get_actor_label() == base.DEST.split("/")[-1] + " silvergrass"
    ]
    require(actors.destroy_actor(host), "Original field remains in proposed level")
    # Use uniquely named files, then set all channels explicitly. The baseline
    # importer selects sRGB by the stem 'color', so handle the longer names here.
    maps = []
    for name in ("color", "normal", "spec"):
        task = ue.AssetImportTask()
        task.filename = str(study / ("long_" + name + ".png"))
        task.destination_path = base.DEST + "/Long"
        task.automated = True
        task.async_ = False
        task.replace_existing = False
        task.save = False
        tools.import_asset_tasks([task])
        (tex,) = task.get_objects()
        require(
            isinstance(tex, ue.Texture2D)
            and tex.get_path_name().startswith(base.DEST + "/Long/"),
            "Map collision",
        )
        color = name == "color"
        comp = ue.TextureCompressionSettings
        tex.set_editor_property(
            "compression_settings", comp.TC_DEFAULT if color else comp.TC_MASKS
        )
        tex.set_editor_property("srgb", color)
        tex.set_editor_property("compression_no_alpha", False)
        tex.set_editor_property("flip_green_channel", False)
        if color:
            tex.set_editor_property(
                "alpha_coverage_thresholds", ue.Vector4(0, 0, 0, 0.10)
            )
            tex.set_editor_property("do_scale_mips_for_alpha_coverage", True)
        maps.append(tex)
    mat = base.material(ue, tools, "M_LongSusuki", maps=maps)
    output = [*maps, mat]
    for key, ids in groups.items():
        levels_data = read(study / (key + ".json"))
        sm = base.static_mesh(ue, "SM_Susuki_" + key, levels_data, mat)
        actor = actors.spawn_actor_from_class(ue.Actor, ue.Vector(), ue.Rotator())
        actor.set_actor_label("Susuki " + key)
        actor.set_folder_path("Field")
        base.field(ue, actor, sm, [poses[i] for i in ids])
        output.append(sm)
    require(
        assets.save_loaded_assets(output, False) and levels.save_current_level(),
        "Could not save proposed field",
    )


def validate(ue, base, actors, poses, groups, report):
    found = {}
    for actor in actors.get_all_level_actors():
        for component in actor.get_components_by_class(
            ue.HierarchicalInstancedStaticMeshComponent
        ):
            label = actor.get_actor_label()
            require(label not in found, "Duplicate field group")
            found[label] = component
    require(set(found) == set(groups), "Unexpected HISM groups " + str(found))
    for name, ids in groups.items():
        field = found[name]
        mesh = field.get_editor_property("static_mesh")
        original = name == base.DEST.split("/")[-1] + " silvergrass"
        expected = "SM_Susuki" if original else "SM_Susuki_" + name.split(" ")[1]
        mat = field.get_material(0)
        require(
            mesh.get_name() == expected
            and field.get_instance_count() == len(ids)
            and [mesh.get_num_triangles(k) for k in range(mesh.get_num_lods())]
            == (
                report["low_triangles"]
                if name == "Susuki Cover"
                else report["triangles"]
            )
            and field.get_collision_enabled() == ue.CollisionEnabled.NO_COLLISION
            and mat.get_name() == ("M_Susuki" if original else "M_LongSusuki")
            and mat.get_editor_property("used_with_instanced_static_meshes")
            and mat.get_editor_property("blend_mode") == ue.BlendMode.BLEND_MASKED
            and abs(mat.get_editor_property("opacity_mask_clip_value") - 0.10) < 1e-6,
            "Bad saved mesh/material " + name,
        )
        for j, index in enumerate(ids):
            actual = field.get_instance_transform(j, True)
            expected = base.transform(ue, poses[index])
            for p in (ue.Vector(), ue.Vector(83, 19, 71), ue.Vector(-36, 73, 141)):
                d = actual.transform_location(p) - expected.transform_location(p)
                require(
                    d.x * d.x + d.y * d.y + d.z * d.z < 0.01**2, "Field transform drift"
                )
    ue.log("Verified all Minami poses and three mesh levels after reopening")
    return list(found.values())


def render(ue, world, actors, folder, report, components):
    folder.mkdir(exist_ok=True)
    lib = ue.RenderingLibrary
    target = lib.create_render_target2d(
        world, 1920, 1080, ue.TextureRenderTargetFormat.RTF_RGBA8
    )
    target.set_editor_property("target_gamma", 2.2)
    for yaw in (30, 120, 210):
        fill = actors.spawn_actor_from_class(
            ue.DirectionalLight,
            ue.Vector(0, 0, 2500),
            ue.Rotator(pitch=-32, yaw=yaw, roll=0),
            transient=True,
        )
        light = fill.light_component
        light.set_mobility(ue.ComponentMobility.MOVABLE)
        light.set_cast_shadows(False)
        light.set_intensity(2.2)
    actors.spawn_actor_from_class(
        ue.ExponentialHeightFog, ue.Vector(0, 0, -350), transient=True
    )
    camera = actors.spawn_actor_from_class(
        ue.SceneCapture2D, ue.Vector(), transient=True
    )
    sensor = camera.get_component_by_class(ue.SceneCaptureComponent2D)
    sensor.set_editor_property("capture_every_frame", False)
    sensor.set_editor_property("capture_on_movement", False)
    sensor.set_editor_property("texture_target", target)
    sensor.set_editor_property(
        "capture_source", ue.SceneCaptureSource.SCS_FINAL_COLOR_LDR
    )
    ue.SystemLibrary.execute_console_command(
        world, "AssetCompilingManager.FinishAllCompilation"
    )

    def frame(name, v):
        camera.set_actor_location_and_rotation(
            ue.Vector(*v["position_cm"]),
            ue.Rotator(roll=0, pitch=v["pitch"], yaw=v["yaw"]),
            False,
            True,
        )
        sensor.set_editor_property("fov_angle", float(v["fov"]))
        sensor.capture_scene()
        lib.export_render_target(world, target, str(folder), name + ".png")
        ue.log("Minami height frame " + name)

    for name, v in report["cameras"].items():
        frame(name, v)
    for comp in components:
        comp.set_visibility(False, True)
    # Compare bare frames in both processes to catch camera, exposure and map drift.
    for name, v in report["cameras"].items():
        frame(name + "-bare", v)
    actors.destroy_actor(camera)
    lib.release_render_target2d(target)


def main(ue):
    root = Path(
        ue.Paths.convert_relative_path_to_full(ue.Paths.project_dir())
    ).resolve()
    study = root / "Study"
    require(
        (
            (root / "MinamiGrass.uproject").is_file()
            or (root / "NagaoGrass.uproject").is_file()
        )
        and (root / "study.json").is_file()
        and ue.SystemLibrary.get_engine_version().split("-")[0] == "5.6.1",
        "Incorrect study project",
    )
    for path, digest in read(root / "study.json").items():
        require(
            hashlib.sha256((root / path).read_bytes()).hexdigest() == digest,
            "Stale " + path,
        )
    spec = importlib.util.spec_from_file_location(
        "height_base", root / "Scripts/bootstrap.py"
    )
    base = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(base)
    ue.AssetRegistryHelpers.get_asset_registry().wait_for_completion()
    actors = ue.get_editor_subsystem(ue.EditorActorSubsystem)
    world = ue.get_editor_subsystem(ue.UnrealEditorSubsystem).get_editor_world()
    level = world.get_path_name().split(".")[0]
    poses = read(study / "poses.json")
    groups = read(study / "groups.json")
    report = read(study / "report.json")
    original_count = report.get("original_count", 3905)
    require(
        len(poses) == report["count"]
        and len(poses) >= original_count
        and original_count in (3905, 5983)
        and sorted(i for ids in groups.values() for i in ids)
        == list(range(len(poses))),
        "Mismatched study population",
    )
    if level == "/Engine/Maps/Entry":
        action = "build"
        build(ue, base, actors, study, groups, poses)
    else:
        require(level in (base.LEVEL, base.DEST + "/L_Mature"), "Unexpected world")
        original = level == base.LEVEL
        action = "before" if original else "after"
        names = (
            {base.DEST.split("/")[-1] + " silvergrass": range(original_count)}
            if original
            else {"Susuki " + k: v for k, v in groups.items()}
        )
        components = validate(ue, base, actors, poses, names, report)
        render(ue, world, actors, root / "Saved" / action, report, components)
    with (root / "Saved" / (action + ".json")).open("x", encoding="utf8") as f:
        json.dump(
            {
                "action": action,
                "count": original_count if action == "before" else len(poses),
                "control": report["control"],
                "engine": ue.SystemLibrary.get_engine_version(),
            },
            f,
        )
    ue.log("Minami silvergrass height study complete " + action)


if __name__ == "__main__":
    import unreal

    main(unreal)

"""Render the saved studio map from its dashboard cameras without saving edits."""

import hashlib
import json
from pathlib import Path


def check(ok, message):
    if not ok:
        raise ValueError(message)


def capture(ue):
    root = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_dir()))
    saved = root / "Saved"
    receipt = json.loads((saved / "GrassReview.json").read_bytes())
    scene = json.loads((root / "Exchange/scene.json").read_bytes())
    check(
        receipt["manifest"]
        == hashlib.sha256((root / "manifest.json").read_bytes()).hexdigest()
        and ue.SystemLibrary.get_engine_version() == receipt["engine"]
        and (root / "MinamiGrass.uproject").is_file(),
        "Unexpected project or engine",
    )
    world = ue.get_editor_subsystem(ue.UnrealEditorSubsystem).get_editor_world()
    check(world.get_path_name().split(".")[0] == receipt["level"], "Wrong editor level")
    actors = ue.get_editor_subsystem(ue.EditorActorSubsystem)
    (host,) = [
        a
        for a in actors.get_all_level_actors()
        if a.get_actor_label() == "Minami silvergrass"
    ]
    (hism,) = host.get_components_by_class(ue.HierarchicalInstancedStaticMeshComponent)
    mesh = hism.get_editor_property("static_mesh")
    mat = hism.get_material(0)
    check(
        mesh.get_path_name() == "/Game/Minami/SM_Susuki.SM_Susuki"
        and mat.get_path_name() == "/Game/Minami/M_Susuki.M_Susuki"
        and mat.get_editor_property("used_with_instanced_static_meshes")
        and mat.get_editor_property("blend_mode") == ue.BlendMode.BLEND_MASKED
        and hism.get_collision_enabled() == ue.CollisionEnabled.NO_COLLISION
        and hism.get_instance_count() == scene["patches"]
        and [mesh.get_num_triangles(i) for i in range(mesh.get_num_lods())]
        == scene["triangles"],
        "Saved field differs from the authored field",
    )
    # Every transform must survive a process restart in world space.
    poses = json.loads((root / "Exchange/poses.json").read_bytes())
    for i, row in enumerate(poses):
        t = hism.get_instance_transform(i, True)
        check(t is not None, "Missing instance")
        expected = ue.Transform()
        expected.translation = ue.Vector(*row[:3])
        expected.rotation = ue.Quat(*row[3:7])
        expected.scale3d = ue.Vector(*row[7:])
        for point in (ue.Vector(), ue.Vector(83, 19, 71)):
            delta = t.transform_location(point) - expected.transform_location(point)
            check(
                delta.x**2 + delta.y**2 + delta.z**2 < 0.01**2, "Saved transform drift"
            )
    ue.log("Minami saved HISM verified")
    render = ue.RenderingLibrary
    output = saved / "GrassRenders"
    output.mkdir(exist_ok=True)
    target = render.create_render_target2d(
        world, 1280, 720, ue.TextureRenderTargetFormat.RTF_RGBA8
    )
    target.set_editor_property("target_gamma", 2.2)
    # Soft wrap lighting for the reverse side of the folded leaves. These
    # inspection lights belong only to this offscreen session.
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
    actor = actors.spawn_actor_from_class(
        ue.SceneCapture2D, ue.Vector(), transient=True
    )
    sensor = actor.get_component_by_class(ue.SceneCaptureComponent2D)
    sensor.set_editor_property("capture_every_frame", False)
    sensor.set_editor_property("capture_on_movement", False)
    sensor.set_editor_property("texture_target", target)
    sensor.set_editor_property(
        "capture_source", ue.SceneCaptureSource.SCS_FINAL_COLOR_LDR
    )
    stops = {v["stop"]: v for v in scene["cameras"] if "stop" in v}

    def command(s):
        ue.SystemLibrary.execute_console_command(world, s)

    command("AssetCompilingManager.FinishAllCompilation")
    command("ListTextures")

    def frame(name, view):
        actor.set_actor_location_and_rotation(
            ue.Vector(*view["position_cm"]),
            ue.Rotator(pitch=view["pitch"], yaw=view["yaw"], roll=0),
            False,
            True,
        )
        sensor.set_editor_property("fov_angle", float(view["fov"]))
        sensor.capture_scene()
        render.export_render_target(world, target, str(output), name + ".png")
        ue.log("Captured Minami " + name)

    for name, v in stops.items():
        frame(name, v)
    for lod in range(3):
        command(f"foliage.ForceLOD {lod}")
        frame("lod" + str(lod), stops["bank"])
    command("foliage.ForceLOD -1")
    hism.set_visibility(False, True)
    frame("control", stops["bank"])
    actors.destroy_actor(actor)
    render.release_render_target2d(target)


if __name__ == "__main__":
    import unreal

    capture(unreal)

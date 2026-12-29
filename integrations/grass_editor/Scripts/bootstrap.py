"""One-shot UE 5.6.1 editor bootstrap. Requires this isolated empty project."""

import hashlib
import json
from pathlib import Path

DEST = "/Game/Minami"
LEVEL = DEST + "/L_Minami"
CLIP = 0.10


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(root, project, content, engine):
    require(engine.split("-")[0] == "5.6.1", "Expected UE 5.6.1")
    require(
        root.resolve() == root
        and project.resolve(strict=True) == root / "MinamiGrass.uproject"
        and content.resolve(strict=True) == root / "Content",
        "Open only the generated MinamiGrass project",
    )
    require(not (root / "Saved/GrassReview.json").exists(), "Already built")
    for p in content.rglob("*"):
        require(
            p.is_dir() and p.resolve() == p and not p.is_symlink(),
            "Content must be empty",
        )
    for name, stamp in read(root / "manifest.json").items():
        path = root / name
        require(
            path.resolve().is_relative_to(root)
            and path.resolve() == path
            and digest(path) == stamp,
            "Changed input " + name,
        )


def texture(ue, tools, source, name):
    task = ue.AssetImportTask()
    task.filename = str(source / (name + ".png"))
    task.destination_path = DEST + "/Maps"
    task.automated = True
    task.async_ = False
    task.replace_existing = False
    task.save = False
    tools.import_asset_tasks([task])
    imported = task.get_objects()
    require(
        len(imported) == 1 and isinstance(imported[0], ue.Texture2D),
        f"Expected one Texture2D from {name}.png, received {list(imported)}",
    )
    tex = imported[0]
    path = tex.get_path_name()
    require(path.startswith(DEST + "/Maps/"), f"Unexpected texture destination {path}")
    # Keep packed normal RGB and roughness A. Normalmap compression discards A.
    color = name == "color"
    comp = ue.TextureCompressionSettings
    settings = {
        "compression_settings": comp.TC_DEFAULT if color else comp.TC_MASKS,
        "srgb": color,
        "compression_no_alpha": False,
        "flip_green_channel": False,
    }
    for key, value in settings.items():
        tex.set_editor_property(key, value)
    if color:
        tex.set_editor_property("alpha_coverage_thresholds", ue.Vector4(0, 0, 0, CLIP))
        tex.set_editor_property("do_scale_mips_for_alpha_coverage", True)
        require(
            tex.get_editor_property("do_scale_mips_for_alpha_coverage")
            and abs(tex.get_editor_property("alpha_coverage_thresholds").w - CLIP)
            < 1e-6,
            f"Alpha coverage settings changed on {path}",
        )
    for key, expected in settings.items():
        actual = tex.get_editor_property(key)
        require(actual == expected, f"{path} {key} is {actual}, expected {expected}")
    ue.log(f"Minami texture {path} {settings['compression_settings']} sRGB={color}")
    return tex


def material(ue, tools, name, *, maps=None, colour=None):
    lib, props = ue.MaterialEditingLibrary, ue.MaterialProperty
    mat = tools.create_asset(name, DEST, ue.Material, ue.MaterialFactoryNew())
    require(
        mat and mat.get_path_name() == f"{DEST}/{name}.{name}",
        "Wrong material destination",
    )

    def node(kind, x, y, **values):
        expr = lib.create_material_expression(mat, kind, x, y)
        require(expr is not None, "Missing material expression")
        for key, value in values.items():
            expr.set_editor_property(key, value)
        return expr

    def output(expr, prop, channel=""):
        require(
            lib.connect_material_property(expr, channel, prop),
            "Unconnected material output " + str(prop),
        )

    if maps:
        mat.set_editor_property("blend_mode", ue.BlendMode.BLEND_MASKED)
        mat.set_editor_property(
            "shading_model", ue.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE
        )
        mat.set_editor_property("two_sided", True)
        mat.set_editor_property("used_with_instanced_static_meshes", True)
        mat.set_editor_property("opacity_mask_clip_value", CLIP)
        samplers = ue.MaterialSamplerType
        color, normal, spec = [
            node(
                ue.MaterialExpressionTextureSample,
                -950,
                i * 340,
                texture=tex,
                sampler_type=samplers.SAMPLERTYPE_COLOR
                if i == 0
                else samplers.SAMPLERTYPE_MASKS,
            )
            for i, tex in enumerate(maps)
        ]
        output(color, props.MP_BASE_COLOR)
        output(color, props.MP_SUBSURFACE_COLOR)
        output(color, props.MP_OPACITY_MASK, "A")
        output(normal, props.MP_ROUGHNESS, "A")
        output(spec, props.MP_SPECULAR, "R")
        unpack = node(
            ue.MaterialExpressionConstantBiasScale, -620, 350, bias=-0.5, scale=2.0
        )
        unit = node(ue.MaterialExpressionNormalize, -370, 350)
        require(
            lib.connect_material_expressions(normal, "", unpack, "")
            and lib.connect_material_expressions(unpack, "", unit, ""),
            "Normal decode failed",
        )
        output(unit, props.MP_NORMAL)
    else:

        def linear(byte):
            x = byte / 255
            return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4

        rgb = [linear(c) for c in bytes.fromhex(colour.lstrip("#"))]
        diffuse = node(
            ue.MaterialExpressionConstant3Vector,
            -350,
            0,
            constant=ue.LinearColor(*rgb, 1),
        )
        output(diffuse, props.MP_BASE_COLOR)
        output(
            node(ue.MaterialExpressionConstant, -350, 230, r=0.92), props.MP_ROUGHNESS
        )
    lib.recompile_material(mat)
    if maps:
        require(
            mat.get_editor_property("used_with_instanced_static_meshes")
            and mat.get_editor_property("two_sided")
            and mat.get_editor_property("blend_mode") == ue.BlendMode.BLEND_MASKED
            and abs(mat.get_editor_property("opacity_mask_clip_value") - CLIP) < 1e-6,
            "Incorrect grass material",
        )
    return mat


def static_mesh(ue, name, levels, mat):
    meshes = []
    for data in levels:
        buffers = ue.GeometryScriptSimpleMeshBuffers()
        buffers.vertices = [ue.Vector(*p) for p in data["pos"]]
        indices = data["indices"]
        buffers.triangles = [
            ue.IntVector(*indices[k : k + 3]) for k in range(0, len(indices), 3)
        ]
        uv = data.get("uv") or [(p[0] / 400, p[1] / 400) for p in data["pos"]]
        buffers.uv0 = [ue.Vector2D(*p) for p in uv]
        dynamic = ue.DynamicMesh()
        ue.GeometryScript_MeshEdits.append_buffers_to_mesh(dynamic, buffers)
        meshes.append(dynamic)
    options = ue.GeometryScriptCreateNewStaticMeshAssetOptions(
        enable_recompute_normals=True,
        enable_recompute_tangents=True,
        enable_nanite=False,
        enable_collision=False,
    )
    mesh, status = (
        ue.GeometryScript_NewAssetUtils.create_new_static_mesh_asset_from_mesh_lods(
            meshes, DEST + "/" + name, options
        )
    )
    require(
        mesh and mesh.get_path_name() == f"{DEST}/{name}.{name}",
        f"Failed {name} {status}",
    )
    # UE defaults to automatic simplification of LOD 0 for later levels.
    # Keep each supplied set of folded panels and its own atlas coordinates.
    editor = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
    for i in range(1, len(levels)):
        settings = editor.get_lod_reduction_settings(mesh, i)
        settings.base_lod_model = i
        settings.percent_triangles = 1.0
        settings.percent_vertices = 1.0
        settings.max_deviation = 0.0
        editor.set_lod_reduction_settings(mesh, i, settings)
    mesh.set_editor_property(
        "static_materials",
        [ue.StaticMaterial(material_interface=mat, material_slot_name="Surface")],
    )
    require(
        mesh.get_material(0) == mat and mesh.get_num_lods() == len(levels),
        "Unexpected LOD or material",
    )
    for i, data in enumerate(levels):
        count = mesh.get_num_triangles(i)
        sections = mesh.get_num_sections(i)
        expected = len(data["indices"]) // 3
        require(
            count == expected and sections == 1,
            f"{name} LOD {i} has {count}/{expected} triangles and {sections}/1 sections",
        )
        ue.log(f"Minami mesh {name} LOD {i} has {count} triangles")
    return mesh


def transform(ue, row):
    t = ue.Transform()
    t.translation = ue.Vector(*row[:3])
    t.rotation = ue.Quat(*row[3:7])
    t.scale3d = ue.Vector(*row[7:])
    return t


def field(ue, actor, mesh, poses):
    sub = ue.get_engine_subsystem(ue.SubobjectDataSubsystem)
    lib = ue.SubobjectDataBlueprintFunctionLibrary
    require(sub is not None, "Editor subobject subsystem unavailable")
    handles = sub.k2_gather_subobject_data_for_instance(actor)
    require(len(handles) > 0, "No subobjects found on the grass host")
    parent = None
    for candidate in handles:
        if not lib.is_handle_valid(candidate):
            continue
        data = lib.get_data(candidate)
        if (
            lib.is_valid(data)
            and lib.is_actor(data)
            and lib.get_associated_object(data) == actor
        ):
            parent = candidate
            break
    require(parent is not None, f"Missing actor handle for {actor.get_path_name()}")
    params = ue.AddNewSubobjectParams(
        parent_handle=parent,
        new_class=ue.HierarchicalInstancedStaticMeshComponent.static_class(),
    )
    handle, reason = sub.add_new_subobject(params)
    require(lib.is_handle_valid(handle), f"Invalid HISM handle. {reason}")
    data = lib.get_data(handle)
    require(lib.is_valid(data), f"Invalid HISM subobject. {reason}")
    component = lib.get_associated_object(data)
    require(
        isinstance(component, ue.HierarchicalInstancedStaticMeshComponent)
        and component.get_owner() == actor,
        f"Expected an HISM owned by the grass host. {reason}",
    )
    require(component.set_static_mesh(mesh), "HISM rejected the mesh")
    component.set_collision_enabled(ue.CollisionEnabled.NO_COLLISION)
    component.set_cast_shadow(False)
    transforms = [transform(ue, row) for row in poses]
    component.add_instances(transforms, False, True, False)
    require(component.get_instance_count() == len(poses), "Missing grass instances")
    # Verify both orientation and scale in world space, including tilted rows.
    for i, t in enumerate(transforms):
        actual = component.get_instance_transform(i, True)
        require(actual is not None, f"Missing HISM world transform at instance {i}")
        for p in (ue.Vector(), ue.Vector(83, 19, 71)):
            delta = actual.transform_location(p) - t.transform_location(p)
            require(
                delta.x**2 + delta.y**2 + delta.z**2 < 0.01**2,
                f"HISM transform drift at instance {i}, delta {delta} cm",
            )
    ue.log(f"Minami verified {len(poses)} transforms on {component.get_path_name()}")
    return component


def create(ue, root):
    full = ue.Paths.convert_relative_path_to_full
    project = Path(full(ue.Paths.get_project_file_path()))
    content = Path(full(ue.Paths.project_content_dir()))
    engine = ue.SystemLibrary.get_engine_version()
    check(root, project, content, engine)
    source = root / "Exchange"
    scene, poses = read(source / "scene.json"), read(source / "poses.json")
    require(len(poses) == scene["patches"] and scene["archive"] == 43, "Wrong field")
    tools = ue.AssetToolsHelpers.get_asset_tools()
    assets = ue.get_editor_subsystem(ue.EditorAssetSubsystem)
    levels = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
    actors = ue.get_editor_subsystem(ue.EditorActorSubsystem)
    ue.AssetRegistryHelpers.get_asset_registry().wait_for_completion()
    require(not assets.list_assets("/Game"), "Refusing to edit existing content")
    require(levels.new_level(LEVEL), "Could not create the private Minami level")

    def spawn(cls, label, group, xyz=(0, 0, 0), pitch=0, yaw=0):
        rotation = ue.Rotator(roll=0, pitch=pitch, yaw=yaw)
        a = actors.spawn_actor_from_class(cls, ue.Vector(*xyz), rotation)
        require(a is not None, "Actor creation failed for " + label)
        a.set_actor_label(label)
        a.set_folder_path(group)
        return a

    maps = [texture(ue, tools, source, name) for name in ("color", "normal", "spec")]
    grass = material(ue, tools, "M_Susuki", maps=maps)
    lods = [read(source / f"grass-{i}.json") for i in range(3)]
    mesh = static_mesh(ue, "SM_Susuki", lods, grass)
    output = [*maps, grass, mesh]
    for name in scene["review_layers"]:
        data = read(source / (name + ".json"))
        mat = material(ue, tools, "M_" + name, colour=data["color"])
        surface = static_mesh(ue, "SM_" + name, [data], mat)
        output.extend([mat, surface])
        terrain = spawn(ue.StaticMeshActor, name.capitalize(), "Build 43")
        comp = terrain.static_mesh_component
        require(comp.set_static_mesh(surface), "Could not set " + name)
        comp.set_collision_enabled(ue.CollisionEnabled.NO_COLLISION)
    host = spawn(ue.Actor, "Minami silvergrass", "Field")
    component = field(ue, host, mesh, poses)
    sun = spawn(ue.DirectionalLight, "Afternoon", "Light", (0, 0, 1200), -42, -60)
    sun.light_component.set_mobility(ue.ComponentMobility.MOVABLE)
    sun.light_component.set_intensity(10.0)
    sun.light_component.set_editor_property("atmosphere_sun_light", True)
    spawn(ue.SkyAtmosphere, "Sky", "Light")
    sky = spawn(ue.SkyLight, "Skylight", "Light", (0, 0, 800))
    sky.light_component.set_mobility(ue.ComponentMobility.MOVABLE)
    sky.light_component.set_editor_property("real_time_capture", True)
    for view in scene["cameras"]:
        d, offset = view["timed_m"], view["offset_m"]
        label = f"{d} m  " + (f"Recovery {offset:+d} m" if offset else "Driver")
        camera = spawn(
            ue.CameraActor,
            label,
            "Recovery" if offset else "Driver",
            view["position_cm"],
            view["pitch"],
            view["yaw"],
        )
        camera.camera_component.set_field_of_view(view["fov"])
        if d == 11300 and not offset:
            camera.set_editor_property(
                "auto_activate_for_player", ue.AutoReceiveInput.PLAYER0
            )
            viewport = ue.get_editor_subsystem(ue.UnrealEditorSubsystem)
            viewport.set_level_viewport_camera_info(
                camera.get_actor_location(), camera.get_actor_rotation()
            )
    require(
        assets.save_loaded_assets(output, False) and levels.save_current_level(),
        "Saving review map failed",
    )
    receipt = {
        "manifest": digest(root / "manifest.json"),
        "engine": engine,
        "patches": component.get_instance_count(),
        "triangles": [mesh.get_num_triangles(i) for i in range(3)],
        "assets": [a.get_path_name() for a in output],
        "level": LEVEL,
        "cameras": len(scene["cameras"]),
    }
    with (root / "Saved/GrassReview.json").open("x", encoding="utf8") as stream:
        json.dump(receipt, stream, indent=2)
    ue.log(f"Minami grass review complete. {len(poses)} instances in {LEVEL}")


if __name__ == "__main__":
    import unreal

    create(unreal, Path(__file__).resolve().parents[1])

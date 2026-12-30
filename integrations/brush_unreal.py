"""One-shot editor import of the original Hakone bamboo. Python 3.11, UE 5.6.

Use an empty disposable project without source control. Enable Interchange,
Python Editor Script Plugin and Editor Scripting Utilities. After the editor
has finished loading, run in the Output Log in Cmd mode with absolute paths:

    py "…/brush_unreal.py" --create "…/TougeBrushLab.uproject" "…/bamboo-0-0.glb"

The /Game mount below is the empty project's Content directory. Only the new
material and mesh are selected for saving. Interchange can leave temporary
imports under Incoming. Discard those on close. If interrupted, inspect this
project and start again in a fresh one. No level, cook, game or installer API.
"""

import argparse
import hashlib
import math
from pathlib import Path

SOURCE = "bamboo-0-0.glb"
SHA256 = "a7dd9186aaa443f734ad6d2667266a513c517f16e67caa00c2fe0a0ae16c5dfd"
ROOT = "/Game/TougeBrush"
INCOMING = ROOT + "/Incoming"
DEST = ROOT + "/Bamboo"
MESH = "SM_HakoneBamboo"
MATERIAL = "M_HakoneBamboo"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_source(path):
    """The pin covers generator, positions, linear COLOR_0, faces and material."""
    path = Path(path)
    require(
        path.is_absolute() and path.name == SOURCE, "Expected absolute bamboo-0-0.glb"
    )
    require(path.is_file() and not path.is_symlink(), "Expected a local source file")
    require(
        hashlib.sha256(path.read_bytes()).hexdigest() == SHA256, "Bamboo source changed"
    )
    return path.resolve(strict=True)


def check_project(expected, current, content, version):
    expected, current, content = map(Path, (expected, current, content))
    require(version.startswith("5.6."), "Use Unreal Editor 5.6")
    require(
        expected.is_absolute()
        and expected.suffix == ".uproject"
        and expected.is_file()
        and not expected.is_symlink()
        and expected.resolve() == current.resolve(),
        "Specify the absolute path of the open disposable .uproject",
    )
    require(
        content.is_dir() and content.resolve() == expected.resolve().parent / "Content",
        "Expected the disposable project's own Content folder",
    )
    content = content.resolve()
    # Empty folders created by the editor are fine. Never descend into links.
    pending = [content]
    while pending:
        for entry in pending.pop().iterdir():
            require(
                entry.is_dir()
                and not entry.is_symlink()
                and entry.resolve() == entry
                and entry.name.casefold() != "tougebrush",
                "Expected empty Content with no prior TougeBrush folder or links",
            )
            pending.append(entry)
    return content


def check_geometry(*, triangles, vertices, sections, lods, vertex_colors, low, high):
    """Compare LOD0 render data with the pinned Y-up, metre-scale source."""
    require(triangles == 2912 and sections == lods == 1, "Unexpected bamboo geometry")
    # Interchange can split vertices at normal seams. The GLB uses 4,060
    # distinct positions, all referenced, and 8,736 triangle corners.
    require(
        4060 <= vertices <= 3 * triangles and vertex_colors,
        "Missing vertices or colours",
    )
    require(
        len(low) == len(high) == 3 and all(map(math.isfinite, (*low, *high))),
        "Missing mesh bounds",
    )
    # Accept the horizontal axis convention chosen by Interchange. Preserve
    # the asymmetric root pivot, vertical axis and dimensions in centimetres.
    horizontal = sorted((min(-a, b), max(-a, b)) for a, b in zip(low[:2], high[:2]))
    actual = (*horizontal[0], *horizontal[1], low[2], high[2])
    reference = (56.92386, 75.77685, 60.89301, 77.47601, 0.0, 166.45260)
    require(
        all(abs(x - y) <= 0.1 for x, y in zip(actual, reference)),
        "Wrong bamboo scale, axes or pivot",
    )


def _verify_mesh(mesh, editor):
    box = mesh.get_bounding_box()
    check_geometry(
        triangles=mesh.get_num_triangles(0),
        vertices=mesh.get_num_vertices(0),
        sections=mesh.get_num_sections(0),
        lods=mesh.get_num_lods(),
        vertex_colors=editor.has_vertex_colors(mesh),
        low=(box.min.x, box.min.y, box.min.z),
        high=(box.max.x, box.max.y, box.max.z),
    )


def _incoming(ue, tools, source):
    task = ue.AssetImportTask()
    task.filename = str(source)
    task.destination_path = INCOMING
    task.automated = True
    task.async_ = False
    task.replace_existing = False
    task.replace_existing_settings = False
    task.save = False
    tools.import_asset_tasks([task])
    objects = list(task.get_objects())
    require(
        all(o.get_path_name().startswith(INCOMING + "/") for o in objects),
        "Unexpected import destination",
    )
    meshes = [o for o in objects if isinstance(o, ue.StaticMesh)]
    require(len(meshes) == 1, "Interchange must produce one static mesh")
    return meshes[0]


def _material(ue, tools):
    lib = ue.MaterialEditingLibrary
    mat = tools.create_asset(MATERIAL, DEST, ue.Material, ue.MaterialFactoryNew())
    require(
        mat and mat.get_path_name() == f"{DEST}/{MATERIAL}.{MATERIAL}",
        "Material creation failed",
    )
    mat.set_editor_property("blend_mode", ue.BlendMode.BLEND_OPAQUE)
    mat.set_editor_property("two_sided", True)
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    for i, (prop, value) in enumerate(
        (
            (ue.MaterialProperty.MP_BASE_COLOR, None),
            (ue.MaterialProperty.MP_ROUGHNESS, 0.91),
            (ue.MaterialProperty.MP_METALLIC, 0.0),
        )
    ):
        cls = (
            ue.MaterialExpressionVertexColor
            if value is None
            else ue.MaterialExpressionConstant
        )
        node = lib.create_material_expression(mat, cls, -400, i * 160)
        require(node is not None, "Failed to create material expression")
        if value is not None:
            node.set_editor_property("r", value)
        require(
            lib.connect_material_property(node, "", prop), "Material connection failed"
        )
    lib.recompile_material(mat)
    require(
        lib.get_num_material_expressions(mat) >= 3
        and mat.get_editor_property("blend_mode") == ue.BlendMode.BLEND_OPAQUE
        and mat.get_editor_property("two_sided")
        and mat.get_editor_property("used_with_instanced_static_meshes"),
        "Material settings did not survive graph update",
    )
    return mat


def create(project, source):
    """Call only in an open blank editor project. Never launch an editor."""
    import unreal as ue

    full = ue.Paths.convert_relative_path_to_full
    content = check_project(
        project,
        full(ue.Paths.get_project_file_path()),
        full(ue.Paths.project_content_dir()),
        ue.SystemLibrary.get_engine_version(),
    )
    source = check_source(source)
    assets = ue.get_editor_subsystem(ue.EditorAssetSubsystem)
    editor = ue.get_editor_subsystem(ue.StaticMeshEditorSubsystem)
    tools = ue.AssetToolsHelpers.get_asset_tools()
    ue.AssetRegistryHelpers.get_asset_registry().wait_for_completion()
    require(
        not assets.list_assets("/Game") and not assets.does_directory_exist(ROOT),
        "Project already has assets or imports",
    )
    imported = _incoming(ue, tools, source)
    _verify_mesh(imported, editor)
    # Interchange ignores AssetImportTask.destination_name. Duplicate only the
    # new mesh so the intended package and object names are both deterministic.
    target = content / "TougeBrush" / "Bamboo"
    require(
        not target.exists() and not assets.does_directory_exist(DEST),
        "Destination exists",
    )
    mesh = tools.duplicate_asset(MESH, DEST, imported)
    require(
        mesh and mesh.get_path_name() == f"{DEST}/{MESH}.{MESH}", "Mesh creation failed"
    )
    require(
        not assets.does_asset_exist(f"{DEST}/{MATERIAL}"), "Material already exists"
    )
    mat = _material(ue, tools)
    mesh.set_material(0, mat)
    if editor.get_simple_collision_count(mesh) or editor.get_convex_collision_count(
        mesh
    ):
        require(
            editor.remove_collisions(mesh), "Cannot remove generated simple collision"
        )
    _verify_mesh(mesh, editor)
    require(
        len(mesh.get_editor_property("static_materials")) == 1
        and mesh.get_material(0) == mat
        and editor.get_simple_collision_count(mesh)
        == editor.get_convex_collision_count(mesh)
        == 0,
        "Unexpected collision or material assignment",
    )
    files = [target / (name + ".uasset") for name in (MATERIAL, MESH)]
    check_source(source)
    require(
        not any(p.exists() for p in files), "Refusing to overwrite an existing package"
    )
    require(
        assets.save_loaded_assets([mat, mesh], False)
        and all(p.is_file() for p in files),
        "Saving the new packages failed. Inspect the disposable project.",
    )
    ue.log(
        f"Created {mesh.get_path_name()} with {mat.get_path_name()}. "
        f"LOD0 has {mesh.get_num_vertices(0)} vertices and 2912 triangles. "
        "Inspect vertex colours and shaders before any instance trial."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--create", action="store_true", required=True)
    parser.add_argument("project")
    parser.add_argument("source")
    args = parser.parse_args()
    create(args.project, args.source)

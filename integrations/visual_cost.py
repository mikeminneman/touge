"""Read-only cost audit of one private Touge additive build from paths.json.

This checks the pinned builder's inline, uncompressed container layout. It
measures file and block sizes. Runtime residency and visibility need a drive.
"""

import argparse
import hashlib
import json
import mmap
import struct
from pathlib import Path


def _chain(path):
    """Match the entire DropIn.cs TextureExport chain, including mip indices."""
    raw = path.read_bytes()
    if len(raw) < 128 or raw[:4] != b"DDS " or raw[84:88] != b"DXT1":
        raise ValueError(f"Expected legacy BC1 DDS for {path.name}")
    height, width = struct.unpack_from("<II", raw, 12)
    levels = struct.unpack_from("<I", raw, 28)[0]
    if (
        height != width
        or not 1 <= width <= 2048
        or width & (width - 1)
        or levels != width.bit_length()
    ):
        raise ValueError(f"Expected square full mip chain up to 2048 for {path.name}")

    # UE platform header, inline BC1 blocks and each mip's width, height, depth.
    chain = bytearray(
        struct.pack("<4I8s2I", width, height, 1, 8, b"PF_DXT1", 0, levels)
    )
    pos = 128
    for level in range(levels):
        side = width >> level
        size = max(1, side // 4) ** 2 * 8
        chain.extend(struct.pack("<I", level))
        chain.extend(raw[pos : pos + size])
        chain.extend(struct.pack("<III", side, side, 1))
        pos += size
    if len(raw) != pos:
        raise ValueError(f"Wrong DDS payload length for {path.name}")
    return bytes(chain), {
        "width": width,
        "height": height,
        "format": "BC1 / PF_DXT1",
        "mips": levels,
        "payload_bytes": pos - 128,
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def _texture(path, packed):
    chain, info = _chain(path)
    if packed.find(chain) < 0:
        raise ValueError(f"No exact packed mip chain for {path.name}")
    return {**info, "packed_match": True}


def _counts(report):
    visuals = report["cell"]["visuals"]
    objects = visuals["objects"]
    refs = objects["by_reference"]
    return {
        "merged_triangles": visuals["triangles_total"],
        "vista_triangles": visuals["vista"]["triangles"],
        "sections": len(visuals["sections"]),
        "material_slots": len(visuals["materials"]),
        "unique_materials": len(set(visuals["materials"])),
        "reference_meshes": len(refs["meshes"]),
        "reference_instances": refs["instances"],
        "reference_components": refs["components"],
        "reference_bytes": refs["bytes"],
        "decor_instances": objects["decor_instances"],
        "decor_triangles": objects["decor_triangles"],
        "visual_export_bytes": int(visuals["export_bytes"].split("->")[-1]),
        "baked_export_bytes": int(report["baked"]["uexp_bytes"].split("->")[-1]),
    }


def audit(manifest: Path) -> dict:
    """Paths may be absolute or relative to the manifest. Emit no local paths."""
    paths = json.loads(manifest.read_bytes())
    prepared = manifest.parent / paths["prepared"]
    dist = manifest.parent / paths["source"]
    stage = json.loads((prepared / "stage.json").read_bytes())
    report = json.loads((manifest.parent / paths["report"]).read_bytes())
    if report["stage"] != stage["id"]:
        raise ValueError("Prepared stage and builder report disagree")

    name = report["options"]["package_root"].split("/")[-1].lower()
    base = f"zz_touge_s_{name}_P"
    expected = {
        stem + ext
        for stem in [base, "zz_touge_registry_P"]
        for ext in [".ucas", ".utoc", ".pak"]
    }
    packages = {p.name: p.stat().st_size for p in sorted(dist.iterdir()) if p.is_file()}
    if packages.keys() != expected or not all(packages.values()):
        raise ValueError("Expected six nonempty Touge package files")
    files = {
        p.relative_to(prepared).as_posix(): p.stat().st_size
        for p in sorted(prepared.rglob("*"))
        if p.is_file()
    }
    visuals = report["cell"]["visuals"]
    from integrations import gutter_extension, minami_control

    gutter_extension.registration(prepared, visuals, paths)
    minami = minami_control.manifest(manifest.parent, paths, prepared, stage, report)
    from integrations import grove_finish

    finish, original_options, original_report = grove_finish.manifest(
        manifest, paths, prepared, report
    )
    vista = "render/touge_vista.dds"
    targets = {vista} | {
        k.removeprefix("strip:") for k in visuals["objects"] if k.startswith("strip:")
    }
    # These optional materials live outside strip objects. Island kerbs and
    # grass are ordinary strips and are already accounted for above.
    materials = visuals.get("materials")
    for role in ("apron", "grove", "gutter", "flank"):
        layer = "touge_" + role
        file = f"render/{layer}.dds"
        triangles = (
            visuals.get(layer, {}).get("triangles", 0)
            if role == "flank"
            else visuals.get(layer + "_triangles", 0)
        )
        if (
            type(triangles) is not int
            or triangles < 0
            or not isinstance(materials, list)
            or materials.count("MI_" + layer) != int(triangles > 0)
            or file in targets
            or (role == "flank" and layer in visuals and not triangles)
            or (
                not triangles
                and any(
                    k.startswith(layer + "_") and k.endswith("_sha256") for k in visuals
                )
            )
        ):
            raise ValueError(f"Invalid {role} triangle count or material declaration")
        if not triangles:
            continue
        if role != "apron":
            section = (
                "terrain:lining_" + layer if role in ("gutter", "flank") else layer
            )
            sections = visuals["sections"]
            if (
                len(sections) != len(materials)
                or sections.count(section) != 1
                or materials[sections.index(section)] != "MI_" + layer
                or (
                    role in ("gutter", "flank")
                    and "render/touge_apron.dds" not in targets
                )
            ):
                raise ValueError(f"Unregistered {role} section")
        targets.add(file)
    red = None
    if (
        "vermilion" in paths
        or "inscription" in paths
        or "south_dashes" in paths
        or any(
            k.startswith(("vermilion_", "inscription_", "south_dashes_")) for k in paths
        )
        or "touge_south_dashes" in visuals
        or "render/touge_south_dashes.json" in files
        or "touge_inscription" in visuals
        or any(k.startswith("render/touge_inscription.") for k in files)
        or "touge_vermilion" in visuals
        or "terrain:lining_touge_vermilion" in visuals.get("sections", ())
        or "MI_touge_vermilion" in (materials or ())
        or any(k.startswith("render/touge_vermilion.") for k in files)
    ):
        from integrations import vermilion_control

        red = vermilion_control.manifest(
            manifest, original_options, prepared, original_report
        )
        if red:
            if vermilion_control.TILE in targets:
                raise ValueError("Duplicate vermilion material")
            targets.add(vermilion_control.TILE)
        elif "touge_inscription" not in visuals and "touge_south_dashes" not in visuals:
            raise ValueError("Unregistered road cut")
    if (
        any(k.startswith("white_") for k in paths)
        or "touge_white" in visuals
        or "render/touge_white.json" in files
        or "render/touge_white.dds" in files
    ):
        from integrations import white_finish

        if white_finish.TILE in targets or not white_finish.manifest(
            manifest, original_options, prepared, original_report
        ):
            raise ValueError("Unregistered white material")
        targets.add(white_finish.TILE)
    if targets != {k for k in files if k.endswith(".dds")}:
        raise ValueError("Prepared DDS inventory and builder report disagree")
    with (
        (dist / (base + ".ucas")).open("rb") as f,
        mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as packed,
    ):
        digest = hashlib.sha256(packed).hexdigest()
        # The original DDS is still an input, but only its registered replacement
        # may appear in the costed texture list when this finish is selected.
        if finish:
            targets.remove(grove_finish.SOURCE)
        textures = {k: _texture(prepared / k, packed) for k in sorted(targets)}
        if finish:
            proof, texture = grove_finish.check_packed(finish, prepared, packed)
            textures[grove_finish.TILE] = texture
    if red and (
        textures[vermilion_control.TILE]["sha256"] != red["texture_sha256"]
        or textures[vermilion_control.TILE]["payload_bytes"] != 10936
    ):
        raise ValueError("Vermilion material digest or size mismatch")
    if "touge_white" in visuals and (
        textures[white_finish.TILE]["sha256"]
        != visuals["touge_white"]["texture_sha256"]
        or textures[white_finish.TILE]["payload_bytes"] != 10936
    ):
        raise ValueError("White material digest or size mismatch")
    grove = "render/touge_grove.dds"
    if finish and not (
        textures[grove_finish.TILE]["sha256"] == visuals.get("touge_grove_dds_sha256")
        and proof["source_sha256"] == stage["validation"]["grove"]["dds_sha256"]
    ):
        raise ValueError("Grove finish source or texture mismatch")
    if grove in targets and not (
        textures[grove]["sha256"]
        == visuals.get("touge_grove_dds_sha256")
        == stage["validation"].get("grove", {}).get("dds_sha256")
    ):
        raise ValueError("Grove texture digest mismatch")
    for role in ("gutter", "flank"):
        layer = "touge_" + role
        texture = f"render/{layer}.dds"
        if texture not in targets:
            continue
        path = prepared / f"render/{layer}.json"
        register = (
            visuals[layer].get("sha256")
            if role == "flank"
            else visuals.get(layer + "_sha256")
        )
        if not (
            path.is_file()
            and hashlib.sha256(path.read_bytes()).hexdigest() == register
            and json.loads(path.read_bytes()).get("texture_sha256")
            == textures[texture]["sha256"]
        ):
            raise ValueError(f"{role.capitalize()} register or texture digest mismatch")
    if not (
        stage["validation"]["horizon"]["albedo_sha256"]
        == textures[vista]["sha256"]
        == visuals["vista"]["albedo_sha256"]
        and visuals["vista"]["uv"] == "TEXCOORD_0"
        and "MI_touge_vista" in visuals["materials"]
    ):
        raise ValueError("Vista material, UV or digest mismatch")
    with (prepared / "collision.glb").open("rb") as f:
        collision = hashlib.file_digest(f, "sha256").hexdigest()
    return {
        "stage": stage["id"],
        "package_bytes": sum(packages.values()),
        "package_mib": sum(packages.values()) / (1 << 20),
        "package_files": packages,
        "stage_ucas_sha256": digest,
        "prepared_bytes": sum(files.values()),
        "prepared_files": files,
        "collision_sha256": collision,
        "textures": textures,
        "builder": _counts(report),
        **({"minami": minami} if minami else {}),
        **({"grove_finish": proof} if finish else {}),
    }


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", type=Path)
    print(json.dumps(audit(parser.parse_args().paths), indent=2, allow_nan=False))

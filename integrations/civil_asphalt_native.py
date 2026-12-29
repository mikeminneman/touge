"""Optional diffuse trial on a disposable Skyline road. No game or builder writes."""

import argparse
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from integrations.civil_asphalt import texture
from touge.acr import _require
from touge.asphalt import EDGE, ROAD, STYLE, verify_asphalt

LAYER = "touge_civil_asphalt"
SLOT = "MI_" + LAYER
TILE = LAYER + ".dds"
SHA256 = "8129a1811f6f9837758dd3360e5d4100ea93c1ed1fdc0f25aa69418146ea11bd"
HOOK = 'var mats = new List<int> { 0, terrainMat, roadMat, postsMat, Mat("materials", "gates") };'
UV_M = (2.3, 3.9)
SIDE = 2048


def write_tile(output_dir: Path):
    """Emit only the original pigment through the optional pinned BC1 encoder."""
    from acr_map_generator.export import dds

    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / TILE
    _require(not target.exists(), "Existing native asphalt candidate")
    # Render at the existing road UV0 scale. Compensate M_Simple's expected
    # 1.5 linear base-colour gain in the nonlinear branch of sRGB (RGB >= 20).
    rgb, _ = texture(UV_M, SIDE)
    native = np.rint((rgb.astype(float) + 14.025) * 1.5 ** (-1 / 2.4) - 14.025)
    with TemporaryDirectory(dir=output_dir) as temp:
        path = Path(temp) / TILE
        dds.write_bc1_dds(path, native.astype("u1"))
        payload = path.read_bytes()
        _require(
            hashlib.sha256(payload).hexdigest() == SHA256, "Unexpected asphalt BC1"
        )
        with target.open("xb") as file:
            file.write(payload)
    return target


def adapt(text):
    """Bind the verified tile after the normal surfacing and paint passes."""
    _require(
        text.count(HOOK) == 1 and LAYER not in text,
        "Missing or repeated asphalt material hook",
    )
    insert = f'''if (!ir.FromProducer || !opt.Textured || opt.Dr2 || opt.Style != "{STYLE}" ||
            opt.NativeGround is null || dr2 is null || styledRoads.Count != 0 ||
            road.Collision || road.Idx.Count == 0 || roadMat >= 0 ||
            cell.ImportName(-roadMat - 1) != "{ROAD}" ||
            cfg.Num("textured", "road_uv0_across_m") != {UV_M[0]} ||
            cfg.Num("textured", "road_uv0_along_m") != {UV_M[1]} ||
            cfg.Num("dr2_textures", "max_size") < {SIDE})
            throw new InvalidDataException("Unexpected asphalt parent or mapping");
        var asphaltFile = File.ReadAllBytes(Path.Combine(ir.Dir, "render", "{TILE}"));
        if (Convert.ToHexStringLower(System.Security.Cryptography.SHA256.HashData(asphaltFile)) != "{SHA256}")
            throw new InvalidDataException("Unverified asphalt tile");
        var asphaltDds = new Dds(asphaltFile, "{TILE}");
        var asphaltMap = dr2.Texture("{LAYER}", asphaltDds.Format, false,
            asphaltDds.Width, asphaltDds.Height, asphaltDds.Mips);
        roadMat = MatPath(dr2.Mic("{LAYER}", asphaltMap));
        r["{LAYER}"] = new JsonObject
        {{
            ["sha256"] = "{SHA256}", ["mips"] = asphaltDds.Mips.Count,
            ["parent"] = "{ROAD}", ["slot"] = 2
        }};
        '''
    return text.replace(HOOK, insert + HOOK)


def verify(control, trial):
    """Compare with the accepted parent in addition to placement and cost checks."""
    base = verify_asphalt(control)
    for report in (control, trial):
        _require(
            report.get("stage") == "skyline"
            and report["options"].get("additive") is True
            and report["options"].get("visuals_style") == STYLE
            and report["options"].get("visuals_textured") is True
            and report["checks"].get("fail") == [],
            "Expected a verified Skyline control and candidate",
        )
    original, candidate = (r["cell"]["visuals"] for r in (control, trial))
    sections = original["sections"]
    materials = list(original["materials"])
    _require(
        len(sections) == len(materials)
        and sections.count("road")
        == materials.count(ROAD)
        == materials.count(EDGE)
        == 1
        and sections.index("road") == materials.index(ROAD) == 2
        and SLOT not in materials
        and LAYER not in original,
        "Expected the original road slot",
    )
    materials[2] = SLOT
    same = (
        "sections",
        "road",
        "road_edges",
        "textured",
        "triangles_total",
        "touge_surface_sha256",
    )
    _require(
        candidate["materials"] == materials
        and control["baked"].get("dr2_cropped") == 0
        and control["baked"] == trial.get("baked")
        and all(original[k] == candidate.get(k) for k in same)
        and candidate.get(LAYER)
        == {"sha256": SHA256, "mips": 12, "parent": ROAD, "slot": 2},
        "Missing asphalt receipt or conflicting material, UV or geometry change",
    )
    return {**base, "road": SLOT, "sha256": SHA256}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    print(write_tile(parser.parse_args().out))

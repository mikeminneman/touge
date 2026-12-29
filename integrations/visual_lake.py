"""Optional water albedo for the registered Skyline lake. No IR or mesh writes."""

import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from integrations import horizon, valley_trial
from touge.acr import _require

PROFILE = "deep"
LAYER = "touge_lake_finish"
TILE = LAYER + ".dds"
SOURCE = horizon.TEXTURE
SOURCE_SHA256 = "9ff0a1fff896386799ce8895e77bb54cffee1957da220db4116df8ac5f428e25"
TEXTURE_SHA256 = "ca39d52713283e3097a805ceaad1794d1ad61ac738f37f6121f1ebd06191894b"
STRIPS_SHA256 = "fb99d41dff65e2719967d20552189ad469b4d8856caac09f1084053a86c3057b"
PLACEMENTS = "b8614b4cd9c287fab42d7a41bbc08e804e08681bd5f475aa72376a69a5e33f93"
SHORE = "af3ea2108e20c2f9d69efc380c85c2b8d31ec39ac32af68ed2849e4a1ed8fe1d"
SIZE = 43832
TRIANGLES = 1224
KEY = "strip:" + SOURCE
SECTION = "objects:" + KEY
MATERIAL = "MI_strip_touge_lake"
DELTAS = {"source": (0, 0, 0), "slate": (15, 34, 29), "deep": (22, 50, 50)}


def pixels(profile=PROFILE):
    """Use identical procedural wind streaks in each RGB comparison."""
    _require(profile in DELTAS, "Unknown water finish")
    delta = np.asarray(DELTAS[profile], dtype=np.int16)
    return np.clip(horizon.ripples().astype(np.int16) - delta, 0, 255).astype("u1")


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _file(file, digest):
    _require(
        file.is_file()
        and file.resolve() == file
        and file.stat().st_size == SIZE
        and _digest(file.read_bytes()) == digest,
        "Unexpected lake DDS",
    )


def _control(stage):
    """Bind only the original lake, allowing other disciplines separate changes."""
    _file(stage / SOURCE, SOURCE_SHA256)
    doc = json.loads((stage / "stage.json").read_bytes())
    info = doc["validation"]["horizon"]
    objects = doc["objects"]
    templates = {
        k: t
        for k, t in objects["templates"].items()
        if k.startswith("touge_lake_")
        or (t.get("acr_strip") or {}).get("texture") == SOURCE
    }
    instances = [i for i in objects["instances"] if i.get("template") in templates]
    payload = json.dumps([templates, instances], sort_keys=True, separators=(",", ":"))
    _require(
        doc["id"] == "skyline"
        and doc["sources"]["producer"] == "Touge"
        and info["water_sha256"] == SOURCE_SHA256
        and info["lake_sha256"] == SHORE
        and info["lake_level_m"] == 723
        and info["water_strips"] * 4 == TRIANGLES
        and _digest(payload.encode()) == PLACEMENTS,
        "Unregistered lake shoreline or placement",
    )


def _sidecar(prepared):
    stage = prepared.absolute()
    _require(
        stage.parent.name == "ir"
        and stage.resolve(strict=True) == stage
        and not os.path.lexists(stage / "render" / TILE),
        "Expected original lake in a private job/ir/stage",
    )
    _control(stage)
    return stage.parent.parent / "render" / TILE


def write_tile(output_dir: Path, *, prepared: Path | None = None) -> Path:
    """Write only a new job/render sidecar, using the original BC1 codec."""
    folder = output_dir.absolute()
    target = folder / TILE
    _require(
        folder.is_dir()
        and folder.resolve() == folder
        and folder.parent.parent.name != "ir"
        and not os.path.lexists(target)
        and (prepared is None or target == _sidecar(prepared)),
        "Expected a new lake sidecar outside the prepared stage",
    )
    encode = valley_trial._encoder()
    with TemporaryDirectory(dir=folder) as scratch:
        tile = Path(scratch) / TILE
        encode(tile, pixels())
        _file(tile, TEXTURE_SHA256)
        _require(tile.stat().st_nlink == 1, "Linked lake DDS")
        if prepared is not None:
            _control(prepared.absolute())
        # A concurrent writer wins without either producer overwriting the other.
        os.link(tile, target)
    return target


def adapt(text):
    """Substitute the file only, preserving the original strip key and MIC."""
    _require(_digest(text.encode()) == STRIPS_SHA256, "Unreviewed strip builder")
    load = "var file = StripFile(ir, rel);"
    end = "        }\n    }\n"
    _require(text.count(load) == text.count(end) == 1, "Missing lake strip hook")
    pick = f'''
            if (rel == "{SOURCE}")
            {{
                static string LakeHash(string path)
                {{
                    using var fileStream = File.OpenRead(path);
                    if (fileStream.Length != {SIZE}) throw new InvalidDataException("Lake texture size");
                    return Convert.ToHexStringLower(System.Security.Cryptography.SHA256.HashData(fileStream));
                }}
                var replacement = Path.Combine(ir.Dir, "..", "..", "render", "{TILE}");
                if (objRep.ContainsKey("{LAYER}") || dr2 is null || s.Collision ||
                    s.Idx.Count != {3 * TRIANGLES} || LakeHash(file) != "{SOURCE_SHA256}" ||
                    LakeHash(replacement) != "{TEXTURE_SHA256}")
                    throw new InvalidDataException("Unexpected lake binding");
                file = replacement;
            }}'''
    finish = f'''            if (rel == "{SOURCE}")
            {{
                if (!textured || name != "strip_touge_lake" || key != "{KEY}")
                    throw new InvalidDataException("Untextured lake");
                objRep["{LAYER}"] = new JsonObject
                {{
                    ["profile"] = "{PROFILE}", ["source_sha256"] = "{SOURCE_SHA256}",
                    ["texture_sha256"] = "{TEXTURE_SHA256}", ["triangles"] = s.Idx.Count / 3,
                    ["collision_changed"] = false
                }};
            }}
        }}
        if (!objRep.ContainsKey("{LAYER}")) throw new InvalidDataException("Missing lake strip");
    }}
'''
    return text.replace(load, load + pick).replace(end, finish)


def verify(visual, *, prepared: Path | None = None):
    """Require the sidecar receipt as well as the unchanged strip and material."""
    objects = visual.get("objects", {})
    sections = visual.get("sections", [])
    materials = visual.get("materials", [])
    _require(
        objects.get(LAYER)
        == {
            "profile": PROFILE,
            "source_sha256": SOURCE_SHA256,
            "texture_sha256": TEXTURE_SHA256,
            "triangles": TRIANGLES,
            "collision_changed": False,
        }
        and objects[LAYER]["collision_changed"] is False
        and objects.get(KEY) == f"{TRIANGLES} triangles, {SOURCE} through a MIC"
        and len(sections) == len(materials)
        and sections.count(SECTION) == 1
        and materials.count(MATERIAL) == 1
        and materials[sections.index(SECTION)] == MATERIAL,
        "Unconfirmed lake finish",
    )
    if prepared is not None:
        tile = _sidecar(prepared)
        _file(tile, TEXTURE_SHA256)
        _require(tile.stat().st_nlink == 1, "Linked lake finish")

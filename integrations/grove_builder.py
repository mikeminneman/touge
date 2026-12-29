"""Optional distant canopy section on the disposable pinned ACR visual builder."""

import hashlib
import json
import re
import struct
from pathlib import Path

import numpy as np

from touge import project, terrain_ir
from touge.acr import _require

LAYER = "touge_grove"
# Unchanged regions in icq4ever/ACRMapGenerator a956e485. Other adapters
# may edit the earlier ground pass, gate placement and marker declarations.
HOOK = 'if (objects is not null && cfg.Num("objects", "enabled") != 0)'
LOCKS = (
    (
        "var mats = new List<int> { 0, terrainMat",
        HOOK,
        "9860047dd8738ae38fc6e87416c46b48420879b8e611801d4ab34b93099b5bfb",
    ),
    (
        "static void AddTri(ProcMesh.Section",
        "static void Quad(ProcMesh.Section",
        "7fad428c714da91057083fd0285bb5e3c849db0db956fc427bad89c214cdc24e",
    ),
)


def _geometry(path, count):
    """Check the single-primitive output of the producer's write_glb helper."""
    data = path.read_bytes()
    _require(len(data) >= 28, "Truncated grove GLB")
    magic, v, size, n, tag = struct.unpack_from("<4sIII4s", data)
    _require(
        (magic, v, size, tag) == (b"glTF", 2, len(data), b"JSON") and n + 28 <= size,
        "Invalid grove GLB",
    )
    doc = json.loads(data[20 : 20 + n])
    length, tag = struct.unpack_from("<I4s", data, 20 + n)
    raw = memoryview(data)[28 + n :]
    _require(
        tag == b"BIN\0"
        and len(raw) == length == doc["buffers"][0]["byteLength"]
        and len(doc["meshes"])
        == len(doc["nodes"])
        == len(doc["meshes"][0]["primitives"])
        == 1
        and doc["nodes"][0]["mesh"] == 0
        and set(doc["nodes"][0]) <= {"name", "mesh"},
        "Expected one untransformed grove primitive",
    )
    vertices, faces = terrain_ir._arrays(doc, raw, 0, "grove")
    attrs = doc["meshes"][0]["primitives"][0]["attributes"]
    _require(
        len(faces) == count and "TEXCOORD_0" in attrs,
        "Wrong grove triangle count or missing UVs",
    )
    acc = doc["accessors"][attrs["TEXCOORD_0"]]
    view = doc["bufferViews"][acc["bufferView"]]
    start = view.get("byteOffset", 0)
    _require(
        acc["componentType"] == 5126
        and acc["type"] == "VEC2"
        and acc.get("byteOffset", 0) == 0
        and acc["count"] == len(vertices)
        and view["buffer"] == 0
        and "byteStride" not in view
        and view["byteLength"] == 8 * len(vertices)
        and 0 <= start <= len(raw) - view["byteLength"],
        "Invalid grove UV layout",
    )
    uv = np.frombuffer(raw, "<f4", len(vertices) * 2, start)
    _require(((uv >= 0) & (uv <= 1)).all(), "Invalid grove UV range")


def _texture(path):
    with path.open("rb") as f:
        header = f.read(128)
    _require(
        len(header) == 128 and header[:4] == b"DDS " and header[84:88] == b"DXT1",
        "Expected BC1 grove DDS",
    )
    size, _, h, w, _, _, mips = struct.unpack_from("<7I", header, 4)
    _require(
        size == 124 and min(h, w) > 0 and 1 <= mips <= max(h, w).bit_length(),
        "Invalid grove DDS dimensions",
    )
    expected = sum(
        8 * ((max(1, h >> level) + 3) // 4) * ((max(1, w >> level) + 3) // 4)
        for level in range(mips)
    )
    _require(path.stat().st_size == 128 + expected, "Truncated grove DDS")


def _inputs(stage_dir):
    stage = stage_dir / "stage.json"
    doc = json.loads(stage.read_bytes())
    info = doc["validation"].get("grove")
    base = stage_dir / "render" / LAYER
    glb, dds = base.with_suffix(".glb"), base.with_suffix(".dds")
    if info is None:
        _require(not glb.exists() and not dds.exists(), "Unregistered grove assets")
        return doc["id"], None
    _require(
        isinstance(info, dict)
        and info.get("enabled", True) is True
        and info.get("collision", False) is False
        and type(info.get("triangles")) is int
        and info["triangles"] > 0
        and glb.is_file()
        and dds.is_file()
        and info.get("glb_sha256") == project.sha(glb)
        and info.get("dds_sha256") == project.sha(dds),
        "Stale or missing grove inputs",
    )
    # The shell edge is fitted to this exact vista. Do not reuse a previously
    # registered envelope after changing the terrain under it.
    if "vista_sha256" in info:
        vista = base.with_name("vista.glb")
        _require(
            vista.is_file()
            and info["vista_sha256"]
            == doc["validation"].get("horizon", {}).get("vista_sha256")
            == project.sha(vista),
            "Stale supporting vista for grove",
        )
    _geometry(glb, info["triangles"])
    _texture(dds)
    return doc["id"], {**info, "stage_sha256": project.sha(stage)}


def adapt(text, info):
    """Append after vista masking, before the object export budget is computed."""
    text = text.replace("\r\n", "\n")
    _require(
        type(info["triangles"]) is int
        and 0 < info["triangles"] <= 2**31 // 3
        and all(
            re.fullmatch("[0-9a-f]{64}", info[k])
            for k in ("glb_sha256", "dds_sha256", "stage_sha256")
        ),
        "Invalid grove registration",
    )
    _require(
        'const string layer = "touge_vista";' in text
        and 'r["touge_apron_triangles"]' in text
        and LAYER not in text,
        "Expected a single private vista and apron pass before grove",
    )
    for start, end, digest in LOCKS:
        _require(
            text.count(start) == text.count(end) == 1
            and hashlib.sha256(
                text[text.index(start) : text.index(end)].encode()
            ).hexdigest()
            == digest,
            "Unknown grove insertion point or normal accumulation",
        )
    code = f'''{{
            const string groveName = "touge_grove";
            var grovePath = Path.Combine(ir.Dir, "render", groveName + ".glb");
            var groveTexture = Path.Combine(ir.Dir, "render", groveName + ".dds");
            if (!ir.FromProducer || dr2 is null
                || ApronHash(Path.Combine(ir.Dir, "stage.json")) != "{info["stage_sha256"]}"
                || ApronHash(grovePath) != "{info["glb_sha256"]}"
                || ApronHash(groveTexture) != "{info["dds_sha256"]}")
                throw new InvalidDataException("Stale Touge grove layer");
            var groveSource = new Glb(grovePath).Primitives(withUv: true).Single();
            var groveUv = groveSource.Uv[0] ?? throw new InvalidDataException("Missing grove UVs");
            var groveIndices = groveSource.Indices;
            if (groveSource.Material != "grove" || groveIndices.Length != {3 * info["triangles"]}
                || groveUv.Length != (groveSource.Positions.Length / 3) * 2)
                throw new InvalidDataException("Wrong Touge grove geometry");
            var grove = new ProcMesh.Section();
            var groveMap = new int[groveSource.Positions.Length / 3];
            Array.Fill(groveMap, -1);
            int GroveVertex(uint v)
            {{
                if (groveMap[v] >= 0) return groveMap[v];
                var xyz = groveSource.Positions;
                var p = pl.ToPhysics(xyz[3 * v], xyz[3 * v + 1], xyz[3 * v + 2]);
                var uv = new Vector2(groveUv[2 * v], groveUv[2 * v + 1]);
                if (!(uv.X >= 0 && uv.X <= 1 && uv.Y >= 0 && uv.Y <= 1))
                    throw new InvalidDataException("Invalid grove UVs");
                groveMap[v] = grove.Pos.Count;
                grove.Pos.Add(PhysToUe(p.X, p.Y, p.Z));
                grove.Nrm.Add(Vector3.Zero);
                grove.Uv.Add(uv);
                return groveMap[v];
            }}
            for (int t = 0; t < groveIndices.Length; t += 3)
                AddTri(grove, GroveVertex(groveIndices[t]), GroveVertex(groveIndices[t+1]), GroveVertex(groveIndices[t+2]));
            for (int i = 0; i < grove.Nrm.Count; i++)
            {{
                var n = grove.Nrm[i];
                if (!(n.Z > 0) || !float.IsFinite(n.LengthSquared()))
                    throw new InvalidDataException("Invalid grove normal");
                grove.Nrm[i] = Vector3.Normalize(n);
            }}
            sections.Add(grove);
            mats.Add(MatPath(dr2.Mic(groveName, dr2.TextureFromFile(groveTexture, groveName))));
            sectionNames.Add(groveName);
            r["touge_grove_glb_sha256"] = "{info["glb_sha256"]}";
            r["touge_grove_dds_sha256"] = "{info["dds_sha256"]}";
            r["touge_grove_stage_sha256"] = "{info["stage_sha256"]}";
            r["touge_grove_triangles"] = grove.Idx.Count / 3;
        }}
        '''
    return text.replace(HOOK, code + HOOK)


def patch(path: Path, stage_dir: Path):
    _, info = _inputs(stage_dir)
    if info is None:
        return
    path = path.resolve(strict=True)
    _require(
        path.parts[-4:] == ("touge-vista-src", "tools", "acr-ref", "Visuals.cs")
        and path.stat().st_nlink == 1,
        "Expected private Touge builder source",
    )
    source = path.read_text(encoding="utf8")
    path.write_text(adapt(source, info), encoding="utf8")


def verify(stage_dir: Path, report):
    stage_id, info = _inputs(stage_dir)
    _require(stage_id == report["stage"], "Wrong stage for grove")
    visuals = report["cell"]["visuals"]
    sections = visuals["sections"]
    materials = visuals["materials"]
    if info is None:
        _require(
            LAYER not in sections
            and "MI_" + LAYER not in materials
            and not any(k.startswith(LAYER + "_") for k in visuals),
            "Unexpected grove layer",
        )
        return {"enabled": False}
    _require(
        len(sections) == len(materials)
        and sections.count(LAYER) == 1
        and materials.count("MI_" + LAYER) == 1
        and materials[sections.index(LAYER)] == "MI_" + LAYER
        and type(visuals.get(LAYER + "_triangles")) is int
        and visuals.get("triangles_total", info["triangles"]) >= info["triangles"]
        and all(
            visuals.get(LAYER + "_" + key) == info[key]
            for key in ("triangles", "stage_sha256", "glb_sha256", "dds_sha256")
        ),
        "Wrong grove section, material, triangle count or hashes",
    )
    return {"enabled": True, "triangles": info["triangles"]}

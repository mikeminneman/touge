"""Check original groundcover geometry in an isolated, package-free CPU probe.

The only managed code compiled here is the pinned model math, packed tangent
calculation and a texture metadata condition. No game, editor, package reader,
asset path, package writer or template is passed to the console process.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import struct
import subprocess
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from integrations import foliage_native_mat as mat
from touge.acr import _require

SRC = Path(__file__).resolve().parent
BASE = SRC.parent / ".work"
OUT = BASE / "skyline/lab/matfit"
SDK = BASE / "acr/dotnet/dotnet.exe"
TICKET = "4d27ae9a5d77be16b482e88c717b2b88eb320d690d6305eba2df12ab4bbef95a"
KIT = "37e2c02d470f96f7f181ab8e300f4542c3d9653eb76a8d21d953af79f8a97e37"
COOK = "bamboo_lab/BrushMeshCook.cs"
SWARD = "sward_lab/SwardLab.cs"
SOURCES = {
    COOK: "9c19fa3de04a058ea2e225e7d879f6ac196093ebe53afc95a11546eacb28b38d",
    SWARD: "5de9166b7f27b83e30a1288cc3fa15f25a49494f59062f34a65a56b7089c421d",
    "foliage_native.py": "7a1c6fdef175c588abe5af91b5295e10e2ef81514e6309767f590317220d90a2",
    "foliage_native_mat.py": "f697bd1b5d560c45a77740bbfe6fabc4528a96f10749a748dea84b4f49be87f1",
    "foliage_native_hedge.py": "9009ecb6d2301520ed2690e4126eb78155175fc57978934feb025cb80fe5595e",
}
COUNTS = {"touge_mat_skirt": 358481, "touge_mat_leaf": 305428, "touge_mat_straw": 51763}


def registered(path, pin, text=False):
    raw = path.read_bytes()
    if text:
        raw = raw.replace(b"\r\n", b"\n")
    _require(hashlib.sha256(raw).hexdigest() == pin, "Unregistered " + path.name)
    return raw.decode() if text else raw


def between(source, begin, end):
    _require(source.count(begin) == 1, "Ambiguous source block")
    start = source.index(begin)
    return source[start : source.index(end, start)]


def console():
    """Extract only arithmetic and schema checks from the registered sources."""
    code = {name: registered(SRC / name, pin, True) for name, pin in SOURCES.items()}
    mesh = code[COOK]
    parts = [
        """using System.Numerics;
using System.Text.Json;
public static class Probe {
""",
        between(mesh, "    public sealed record Input(", "    // Input is east"),
        between(
            mesh,
            "    static readonly float[] Screen",
            "    public static byte[] Build(string[]",
        ),
        """
// A local DTO for the metadata guard. No native texture parser is linked.
record Dds(int Width, int Height, List<int> Mips, bool Srgb, int Codec) {
    public enum Fmt { BC1=1, BC3=3 }
    public Fmt Format => (Fmt)Codec;
}
record Request(Dictionary<string,Dds> Maps, string[][] Shapes);
static float[] V(Vector3 q) => [q.X,q.Y,q.Z];
// Hypothesis on an isolated tangent array. No writer source is changed.
static byte[] SignedCopy(Model m, byte[] original) {
    var copy=(byte[])original.Clone();
    var parity=new int[m.P.Length];
    for(int j=0;j<m.I.Length;j+=3) {
        int a=m.I[j], b=m.I[j+1], c=m.I[j+2];
        var ab=m.U[b]-m.U[a]; var ac=m.U[c]-m.U[a];
        float det=ab.X*ac.Y-ac.X*ab.Y;
        Require(MathF.Abs(det)>1e-9f,"Zero UV area");
        int sign=-Math.Sign(det);
        for(int k=j;k<j+3;k++) {
            int i=m.I[k];
            Require(parity[i]==0 || parity[i]==sign,"UV mirror needs split vertices");
            parity[i]=sign;
            copy[8*i+7]=unchecked((byte)(sign*127));
        }
    }
    return copy;
}
static object Level(Model m) {
    int n = m.P.Length;
    using var bytes = new MemoryStream();
    using var w = new BinaryWriter(bytes);
""",
        between(mesh, "        void Packed(Vector3", "        void IndexBuffer"),
        between(
            mesh,
            "            for (int i = 0; i < n; i++) { Packed",
            "            Ints(8, n);",
        ),
        """
    byte[] basis=bytes.ToArray();
    return new { pos=m.P.Select(V), uv=m.U.Select(q=>new[]{q.X,q.Y}),
        indices=m.I, basis, alternative=SignedCopy(m,basis),
        normals=m.N.Select(V), tangents=m.T.Select(V) };
}
static object Shape(string[] inputs) {
""",
        between(
            mesh, "        Require(inputs.Length is 1 or 3", "        using var stream"
        ),
        """
    return new { levels=models.Select(Level), origin=V(global.Origin),
        extent=V(global.Extent), radius=global.Radius, screens=Screen };
}
public static void Main() {
    var request=JsonSerializer.Deserialize<Request>(Console.In.ReadToEnd())!;
    foreach (var (key,d) in request.Maps) {
""",
        between(
            code[SWARD],
            "                Require(d.Width == d.Height",
            "                var id = writer.Texture",
        ),
        """
    }
    Console.Write(JsonSerializer.Serialize(request.Shapes.Select(Shape).ToArray()));
}
}
""",
    ]
    return "".join(parts)


PROJECT = """<Project Sdk="Microsoft.NET.Sdk">
<PropertyGroup>
<TargetFramework>net10.0</TargetFramework>
<OutputType>Exe</OutputType>
<UseAppHost>false</UseAppHost>
<UseSharedCompilation>false</UseSharedCompilation>
<ImplicitUsings>enable</ImplicitUsings>
<NuGetAudit>false</NuGetAudit>
</PropertyGroup>
</Project>"""


def probe(maps, shapes):
    """Build a temporary framework-only console and pass the arrays over stdin."""
    source = console()
    OUT.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=OUT) as path:
        here = Path(path)
        (here / "MatFit.csproj").write_text(PROJECT)
        (here / "Probe.cs").write_text(source)
        (here / "NuGet.Config").write_text(
            "<configuration><packageSources><clear/></packageSources></configuration>"
        )
        env = dict(
            os.environ,
            DOTNET_ROOT=str(SDK.parent),
            DOTNET_CLI_HOME=path,
            DOTNET_CLI_TELEMETRY_OPTOUT="1",
            DOTNET_NOLOGO="1",
            DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE="1",
            DOTNET_PROCESSOR_COUNT="1",
            NUGET_PACKAGES=str(here / "cache"),
            TEMP=path,
            TMP=path,
        )

        def run(*args, data=b""):
            return subprocess.run(
                [SDK, *args],
                check=False,
                env=env,
                cwd=here,
                input=data,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=90,
            )

        build = run(
            "build",
            "MatFit.csproj",
            "-c",
            "Release",
            "--configfile",
            "NuGet.Config",
            "-m:1",
            "-p:ImportDirectoryBuildProps=false",
            "-p:ImportDirectoryBuildTargets=false",
        )
        _require(
            build.returncode == 0,
            "Console compile failed " + build.stdout.decode()[-1200:],
        )
        request = json.dumps({"Shapes": shapes, "Maps": maps}, allow_nan=False).encode()
        result = run("bin/Release/net10.0/MatFit.dll", data=request)
        _require(
            result.returncode == 0,
            "Console rejected inputs " + result.stdout.decode()[-800:],
        )
        return json.loads(result.stdout)


def texture(name, data):
    """Check the authored BC formats and decode every mip on CPU."""
    _require(
        name in ("color", "spec", "normal") and len(data) >= 148, "Unknown texture"
    )
    size, codec = 1024, 1 if name == "spec" else 3
    block = 8 if codec == 1 else 16
    gamma = name == "color"
    # Touge's legacy DXT5 convention implies sRGB for the colour atlas.
    header = struct.pack(
        "<4s7I44x2I4s20xI16x",
        b"DDS ",
        124,
        0xA1007,
        size,
        size,
        block * (size // 4) ** 2,
        0,
        11,
        32,
        4,
        b"DXT5" if gamma else b"DX10",
        0x401008,
    )
    if not gamma:
        header += struct.pack("<5I", 71 if codec == 1 else 77, 3, 0, 1, 0)
    _require(data.startswith(header), "Wrong colour, dimensions or codec")
    offset = len(header)
    lengths = []
    for i in range(11):
        side = size >> i
        count = block * ((side + 3) // 4) ** 2
        chunk = data[offset : offset + count]
        _require(len(chunk) == count, "Truncated mip")
        img = Image.frombytes(
            "RGBA",
            (side, side),
            chunk,
            "bcn",
            (codec, "DXT1" if codec == 1 else "DXT5"),
        )
        if i == 0:
            pixels = np.asarray(img)
        lengths.append(count)
        offset += count
    _require(offset == len(data), "Trailing texture bytes")
    return {
        "Width": size,
        "Height": size,
        "Mips": lengths,
        "Srgb": gamma,
        "Codec": codec,
    }, pixels


def corrected(packed, alternative, faces, du, dv):
    """Test the signed copy via geometric derivatives, independent of UV parity.

    Every pair of interpolated N,T terms contributes to cross(N,T). Positive
    margin for all nine per-face terms proves the sign on the entire face.
    """
    _require(
        np.array_equal(packed.reshape(-1, 8)[:, :7], alternative.reshape(-1, 8)[:, :7]),
        "Changed packed basis",
    )
    signs = alternative[faces, 1, 3] / 127
    _require(
        (abs(signs) == 1).all() and (np.ptp(signs, axis=1) == 0).all(),
        "Inconsistent face signs",
    )
    t, n = (alternative[faces, k, :3] / 127 for k in range(2))
    u = du / np.linalg.norm(du, axis=1, keepdims=True)
    v = dv / np.linalg.norm(dv, axis=1, keepdims=True)
    # Use the actual S8 values without renormalizing. Positive scaling of
    # either direction leaves the sign unchanged.
    cross = np.cross(n[:, :, None, :], t[:, None, :, :])
    v_margin = (cross * v[:, None, None, :]).sum(axis=-1) * signs[:, :, None]
    # cross(N,T) dot cross(N,dU) equals |N|² times the projected T dot dU.
    # Its 27 trilinear coefficients also bound a reorthogonalized U axis.
    projected = np.cross(n, u[:, None, :])
    u_margin = np.einsum("fijc,fkc->fijk", cross, projected)
    _require(v_margin.min() > 0 and u_margin.min() > 0, "Unproven interior orientation")
    return {
        "sign_bytes_changed": int((packed != alternative).sum()),
        "min_v_coefficient": float(v_margin.min()),
        "min_projected_u_coefficient": float(u_margin.min()),
        "corrected_reverse_v_triangles": int((v_margin <= 0).any(axis=(1, 2)).sum()),
    }


def frame(authored, result):
    """Compare packed signed basis vectors with independent CPU derivatives."""
    for name, dtype in (("pos", "f4"), ("uv", "f4"), ("indices", "i8")):
        _require(
            np.array_equal(
                np.asarray(authored[name], dtype), np.asarray(result[name], dtype)
            ),
            "Changed mesh input",
        )
    p = np.asarray(result["pos"], "f4").astype(float)
    uv = np.asarray(result["uv"], "f4").astype(float)
    i = np.asarray(result["indices"], int).reshape(-1, 3)
    _require(
        np.isfinite(p).all()
        and ((uv >= 0) & (uv <= 1)).all()
        and i.min() >= 0
        and i.max() < len(p),
        "Invalid card",
    )
    _require(
        (np.ptp(np.floor(uv[i] * 2), axis=1) == 0).all(), "Card spans atlas quadrants"
    )
    e, f = (p[i[:, j]] - p[i[:, 0]] for j in (1, 2))
    a, b = (uv[i[:, j]] - uv[i[:, 0]] for j in (1, 2))
    det = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    _require((np.abs(det) > 1e-9).all(), "Collapsed UV")
    dn = -np.cross(e, f)
    du = (e * b[:, 1, None] - f * a[:, 1, None]) / det[:, None]
    dv = (f * a[:, 0, None] - e * b[:, 0, None]) / det[:, None]

    def collect(direction):
        total = np.zeros_like(p)
        for j in range(3):
            np.add.at(total, i[:, j], direction)
        return total

    def unit(v):
        length = np.linalg.norm(v, axis=1, keepdims=True)
        _require((length > 0).all(), "Missing basis")
        return v / length

    n = unit(collect(dn))
    u = collect(du)
    t = unit(u - n * (u * n).sum(axis=1, keepdims=True))
    packed = np.frombuffer(
        base64.b64decode(result["basis"], validate=True), "i1"
    ).reshape(len(p), 2, 4)
    _require((packed[:, :, 3] == [0, 127]).all(), "Different tangent handedness")
    unscaled = packed[:, :, :3] / 127
    observed = np.stack((result["tangents"], result["normals"]), axis=1)
    _require(
        np.allclose(observed, np.stack((t, n), axis=1), atol=2e-5)
        and np.max(abs(observed - unscaled)) <= 0.5 / 127 + 1e-6,
        "Unexpected tangent or normal",
    )
    tp, np_ = (unit(unscaled[:, j]) for j in range(2))
    signed = (np.cross(np_, tp)[i] * dv[:, None, :]).sum(axis=2)
    _require(
        np.all(np.sign(signed) == -np.sign(det[:, None])), "Inconsistent UV handedness"
    )
    dot = np.sum(np.stack((tp, np_), axis=1) * np.stack((t, n), axis=1), axis=2)
    alternative = np.frombuffer(
        base64.b64decode(result["alternative"], validate=True), "i1"
    ).reshape(packed.shape)
    return {
        "vertices": len(p),
        "triangles": len(i),
        "reverse_v_triangles": int((signed < 0).all(axis=1).sum()),
        "max_basis_error_deg": float(np.degrees(np.arccos(dot.min().clip(-1, 1)))),
        "max_abs_packed_dot": float(abs((tp * np_).sum(axis=1)).max()),
        "uv_quadrants": np.unique((np.floor(uv * 2) @ [1, 2]).astype(int)).tolist(),
        **corrected(packed, alternative, i, du, dv),
    }


def geometry():
    kit = mat.ASSETS
    manifest = json.loads(registered(kit / "hashes.json", KIT))
    _require(
        mat.KIT == KIT
        and set(manifest)
        == (
            {f"{k}/grass-{n}.json" for k in mat.VARIANTS for n in range(3)}
            | {"color.dds", "normal.dds", "spec.dds"}
        ),
        "Wrong mat inputs",
    )

    def read(key):
        path = kit / key
        _require(path.resolve() == path, "Indirect kit asset")
        return registered(path, manifest[key])

    info, maps = {}, {}
    for name in ("color", "normal", "spec"):
        info[name], maps[name] = texture(name, read(name + ".dds"))
    visible = maps["color"][:, :, 3] >= 26
    _require(visible.any() and not visible.all(), "Missing masked coverage")
    green = np.abs(maps["normal"][:, :, 1][visible].astype(float) / 127.5 - 1)
    statistics = {
        "alpha_at_least_26": float(visible.mean()),
        "visible_abs_green_p95": float(np.percentile(green, 95)),
        "visible_abs_green_max": float(green.max()),
    }
    shapes = [
        [read(f"{k}/grass-{n}.json").decode() for n in range(3)] for k in mat.VARIANTS
    ]
    managed = probe(info, shapes)
    models = {}
    bounds = mat.measurements()
    for key, raw, observed in zip(mat.VARIANTS, shapes, managed, strict=True):
        model = "touge_mat_" + key.lower()
        original = bounds[model]
        converted = {
            k + "_m": (np.asarray(observed[k])[[0, 2, 1]] / 100).tolist()
            for k in ("origin", "extent")
        }
        converted["radius_m"] = observed["radius"] / 100
        _require(
            all(
                np.allclose(v, original[k], rtol=0, atol=1e-6)
                for k, v in converted.items()
            )
            and observed["screens"] == original["screens"],
            "Changed bounds or LOD",
        )
        levels = [
            frame(json.loads(src), cooked)
            for src, cooked in zip(raw, observed["levels"], strict=True)
        ]
        _require(
            all(
                (lod["vertices"], lod["triangles"]) == (v["vertices"], v["triangles"])
                for lod, v in zip(levels, original["lods"], strict=True)
            ),
            "Changed mesh count",
        )
        models[model] = {**converted, "screens": observed["screens"], "lods": levels}
    return {"geometry": models, "textures": info, "atlas": statistics}


def culls():
    """Apply the unmodified metadata reader only to the eleven original mat entries."""
    ticket = json.loads(registered(BASE / "skyline/growth/v7/ticket.json", TICKET))
    unsupported = set(ticket) - {"layers", "diagnostic_only", "hedge_kit_sha256"}
    _require(
        unsupported == {"mat_kit_sha256"}
        and ticket["mat_kit_sha256"] == KIT
        and mat.MODELS.keys().isdisjoint(mat.hedge.Hedge.models),
        "Revisit writer capability",
    )
    layers = [v for v in ticket["layers"] if "mat" in v.get("cull_m", {})]
    _require(len(layers) == 11, "Different mat layers")
    for layer in layers:
        src = SRC.parent / layer["file"]
        _require(
            src.resolve() == src
            and src.is_relative_to(BASE / "skyline")
            and src.resolve() == Path(layer["file"]).resolve(),
            "Indirect layer",
        )
        try:
            mat.native._layers([layer], mat.hedge.Hedge.models)
        except ValueError as err:
            if str(err) != "Unexpected culling group":
                raise
        else:
            raise ValueError(
                "The current native reader accepted an unregistered mat layer"
            )
    counts = Counter()
    audit = []
    for layer, limits in zip(layers, mat.layers(layers), strict=True):
        models = Counter()
        with Path(limits["path"]).open("rb") as src:
            for line in src:
                row = json.loads(line)
                _require(
                    len(row) == 16 and row[1].startswith("touge_"), "Non-Touge row"
                )
                models[row[1]] += 1
        used = set(models) & mat.MODELS.keys()
        cm = [v * 100 for v in layer["cull_m"]["mat"]]
        _require(
            all(limits["cull_cm"][k] == cm for k in mat.MODELS)
            and limits["metres"] == layer["tile_m"],
            "Different preview cull",
        )
        if used:
            _require(used == set(models), "Mixed mat layer")
            counts.update(models)
        else:
            _require(layer["name"] in ("lip", "under"), "Unexpected unused layer")
        audit.append(
            {
                "name": layer["name"],
                "sha256": layer["sha256"],
                "models": dict(models),
                "used": bool(used),
                "preview_cm": cm,
                "native_mat_group_accepted": False,
            }
        )
    _require(counts == COUNTS, "Different mat population")
    return {
        "unsupported_keys": sorted(unsupported),
        "counts": dict(counts),
        "layers": audit,
    }


def main():
    _require(
        Path.cwd().resolve() == SRC.parent and OUT.resolve() == OUT,
        "Run at the project root",
    )
    report = {
        "schema": 1,
        "ticket": TICKET,
        "kit": KIT,
        "source_lf": SOURCES,
        "scope": "Input formats and arithmetic only",
        "material_binding": None,
        "runtime": None,
        "packaged": False,
        **geometry(),
        **culls(),
    }
    payload = json.dumps(report, sort_keys=True, indent=2, allow_nan=False).encode()
    name = hashlib.sha256(payload).hexdigest() + ".json"
    output = OUT / name
    if output.exists():
        _require(output.read_bytes() == payload, "Corrupted prior report")
    else:
        with output.open("xb") as handle:
            handle.write(payload)
    print(name)


if __name__ == "__main__":
    main()

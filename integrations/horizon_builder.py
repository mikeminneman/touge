"""Build private, pinned acr-ref with the Touge Stage IR vista material adapter.

The additive wrapper has no switch for a custom vista alongside native ground.
Reuse its existing generated-material writer and pass the producer's UVs through.
This helper reads source code only. It never reads game files or installs mods.
"""

import argparse
import hashlib
import shutil
import subprocess
from pathlib import Path

# icq4ever/ACRMapGenerator a956e4851bda3d8bf821878a00b4a785a4122e81
# Normalized LF for checkouts using core.autocrlf.
VISUALS_SHA256 = "53169c8acc97ce3bdfda088fea890ebb23b03d2c77be24c19f84a42bcef15cf8"

UV = """var uv0 = prim.Uv[0] ?? throw new InvalidDataException("Missing Touge vista coordinates");
                var texel = new Vector2(uv0[2 * v], uv0[2 * v + 1]);
                if (!(texel.X >= 0 && texel.X <= 1 && texel.Y >= 0 && texel.Y <= 1))
                    throw new InvalidDataException("Invalid Touge vista coordinates");
                vista.Uv.Add(texel);"""

MATERIAL = """if (ir.FromProducer)
            {
                const string layer = "touge_vista";
                var file = Path.Combine(ir.Dir, "render", layer + ".dds");
                if (dr2 is null || !File.Exists(file))
                    throw new InvalidDataException("Missing Touge vista writer or texture");
                vistaMat = MatPath(dr2.Mic(layer, dr2.TextureFromFile(file, layer)));
                vr["uv"] = "TEXCOORD_0";
                vr["albedo_sha256"] = Convert.ToHexStringLower(
                    System.Security.Cryptography.SHA256.HashData(File.ReadAllBytes(file)));
            }
            else """


def adapt(text):
    """Patch three unique expressions, retaining upstream's geometry and culling."""
    text = text.replace("\r\n", "\n")
    if hashlib.sha256(text.encode()).hexdigest() != VISUALS_SHA256:
        raise ValueError(
            "Unknown Visuals.cs source. Check the pinned builder revision."
        )
    scan = 'vista.glb")).Primitives().ToList()'
    old_uv = "vista.Uv.Add(new Vector2(ue[v].X / 400, ue[v].Y / 400));"
    old_mat = 'if (opt.Dr2On("vista"))'
    for old, new in [
        (scan, scan.replace("Primitives()", "Primitives(withUv: true)")),
        (old_uv, "if (!ir.FromProducer) " + old_uv + " else { " + UV + " }"),
        (old_mat, MATERIAL + old_mat),
    ]:
        if text.count(old) != 1:
            raise ValueError(f"Missing or ambiguous vista hook {old}")
        text = text.replace(old, new)
    return text


def prepare(builder, work):
    original = builder / "tools/acr-ref"
    adapted = adapt((original / "Visuals.cs").read_text(encoding="utf-8"))
    local = work / "touge-vista-src"
    project = local / "tools/acr-ref"
    local.mkdir(exist_ok=False)
    project.mkdir(parents=True)
    for name in [
        "VERSION",
        "LICENSE-MIT",
        "LICENSE-APACHE",
        "THIRD_PARTY_NOTICES.md",
        "nuget.config",
        "tools/Directory.Build.props",
    ]:
        shutil.copyfile(builder / name, local / name)
    for path in original.iterdir():
        if (
            path.is_file()
            and path.suffix in {".csproj", ".cs", ".config"}
            and path.name != "Visuals.cs"
        ):
            shutil.copyfile(path, project / path.name)
    (project / "Visuals.cs").write_text(adapted, encoding="utf-8")
    return project / "AcrRef.csproj"


def publish(builder, work):
    """Publish to this build's tool directory for -SkipToolBuild."""
    private = prepare(builder, work)
    publish_project(builder, work, private)


def publish_project(builder, work, private):
    for name, project in [
        ("acr-ref", private),
        ("acr-additive", builder / "tools/acr-additive/AcrAdditive.csproj"),
    ]:
        subprocess.run(
            [
                "dotnet",
                "publish",
                str(project),
                "-c",
                "Release",
                "-o",
                str(work / "bin" / name),
                "--nologo",
                "-v",
                "q",
            ],
            check=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("builder", type=Path)
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    publish(args.builder.resolve(strict=True), args.work.resolve(strict=True))

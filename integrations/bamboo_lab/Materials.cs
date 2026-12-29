using System;
using System.IO;
using System.Linq;
using System.Security.Cryptography;

namespace AcrRef;

/// <summary>
/// Private, opaque Minami material. Compile alongside the pinned acr-ref
/// sources. The master is referenced in place. No game textures are inputs
/// to the pigment, roughness or normal maps.
/// </summary>
public static class BambooMaterials
{
    private const string Root = "/Game/TougeBrush/Minami";
    private const string Layer = "touge_bamboo";
    private const string Digest = "F6D4E8AC3130C3380B3AA7073E61CAFC3CD69668B7002A0EE17D0AA7F6BC6984";
    public const string Material = Root + "/Mat/MI_" + Layer;
    private static readonly string[] Maps = {
        Root + "/Tex/T_" + Layer, Root + "/Tex/T_flat_orm", Root + "/Tex/T_flat_normal"
    };

    private static string Asset(string dir, string id) =>
        Path.Combine(dir, "acr", "Content", id["/Game/".Length..] + ".uasset");

    private static void Require(bool ok, string label)
    {
        if (!ok) throw new InvalidDataException($"Bamboo material check failed for {label}");
    }

    /// <param name="templateDir">Local legacy-vanilla root, above acr/Content.</param>
    /// <param name="sourceDir">The bamboo_material.py output directory.</param>
    /// <param name="outDir">Disposable output root, above acr/Content.</param>
    /// <param name="builderDir">ACRMapGenerator/builder directory.</param>
    public static void Build(string templateDir, string sourceDir, string outDir, string builderDir)
    {
        foreach (string id in Maps.Append(Material))
        {
            var file = Asset(outDir, id);
            Require(!File.Exists(file) && !File.Exists(Path.ChangeExtension(file, ".uexp")),
                    $"existing output {id}");
        }
        var dds = Path.Combine(sourceDir, Layer + ".dds");
        var bytes = File.ReadAllBytes(dds);
        Require(Convert.ToHexString(SHA256.HashData(bytes)) == Digest, "unregistered colour lookup");
        var lookup = new Dds(bytes, Layer);
        Require(lookup.Width == 256 && lookup.Height == 256 && lookup.Format == Dds.Fmt.BC1 &&
                lookup.Srgb && lookup.Mips.Count == 9, "expected 256 square sRGB BC1 and nine mips");
        var cfg = Toml.Load(Path.Combine(builderDir, "config", "visuals.toml"));
        var writer = new Dr2Materials(cfg, sourceDir, templateDir, outDir, Root);
        var tex = writer.Texture(Layer, lookup.Format, false, lookup.Width, lookup.Height, lookup.Mips);
        Require(tex == Maps[0] && writer.Mic(Layer, tex) == Material, "unexpected package names");
        CheckImports(outDir);
        CheckMap(outDir, Maps[0], "PF_DXT1", lookup.Mips.ToArray());
        byte[] orm = Enumerable.Range(0, 16).SelectMany(_ => new byte[] { 255, 217, 0, 255 }).ToArray();
        CheckMap(outDir, Maps[1], "PF_DXT1", [Dds.EncodeBc1(orm, 4, 4)]);
        CheckMap(outDir, Maps[2], "PF_BC5", [Dds.SolidBc5(128, 128)]);
    }

    private static LegacyPackage Open(string dir, string id, string kind)
    {
        var pkg = new LegacyPackage(Asset(dir, id));
        Require(pkg.PackageName == id && pkg.ExportCount == 1 && pkg.ExportClass(0) == kind &&
                pkg.ExportName(0) == Path.GetFileName(id), id);
        return pkg;
    }

    private static void CheckImports(string dir)
    {
        var mat = Open(dir, Material, "MaterialInstanceConstant");
        string[] Paths(string kind) => Enumerable.Range(0, mat.ImportCount)
            .Where(i => mat.ImportClassName(i) == kind)
            .Select(i =>
            {
                var path = mat.ImportName(-mat.ImportOuter(i) - 1);
                Require(Path.GetFileName(path) == mat.ImportName(i), path);
                return path;
            }).ToArray();
        Require(Paths("Material").SequenceEqual(["/Game/Materials/General/Masters/M_Simple"]),
                "expected opaque M_Simple");
        Require(Paths("Texture2D").Order().SequenceEqual(Maps.Order()), "texture imports");
    }

    internal static void CheckMap(string dir, string id, string format, byte[][] expected)
    {
        var texture = Open(dir, id, "Texture2D");
        var resources = texture.DataResources();
        var data = texture.GetExportData(0);
        Require(texture.Names[1] == format && BitConverter.ToInt32(resources, 4) == expected.Length, id);
        for (int i = 0; i < expected.Length; i++)
        {
            int entry = 8 + i * LegacyPackage.DataResourceSize;
            int offset = checked((int)BitConverter.ToInt64(resources, entry + 4));
            int size = checked((int)BitConverter.ToInt64(resources, entry + 20));
            Require(BitConverter.ToUInt32(resources, entry + 40) == 0x48 &&
                    offset >= 4 && size == expected[i].Length && offset <= data.Length - size &&
                    BitConverter.ToInt32(data, offset - 4) == i &&
                    data.AsSpan(offset, size).SequenceEqual(expected[i]), $"{id}, mip {i}");
        }
    }
}

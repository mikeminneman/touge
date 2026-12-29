// One original StaticMesh export in retoc's UE 5.6 unversioned legacy format.
using System.Text;
using System.Text.Json.Nodes;
using CUE4Parse.MappingsProvider;

namespace AcrRef;

internal static class StaticPackage
{
    const string Name = "SM_HakoneBamboo";
    public const string Mesh = "/Game/TougeBrush/Minami/" + Name;
    public const string Material = "/Game/TougeBrush/Minami/Mat/MI_touge_bamboo";
    const uint Tag = 0x9e2a83c1;
    const int MaterialIndex = -5;
    public static void Write(string outDir, TypeMappings schema, string json) =>
        Write(outDir, schema, [json], Mesh, Material);

    public static void Write(string outDir, TypeMappings schema, string[] inputs, string mesh, string material)
    {
        var render = BrushMeshCook.Build(inputs);
        var result = BrushMeshCook.Check(inputs, render);
        Console.WriteLine(result);
        var bounds = JsonNode.Parse(result)!;
        using var export = new MemoryStream();
        using var w = new BinaryWriter(export);
        int Find(string type, string field) => UnvSlots.Find(schema, type, field)
            ?? throw new InvalidDataException($"Missing {type}.{field}");
        Unv.WriteHeader(w, [new(Find("StaticMesh", "ExtendedBounds"), false)]);
        Unv.WriteHeader(w, [new(Find("BoxSphereBounds","Origin"), false),
                             new(Find("BoxSphereBounds","BoxExtent"), false),
                             new(Find("BoxSphereBounds","SphereRadius"), false)]);
        foreach (var field in new[] { "origin", "extent" })
            foreach (var v in bounds[field]!.AsArray()) w.Write(v!.GetValue<double>());
        w.Write(bounds["radius"]!.GetValue<double>());
        w.Write(0); // No UObject GUID
        w.Write((ushort)1); // editor stripped
        w.Write(1); // cooked
        w.Write(0); w.Write(0); // no body setup or nav collision
        w.Write(System.Security.Cryptography.SHA256.HashData(render), 0, 16); // lighting GUID
        w.Write(0); // sockets
        w.Write(render);
        w.Write(0); // no SpeedTree wind
        w.Write(1); w.Write(MaterialIndex); w.Write(0L); // one slot, FName Leaves
        w.Write(1); w.Write(0); // initialized, automatic UV densities
        w.Write(1f); w.Write(0f); w.Write(0f); w.Write(0f);
        w.Write(0); // no overlay
        var path = Path.Combine(outDir, "acr/Content", mesh[6..]);
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        var header = Header(checked((int)export.Length), mesh, material);
        w.Write(Tag);
        File.WriteAllBytes(path + ".uasset", header);
        File.WriteAllBytes(path + ".uexp", export.ToArray());
        var check = new LegacyPackage(path + ".uasset");
        if (check.PackageName != mesh || check.ExportClass(0) != "StaticMesh" ||
            check.ExportName(0) != Path.GetFileName(mesh) || check.GetExportData(0).Length != export.Length - 4)
            throw new InvalidDataException("Mesh shell mismatch");
    }

    static byte[] Header(int size, string Mesh, string Material)
    {
        string Name = Path.GetFileName(Mesh), instance = Path.GetFileName(Material);
        string[] Names = [
            "Leaves", Name, Mesh, "/Script/CoreUObject", "Package", "/Script/Engine",
            "Class", "StaticMesh", "Default__StaticMesh", Material, "MaterialInstanceConstant", instance
        ];
        using var ms = new MemoryStream();
        using var w = new BinaryWriter(ms);
        void I(params int[] values) { foreach (int v in values) w.Write(v); }
        void Text(string s) { w.Write(s.Length + 1); w.Write(Encoding.ASCII.GetBytes(s)); w.Write((byte)0); }
        void FName(string name)
        {
            var n = Array.IndexOf(Names, name);
            if (n < 0) throw new InvalidDataException(name);
            I(n, 0);
        }
        void Import(string pkg, string cls, int outer, string obj)
        {
            FName(pkg); FName(cls); w.Write(outer); FName(obj); w.Write(0);
        }
        int names = 56 + Mesh.Length + 1 + 184;
        int imports = names + Names.Sum(v => 9 + v.Length);
        int exports = imports + 5 * 32, depends = exports + 96, preload = depends + 8;
        int end = preload + 12;
        w.Write(Tag); I(-9, 0, 0, 0, 0); w.Write(new byte[20]); I(end, 0);
        Text(Mesh);
        w.Write(0x80002200u);
        I(Names.Length, names, 0, imports, 0, 0, 1, exports, 5, imports, 0, depends, 0, depends, 0, depends,
          0, 0, 0, 0, 1, 1, Names.Length);
        w.Write(new byte[28]); // two empty engine versions
        I(0, 0, 0, 0, depends + 4); w.Write((long)end + size);
        I(0, 0, 3, preload, 1, -1, -1, -1);
        foreach (string s in Names) { Text(s); w.Write(0); } // retoc rebuilds name hashes
        Import("/Script/CoreUObject", "Package", 0, "/Script/Engine");
        Import("/Script/CoreUObject", "Class", -1, "StaticMesh");
        Import("/Script/Engine", "StaticMesh", -1, "Default__StaticMesh");
        Import("/Script/CoreUObject", "Package", 0, Material);
        Import("/Script/Engine", "MaterialInstanceConstant", -4, instance);
        I(-2, 0, -3, 0); FName(Name); I(11, size, 0, end, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 1, 2, 0);
        I(0, 0, MaterialIndex, -2, -3); // empty depends & registry, then CBS material + SBC class/CDO
        if (ms.Length != end) throw new InvalidDataException("Package offset mismatch");
        return ms.ToArray();
    }
}

// The only inputs from ACR are the locally installed material contract and
// texture package metadata. All new geometry, artwork and mip data come from Touge.
using System.Text.Json.Nodes;
using CUE4Parse.FileProvider;
using CUE4Parse.UE4.Assets.Exports.Material;
using CUE4Parse.UE4.Assets.Exports.Texture;
using static AcrRef.BambooLab;

namespace AcrRef;

internal static class GrassLab
{
    const string Root = "/Game/TougeBrush/Minami";
    public const string Mesh = Root + "/SM_Susuki";
    public const string Material = Root + "/Mat/MI_susuki";
    const string Template = "/Game/Foliage/GroundCover/FallenLeaf/MI_FallenLeaf";
    const string Parent = "/Game/Materials/General/SharedInstances/MI_Grass";
    const string Master = "/Game/Materials/General/Masters/M_GrassNew";
    static readonly string[] Maps = ["color", "spec", "normal"];
    static string Id(string name) => Root + "/Tex/T_susuki_" + name;
    static string[] Levels(string dir) => Enumerable.Range(0, 3).Select(i =>
        File.ReadAllText(Path.Combine(dir, $"grass-{i}.json"))).ToArray();

    public static void Run(DefaultFileProvider provider, string[] a)
    {
        var schema = provider.MappingsForGame!;
        if (a[0] == "pack")
        {
            // assets, output, builder, local templates
            var source = a[1]; var target = a[2];
            Require(!Directory.Exists(target), "Choose a fresh grass package directory");
            var config = Toml.Load(Path.Combine(a[3], "config/visuals.toml"));
            void Bind(string key, string value) => config.Set("dr2_textures", "relief_mic_" + key, value);
            Bind("template", Template);
            Bind("base_texture", "T_FallenLeaf_A");
            Bind("orm_texture", "T_FallenLeaf_S");
            Bind("normal_texture", "T_FallenLeaf_N");
            var writer = new Dr2Materials(config, source, a[4], target, Root);
            foreach (var key in Maps)
            {
                var d = new Dds(Path.Combine(source, key + ".dds"));
                Require(d.Width == d.Height && d.Width >= 64 && d.Width <= 2048 &&
                    int.IsPow2(d.Width) && d.Mips.Count == 1 + int.Log2(d.Width) &&
                    d.Srgb == (key == "color") && d.Format == (key == "spec" ? Dds.Fmt.BC1 : Dds.Fmt.BC3),
                    $"Invalid mip chain or colour space for {key}");
                var id = writer.Texture("susuki_" + key, d.Format, !d.Srgb, d.Width, d.Height, d.Mips);
                Require(id == Id(key), "Unexpected map path");
                BambooMaterials.CheckMap(target, id, Dr2Materials.PixelFormat(d.Format), d.Mips.ToArray());
            }
            var mic = writer.Mic("susuki", Id("color"), Id("spec"), Id("normal"));
            Require(mic == Material, "Unexpected grass material");
            var pkg = new LegacyPackage(Path.Combine(target, GameMesh.PackagePath(Material)));
            var textures = Enumerable.Range(0, pkg.ImportCount).Where(i => pkg.ImportClassName(i) == "Texture2D")
                .Select(i => pkg.ImportName(-pkg.ImportOuter(i) - 1)).Order();
            Require(textures.SequenceEqual(Maps.Select(Id).Order()), "Unresolved grass imports");
            StaticPackage.Write(target, schema, Levels(source), Mesh, Material);
            return;
        }
        var instances = new GameMeshInstances(() => provider) { Cull = path => path == Mesh ? (10000, 15000) : null };
        var info = instances.Info(Mesh);
        Require(info.Slots.SequenceEqual([Material]) && info.LodCount == 3 && info.Extent.All(v => v > 0), "Unexpected grass mesh");
        var sourceLevels = Levels(a[1]);
        for (int i = 0; i < 3; i++)
        {
            var lod = GameMesh.Load(provider, Mesh, i);
            var src = System.Text.Json.JsonSerializer.Deserialize<BrushMeshCook.Input>(sourceLevels[i])!;
            Require(lod.Lod == i && lod.Sections.Single().Material == Material && lod.UvChannels == 1 &&
                lod.Pos.Length == src.pos.Length && lod.Idx.SequenceEqual(src.indices.Select(x => (uint)x)), "LOD mismatch");
            for (int j = 0; j < lod.Pos.Length; j++)
            {
                var p = src.pos[j]; var uv = src.uv[j];
                Require(lod.Pos[j] == new System.Numerics.Vector3(p[0] / 100, p[2] / 100, p[1] / 100) &&
                    lod.Uv[j] == new System.Numerics.Vector2(uv[0], uv[1]), "Vertex or UV mismatch");
            }
        }
        foreach (var key in Maps)
        {
            var t = provider.LoadPackage(GameMesh.PackagePath(Id(key))).GetExports().OfType<UTexture2D>().Single();
            var d = new Dds(Path.Combine(a[1], key + ".dds"));
            var pd = t.PlatformData!;
            Require(t.SRGB == d.Srgb && pd.Mips.Length == d.Mips.Count && pd.Mips[0].SizeX == d.Width &&
                pd.Mips[0].SizeY == d.Height && pd.PixelFormat.ToString() == Dr2Materials.PixelFormat(d.Format),
                "Mounted texture mismatch");
        }
        var mi = provider.LoadPackage(GameMesh.PackagePath(Material)).GetExports().OfType<UMaterialInstance>().Single();
        var parent = mi.Parent!.Load<UMaterialInstance>()!;
        var master = parent.Parent!.Load<UMaterial>()!;
        Require(parent.GetPathName().Split('.')[0] == Parent && master.GetPathName().Split('.')[0] == Master &&
            master.GetOrDefault<bool>("bUsedWithInstancedStaticMeshes") && master.GetOrDefault<bool>("TwoSided") &&
            Math.Abs(master.GetOrDefault<float>("OpacityMaskClipValue") - .1f) < .00001f, "Missing masked foliage parent");
        var props = JsonNode.Parse(Newtonsoft.Json.JsonConvert.SerializeObject(mi))!["Properties"]!;
        var bindings = props["TextureParameterValues"]!.AsArray().ToDictionary(
            e => e!["ParameterInfo"]!["Name"]!.ToString(), e => e!["ParameterValue"]!["ObjectPath"]!.ToString().Split('.')[0]);
        Require(bindings["ColorOpacity"] == Id("color") && bindings["NormalRoughness"] == Id("normal") &&
            bindings["SpecularMask"] == Id("spec"), "Wrong mounted texture bindings");
        Console.WriteLine("Three LODs, texture bindings and M_GrassNew parent validated");
        if (a[0] == "inspect") return;
        Require(a[0] is "write" or "verify", "Unknown operation");
        var field = JsonNode.Parse(File.ReadAllText(a[2]))!;
        var report = JsonNode.Parse(File.ReadAllText(a[3]))!;
        var pose = report["placement"]!;
        double P(string key) => pose[key]!.GetValue<double>();
        var placement = new StageBuild.Placement(P("theta_deg"), P("cx"), P("cz"), P("tx"), P("tz"), P("dy"), P("slack_m"));
        var rows = new Dictionary<string, double[]>();
        foreach (var inst in field["instances"]!.AsArray())
        {
            string id = inst!["id"]!.GetValue<string>();
            var m = GameMeshInstances.UeMatrix(ObjectColliders.Trs(inst["transform"]), v => placement.ToUe([v.X, v.Y, v.Z]));
            Require(inst["template"]!.ToString() == "touge_susuki" && m.All(double.IsFinite) &&
                GameMeshInstances.Det(m) > 0 && rows.TryAdd(id, m), "Duplicate or invalid grass transform");
            Require(instances.TryAdd(Mesh, null, "touge_susuki", id, m, out string why), why);
        }
        Require(rows.Count > 0 && rows.Count == field["count"]!.GetValue<int>() && info.Instancing[""].ok,
            "No instances or unsupported instancing");
        var cell = new LegacyPackage(a[4]);
        var history = report["cell"]!["visuals"]!["objects"]!["by_reference"]!["component_list"]!.AsArray();
        var proof = a[5];
        JsonObject result;
        if (a[0] == "write")
        {
            var name = Path.GetFileName(a[4]);
            Require(!File.Exists(a[6]) && !File.Exists(proof) && name == Path.GetFileName(a[6]), "Existing or wrong output");
            result = instances.Write(cell, schema);
        }
        else result = JsonNode.Parse(File.ReadAllText(proof))!.AsObject();
        GameMeshInstances.CheckGrass(cell, schema, history, result, rows, info);
        if (a[0] == "write")
        {
            var saved = cell.Save();
            Directory.CreateDirectory(Path.GetDirectoryName(a[6])!);
            File.WriteAllBytes(a[6], saved.uasset);
            File.WriteAllBytes(Path.ChangeExtension(a[6], ".uexp"), saved.uexp);
            File.WriteAllText(proof, result.ToJsonString());
        }
    }
}

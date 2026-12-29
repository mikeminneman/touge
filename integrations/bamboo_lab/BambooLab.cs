using System.Text.Json.Nodes;
using CUE4Parse.UE4.Assets.Exports.StaticMesh;

namespace AcrRef;

internal static class BambooLab
{
    internal static void Require(bool ok, string msg)
    {
        if (!ok) throw new InvalidDataException(msg);
    }

    static void Main(string[] args)
    {
        var opt = new Options();
        Require(Path.GetFullPath(opt.Game) == Environment.GetEnvironmentVariable("ACR_GAME_DIR"), "Set the isolated game view");
        Require(File.Exists(Path.Combine(AppContext.BaseDirectory, "oo2core_9_win64.dll")), "Missing local compressor");
        using var provider = Program.Open(opt);
        if (args[0] == "grass")
        {
            GrassLab.Run(provider, args[1..]);
            return;
        }
        var schema = provider.MappingsForGame!;
        if (args[0] == "cook")
        {
            StaticPackage.Write(args[1], schema, File.ReadAllText(args[2]));
            return;
        }
        const string mesh = StaticPackage.Mesh;
        var instances = new GameMeshInstances(() => provider);
        var info = instances.Info(mesh);
        Console.WriteLine($"{mesh} {info.Lod0Vertices} vertices, {info.Lod0Triangles} triangles, " +
            $"slots {string.Join(",", info.Slots)}, extent {string.Join(",", info.Extent)}");
        Require(info.LodCount == 1 && info.Lod0Triangles == 1800 && info.Lod0Vertices == 5400 &&
            info.Extent.All(n => n > 0) && info.Slots.Single() == StaticPackage.Material, "Mesh or slot mismatch");
        GameMesh.Load(provider, mesh, 0);
        Console.WriteLine(instances.MaterialClass(StaticPackage.Material));
        instances.Refusal(mesh, null, [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
        var supported = info.Instancing[""];
        Require(supported.ok, supported.why);
        Console.WriteLine("Instancing material verified");
    }
}

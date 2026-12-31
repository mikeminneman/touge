// Private mounted metadata only. No stock geometry, shaders or textures leave the installed view.
using System.Reflection;
using System.Text.Json;
using CUE4Parse.FileProvider;
using CUE4Parse.UE4.Assets.Exports.StaticMesh;

namespace AcrRef;

internal static partial class FoliageNative
{
    public static void Check(bool ok, string problem)
    {
        if (!ok) throw new InvalidDataException(problem);
    }

    static void Main(string[] args)
    {
        var opt = new Options();
        Check(Path.GetFullPath(opt.Game) == Environment.GetEnvironmentVariable("ACR_GAME_DIR"), "Private view required");
        Check(File.Exists(Path.Combine(AppContext.BaseDirectory, "oo2core_9_win64.dll")), "Compressor missing");
        using var provider = Program.Open(opt);
        if (args[0] == "inspect") { Inspect(provider, args[1], args[2]); return; }
        if (args[0] == "write") { Write(provider, args[1]); return; }
        if (args[0] == "check") { CheckMount(provider, args[1], args[2]); return; }
        throw new InvalidDataException("Unknown operation");
    }

    static void Inspect(DefaultFileProvider provider, string input, string output)
    {
        var dict = JsonSerializer.Deserialize<Dictionary<string,string>>(File.ReadAllBytes(input))!;
        var report = new SortedDictionary<string,object>();
        var writer = new GameMeshInstances(() => provider);
        foreach (var (key, path) in dict)
        {
            var info = writer.Info(path);
            var item = provider.LoadPackage(GameMesh.PackagePath(path)).GetExports().OfType<UStaticMesh>().Single();
            var render = item.RenderData!;
            string reason = writer.Refusal(path, null, [1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1]);
            var screen = render.GetType().GetFields(BindingFlags.NonPublic|BindingFlags.Public|BindingFlags.Instance)
                .FirstOrDefault(f => f.Name.Contains("Screen", StringComparison.OrdinalIgnoreCase))?.GetValue(render);
            var lods = render.LODs!.Select(l => new {
                vertices = l.PositionVertexBuffer?.Verts.Length ?? 0, triangles = (l.IndexBuffer?.Length ?? 0) / 3
            }).ToArray();
            double[] Stage(double[] a) => [a[0]*.01,a[2]*.01,a[1]*.01];
            report[key] = new { path, origin_m = Stage(info.Origin), extent_m = Stage(info.Extent), radius_m = info.Radius*.01,
                lods, screens = screen as float[], slots = info.Slots, instanced = info.Instancing[""].ok,
                reason = reason + info.Instancing[""].why, leaf_size = Math.Clamp(16384 / info.Lod0Vertices,1,1024) };
            Console.WriteLine($"{key}: {string.Join('/', lods.Select(l => l.triangles))}, screens={screen?.GetType()}");
        }
        using var stream = new FileStream(output, FileMode.CreateNew, FileAccess.Write);
        JsonSerializer.Serialize(stream, report);
    }
}

// Offline CUE4Parse inspector. Persist only generated component metadata,
// resolved paths and the measured local bounds. Never export referenced assets.
using System.Text.Json;
using CUE4Parse.UE4.Assets;
using CUE4Parse.UE4.Assets.Exports.Component.StaticMesh;
using CUE4Parse.UE4.Assets.Objects;
using CUE4Parse.UE4.Objects.UObject;

namespace AcrRef;

internal static class EventReadback
{
    static void Check(bool condition, string name)
    {
        if (!condition) throw new InvalidDataException("Malformed event component " + name);
    }

    static void Main(string[] args)
    {
        var option = new Options();
        Check(args.Length == 2 && Path.GetFullPath(option.Game) == Environment.GetEnvironmentVariable("ACR_GAME_DIR"), "view");
        Check(File.Exists(Path.Combine(AppContext.BaseDirectory, "oodle-data-shared.dll")), "offline reader");
        using var db = Program.Open(option);
        var package = (IoPackage)db.LoadPackage(args[0]);
        var meshes = new GameMeshInstances(() => db);
        var initial = new List<object>();
        var events = new List<object>();
        for (int index = 0; index < package.ExportMap.Length; index++)
        {
            var entry = package.ExportMap[index];
            var name = package.CreateFNameFromMappedName(entry.ObjectName).Text;
            if (!name.StartsWith(GameMeshInstances.HismPrefix) && !name.StartsWith(GameMeshInstances.SmcPrefix))
            {
                Check(index < 1874, name);
                continue;
            }
            var value = package.ExportsLazy[index].Value;
            if (value is not UStaticMeshComponent component) throw new InvalidDataException(name);
            var parent = component.GetOrDefault<FPackageIndex>("AttachParent")?.ResolvedObject;
            Check(parent?.Name.Text == "Root" && parent.Outer?.Name.Text.StartsWith("SplinesActor") == true, name);
            var mesh = component.GetOrDefault<FPackageIndex>("StaticMesh")?.ResolvedObject?.GetPathName()
                ?? throw new InvalidDataException("Missing mesh " + name);
            var size = entry.CookedSerialSize;
            var disabled = component.GetOrDefault<bool>("bDisableCollision");
            var hism = component as UHierarchicalInstancedStaticMeshComponent;
            var count = hism is null ? 1 : hism.PerInstanceSMData?.Length ?? 0;
            var nodes = hism?.ClusterTree?.Length ?? 0;
            var stride = component.GetOrDefault<int>("NumCustomDataFloats");
            Check(hism is null || (count > 0 && nodes > 0 && hism.GetOrDefault<int>("NumBuiltInstances") == count
                  && (hism.PerInstanceSMCustomData?.Length ?? 0) == count * stride), name);
            var matrices = hism is null ? [component.GetRelativeTransform()] :
                hism.PerInstanceSMData!.Select(x => x.TransformData).ToArray();
            if (index < 1874)
            {
                Check(hism is not null, name);
                initial.Add(new { name, mesh, count, nodes, size, disabled, matrices });
                continue;
            }
            var info = meshes.Info(mesh.Split('.')[0]);
            var body = component.GetOrDefault<FStructFallback>("BodyInstance");
            var over = component.GetOrDefault<FPackageIndex[]>("OverrideMaterials") ?? component.OverrideMaterials ?? [];
            var slots = over.Select(m => m is null || m.IsNull ? null :
                m.ResolvedObject?.GetPathName() ?? throw new InvalidDataException("Unresolved override " + name)).ToArray();
            var tree = hism?.ClusterTree?.Select(node => new
            {
                first = node.FirstInstance, last = node.LastInstance,
                child = node.FirstChild, through = node.LastChild,
                lo = new[] { node.BoundMin.X, node.BoundMin.Y, node.BoundMin.Z },
                hi = new[] { node.BoundMax.X, node.BoundMax.Y, node.BoundMax.Z }
            }).ToArray();
            events.Add(new
            {
                index, name, mesh, size, count, nodes, matrices, slots, stride, disabled, tree,
                type = component.ExportType, origin = info.Origin, extent = info.Extent, lods = info.LodCount,
                triangles = info.Lod0Triangles, relative = component.GetRelativeTransform(),
                profile = body?.GetOrDefault<FName>("CollisionProfileName").Text,
                collision = body?.GetOrDefault<FName>("CollisionEnabled").Text,
                custom = hism?.PerInstanceSMCustomData?.Select(BitConverter.SingleToUInt32Bits).ToArray() ?? [],
                cull = new[] { component.GetOrDefault<int>("InstanceStartCullDistance"),
                    component.GetOrDefault<int>("InstanceEndCullDistance") }
            });
        }
        Check(initial.Count == 25 && events.Count + 1874 == package.ExportMap.Length, "inventory");
        var options = new JsonSerializerOptions { IncludeFields = true };
        foreach (var (file, rows) in new[] { ("initial.json", initial), ("events-mounted.json", events) })
        {
            using var stream = new FileStream(Path.Combine(args[1], file), FileMode.CreateNew, FileAccess.Write);
            JsonSerializer.Serialize(stream, rows, options);
        }
    }
}

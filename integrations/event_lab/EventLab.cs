// Add references only. Original installed meshes and materials stay in their source packages.
using System.Text.Json.Nodes;
using CUE4Parse.MappingsProvider;
using static AcrRef.EventLab;

namespace AcrRef;

internal static class EventLab
{
    internal static void Require(bool ok, string message)
    {
        if (!ok) throw new InvalidDataException(message);
    }

    static void Main(string[] args)
    {
        var opt = new Options();
        Require(Path.GetFullPath(opt.Game) == Environment.GetEnvironmentVariable("ACR_GAME_DIR"), "Expected private mount");
        Require(File.Exists(Path.Combine(AppContext.BaseDirectory, "oo2core_9_win64.dll")), "Compressor missing");
        using var provider = Program.Open(opt);
        var instances = new GameMeshInstances(() => provider) { Cull = _ => (22000, 28000) };
        var field = JsonNode.Parse(File.ReadAllText(args[1]))!;
        var pose = JsonNode.Parse(File.ReadAllText(args[2]))!["placement"]!;
        double P(string key) => pose[key]!.GetValue<double>();
        var stage = new StageBuild.Placement(P("theta_deg"), P("cx"), P("cz"), P("tx"), P("tz"), P("dy"), P("slack_m"));
        instances.CustomData(field);
        var ids = new HashSet<string>();
        foreach (var node in field["instances"]!.AsArray())
        {
            var row = node!.AsObject();
            string id = row["id"]!.ToString();
            string template = row["template"]!.ToString();
            string path = row["mesh"]!.ToString();
            string? slots = GameMeshInstances.SlotKey(row);
            var info = instances.Info(path);
            Require(row["materials"] is not JsonArray a || a.Count == info.Slots.Length, $"Wrong slot count for {id}: need {info.Slots.Length}");
            var m = GameMeshInstances.UeMatrix(ObjectColliders.Trs(row["transform"]), v => stage.ToUe([v.X, v.Y, v.Z]));
            Require(ids.Add(id) && m.All(double.IsFinite) && GameMeshInstances.Det(m) > 0, $"Duplicate or invalid {id}");
            Require(instances.TryAdd(path, slots, template, id, m, out string why), why);
            var status = info.Instancing[slots ?? ""];
            Require(status.ok || (row["allow_static"]?.GetValue<bool>() == true && row["custom_data"] == null),
                $"{id}: unsupported material for instancing: {status.why}");
        }
        Require(ids.Count == instances.Count && instances.Count > 0, "Missing event instances");
        if (args[0] == "inspect") return;
        var cell = new LegacyPackage(args[3]);
        var schema = provider.MappingsForGame!;
        var write = args[0] == "write";
        Require(write || args[0] == "verify", "Unknown operation");
        var receipt = write ? instances.Write(cell, schema) : JsonNode.Parse(File.ReadAllText(args[4]))!.AsObject();
        instances.CheckEvent(cell, schema, receipt);
        if (!write) return;
        Require(!File.Exists(args[4]) && !File.Exists(args[5]) && !File.Exists(Path.ChangeExtension(args[5], ".uexp")), "Existing output");
        var saved = cell.Save();
        Directory.CreateDirectory(Path.GetDirectoryName(args[5])!);
        File.WriteAllBytes(args[5], saved.uasset);
        File.WriteAllBytes(Path.ChangeExtension(args[5], ".uexp"), saved.uexp);
        File.WriteAllText(args[4], receipt.ToJsonString());
    }
}

internal sealed partial class GameMeshInstances
{
    // Check the written transforms, materials and per-row bits after the legacy / Zen round trip.
    public void CheckEvent(LegacyPackage cell, TypeMappings mappings, JsonObject receipt)
    {
        var props = new Props(mappings);
        var (actor, cls) = Owner(cell);
        var owned = ReadInstanceComponents(props, cls, cell.GetExportData(actor));
        var deps = cell.ExportDeps(actor).Where(d => d.kind == "CBS").Select(d => d.index).ToHashSet();
        var children = Enumerable.Range(0, cell.ExportCount).Where(i => cell.ExportOuter(i) == actor + 1).ToDictionary(cell.ExportName);
        int root = children["Root"] + 1;
        var entries = receipt["component_list"]!.AsArray();
        var found = new HashSet<string>();
        var exports = new HashSet<int>();
        Require(cell.ExportCount == 1874 + entries.Count && owned.Count == 25 + entries.Count, "Changed event owner inventory");

        int Binding(string path, string type)
        {
            int outer = cell.FindImport("/Script/CoreUObject", "Package", 0, path);
            int index = cell.FindImport("/Script/Engine", type, outer, path[(path.LastIndexOf('/') + 1)..]);
            Require(outer < 0 && index < 0, $"Unresolved {path}");
            return index;
        }
        foreach (var entry in entries)
        {
            var name = entry!["export"]!.ToString();
            var index = children[name];
            var path = entry["mesh"]!.ToString();
            string? slots = entry["material"]?.ToString();
            var idList = entry["ids"]!.AsArray().Select(x => x!.ToString()).ToArray();
            var info = Info(path);
            bool instanced = Instanced(path, slots).ok;
            var kind = instanced ? HismClass : SmcClass;
            Require(index >= 1874 && exports.Add(index) && cell.ExportClass(index) == kind &&
                owned.Contains(index + 1) && deps.Contains(index + 1), $"Wrong event attachment {name}");
            int mesh = Binding(path, "StaticMesh");
            var over = Overrides(slots, info, p => Binding(p, MaterialClass(p)));
            var cbs = cell.ExportDeps(index).Where(d => d.kind == "CBS").Select(d => d.index).ToHashSet();
            Require(cbs.SetEquals((over ?? []).Where(i => i != 0).Append(root).Append(mesh)), $"Wrong dependencies {name}");
            var data = cell.GetExportData(index);
            var r = Parse(props, kind, data);
            Require(r.Error == null && r.Attach == root && r.Creation == 3 && r.Mesh == mesh &&
                r.Matrices.Count == idList.Length && idList.All(found.Add), r.Error ?? $"Invalid matrices {name}");
            var group = _groups[(path, slots ?? "")];
            byte[] expected;
            if (instanced)
            {
                var tree = Tree.Build(group.Select(i => i.M).ToList(), info, Math.Clamp(16384 / info.Lod0Vertices, 1, 1024));
                var rows = tree.Order.Select(i => group[i]).ToList();
                Require(idList.SequenceEqual(rows.Select(row => row.Id)), $"Mixed group {name}");
                var custom = rows.ConvertAll(row => _custom.GetValueOrDefault(row.Id));
                if ((TreeProblem(r, info) ?? CullProblem(r, path, Cull) ?? CustomProblem(r, custom)) is string problem)
                    throw new InvalidDataException($"{name}: {problem}");
                expected = props.Hism(mesh, over, root, rows.Select(i => i.M).ToList(), tree, info,
                    Seed(path + slots), Cull(path), solid: false, custom: CustomRows(custom));
            }
            else
            {
                var row = group.Single(i => i.Id == idList.Single());
                var trs = Trs(row.M)!.Value;
                Require(TrsError(row.M, trs, info) <= 0.5 && !_custom.ContainsKey(row.Id), "Unsupported static transform");
                expected = props.Smc(cell, mesh, over, root, trs);
            }
            Require(data.SequenceEqual(expected), $"Material, placement or collision drift {name}");
            Console.WriteLine($"{name}: {idList.Length} placements, {r.CustomFloats} custom fields, {r.Nodes.Count} clusters");
        }
        Require(found.Count == Count, "Event placement lost");
    }
}

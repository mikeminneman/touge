using System.Text.Json.Nodes;
using CUE4Parse.MappingsProvider;
using static AcrRef.BambooLab;

namespace AcrRef;

internal sealed partial class GameMeshInstances
{
    public void CheckSward(LegacyPackage cell, TypeMappings mappings, JsonArray history,
        JsonObject receipt, Dictionary<string, Dictionary<string, double[]>> groups)
    {
        var props = new Props(mappings);
        var (actor, cls) = Owner(cell);
        var owned = ReadInstanceComponents(props, cls, cell.GetExportData(actor));
        var deps = cell.ExportDeps(actor).Where(d => d.kind == "CBS").Select(d => d.index).ToHashSet();
        var children = Enumerable.Range(0, cell.ExportCount).Where(i => cell.ExportOuter(i) == actor + 1).ToArray();
        int root = children.Single(i => cell.ExportName(i) == "Root") + 1;
        var entries = receipt["component_list"]!.AsArray();
        var meshes = SwardLab.Variants.ToDictionary(SwardLab.Mesh, SwardLab.TemplateId);
        Require(entries.Count == meshes.Count && history.Count == 17 &&
            children.Count(i => cell.ExportClass(i) == HismClass) == 17 + meshes.Count &&
            entries.Select(e => e!["mesh"]!.ToString()).ToHashSet().SetEquals(meshes.Keys) &&
            entries.All(e => e!["material"] == null && e["class"]!.ToString() == HismClass), "Missing HISM or fallback");
        int count = 0;
        foreach (var entry in history.Concat(entries))
        {
            var id = entry!["export"]!.ToString();
            var index = children.Single(i => cell.ExportName(i) == id);
            Require(cell.ExportClass(index) == HismClass && owned.Contains(index + 1) &&
                deps.Contains(index + 1), $"Unattached HISM {id}");
            var r = Parse(props, HismClass, cell.GetExportData(index));
            Require(r.Error == null && r.Attach == root && r.Creation == 3 && r.Mesh < 0, r.Error ?? "Invalid attachment");
            string path = cell.ImportName(-cell.ImportOuter(-r.Mesh - 1) - 1);
            Require(path == entry["mesh"]!.ToString() && r.Matrices.Count == entry["instances"]!.GetValue<int>() &&
                r.Matrices.Count > 0, "Incorrect mesh or count");
            if (!meshes.ContainsKey(path)) { count += r.Matrices.Count; continue; }
            var info = Info(path);
            var ordered = groups[path];
            Require(entry["templates"]!.AsArray().Single()!.ToString() == meshes[path] &&
                entry["bytes"]!.GetValue<int>() == cell.GetExportData(index).Length, "Wrong model or byte count");
            Require(r.CullStart == 10000 && r.CullEnd == 15000, "Cull distance");
            if (TreeProblem(r, info) is string reason) throw new InvalidDataException(reason);
            var ids = entry["ids"]!.AsArray().Select(x => x!.ToString()).ToArray();
            Require(ids.Length == ordered.Count && ids.ToHashSet().SetEquals(ordered.Keys) &&
                ids.Length == r.Matrices.Count, "Unexpected rows");
            for (int i = 0; i < ids.Length; i++)
                Require(Det(r.Matrices[i]) > 0 && r.Matrices[i].SequenceEqual(ordered[ids[i]]), "Transform " + ids[i]);
            Console.WriteLine($"{path} {ids.Length} exact transforms in {r.Nodes.Count} cluster nodes at {r.CullStart}–{r.CullEnd} cm");
        }
        Require(count == 4852, "Build 43 instance count changed");
    }
}

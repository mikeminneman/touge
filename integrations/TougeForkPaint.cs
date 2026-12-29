// Touge's opt-in material transfer for the disposable private visual builder.
// All white triangles must first pass through the original road edge logic.
using System.Numerics;
using System.Text.Json.Nodes;

namespace AcrRef;

internal sealed class TougeForkPaint
{
    readonly HashSet<int> mask;
    readonly int count;
    readonly string digest;
    readonly List<Vector3> original = new();

    static void Require(bool ok, string what)
    {
        if (!ok) throw new InvalidDataException("Touge fork paint: " + what);
    }

    internal TougeForkPaint(string path, string hash)
    {
        var doc = JsonNode.Parse(File.ReadAllText(path))!;
        digest = hash;
        mask = doc["faces"]!.AsArray().Select(x => x!.GetValue<int>()).ToHashSet();
        count = doc["input_paint"]!.GetValue<int>();
        Require(mask.Count == doc["triangles"]!.GetValue<int>()
            && mask.Count > 0 && mask.Count < count && mask.All(i => i >= 0 && i < count),
            "invalid face register");
    }

    // Record each corner in the actual UE order, after placement and winding.
    internal void Observe(ProcMesh.Section paint, int face)
    {
        Require(paint.Idx.Count == (face + 1) * 3, "clipped or shared RoadLine primitive");
        if (mask.Contains(face))
            for (int i = face * 3; i < face * 3 + 3; i++)
                original.Add(paint.Pos[(int)paint.Idx[i]]);
    }

    static ProcMesh.Section Select(ProcMesh.Section source, HashSet<int> mask, bool chosen)
    {
        var result = new ProcMesh.Section();
        var keys = new Dictionary<uint, uint>();
        for (int i = 0; i < source.Idx.Count; i++)
        {
            if (mask.Contains(i / 3) != chosen) continue;
            uint v = source.Idx[i];
            if (!keys.TryGetValue(v, out uint id))
            {
                id = keys[v] = (uint)result.Pos.Count;
                result.Pos.Add(source.Pos[(int)v]);
                result.Nrm.Add(source.Nrm[(int)v]);
                result.Uv.Add(source.Uv[(int)v]);
            }
            result.Idx.Add(id);
        }
        return result;
    }

    // A single position can have several UV records. Reuse only exact matches.
    readonly record struct Key(Vector3 Point, Vector2 A, Vector2 B, Vector2 C, Vector2 D);
    static Key Vertex(ProcMesh.Section s, int i) =>
        new(s.Pos[i], s.Uv[i], s.Uv1[i], s.Uv2[i], s.Uv3[i]);

    internal JsonObject Transfer(StageBuild.Ir ir, StageBuild.Placement pl, Toml cfg,
        ProcMesh.Section road, GroundLooks.Lining lining)
    {
        var paint = lining.Section;
        Require(lining.Name == "paint" && !road.Collision && !paint.Collision
            && !ReferenceEquals(road, paint) && paint.Idx.Count == 3 * count
            && original.Count == 3 * mask.Count, "wrong paint primitive or contact mode");
        Require(new[] { road, paint }.All(s => s.Tan.Count == 0 && s.Colors.Count == 0
            && s.TanFlip.Count == 0 && s.Uv.Count == s.Pos.Count && s.Nrm.Count == s.Pos.Count)
            && paint.Uv1.Count + paint.Uv2.Count + paint.Uv3.Count == 0,
            "unexpected vertex attributes");
        var moved = Select(paint, mask, true);
        var rest = Select(paint, mask, false);
        var uv = RoadUv.Apply(ir, pl, cfg, moved);
        Require(road.Color == moved.Color && road.Uv3IsDistance == moved.Uv3IsDistance
            && new[] { road, moved }.All(s => s.Uv1.Count == s.Pos.Count
                && s.Uv2.Count == s.Pos.Count && s.Uv3.Count == s.Pos.Count),
            "incompatible tarmac style");
        int start = road.Idx.Count, before = road.Pos.Count;
        int removed = paint.Pos.Count - rest.Pos.Count;
        var positions = moved.Pos.ToHashSet();
        var known = new Dictionary<Key, uint>();
        for (int i = 0; i < road.Pos.Count; i++)
            if (positions.Contains(road.Pos[i])) known.TryAdd(Vertex(road, i), (uint)i);
        foreach (uint index in moved.Idx)
        {
            int v = (int)index;
            var key = Vertex(moved, v);
            if (!known.TryGetValue(key, out uint id))
            {
                id = known[key] = (uint)road.Pos.Count;
                road.Pos.Add(key.Point);
                road.Nrm.Add(moved.Nrm[v]);
                road.Uv.Add(key.A);
                road.Uv1.Add(key.B);
                road.Uv2.Add(key.C);
                road.Uv3.Add(key.D);
            }
            road.Idx.Add(id);
        }
        // Reconstruct the original white stream from both new index lists.
        int a = 0, b = 0;
        for (int i = 0; i < paint.Idx.Count; i++)
        {
            Vector3 p = paint.Pos[(int)paint.Idx[i]];
            if (mask.Contains(i / 3))
            {
                Require(p == original[a] && p == road.Pos[(int)road.Idx[start + a]], "moved corner");
                a++;
            }
            else Require(p == rest.Pos[(int)rest.Idx[b++]], "changed remaining paint");
        }
        Require(a == original.Count && a == road.Idx.Count - start && b == rest.Idx.Count,
            "missing or repeated corners");
        paint.Idx = rest.Idx;
        paint.Pos = rest.Pos;
        paint.Nrm = rest.Nrm;
        paint.Uv = rest.Uv;
        return new JsonObject
        {
            ["sha256"] = digest,
            ["triangles"] = a / 3,
            ["input_road"] = start / 3,
            ["output_road"] = road.Idx.Count / 3,
            ["input_paint"] = count,
            ["output_paint"] = b / 3,
            ["checked_corners"] = a + b,
            ["added_road_records"] = road.Pos.Count - before,
            ["removed_paint_records"] = removed,
            ["planar_fallbacks"] = uv["stretched_planar_triangles"]!.GetValue<int>(),
            ["collision_changed"] = false
        };
    }
}

// Touge's private, opt-in visual transfer. No physics or base-game data.
using System.Numerics;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text.Json.Nodes;

namespace AcrRef;

internal sealed class TougeFlank
{
    readonly record struct Face(Vector3 A, Vector3 B, Vector3 C);
    readonly record struct Tri(int A, int B, int C);
    readonly record struct Child(int Parent, bool Paint, Tri Corners);
    readonly record struct Attr(Vector3 Normal, Vector2 A, Vector2 B, Vector2 C, Vector2 D);
    readonly ProcMesh.Section road, white;
    internal readonly ProcMesh.Section Strip = new();
    internal readonly JsonObject Audit;
    readonly string geometry;

    static void Require(bool pass, string why)
    {
        if (!pass) throw new InvalidDataException("Touge flank: " + why);
    }

    // UV wrapping may copy a record but must preserve the full corner stream.
    string Digest()
    {
        using var hash = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        Span<Vector3> buffer = stackalloc Vector3[512];
        foreach (var section in new[] { road, Strip, white })
        {
            hash.AppendData(BitConverter.GetBytes(section.Idx.Count));
            for (int i = 0; i < section.Idx.Count; i += buffer.Length)
            {
                int n = Math.Min(buffer.Length, section.Idx.Count - i);
                for (int j = 0; j < n; j++) buffer[j] = section.Pos[(int)section.Idx[i+j]];
                hash.AppendData(MemoryMarshal.AsBytes(buffer[..n]));
            }
        }
        return Convert.ToHexStringLower(hash.GetHashAndReset());
    }

    internal void Finish()
    {
        Require(!road.Collision && !Strip.Collision && !white.Collision
            && Digest() == geometry, "ground changed after material selection");
        Audit["checked_after_wrap"] = true;
    }

    internal TougeFlank(string file, string digest, StageBuild.Placement pl,
        ProcMesh.Section tarmac, ProcMesh.Section paint, int expected)
    {
        road = tarmac;
        white = paint;
        int initial = road.Pos.Count;
        Require(road.Idx.Count == expected * 3 && !road.Collision && !white.Collision
            && road.Tan.Count + road.Colors.Count + road.TanFlip.Count == 0
            && new[] {road.Uv, road.Uv1, road.Uv2, road.Uv3}.All(l => l.Count == initial)
            && road.Nrm.Count == initial, "unexpected road records or contact mode");

        using var input = new BinaryReader(File.OpenRead(file));
        int I() => input.ReadInt32();
        Tri T() => new(I(), I(), I());
        Require(input.ReadBytes(4).AsSpan().SequenceEqual("TFL1"u8), "binary version");
        int n = I(), m = I(), p = I(), c = I(), k = I();
        Require(n > 0 && m > 0 && p > 0 && c == p + m * 2 && k > 0 && k < c
            && m <= 8000 && p <= expected && n <= 3 * p, "patch dimensions");
        input.BaseStream.Seek(4L*n, SeekOrigin.Current); // original GLB vertex IDs for the preview
        var pos = new Vector3[n + m];
        for (int i = 0; i < pos.Length; i++)
        {
            var v = pl.ToPhysics(input.ReadSingle(), input.ReadSingle(), input.ReadSingle());
            pos[i] = new Vector3((float)(v.X * 100), (float)(v.Z * 100), (float)(v.Y * 100));
        }
        Require(pos.Select(v => new Vector2(v.X, v.Y)).Distinct().Count() == pos.Length,
            "collapsed vertex in actual placement");
        var parents = new Tri[p];
        var wanted = new Dictionary<Face, int>();
        for (int i = 0; i < p; i++)
        {
            I(); // source GLB face ID is invalid after the edge pass
            var t = parents[i] = T();
            wanted.Add(new Face(pos[t.A], pos[t.B], pos[t.C]), i);
        }
        var children = new Child[c];
        for (int i = 0; i < c; i++) children[i] = new Child(I(), I() == 1, T());
        var basis = new Tri[m];
        var weight = new Vector3[m];
        for (int i = 0; i < m; i++) basis[i] = T();
        for (int i = 0; i < m; i++) weight[i] = new Vector3(input.ReadSingle(), input.ReadSingle(), input.ReadSingle());
        Require(input.BaseStream.Position == input.BaseStream.Length, "extra geometry data");

        // Bind after all upstream cuts. Any change even to the ordered corners
        // of a target parent aborts. Copy every unrelated triangle verbatim.
        var source = new Tri[p];
        var found = new bool[p];
        var keep = new List<uint>(road.Idx.Count + 6*m);
        for (int i = 0; i < road.Idx.Count; i += 3)
        {
            int a = (int)road.Idx[i], b = (int)road.Idx[i+1], d = (int)road.Idx[i+2];
            if (!wanted.TryGetValue(new Face(road.Pos[a], road.Pos[b], road.Pos[d]), out int id))
            {
                keep.Add((uint)a); keep.Add((uint)b); keep.Add((uint)d);
                continue;
            }
            Require(!found[id], "duplicate placed source face");
            found[id] = true;
            source[id] = new Tri(a,b,d);
        }
        Require(found.All(x => x), $"edge pass changed {found.Count(x => !x)} reviewed faces");

        // Reuse exact old corners. One additional tarmac record per distinct
        // (point, attributes) permits a real UV seam between adjacent parents.
        var known = new Dictionary<(int, Attr), uint>();
        var stripIds = new Dictionary<int, uint>();
        var used = new HashSet<int>();
        uint Pigment(int vertex, Vector3 normal)
        {
            if (stripIds.TryGetValue(vertex, out uint id))
            {
                Require(Strip.Nrm[(int)id] == normal, "inconsistent paint normal");
                return id;
            }
            id = stripIds[vertex] = (uint)Strip.Pos.Count;
            var here = pos[vertex];
            Strip.Pos.Add(here);
            Strip.Nrm.Add(normal);
            Strip.Uv.Add(new Vector2(here.X-pos[0].X, here.Y-pos[0].Y) / 160);
            return id;
        }
        uint Corner(int j, int vertex, bool isPaint)
        {
            var ids = parents[j];
            var record = source[j];
            int Original(int x) => x == ids.A ? record.A : x == ids.B ? record.B :
                x == ids.C ? record.C : throw new InvalidDataException("Touge flank: wrong parent");
            if (vertex < n)
            {
                int at = Original(vertex);
                return isPaint ? Pigment(vertex,road.Nrm[at]) : (uint)at;
            }
            int h = vertex - n;
            var u = basis[h];
            int a = Original(u.A), b = Original(u.B), d = Original(u.C);
            var w = weight[h];
            Vector2 Mix(List<Vector2> uv) => uv[a] * w.X + uv[b] * w.Y + uv[d] * w.Z;
            var normal = Vector3.Normalize(road.Nrm[a] * w.X + road.Nrm[b] * w.Y + road.Nrm[d] * w.Z);
            Require(normal.Z > 0, "invalid interpolated road normal");
            var here = pos[vertex];
            if (isPaint) return Pigment(vertex,normal);
            var attr = new Attr(normal, Mix(road.Uv), Mix(road.Uv1), Mix(road.Uv2), Mix(road.Uv3));
            if (known.TryGetValue((vertex,attr), out uint existing)) return existing;
            uint result = (uint)road.Pos.Count;
            known.Add((vertex,attr),result);
            used.Add(vertex);
            road.Pos.Add(here);
            road.Nrm.Add(normal);
            road.Uv.Add(attr.A); road.Uv1.Add(attr.B); road.Uv2.Add(attr.C); road.Uv3.Add(attr.D);
            return result;
        }

        float minimum = float.PositiveInfinity, up = 1;
        foreach (var child in children)
        {
            var t = child.Corners;
            var cross = Vector3.Cross(pos[t.B]-pos[t.A],pos[t.C]-pos[t.A]);
            float nz = -cross.Z / cross.Length();
            Require(-cross.Z >= 1e-6f && nz >= 0.3f, "placed winding or height lookup");
            minimum = Math.Min(minimum,-cross.Z);
            up = Math.Min(up,nz);
            var output = child.Paint ? Strip.Idx : keep;
            output.Add(Corner(child.Parent,t.A,child.Paint));
            output.Add(Corner(child.Parent,t.B,child.Paint));
            output.Add(Corner(child.Parent,t.C,child.Paint));
        }
        Require(Strip.Idx.Count == 3*k && keep.Count == 3*(expected-p+c-k)
            && used.SetEquals(stripIds.Keys.Where(i => i >= n)) && used.Count == m
            && road.Pos.Count == initial+known.Count,
            "lost face or redundant strip record");
        // Retire records that used to be asphalt and now lie wholly inside
        // the pigment. Leave unrelated road records and their order intact.
        var remove = new bool[road.Pos.Count];
        foreach (var t in source) remove[t.A] = remove[t.B] = remove[t.C] = true;
        foreach (uint id in keep) remove[id] = false;
        var map = new uint[remove.Length];
        int removed = 0;
        for (int j = 0; j < remove.Length; j++)
        {
            if (remove[j]) { removed++; continue; }
            map[j] = (uint)(j-removed);
        }
        void Compact<V>(List<V> data)
        {
            for (int j = 0; j < data.Count; j++) if (!remove[j]) data[(int)map[j]] = data[j];
            data.RemoveRange(data.Count-removed,removed);
        }
        Compact(road.Pos); Compact(road.Nrm); Compact(road.Uv);
        Compact(road.Uv1); Compact(road.Uv2); Compact(road.Uv3);
        for (int j = 0; j < keep.Count; j++) keep[j] = map[keep[j]];
        road.Idx = keep;
        geometry = Digest();
        Audit = new JsonObject
        {
            ["sha256"] = digest,
            ["input_road"] = expected,
            ["output_road"] = keep.Count / 3,
            ["matched_parents"] = p,
            ["triangles"] = k,
            ["placed_triangles"] = c,
            ["added_road_records"] = known.Count,
            ["retired_road_records"] = removed,
            ["strip_records"] = stripIds.Count,
            ["minimum_placed_area_mm2"] = (double)minimum * 50,
            ["minimum_up_component"] = (double)up,
            ["corners_sha256"] = geometry,
            ["collision_changed"] = false,
        };
    }
}

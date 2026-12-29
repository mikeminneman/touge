// Visual-only partition of the Hakone right wing. Appended to the disposable
// Visuals.cs. Input indices follow the GLB primitive, before AddTri orients it.
internal sealed class TougeWing
{
    readonly JsonArray rows;
    readonly HashSet<int> wanted = new();
    readonly Dictionary<int, (int Offset, int A, int B, int C)> found = new();
    readonly List<Vector3> paving = new(), ground = new();
    bool applied;

    static void Require(bool ok, string reason)
    {
        if (!ok) throw new InvalidDataException("Hakone wing: " + reason);
    }

    internal TougeWing(string file)
    {
        byte[] data = File.ReadAllBytes(file);
        var hash = Convert.ToHexStringLower(System.Security.Cryptography.SHA256.HashData(data));
        Require(hash == "ffbd7bf0e6ccb50a3db904acaa3eb3d0317fa29780c44a6cb4ace159eb425bf1", "wrong selection");
        rows = JsonNode.Parse(data)!["rows"]!.AsArray();
        foreach (var item in rows)
            Require(wanted.Add(item!["surface"]!.GetValue<int>()), "duplicate source");
        Require(wanted.Count == 756, "expected 756 parent faces");
    }

    internal bool Wants(int face) => wanted.Contains(face);

    internal void Observe(int face, ProcMesh.Section s, int a, int b, int c)
    {
        Require(Wants(face) && !applied && found.TryAdd(face, (s.Idx.Count, a, b, c)),
            "missing, repeated or late ground face");
    }

    // Use the placed Unreal coordinates in centimetres and round only once.
    static Vector3 Point(JsonNode w, Vector3 a, Vector3 b, Vector3 c)
    {
        double x = w[0]!.GetValue<double>(), y = w[1]!.GetValue<double>(), z = w[2]!.GetValue<double>();
        Require(Math.Abs(x+y+z-1) < 1e-7 && Math.Min(x, Math.Min(y,z)) >= -1e-8, "invalid interpolation");
        return new Vector3((float)(x*a.X + y*b.X + z*c.X), (float)(x*a.Y + y*b.Y + z*c.Y),
            (float)(x*a.Z + y*b.Z + z*c.Z));
    }

    static int Vertex(ProcMesh.Section s, Dictionary<Vector3,int> ids, Vector3 p)
    {
        if (ids.TryGetValue(p, out int i)) return i;
        i = s.Pos.Count;
        ids.Add(p, i);
        s.Pos.Add(p);
        s.Nrm.Add(Vector3.Zero);
        s.Uv.Add(new Vector2(p.X / 400f, p.Y / 400f));
        return i;
    }

    // Count the oriented boundary by cancelling opposite half edges.
    sealed class Outline
    {
        internal readonly HashSet<Vector3> Points = new();
        internal readonly HashSet<(Vector3,Vector3)> Open = new();
        readonly HashSet<(Vector3,Vector3)> seen = new();

        void Edge(Vector3 a, Vector3 b)
        {
            Require(a != b && seen.Add((a,b)), "collapsed or repeated edge");
            if (!Open.Remove((b,a))) Open.Add((a,b));
            Points.Add(a);
        }

        internal void Add(Vector3 a, Vector3 b, Vector3 c)
        {
            Edge(a,b); Edge(b,c); Edge(c,a);
        }
    }

    // Drop orphaned ground vertices before NativeGround builds adjacency.
    // Recompute the same area-weighted normals in final triangle order.
    static void Compact(ProcMesh.Section s, HashSet<int> removed)
    {
        var used = new int[s.Pos.Count];
        int at = 0;
        for (int j=0; j<s.Idx.Count; j+=3)
        {
            if (removed.Contains(j)) continue;
            for (int i=j; i<j+3; i++)
            {
                uint id = s.Idx[i];
                s.Idx[at++] = id;
                used[id] = 1;
            }
        }
        s.Idx.RemoveRange(at, s.Idx.Count-at);
        int n = 0;
        for (int i=0; i<used.Length; i++)
        {
            if (used[i] == 0) continue;
            used[i] = n;
            s.Pos[n] = s.Pos[i]; s.Uv[n] = s.Uv[i]; s.Nrm[n++] = Vector3.Zero;
        }
        s.Pos.RemoveRange(n, s.Pos.Count-n);
        s.Uv.RemoveRange(n, s.Uv.Count-n);
        s.Nrm.RemoveRange(n, s.Nrm.Count-n);
        for (int i=0; i<s.Idx.Count; i++) s.Idx[i] = (uint)used[s.Idx[i]];
        for (int i=0; i<s.Idx.Count; i+=3)
        {
            int a=(int)s.Idx[i], b=(int)s.Idx[i+1], c=(int)s.Idx[i+2];
            var up = -Vector3.Cross(s.Pos[b]-s.Pos[a],s.Pos[c]-s.Pos[a]);
            s.Nrm[a] += up; s.Nrm[b] += up; s.Nrm[c] += up;
        }
    }

    internal JsonObject Apply(ProcMesh.Section terrain, ProcMesh.Section apron)
    {
        Require(!applied && found.Count == 756 && !terrain.Collision && !apron.Collision &&
            terrain.Idx.Count == 3*848566 && apron.Idx.Count == 3*70339, "incorrect paving parent");
        applied = true;
        var old = new Outline();
        var next = new Outline();
        var removed = new HashSet<int>();
        var landIds = new Dictionary<Vector3,int>();
        var hardIds = new Dictionary<Vector3,int>();
        for (int j=0; j<apron.Pos.Count; j++) hardIds.TryAdd(apron.Pos[j],j);
        foreach (var item in found.Values)
        {
            Require(removed.Add(item.Offset), "duplicate ground offset");
            foreach (var i in new[]{item.A,item.B,item.C}) landIds.TryAdd(terrain.Pos[i],i);
        }
        double drift = 0;
        int split = 0;
        foreach (var row in rows)
        {
            var (offset, ia, ib, ic) = found[row!["surface"]!.GetValue<int>()];
            var a=terrain.Pos[ia]; var b=terrain.Pos[ib]; var c=terrain.Pos[ic];
            var n = Vector3.Cross(b-a,c-a);
            bool flip = n.Z>0;
            Require(n.Z != 0 && terrain.Idx[offset]==ia && terrain.Idx[offset+1]==(flip?ic:ib) &&
                terrain.Idx[offset+2]==(flip?ib:ic), "source order");
            old.Add(a,flip?c:b,flip?b:c);
            n = Vector3.Normalize(n);
            void Add(bool hard, Vector3 p, Vector3 q, Vector3 r)
            {
                var cross = Vector3.Cross(q-p,r-p);
                Require(Vector3.Dot(n,Vector3.Normalize(cross)) > .999f && (cross.Z>0)==flip &&
                    cross.Z!=0, "reversed or degenerate piece");
                foreach (var w in new[]{p,q,r}) drift = Math.Max(drift,Math.Abs(Vector3.Dot(n,w-a)));
                if (flip) { (q,r)=(r,q); cross = -cross; }
                next.Add(p,q,r);
                var ids = hard ? hardIds : landIds;
                var dst = hard ? apron : terrain;
                var proof = hard ? paving : ground;
                foreach (var w in new[]{p,q,r})
                {
                    int id = Vertex(dst,ids,w);
                    dst.Idx.Add((uint)id);
                    if (hard) dst.Nrm[id] -= cross;
                    proof.Add(w);
                }
            }
            if (row["pieces"] is not JsonArray pieces) { Add(true,a,b,c); continue; }
            split++;
            foreach (var piece in pieces)
            {
                var w=piece![1]!;
                Add(piece[0]!.GetValue<int>()==1,Point(w[0]!,a,b,c),Point(w[1]!,a,b,c),Point(w[2]!,a,b,c));
            }
        }
        Require(split==147 && old.Points.Count==503 && old.Points.IsSubsetOf(next.Points) &&
            next.Points.Count==653 && old.Open.Count==248 && old.Open.SetEquals(next.Open) &&
            drift < .005, "seam, missing point or plane drift");
        Compact(terrain,removed);
        Check(terrain,apron);
        return new JsonObject
        {
            ["input_ground"]=848566, ["input_apron"]=70339,
            ["output_ground"]=terrain.Idx.Count/3, ["output_apron"]=apron.Idx.Count/3,
            ["parents"]=found.Count, ["split"]=split, ["ground_children"]=ground.Count/3,
            ["apron_children"]=paving.Count/3, ["original_vertices"]=old.Points.Count,
            ["new_vertices"]=next.Points.Count-old.Points.Count, ["perimeter_edges"]=old.Open.Count,
            ["max_plane_mm"]=drift*10, ["collision_changed"]=false
        };
    }

    static bool Tail(ProcMesh.Section s, List<Vector3> expected)
    {
        int start = s.Idx.Count - expected.Count;
        for (int j=0;j<expected.Count;j++)
            if (expected[j]!=s.Pos[(int)s.Idx[start+j]]) return false;
        return true;
    }

    internal void Check(ProcMesh.Section terrain, ProcMesh.Section apron)
    {
        Require(applied && !terrain.Collision && !apron.Collision &&
            terrain.Idx.Count==3*848016 && apron.Idx.Count==3*71189 &&
            ground.Count==3*206 && paving.Count==3*850 &&
            Tail(terrain,ground) && Tail(apron,paving), "changed result");
    }

    internal void AfterWrap(ProcMesh.Section apron)
    {
        Require(applied && !apron.Collision && apron.Idx.Count==3*71189 &&
            paving.Count==3*850 && Tail(apron,paving), "moved apron during wrap");
    }
}

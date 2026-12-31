// Offline deterministic comparison of two canopy representations.
// Paired masks share one current camera and scene. Only roots changing detail
// between two observations are allowed to swap levels. All inputs are pinned
// and the helper consumes no browser resources or game libraries.
using System.Globalization;
using System.Numerics;
using System.Runtime.InteropServices;
using System.Runtime.CompilerServices;
using P = System.Numerics.Vector3;
using T = System.Numerics.Vector2;
record struct V(P p, T uv);
record struct Tri(int a, int b, int c);
record struct Root(P p, float s, float c, float h, int shape, int held);
record struct Choice(int id, int current, int prior);
record Mesh(V[] v, Tri[] f);
record Tile(P low, P high, P[] v, Tri[] f);
record struct Projection(P eye, P forward, P right, P up, float tx, float ty);
record Act(int width, int height, int col, int row, Projection cam, Projection prev, Choice[] sel);
class MotionDepth
{
    static byte[] alpha = null!;
    static Root[] roots = null!;
    static Mesh[] meshes = null!;
    static List<Tile> land = new();
    static int[] widths = { 1536, 768, 384, 192, 96, 48, 24, 12, 6, 3, 1 };
    static int[] offsets = widths.Select((w, k) => widths.Take(k).Sum(x => x * x)).ToArray();
    static T0[] Read<T0>(BinaryReader r, int n) where T0 : unmanaged { var values = new T0[n]; r.BaseStream.ReadExactly(MemoryMarshal.AsBytes(values.AsSpan())); return values; }
    static T0 Read<T0>(BinaryReader r) where T0 : unmanaged => Read<T0>(r, 1)[0];
    // Reciprocal depth with zero for sky, zero owner for terrain.
    class Depth
    {
        public float[] z = new float[982 * 552]; public int[] ids = new int[982 * 552];
        public void Clear() { Array.Clear(z); Array.Clear(ids); }
        public void Copy(Depth from) { Array.Copy(from.z, z, z.Length); Array.Copy(from.ids, ids, ids.Length); }
    }
    V[] data;
    int w, h;
    float fx, fy;
    Projection cam, prev;
    Depth ground = new(), resident = new(), current = new(), prior = new();
    public MotionDepth() { data = new V[Math.Max(land.Max(x => x.v.Length), meshes.Max(x => x.v.Length))]; }
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    V project(P p, T uv)
    {
        float z = P.Dot(p, cam.forward);
        if (z < .12f) return default;
        return new(new((w - 1) * .5f + fx * P.Dot(cam.right, p) / z, (h - 1) * .5f - fy * P.Dot(cam.up, p) / z, 1f / z), uv);
    }
    // Unlit point sampling with an estimated mip, matching the canopy study.
    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    void Draw(Tri[] faces, Depth depth, int id, int atlas)
    {
        foreach (var tri in faces)
        {
            V va = data[tri.a], vb = data[tri.b], vc = data[tri.c];
            P a = va.p, b = vb.p, c = vc.p;
            if (a.Z == 0 || b.Z == 0 || c.Z == 0) continue;
            int left = Math.Max(0, (int)MathF.Ceiling(MathF.Min(a.X, MathF.Min(b.X, c.X))));
            int right = Math.Min(w - 1, (int)MathF.Floor(MathF.Max(a.X, MathF.Max(b.X, c.X))));
            if (left > right) continue;
            int top = Math.Max(0, (int)MathF.Ceiling(MathF.Min(a.Y, MathF.Min(b.Y, c.Y))));
            int bottom = Math.Min(h - 1, (int)MathF.Floor(MathF.Max(a.Y, MathF.Max(b.Y, c.Y))));
            if (top > bottom) continue;
            P s = b - a, t = c - a;
            float det = s.X * t.Y - s.Y * t.X;
            if (MathF.Abs(det) < 1e-7f) continue;
            float si = 1 / det;
            int mw = 0, off = 0;
            var ua = va.uv; var ub = vb.uv; var uc = vc.uv;
            if (id != 0)
            {
                T f = ub - ua, g = uc - ua;
                float slope = MathF.Max((f * t.Y - g * s.Y).Length(), (g * s.X - f * t.X).Length());
                int level = Math.Clamp((int)MathF.Floor(.5f + MathF.Log2(1536 * slope * MathF.Abs(si))), 0, 10);
                mw = widths[level]; off = offsets[level] + (atlas == 1 ? alpha.Length / 2 : 0);
                ua *= a.Z; ub *= b.Z; uc *= c.Z;
            }
            for (int y = top; y <= bottom; y++)
            {
                int k = y * w + left;
                for (int x = left; x <= right; x++, k++)
                {
                    float u = ((x - a.X) * t.Y - (y - a.Y) * t.X) * si;
                    if (u < 0 || u > 1) continue;
                    float v = ((y - a.Y) * s.X - (x - a.X) * s.Y) * si;
                    if (v < 0 || u + v > 1) continue;
                    float inv = a.Z + u * s.Z + v * t.Z;
                    if (inv <= depth.z[k]) continue;
                    if (id != 0)
                    {
                        T uv = (ua * (1 - u - v) + ub * u + uc * v) * (mw / inv);
                        if (alpha[off + Math.Clamp((int)uv.Y, 0, mw - 1) * mw + Math.Clamp((int)uv.X, 0, mw - 1)] < 86) continue;
                    }
                    depth.z[k] = inv; depth.ids[k] = id;
                }
            }
        }
    }
    static bool behind(P lo, P hi, P n) => P.Dot(new(n.X >= 0 ? hi.X : lo.X, n.Y >= 0 ? hi.Y : lo.Y, n.Z >= 0 ? hi.Z : lo.Z), n) < -.01f;
    // Include all signed terrain and authored structure slots as opaque blockers.
    void Ground()
    {
        ground.Clear();
        foreach (var tile in land)
        {
            P lo = tile.low - cam.eye, hi = tile.high - cam.eye;
            if (P.Clamp(P.Zero, lo, hi).LengthSquared() > 265 * 265) continue;
            if (behind(lo, hi, cam.forward * cam.tx + cam.right) || behind(lo, hi, cam.forward * cam.tx - cam.right) ||
               behind(lo, hi, cam.forward * cam.ty + cam.up) || behind(lo, hi, cam.forward * cam.ty - cam.up)) continue;
            for (int j = 0; j < tile.v.Length; j++) data[j] = project(tile.v[j] - cam.eye, T.Zero);
            Draw(tile.f, ground, 0, 0);
        }
    }
    void Tree(int id, int lod, Depth depth, int mode)
    {
        var r = roots[id]; int option = r.held == 1 ? 0 : mode;
        var mesh = meshes[option * 18 + r.shape * 3 + lod];
        P baseP = r.p - cam.eye;
        for (int i = 0; i < mesh.v.Length; i++)
        {
            var v = mesh.v[i]; P p = v.p;
            data[i] = project(baseP + new P(r.s * p.X - r.c * p.Y, r.c * p.X + r.s * p.Y, r.h * p.Z), v.uv);
        }
        Draw(mesh.f, depth, id + 1, option);
    }
    int[] index = new int[53000];
    static float median(List<float> q) { if (q.Count == 0) return -1; q.Sort(); return q[q.Count / 2]; }
    string Compare(Act ac, int mode)
    {
        // Unaffected trees paint once. Replay only changing ones on the two copies.
        Array.Clear(index); resident.Copy(ground);
        foreach (var x in ac.sel)
        {
            if (x.prior == x.current) Tree(x.id, x.current, resident, mode);
            else index[x.id + 1] = Math.Min(x.prior, x.current) + 1;
        }
        prior.Copy(resident); current.Copy(resident);
        foreach (var x in ac.sel) if (x.prior != x.current)
        {
            Tree(x.id, x.prior, prior, mode);
            Tree(x.id, x.current, current, mode);
        }
        var stats = new int[2, 7]; int both = 0, allTrees = 0;
        var depths = new List<float>(); var speeds = new List<float>();
        var changes = new Dictionary<int, int>();
        // The temporal reporter bins 2 by 2 averaged pixels into 16 by 9 image blocks.
        int x0 = 2 * ((ac.col * (w / 2) + 15) / 16), x1 = 2 * (((ac.col + 1) * (w / 2) + 15) / 16);
        int y0 = 2 * ((ac.row * (h / 2) + 8) / 9), y1 = 2 * (((ac.row + 1) * (h / 2) + 8) / 9);
        for (int y = 0, j = 0; y < h; y++) for (int x = 0; x < w; x++, j++)
        {
            int a = prior.ids[j], b = current.ids[j];
            bool tile = x >= x0 && x < x1 && y >= y0 && y < y1;
            if (b != 0)
            {
                allTrees++;
                if (tile)
                {
                    float depth = 1 / current.z[j]; depths.Add(depth);
                    P world = (cam.eye - prev.eye) + depth * (cam.forward + cam.right * ((x - (w - 1) * .5f) / fx) + cam.up * (((h - 1) * .5f - y) / fy));
                    float z = P.Dot(world, prev.forward);
                    var old = new T((w - 1) * .5f + fx * P.Dot(world, prev.right) / z, (h - 1) * .5f - fy * P.Dot(world, prev.up) / z);
                    speeds.Add((old - new T(x, y)).Length());
                }
            }
            int prevId = index[a], nowId = index[b];
            if (prevId == 0 && nowId == 0) continue;
            if (prevId != 0 && nowId != 0 && prevId != nowId) both++;
            int g = prevId != 0 ? prevId - 1 : nowId - 1;
            if (prevId != 0) stats[g, 0]++;
            if (nowId != 0) stats[g, 1]++;
            if (a == b) continue;
            stats[g, 2]++;
            if (a == 0) stats[g, 3]++;
            if (b == 0) stats[g, 4]++;
            if (tile) stats[g, 5]++;
            if (a != 0 && b != 0) stats[g, 6]++;
            int which = prevId != 0 ? a - 1 : b - 1;
            changes[which] = changes.GetValueOrDefault(which, 0) + 1;
        }
        var peak = changes.OrderByDescending(p => p.Value).FirstOrDefault();
        return string.Join(',', stats.Cast<int>()) + $",{both},{allTrees},{depths.Count},{median(depths)},{median(speeds)},{peak.Key},{peak.Value}";
    }
    public string Render(Act ac)
    {
        cam = ac.cam; prev = ac.prev; w = ac.width; h = ac.height; fx = .5f * w / cam.tx; fy = .5f * h / cam.ty;
        Ground();
        var old = Compare(ac, 0); var trim = Compare(ac, 1); return old + "," + trim;
    }
    public static void Main()
    {
        CultureInfo.DefaultThreadCurrentCulture = CultureInfo.InvariantCulture;
        using (var r = new BinaryReader(File.OpenRead("replay.bin")))
        {
            alpha = r.ReadBytes(r.ReadInt32());
            meshes = new Mesh[r.ReadInt32()];
            for (int k = 0; k < meshes.Length; k++)
            {
                int nv = r.ReadInt32(), nf = r.ReadInt32();
                meshes[k] = new(Read<V>(r, nv), Read<Tri>(r, nf));
            }
            roots = Read<Root>(r, r.ReadInt32());
            while (true)
            {
                int n = r.ReadInt32(); if (n == 0) break;
                int t = r.ReadInt32();
                land.Add(new(Read<P>(r), Read<P>(r), Read<P>(r, n), Read<Tri>(r, t)));
            }
            if (r.BaseStream.Position != r.BaseStream.Length) throw new InvalidDataException();
        }
        var frames = new List<Act>();
        using (var r = new BinaryReader(File.OpenRead("actions.bin")))
        {
            while (r.BaseStream.Position < r.BaseStream.Length)
            {
                int n = r.ReadInt32();
                frames.Add(new(r.ReadInt32(), r.ReadInt32(), r.ReadInt32(), r.ReadInt32(), Read<Projection>(r), Read<Projection>(r), Read<Choice>(r, n)));
            }
        }
        if (frames.Count != 672 || frames.Any(p => p.width != 982 || p.height != 552)) throw new InvalidDataException("Unregistered camera");
        var stats = new string[frames.Count];
        int done = 0; var sw = System.Diagnostics.Stopwatch.StartNew();
        Parallel.ForEach(Enumerable.Range(0, frames.Count), new ParallelOptions { MaxDegreeOfParallelism = 2 }, () => new MotionDepth(), (i, _, t) =>
        {
            stats[i] = t.Render(frames[i]);
            int k = Interlocked.Increment(ref done);
            if (k % 50 == 0 || k == frames.Count) Console.WriteLine($"{k}/{frames.Count} {sw.Elapsed.TotalSeconds:F1}s");
            return t;
        }, _ => { });
        using var file = new StreamWriter(File.Open("action-coverage.csv", FileMode.CreateNew, FileAccess.Write));
        foreach (var row in stats) file.WriteLine(row);
    }
}

// Original single-section UE 5.6 desktop render data, no source asset template.
// Contract checked against CUE4Parse 1.2.2.202610, commit 1e3293d4.
using System;
using System.IO;
using System.Linq;
using System.Numerics;
using System.Text.Json;
using CUE4Parse.UE4.Assets.Exports.StaticMesh;
using CUE4Parse.UE4.Assets.Readers;
using CUE4Parse.UE4.Readers;
using CUE4Parse.UE4.Versions;

namespace AcrRef;

public static class BrushMeshCook
{
    public sealed record Input(float[][] pos, float[][] uv, int[] indices);
    static void Require(bool ok, string message)
    {
        if (!ok) throw new InvalidDataException(message);
    }

    sealed class Model
    {
        public readonly Vector3[] P, N, T;
        public readonly Vector2[] U;
        public readonly int[] I;
        public readonly Vector3 Origin, Extent;
        public readonly float Radius;
        public Model(string json, bool mapped = false)
        {
            var src = JsonSerializer.Deserialize<Input>(json)!;
            var n = src.pos.Length;
            I = src.indices;
            Require(n >= 3 && n < 65536 && src.uv.Length == n &&
                    I.Length > 0 && I.Length % 3 == 0 && I.All(i => i >= 0 && i < n), "Invalid layout");
            Require(src.pos.All(p => p.Length == 3 && p.All(float.IsFinite)) &&
                    src.uv.All(p => p.Length == 2 && p.All(c => c >= 0 && c <= 1)), "Invalid vertex");
            P = src.pos.Select(p => new Vector3(p[0], p[1], p[2])).ToArray();
            U = src.uv.Select(p => new Vector2(p[0], p[1])).ToArray();
            N = new Vector3[n]; T = new Vector3[n];
            for (int j = 0; j < I.Length; j += 3)
            {
                int a = I[j], b = I[j + 1], c = I[j + 2];
                var v = -Vector3.Cross(P[b] - P[a], P[c] - P[a]);
                Require(float.IsFinite(v.LengthSquared()) && v.LengthSquared() > 0, "Degenerate triangle");
                N[a] += v; N[b] += v; N[c] += v;
                if (mapped)
                {
                    var ab = U[b] - U[a]; var ac = U[c] - U[a];
                    var det = ab.X * ac.Y - ac.X * ab.Y;
                    Require(MathF.Abs(det) > 1e-9f, "Zero UV area on a grass card");
                    var tangent = ((P[b] - P[a]) * ac.Y - (P[c] - P[a]) * ab.Y) / det;
                    T[a] += tangent; T[b] += tangent; T[c] += tangent;
                }
            }
            for (int i = 0; i < n; i++)
            {
                Require(N[i].LengthSquared() > 0, "Unused vertex or cancelled normals");
                N[i] = Vector3.Normalize(N[i]);
                // Constant palette rows have no invertible UV derivatives.
                var axis = Math.Abs(N[i].Z) < 0.9f ? Vector3.UnitZ : Vector3.UnitX;
                T[i] = Vector3.Normalize(mapped ? T[i] - Vector3.Dot(N[i], T[i]) * N[i] : Vector3.Cross(axis, N[i]));
                Require(float.IsFinite(T[i].LengthSquared()), "Invalid tangent");
            }
            var lo = P.Aggregate(Vector3.Min);
            var hi = P.Aggregate(Vector3.Max);
            Origin = (lo + hi) / 2;
            Extent = Vector3.Max(hi - Origin, Origin - lo);
            Radius = P.Max(p => Vector3.Distance(p, Origin));
        }
    }

    // Input is east, south, up in UE cm. Indices already have UE winding.
    // Caller owns UStaticMesh before and after this FStaticMeshRenderData.
    public static byte[] Build(string json) => Build([json]);
    static readonly float[] Screen = [1f, .105f, .043f];
    // All levels share a material and the union of their local bounds.
    static (Vector3 Origin, Vector3 Extent, float Radius) Envelope(Model[] models)
    {
        var points = models.SelectMany(m => m.P);
        var lo = points.Aggregate(Vector3.Min); var hi = points.Aggregate(Vector3.Max);
        var center = (lo + hi) / 2;
        return (center, Vector3.Max(hi - center, center - lo), points.Max(p => Vector3.Distance(p, center)));
    }
    public static byte[] Build(string[] inputs)
    {
        Require(inputs.Length is 1 or 3, "Expected a single mesh or three grass levels");
        var models = inputs.Select(s => new Model(s, inputs.Length > 1)).ToArray();
        var global = Envelope(models);
        using var stream = new MemoryStream();
        using var w = new BinaryWriter(stream);
        void Ints(params int[] values) { foreach (var v in values) w.Write(v); }
        void Strip(byte classes = 0) { w.Write((byte)1); w.Write(classes); }
        void Bounds(Vector3 origin, Vector3 extent, float radius)
        {
            foreach (var v in new[] { origin, extent })
            {
                w.Write((double)v.X); w.Write((double)v.Y); w.Write((double)v.Z);
            }
            w.Write((double)radius);
        }
        void Packed(Vector3 v, sbyte sign)
        {
            w.Write((sbyte)MathF.Round(v.X * 127));
            w.Write((sbyte)MathF.Round(v.Y * 127));
            w.Write((sbyte)MathF.Round(v.Z * 127));
            w.Write(sign);
        }
        void IndexBuffer(Model m)
        {
            Ints(0, 1, m.I.Length * 2); // 16-bit indices, bulk byte array
            foreach (var i in m.I) w.Write((ushort)i);
            Ints(0); // no expansion to 32-bit
        }
        const byte flags = 1 | 4 | 8; // no adjacency, reversed buffers or RT
        Ints(models.Length);
        foreach (var m in models)
        {
            int n = m.P.Length;
            Strip(flags);
            Ints(1, 0, 0, m.I.Length / 3, 0, n - 1); // one section, material slot 0
            Ints(0, 0, 0, 0, 0); // collision, shadows, force opaque, RT, distance field
            Bounds(m.Origin, m.Extent, m.Radius);
            w.Write(0f); // max deviation
            Ints(0, 1, 0); // resident LOD, inline, no RT geometry
            Strip(flags);
            Ints(12, n, 12, n); // position metadata and bulk header
            foreach (var p in m.P) { w.Write(p.X); w.Write(p.Y); w.Write(p.Z); }
            Strip();
            Ints(1, n, 1, 0); // one full precision UV, packed tangents
            Ints(8, n);
            for (int i = 0; i < n; i++) { Packed(m.T[i], 0); Packed(m.N[i], 127); }
            Ints(8, n);
            foreach (var uv in m.U) { w.Write(uv.X); w.Write(uv.Y); }
            Strip();
            Ints(0, 0); // empty colour buffer
            IndexBuffer(m);
            IndexBuffer(m);
            Ints(0, 0, 0, 0, 0, 0); // empty section and mesh area samplers
                                    // FStaticMeshBuffersSize counts vertex/index payloads, excluding archive
                                    // headers, strip flags and sampler metadata. No reversed index buffers.
            int depthBytes = checked(m.I.Length * sizeof(ushort));
            int vertexBytes = checked(n * (12 + 8 + 8)); // position, tangent pair, UV0
            Ints(checked(vertexBytes + 2 * depthBytes), depthBytes, 0);
        }
        w.Write((byte)models.Length); // inlined LODs
        w.Write((byte)3); w.Write((byte)0); // no visual Nanite resource
        Ints(0); // no ray tracing proxy
        Strip(2); // no mesh cards
        Strip(1); // no distance fields
        Bounds(global.Origin, global.Extent, global.Radius);
        w.Write((byte)0); // render data flags
        for (int lod = 0; lod < 8; lod++) { w.Write(1); w.Write(lod < inputs.Length ? Screen[lod] : 0f); }
        Strip();
        var bytes = stream.ToArray();
        Check(inputs, bytes);
        return bytes;
    }

    public static string Check(string json, byte[] data) => Check([json], data);
    public static string Check(string[] inputs, byte[] data)
    {
        var models = inputs.Select(s => new Model(s, inputs.Length > 1)).ToArray();
        var global = Envelope(models);
        using var bytes = new FByteArchive("BrushRenderData", data, new VersionContainer(EGame.GAME_UE5_6));
        using var ar = new FAssetArchive(bytes, null);
        var render = new FStaticMeshRenderData(ar);
        Require(ar.Position == data.Length, $"Read {ar.Position} / {data.Length}");
        Require(render.LODs!.Length == inputs.Length, "LOD count");
        long end = ar.Position;
        ar.Position = sizeof(int);
        var levels = new List<int>();
        uint total = 0, depths = 0;
        for (int level = 0; level < models.Length; level++)
        {
            var m = models[level];
            var lod = render.LODs![level];
            var section = lod.Sections!.Single();
            var bounds = render.Bounds!;
            var n = m.P.Length;
            Require(!lod.SkipLod && section.MaterialIndex == 0 && !section.bEnableCollision &&
                !section.bCastShadow && !section.bVisibleInRayTracing && !section.bAffectDistanceFieldLighting &&
                section.FirstIndex == 0 && section.MinVertexIndex == 0 && section.MaxVertexIndex == n - 1 &&
                section.NumTriangles * 3 == m.I.Length && render.NaniteResources!.NumClusters == 0 &&
                render.ScreenSize.Length == 8 && render.ScreenSize[level] == Screen[level], "Wrong section or LOD");
            var p = lod.PositionVertexBuffer!.Verts;
            var vb = lod.VertexBuffer!;
            var ib = lod.IndexBuffer!;
            var db = lod.DepthOnlyIndexBuffer!;
            Require(p.Length == n && vb.NumTexCoords == 1 && vb.UV.Length == n &&
                ib.Length == m.I.Length && db.Length == ib.Length, "Wrong buffers");
            for (int i = 0; i < n; i++)
            {
                var uv = vb.UV[i].UV[0];
                var tx = vb.UV[i].Normal[0];
                var nz = vb.UV[i].Normal[2];
                Require(new Vector3(p[i].X, p[i].Y, p[i].Z) == m.P[i] &&
                    new Vector2(uv.U, uv.V) == m.U[i] &&
                    Vector3.Distance(new Vector3(tx.X, tx.Y, tx.Z), m.T[i]) < 0.025f &&
                    Vector3.Distance(new Vector3(nz.X, nz.Y, nz.Z), m.N[i]) < 0.025f && nz.W > 0,
                    $"Vertex {i} changed");
            }
            for (int i = 0; i < ib.Length; i++)
                Require(ib[i] == m.I[i] && db[i] == m.I[i], $"Index {i} changed");
            Require(new Vector3(bounds.Origin.X, bounds.Origin.Y, bounds.Origin.Z) == global.Origin &&
                    new Vector3(bounds.BoxExtent.X, bounds.BoxExtent.Y, bounds.BoxExtent.Z) == global.Extent &&
                    bounds.SphereRadius == global.Radius, "Wrong bounds");

            // The upstream LOD parser skips these three uint32 fields. Use its
            // actual end position, then recompute the sizes from the decoded arrays.
            _ = new FStaticMeshLODResources(ar);
            ar.Position -= 3 * sizeof(uint);
            var serialized = ar.Read<uint>();
            var depth = ar.Read<uint>();
            var reversed = ar.Read<uint>();
            var vertexBytes = p.Length * lod.PositionVertexBuffer.Stride +
                vb.UV.Length * (8 + vb.NumTexCoords * 2 * sizeof(float));
            Require(vb.UseFullPrecisionUVs && !vb.UseHighPrecisionTangentBasis &&
                    lod.ColorVertexBuffer!.NumVertices == 0 && lod.ReversedIndexBuffer == null &&
                    lod.ReversedDepthOnlyIndexBuffer == null &&
                    depth == db.Length * sizeof(ushort) && reversed == 0 &&
                    serialized == vertexBytes + ib.Length * sizeof(ushort) + depth,
                    "Wrong LOD buffer sizes");
            levels.Add(ib.Length / 3);
            total += serialized;
            depths += depth;
        }
        Require(!levels.Zip(levels.Skip(1)).Any(pair => pair.First <= pair.Second), "Non-decreasing grass LOD cost");
        return JsonSerializer.Serialize(new
        {
            bytes = end,
            vertices = models[0].P.Length,
            triangles = levels[0],
            lods = models.Length,
            sections = 1,
            triangles_by_lod = levels,
            serialized_buffers = total,
            depth_only_bytes = depths,
            reversed_bytes = 0,
            origin = new[] { global.Origin.X, global.Origin.Y, global.Origin.Z },
            extent = new[] { global.Extent.X, global.Extent.Y, global.Extent.Z },
            radius = global.Radius
        });
    }
}

using System.Numerics;

namespace AcrRef;

internal static partial class Visuals
{
    // Private builder extension. Distances below are placed centimetres.
    // Retain the procedural marker centre, embedment, envelope and five faces.
    static void TougeMarker(ProcMesh.Section mesh, Vector3 center,
        double acrossX, double acrossY, double width, double height)
    {
        var across = new Vector3((float)acrossX, (float)acrossY, 0);
        if (!(across.LengthSquared() > 1) || width != 15 || height != 120)
            throw new InvalidDataException("Unsupported marker envelope");
        var right = Vector3.Normalize(across);
        var front = new Vector3(-right.Y, right.X, 0);
        var x = right * 4.5f;
        var y = front * 3.5f;
        var top = center + Vector3.UnitZ * 120;
        var bottom = center - Vector3.UnitZ * 30;
        var first = mesh.Pos.Count;
        void Face(Vector3 a, Vector3 b, Vector3 c, Vector3 d, Vector3 normal,
                  float u, float v0 = .96875f, float v1 = .03125f)
        {
            int p = mesh.Pos.Count;
            Quad(mesh, a, b, c, d, normal);
            mesh.Uv[p] = new(u, v0);
            mesh.Uv[p+1] = new(u + .25f, v0);
            mesh.Uv[p+2] = new(u + .25f, v1);
            mesh.Uv[p+3] = new(u, v1);
        }
        Face(top-x+y, top+x+y, top+x-y, top-x-y, Vector3.UnitZ, .625f, .25f, .1875f);
        void Side(Vector3 a, Vector3 b, Vector3 normal, float u)
            => Face(bottom+a, bottom+b, top+b, top+a, normal, u);
        Side(-x+y, x+y, front, .125f);
        Side(x+y, x-y, right, .625f);
        Side(x-y, -x-y, -front, .625f);
        Side(-x-y, -x+y, -right, .625f);
        for (int i = first; i < mesh.Pos.Count; ++i)
        {
            var d = mesh.Pos[i] - center;
            if (!(d.X*d.X + d.Y*d.Y <= 5.8f*5.8f && d.Z >= -30.05f && d.Z <= 120.05f))
                throw new InvalidDataException("Marker outside its surveyed clearance envelope");
        }
    }

    static void TougeCheckMarkers(ProcMesh.Section placed, ProcMesh.Section expected)
    {
        int n = expected.Pos.Count;
        if (placed.Collision || placed.Pos.Count != n || placed.Uv.Count != n
            || placed.Nrm.Count != n || !placed.Idx.SequenceEqual(expected.Idx))
            throw new InvalidDataException("Incorrect marker topology");
        for (int k = 0; k < n; ++k)
        {
            if (!(Vector3.Distance(placed.Pos[k], expected.Pos[k]) < .05f
                && Vector3.Distance(placed.Nrm[k], expected.Nrm[k]) < .0001f
                && placed.Uv[k] == expected.Uv[k]))
                throw new InvalidDataException($"Incorrect marker placement or face UV at {k}");
        }
    }
}

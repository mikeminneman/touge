// Local ENU metres. Retain original projected triangles even at tile boundaries.
// Little-endian pipe: sets of triangles, then batches of XY doubles. A negative
// count requests heights only. Undefined or conflicting elevations stay NaN.
using System;
using System.IO;
using System.Collections.Generic;
using System.Runtime.InteropServices;

internal sealed class GrowthSurface
{
    readonly record struct Face(double X, double Y, double Z, double Ux, double Uy,
        double Vx, double Vy, double Sx, double Sy, int Kind);
    readonly List<Face> faces = new();
    readonly Dictionary<long, List<int>> buckets = new();
    static int Cell(double m) => checked((int)Math.Floor(m * .5));
    static long Key(int x, int y) => ((long)x << 32) | (uint)y;
    void Add(ReadOnlySpan<double> p, int kind)
    {
        double x = p[0], y = p[1], z = p[2];
        double dx = p[3]-x, dy = p[4]-y, dz = p[5]-z;
        double ex = p[6]-x, ey = p[7]-y, ez = p[8]-z;
        double det = dx*ey - dy*ex;
        if (Math.Abs(det) < 1e-12) return;
        var face = new Face(x,y,z,ey/det,-ex/det,-dy/det,dx/det,
            (ey*dz-dy*ez)/det, (dx*ez-ex*dz)/det, kind);
        int i0 = Cell(Math.Min(x,Math.Min(p[3],p[6])));
        int j0 = Cell(Math.Min(y,Math.Min(p[4],p[7])));
        int i1 = Cell(Math.Max(x,Math.Max(p[3],p[6])));
        int j1 = Cell(Math.Max(y,Math.Max(p[4],p[7])));
        if (i1-i0>512 || j1-j0>512) throw new InvalidDataException("Not a local surface");
        int index = faces.Count;
        faces.Add(face);
        for (int i=i0; i<=i1; i++)
            for (int j=j0; j<=j1; j++)
            {
                long key = Key(i,j);
                if (!buckets.TryGetValue(key,out var list)) buckets[key] = list = new(12);
                list.Add(index);
            }
    }

    void Sample(double x, double y, Span<double> output)
    {
        output.Fill(double.NaN);
        if (!buckets.TryGetValue(Key(Cell(x), Cell(y)), out var list)) return;
        foreach (int index in list)
        {
            ref readonly Face f = ref CollectionsMarshal.AsSpan(faces)[index];
            double a=x-f.X, b=y-f.Y;
            double u=f.Ux*a + f.Uy*b, v=f.Vx*a + f.Vy*b;
            if (u < -1e-10 || v < -1e-10 || u+v > 1.0000000001) continue;
            double z = f.Z + f.Sx*a + f.Sy*b;
            if (Math.Abs(z-output[0]) > .0005) {output.Fill(double.NaN); return;}
            output[0]=z;
            if (output.Length>1) {output[1]=f.Sx; output[2]=f.Sy; output[3]=f.Kind;}
        }
    }

    static void Main()
    {
        var s = new GrowthSurface();
        using var input = Console.OpenStandardInput();
        using var reader = new BinaryReader(input);
        using var output = Console.OpenStandardOutput();
        var tri = new double[8192*9];
        while(true)
        {
            int kind = reader.ReadInt32();
            if (kind==0) break;
            int n = reader.ReadInt32();
            while (n>0)
            {
                int chunk = Math.Min(n,8192);
                input.ReadExactly(MemoryMarshal.AsBytes(tri.AsSpan(0,chunk*9)));
                for (int i=0; i<chunk; i++) s.Add(tri.AsSpan(9*i,9),kind);
                n-=chunk;
            }
        }
        var xy = new double[0];
        var result = new double[0];
        while(true)
        {
            int n=reader.ReadInt32();
            if (n==0) break;
            int stride = n>0 ? 4 : 1;
            n=Math.Abs(n);
            if (n>2_000_000) throw new InvalidDataException("Oversized batch");
            if(xy.Length<n*2) Array.Resize(ref xy,n*2);
            if(result.Length<n*stride) Array.Resize(ref result,n*stride);
            input.ReadExactly(MemoryMarshal.AsBytes(xy.AsSpan(0,2*n)));
            for(int i=0;i<n;i++) s.Sample(xy[2*i],xy[2*i+1],result.AsSpan(i*stride,stride));
            output.Write(MemoryMarshal.AsBytes(result.AsSpan(0,n*stride)));
            output.Flush();
        }
    }
}

"""CPU visibility sampler. Read original V9 triangles and keep whole distant tiles.

All input and output stay in the ignored browser review tree. This helper
uses only the .NET standard library and never loads the game or its tools.
"""

import os
import struct
import subprocess
from pathlib import Path

import numpy as np

from integrations import sky_horizon as h
from integrations.growth_audit_probe import PROJECT, SDK

SOURCE = r"""
using System.Numerics;
using System.Runtime.InteropServices;
using System.Runtime.CompilerServices;
using P=System.Numerics.Vector3;

record struct Face(int A,int B,int C);
record Part(int Id,P Lo,P Hi,P[] V,Face[] F,byte[] Bins);
record struct Camera(int Width,int Height,float Fx,P Eye,P Forward,P Right,P Up);

class Sweep {
    readonly int width,height;
    readonly float[] depth;
    readonly int[] owner;
    readonly P[] pts;

    public Sweep(int w,int h,int n){
        width=w;height=h;
        depth=new float[w*h];owner=new int[w*h];
        pts=new P[n];
    }
    static bool Outside(P a,P b,P plane){
        P v=new(plane.X<0?a.X:b.X,plane.Y<0?a.Y:b.Y,plane.Z<0?a.Z:b.Z);
        return P.Dot(v,plane)<-.01f;
    }
    public int[] Render(Part[] parts, Camera cam,int count){
        Array.Clear(depth);Array.Clear(owner);
        float tx=.5f*width/cam.Fx,ty=.5f*height/cam.Fx;
        P l=cam.Forward*tx-cam.Right,r=cam.Forward*tx+cam.Right;
        P u=cam.Forward*ty-cam.Up,d=cam.Forward*ty+cam.Up;
        foreach(var p in parts){
            P min=p.Lo-cam.Eye,max=p.Hi-cam.Eye;
            if(Outside(min,max,l)||Outside(min,max,r)||Outside(min,max,u)||Outside(min,max,d))continue;
            P[] v=p.V;
            for(int i=0;i<v.Length;i++){
                P a=v[i]-cam.Eye;
                float z=P.Dot(a,cam.Forward);
                // Ignore triangles crossing the eye plane. They can hide
                // additional distant tiles but are never themselves distant.
                if(z<.1f){pts[i]=default;continue;}
                float iz=1f/z;
                pts[i]=new P(.5f*(width-1)+cam.Fx*P.Dot(a,cam.Right)*iz,
                             .5f*(height-1)-cam.Fx*P.Dot(a,cam.Up)*iz,iz);
            }
            for(int k=0;k<p.F.Length;k++){
                Face f=p.F[k];
                Raster(pts[f.A],pts[f.B],pts[f.C],(p.Id+1)*256+p.Bins[k]);
            }
        }
        int[] samples=new int[count*9];
        foreach(int id in owner)if(id>=256){
            int k=(id/256-1)*9,bin=id%256;
            samples[k]++;
            samples[k+1+bin/32]|=1<<(bin%32);
        }
        return samples;
    }

    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    void Raster(P a,P b,P c,int id){
        if(a.Z==0||b.Z==0||c.Z==0)return;
        P min=P.Min(a,P.Min(b,c)),max=P.Max(a,P.Max(b,c));
        if(min.X>=width||max.X<0||min.Y>=height||max.Y<0)return;
        int x0=Math.Max(0,(int)MathF.Ceiling(min.X)),x1=Math.Min(width-1,(int)max.X);
        int y0=Math.Max(0,(int)MathF.Ceiling(min.Y)),y1=Math.Min(height-1,(int)max.Y);
        if(x0>x1||y0>y1)return;
        P ba=b-a,ca=c-a;
        float det=ba.X*ca.Y-ba.Y*ca.X;
        if(MathF.Abs(det)<1e-10f)return;
        float x=x0-a.X;
        for(int row=y0;row<=y1;row++){
            float dy=row-a.Y;
            float s=x*ca.Y-dy*ca.X;
            float t=dy*ba.X-x*ba.Y;
            int j=row*width+x0;
            for(int col=x0;col<=x1;col++,j++,s+=ca.Y,t-=ba.Y){
                if(det>0?s<0||t<0||s+t>det:s>0||t>0||s+t<det)continue;
                float inv=a.Z+(ba.Z*s+ca.Z*t)/det;
                if(inv>depth[j]){depth[j]=inv;owner[j]=id;}
            }
        }
    }
    static T[] Read<T>(BinaryReader file,int n)where T:unmanaged{
        var data=new T[n];file.BaseStream.ReadExactly(MemoryMarshal.AsBytes(data.AsSpan()));
        return data;
    }
    public static void Main(string[] args){
        var parts=new List<Part>();
        int count;
        using(var f=new BinaryReader(File.OpenRead(args[0]))){
            count=f.ReadInt32();
            while(f.BaseStream.Position<f.BaseStream.Length){
                int id=f.ReadInt32(),nv=f.ReadInt32(),nf=f.ReadInt32();
                if(id< -1||id>=count||nv<1||nf<1||nv>2000000||nf>3000000)throw new InvalidDataException();
                P[] box=Read<P>(f,2);
                parts.Add(new Part(id,box[0],box[1],Read<P>(f,nv),Read<Face>(f,nf),Read<byte>(f,nf)));
            }
        }
        Camera[] cameras;
        using(var f=new BinaryReader(File.OpenRead(args[1]))){
            cameras=Read<Camera>(f,f.ReadInt32());
            if(f.BaseStream.Position!=f.BaseStream.Length)throw new InvalidDataException();
        }
        var world=parts.ToArray();
        int capacity=world.Max(p=>p.V.Length);
        var records=new int[cameras.Length][];
        int completed=0;var watch=System.Diagnostics.Stopwatch.StartNew();
        var batches=Enumerable.Range(0,cameras.Length).GroupBy(i=>(cameras[i].Width,cameras[i].Height));
        foreach(var batch in batches){
            Parallel.ForEach(batch,new ParallelOptions{MaxDegreeOfParallelism=2},
                ()=>new Sweep(batch.Key.Width,batch.Key.Height,capacity),
                (i,_,pass)=>{
                    records[i]=pass.Render(world,cameras[i],count);
                    int done=Interlocked.Increment(ref completed);
                    if(done%256==0||done==records.Length)
                        Console.WriteLine($"{done}/{records.Length} {watch.Elapsed.TotalSeconds:F1}s");
                    return pass;
                },_=>{});
        }
        using(var target=File.Create(args[2])){
            foreach(var row in records)target.Write(MemoryMarshal.AsBytes(row.AsSpan()));
        }
    }
}
"""


def run(folder, args):
    env = dict(
        os.environ,
        DOTNET_ROOT=str(SDK.parent),
        DOTNET_CLI_HOME=str((folder / "dotnet-home").resolve()),
        DOTNET_PROCESSOR_COUNT="2",
        DOTNET_CLI_TELEMETRY_OPTOUT="1",
        DOTNET_NOLOGO="1",
        DOTNET_SKIP_FIRST_TIME_EXPERIENCE="1",
    )
    subprocess.run([str(SDK), *map(str, args)], cwd=folder, env=env, check=True)


def build(folder):
    (folder / "Sweep.csproj").write_text(PROJECT, encoding="utf8")
    (folder / "Sweep.cs").write_text(SOURCE, encoding="utf8")
    run(
        folder,
        [
            "build",
            "Sweep.csproj",
            "-c",
            "Release",
            "-o",
            "out",
            "-m:1",
            "-p:UseSharedCompilation=false",
            "--nologo",
        ],
    )


def bins(xyz, faces, tile):
    """8 m square by the original projected centroid. Faces stay whole."""
    cell = np.array(list(map(int, tile.split("_"))))
    total = xyz[faces, :2].astype(float).sum(1)
    ij = np.floor(total / 24).astype(int) - cell * 16
    i, j = np.clip(ij, 0, 15).T
    return (i + 16 * j).astype(np.uint8)


def geometry(file, tiles, sky):
    """Order is significant. Sky/near occluders retain zero in the depth-ID buffer."""
    with Path(file).open("xb") as out:
        out.write(struct.pack("<i", len(tiles)))
        for i, row in enumerate([*tiles, sky]):
            for part, xyz, f, _ in h.parts(row, h.trace.packet(row)):
                if row is sky:
                    if part[0] != 38:
                        continue
                    tag = -1
                else:
                    if part[0] not in h.GROUND:
                        continue
                    tag = i
                out.write(struct.pack("<3i6f", tag, len(xyz), len(f), *part[3:]))
                xyz.astype("<f4").tofile(out)
                f.astype("<i4").tofile(out)
                ids = np.zeros(len(f), np.uint8) if tag < 0 else bins(xyz, f, row["id"])
                ids.tofile(out)


def cameras(file, poses):
    with Path(file).open("xb") as out:
        out.write(struct.pack("<i", len(poses)))
        out.writelines(
            struct.pack(
                "<ii13f",
                p["w"],
                p["h"],
                p["fx"],
                *p["eye"],
                *p["forward"],
                *p["right"],
                *p["up"],
            )
            for p in poses
        )


def render(folder, name, poses, n):
    cameras(folder / f"{name}.bin", poses)
    run(folder, ["out/Sweep.dll", "world.bin", f"{name}.bin", f"{name}.hits"])
    return np.fromfile(folder / f"{name}.hits", "<i4").reshape(len(poses), n, 9)

"""Single-thread local probes for Skyline. Compile only our own small analytic
helper under the ignored private audit directory with the project's .NET SDK.
No Unreal, game installation, asset extraction or packaging calls.
"""

import os
import subprocess
from pathlib import Path

from integrations.growth_audit_source import ROOT, SOURCE
from touge.acr import _require

DLL = ROOT / "probe/out/Census.dll"
SDK = Path(".work/acr/dotnet/dotnet.exe").resolve()

PROJECT = """<Project Sdk="Microsoft.NET.Sdk">
<PropertyGroup>
<TargetFramework>net10.0</TargetFramework><OutputType>Exe</OutputType>
<ImplicitUsings>enable</ImplicitUsings><NuGetAudit>false</NuGetAudit>
<RestoreSources>$(MSBuildProjectDirectory)</RestoreSources>
</PropertyGroup></Project>
"""

CORE = r"""
using System.Numerics;
using P=System.Numerics.Vector3;
using Q=System.Numerics.Vector2;
using System.Runtime.InteropServices;

record struct Ground(float Z,float Lowest,float Grade,int Surface,int Flags);
record struct Cover(int Flags,int Count,float Top,float Brush,float Tree);
record struct Card(P Point,Q UV);
record struct Instance(float Id,P Root,P X,P Y,P Z) {
    public P Place(P p) => Root+p.X*X+p.Y*Y+p.Z*Z;
}
record struct Crown(P Root,float Radius,float Height);
record struct Face(int A,int B,int C);
record Model(Card[] V,Face[] F);
record Mesh(int Slot,P[] V,Face[] F);

static partial class Probe {
    const int Edge=64;
    static string Input="",Work="";
    static byte[] alpha=Array.Empty<byte>();
    static byte[] hedge=Array.Empty<byte>();
    static byte[] mat=Array.Empty<byte>();
    static Model[,] model=new Model[13,3];
    static Q[] probe=Array.Empty<Q>();
    static Ground[] ground=Array.Empty<Ground>();
    static Cover[] cover=Array.Empty<Cover>();
    static Dictionary<(int,int),List<int>> cells=new();
    static int Bin(float x)=>(int)MathF.Floor(x*.5f);
    static Q Horiz(P a)=>new Q(a.X,a.Y);
    static float Cross(Q u,Q v)=>u.X*v.Y-u.Y*v.X;
    static float D2(Q p,Q v) {
        float d=v.LengthSquared();
        if (d<1e-12f)return p.LengthSquared();
        return (p-Math.Clamp(Q.Dot(p,v)/d,0,1)*v).LengthSquared();
    }
    static bool Opaque(Q uv,int kind) {
        int x=Math.Clamp((int)(uv.X*1024),0,1023),y=Math.Clamp((int)(uv.Y*1024),0,1023);
        return (kind>=10?mat:kind>=8?hedge:alpha)[x+y*1024]>25;
    }
    static T[] Read<T>(Stream f,int n) where T:unmanaged {
        T[] arr=new T[n];f.ReadExactly(MemoryMarshal.AsBytes(arr.AsSpan()));return arr;
    }
    static T[] Read<T>(string name) where T:unmanaged {
        using var f=File.OpenRead(name);
        int size=Marshal.SizeOf<T>();
        if(f.Length%size!=0)throw new InvalidDataException("partial records");
        return Read<T>(f,(int)(f.Length/size));
    }
    static void Write<T>(string name,T[] arr) where T:unmanaged {
        using var f=File.Create(name); f.Write(MemoryMarshal.AsBytes(arr.AsSpan()));
    }
    static void Labels(string samples="samples.bin") {
        probe=Read<Q>(Input+"/"+samples);
        for(int i=0;i<probe.Length;i++){
            Q q=probe[i];var b=(Bin(q.X),Bin(q.Y));
            if(!cells.TryGetValue(b,out var list))cells.Add(b,list=new());
            list.Add(i);
        }
    }
    static void Models() {
        alpha=File.ReadAllBytes(Input+"/alpha.bin");
        Pack(Input+"/cards.bin",0,8,alpha);
        if(File.Exists(Work+"/hedge.bin")){
            hedge=File.ReadAllBytes(Work+"/hedge-alpha.bin");
            Pack(Work+"/hedge.bin",8,10,hedge);
        }
        if(File.Exists(Work+"/mat.bin")){
            mat=File.ReadAllBytes(Work+"/mat-alpha.bin");
            Pack(Work+"/mat.bin",10,13,mat);
        }
    }
    static void Pack(string path,int start,int end,byte[] tex){
        using var r=new BinaryReader(File.OpenRead(path));
        for(int i=start;i<end;i++)for(int j=0;j<3;j++){
            int count=r.ReadInt32(),faces=r.ReadInt32();
            model[i,j]=new(Read<Card>(r.BaseStream,count),Read<Face>(r.BaseStream,faces));
        }
        if(r.BaseStream.Position!=r.BaseStream.Length||tex.Length!=1048576)throw new InvalidDataException("card layout");
    }
    static IEnumerable<Mesh> Meshes() {
        using var r=new BinaryReader(File.OpenRead(Input+"/mesh.bin"));
        int n=r.ReadInt32();
        for(int i=0;i<n;i++){
            int slot=r.ReadInt32(),count=r.ReadInt32(),faces=r.ReadInt32();
            yield return new(slot,Read<P>(r.BaseStream,count),Read<Face>(r.BaseStream,faces));
        }
        if(r.BaseStream.Position!=r.BaseStream.Length)throw new InvalidDataException("surface layout");
    }
    static void Survey(bool outer=false){
        Labels(outer?"outer.bin":"samples.bin");ground=new Ground[probe.Length];
        Array.Fill(ground,new(-10000,10000,0,0,0));
        foreach(var m in Meshes()) {
            int slot=m.Slot;
            bool support=slot is 1 or 5 or 12 or 13 or 14;
            int flag=slot switch {
                1 or 5 or 12 or 13 or 14=>0,
                2 or 6 or 9 or 10 or 11=>1,
                7 or 19 or 36 or 37=>2,
                8=>4,
                31 or 34=>8,
                15=>32,
                21=>64,
                _=>16
            };
            float radius=flag switch {8=>.55f,16=>.4f,4=>.25f,1=>.5f,_=>0f};
            foreach(var f in m.F) {
                P a=m.V[f.A],d=m.V[f.B],e=m.V[f.C];
                Q q=Horiz(a),u=Horiz(d)-q,v=Horiz(e)-q;
                float cross=Cross(u,v);
                bool plane=Math.Abs(cross)>1e-9f;
                if(!plane&&radius==0)continue;
                var norm=P.Cross(d-a,e-a);
                float grade=plane?Horiz(norm).Length()/MathF.Abs(cross):0;
                Q lo=Horiz(P.Min(P.Min(d,e),a))-new Q(radius),hi=Horiz(P.Max(P.Max(d,e),a))+new Q(radius);
                for(int ix=Bin(lo.X);ix<=Bin(hi.X);ix++)for(int iy=Bin(lo.Y);iy<=Bin(hi.Y);iy++) {
                    if(!cells.TryGetValue((ix,iy),out var list))continue;
                    foreach(int i in list) {
                        Q p=probe[i];
                        if(p.X<lo.X||p.X>hi.X||p.Y<lo.Y||p.Y>hi.Y)continue;
                        Q w=p-q;
                        float b=Cross(w,v)/cross,c=Cross(u,w)/cross;
                        bool hit=plane&&b>=-1e-5f&&c>=-1e-5f&&b+c<=1.00001f;
                        if(!hit&&(radius==0||Math.Min(D2(w,u),Math.Min(D2(w,v),D2(w-u,v-u)))>radius*radius))continue;
                        ref Ground g=ref ground[i];
                        if(support) {
                            float z=a.Z+b*(d.Z-a.Z)+c*(e.Z-a.Z);
                            g.Lowest=Math.Min(z,g.Lowest);
                            if(z>g.Z){g.Z=z;g.Surface=slot;g.Grade=grade;}
                        } else g.Flags|=flag;
                    }
                }
            }
        }
        Write(Input+(outer?"/outer-surface.bin":"/surface.bin"),ground);
    }
    static void CrownLayer(string file,int flag) {
        foreach(var tree in Read<Crown>(file)) {
            float r=tree.Radius;
            Q a=Horiz(tree.Root);
            for(int ix=Bin(a.X-r);ix<=Bin(a.X+r);ix++)for(int iy=Bin(a.Y-r);iy<=Bin(a.Y+r);iy++) {
                if(!cells.TryGetValue((ix,iy),out var list))continue;
                foreach(int i in list) {
                    float d=Q.DistanceSquared(probe[i],a);
                    if(d>r*r)continue;
                    ref Cover rec=ref cover[i];
                    rec.Flags|=flag;
                    if(flag==4)rec.Brush=Math.Max(rec.Brush,tree.Root.Z+tree.Height-ground[i].Z);
                    else{
                        rec.Tree=Math.Max(rec.Tree,tree.Root.Z+tree.Height-ground[i].Z);
                        if(d<.33f*.33f)rec.Flags|=16;
                    }
                }
            }
        }
    }
    static void Plants(string path) {
        var vs=new P[512];
        foreach(var t in Read<Instance>(path)){
            var mesh=model[(int)t.Id,0];
            float r2=0;
            for(int i=0;i<mesh.V.Length;i++){
                P p=t.Place(mesh.V[i].Point);vs[i]=p;
                r2=Math.Max(r2,Horiz(p-t.Root).LengthSquared());
            }
            Q centre=Horiz(t.Root);float r=MathF.Sqrt(r2);
            for(int ix=Bin(centre.X-r);ix<=Bin(centre.X+r);ix++)for(int iy=Bin(centre.Y-r);iy<=Bin(centre.Y+r);iy++){
                if(!cells.TryGetValue((ix,iy),out var list))continue;
                foreach(int k in list){
                    Q p=probe[k];
                    if(Q.DistanceSquared(p,centre)>r2)continue;
                    ref Cover rec=ref cover[k];
                    rec.Flags|=1;rec.Count++;
                    if(t.Id>=10)rec.Flags|=2048;
                    else if(t.Id>=8)rec.Flags|=64;
                    if(ground[k].Surface==0)continue;
                    float floor=ground[k].Z;
                    foreach(var f in mesh.F){
                        P a=vs[f.A],b=vs[f.B],c=vs[f.C];
                        if(a.Z<=floor&&b.Z<=floor&&c.Z<=floor)continue;
                        Q u=Horiz(b-a),v=Horiz(c-a),w=p-Horiz(a);
                        float cross=Cross(u,v);
                        if(Math.Abs(cross)<1e-9f)continue;
                        float s=Cross(w,v)/cross;
                        if(s<0||s>1)continue;
                        float h=Cross(u,w)/cross;
                        if(h<0||h+s>1)continue;
                        float z=a.Z+s*(b.Z-a.Z)+h*(c.Z-a.Z);
                        if(z<=floor+.005f)continue;
                        rec.Flags|=32;
                        var uv=mesh.V[f.A].UV*(1-s-h)+mesh.V[f.B].UV*s+mesh.V[f.C].UV*h;
                        if(!Opaque(uv,(int)t.Id))continue;
                        rec.Flags|=t.Id>=10?4096:t.Id>=8?128:256;
                        rec.Flags|=2;
                        rec.Top=Math.Max(rec.Top,z-floor);
                    }
                }
            }
        }
    }
    static void Coverage(bool outer=false) {
        Labels(outer?"outer.bin":"samples.bin");Models();
        ground=Read<Ground>(Input+(outer?"/outer-surface.bin":"/surface.bin"));
        if(ground.Length!=probe.Length)throw new InvalidDataException("lost ground");
        cover=new Cover[probe.Length];
        CrownLayer(Input+"/trees.bin",8);CrownLayer(Input+"/cover.bin",4);
        Plants(Input+"/original.bin");
        if(File.Exists(Work+"/cards.bin"))Plants(Work+"/cards.bin");
        foreach(string name in new[]{"brush.bin","low.bin","trees.bin"})
            if(File.Exists(Work+"/"+name))CrownLayer(Work+"/"+name,name=="trees.bin"?8:4);
        Stock();
        Write(Work+(outer?"/outer-coverage.bin":"/coverage.bin"),cover);
    }
    static partial void Stock();
    static partial void Summit();
    static partial void Scene();
    static partial void Drive();
    static partial void Sight();
    public static void Main(string[] args) {
        Input=args[0]; Work=args[1];
        if(args[2]=="ground")Survey();
        else if(args[2]=="outer-ground")Survey(true);
        else if(args[2]=="outer-plants")Coverage(true);
        else if(args[2]=="plants")Coverage();
        else if(args[2]=="views")Drive();
        else if(args[2]=="sight")Sight();
        else if(args[2]=="summit")Summit();
        else if(args[2]=="scene")Scene();
        else throw new ArgumentException(args[2]);
    }
}
"""


def _run(args):
    env = dict(
        os.environ,
        DOTNET_ROOT=str(SDK.parent),
        DOTNET_CLI_HOME=str((ROOT / "dotnet-home").resolve()),
        DOTNET_PROCESSOR_COUNT="1",
        DOTNET_CLI_TELEMETRY_OPTOUT="1",
        DOTNET_NOLOGO="1",
        DOTNET_SKIP_FIRST_TIME_EXPERIENCE="1",
    )
    subprocess.run([str(SDK), *map(str, args)], cwd=ROOT.resolve(), env=env, check=True)


def compile_probe(camera="", name="probe"):
    _require(name in ("probe", "summit-probe"), "Invalid tool name")
    folder = ROOT / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "Census.csproj").write_text(PROJECT, encoding="utf-8")
    (folder / "Census.cs").write_text(CORE + camera, encoding="utf-8")
    _run(
        [
            "build",
            f"{name}/Census.csproj",
            "-c",
            "Release",
            "-o",
            f"{name}/out",
            "-m:1",
            "-p:UseSharedCompilation=false",
            "--nologo",
        ]
    )


def run(directory: Path, action):
    _require(
        action
        in (
            "ground",
            "plants",
            "views",
            "sight",
            "outer-ground",
            "outer-plants",
            "summit",
            "scene",
        ),
        "Unrecognised probe",
    )
    directory.mkdir(parents=True, exist_ok=True)
    dll = ROOT / "summit-probe/out/Census.dll" if action in ("summit", "scene") else DLL
    _run([dll.resolve(), SOURCE.resolve(), directory.resolve(), action])

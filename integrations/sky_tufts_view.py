"""Neutral CPU coverage study of V7, its short blades and grouped tufts.

Reuses the private terrain and signed browser poses. Unlit, still, opaque
samples, no stock proxies or optional thickets. A nearer blade replacing
another blade is counted separately from covering bare ground.
"""

import argparse
import csv
import json
import struct
import subprocess

import numpy as np

from integrations import growth_audit_probe as probe
from integrations import growth_audit_view as view
from integrations import sector_c_camera, sky_tufts
from integrations.sky_tufts import wind
from touge.acr import _require
from touge.project import sha

ALPHA = {
    "alpha": "bb8a24fb0b26e52adce55daeb19e71c76cd2b6f615b536e3e5b5dbcb9e2e1840",
    "hedge-alpha": "79b6e44cc768bb0a66e7e0262bace3f52bdeaf933b88ccbcc531f345affe122d",
    "mat-alpha": "1dca2117ba283058ea43a78a4b0a1179141f5b0f4887709cd32e8b488f0960a8",
}

CAMERAS = """
import fs from "node:fs";
import {drive,viewpoint} from "./site/growth-model.mjs";
const buf=fs.readFileSync(0);
const path=drive(buf.buffer.slice(buf.byteOffset,buf.byteOffset+buf.byteLength));
const table=[];
for(let m=0;m<13597;m+=50)for(const yaw of [-31,0,31]){
  const opts={m,yaw,pitch:yaw?-7:-4,lateral:-1.45,height:1.4,fov:yaw?94:81};
  const v=viewpoint(path,opts,16/9);
  const road=viewpoint(path,{...opts,pitch:0,yaw:0},16/9);
  const [x,y,z]=road.forward;
  table.push([m,yaw,v.tx,...v.eye,...v.forward,...v.right,...v.up,x*z/(x*x+y*y),y*z/(x*x+y*y)]);
}
process.stdout.write(JSON.stringify(table));
"""

MEASURE = r"""
    record struct Picture(float M,float Yaw,float Tx,P Eye,P Forward,P Right,P Up,Q Grade);
    record struct Stem(Instance Plant,float Seed,float Radius,float Scale);
    static readonly float[] old=new float[W*H],fresh=new float[W*H];
    static readonly Dictionary<int,Model> clumps=new();
    static readonly Dictionary<(int,int),List<Stem>> plants=new();
    static readonly HashSet<(int pixel,int kind,float seed,float distance,bool solid)> contacts=new();
    static int kindHere;
    static float seedHere,distanceHere;
    static bool solid;
    static float Focal;
    static int count,triangles,previous;
    static void DrawShape(Instance inst,Model m,int slot) {
        for(int v=0;v<m.V.Length;v++)sv[v]=new(View(inst.Place(m.V[v].Point)),m.V[v].UV);
        foreach(var f in m.F)Draw(sv[f.A],sv[f.B],sv[f.C],slot);
    }
    static void Project(Picture cam){
        Eye=cam.Eye;Forward=cam.Forward;Right=cam.Right;Up=cam.Up;
        float tx=cam.Tx,ty=tx*H/W,rx=MathF.Sqrt(1+tx*tx),ry=MathF.Sqrt(1+ty*ty);
        Focal=W*.5f/tx;
        Array.Fill(zbuf,1/Far);Array.Clear(blades);Array.Clear(mask);
        Array.Clear(old);Array.Clear(fresh);
        contacts.Clear();
        count=triangles=previous=0;
        int x=Sector(Eye.X),y=Sector(Eye.Y);
        for(int i=x-5;i<=x+5;i++)for(int j=y-5;j<=y+5;j++){
            if(!sectors.TryGetValue((i,j),out var chunk))continue;
            foreach(var tri in chunk){
                P p=View(tri.A),q=View(tri.B),r=View(tri.C);
                if(Math.Max(Math.Max(p.Z,q.Z),r.Z)<Near||Math.Min(Math.Min(p.Z,q.Z),r.Z)>Far)continue;
                Draw(new(p,default),new(q,default),new(r,default),tri.Slot);
            }
        }
        for(int i=x-2;i<=x+2;i++)for(int j=y-2;j<=y+2;j++){
            if(!plants.TryGetValue((i,j),out var all))continue;
            foreach(var s in all){
                Instance inst=s.Plant;
                P p=View(inst.Root);
                float d=p.Length(),r=s.Radius;
                if(d>28||p.Z+r<=.12f||Math.Abs(p.X)>tx*p.Z+rx*r||Math.Abs(p.Y)>ty*p.Z+ry*r)continue;
                int kind=(int)inst.Id;
                float screen=1.47f*s.Scale/(tx*Math.Max(.12f,d));
                int lod=screen>=.105f?0:screen>=.043f?1:2;
                DrawShape(inst,model[kind,lod],-1-kind);
                if(s.Seed<0||!clumps.TryGetValue(kind,out var m))continue;
                if(kind==10&&d<12){
                    previous+=clumps[99].F.Length;
                    if(d<=9)DrawShape(inst,clumps[99],-30);
                }
                float end=((kind==10||kind==12)?18:22)-3*s.Seed;
                if(d>=end)continue;
                count++;triangles+=m.F.Length;
                solid=d<=end-3;kindHere=kind;seedHere=s.Seed;distanceHere=d;
                DrawShape(inst,m,-31);
            }
        }
    }
    static partial void Drive(){
        Terrain();
        alpha=File.ReadAllBytes(Work+"/alpha.bin");
        hedge=File.ReadAllBytes(Work+"/hedge-alpha.bin");
        mat=File.ReadAllBytes(Work+"/mat-alpha.bin");
        Pack(Work+"/baseline.bin",0,13,alpha);
        using(var f=new BinaryReader(File.OpenRead(Work+"/additional.bin"))){
            while(f.BaseStream.Position<f.BaseStream.Length){
                int code=f.ReadInt32(),n=f.ReadInt32(),faces=f.ReadInt32();
                clumps.Add(code,new(Read<Card>(f.BaseStream,n),Read<Face>(f.BaseStream,faces)));
            }
        }
        foreach(var s in Read<Stem>(Work+"/stems.bin")){
            var key=(Sector(s.Plant.Root.X),Sector(s.Plant.Root.Y));
            if(!plants.TryGetValue(key,out var list))plants.Add(key,list=new());
            list.Add(s);
        }
        using var extra=new StreamWriter(Work+"/contacts.csv");
        extra.WriteLine("m,yaw,pixel,slot,kind,seed,distance,solid");
        using var outp=new StreamWriter(Work+"/frames.csv");
        outp.WriteLine("m,yaw,roots,old_tris,tuft_tris,open_ground,old_fill,tuft_fill,old_only,open_bank,old_bank,tuft_bank,old_front,tuft_front,new_open_road_mask");
        foreach(var cam in Read<Picture>(Work+"/eyes.bin")){
            Project(cam);
            foreach(var pair in contacts) {
                if(blades[pair.pixel]>0)continue;
                var seed=(long)(pair.seed*4294967296.0);
                extra.WriteLine($"{cam.M},{cam.Yaw},{pair.pixel},{mask[pair.pixel]},{pair.kind},{seed},{pair.distance},{pair.solid}");
            }
            int ground=0,prior=0,after=0,lost=0,bank=0,priorUp=0,afterUp=0,front=0,now=0,road=0;
            for(int i=0;i<mask.Length;i++){
                bool before=old[i]>blades[i],added=fresh[i]>blades[i];
                if(before)front++;
                if(added)now++;
                if(blades[i]>0)continue;
                if(mask[i] is 2 or 6 or 9 or 10 or 11){if(added)road++;continue;}
                if(mask[i] is not(1 or 5 or 12 or 13 or 14))continue;
                float x=(i%W+.5f-W*.5f)/Focal,y=(H*.5f-.5f-i/W)/Focal;
                P v=(Forward+Right*x+Up*y)/zbuf[i];
                if(v.LengthSquared()>22*22)continue;
                ground++;
                if(before)prior++;
                if(added)after++;
                if(before&&!added)lost++;
                if(v.Z+1.4f-Q.Dot(Horiz(v),cam.Grade)<.30f)continue;
                bank++;
                if(before)priorUp++;
                if(added)afterUp++;
            }
            outp.WriteLine($"{cam.M},{cam.Yaw},{count},{previous},{triangles},{ground},{prior},{after},{lost},{bank},{priorUp},{afterUp},{front},{now},{road}");
        }
    }
}
"""


def instrument():
    code = view.CAMERA.partition("    static void Stems(")[0]
    for before, after in (
        ("const int W=256,H=144;", "const int W=640,H=360;"),
        ("const float Focal=149.87035f;", ""),
        ("const float Far=120f;", "const float Far=36f;"),
        (
            "if(slot<0) {",
            """
            if(slot==-30){old[i]=Math.Max(old[i],d);continue;}
            if(slot==-31){
                if(mask[i] is 2 or 6 or 9 or 10 or 11)
                    contacts.Add((i,kindHere,seedHere,distanceHere,solid));
                if(solid)fresh[i]=Math.Max(fresh[i],d);
                continue;
            }
            if(slot<0) {""",
        ),
    ):
        _require(code.count(before) == 1, "Changed diagnostic rasterizer")
        code = code.replace(before, after)
    return (
        probe.CORE + code + "static readonly Vertex[] sv=new Vertex[1024];\n" + MEASURE
    )


def stem_rows(rows, pins, up):
    """Convert the same compressed browser orientations and nonuniform scales."""
    raw = rows["model"].astype(int)
    chosen = (raw < 8) | (raw >= 24)
    rows = rows[chosen]
    m = raw[chosen]
    basis = wind.oriented(rows, np.eye(3))[1]
    seed = np.where(pins[chosen], -1, rows["seed"] / 4294967296)
    scales = rows["size"].astype(float)
    return np.column_stack(
        (
            np.where(m >= 24, m - 16, m),
            rows["xyz"] + [0, 0, up],
            basis.reshape(-1, 9),
            seed,
            np.linalg.norm(scales[:, 3:5], axis=1),
            scales[:, :3].max(1),
        )
    ).astype("<f4")


def prepare(LAB, before=False, fine=False):
    LAB.mkdir(exist_ok=True, parents=True)
    web = wind.WEB
    meta, rows, pins, _, data = sky_tufts.read(before, fine)
    up = meta["origin"][2]
    _require(
        sha(probe.SOURCE / "mesh.bin")
        == sky_tufts.sector_c_sites.DIGEST["source/mesh.bin"],
        "Unregistered visual ground",
    )
    for key, stamp in ALPHA.items():
        path = (probe.SOURCE if key == "alpha" else probe.ROOT / "v7") / (key + ".bin")
        _require(sha(path) == stamp, "Changed card opacity")
        (LAB / path.name).write_bytes(path.read_bytes())
    table = json.loads(
        subprocess.run(
            ["node", "--input-type=module", "-e", CAMERAS],
            input=wind.packet(web, meta["drive"]),
            capture_output=True,
            check=True,
        ).stdout
    )
    eyes = np.array(table, float)
    _require(
        eyes.shape == (816, 17) and np.isfinite(eyes).all(), "Missing driver views"
    )
    eyes[:, 5] += up
    eyes.astype("<f4").tofile(LAB / "eyes.bin")
    with (LAB / "stems.bin").open("wb") as f:
        for c in meta["parent"]["cells"]:
            part = np.frombuffer(wind.packet(web, c), wind.INSTANCE)
            stem_rows(part, np.ones(len(part), bool), up).tofile(f)
        for i in range(0, len(rows), 16384):
            stem_rows(rows[i : i + 16384], pins[i : i + 16384], up).tofile(f)
    original = (
        json.loads(wind.packet(web, meta["lod"]))
        + json.loads(wind.packet(web, meta["hedges"]["lod"]))
        + json.loads(wind.packet(web, meta["mats"]["lod"]))
    )
    wind.src.pack(LAB / "baseline.bin", original)
    with (LAB / "additional.bin").open("wb") as f:
        for index, shape in (data["kit"] | {"99": data["old"]}).items():
            code = int(index)
            v = np.asarray(shape["vertices"], "<f4").reshape(-1, 6)
            t = np.asarray(shape["indices"], "<i4").reshape(-1, 3)
            _require(
                len(v) <= 1024 and t.max() < len(v) and t.min() >= 0,
                "Invalid tuft vertex count",
            )
            f.write(
                struct.pack(
                    "<3i", code - 16 if 24 <= code <= 28 else code, len(v), len(t)
                )
            )
            v[:, :5].tofile(f)
            t.tofile(f)
    (LAB / "Census.csproj").write_text(wind.road.PROJECT, encoding="utf8")
    (LAB / "Census.cs").write_text(instrument(), encoding="utf8")
    return {tuple(pair) for pair in data["extra"]}


def summary(LAB, expected):
    path = LAB / "frames.csv"
    frames = np.genfromtxt(path, delimiter=",", names=True, dtype=int)
    _require(
        len(frames) == 816
        and np.array_equal(frames["m"], np.repeat(np.arange(0, 13600, 50), 3))
        and np.array_equal(frames["yaw"], np.tile([-31, 0, 31], 272)),
        "Missing tuft cameras",
    )
    with (LAB / "contacts.csv").open() as f:
        contacts = list(csv.DictReader(f))
    distinct = {
        (int(c["kind"]) + (16 if int(c["kind"]) >= 8 else 0), int(c["seed"]))
        for c in contacts
    }
    _require(distinct == expected, "Changed open road contacts")
    result = {"frames": sha(path), "contacts": len(contacts), "points": {}}
    for yaw in (-31, 0, 31):
        data = frames[frames["yaw"] == yaw]
        result["points"][str(yaw)] = {
            "total": {k: int(data[k].sum()) for k in data.dtype.names[5:]},
            "gained": int((data["tuft_fill"] > data["old_fill"]).sum()),
            "worse": int((data["tuft_fill"] < data["old_fill"]).sum()),
            "p50_95_max": {
                k: np.percentile(data[k], [50, 95, 100]).round(2).tolist()
                for k in data.dtype.names[2:5]
            },
        }
    print(result)
    (LAB / "summary.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf8", newline="\n"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--before",
        action="store_true",
        help="Recover the first nine or the second two extra contacts",
    )
    parser.add_argument(
        "--fine", action="store_true", help="Alternate tapered leaf geometry"
    )
    args = parser.parse_args()
    before = args.before
    root = sky_tufts.LAB / "fine" if args.fine else sky_tufts.LAB
    LAB = root / ("replay" if before else "views")
    expected = prepare(LAB, before, args.fine)
    sector_c_camera.run(
        LAB,
        "build",
        "Census.csproj",
        "-c",
        "Release",
        "-m:1",
        "-p:UseSharedCompilation=false",
        "-o",
        "out",
        "--nologo",
    )
    sector_c_camera.run(
        LAB, "out/Census.dll", probe.SOURCE.resolve(), LAB.resolve(), "views"
    )
    summary(LAB, expected if before else set())
    if before:
        (root / "views").mkdir(exist_ok=True)
        for name in ("frames.csv", "contacts.csv", "summary.json"):
            (root / "views" / ("before-" + name)).write_bytes((LAB / name).read_bytes())


if __name__ == "__main__":
    main()

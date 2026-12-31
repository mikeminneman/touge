"""Replay rolled and Fine tufts against the same static visual surfaces.

Record each road-reaching tuft layer even behind another blade. Keep the
original threshold, the single visible sample and Feather separate.
"""

import csv
import json
import shutil
import struct

import numpy as np

from integrations import growth_audit_probe as probe
from integrations import (
    sector_c_camera,
    sector_c_sites,
    sky_feather_view,
    sky_roll,
    sky_tufts,
)
from touge.acr import _require
from touge.project import sha

DEST = sky_roll.LAB / "views"

ROLLER = r"""
    static readonly float[] legacy=new float[W*H];
    static readonly Dictionary<int,(Model mesh,P[] delta)> arcs=new();
    static int nearby;
    static void Pair(Instance inst,Model fine,float d,int kind) {
        previous+=fine.F.Length;
        DrawShape(inst,fine,-30);
        if(d>=10.01f){
            triangles+=fine.F.Length;
            DrawShape(inst,fine,-31);
            return;
        }
        var (m,delta)=arcs[kind];
        nearby++;triangles+=m.F.Length;
        float amount=1-Smooth(6,10,d);
        for(int i=0;i<m.V.Length;i++)
            sv[i]=new(View(inst.Place(m.V[i].Point+amount*delta[i])),m.V[i].UV);
        foreach(var f in m.F)Draw(sv[f.A],sv[f.B],sv[f.C],-31);
    }
"""

DRAW = r"""
            if(slot is -30 or -31){
                if(mask[i] is 2 or 6 or 9 or 10 or 11)
                    contacts.Add((i,kindHere,seedHere,distanceHere,solid,slot==-31));
                if(solid){
                    var cover=slot==-31?fresh:old;
                    cover[i]=Math.Max(cover[i],d);
                }
                continue;
            }
"""

STORE = r"""
        using(var f=new BinaryReader(File.OpenRead(Work+"/roll.bin"))){
            while(f.BaseStream.Position<f.BaseStream.Length){
                int code=f.ReadInt32(),n=f.ReadInt32(),faces=f.ReadInt32();
                var m=new Model(Read<Card>(f.BaseStream,n),Read<Face>(f.BaseStream,faces));
                arcs.Add(code,(m,Read<P>(f.BaseStream,n)));
            }
        }
"""

COUNTS = r"""
        using var extra=new StreamWriter(Work+"/contacts.csv");
        extra.WriteLine("m,yaw,pixel,slot,kind,seed,distance,solid,rolled,legacy,visible,feather");
        using var outp=new StreamWriter(Work+"/frames.csv");
        outp.WriteLine("m,yaw,roots,near,fine_tris,roll_tris,ground,fine,rolled,lost,gain,fine_front,roll_front,road_new,road_lost");
        foreach(var cam in Read<Picture>(Work+"/eyes.bin")){
            Project(cam);
            foreach(var p in contacts) {
                int i=p.pixel;
                if(filtered[i]>0)continue;
                var seed=(long)(p.seed*4294967296.0);
                extra.WriteLine($"{cam.M},{cam.Yaw},{i},{mask[i]},{p.kind},{seed},{p.distance},{p.solid},{p.rolled},{legacy[i]==0},{blades[i]==0},{filtered[i]==0}");
            }
            int ground=0,prior=0,after=0,lost=0,gain=0,front=0,now=0,road=0,removed=0;
            for(int i=0;i<mask.Length;i++){
                bool before=old[i]>filtered[i],added=fresh[i]>filtered[i];
                if(before)front++;
                if(added)now++;
                if(filtered[i]>0)continue;
                if(mask[i] is 2 or 6 or 9 or 10 or 11){
                    if(added&&!before)road++;
                    if(before&&!added)removed++;
                    continue;
                }
                if(mask[i] is not(1 or 5 or 12 or 13 or 14))continue;
                float x=(i%W+.5f-W*.5f)/Focal,y=(H*.5f-.5f-i/W)/Focal;
                P v=(Forward+Right*x+Up*y)/zbuf[i];
                if(v.LengthSquared()>22*22)continue;
                ground++;
                if(before)prior++;
                if(added)after++;
                if(before&&!added)lost++;
                if(added&&!before)gain++;
            }
            outp.WriteLine($"{cam.M},{cam.Yaw},{count},{nearby},{previous},{triangles},{ground},{prior},{after},{lost},{gain},{front},{now},{road},{removed}");
        }
    }
}
"""


def instrument():
    code, sep, _ = sky_feather_view.instrument().partition(
        "        using var outp=new StreamWriter("
    )
    _require(bool(sep), "Missing feather camera")
    a = code.index("            if(slot==-30)")
    b = code.index("            if(slot<0)", a)
    code = code[:a] + DRAW + code[b:]
    a = code.index("                if(kind==10&&d<12)")
    b = code.index("                float end=", a)
    code = code[:a] + code[b:]
    for original, updated in (
        (
            "static bool Opaque(Q uv,int kind)",
            "static bool Opaque(Q uv,int kind,int cutoff=40)",
        ),
        ("[x+y*1024]>=40;", "[x+y*1024]>=cutoff;"),
        (
            "if(!Opaque(st,-slot-1))continue;",
            """if(d>legacy[i]&&Opaque(st,-slot-1,26))legacy[i]=d;
                if(!Opaque(st,-slot-1))continue;""",
        ),
        ("float distance,bool solid)>", "float distance,bool solid,bool rolled)>"),
        ("static int kindHere;", ROLLER + "    static int kindHere;"),
        ("Array.Clear(old);", "Array.Clear(legacy);nearby=0;Array.Clear(old);"),
        ("count++;triangles+=m.F.Length;", "count++;"),
        ("DrawShape(inst,m,-31);", "Pair(inst,m,d,kind);"),
        ("foreach(var s in Read<Stem>", STORE + "        foreach(var s in Read<Stem>"),
    ):
        _require(code.count(original) == 1, "Changed feather study " + original)
        code = code.replace(original, updated)
    return code + COUNTS


def verify_fine(path, kit):
    """Ensure that zero roll means the actual signed comparison geometry."""
    expected = set(kit)
    with path.open("rb") as f:
        while h := f.read(12):
            code, n, count = struct.unpack("<iii", h)
            points = np.fromfile(f, "<f4", count=5 * n).reshape(n, 5)
            faces = np.fromfile(f, "<i4", count=3 * count)
            if code == 99:
                continue
            key = str(code + 16 if code >= 10 else code)
            _require(key in expected, "Unexpected comparison plant")
            expected.remove(key)
            v = np.asarray(kit[key]["vertices"], "<f4").reshape(-1, 6)
            _require(
                np.array_equal(v[:, :5], points)
                and np.array_equal(faces, kit[key]["indices"]),
                "Comparison geometry differs from Fine",
            )
    _require(not expected, "Missing comparison plant")


def prepare(dst):
    dst.mkdir(exist_ok=True, parents=True)
    src = sky_tufts.LAB / "fine/views"
    _require(
        sha(probe.SOURCE / "mesh.bin") == sector_c_sites.DIGEST["source/mesh.bin"],
        "Unregistered terrain",
    )
    for key, digest in sky_feather_view.INPUTS.items():
        name = key + ".bin"
        _require(sha(src / name) == digest, "Changed tuft source " + key)
        shutil.copyfile(src / name, dst / name)
        _require(sha(dst / name) == digest, "Incomplete copy " + key)
    _, _, _, _, data = sky_tufts.read(fine=True)
    verify_fine(dst / "additional.bin", data["kit"])
    with (dst / "roll.bin").open("wb") as f:
        for key, mesh in sky_roll.rolled(data["kit"]).items():
            sky_roll.paired(mesh, data["kit"][key])
            v = np.array(mesh["vertices"], "<f4").reshape(-1, 6)
            faces = np.array(mesh["indices"], "<i4").reshape(-1, 3)
            code = int(key)
            _require(len(v) <= 1024, "Too many blade vertices")
            f.write(
                struct.pack(
                    "<iii", code - 16 if code >= 26 else code, len(v), len(faces)
                )
            )
            v[:, :5].tofile(f)
            faces.tofile(f)
            np.array(mesh["roll"], "<f4").tofile(f)
    (dst / "Census.csproj").write_text(sky_tufts.wind.road.PROJECT, encoding="utf8")
    (dst / "Census.cs").write_text(instrument(), encoding="utf8")


def summary(dst):
    path = dst / "frames.csv"
    data = np.genfromtxt(path, dtype=int, names=True, delimiter=",")
    _require(
        len(data) == 816
        and np.array_equal(data["m"], np.repeat(np.arange(0, 13600, 50), 3))
        and np.array_equal(data["yaw"], np.tile([-31, 0, 31], 272)),
        "Changed driver poses",
    )
    _require(
        np.all(data["rolled"] == data["fine"] + data["gain"] - data["lost"])
        and np.all(data["roll_tris"] >= data["fine_tris"])
        and np.all(data["near"] <= data["roots"]),
        "Changed camera denominator",
    )
    with (dst / "contacts.csv").open() as f:
        contacts = list(csv.DictReader(f))
    result = {"frames": sha(path), "contacts": sha(dst / "contacts.csv"), "road": {}}
    for key in ("legacy", "visible", "feather"):

        def points(version, flag=key):
            return {
                (r["m"], r["yaw"], r["pixel"], r["kind"], r["seed"])
                for r in contacts
                if r["rolled"] == version and r[flag] == "True"
            }

        before, after = points("False"), points("True")
        result["road"][key] = [len(before), len(after), len(after - before)]
    result["counts"] = {k: int(data[k].sum()) for k in data.dtype.names[2:]}
    result["cost"] = {
        k: np.percentile(data[k], [50, 95, 100]).round(2).tolist()
        for k in data.dtype.names[2:6]
    }
    result["cost"]["paired_tris"] = (
        np.percentile(data["roll_tris"] - data["fine_tris"], [50, 95, 100])
        .round(2)
        .tolist()
    )
    print(result)
    (dst / "summary.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf8", newline="\n"
    )
    _require(
        not data["road_new"].any()
        and not any(row[2] for row in result["road"].values()),
        "Fresh road contact",
    )


def main():
    prepare(DEST)
    sector_c_camera.run(
        DEST,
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
        DEST, "out/Census.dll", probe.SOURCE.resolve(), DEST.resolve(), "views"
    )
    summary(DEST)


if __name__ == "__main__":
    main()

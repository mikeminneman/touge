"""Replay Cover contact and colour regions on the private V7, no viewer writes."""

import json
import shutil
import subprocess

import numpy as np

from integrations import growth_audit_probe as probe
from integrations import (
    sector_c_camera,
    sector_c_sites,
    sky_feather_view,
    sky_meadow_view,
    sky_roll_view,
    sky_tufts_view,
)
from integrations.sky_tufts import wind
from touge.acr import _require
from touge.project import sha

LAB = sky_meadow_view.LAB.parent / "cover"
POSES = (
    (8968, 32, -8, 81),
    (8100, -31, -7, 94),
    (10000, -31, -7, 94),
    (11800, 31, -7, 94),
    (8971, 32, -8, 81),
    (9750, 31, -7, 94),
    (10450, -31, -7, 94),
)
DRIVE = "57579fde7dd335e6532889e8980fb97499d246608603b3ce4f9d2cca64d09dc4.bin"
COUNT = 141068

SURFACE = """
    static Dictionary<(int,int),List<Tri>> local=new();
    static void Index(){
        foreach(var a in sectors.Values)foreach(var t in a){
            if(t.Slot is not (1 or 5 or 12 or 13 or 14))continue;
            Q lo=Horiz(P.Min(t.A,P.Min(t.B,t.C))),hi=Horiz(P.Max(t.A,P.Max(t.B,t.C)));
            for(int i=Bin(lo.X);i<=Bin(hi.X);i++)for(int j=Bin(lo.Y);j<=Bin(hi.Y);j++){
                if(!local.TryGetValue((i,j),out var list))local.Add((i,j),list=new());
                list.Add(t);
            }
        }
    }
    static float Gap(P p){
        if(!local.TryGetValue((Bin(p.X),Bin(p.Y)),out var cells))return float.NaN;
        float hi=float.NegativeInfinity,lo=float.PositiveInfinity;
        foreach(var t in cells){
            Q q=Horiz(p-t.A),a=Horiz(t.B-t.A),b=Horiz(t.C-t.A);
            float det=Cross(a,b);
            if(MathF.Abs(det)<1e-9f)continue;
            float x=Cross(q,b)/det,y=Cross(a,q)/det;
            if(x< -1e-5f||y< -1e-5f||x+y>1.00001f)continue;
            float h=t.A.Z+x*(t.B.Z-t.A.Z)+y*(t.C.Z-t.A.Z);
            hi=MathF.Max(hi,h);lo=MathF.Min(lo,h);
        }
        if(!float.IsFinite(lo)||hi-lo>.001f)return float.NaN;
        return p.Z-hi;
    }
    static readonly Q[] uv=new Q[W*H];
    static bool farther;
"""

CHECK = """
        Index();
        using var feet=new BinaryWriter(File.Create(Work+"/feet.bin"));
        var rows=Read<Stem>(Work+"/stems.bin");
        Dictionary<Stem,int> ids=new();
        for(int i=0;i<rows.Length;i++){
            var s=rows[i];
            if(s.Plant.Id!=0)continue;
            ids[s]=i;
            feet.Write(i);
            feet.Write(Gap(s.Plant.Root));
            foreach(var v in model[0,0].V)
                if(v.Point.Z<0)feet.Write(Gap(s.Plant.Place(v.Point)));
        }
        foreach(var cam in Read<Picture>(Work+"/samples.bin")){
            for(int pass=0;pass<(cam.M==9750?2:1);pass++){
            farther=pass!=0;
            Project(cam);
            var hits=new int[W*H];
            var rise=new float[W*H];
            var tex=new Q[W*H];
            for(int i=0;i<W*H;i++){
                if(fresh[i]==0&&filtered[i]==0)continue;
                bool extra=fresh[i]>filtered[i];
                var owner=extra?tuftOwners[i]:normalOwners[i];
                int kind=(int)owner.Plant.Id;
                hits[i]=kind>0?-kind:ids[owner]+1;
                if(extra)hits[i]=-100-kind;
                if(kind>0||extra)continue;
                float x=(i%W+.5f-W*.5f)/Focal,y=(H*.5f-.5f-i/W)/Focal;
                P q=Eye+(Forward+Right*x+Up*y)/filtered[i];
                rise[i]=Gap(q);
                tex[i]=uv[i];
            }
            var stem=Work+"/"+cam.M+(farther?"-far":"");
            Write(stem+".id",hits);
            Write(stem+".gap",rise);
            Write(stem+".uv",tex);
            }
        }
    }
}
"""


def instrument():
    src, sep, _ = sky_meadow_view.instrument().partition(
        '        using var outp=new StreamWriter(Work+"/meadow.csv");'
    )
    _require(sep, "Missing static camera")
    for old, new in (
        ("const int W=640,H=360;", "const int W=1002,H=564;"),
        ("const float Far=36f;", "static float Far=>farther?80f:36f;"),
        ("x-2;i<=x+2;i++)for(int j=y-2;j<=y+2", "x-5;i<=x+5;i++)for(int j=y-5;j<=y+5"),
        ("if(d>28||", "if(d>(farther?70:28)||"),
        ("normalOwners[i]=nowHere;", "uv[i]=st;normalOwners[i]=nowHere;"),
        ("    static Stem nowHere;", SURFACE + "    static Stem nowHere;"),
    ):
        _require(src.count(old) == 1, "Changed Roll camera")
        src = src.replace(old, new)
    return src + CHECK


def samples(views=POSES):
    doc = json.loads((wind.WEB / "index.json").read_bytes())
    _require(
        doc["id"] == "bceeb93f22d4a11d" and doc["drive"]["file"] == DRIVE,
        "Unknown Cover registration",
    )
    src = sky_tufts_view.CAMERAS
    src = (
        src[: src.index("for(let m=0;")]
        + (
            "for(const [m,yaw,pitch,fov] of " + json.dumps(views) + "){"
            "const opts={m,yaw,pitch,fov,lateral:-1.45,height:1.4};"
        )
        + src[src.index("  const v=viewpoint") :].replace("16/9", "1002/564")
    )
    raw = subprocess.run(
        ["node", "--input-type=module", "-e", src],
        input=wind.packet(wind.WEB, doc["drive"]),
        capture_output=True,
        check=True,
    ).stdout
    eyes = np.asarray(json.loads(raw))
    _require(
        eyes.shape == (len(views), 17) and np.isfinite(eyes).all(), "Wrong cameras"
    )
    eyes[:, 5] += doc["origin"][2]
    return eyes.astype("<f4")


def main():
    LAB.mkdir(exist_ok=True, parents=True)
    _require(
        sha(probe.SOURCE / "mesh.bin") == sector_c_sites.DIGEST["source/mesh.bin"],
        "Changed terrain",
    )
    for key, digest in {**sky_feather_view.INPUTS, "roll": sky_meadow_view.ARC}.items():
        f = sky_roll_view.DEST / (key + ".bin")
        _require(sha(f) == digest, "Changed " + key)
        shutil.copyfile(f, LAB / f.name)
    samples().tofile(LAB / "samples.bin")
    (LAB / "Census.csproj").write_text(
        sky_roll_view.sky_tufts.wind.road.PROJECT, encoding="utf8"
    )
    (LAB / "Census.cs").write_text(instrument(), encoding="utf8")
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
    _require((LAB / "feet.bin").stat().st_size == 4 * 18 * COUNT, "Missing feet")


if __name__ == "__main__":
    main()

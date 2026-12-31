"""CPU first-hit model census for the preview-only meadow study.

Reuse the exact 640 x 360 static Roll pass, including occlusion by terrain
and by other test species. Evaluate the 384 eligible oblique views. This
is a model census, separate from the host's rendered images.
"""

import json
import shutil

import numpy as np

from integrations import growth_audit_probe as probe
from integrations import (
    sector_c_camera,
    sector_c_sites,
    sky_feather_view,
    sky_roll_view,
)
from touge.acr import _require
from touge.project import sha

LAB = sky_roll_view.DEST.parents[1] / "meadow"
DRIVE = LAB.parent / "drive01"
REPORT = "f649ccc00ae4b7348f3d0b987c082e4d558259fccae302b920a3300675f4a409"
ARC = "96c94ec3ef88011ce590edfc28accda4358b44116bd8129bfc9a4902be86edb9"
POSES = (
    "1900R",
    "2700L",
    "2850L",
    "2900L",
    "7800R",
    "8100L",
    "9150L",
    "9350L",
    "9550R",
    "9750R",
    "10000L",
    "12400L",
    "10250L",
    "10600L",
    "10850R",
    "11150L",
    "11250L",
    "11450L",
    "11800R",
    "12250L",
    "13250L",
    "13300L",
)


def eligible(m):
    return 700 < m < 4000 or 7000 < m < 13050 or 13200 < m


def registered():
    _require(sha(DRIVE / "report.json") == REPORT, "Changed drive01")
    doc = json.loads((DRIVE / "report.json").read_bytes())
    _require(
        doc["id"] == "bceeb93f22d4a11d" and len(doc["frames"]) == 544,
        "Wrong camera set",
    )
    views = {}
    for row in doc["frames"]:
        m, side = row["m"], row["side"]
        name = f"{m}-{side}.jpg"
        _require(
            side in ("L", "R")
            and row["yaw"] == (-31 if side == "L" else 31)
            and row["pitch"] == -7
            and row["fov"] == 94
            and row["height"] == 1.4
            and row["lateral"] == -1.45
            and name == row["file"],
            "Changed oblique view",
        )
        if not eligible(m):
            continue
        views[f"{m}{side}"] = row
        for source, ref in zip(("v9", "lab"), row["views"], strict=True):
            _require(
                sha(DRIVE / source / name) == ref["sha256"]
                and (ref["w"], ref["h"]) == (982, 552),
                "Changed shoulder frame",
            )
    _require(
        len(views) == 384 and all(k in views for k in POSES), "Missing reviewed views"
    )
    return views


COUNTS = r"""
        using var outp=new StreamWriter(Work+"/meadow.csv");
        string[] poses=File.ReadAllLines(Work+"/poses.txt");
        var names=string.Join(",",Enumerable.Range(0,13).Select(i=>"m"+(i>=8?i+16:i)));
        outp.WriteLine($"pose,clear_soil,fixed,owners,near,tall,tufts,within,{names}");
        foreach(var cam in Read<Picture>(Work+"/eyes.bin")){
            if(cam.Yaw==0)continue;
            if(!(cam.M>700&&cam.M<4000||cam.M>7000&&cam.M<13050||cam.M>13200))continue;
            Project(cam);
            var pixels=new byte[W*H];
            HashSet<P> seen=new();
            int[] byModel=new int[13];
            int ground=0,held=0,near=0,tall=0,tufts=0,within=0;
            for(int i=0;i<pixels.Length;i++){
                bool extra=fresh[i]>filtered[i];
                if(!extra&&filtered[i]<=0){
                    if(mask[i] is 1 or 12){
                        float x=(i%W+.5f-W*.5f)/Focal,y=(H*.5f-.5f-i/W)/Focal;
                        if(((Forward+Right*x+Up*y)/zbuf[i]).LengthSquared()<28*28)
                            {ground++;pixels[i]=254;}
                    }
                    continue;
                }
                var owner=extra?tuftOwners[i]:normalOwners[i];
                var p=owner.Plant.Root;
                if(owner.Seed<0||!(p.Y< -700&&p.Y> -2800||p.Y< -4750&&(p.X<3168||p.X>3420))){
                    held++;pixels[i]=255;continue;
                }
                int kind=(int)owner.Plant.Id;
                if(extra)tufts++;
                float d=(p-Eye).Length();
                if(d<10)near++;
                if(d<20)within++;
                if(kind is 8 or 9)tall++;
                byModel[kind]++;
                seen.Add(p);
                pixels[i]=(byte)(1+kind);
            }
            string key=cam.M.ToString()+(cam.Yaw<0?"L":"R");
            outp.WriteLine($"{key},{ground},{held},{seen.Count},{near},{tall},{tufts},{within},"+string.Join(",",byModel));
            if(poses.Contains(key))File.WriteAllBytes(Work+"/"+key+".bin",pixels);
        }
    }
}
"""


def instrument():
    code, split, _ = sky_roll_view.instrument().partition(
        "        using var extra=new StreamWriter("
    )
    _require(split, "Missing Roll camera")
    for before, after in [
        (
            "    static int kindHere;",
            """    static Stem nowHere;
    static readonly Stem[] normalOwners=new Stem[W*H],tuftOwners=new Stem[W*H];
    static int kindHere;""",
        ),
        (
            "DrawShape(inst,model[kind,lod],-1-kind);",
            "nowHere=s;DrawShape(inst,model[kind,lod],-1-kind);",
        ),
        (
            "cover[i]=Math.Max(cover[i],d);",
            "if(slot==-31&&d>cover[i])tuftOwners[i]=nowHere;cover[i]=Math.Max(cover[i],d);",
        ),
        ("filtered[i]=d;", "normalOwners[i]=nowHere;filtered[i]=d;"),
    ]:
        _require(code.count(before) == 1, "Changed Roll owner logic")
        code = code.replace(before, after)
    return code + COUNTS


def main():
    views = registered()
    folder = LAB / "probe"
    folder.mkdir(exist_ok=True, parents=True)
    _require(
        sha(probe.SOURCE / "mesh.bin") == sector_c_sites.DIGEST["source/mesh.bin"],
        "Changed terrain",
    )
    for key, digest in {**sky_feather_view.INPUTS, "roll": ARC}.items():
        f = sky_roll_view.DEST / (key + ".bin")
        _require(sha(f) == digest, "Changed " + key)
        shutil.copyfile(f, folder / f.name)
    (folder / "Census.csproj").write_text(
        sky_roll_view.sky_tufts.wind.road.PROJECT, encoding="utf8"
    )
    (folder / "Census.cs").write_text(instrument(), encoding="utf8")
    (folder / "poses.txt").write_text("\n".join(POSES), encoding="utf8")
    sector_c_camera.run(
        folder,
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
        folder, "out/Census.dll", probe.SOURCE.resolve(), folder.resolve(), "views"
    )
    data = np.genfromtxt(
        folder / "meadow.csv", delimiter=",", names=True, dtype=None, encoding="utf8"
    )
    _require(
        len(data) == len(views) and set(data["pose"]) == set(views),
        "Incomplete model census",
    )
    print(len(data), sha(folder / "meadow.csv"))


if __name__ == "__main__":
    main()

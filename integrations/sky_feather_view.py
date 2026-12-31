"""Repeat the still 816-camera fine tuft study with the V7 perimeter option.

This is a single opaque-sample visibility proxy at the nearest level-0
texel. Keep *both* depth buffers. A rejected card can expose another card
before it exposes any ground. Never overwrite the tuft receipts.
"""

import itertools
import json
import shutil

import numpy as np

from integrations import growth_audit_probe as probe
from integrations import (
    sector_c_camera,
    sector_c_sites,
    sky_feather,
    sky_tufts,
    sky_tufts_view,
)
from touge.acr import _require
from touge.project import sha

INPUTS = {
    **sky_tufts_view.ALPHA,
    "eyes": sky_feather.EYES,
    "baseline": "176a175b6fdc958362d5876abc167fd18610b6860aab5ade141373760f167784",
    "additional": "0d517ea31e3e847f98095b9d837456a41810b9c35e7732d68ce868094986ca1d",
    "stems": "33762d7b0c58f8e05a66b0ee65c1d93c28e2468a210ecdac12f6e70c6c18d7c1",
}

FADE = r"""
    static float power;
    static readonly float[] filtered=new float[W*H];
    static readonly bool[] treated=new bool[W*H];
    static float Smooth(float a,float b,float x){
        float t=Math.Clamp((x-a)/(b-a),0,1);
        return t*t*(3-2*t);
    }
    static float Fraction(float x)=>x-MathF.Floor(x);
    static float Feather(Q p,Q st){
        float fleck=.047f*MathF.Sin(43*p.X-27*p.Y)+.026f*MathF.Sin(19*p.X+61*p.Y);
        float curl=.075f*Smooth(.19f,.48f,Math.Abs(Fraction(2*st.X)-.5f))+
                   .052f*(1-Fraction(2*st.Y));
        return power*Smooth(.176f,.548f,p.Length()+fleck+curl);
    }
"""

BLEND = r"""
                if(!Opaque(st,-slot-1))continue;
                if(d>blades[i]){
                    blades[i]=d;
                    treated[i]=power>0;
                }
                // Original coverage >= 0.5 at alpha >= 0.155. The perimeter
                // cap drops below 0.155 exactly when the fade exceeds 0.5.
                if(power>0){
                    Q local=(a.Local*((1-s-t)*ia)+b.Local*(s*ib)+c.Local*(t*ic))/d;
                    if(Feather(local,st)>.5f)continue;
                }
                filtered[i]=d;"""

COUNTS = r"""
        using var outp=new StreamWriter(Work+"/frames.csv");
        outp.WriteLine("m,yaw,visible,eligible,changed,blank,ground,bank,road,new_mask,other_changed");
        foreach(var cam in Read<Picture>(Work+"/eyes.bin")){
            Project(cam);
            int visible=0,eligible=0,changed=0,blank=0,ground=0,bank=0,road=0,added=0,other=0;
            for(int i=0;i<mask.Length;i++){
                float before=Math.Max(blades[i],fresh[i]),after=Math.Max(filtered[i],fresh[i]);
                if(after>before)added++;
                if(before==0)continue;
                visible++;
                bool target=treated[i]&&blades[i]>fresh[i];
                if(target)eligible++;
                if(after==before)continue;
                if(!target)other++;
                changed++;
                if(after>0)continue;
                blank++;
                if(mask[i] is 2 or 6 or 9 or 10 or 11)road++;
                if(mask[i] is not(1 or 5 or 12 or 13 or 14))continue;
                ground++;
                float x=(i%W+.5f-W*.5f)/Focal,y=(H*.5f-.5f-i/W)/Focal;
                P v=(Forward+Right*x+Up*y)/zbuf[i];
                if(v.Z+1.4f-Q.Dot(Horiz(v),cam.Grade)>=.30f)bank++;
            }
            outp.WriteLine($"{cam.M},{cam.Yaw},{visible},{eligible},{changed},{blank},{ground},{bank},{road},{added},{other}");
        }
    }
}
"""


def instrument():
    code, sep, _ = sky_tufts_view.instrument().partition(
        '        using var extra=new StreamWriter(Work+"/contacts.csv");'
    )
    _require(bool(sep), "Changed camera receipt")
    for a, b in (
        ("Vertex(P Eye,Q ST)", "Vertex(P Eye,Q ST,Q Local=default)"),
        ("Q.Lerp(a.ST,b.ST,w))", "Q.Lerp(a.ST,b.ST,w),Q.Lerp(a.Local,b.Local,w))"),
        (
            "m.V[v].Point)),m.V[v].UV);",
            "m.V[v].Point)),m.V[v].UV,Horiz(m.V[v].Point));",
        ),
        ("[x+y*1024]>25;", "[x+y*1024]>=40;"),
        ("static float Focal;", FADE + "    static float Focal;"),
        (
            "Array.Clear(blades);",
            "Array.Clear(blades);Array.Clear(filtered);Array.Clear(treated);",
        ),
        ("if(d<=blades[i])continue;", "if(d<=filtered[i])continue;"),
        ("if(Opaque(st,-slot-1))blades[i]=d;", BLEND),
        (
            "DrawShape(inst,model[kind,lod],-1-kind);",
            """power=s.Seed>=0 && (kind is 10 or 12)?1-Smooth(.46f,1.01f,inst.Z.Length()):0;
                DrawShape(inst,model[kind,lod],-1-kind);""",
        ),
    ):
        _require(code.count(a) == 1, "Changed tuft camera model")
        code = code.replace(a, b)
    return code + COUNTS


def validate(data):
    _require(
        len(data) == 816
        and np.array_equal(data["m"], np.repeat(np.arange(0, 13600, 50), 3))
        and np.array_equal(data["yaw"], np.tile([-31, 0, 31], 272)),
        "Changed driver poses",
    )
    _require(
        np.all((data["new_mask"] == 0) & (data["other_changed"] == 0)),
        "Changed unrelated coverage",
    )
    fields = ("visible", "eligible", "changed", "blank", "ground", "bank")
    _require(
        np.all(data["bank"] >= 0)
        and np.all(data["road"] >= 0)
        and np.all(data["road"] + data["ground"] <= data["blank"])
        and all(np.all(data[a] >= data[b]) for a, b in itertools.pairwise(fields)),
        "Impossible subset",
    )


def main():
    dst = sky_feather.LAB / "review"
    dst.mkdir(exist_ok=True, parents=True)
    src = sky_tufts.LAB / "fine/views"
    _require(
        sha(probe.SOURCE / "mesh.bin") == sector_c_sites.DIGEST["source/mesh.bin"],
        "Unregistered terrain",
    )
    for key, digest in INPUTS.items():
        name = key + ".bin"
        _require(sha(src / name) == digest, "Changed tuft source " + key)
        shutil.copyfile(src / name, dst / name)
        _require(sha(dst / name) == digest, "Incomplete copy " + key)
    (dst / "Census.csproj").write_text(sky_tufts.wind.road.PROJECT, encoding="utf8")
    (dst / "Census.cs").write_text(instrument(), encoding="utf8")
    sector_c_camera.run(
        dst,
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
        dst, "out/Census.dll", probe.SOURCE.resolve(), dst.resolve(), "views"
    )
    path = dst / "frames.csv"
    data = np.genfromtxt(path, dtype=int, names=True, delimiter=",")
    validate(data)
    report = {"frames": sha(path), "totals": {}}
    for yaw in (-31, 0, 31):
        rows = data[data["yaw"] == yaw]
        index = int(rows["blank"].argmax())
        entry = {k: int(rows[k].sum()) for k in data.dtype.names[2:]}
        entry["peak"] = [int(rows["m"][index]), int(rows["blank"][index])]
        report["totals"][str(yaw)] = entry
    print(report)
    (dst / "summary.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8", newline="\n"
    )


if __name__ == "__main__":
    main()

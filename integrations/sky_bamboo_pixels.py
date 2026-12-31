"""Paired CPU pavement masks independent of the timed road target replay.

Use the V9 triangle rasterizer. Isolate switched roots to discover potential
conflicts, then compare all hedge occlusion in both modes. Omitting unchanged
occluders can expose extra differences. No graphics device.
"""

import csv
import json
import os
import subprocess

from integrations import sky_bamboo as art
from integrations import sky_bamboo_road as road

PAIRED = r"""
    static bool testing;
    static readonly float[] candidate=new float[W*H];
    static P current;
    static readonly P[] plant=new P[W*H];
    static partial void Drive(){
        Models();Terrain();
        radii=Read<float>(Input+"/radii.bin");Array.Resize(ref radii,13);
        Read<float>(Work+"/hedge-radii.bin").CopyTo(radii,8);
        Stems(Work+"/cards.bin");Stems(Work+"/supplement.bin");
        var route=Read<Station>(Input+"/axis.bin");
        using var hits=new StreamWriter(Work+"/pixel-hits.csv");
        using var receipt=new StreamWriter(Work+"/pixel-frames.csv");
        hits.WriteLine("station,pixel,range_m,east,north,z");
        receipt.WriteLine("station,road,old,new,lost,opened");
        for(int n=0;n<route.Length-1;n+=Step){
            Array.Clear(candidate);
            Render(route[n],route[Math.Min(route.Length-1,n+5)]);
            int pavement=0,old=0,now=0,lost=0,opened=0;
            for(int i=0;i<mask.Length;i++){
                if(mask[i] is not(2 or 6 or 10 or 11))continue;
                float z=1/zbuf[i];
                if(z>40.001f)continue;
                float x=(i%W+.5f-W*.5f)/Focal,y=(H*.5f-.5f-i/W)/Focal;
                float range=((Forward+Right*x+Up*y)*z).Length();
                if(range>40.001f)continue;
                pavement++;
                if(blades[i]>0)old++;
                if(candidate[i]>0)now++;
                if(blades[i]>0&&candidate[i]<=0)opened++;
                if(blades[i]<=0&&candidate[i]>0){
                    lost++;
                    var root=plant[i];
                    hits.WriteLine(FormattableString.Invariant($"{n},{i},{range:R},{root.X:R},{root.Y:R},{root.Z:R}"));
                }
            }
            receipt.WriteLine($"{n},{pavement},{old},{now},{lost},{opened}");
            if(n%2500==0)Console.WriteLine($"Pixels {n}");
        }
    }
}
"""


def instrument(code, mode="isolated"):
    if mode not in ("isolated", "main", "habitat"):
        raise ValueError("Unknown visibility study")
    s = code.split("    // All candidate bins touched by a segment")[0]
    changes = (
        (
            "            all.Add(r);",
            "            if((r.Id==8||r.Id==9)&&alternate.Contains(r.Root))all.Add(r);",
        ),
        (
            "if(d<=blades[i])continue;",
            "if(d<=(testing?candidate[i]:blades[i]))continue;",
        ),
        (
            "if(Opaque(st,-slot-1))blades[i]=d;",
            "if(Opaque(st,-slot-1)){if(testing){candidate[i]=d;plant[i]=current;}else blades[i]=d;}",
        ),
        (
            "var m=model[name,lod];",
            "current=inst.Root; for(int pass=0;pass<=1;pass++){ testing=pass==1; var m=model[testing?name+5:name,lod];",
        ),
        (
            "Draw(sv[f.A],sv[f.B],sv[f.C],-1-name);",
            "Draw(sv[f.A],sv[f.B],sv[f.C],-1-name); }",
        ),
    )
    for before, after in changes:
        if s.count(before) != 1:
            raise ValueError("Changed V9 rasterizer")
        s = s.replace(before, after)
    result = s + PAIRED
    if mode != "isolated":
        result = result.replace("&&alternate.Contains(r.Root)", "").replace(
            "testing?name+5:name",
            "(testing&&alternate.Contains(inst.Root))?name+5:name",
        )
        result = result.replace('Work+"/pixel-', f'Work+"/{mode}-pixel-')
        if mode == "main":
            result = result.replace('Stems(Work+"/supplement.bin");', "")
    return result


def run(folder, mode="isolated"):
    kit = art.EDGE if folder == art.LAB / "edge-screen" else folder
    study = folder / "mixed"
    report = json.loads((study / "check.json").read_bytes())
    if (
        report["holds_sha256"] != art.sha((folder / "holds.json").read_bytes())
        or report["sha256"] != art.sha((kit / "kit/hashes.json").read_bytes())
        or (study / "alternate.bin").stat().st_size != report["swaps"] * 12
    ):
        raise ValueError("Run mixed geometry check first")
    sdk = art.ROOT / ".work/acr/dotnet/dotnet.exe"
    env = dict(
        os.environ,
        DOTNET_ROOT=str(sdk.parent),
        DOTNET_PROCESSOR_COUNT="1",
        DOTNET_GCHeapHardLimit="60000000",
        DOTNET_CLI_TELEMETRY_OPTOUT="1",
        DOTNET_CLI_HOME=str(study / "dotnet-home"),
        DOTNET_NOLOGO="1",
        DOTNET_SKIP_FIRST_TIME_EXPERIENCE="1",
    )
    probe = road.mixed_reader(sdk, env, study, pixels=mode)
    subprocess.run(
        [sdk, probe, road.AUDIT / "source", study, "views"],
        cwd=study,
        env=env,
        check=True,
    )
    prefix = "" if mode == "isolated" else mode + "-"
    with (study / (prefix + "pixel-frames.csv")).open(encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    if [int(row["station"]) for row in rows] != list(range(0, 14006, 5)):
        raise ValueError("Missing camera")
    stats = {
        key: sum(int(row[key]) for row in rows)
        for key in ("road", "old", "new", "lost", "opened")
    }
    stats.update(kit=report["sha256"], holds=report["holds_sha256"], frames=len(rows))
    print(stats)
    (study / (prefix + "pixels.json")).write_text(
        json.dumps(stats, indent=2) + "\n", encoding="utf8"
    )
    if stats["lost"] or stats["road"] < 38000000:
        raise ValueError("Review near pavement pixel differences")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screened", action="store_true")
    args = parser.parse_args()
    if args.screened:
        for mode in ("main", "habitat"):
            run(art.LAB / "edge-screen", mode)
    else:
        run(art.EDGE)

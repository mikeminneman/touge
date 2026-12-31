"""Isolated CPU measurement on held-out cameras and actual V9 mask triangles."""

import csv
import json
import os
import subprocess

import numpy as np

from integrations import sector_e as place
from integrations import sky_bamboo_road as road
from integrations.growth_audit_source import transforms
from integrations.growth_sites import require
from scripts.growth_view import encode_patch
from touge.project import sha

ROOT = place.ROOT / "raster"
CODE = "72bb874eaf8d5069d5f115e25d2a8471bc30cf97108b55b39c61a4135f2da882"
PROJECT = "502e8ccf9f5a67ac458f4180bfc15f64d94856fab182e97448a529f8d59e81ab"

DRIVER = r"""
    static readonly float[][] channels={blades,new float[W*H],new float[W*H]};
    static int mode;
    static int tris;
    static int plantsAdded;
    static partial void Drive(){
        Models();Terrain();
        radii=Read<float>(Input+"/radii.bin");Array.Resize(ref radii,13);
        Read<float>(Work+"/hedge-radii.bin").CopyTo(radii,8);
        Read<float>(Work+"/mat-radii.bin").CopyTo(radii,10);
        Stems(Input+"/original.bin");
        Stems(Work+"/cards.bin");
        Stems(Work+"/supplement.bin");
        Stems("delta.bin");
        var route=Read<Station>(Input+"/axis.bin");
        using var receipt=new StreamWriter("raster.csv");
        receipt.WriteLine("station,timed,road,road_hits,terrain,before_main,before_both,extra_main,extra_both,near_main,near_both,visible_additions,roots,triangles");
        for(int n=0;n<route.Length-6;n++){
            if((n%5!=0&&n%5!=2)||route[n].Time<8920||route[n].Time>11430)continue;
            Array.Clear(channels[1]);Array.Clear(channels[2]);
            tris=plantsAdded=0;
            Render(route[n],route[n+5]);
            int terrain=0,road=0,hits=0,m=0,b=0,em=0,eb=0,nm=0,nb=0,seen=0;
            for(int i=0;i<mask.Length;i++){
                bool main=channels[0][i]>0,both=main||channels[1][i]>0,extra=channels[2][i]>0;
                float z=1/zbuf[i];
                float x=(i%W+.5f-W*.5f)/Focal,y=(H*.5f-.5f-i/W)/Focal;
                float range=((Forward+Right*x+Up*y)*z).Length();
                if(mask[i] is 2 or 6 or 10 or 11){
                    if(range<=40.001f){road++;if(extra)hits++;}
                    continue;
                }
                if(mask[i] is not (1 or 5 or 12 or 13 or 14))continue;
                terrain++;if(main)m++;if(both)b++;
                if(!extra)continue;
                if(channels[2][i]>Math.Max(channels[0][i],channels[1][i]))seen++;
                if(!main){em++;if(range<=25)nm++;}
                if(!both){eb++;if(range<=25)nb++;}
            }
            receipt.WriteLine(FormattableString.Invariant($"{n},{route[n].Time:F3},{road},{hits},{terrain},{m},{b},{em},{eb},{nm},{nb},{seen},{plantsAdded},{tris}"));
        }
    }
}
"""


def instrument(code):
    block, tail = code.split("    // All candidate bins touched by a segment", 1)
    require(bool(tail), "Unknown probe")
    changes = [
        (
            "            all.Add(r);",
            '            all.Add(r with {Id=r.Id+(file=="delta.bin"?32:file.EndsWith("supplement.bin")?16:0)});',
        ),
        ("if(d<=blades[i])continue;", "if(d<=channels[mode][i])continue;"),
        (
            "if(Opaque(st,-slot-1))blades[i]=d;",
            "if(Opaque(st,-slot-1))channels[mode][i]=d;",
        ),
        ("int name=(int)inst.Id;", "mode=(int)inst.Id/16;int name=(int)inst.Id%16;"),
        (
            "var m=model[name,lod];",
            "var m=model[name,lod]; if(mode==2){tris+=m.F.Length;plantsAdded++;}",
        ),
    ]
    for old, new in changes:
        require(block.count(old) == 1, "Changed rasterizer")
        block = block.replace(old, new)
    return block + DRIVER


def extract(records):
    # Like the viewer, use the rounded packet, including the int16 quaternion.
    a = np.frombuffer(b"".join(map(encode_patch, records)), place.guard.DTYPE)
    basis = place.guard.transforms(a).transpose(0, 2, 1).reshape(-1, 9)
    pos = a["xyz"].astype(float) + [0, 0, place.ORIGIN[2]]
    result = np.c_[a["model"].astype(int) - 16, pos, basis].astype("<f4")
    ir = transforms([row[2:12] for row in records])
    require(
        (np.abs(result[:, 1:] - ir) < 0.001).all()
        and np.isin(result[:, 0], [10, 11, 12]).all(),
        "Bad export",
    )
    return result


def summarize(lines):
    results = {}
    for group, phase in (("registered", 0), ("between", 2)):
        rows = [r for r in lines if int(r["station"]) % 5 == phase]
        totals = {
            k: sum(int(r[k]) for r in rows)
            for k in rows[0]
            if k not in {"timed", "station"}
        }
        require(totals["road"] > 0 and totals["road_hits"] == 0, "New near-road pixel")
        require(totals["extra_main"] >= totals["extra_both"] > 0, "Empty confirmation")
        totals["frames"] = len(rows)
        totals["improved_frames"] = sum(int(r["extra_both"]) > 0 for r in rows)
        totals["peak_roots"] = max(int(r["roots"]) for r in rows)
        totals["peak_triangles"] = max(int(r["triangles"]) for r in rows)
        results[group] = totals
    return results


def generate():
    ROOT.mkdir(parents=True, exist_ok=True)
    source = road.AUDIT / "road-visibility/rays"
    receipt = json.loads((place.ROOT / "receipt.json").read_bytes())
    plants = place.ROOT / "plants.jsonl"
    place.review.check(plants, receipt["plants_sha256"])
    for name, pin in road.PINS.items():
        place.review.check(road.AUDIT / name, pin)
    for file, pin in (("Census.cs", CODE), ("Census.csproj", PROJECT)):
        place.review.check(source / file, pin)
    raw = (source / "Census.cs").read_text(encoding="utf8")
    (ROOT / "Census.cs").write_text(instrument(raw), encoding="utf8")
    (ROOT / "Census.csproj").write_bytes((source / "Census.csproj").read_bytes())
    records = [json.loads(line) for line in plants.read_bytes().splitlines()]
    extract(records).tofile(ROOT / "delta.bin")
    sdk = (place.guard.art.ROOT / ".work/acr/dotnet/dotnet.exe").resolve()
    env = dict(
        os.environ,
        DOTNET_ROOT=str(sdk.parent),
        DOTNET_PROCESSOR_COUNT="1",
        DOTNET_GCHeapHardLimit="60000000",
        DOTNET_CLI_TELEMETRY_OPTOUT="1",
        DOTNET_CLI_HOME=str((ROOT / "dotnet-home").resolve()),
        DOTNET_NOLOGO="1",
        DOTNET_SKIP_FIRST_TIME_EXPERIENCE="1",
    )
    for cmd in (
        [
            "build",
            "Census.csproj",
            "-c",
            "Release",
            "-o",
            "out",
            "-m:1",
            "-p:UseSharedCompilation=false",
            "--nologo",
        ],
        [
            "out/Census.dll",
            str((road.AUDIT / "source").resolve()),
            str(road.ROAD.resolve()),
            "views",
        ],
    ):
        subprocess.run([str(sdk), *cmd], cwd=ROOT, env=env, check=True)
    with (ROOT / "raster.csv").open(encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    axis = np.load(place.review.SOURCE / "axis.npy")
    ids = [i for i, a in enumerate(axis) if 8920 <= a[2] <= 11430 and i % 5 in (0, 2)]
    require(ids == [int(r["station"]) for r in rows], "Missing camera")
    result = summarize(rows)
    result.update(
        plants=sha(plants), frames_sha256=sha(ROOT / "raster.csv"), source=CODE
    )
    print(result)
    (ROOT / "proof.json").write_text(
        json.dumps(result, indent=1) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    generate()

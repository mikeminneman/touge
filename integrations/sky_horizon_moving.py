"""Independent, deterministic terrain-only pixel comparison for three horizon recipes."""

import argparse
import json
import subprocess

import numpy as np

from integrations import sky_horizon as h
from integrations import sky_horizon_depth as depth
from integrations import sky_horizon_raster as raster
from integrations import sky_horizon_v3 as trial
from touge.project import sha

CANDIDATE = "01624c1fd46af3a6e4cf398df6fad6a9ace64ba8bb9e37e73582733fad85c50c"

POSES = r"""import {viewpoint,drive} from "./site/growth-model.mjs";
import {readFileSync} from "node:fs";
const b=readFileSync(0),d=drive(b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength));
const rows=JSON.parse(readFileSync(process.argv[1],"utf8"));
const cameras=rows.map(row=>{
 const p=viewpoint(d,row,982/552);
 return {...row,...p,w:982,h:552,fx:491/p.tx};
});
console.log(JSON.stringify(cameras));"""

# Instrument the same clipping and rasterization as V2. Each coverage byte
# records whether *any* original face covered the pixel in V1, V2 and V3.
# Separately compare visibility of the nearest surface in the complete scene.
METRICS = (
    "terrain_pixels",
    "v1_missing",
    "v2_missing",
    "v3_missing",
    "v2_lost_vs_v1",
    "v3_lost_vs_v1",
    "v3_lost_vs_v2",
    "v3_gains_vs_v1",
    "v1_nearest_missed",
    "v2_nearest_missed",
    "v3_nearest_missed",
    "v2_nearest_lost_vs_v1",
    "v3_nearest_lost_vs_v1",
    "v3_nearest_lost_vs_v2",
)
SETUP = r"""
        Array.Clear(depth);Array.Clear(owner);Array.Clear(seen);
        if(access.Length==0)access=new byte[(count+1)*256];
        Array.Clear(access);
        Array.Fill(access,(byte)7,0,256); // Permanent regional terrain.
        int offset=index*3*count*16;
        for(int j=0;j<3;j++)for(int t=1;t<=count;t++)for(int y=0;y<16;y++){
            uint bits=masks[offset++];
            while(bits!=0){
                int x=BitOperations.TrailingZeroCount(bits);
                access[256*t+16*y+x]|=(byte)(1<<j);
                bits&=bits-1;
            }
        }
"""
REDUCE = r"""
        int[] samples=new int[14];
        for(int i=0;i<owner.Length;i++){
            if(depth[i]==0)continue;
            byte any=seen[i],first=access[owner[i]];
            samples[0]++;
            if((any&1)==0)samples[1]++;
            if((any&2)==0)samples[2]++;
            if((any&4)==0)samples[3]++;
            if((any&3)==1)samples[4]++;
            if((any&5)==1)samples[5]++;
            if((any&6)==2)samples[6]++;
            if((any&5)==4)samples[7]++;
            if((first&1)==0)samples[8]++;
            if((first&2)==0)samples[9]++;
            if((first&4)==0)samples[10]++;
            if((first&3)==1)samples[11]++;
            if((first&5)==1)samples[12]++;
            if((first&6)==2)samples[13]++;
        }
"""


def compare_source():
    """Require the exact instrumentation points in the shared CPU sampler."""
    source = raster.SOURCE
    result = source[
        source.index("        int[] samples=") : source.index("        return samples;")
    ]
    for find, replace in (
        (
            "readonly int[] owner;",
            "readonly int[] owner;readonly byte[] seen;byte[] access=[];",
        ),
        ("pts=new P[n];", "pts=new P[n];seen=new byte[w*h];"),
        ("Camera cam,int count){", "Camera cam,int count,ushort[] masks,int index){"),
        ("Array.Clear(depth);Array.Clear(owner);", SETUP),
        (result, REDUCE),
        ("float inv=a.Z+", "seen[j]|=access[id];float inv=a.Z+"),
        (
            "var world=parts.ToArray();",
            """
        ushort[] masks;
        using(var f=new BinaryReader(File.OpenRead(args[3]))){
            masks=Read<ushort>(f,cameras.Length*count*3*16);
            if(f.BaseStream.Position!=f.BaseStream.Length)throw new InvalidDataException();
        }
        var world=parts.ToArray();""",
        ),
        (
            "pass.Render(world,cameras[i],count);",
            "pass.Render(world,cameras[i],count,masks,i);",
        ),
    ):
        h.require(source.count(find) == 1, "Changed CPU sampler")
        source = source.replace(find, replace)
    return source


def requests(drive, seed=6202601):
    """Substations, both travel directions inside tight curves, and short moving runs."""
    rng = np.random.default_rng(seed)
    samples = []

    def add(group, m, lateral, height, yaw, pitch, fov, prior=None):
        samples.append(
            {
                "group": group,
                "m": float(m),
                "lateral": float(lateral),
                "height": float(height),
                "yaw": float(yaw),
                "pitch": float(pitch),
                "fov": int(fov),
                "prior": prior,
            }
        )

    fovs = [55, 67, 81, 87, 94, 99, 104]
    for i in range(1360):
        m = (i + rng.uniform(0.01, 0.99)) * 13596 / 1360
        add(
            "strata",
            m,
            rng.uniform(-4, 4),
            rng.uniform(0.57, 3.3),
            180 * (i % 2) + rng.uniform(-69, 69),
            rng.uniform(-12, 6),
            fovs[i % 7],
        )

    def point(m):
        return np.column_stack([np.interp(m, drive[:, 4], drive[:, i]) for i in [1, 2]])

    stations = np.arange(20, 13575, 1.0)
    a = point(stations) - point(stations - 15)
    b = point(stations + 15) - point(stations)
    turn = np.arctan2(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0], (a * b).sum(1))
    banned = np.zeros(len(stations), bool)
    n = 0
    for i in np.argsort(-np.abs(turn), kind="stable"):
        if banned[i]:
            continue
        banned[max(0, i - 19) : i + 20] = True
        for direction in [0, 180]:
            # XY path turns counter-clockwise to the left. Viewer lateral is right-positive.
            add(
                "inside",
                stations[i] + rng.uniform(-1.8, 1.8),
                -np.sign(turn[i]) * rng.uniform(2.73, 3.98),
                rng.uniform(0.65, 2.72),
                direction + rng.uniform(-38, 38),
                rng.uniform(-10, 2),
                rng.choice(fovs),
            )
        n += 1
        if n == 256:
            break
    h.require(n == 256, "Not enough independent curve offsets")

    # Stream centre stays at the start of each group until the 12 m refresh.
    for i, band in enumerate(rng.choice(np.arange(6, 275), 40, replace=False)):
        centre = float(np.interp(band * 50 + 25, drive[:, 0], drive[:, 4]))
        lat, height = rng.uniform(-3.8, 3.8), rng.uniform(0.65, 2.45)
        yaw, pitch, fov = (
            180 * (i % 2) + rng.uniform(-42, 42),
            rng.uniform(-10, 3),
            rng.choice(fovs),
        )
        anchor = len(samples)
        for k in range(8):
            add(
                "moving",
                centre + (k - 3.5) * 1.18 * (1 - 2 * (i % 2)),
                lat,
                height,
                yaw,
                pitch,
                fov,
                anchor,
            )
    return samples


def masks_for(poses, boxes, old, v2, v3):
    """Real camera bands with near distance from the last cached stream centre."""
    bands, dist = depth.ranges(poses, boxes)
    for i, p in enumerate(poses):
        j = p["prior"]
        if j is None:
            continue
        separation = np.linalg.norm(np.subtract(p["eye"][:2], poses[j]["eye"][:2]))
        if separation <= 12:
            dist[i] = dist[j]
    regions = np.empty((len(poses), 3, len(boxes), 16), "<u2")
    regions[:, 0] = np.where(old[bands, :, None], 65535, 0)
    regions[:, 1] = v2[bands]
    regions[:, 2] = v3[bands]
    regions[
        (dist[:, None, :] <= h.OLD_END) | ((dist[:, None, :] <= 1260) & regions.any(3))
    ] = 65535
    h.require(not (regions[:, 1] & ~regions[:, 2]).any(), "Missing V2 surface group")
    return regions


def audit(folder, base, study, seed=6202601):
    scene, tiles, _, drive = h.registered()
    _, old = depth.old_plan(tiles)
    v2 = trial.inputs(base, tiles)
    h.require(sha(folder / trial.FILE) == CANDIDATE, "Unregistered candidate")
    v3 = depth.decode(json.loads((folder / trial.FILE).read_bytes()), tiles)
    study.mkdir(parents=True, exist_ok=False)
    (study / "requests.json").write_bytes(json.dumps(requests(drive, seed)).encode())
    poses = json.loads(
        subprocess.check_output(
            ["node", "--input-type=module", "-e", POSES, str(study / "requests.json")],
            input=h.trace.packet(scene["drive"]),
        )
    )
    (study / "poses.json").write_bytes(json.dumps(poses).encode())
    raster.cameras(study / "poses.bin", poses)
    boxes = np.array([t["box"] for t in tiles])
    masks_for(poses, boxes, old, v2, v3).tofile(study / "masks.bin")
    (study / "Compare.csproj").write_text(raster.PROJECT, encoding="utf8")
    (study / "Compare.cs").write_text(compare_source(), encoding="utf8")
    raster.run(
        study,
        [
            "build",
            "Compare.csproj",
            "-c",
            "Release",
            "-o",
            "out",
            "-m:1",
            "-p:UseSharedCompilation=false",
            "--nologo",
        ],
    )
    raster.run(
        study,
        [
            "out/Compare.dll",
            (base / "world.bin").resolve(),
            "poses.bin",
            "pixels.bin",
            "masks.bin",
        ],
    )
    counts = np.fromfile(study / "pixels.bin", "<i4").reshape(len(poses), len(METRICS))
    h.require(
        (counts >= 0).all() and (counts[:, 0] > 0).all(), "Blank or invalid render"
    )
    groups = np.array([p["group"] for p in poses])
    detail = {}
    for group in ("all", "strata", "inside", "moving"):
        x = counts if group == "all" else counts[groups == group]
        detail[group] = {
            key: {
                "pixels": int(c.sum()),
                "poses": int(np.count_nonzero(c)),
                "peak": int(c.max()),
            }
            for key, c in zip(METRICS, x.T, strict=True)
        }
    failures = (counts[:, [5, 6, 12, 13]] > 0).any(1)
    report = {
        "candidate": CANDIDATE,
        "seed": seed,
        "n": len(poses),
        "camera_digest": sha(study / "poses.bin"),
        "coverage_digest": sha(study / "pixels.bin"),
        "failures": np.flatnonzero(failures).tolist(),
        "results": detail,
    }
    (study / "review.json").write_bytes((json.dumps(report, indent=2) + "\n").encode())
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("label")
    parser.add_argument("--base", default="depth02")
    parser.add_argument("--seed", type=int, default=6202601)
    args = parser.parse_args()
    folder = trial.study_folder(args.label)
    result = audit(
        folder, trial.study_folder(args.base), folder / f"moving-{args.seed}", args.seed
    )
    print(result["results"]["all"])
    h.require(not result["failures"], "Terrain regression in moving holdout")

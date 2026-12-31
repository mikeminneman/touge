"""Neutral CPU check for additions without altering the registered drive.

Use the same old camera, triangles, alpha masks and LOD choice on either
side of the comparison. Test all new layers at each previously clear road
pixel. Compare the same reference ground samples regardless of masking.
"""

import json
import os
import shutil
import subprocess

import numpy as np

from integrations import growth_audit_civil as civil
from integrations import growth_audit_evidence as evidence
from integrations import growth_audit_plants as plants
from integrations import growth_audit_probe as probe
from integrations import growth_audit_road as road
from integrations import growth_audit_view as view
from integrations import sector_c_sites as sample
from touge.acr import _require
from touge.project import sha

src = sample.src
TRIAL = "479d8256c706076904cec2039d2b98362c2c3d00a341ea338f5ee36f310f6c0c"
BASE = {
    "v7": (
        "e533a0d75204b26f587b33364c5f31d8355e42018f2961b2b6c849eb28b6b728",
        "9c33147cf8531127dde1933cb9a76fb84362a18a632551433ea2af64a8732930",
    ),
    "v9-paired": (
        "7b987474ad69a4bec1d7e15d07d3e34cdf31d32f6c8d85747d84b45aca6f03e5",
        "37894c92f39c169557eb5f0add4926f48c69fbab312e9857ee52ad1b72ac95d2",
    ),
}


def instrument():
    camera = road.camera()
    baseline = view.CAMERA
    gather = baseline[
        baseline.index("        probe=Read<Q>") : baseline.index(
            "        using var receipt"
        )
    ]
    gather = gather.replace('var route=Read<Station>(Input+"/axis.bin");', "")
    gather += "        var pairedGround=new RaySample[probe.Length];\n"
    take = baseline[
        baseline.index("            int limit=Math.Min") : baseline.index(
            '        }\n        Write(Work+"/view.bin"'
        )
    ]
    take = take.replace(
        "                else ray.Exposed|=bit;",
        """                else ray.Exposed|=bit;
                ref RaySample added=ref pairedGround[k];added.Seen|=bit;
                if(blades[i]>0||hit[i])added.Plant|=bit;
                else added.Exposed|=bit;""",
    )
    _require("ref RaySample added" in take, "Changed camera counters")
    for mark, replacement in [
        (
            "        foreach(int n in locate){",
            gather + "        foreach(int n in locate){",
        ),
        (
            "            foreach(var pair in contacts){",
            take + "            foreach(var pair in contacts){",
        ),
        (
            "        }\n    }\n}\n",
            """        }
        Write(Work+"/reference.bin",data);
        Write(Work+"/combined.bin",pairedGround);
    }
}
""",
        ),
    ]:
        _require(camera.count(mark) == 1, "Camera interface drift")
        camera = camera.replace(mark, replacement)
    return probe.CORE + camera


def run(folder, *args):
    env = dict(
        os.environ,
        DOTNET_ROOT=str(probe.SDK.parent),
        DOTNET_PROCESSOR_COUNT="1",
        DOTNET_CLI_HOME=str((folder / "home").resolve()),
        DOTNET_CLI_TELEMETRY_OPTOUT="1",
        DOTNET_NOLOGO="1",
        DOTNET_SKIP_FIRST_TIME_EXPERIENCE="1",
    )
    subprocess.run(
        [str(probe.SDK), *map(str, args)], cwd=folder.resolve(), env=env, check=True
    )


def window(axis, area):
    timed = axis[:, 2]
    here = np.flatnonzero((timed >= area[0]) & (timed < area[1]))
    # Preserve the registered 125-station sweep overlap exactly.
    n = np.arange(0, len(axis) - 1, 5, dtype="<i4")
    selected = n[(n >= here.min() - 125) & (n <= here.max() + 125)]
    return selected, here


def metrics(a, b):
    _require(np.array_equal(a["seen"], b["seen"]), "Changed camera denominator")
    _require(
        np.all((b["plant"] & a["plant"]) == a["plant"])
        and np.all((a["exposed"] & b["exposed"]) == b["exposed"]),
        "Changed earlier cover",
    )
    out = {}
    for field, band in [("all", 7), ("0-25", 1), ("25-60", 2), ("60-100", 4)]:
        seen = (a["seen"] & band) > 0
        misses = [int((seen & ((r["plant"] & band) == 0)).sum()) for r in (a, b)]
        gaps = [int((seen & ((r["exposed"] & band) > 0)).sum()) for r in (a, b)]
        out[field] = [int(seen.sum()), *misses, *gaps]
    return out


def compare(work, baseline, axis, selected, here, identities):
    real = src.ROOT / baseline
    frames = np.loadtxt(work / "frames.csv", delimiter=",", skiprows=1, dtype=int)
    old = np.loadtxt(real / "drive.csv", delimiter=",", skiprows=1)
    _require(
        np.array_equal(frames[:, 0], selected)
        and np.array_equal(frames[:, [1, 3, 4]], old[selected // 5][:, [3, 4, 5]]),
        "Changed existing road view",
    )
    hits = np.fromfile(work / "hits.bin", road.HIT)
    s = hits["station"]
    ids = hits["id"]
    distances = np.linalg.norm(hits["xyz"] - axis[s, 3:6] - [0, 0, 1.33], axis=1)
    unique = np.unique(36864 * s.astype(np.int64) + hits["pixel"])
    _require(
        len(unique) == int((frames[:, 5] - frames[:, 4]).sum()), "Lost a pavement pixel"
    )
    block = np.unique(ids[distances <= 40.001])
    parents = evidence.mapped(real / "view.bin", evidence.VIEW)[here]
    a = evidence.mapped(work / "reference.bin", evidence.VIEW)[here].reshape(-1, 128)
    b = evidence.mapped(work / "combined.bin", evidence.VIEW)[here].reshape(-1, 128)
    _require(np.array_equal(a, parents.reshape(-1, 128)), "Changed reference samples")
    _require(sha(src.SOURCE / "trial.npy") == TRIAL, "Changed fixed eligibility masks")
    eligible = np.load(src.SOURCE / "trial.npy", mmap_mode="r")[here].reshape(
        -1, 128
    ) == civil.TRIAL.index("candidate")
    parts = {}
    candidates = {}
    offset = 0.25 + 0.5 * (np.arange(128) % 64)
    for label, side in [("left", np.arange(128) < 64), ("right", np.arange(128) >= 64)]:
        for start, end in zip((0, 1, 4, 8, 16), (1, 4, 8, 16, 32), strict=True):
            inside = side & (offset >= start) & (offset < end)
            key = f"{label}_{start}_{end}"
            parts[key] = metrics(a[:, inside], b[:, inside])["all"]
            allowed = eligible & inside[None, :]
            candidates[key] = metrics(a[allowed], b[allowed])["all"]
    inside = np.isin(selected, here)
    additional = frames[inside, 2] - frames[inside, 1]
    return {
        "old_cards": BASE[baseline][0],
        "old_drive": BASE[baseline][1],
        "frames": int(inside.sum()),
        "with_overlap": len(selected),
        "new_pavement_pixels": len(unique),
        "new_pavement_within_40m": int((distances <= 40.001).sum()),
        "closest_road_loss_m": float(distances.min()) if len(distances) else None,
        "conflicts": [identities[i] for i in block],
        "frames_changed": int((additional > 0).sum()),
        "additional_card_pixels": int(additional.sum()),
        "peak_gain": [
            float(axis[selected[inside][additional.argmax()], 2]),
            int(additional.max()),
        ],
        "columns": [
            "seen",
            "never_masked_before",
            "never_masked_after",
            "ever_exposed_before",
            "ever_exposed_after",
        ],
        "depth": metrics(a, b),
        "bands": parts,
        "candidate_depth": metrics(a[eligible], b[eligible]),
        "candidate_bands": candidates,
    }


def replay(folder):
    lab = folder / "camera"
    lab.mkdir(parents=True, exist_ok=True)
    path = folder / "plants.jsonl"
    plants_check = plants.additions(lab, [path])
    _require(
        plants_check["beyond_declared_radius"]
        == plants_check["beyond_declared_top"]
        == 0,
        "Unexpected authored volumes",
    )
    for name in ("axis.npy", "surface.bin", "samples.bin", "mesh.bin"):
        _require(
            sha(src.SOURCE / name) == sample.DIGEST["source/" + name], "Changed " + name
        )
    identities = [json.loads(ln)[0] for ln in path.read_bytes().splitlines()]
    (lab / "Census.csproj").write_text(road.PROJECT, encoding="utf8")
    (lab / "Census.cs").write_text(instrument(), encoding="utf8")
    run(
        lab,
        "build",
        "Census.csproj",
        "-c",
        "Release",
        "-o",
        "out",
        "-m:1",
        "-p:UseSharedCompilation=false",
        "--nologo",
    )
    axis = np.load(src.SOURCE / "axis.npy")
    selected, here = window(axis, sample.AREA)
    proof = {
        "plant_sha256": sha(path),
        "probe": sha(lab / "Census.cs"),
        "measurements": plants_check,
    }
    for case, (roots, drive) in BASE.items():
        work = lab / case
        real = src.ROOT / case
        work.mkdir(exist_ok=True)
        _require(
            sha(real / "cards.bin") == roots
            and sha(real / "drive.csv") == drive
            and sha(real / "view.bin") == sample.DIGEST[case + "/view.bin"],
            "Changed baseline",
        )
        for family in ("hedge", "mat"):
            for suffix in (".bin", "-radii.bin", "-alpha.bin"):
                name = family + suffix
                _require(sha(real / name) == sha(lab / name), "Changed " + name)
                shutil.copyfile(lab / name, work / name)
        shutil.copyfile(real / "cards.bin", work / "cards.bin")
        shutil.copyfile(lab / "cards.bin", work / "supplement.bin")
        selected.tofile(work / "selected.bin")
        run(lab, "out/Census.dll", src.SOURCE.resolve(), work.resolve(), "views")
        proof[case] = compare(work, case, axis, selected, here, identities)
        print(case, proof[case], flush=True)
    (folder / "camera.json").write_text(
        json.dumps(proof, indent=2) + "\n", encoding="utf8"
    )
    return proof


if __name__ == "__main__":
    replay(sample.HOME / "revision")

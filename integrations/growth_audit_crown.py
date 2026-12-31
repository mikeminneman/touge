"""Separate Minami ray study. No altered placement or master thresholds."""

import csv
import json
import shutil

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_audit_probe as probe
from integrations import growth_audit_sight as sight
from integrations import growth_audit_source as src
from integrations import growth_audit_summit as peak
from touge.acr import _require
from touge.project import sha

MESHES = {
    "ground": "164bcc2310b87b8a645e7b7457abf3b82551b574d7504dbc914313d70da668a4",
    "vista": "893a3a2ae9841cb9a886df7ee4bd19896eee61e706ca31e96c04b549b9ca1443",
    "road": "2e4a10dab2ecfe2f4df3f82aa5efb456a580e1bb11a5e8d218d85e819b151b82",
}
WIDE = np.arange(-2, 2.01, 0.25)
FACES = np.dtype(
    [
        ("ray", "<i4"),
        ("slot", "<i4"),
        ("face", "<i4"),
        ("lo", "<f8"),
        ("hi", "<f8"),
        ("z0", "<f8"),
        ("z1", "<f8"),
    ]
)


def code():
    """Instrument origin-specific ascents and intervals on disposable source."""
    base = peak.SUMMIT
    before = base[: base.index("    static List<Interval> Union()")]
    after = base[base.index("    static void ClassifyAll") :]
    mark = "        if(Math.Max(z0,z1)>highest){"
    _require(before.count(mark) == 1, "Changed ray registration")
    before = before.replace(
        mark,
        r"""
        if(Math.Max(z0,z1)>=0){
            file.Write(key);file.Write(t.Id);file.Write(t.FaceId);
            file.Write(lo);file.Write(hi);file.Write(z0);file.Write(z1);
        }
"""
        + mark,
    )
    after = after[: after.index("        var result=new Crossings")]
    return (
        before
        + r"""
    static BinaryWriter file;
    static int key;
"""
        + after
        + r"""
        using var emit=new BinaryWriter(File.Create(Work+"/"+name+"-spans.bin"));
        file=emit;
        for(key=0;key<rays.Length;key++){
            var ray=rays[key];
            double u=ray.A-ray.X,v=ray.B-ray.Y;
            double length=Math.Sqrt(u*u+v*v),pitch=(ray.C-ray.Z)/length;
            u/=length;v/=length;
            var p=new Sweep(ray.X,ray.Y,ray.Z,u,v,pitch);
            first=1e9;highest=-1e9;spans.Clear();
            Visit(p,tree,.25,Math.Min(length,limit));
        }
    }
    static partial void Summit(){
        ClassifyAll("ground",5000);ClassifyAll("road",5000);ClassifyAll("vista",5000);
    }
}
"""
    )


def area(study, road):
    """Select supplemental footprints touching the registered left probes."""
    from integrations.growth_audit_evidence import SHAPE

    q = np.fromfile(src.SOURCE / "samples.bin", "<f4").reshape(*SHAPE, 2)
    axis = np.load(src.SOURCE / "axis.npy")
    k = (axis[:, 2] >= 11250) & (axis[:, 2] < 11275)
    roots = np.fromfile(study / "bounds.bin", "<f8").reshape(-1, 5)
    ids = [
        r["id"]
        for r in csv.DictReader((study / "habitat-ids.csv").read_text().splitlines())
    ]
    hold = {
        r["id"]
        for r in csv.DictReader((road / "screen40.csv").read_text().splitlines())
    }
    hold |= {
        r["id"]
        for r in csv.DictReader((road / "blockers.csv").read_text().splitlines())
        if float(r["range_m"]) <= 40
    }
    keep = np.array([v not in hold for v in ids])
    outer = cKDTree(q[k, 0, 16:32].reshape(-1, 2)).query(roots[:, :2])[0] <= roots[:, 4]
    inner = cKDTree(q[k, 0, :16].reshape(-1, 2)).query(roots[:, :2])[0] <= roots[:, 4]
    return roots, np.array(ids), inner, outer, keep


def keyset():
    file = src.SOURCE / "sight.bin"
    _require(sha(file) == peak.SIGHT_PIN, "Changed protected eyes")
    rays = np.fromfile(file, "<f8").reshape(-1, 2, 3)[:69960]
    roots, ids, inner, outer, keep = area(
        src.ROOT / "v7-supplement", src.ROOT / "road-visibility/v7"
    )
    k = np.flatnonzero((inner | outer) & keep)
    v = roots[k]
    i, j, near, exact = peak.contacts(rays, v[:, :2], v[:, 2], v[:, 3], v[:, 4])
    eyes = np.unique(j)
    return rays, eyes, ids, inner, outer, keep, k[i], j, near, exact


def sample(folder):
    folder.mkdir(exist_ok=False)
    rays, idx, *_ = keyset()
    data = rays[idx]
    direction = data[:, 1, :2] - data[:, 0, :2]
    lateral = direction[:, ::-1] * [-1, 1] / np.linalg.norm(direction, axis=1)[:, None]
    q = np.repeat(data[:, None, :, :], len(WIDE), axis=1)
    q[:, :, :, :2] += lateral[:, None, None, :] * WIDE[None, :, None, None]
    q.astype("<f8").tofile(folder / "sight.bin")
    for k, pin in MESHES.items():
        file = peak.ROOT / (k + ".bin")
        _require(sha(file) == pin, "Changed terrain layer")
        shutil.copyfile(file, folder / file.name)
    (folder / "Census.csproj").write_text(probe.PROJECT)
    (folder / "Census.cs").write_text(probe.CORE + sight.SIGHT + code())
    probe._run(
        [
            "build",
            folder.name + "/Census.csproj",
            "-c",
            "Release",
            "-o",
            folder.name + "/out",
            "-m:1",
            "-p:UseSharedCompilation=false",
            "--nologo",
        ]
    )
    probe._run(
        [
            (folder / "out/Census.dll").resolve(),
            folder.resolve(),
            folder.resolve(),
            "summit",
        ]
    )


def union(order):
    """Merge exact support intervals on one ray, without crossing real holes."""
    result = []
    for a, b in sorted(order):
        if b <= a:
            continue
        if not result or a > result[-1][1] + 1e-6:
            result.append((a, b))
        else:
            result[-1] = (result[-1][0], max(result[-1][1], b))
    return result


def shared(lists):
    """Return only intervals jointly supported across every sampled offset."""
    spans = lists[0]
    for item in lists[1:]:
        spans = [
            (max(a, u), min(b, v))
            for a, b in spans
            for u, v in item
            if min(b, v) > max(a, u)
        ]
    return spans


def spans(a, threshold, n):
    """Ascending crossings followed by actual above-line support."""
    first = np.full(n, 1e9)
    hit = a[(a["z0"] <= threshold) & (a["z1"] >= threshold) & (a["z0"] < a["z1"])]
    distance = hit["lo"] + (hit["hi"] - hit["lo"]) * (threshold - hit["z0"]) / (
        hit["z1"] - hit["z0"]
    )
    np.minimum.at(first, hit["ray"], distance)
    keep = a[(np.maximum(a["z0"], a["z1"]) >= threshold) & (a["hi"] > 6)]
    z0, z1 = keep["z0"], keep["z1"]
    x = keep["lo"] + (keep["hi"] - keep["lo"]) * (threshold - z0) / np.where(
        z0 == z1, 1, z1 - z0
    )
    low = np.maximum(
        np.maximum(np.where(z0 < threshold, x, keep["lo"]), first[keep["ray"]]), 6
    )
    high = np.where(z1 < threshold, x, keep["hi"])
    group = [[] for _ in range(n)]
    for k, l, h in zip(keep["ray"], low, high, strict=True):
        if h > l:
            group[k].append((l, h))
    return first, [union(g) for g in group]


def profile(records, idx, threshold):
    a = np.concatenate(records)
    size = len(idx) * len(WIDE)
    first, ranges = spans(a, threshold, size)
    common = []
    for step in range(0, size, len(WIDE)):
        lens = slice(step, step + len(WIDE))
        cuts = shared(ranges[lens])
        proof = max(cuts, key=lambda t: t[1] - t[0], default=(0, 0))
        minimum = min(
            (max((y - x for x, y in pair), default=0) for pair in ranges[lens]),
            default=0,
        )
        common.append((*proof, minimum))
    return first.reshape(len(idx), -1), np.array(common)


def report(folder):
    """Original flags are retained, including existing site and road exclusions."""
    _rays, idx, names, inner, outer, _keep, i, j, _near, _exact = keyset()
    _require(idx.tolist() == list(range(57670, 57805)), "Changed Minami contact set")
    records = [np.fromfile(folder / (part + "-spans.bin"), FACES) for part in MESHES]
    size = len(idx) * len(WIDE)
    old = (peak.crossing("ground")["start"][idx] < 0) & (
        peak.crossing("vista")["start"][idx] < 0
    )
    first, proof = profile(records, idx, 0.5)
    enough = (proof[:, 1] - proof[:, 0] >= 10) & (first < 1e9).all(1)
    initial = [spans(a, 0, size)[0].reshape(len(idx), -1) for a in records]
    for tag, prior in zip(MESHES, initial, strict=True):
        center = np.where(prior[:, 8] == 1e9, -1, prior[:, 8])
        _require(
            np.max(abs(center - peak.crossing(tag)["first"][idx])) < 1e-6,
            "Original ray drift",
        )
    with (folder / "profiles.csv").open("w", encoding="utf8", newline="") as fd:
        w = csv.writer(fd)
        w.writerow(
            (
                "eye",
                "original_weak",
                "offset",
                "ground_first",
                "vista_first",
                "road_first",
                "raised_first",
                "common_from",
                "common_to",
                "enough",
            )
        )
        for k, eye in enumerate(idx):
            for col, lateral in enumerate(WIDE):
                distances = [layer[k, col] for layer in initial + [first]]
                w.writerow(
                    (
                        eye,
                        int(old[k]),
                        lateral,
                        *[float(v) if v < 1e9 else "" for v in distances],
                        *proof[k, :2],
                        int(enough[k]),
                    )
                )
    bad = np.unique(i[~enough[np.searchsorted(idx, j)]])
    eligible = np.unique(i)
    qualified = eligible[~np.isin(eligible, bad)]
    default = src.WORK / "growth/v8/optional.jsonl"
    _require(
        sha(default)
        == "88d237fdfe796b7fd4761e994fb46b4caff051bdb835e0b2287e8105a8507822",
        "Changed V8",
    )
    prior = {json.loads(line)[0] for line in default.read_bytes().splitlines()}
    add = [u for u in qualified if names[u] not in prior]
    file = folder / "option.csv"
    with file.open("w", encoding="utf8", newline="") as fd:
        w = csv.writer(fd)
        w.writerow(("id", "v7_optional_row", "inner_8", "outer_16"))
        for u in add:
            w.writerow((names[u], int(u) + 1, int(inner[u]), int(outer[u])))
    _require(
        sha(file) == "6126e0da453613f31ae351bb106b5853536c02dbdebd2dfded0b3fa423a83141",
        "Unexpected local study",
    )
    print("Minami only", len(add), sha(file))


if __name__ == "__main__":
    import argparse

    from integrations.growth_audit import name

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder")
    target = name(parser.parse_args().folder)
    sample(target)
    report(target)

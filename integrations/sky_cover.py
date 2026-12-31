"""Inspect Cover contacts, static atlas bands and optional private camera triples."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt

from integrations import sky_cover_view as view
from integrations import sky_meadow
from touge.acr import _require
from touge.project import sha

LAB = view.LAB
SHADER = "73faa7ba819b1a9b294e65df86570f35d9c1eb8f59d8fd2d921c8faf6ce0e701"
DATA = "ef75d408a19f4667a41f73b27eb86123d391fb97645278026d8679cf62d804b4"
BOXES = {
    8968: [
        (585, 238, 625, 259),
        (626, 253, 670, 275),
        (765, 285, 822, 314),
        (815, 280, 896, 320),
    ],
    8100: [(110, 385, 134, 397)],
    10000: [(230, 435, 257, 448)],
    11800: [(845, 344, 888, 367)],
    8971: [(744, 240, 814, 272)],
    9750: [(779, 253, 863, 266), (736, 252, 773, 261), (309, 240, 333, 245)],
    10450: [(210, 186, 248, 237), (508, 221, 555, 269), (545, 238, 568, 264)],
    "9750-far": [(245, 236, 277, 243), (208, 234, 242, 240)],
}


def registered():
    digest = hashlib.sha256()
    paths = ["samples.bin", "feet.bin"]
    paths.extend(f"{m}.{suffix}" for m in BOXES for suffix in ("id", "gap", "uv"))
    for name in paths:
        digest.update((LAB / name).read_bytes())
    _require(digest.hexdigest() == DATA, "Changed contact or eye data")
    for name in ("stems", "baseline", "alpha"):
        _require(
            sha(LAB / f"{name}.bin") == view.sky_feather_view.INPUTS[name],
            "Stale plant reference",
        )
    _require(sha(Path("site/sky-cover.mjs")) == SHADER, "Different Cover treatment")


def basal_vertices(source):
    levels = []
    for _ in range(3):
        n, faces = np.fromfile(source, "<i4", 2)
        v = np.fromfile(source, "<f4", n * 5).reshape(n, 5)
        ix = np.fromfile(source, "<i4", faces * 3)
        _require(len(ix) == faces * 3 and set(ix) == set(range(n)), "Broken Cover mesh")
        feet = set(map(tuple, v[v[:, 2] < 0]))
        _require(not levels or feet <= levels[0], "New basal vertex")
        levels.append(feet)
    return [len(p) for p in levels]


def contacts(stems, feet):
    ids = feet[:, 0].copy().view("<i4")
    _require(
        feet.shape[1] == 18 and np.array_equal(ids, np.flatnonzero(stems[:, 0] == 0)),
        "Missing or shifted Cover roots",
    )
    gaps = feet[:, 2:]
    _require(
        np.isfinite(gaps).all() and float(gaps.max()) < 0, "Missing or exposed contact"
    )
    active = stems[ids, 13] >= 0
    return {
        "roots": len(feet),
        "base_samples": gaps.size,
        "nearest_mm": round(-float(gaps.max()) * 1000, 2),
        "eligible": int(active.sum()),
        "eligible_nearest_mm": round(-float(gaps[active].max()) * 1000, 2)
        if active.any()
        else None,
    }


def alpha(opacity, strength):
    return np.where(
        (strength <= 0) | (opacity <= 0.166),
        opacity,
        np.minimum(opacity, 0.265 - 0.099 * strength),
    )


def opacity_check():
    values = np.arange(256, dtype=float) / 255
    old = values[None, :]
    new = alpha(old, np.linspace(0, 1, 513)[:, None])
    _require(
        np.all(new <= old)
        and np.all((new >= 0.155) == (old >= 0.155))
        and np.all((new >= 0.10) == (old >= 0.10)),
        "Changed binary coverage",
    )
    atlas = np.fromfile(LAB / "alpha.bin", "u1").reshape(1024, 1024)
    local = atlas.reshape(2, 512, 2, 512).transpose(0, 2, 1, 3)
    return {
        "pairs": new.size,
        "low_coverage": (local[:, :, 358:, :] >= 40).mean((2, 3)).round(4).tolist(),
        "upper_coverage": (local[:, :, :154, :] >= 40).mean((2, 3)).round(4).tolist(),
    }


def cameras(m, stems, feet):
    timed = int(str(m).split("-")[0])
    index = next(i for i, p in enumerate(view.POSES) if timed == p[0])
    eye = np.fromfile(LAB / "samples.bin", "<f4").reshape(-1, 17)[index, 3:6]
    owner = np.fromfile(LAB / f"{m}.id", "<i4").reshape(564, 1002)
    rise = np.fromfile(LAB / f"{m}.gap", "<f4").reshape(owner.shape)
    uv = np.fromfile(LAB / f"{m}.uv", "<f4").reshape(*owner.shape, 2)
    rows = feet[:, 0].copy().view("<i4")
    main = owner > 0
    active = main.copy()
    active[main] = stems[owner[main] - 1, 13] >= 0
    _require(np.isfinite(rise[main]).all(), "Ambiguous sample ground")
    contact = active & ((2 * uv[:, :, 1]) % 1 > 0.70)
    result = {
        "cover": int(main.sum()),
        "active": int(active.sum()),
        "blades": int((owner == -100).sum()),
        "samples": [],
    }
    areas = {"all": {"uncovered": owner == 0, "old_sheath": contact}}
    for x, y, x1, y1 in BOXES[m]:
        window = np.zeros_like(main)
        window[y:y1, x:x1] = True
        selected = window & active
        ids, count = np.unique(owner[selected] - 1, return_counts=True)
        _require(len(ids) > 0, "No Cover in sample")
        k = ids[np.argmax(count)]
        lead = window & (owner == k + 1)
        offset = np.searchsorted(rows, k)
        _require(rows[offset] == k, "Unknown root")
        result["samples"].append(
            {
                "box": [x, y, x1, y1],
                "row": int(k),
                "pixels": int(lead.sum()),
                "distance_m": round(float(np.linalg.norm(stems[k, 1:4] - eye)), 3),
                "nearest_base_mm": round(-1000 * float(feet[offset, 2:].max()), 2),
                "visible_min_mm": round(1000 * float(rise[lead].min()), 2),
            }
        )
        areas[str(x)] = {
            "uncovered": window & (owner == 0),
            "old_sheath": window & contact,
            "upper": selected & ~contact,
            "blade": window & (owner == -100),
        }
    return result, areas


def load_series(folder, m):
    records = json.loads((folder / "stats.json").read_bytes())
    series = sorted((r for r in records if r["i"] == m), key=lambda v: v["j"])
    _require(
        [s["j"] for s in series] == list(range(7)),
        "Missing Cover states",
    )
    _require(
        all({**s, "j": 0} == series[0] for s in series),
        "Changed geometry budget",
    )
    images = [
        np.asarray(Image.open(folder / f"{s['j']}-{m}.png").convert("RGB"))
        for s in series
    ]
    _require(all(image.shape == (564, 1002, 3) for image in images), "Wrong frame size")
    _require(np.array_equal(images[0], images[6]), "Drift in repeated control")
    return images


def contrast(before, after, reference, target):
    """Same nearest stable non-plant pixel within 6 px, before and after.

    These are selected edges only. Reference can include another unmodelled
    layer. Values describe display contrast, not actual soil reflectance.
    """
    stable = np.all(before == after, axis=2)
    valid = stable & reference
    if not valid.any():
        return {"n": 0}
    distance, indices = distance_transform_edt(~valid, return_indices=True)
    chosen = target & ~stable & (distance <= 6.0)
    if not chosen.any():
        return {"n": 0}
    y = np.asarray([0.2126, 0.7152, 0.0722])
    other = before[tuple(indices[:, chosen])] @ y
    diff = np.array([frame[chosen] @ y - other for frame in (before, after)])
    return {
        "n": len(other),
        "signed": diff.mean(1).round(2).tolist(),
        "absolute": np.abs(diff).mean(1).round(2).tolist(),
    }


def photos(name, m, areas):
    folder = LAB.parent / name
    samples = load_series(folder, m)
    out = []
    for i in (0, 3):
        images = samples[i : i + 3]
        frames = {}
        for x, regions in areas.items():
            frames[x] = {}
            for key, region in regions.items():
                if not region.any():
                    continue
                frames[x][key] = {
                    "n": int(region.sum()),
                    "rgb": [
                        np.median(frame[region], axis=0).tolist() for frame in images
                    ],
                    "luma": [
                        round(
                            float((frame[region] @ [0.2126, 0.7152, 0.0722]).mean()), 2
                        )
                        for frame in images
                    ],
                }
        out.append(
            {
                "first": i,
                "contrast": contrast(
                    images[0],
                    images[1],
                    areas["all"]["uncovered"],
                    areas["all"]["old_sheath"],
                ),
                "whole": [
                    sky_meadow.colours(images[a], images[b], np.ones((564, 1002), bool))
                    for a, b in ((0, 1), (0, 2), (1, 2))
                ],
                "frames": frames,
            }
        )
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--paired",
        action="store_true",
        help="Read all seven controlled states in cover1l and cover1r",
    )
    args = parser.parse_args()
    registered()
    stems = np.memmap(LAB / "stems.bin", mode="r", dtype="<f4").reshape(-1, 16)
    feet = np.fromfile(LAB / "feet.bin", "<f4").reshape(-1, 18)
    with (LAB / "baseline.bin").open("rb") as source:
        levels = basal_vertices(source)
    data = {
        "contacts": contacts(stems, feet),
        "lod_bases": levels,
        "opacity": opacity_check(),
        "views": {},
    }
    for m in BOXES:
        summary, areas = cameras(m, stems, feet)
        if args.paired:
            timed = int(str(m).split("-")[0])
            name = "cover1l" if timed in (8100, 10000, 10450) else "cover1r"
            summary["folder"] = name
            summary["photos"] = photos(name, timed, areas)
        data["views"][m] = summary
    if args.paired:
        for name, n in (("cover1l", 9), ("cover1r", 11)):
            folder = LAB.parent / name
            poses = sorted(
                {row["i"] for row in json.loads((folder / "stats.json").read_bytes())}
            )
            _require(len(poses) == n, "Incomplete camera set")
            for m in poses:
                if m not in BOXES:
                    load_series(folder, m)
            data[name] = poses
    target = LAB / ("paired.json" if args.paired else "report.json")
    target.write_text(
        json.dumps(data, indent=2, allow_nan=False) + "\n",
        encoding="utf8",
        newline="\n",
    )
    print(data["contacts"], data["opacity"], sha(target))


if __name__ == "__main__":
    main()

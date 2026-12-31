"""Compare the local vegetation experiment to survey windows and drive01.

One camera census uses visible pixels. The field survey uses plan locations
2–25 m ahead and 0–12 m outside the measured road edge. Never equate the
two denominators. Aerial colour gives context, not a reflectance calibration.
"""

import argparse
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import binary_erosion

from integrations import sky_meadow_view as review
from integrations.sky_tufts import wind
from touge import survey
from touge.acr import _require
from touge.project import sha

LAB = review.LAB
FIELDS = LAB.parents[1] / "growth-audit/source"
CACHE = {
    "axis.npy": "ada16b6788539fc867c73065e26a4f7fd09e6da2d8b678ff1bd5d202c94e9958",
    "civil.npy": "d21d25ebf62c2c3ebbf0bdef638b26947788b47c17a566c3628f48eb6a748169",
    "civil.json": "088a0d39d2d7d6e53394bfba41c74940d92015f9ec3c9f235469d304273d4b06",
    "evidence.npy": "c5fe581e7c3ba4f2ffdc70e6368dede550ec03d909c29bb57e3631c34c2a2a6a",
    "trial.npy": "479d8256c706076904cec2039d2b98362c2c3d00a341ea338f5ee36f310f6c0c",
    "samples.bin": "8868bb6c64084aaa52b87984144c0f5002517668bcb046153d4662b7a8c23892",
}
IMAGES = {
    "08MF7098": "1668f838e16e9b1888c61ac84aeed1b6124aeecf165eb5f8a222d0fa43d2c025",
    "08MF8008": "5c97a51a742bd55d48f08fd95bf48a8c387c9310ffd9db31a64cbe487790fc2a",
    "08MF8018": "a5d8358fb0e35a6b983aa7b9485ed2d87d055872c4f14c96f8b1313b79b28b4c",
    "08MF9100": "1a796f0a6112eb4194762ff5f7aac3d2053d508d461578aa8d36e0b4c0f38bb8",
    "08MF9130": "667799f3d3d1ef6cea2a437cc9dfa58be6d427162bd206c2498ece19d769ce56",
    "08MF9141": "e0ac70435652bb94982c196975349fdc5c825a7e554278f3d98014d1f37f471f",
    "08MF9150": "b8fb61ef54dc06aeba2a790ca976e02f4edc0659bfb1fc79c4c482318da9f59c",
    "08MF9151": "ca050ca09e130fa29141d8f28b18574c387e0c46fbe92479e5a3d9e4a39fb88e",
    "08MF9162": "91a2d8491b8110ee318c34fc85321c877070f2db27a4ea68aaddbdf4024290e0",
    "08MF9173": "f74bb3fa08afaa1bf66fbc53b42ce39e6099dd6e775fc4166e6fa10c89538d07",
    "08MF9183": "44b65a37d271abd5a8d75c9d1225c65a6dcbce26bdc6fe5315fac180a1564958",
    "08MF9194": "208114b250f39ed473623ffef4958dc4d63e3a13b2b3704367217c4184c6006c",
    "08NF0116": "0d972cd6573e4ba3ac4f9b8fb632e5571ebca1c80ef6c0dfa272954aa8f6b267",
    "08NF0104": "ba90a461d931af2f547381bc7575c894b371c77b09f8d43bc75714ec1e1aae5c",
}
MODEL = "cf0e08b4aaa7a76116a988988c1ba4a52c5ebc1cbd9daaa847149c99e69b747e"
SHADER = "96446825988447d0624fc150f0816393e3e9644395444bacce274706f2a3d9cb"
IDS = tuple(range(8)) + (24, 25, 26, 27, 28)


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def area(xy):
    """Outer overlap reserve. The frame is local east and north in metres."""
    x, y = np.asarray(xy).T
    north = smooth(700, 780, -y) * (1 - smooth(2700, 2800, -y))
    bench = smooth(3100, 3168, x) * (1 - smooth(3420, 3500, x))
    return north + smooth(4750, 4830, -y) * (1 - bench)


def pattern(xy):
    wave = np.sin(
        np.asarray(xy) @ np.array([[0.129, 0.67, 1.593], [0.174, -0.253, 1.142]])
    )
    return wave @ np.array([0.54, 0.32, 0.14])


def context(samples):
    codes = np.asarray(
        [survey.sheet(int(x // 400), int(-y // 300)) for x, y in samples]
    )
    _require(set(codes) == set(IMAGES), "Changed meadow survey")
    rgb = np.empty((len(codes), 3), float)
    for code, digest in IMAGES.items():
        f = Path(f"data/raw/2019/LP/Ortho/08/{code[2:4]}/{code[4:6]}/{code}.zip")
        _require(sha(f) == digest, "Changed colour source " + code)
        same = codes == code
        rgb[same] = survey.orthophoto([f], samples[same])
    _require(np.isfinite(rgb).all(), "Invalid colour sample")
    return rgb


def field():
    for f, digest in CACHE.items():
        _require(sha(FIELDS / f) == digest, "Changed field " + f)
    _require(
        sha(wind.WEB / "index.json") == wind.PROFILE["index"],
        "Changed root registration",
    )
    origin = np.array(json.loads((wind.WEB / "index.json").read_bytes())["origin"][:2])
    axis, civil, trial, evidence = [
        np.load(FIELDS / (k + ".npy"), mmap_mode="r")
        for k in ("axis", "civil", "trial", "evidence")
    ]
    names = np.asarray(json.loads((FIELDS / "civil.json").read_bytes())["names"])
    points = np.memmap(FIELDS / "samples.bin", "<f4", mode="r", shape=(14007, 2, 64, 2))
    reserve = (
        (axis[:, 2] <= 700)
        | ((axis[:, 2] >= 4000) & (axis[:, 2] <= 7000))
        | ((axis[:, 2] >= 13050) & (axis[:, 2] <= 13200))
    )
    _require(not area(points[reserve].reshape(-1, 2)).any(), "Reserve reached")
    output = {}
    chunks = []
    for pose in review.POSES:
        m = int(pose[:-1])
        j = int(pose[-1] == "R")
        section = (axis[:, 2] >= m + 2) & (axis[:, 2] < m + 25)
        subset = civil[section, j, :24]
        signals = evidence[section, j, :24]["signals"]
        hold = subset["kind"] == 2
        turn = hold & np.isin(
            names[subset["hard"]], ["turnout", "mapped_parking", "lot_reserve"]
        )
        xyz = points[section, j, :24].reshape(-1, 2)
        chunks.append(xyz + origin)
        output[pose] = {
            "samples": int(signals.size),
            "civil": int(hold.sum()),
            "turnout": int(turn.sum()),
            "later_sight": int((trial[section, j, :24] == 4).sum()),
            "low_mid_high": [int(((signals & bit) > 0).sum()) for bit in (4, 8, 16)],
        }
    rgb = context(np.vstack(chunks))
    for row, values in zip(
        output.values(),
        np.split(rgb, np.cumsum(list(map(len, chunks)))[:-1]),
        strict=True,
    ):
        row["median_rgb8"] = np.median(values, axis=0).tolist()
        row["p10_p90"] = np.round(np.percentile(values.mean(1), [10, 90]), 1).tolist()
        row["zero_rgb"] = int((values.max(1) == 0).sum())
    return output


def census():
    path = LAB / "probe/meadow.csv"
    _require(sha(path) == MODEL, "Unregistered model census")
    with path.open(encoding="utf8") as f:
        rows = {
            row["pose"]: {k: int(v) for k, v in row.items() if k != "pose"}
            for row in csv.DictReader(f)
        }
    _require(
        len(rows) == 384 and set(rows) == set(review.registered()), "Incomplete census"
    )
    ranked = {}
    for name, keys in (
        ("low", [26, 27, 28]),
        ("skirt", [26]),
        ("leaf", [27]),
        ("straw", [28]),
        ("bamboo", [24]),
        ("coppice", [25]),
    ):
        values = {k: sum(r["m" + str(i)] for i in keys) for k, r in rows.items()}
        ranked[name] = sorted(values.items(), key=lambda row: -row[1])[:5]
    selected = {}
    for name in review.POSES:
        raster = np.fromfile(LAB / "probe" / (name + ".bin"), "u1").reshape(360, 640)
        row = rows[name]
        _require(
            all(
                (raster == i + 1).sum() == row["m" + str(model)]
                for i, model in enumerate(IDS)
            ),
            "Changed model mask",
        )
        selected[name] = row
    return {
        "ranked": ranked,
        "poses": selected,
        "all": len(rows),
        "with_model": sum(v["owners"] > 0 for v in rows.values()),
    }


def clusters():
    """One edge-neighbour comparison over sampled actual mat and hedge roots."""
    from scipy.spatial import cKDTree

    meta = json.loads((wind.WEB / "index.json").read_bytes())
    result = {}
    for key, ids in (("mats", [26, 27, 28]), ("hedges", [24, 25])):
        chunks = []
        for packet in meta["proposal"]["cells"]:
            if packet["trees"]:
                continue
            rows = np.frombuffer(wind.packet(wind.WEB, packet), wind.INSTANCE)
            xy = rows["xyz"][:, :2]
            use = np.isin(rows["model"], ids) & (area(xy) == 1)
            chunks.append(xy[use])
        p = np.vstack(chunks).astype(float)
        val = pattern(p)
        tree = cKDTree(p)
        dist, match = tree.query(p, k=2)
        near = match[:, 1]
        ok = (dist[:, 1] > 0.001) & (dist[:, 1] < 1.5)
        result[key] = {
            "roots": len(p),
            "pairs": int(ok.sum()),
            "p10_p90": np.percentile(val, [10, 90]).round(4).tolist(),
            "median_gap": round(float(np.median(dist[ok, 1])), 3),
            "neighbour_r": round(float(np.corrcoef(val[ok], val[near[ok]])[0, 1]), 4),
        }
    return result


def colours(src, dst, mask):
    """Display-referred luma and two colour contrasts. No object inference."""
    _require(
        src.shape == dst.shape and src.shape[:2] == mask.shape and src.shape[2] == 3,
        "Mismatched frame",
    )
    first = src[mask].astype(float)
    second = dst[mask].astype(float)
    if not len(first):
        return {"n": 0}
    difference = np.abs(first - second).max(1)

    def stats(c):
        r, g, b = c.T
        y = 0.2126 * r + 0.7152 * g + 0.0722 * b
        return [
            round(float(v), 3)
            for v in (y.mean(), y.std(), (r - g).mean(), ((r + g) * 0.5 - b).mean())
        ]

    return {
        "n": len(first),
        "before": stats(first),
        "after": stats(second),
        "changed": int((difference > 0).sum()),
        "p95": round(float(np.percentile(difference, 95)), 1),
        "maximum": int(difference.max()),
    }


def paired(folder, side, variants):
    stats = json.loads((folder / "stats.json").read_bytes())
    poses = sorted({row["i"] for row in stats})
    result = {}
    for m in poses:
        states = sorted((r for r in stats if r["i"] == m), key=lambda r: r["j"])
        _require(
            [r["j"] for r in states] == list(range(variants))
            and all({**s, "j": 0} == states[0] for s in states),
            "Geometry budget changed",
        )
        images = [
            np.asarray(Image.open(folder / f"{j}-{m}.png").convert("RGB"))
            for j in range(variants)
        ]
        shape = images[0].shape[:2]
        _require(shape == (564, 1002), "Changed hardware dimensions")
        masks = {"frame": np.ones(shape, bool)}
        key = f"{m}{side}"
        if key in review.POSES:
            raster = np.fromfile(LAB / "probe" / (key + ".bin"), "u1").reshape(360, 640)
            y, x = [
                np.floor((np.arange(n) + 0.5) * old / n).astype(int)
                for n, old in zip(shape, raster.shape, strict=True)
            ]
            for group, indices in (
                ("hedge", [9, 10]),
                ("mat", [11, 12, 13]),
                ("short", [1, 3]),
            ):
                select = binary_erosion(np.isin(raster, indices), np.ones((3, 3), bool))
                masks[group] = select[y[:, None], x]
        result[key] = {}
        for k in range(0, variants, variants // 2):
            for i in range(k + 1, k + variants // 2):
                result[key][f"{k}to{i}"] = {
                    g: colours(images[k], images[i], mask) for g, mask in masks.items()
                }
                y, x = np.nonzero((images[k] != images[i]).any(2))
                result[key][f"{k}to{i}"]["frame"]["changed_box"] = (
                    [int(x.min()), int(y.min()), int(x.max()), int(y.max())]
                    if len(y)
                    else None
                )
            if variants == 6:
                result[key][f"{k + 1}to{k + 2}"] = {
                    g: colours(images[k + 1], images[k + 2], mask)
                    for g, mask in masks.items()
                }
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--paired", action="store_true")
    cli.add_argument(
        "--soft",
        action="store_true",
        help="Read the additional matched daylight and low-sun triples",
    )
    args = cli.parse_args()
    _require(sha(Path("site/sky-meadow.mjs")) == SHADER, "Changed meadow shader")
    result = {"census": census(), "survey": field(), "clusters": clusters()}
    if args.paired or args.soft:
        for name, side in (("meadow1", "L"), ("meadow1r", "R")):
            result[name] = paired(LAB.parent / name, side, 4)
    if args.soft:
        for name, side in (("meadow2", "L"), ("meadow2r", "R")):
            result[name] = paired(LAB.parent / name, side, 6)
    (LAB / "report.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n",
        encoding="utf8",
        newline="\n",
    )
    print(result["census"]["ranked"], result["clusters"])


if __name__ == "__main__":
    main()

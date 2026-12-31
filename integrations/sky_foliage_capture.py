"""Matched foliage-grade controls. Read-only analysis of private captures."""

import hashlib
import json

import numpy as np
from PIL import Image

from integrations import sky_foliage as grade
from scripts.ground_survey import require
from touge.project import sha

HOME = grade.tr.HOME.parent / "crowns1"
VIEWS = (5, 6, 7, 10, 12, 13, 15, 16)
CONDITIONS = ("original", "overhead", "low", "mist")
PIN = "02ce2e64f5236cc5d69ae39862d1e5897ddbcbe4e3a9f66a1225e9d2b4011f4e"
IMAGES = "d94bd394a3b20f59786e11e7d1d7124e3cc4b2d03bec4b0288e708187e8cd027"
FIRST = "0b7097785b44180da0a6ad8239436cf69d0ad47f1f815af6d8d4292184acd4f0"
SECOND_PIN = "2ee6c1d3437d4ba9705159953cb8eb6740b6e3e5c9fd6554dc51da051a59d1aa"
SECOND_IMAGES = "6cea17a646edcf81eb2fc65d66d1d3f5e02afce61a57e925f4874eea21fd2a1d"
SECOND_VIEWS = (6, 3410, 3430, 3440, 7, 12, 13, 15, 16)
SECOND_PAIRS = {
    "cool": (0, 1),
    "warm": (0, 2),
    "low": (4, 5),
    "flank": (2, 3),
    "low_flank": (5, 6),
}


def controls(group):
    require(
        len(group) == 8 and {x["j"] for x in group} == set(range(8)),
        "Missing lighting pair",
    )
    for row in group:
        require(
            all(row[key] == group[0][key] for key in ["i", "plants", "t", "calls"]),
            "Foliage geometry or draw count changed",
        )
    return {key: group[0][key] for key in ["plants", "t", "calls"]}


def colour(values):
    rgb = np.median(values, axis=0)
    y = values @ grade.sky.LUMA
    low, avg, high = np.percentile(y, [5, 50, 95])
    return {
        "rgb": rgb.tolist(),
        "luma": float(avg),
        "span": float(high - low),
        "gb": float(np.median(values[:, 1] - values[:, 2])),
    }


def measure(a, b, cards, m):
    require(a.shape == b.shape == (564, 1002, 3), "Camera size changed")
    a, b = a.astype(float, copy=False), b.astype(float, copy=False)
    # White peak, sky over cone, left lane and a piece of the wall. The same
    # boxes apply to all four light conditions. Fog may hide the peak.
    if m == 6:
        for x, y, w, h in [
            (519, 184, 25, 17),
            (350, 40, 280, 98),
            (370, 437, 272, 69),
            (66, 270, 25, 36),
        ]:
            require(
                np.array_equal(a[y : y + h, x : x + w], b[y : y + h, x : x + w]),
                "Unrelated sky, summit, lane or wall changed",
            )
    if m == 15:
        require(
            np.array_equal(a[250:257, 136:191], b[250:257, 136:191]), "Water changed"
        )
    delta = np.abs((a - b) @ grade.sky.LUMA)
    result = {
        "change": int((delta >= 1).sum()),
        "strong": int((delta > 5).sum()),
        "regions": {},
    }
    if cards is None:
        return result
    x, y, h = cards
    values = a[y, x]
    green = (
        (values[:, 1] > values[:, 2] + 6)
        & (values[:, 1] > values[:, 0] + 1)
        & (h > 0.11)
    )
    for name, (index, (x0, y0, x1, y1)) in grade.BOXES.items():
        if index != m:
            continue
        # Use the same pixels on both sides, selected on the original.
        take = green & (x >= x0) & (x < x1) & (y >= y0) & (y < y1)
        if take.sum() >= 50:
            result["regions"][name] = {
                "count": int(take.sum()),
                "before": colour(values[take]),
                "after": colour(b[y[take], x[take]]),
            }
    return result


def compare(root=HOME, pin=PIN, images=IMAGES, views=VIEWS, pairs=None):
    if pairs is None:
        pairs = {name: (2 * j, 2 * j + 1) for j, name in enumerate(CONDITIONS)}
    require(sha(root / "stats.json") == pin, "Changed renderer report")
    rows = json.loads((root / "stats.json").read_bytes())
    digest = hashlib.sha256(
        json.dumps(
            {p.name: sha(p) for p in sorted(root.glob("*.png"))}, sort_keys=True
        ).encode()
    ).hexdigest()
    require(digest == images and len(rows) == len(views) * 8, "Unregistered series")
    grade.series_pin({i: sha(grade.tr.HOME / f"trees{i}.npz") for i in grade.tr.VIEWS})
    report = {}
    for m in views:
        report[m] = controls([r for r in rows if r["i"] == m])
        cards = None
        if m in grade.tr.VIEWS:
            with np.load(grade.tr.HOME / f"trees{m}.npz") as details:
                cards = tuple(details[key] for key in ("xm", "ym", "height"))
        for condition, indices in pairs.items():
            pair = []
            for index in indices:
                with Image.open(root / f"{index}-{m}.png") as im:
                    pair.append(np.asarray(im, dtype=float)[:, :, :3])
            result = measure(*pair, cards, m)
            if "flank" in condition:
                result["changed_rgb"] = int(np.any(pair[0] != pair[1], axis=2).sum())
                require(
                    (m in (6, 3410, 3430, 3440)) == (result["changed_rgb"] > 0),
                    "Unexpected flank influence",
                )
            report[m][condition] = result
    return {"series": digest, "counters": pin, "views": report}


def second():
    """Frame 7 (mist + warm + flank) is checked for cost only, no mist control."""
    return compare(
        HOME.parent / "crowns2", SECOND_PIN, SECOND_IMAGES, SECOND_VIEWS, SECOND_PAIRS
    )


CREST_STATS = "b4be0292a433e816f101c26552f9fcbade08e4a8cff907a46454873ceb9895ed"
CREST_IMAGES = "22304223bbfabaf2827fa73d071d244f775fbf87590c4c94ca78fd6d680f93c3"
CREST_MANIFEST = "e1a26224bf3c82f473a84d3c8ba6a33ded3e72238579b477d85b44fc877c6dca"


def crest_cost(rows):
    """Allow only the additional registered far crowns on the third pass."""
    require(
        len(rows) == 3
        and sorted(r["j"] for r in rows) == [0, 1, 2]
        and len({r["i"] for r in rows}) == 1,
        "Missing crest control",
    )
    original, rounded, crowns = sorted(rows, key=lambda r: r["j"])
    require(
        all(original[k] == rounded[k] for k in ["plants", "t", "calls"])
        and original.get("add") == rounded.get("add"),
        "Material altered counts",
    )
    require(
        crowns.get("crest") == 54
        and rounded.get("add") == crowns.get("add")
        and crowns["plants"] == [rounded["plants"][0], rounded["plants"][1] + 54]
        and crowns["t"] == rounded["t"] + 1620
        and crowns["calls"] == rounded["calls"] + 2,
        "Unexpected crown cost",
    )


def crest_packets():
    from integrations import sky_foliage_packet as packet

    path = packet.growth_view.SITE / "lab-crest.json"
    require(sha(path) == CREST_MANIFEST, "Crest viewer manifest changed")
    live = json.loads(path.read_bytes())
    audit = packet.DEFAULT / "crest.json"
    delta = packet.DEFAULT / "crest.jsonl"
    require(
        live["audit"] == sha(audit)
        and live["fade"] == packet.RANGE
        and json.loads(audit.read_bytes())["sha256"] == sha(delta),
        "Changed crest packet or fade",
    )
    rows = [json.loads(line) for line in delta.read_bytes().splitlines()]
    desc, raw = packet.pack(rows)
    expected = {
        tuple(info["xy"]): buf for (_, info), buf in zip(desc, raw, strict=True)
    }
    for item in live["cells"]:
        key = tuple(item["xy"])
        require(
            key in expected and expected.pop(key) == packet.trace.packet(item),
            "Crest cell mismatch",
        )
    require(not expected, "Missing crest cell")
    return {
        "source": sha(delta),
        "manifest": sha(path),
        "index_bytes": path.stat().st_size,
        "compressed_bytes": sum(i["bytes"] for i in live["cells"]),
    }


def crest():
    """Inspect the renderer's actual four-cell upload and 13 three-way controls."""
    from integrations import sky_foliage_aspect as aspect

    root = HOME.parent / "crest1"
    report = crest_packets()
    files = {p.name: sha(p) for p in sorted(root.glob("*.png"))}
    require(
        sha(root / "stats.json") == CREST_STATS
        and hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
        == CREST_IMAGES,
        "Crest captures changed",
    )
    rows = json.loads((root / "stats.json").read_bytes())
    shots = {}
    for m in sorted({r["i"] for r in rows}):
        crest_cost([r for r in rows if r["i"] == m])
        imgs = []
        for j in range(3):
            with Image.open(root / f"{j}-{m}.png") as image:
                require(image.size == grade.tr.SIZE, "Unexpected camera size")
                imgs.append(np.asarray(image, dtype=float)[:, :, :3])
        y, x = np.where(np.any(imgs[2] != imgs[1], axis=2))
        shots[m] = {"count": len(x), "columns": len(np.unique(x)), "bounds": None}
        if len(x):
            shots[m]["bounds"] = [int(k) for k in (x.min(), y.min(), x.max(), y.max())]
        if m == 6:
            for img in imgs[1:]:
                measure(imgs[0], img, None, m)
                require(
                    np.array_equal(imgs[0][177:205, 508:557], img[177:205, 508:557]),
                    "Summit changed",
                )
            values = [im[306:360, 706:749] @ grade.sky.LUMA for im in imgs]
            require(
                np.array_equal(values[1], values[2]), "Trees overlap material sample"
            )
            report["texture"] = [aspect.texture(arr) for arr in values[:2]]
    return {**report, "images": CREST_IMAGES, "stats": CREST_STATS, "shots": shots}


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--series", choices=("first", "second", "crest"), default="first")
    choice = cli.parse_args().series
    if choice == "first":
        data = {"shader": FIRST, **compare()}
    elif choice == "second":
        data = second()
    else:
        data = crest()
    print(json.dumps(data, allow_nan=False))

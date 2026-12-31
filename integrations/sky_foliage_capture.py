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
SECOND_PIN="2ee6c1d3437d4ba9705159953cb8eb6740b6e3e5c9fd6554dc51da051a59d1aa"
SECOND_IMAGES="6cea17a646edcf81eb2fc65d66d1d3f5e02afce61a57e925f4874eea21fd2a1d"
SECOND_VIEWS=(6,3410,3430,3440,7,12,13,15,16)
SECOND_PAIRS={"cool":(0,1),"warm":(0,2),"low":(4,5),"flank":(2,3),"low_flank":(5,6)}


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


def compare(root=HOME,pin=PIN,images=IMAGES,views=VIEWS,pairs=None):
    if pairs is None:
        pairs={name:(2*j,2*j+1) for j,name in enumerate(CONDITIONS)}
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
        for condition,indices in pairs.items():
            pair = []
            for index in indices:
                with Image.open(root / f"{index}-{m}.png") as im:
                    pair.append(np.asarray(im, dtype=float)[:, :, :3])
            result=measure(*pair,cards,m)
            if "flank" in condition:
                result["changed_rgb"]=int(np.any(pair[0]!=pair[1],axis=2).sum())
                require((m in (6,3410,3430,3440))==(result["changed_rgb"]>0),"Unexpected flank influence")
            report[m][condition]=result
    return {"series": digest, "counters": pin, "views": report}


def second():
    """Frame 7 (mist + warm + flank) is checked for cost only, no mist control."""
    return compare(HOME.parent/"crowns2",SECOND_PIN,SECOND_IMAGES,SECOND_VIEWS,SECOND_PAIRS)


if __name__ == "__main__":
    print(json.dumps({"shader": FIRST, **compare()}, allow_nan=False))

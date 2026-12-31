"""Survey and visual review for the Mikuni–S bends section of Skyline.

All arrays use local east, north, up in metres. Select on elapsed road
distance, not guide length. Preserve the original cross-sections, including
the reserved and unresolved samples in every denominator.
"""

import json
from pathlib import Path

import numpy as np

from integrations.growth_audit_evidence import (
    COVER,
    REASONS,
    SHAPE,
    SURFACE,
    VIEW,
    mapped,
)
from integrations.growth_sites import require
from touge.project import sha

START, END, WIDTH = 6800, 9050, 50
LAB = Path(".work/skyline/lab")
OUT = LAB / "sectors/d"
ROOT = Path(".work/skyline/growth-audit")
SWEEP = LAB / "sweep"
REPORT = "cf5d2e05032eaec1066abbfe4f0bf539b64bfe64655b68600d02ea9146845f19"
INPUTS = {
    "source/axis.npy": "ada16b6788539fc867c73065e26a4f7fd09e6da2d8b678ff1bd5d202c94e9958",
    "source/samples.bin": "8868bb6c64084aaa52b87984144c0f5002517668bcb046153d4662b7a8c23892",
    "source/surface.bin": "e6a723cd71b2a1ccd9752287cca764ad39dbcf4d613280eecfa204eb5562c141",
    "source/evidence.npy": "c5fe581e7c3ba4f2ffdc70e6368dede550ec03d909c29bb57e3631c34c2a2a6a",
    "source/trial.npy": "479d8256c706076904cec2039d2b98362c2c3d00a341ea338f5ee36f310f6c0c",
    "source/civil.npy": "d21d25ebf62c2c3ebbf0bdef638b26947788b47c17a566c3628f48eb6a748169",
    "v7/coverage.bin": "e9f7d147f4fa15f275b2e4c0c270b69a578e7a02562e1819d821046a2f933b47",
    "v7/view.bin": "7779e711322420797553a7842fc651e8e9dcfc2b8314cf18bcbc74fbde29a5b0",
    "v9-paired/coverage.bin": "b9cfa9e44d2f5a9d5d257ce30b87f73b63a8189ed06b48fe315368a771852e8b",
}


# V9 retains the V7 main planting. v9-paired includes the additional, optional
# thickets and gives a separate overlap exclusion. Neither side is moved.
def interval(t, lo=START, hi=END):
    return (t >= lo) & (t < hi)


def stations():
    return [(m, side) for m in range(START, END, WIDTH) for side in "LR"]


def source():
    for name, pin in INPUTS.items():
        require(sha(ROOT / name) == pin, "Different D audit input " + name)
    s = ROOT / "source"
    axis = np.load(s / "axis.npy")
    require(
        axis.shape == (SHAPE[0], 10) and np.all(np.diff(axis[:, 2]) > 0),
        "Non-monotone audit stations",
    )
    # Neighbours supply edge context for jitter and distance checks only.
    ix = np.flatnonzero(interval(axis[:, 2], START - 100, END + 100))
    xy = np.memmap(s / "samples.bin", mode="r", dtype="<f4", shape=(*SHAPE, 2))[
        ix
    ].astype(float)

    def take(name):
        return np.load(s / (name + ".npy"), mmap_mode="r")[ix]

    return {
        "axis": axis[ix],
        "xy": xy,
        "ev": take("evidence"),
        "civil": take("civil"),
        "trial": take("trial"),
        "surface": mapped(s / "surface.bin", SURFACE)[ix],
        "main": mapped(ROOT / "v7/coverage.bin", COVER)[ix],
        "pair": mapped(ROOT / "v9-paired/coverage.bin", COVER)[ix],
        "view": mapped(ROOT / "v7/view.bin", VIEW)[ix],
    }


def evidence(d):
    ev = d["ev"]
    clear = (d["main"]["flags"] & 5) == 0
    unfilled = (d["pair"]["flags"] & 5) == 0
    seen = d["view"]["seen"] != 0
    screen = seen & (d["trial"] == 5)
    visible_gap = screen & (d["view"]["plant"] == 0)
    signal = ev["signals"] & 12 != 0
    return {
        "samples": np.ones_like(screen),
        "visible": seen,
        "visible_reference": screen,
        "no_low": screen & clear,
        "still_empty": screen & clear & unfilled,
        "still_empty_exposed_support": visible_gap & signal & clear & unfilled,
        "no_mask": screen & (d["main"]["flags"] & 514 == 0),
        "without_foreground": visible_gap,
        "reviewable": ev["reason"] == REASONS.index("review"),
        "low_mid_return": signal,
        "high_return": ev["signals"] & 16 != 0,
        "short_only": d["civil"]["kind"] == 1,
        "civil_hold": seen & (d["trial"] == 3),
        "sight_hold": seen & (d["trial"] == 4),
        "rock_or_steep": ev["reason"] == REASONS.index("rock"),
        "unsupported": seen & (d["trial"] <= 1),
    }


def quantify(d):
    measures = evidence(d)
    result = []
    bands = ((0, 1), (1, 4), (4, 8), (8, 16), (16, 32))
    for m, side in stations():
        row = {"m": m, "side": side, "bands": {}}
        band = interval(d["axis"][:, 2], m, m + WIDTH)
        for lo, hi in bands:
            i = (band, int(side == "R"), slice(2 * lo, 2 * hi))
            row["bands"][f"{lo}-{hi}"] = {
                k: int(x[i].sum()) for k, x in measures.items()
            }
        result.append(row)
    return result


def check_frames():
    report = SWEEP / "report.json"
    require(sha(report) == REPORT, "The sweep has changed. Recheck both views.")
    doc = json.loads(report.read_bytes())
    require(doc["id"] == "bceeb93f22d4a11d", "Unexpected vegetation version")
    seen = set()
    for frame in doc["frames"]:
        m, side = frame["m"], frame["side"]
        if not START <= m < END:
            continue
        key = m, side
        require(key in stations() and key not in seen, "Duplicate or misplaced view")
        seen.add(key)
        name = f"{m}-{side}.jpg"
        require(
            frame["file"] == name
            and frame["fov"] == 94
            and frame["yaw"] == (-31 if side == "L" else 31)
            and frame["pitch"] == -7
            and frame["lateral"] == -1.45
            and frame["height"] == 1.4,
            "Changed survey pose",
        )
        for family, view in zip(("v9", "lab"), frame["views"], strict=True):
            require(
                sha(SWEEP / family / name) == view["sha256"], "Changed image " + name
            )
    require(seen == set(stations()), "Missing camera")


def observations(markdown):
    """Read the checked human review once for both the notes and the map."""
    records = []
    for line in markdown.splitlines():
        if (
            not line.startswith("| ")
            or not line[2:].partition("|")[0].strip().isdigit()
        ):
            continue
        pieces = [p.strip() for p in line.split("|")]
        require(
            len(pieces) == 8 and pieces[0] == pieces[-1] == "",
            "Malformed shoulder review",
        )
        _, m, side, kind, priority, note, action, _ = pieces
        require(
            kind in {"open", "growing", "thin", "bare", "uncertain"}
            and priority in {"0", "1", "2", "3"}
            and note
            and action,
            "Invalid review fields",
        )
        records.append(
            {
                "m": int(m),
                "side": side,
                "kind": kind,
                "priority": int(priority),
                "note": note,
                "action": action,
            }
        )
    require(
        [(r["m"], r["side"]) for r in records] == stations(),
        "Missing or duplicated shoulder review",
    )
    return records


def publish():
    check_frames()
    reviews = observations(Path("docs/SECTOR_D.md").read_text(encoding="utf8"))
    survey = quantify(source())
    OUT.mkdir(exist_ok=True, parents=True)
    for name, result in (("evidence", survey), ("review", reviews)):
        path = OUT / f"{name}.json"
        data = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        path.write_bytes(data.encode("utf8"))
        print(path.name, len(result), sha(path))


if __name__ == "__main__":
    publish()

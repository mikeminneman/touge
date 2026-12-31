"""Measure fixed, lossless pairs immediately before and after six canopy switches.

Only signed local preview captures are read. These screen-space changes include
the small camera displacement, occlusion, material changes and antialiasing.
No labels are inferred from colour and no image or camera pose is modified.
"""

import argparse
import hashlib
import json
import re
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

LAB = Path(".work/skyline/lab")
OUT = LAB / "motion/diagnosis"
PIN = "5ec7ee3054c6e79556573c8e06afa584dd44025f913615448afd89bceb4f20ad"
WIDTH, HEIGHT = 982, 552
MODES = ("base", "trim")
SIDES = ("left", "right")
HALF_STEP = 0.002
MARGIN = 12


@dataclass(frozen=True)
class Switch:
    timed_m: float
    root: int
    shape: int
    distance_m: int
    # Half-open screen bounds from the union of both CPU silhouettes at four
    # alpha thresholds, including 3 px of padding. Frozen before PNG analysis.
    box: tuple[int, int, int, int]


SPOTS = (
    Switch(329.8680837, 13147, 20, 65, (0, 59, 74, 186)),
    Switch(3416.7577996, 440, 17, 65, (802, 180, 913, 320)),
    Switch(13535.5581796, 3400, 21, 65, (722, 116, 804, 251)),
    Switch(8629.7790097, 41995, 21, 172, (30, 233, 66, 269)),
    Switch(11942.4093882, 50492, 22, 172, (36, 235, 87, 285)),
    Switch(11944.3074351, 50535, 21, 172, (44, 213, 95, 276)),
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate(report):
    require(
        isinstance(report, list) and len(report) == 4 * len(SPOTS),
        "Expected six paired switches",
    )
    rows = {}
    for row in report:
        distance = row["m"]
        mode, side = row["mode"], row["side"]
        require(
            mode in MODES and side in SIDES and np.isfinite(distance), "Wrong view tag"
        )
        key = (int(distance), mode, side)
        require(key not in rows, "Duplicate capture")
        require(type(row["t"]) is int and row["t"] > 0, "Empty draw")
        lod = row["lod"]
        require(
            isinstance(lod, list)
            and len(lod) == 2
            and all(
                len(layer) == 3 and all(type(n) is int and n >= 0 for n in layer)
                for layer in lod
            ),
            "Invalid tree and grass LOD report",
        )
        rows[key] = row
    for spot in SPOTS:
        for side, delta in zip(SIDES, (-HALF_STEP, HALF_STEP), strict=True):
            key = int(spot.timed_m)
            pair = [rows.get((key, mode, side)) for mode in MODES]
            require(
                all(p and abs(p["m"] - (spot.timed_m + delta)) < 1e-8 for p in pair),
                "Changed switch camera",
            )
            require(pair[0]["lod"] == pair[1]["lod"], "Changed instance or LOD counts")
            require(
                pair[0].get("branches", 0) == 0 and pair[1].get("branches", 0) > 0,
                "Inactive or inverted canopy modes",
            )
    return rows


def signature(files):
    """Names and content digests, including the exact registration report."""
    h = hashlib.sha256()
    for name in sorted(files):
        h.update(name.encode("ascii") + b"\0" + hashlib.sha256(files[name]).digest())
    return h.hexdigest()


def load(folder, pin):
    files = {"report.json": (folder / "report.json").read_bytes()}
    rows = validate(json.loads(files["report.json"]))
    for key, mode, side in rows:
        filename = f"{key}-{mode}-{side}.png"
        files[filename] = (folder / filename).read_bytes()
    require(signature(files) == pin, "Changed switch capture or report")
    return files


def decode(raw):
    with Image.open(BytesIO(raw)) as image:
        require(
            image.format == "PNG"
            and image.size == (WIDTH, HEIGHT)
            and image.mode in ("RGB", "RGBA"),
            "Expected registered RGB or RGBA PNG",
        )
        require(
            image.mode == "RGB" or image.getextrema()[3] == (255, 255),
            "Incomplete framebuffer",
        )
        rgb = np.array(image.convert("RGB"))
    # A spatially constant sky colour may span many values across RGB channels.
    require(int(np.ptp(rgb, axis=(0, 1)).max()) >= 4, "Blank frame")
    return rgb


def changes(first, second, box):
    """Absolute differences of 8-bit display values. Luma uses Rec. 709 weights."""
    require(
        first.dtype == second.dtype == np.uint8
        and first.shape == second.shape
        and first.ndim == 3
        and first.shape[2] == 3,
        "Expected matched 8-bit RGB",
    )
    h, w = first.shape[:2]
    x, y, r, b = box
    require(
        0 <= x < r <= w and 0 <= y < b <= h and (b - y) * (r - x) < w * h,
        "Invalid screen box",
    )
    delta = second.astype(np.int16) - first
    peak = np.max(np.abs(delta), axis=2)
    luma = np.abs(delta @ [0.2126, 0.7152, 0.0722])
    selected = np.zeros((h, w), bool)
    selected[y:b, x:r] = True
    outer = np.zeros_like(selected)
    outer[max(0, y - MARGIN) : b + MARGIN, max(0, x - MARGIN) : r + MARGIN] = True

    def stats(mask):
        values = peak[mask]
        brightness = luma[mask]
        return {
            "pixels": int(mask.sum()),
            "rgb8": int((values >= 8).sum()),
            "rgb16": int((values >= 16).sum()),
            "rgb32": int((values >= 32).sum()),
            "luma16": int((brightness >= 16).sum()),
            "mean_abs_luma": float(brightness.mean()),
        }

    return {
        "tree": stats(selected),
        "rim": stats(outer & ~selected),
        "outside": stats(~selected),
    }


def measure(folder, pin=PIN):
    files = load(folder, pin)
    results = []
    for spot in SPOTS:
        entry = vars(spot).copy()
        for mode in MODES:
            pair = [decode(files[f"{int(spot.timed_m)}-{mode}-{s}.png"]) for s in SIDES]
            entry[mode] = changes(*pair, spot.box)
        results.append(entry)
    return {
        "signature": pin,
        "width": WIDTH,
        "height": HEIGHT,
        "half_step_m": HALF_STEP,
        "rim_px": MARGIN,
        "samples": results,
    }


def label(value):
    require(re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", value), "Use a local study name")
    return value


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--study", type=label, default="switch1")
    parser.add_argument("--pin", default=PIN)
    parser.add_argument("--output", type=label)
    args = parser.parse_args()
    report = measure(LAB / args.study, args.pin)
    if args.output:
        OUT.mkdir(parents=True, exist_ok=True)
        with (OUT / (args.output + ".json")).open("x", encoding="utf8") as file:
            json.dump(report, file, indent=2)
    for row in report["samples"]:
        print(
            row["timed_m"], row["distance_m"], *(row[m]["tree"]["rgb16"] for m in MODES)
        )


if __name__ == "__main__":
    main()

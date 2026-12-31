"""Local paired views and independent, sample-centred coverage for Sector E."""

import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from integrations.growth_audit_evidence import COVER, REASONS, SURFACE, VIEW, mapped

HOME = Path(".work/skyline")
SWEEP = HOME / "lab/sweep"
OUT = HOME / "lab/sectors/e"
AUDIT = HOME / "growth-audit"
SOURCE = AUDIT / "source"
MAIN = AUDIT / "v7"
PAIR = AUDIT / "v9-paired"
TIMING = Path("site/generated/projects/skyline/timing.json")
FRAME = "a4d5ebe7fbf8424ccc68"
START, END = 9050, 11300
SECTIONS = tuple(range(START, END, 50))
PINS = {
    TIMING: "814a447124b2f4f79b1561540d71b55a9ef72e8292208e26df78c8ac42880bcc",
    SWEEP
    / "report.json": "cf5d2e05032eaec1066abbfe4f0bf539b64bfe64655b68600d02ea9146845f19",
    SOURCE
    / "axis.npy": "ada16b6788539fc867c73065e26a4f7fd09e6da2d8b678ff1bd5d202c94e9958",
    SOURCE
    / "evidence.npy": "c5fe581e7c3ba4f2ffdc70e6368dede550ec03d909c29bb57e3631c34c2a2a6a",
    SOURCE
    / "surface.bin": "e6a723cd71b2a1ccd9752287cca764ad39dbcf4d613280eecfa204eb5562c141",
    SOURCE
    / "trial.npy": "479d8256c706076904cec2039d2b98362c2c3d00a341ea338f5ee36f310f6c0c",
    SOURCE
    / "civil.npy": "d21d25ebf62c2c3ebbf0bdef638b26947788b47c17a566c3628f48eb6a748169",
    SOURCE
    / "samples.bin": "8868bb6c64084aaa52b87984144c0f5002517668bcb046153d4662b7a8c23892",
    MAIN
    / "coverage.bin": "e9f7d147f4fa15f275b2e4c0c270b69a578e7a02562e1819d821046a2f933b47",
    MAIN
    / "view.bin": "7779e711322420797553a7842fc651e8e9dcfc2b8314cf18bcbc74fbde29a5b0",
    PAIR
    / "coverage.bin": "b9cfa9e44d2f5a9d5d257ce30b87f73b63a8189ed06b48fe315368a771852e8b",
    PAIR
    / "view.bin": "84fbb7ebf22a9973d10670f31c144535328feae38296813436cfe6a9612ab85f",
}


def check(path, pin=None):
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != (pin or PINS[path]):
            raise ValueError(f"Changed {path}")


def book():
    check(TIMING)
    doc = json.loads(TIMING.read_bytes())
    if doc["project"] != "skyline" or doc["frame"] != FRAME:
        raise ValueError("Different survey frame")
    check(SWEEP / "report.json")
    report = json.loads((SWEEP / "report.json").read_bytes())
    if report["id"] != "bceeb93f22d4a11d":
        raise ValueError("Wrong gallery")
    pairs = {(r["m"], r["side"]): r for r in report["frames"]}
    if len(pairs) != len(report["frames"]):
        raise ValueError("Duplicate sweep bin")
    return pairs


def inspect(pair, m, s):
    if (
        pair["m"] != m
        or pair["side"] != s
        or pair["file"] != f"{m}-{s}.jpg"
        or pair["yaw"] != (-31 if s == "L" else 31)
        or pair["pitch"] != -7
        or pair["height"] != 1.4
        or pair["lateral"] != -1.45
        or pair["fov"] != 94
        or len(pair["views"]) != 2
    ):
        raise ValueError("Mismatched shoulder or camera")
    a, b = pair["views"]
    if (
        a["guide"] != b["guide"]
        or a["plants"] != b["plants"]
        or a["strata"] != b["strata"]
    ):
        raise ValueError("Changed V9 population")


def sheets():
    pairs = book()
    out = OUT / "sheets"
    out.mkdir(parents=True, exist_ok=True)
    for first in range(START - 100, END + 100, 250):
        sheet = Image.new("RGB", (1304, 954), (22, 29, 27))
        draw = ImageDraw.Draw(sheet)
        for j, label in enumerate(
            ("Left   V9", "Left   Lab", "Right   V9", "Right   Lab")
        ):
            draw.text((64 + 308 * j, 8), label, font_size=18)
        for k, m in enumerate(range(first, min(first + 250, END + 100), 50)):
            draw.text((5, 119 + 182 * k), str(m), font_size=15)
            for j, s in enumerate("LR"):
                pair = pairs[m, s]
                inspect(pair, m, s)
                for n, name in enumerate(("v9", "lab")):
                    file = SWEEP / name / pair["file"]
                    check(file, pair["views"][n]["sha256"])
                    with Image.open(file) as im:
                        sheet.paste(
                            im.resize((304, 171), Image.Resampling.LANCZOS),
                            (64 + 308 * (2 * j + n), 38 + 182 * k),
                        )
        sheet.save(out / f"{first}.jpg", quality=94)


def evidence():
    for path in PINS:
        check(path)
    axis = np.load(SOURCE / "axis.npy")
    region = slice(*np.searchsorted(axis[:, 2], [START, END]))
    a = axis[region]
    obs = np.load(SOURCE / "evidence.npy", mmap_mode="r")[region]
    trial = np.load(SOURCE / "trial.npy", mmap_mode="r")[region]
    civ = np.load(SOURCE / "civil.npy", mmap_mode="r")[region]
    surface = mapped(SOURCE / "surface.bin", SURFACE)[region]
    cover = mapped(MAIN / "coverage.bin", COVER)[region]
    eye = mapped(MAIN / "view.bin", VIEW)[region]
    alt = mapped(PAIR / "coverage.bin", COVER)[region]
    f = cover["flags"]
    direct = (obs["signals"] & 12) != 0
    visible = (trial == 5) & (eye["seen"] != 0)
    values = {
        "reference": trial == 5,
        "seen": visible,
        "exposed": visible & (eye["plant"] == 0),
        "supported_open": visible & (eye["plant"] == 0) & (f & 514 == 0) & direct,
        "no_low": visible & (f & 514 == 0),
        "no_low_both": visible & (f & 514 == 0) & (alt["flags"] & 514 == 0),
        "sight_hold": trial == 4,
        "civil_hold": civ["kind"] == 2,
        "covered": f & 514 != 0,
        "hedge": f & 64 != 0,
        "tree": f & 1024 != 0,
        "stock_low": f & 512 != 0,
        "low": obs["signals"] & 4 != 0,
        "mid": obs["signals"] & 8 != 0,
        "high": obs["signals"] & 16 != 0,
        "steep": surface["grade"] > 0.75,
        "survey_gap": obs["signals"] & 1 == 0,
    }
    rows = []
    for m in SECTIONS:
        pick = (a[:, 2] >= m) & (a[:, 2] < m + 50)
        for j, s in enumerate("LR"):
            bands = []
            for lo, hi in [(0, 1), (1, 4), (4, 8), (8, 16), (16, 30)]:
                key = (pick, j, slice(2 * lo, 2 * hi))
                reasons = Counter(REASONS[k] for k in obs["reason"][key].ravel())
                bands.append(
                    {
                        "band": [lo, hi],
                        "count": sum(reasons.values()),
                        "reasons": reasons,
                        **{k: int(data[key].sum()) for k, data in values.items()},
                    }
                )
            rows.append(
                {
                    "m": m,
                    "side": s,
                    "guide": [float(g) for g in a[pick, 0][[0, -1]]],
                    "bands": bands,
                }
            )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "evidence.json").write_text(
        json.dumps(rows, indent=1) + "\n", encoding="utf8"
    )
    return rows


if __name__ == "__main__":
    evidence()
    sheets()

"""Read two complete private 50 m GPU sweep reports. No graphics context or writes."""

import argparse
import json
import re
from pathlib import Path

import numpy as np
from PIL import Image

from integrations import sky_horizon as h
from integrations.sky_horizon_moving import CANDIDATE
from integrations.sky_horizon_probe import PIN
from integrations.sky_horizon_review import APPROVED
from touge.project import sha

LAB = Path(".work/skyline/lab")
META = ("m", "yaw", "pitch", "lateral", "height", "fov", "side")
FIELDS = ("plants", "strata", "w", "h", "guide")


def registration(source):
    controls = {
        "horizon=1": ("lab-horizon.json", PIN),
        "horizon2=1": ("lab-horizon-v2.json", APPROVED),
        "horizon3=1": ("lab-horizon-v3.json", CANDIDATE),
    }
    keys = [part for part in source["query"].split("&") if part in controls]
    h.require(len(keys) == 1, "Expected exactly one horizon study")
    name, digest = controls[keys[0]]
    h.require(source["sources"].get(name) == digest, "Wrong horizon sidecar")
    return sorted(k for k in source["query"].split("&") if k not in controls)


def read(folder):
    source = json.loads((folder / "report.json").read_bytes())
    h.require(source["id"] == "bceeb93f22d4a11d", "Wrong V9 sweep")
    rows = {row["file"]: row for row in source["frames"]}
    expected = {f"{n}-{side}.jpg" for n in range(0, 13551, 50) for side in "LR"}
    h.require(
        len(source["frames"]) == len(expected) and set(rows) == expected,
        "Incomplete or repeated sweep",
    )
    for name, row in rows.items():
        h.require(
            name == f"{row['m']}-{row['side']}.jpg" and len(row["views"]) == 2,
            "Wrong camera label",
        )
        for part, view in zip(["v9", "lab"], row["views"], strict=True):
            h.require(
                view["w"] == 982
                and view["h"] == 552
                and sha(folder / part / name) == view["sha256"],
                "Changed capture",
            )
    return source, rows


def pixels(before, after):
    delta = after.astype(np.int16) - before.astype(np.int16)
    return np.array(
        [
            (np.abs(delta).max(2) > 15).sum(),
            (delta.min(2) > 40).sum(),
            (delta.max(2) < -40).sum(),
            np.abs(delta).max(),
        ],
        int,
    )


def compare(a, b):
    left, original = read(a)
    right, trial = read(b)
    h.require(registration(left) == registration(right), "Extra options changed")
    h.require(
        all(left[k] == right[k] for k in ("flags", "length", "version")),
        "Capture settings changed",
    )
    totals = {}
    for k, part in enumerate(("v9", "lab")):
        records = {}
        for name, x in original.items():
            y = trial[name]
            h.require(
                all(x[f] == y[f] for f in META), "Different camera location or optics"
            )
            lview, rview = x["views"][k], y["views"][k]
            h.require(
                all(lview[f] == rview[f] for f in FIELDS), "Different scene or layout"
            )
            if lview["sha256"] == rview["sha256"]:
                continue
            with (
                Image.open(a / part / name) as first,
                Image.open(b / part / name) as second,
            ):
                h.require(
                    first.size == second.size == (982, 552)
                    and first.mode == second.mode == "RGB",
                    "Wrong image",
                )
                records[name] = pixels(np.asarray(first), np.asarray(second))
        summary = np.array(list(records.values()), int).reshape(-1, 4)
        totals[part] = {
            "identical": len(original) - len(records),
            "changed_over_15": int(summary[:, 0].sum()),
            "lighter_over_40": int(summary[:, 1].sum()),
            "darker_over_40": int(summary[:, 2].sum()),
            "maximum_channel_change": int(summary[:, 3].max(initial=0)),
            "review_lighter": [name for name, row in records.items() if row[1]],
        }

    def stats(rows):
        items = [r["views"][1] for r in rows.values()]
        faces = [i["horizon"] for i in items]
        return {
            "views": int(np.count_nonzero(faces)),
            "mean": round(float(np.mean(faces)), 1),
            "peak": max(faces),
            "resident": max(i["resident"] for i in items),
            "transferred": max(i["transferred"] for i in items),
        }

    return {
        "queries": [left["query"], right["query"]],
        "views": len(original),
        "source_changes": sorted(
            k
            for k in set(left["sources"]) | set(right["sources"])
            if left["sources"].get(k) != right["sources"].get(k)
        ),
        "coverage": totals,
        "initial": stats(original),
        "revised": stats(trial),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("first")
    parser.add_argument("second")
    args = parser.parse_args()
    for label in [args.first, args.second]:
        h.require(
            re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", label), "Use local sweep labels"
        )
    print(json.dumps(compare(LAB / args.first, LAB / args.second), indent=2))

"""Reduce the registered Skyline model to a small, timed portfolio profile."""

import json
from pathlib import Path

import numpy as np

STAGE = Path("site/generated/projects/skyline")
PUBLIC = Path("showcase")
FRAME = "a4d5ebe7fbf8424ccc68"


def profile(ride, timing):
    if ride["frame"] != FRAME or timing["frame"] != FRAME:
        raise ValueError("Use the registered Skyline alignment")
    if ride["project"] != "skyline" or timing["project"] != "skyline":
        raise ValueError("Different project")
    path = np.array(ride["path"], dtype=float)
    guide, timed = np.array(timing["samples"], dtype=float).T
    if not all(
        np.isfinite(a).all() and (np.diff(a) > 0).all()
        for a in (path[:, 7], guide, timed)
    ):
        raise ValueError("Invalid guide or clock")
    length = timing["length_m"]
    if abs(length - 13596.883) > 0.01 or timed[0] > 0 or timed[-1] < length - 0.001:
        raise ValueError("Unregistered timed distance")
    # Equal intervals in the stage clock, independent of the untimed approaches.
    sample = np.interp(np.linspace(0, length, 681), timed, guide)
    x, y, h = [np.interp(sample, path[:, 7], path[:, i]) for i in (1, 2, 3)]
    if not np.isfinite([x, y, h]).all():
        raise ValueError("Incomplete profile")
    return {
        "metres": round(length, 3),
        "points": np.rint(np.stack([x - x[0], y - y[0], h + ride["origin"][2]], axis=1))
        .astype(int)
        .tolist(),
    }


def main():
    table = profile(
        json.loads((STAGE / "ride/index.json").read_bytes()),
        json.loads((STAGE / "timing.json").read_bytes()),
    )
    PUBLIC.mkdir(exist_ok=True)
    (PUBLIC / "skyline.json").write_text(
        json.dumps(table, separators=(",", ":")) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()

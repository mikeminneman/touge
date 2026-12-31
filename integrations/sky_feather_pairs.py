"""Check the two local colour and edge capture sets without exporting images."""

import hashlib
import json

import numpy as np
from PIL import Image

from integrations.sky_feather import LAB
from integrations.sky_tufts_pairs import LUMA, inspect
from touge.acr import _require
from touge.project import sha

PAIRS = {
    "fringe1": "bf6d410b7de21af177441322450879cca9cbde1269fc0e514634c9780ea23902",
    "fringe2": "8b2bbd9c08c54d86fdf5c57e35c92cdc8ba0e02f72d3c2e05517d32bf1f0d38d",
}


def probes(image):
    _require(image.shape == (564, 1002, 3), "Unexpected probe dimensions")
    g = image.astype("f") @ LUMA
    return [
        round(float(np.median(g[y - 3 : y + 4, x - 3 : x + 4])), 1)
        for x, y in [
            (668, 507),
            (688, 507),
            (688, 450),
            (708, 450),
            (692, 414),
            (712, 414),
        ]
    ]


def study(folder, expected):
    a, b = [inspect(folder, order) for order in ((0, 1), (1, 2))]
    register = []
    for x, y in zip(a["frames"], b["frames"], strict=True):
        _require(
            x["station"] == y["station"] and x["sha256"][1] == y["sha256"][0],
            "Different pressed control",
        )
        _require(
            x["costs"][0] == x["costs"][1] == y["costs"][0] == y["costs"][1],
            "Changed drawing budget",
        )
        register.extend([*x["sha256"], y["sha256"][1]])
    _require(
        hashlib.sha256("".join(register).encode()).hexdigest() == expected,
        "Different capture set",
    )
    rows = []
    for j in (0, 1, 2):
        with Image.open(folder / f"{j}-4800.png") as img:
            rows.append(probes(np.asarray(img.convert("RGB"))))
    return {"pressed": a, "feather": b, "luma": rows}


def main():
    LAB.mkdir(exist_ok=True, parents=True)
    path = LAB / "pairs.json"
    result = {k: study(LAB.parent / k, v) for k, v in PAIRS.items()}
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8", newline="\n")
    print(sha(path))


if __name__ == "__main__":
    main()

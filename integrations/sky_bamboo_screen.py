"""Additional cut-edge exceptions from actual paired V9 camera observations."""

import csv
import json
from pathlib import Path

import numpy as np

from integrations import sky_bamboo as art
from integrations import sky_bamboo_guard as guard
from integrations.growth_bend_review import eye
from integrations.growth_hills_views import cylinders
from integrations.sky_bamboo_road import AUDIT, PINS

OUT = art.LAB / "edge-screen"
PARENT = "2acf298a5578ff06b7590e7d317517038efb1741b8d38a9d6fb85f3089426cc5"
PIXELS = "d58996ca3c69da36206549a07487c33b53877e2a167aadca54c3a0d74fe9a6e5"
SIGHTS = {
    "sight-v9": "5f4b736f99c69cf69e08a117e2fd4bffab4d14b062fb0758ea4f057578a1c3e8",
    "sight-edge": "342ad76ab410b47ce4bfbc02070e1afb6fb52fd1b537b909d6c12e470bd5e596",
    "sight-v9-hi": "ad35154f87cbe536390b2e340a6d15a3bdafdb5c319aa7e27c8a76bc95881e88",
    "sight-edge-hi": "e6c48670c9d8dba646c22b0500412c0f3a852ecc6fb7a657f1ed6f731bc55cc9",
}


def pixel_beam(axis, station, pixel, distance):
    origin = axis[station, 3:6] + [0, 0, 1.33]

    def unit(vector):
        return vector / np.linalg.norm(vector)

    tangent = unit(axis[min(station + 5, len(axis) - 1), 3:6] - axis[station, 3:6])
    right = unit(np.cross(tangent, [0, 0, 1]))
    forward = unit(tangent - 0.044 * np.cross(right, tangent))
    up = np.cross(right, forward)
    x = (pixel % 256 + 0.5 - 128) / 149.87035
    y = (72 - 0.5 - pixel // 256) / 149.87035
    return np.array([origin, origin + unit(forward + x * right + y * up) * distance])


def sight_rows(path: Path):
    return {
        (shot["m"], p["d"], p["lateral"], p["height"]): p.get("study")
        for shot in json.loads(path.read_bytes())
        for p in shot["targets"]
    }


def losses():
    shots = {}
    for key, pin in SIGHTS.items():
        file = art.V9.parent / key / "sights.json"
        art.checked(file, pin)
        shots[key] = sight_rows(file)
    missed = set()
    for suffix in ("", "-hi"):
        old = shots["sight-v9" + suffix]
        new = shots["sight-edge" + suffix]
        if old.keys() != new.keys():
            raise ValueError("Different camera samples")
        missed.update(k for k in old if old[k] == 1 and new[k] == 0)
    return sorted(missed)


def generate():
    meta = json.loads(art.checked(art.V9 / "index.json", art.V9_SHA))
    drive = np.frombuffer(guard.packet(meta["drive"]), "<f8").reshape(-1, 6)
    axis = (
        np.frombuffer(
            art.checked(AUDIT / "source/axis.bin", PINS["source/axis.bin"]), "<f4"
        )
        .reshape(-1, 10)
        .astype(float)
    )
    records = json.loads(art.checked(art.EDGE / "holds.json", PARENT))
    old = {(file, row) for file, rows in records["packets"].items() for row in rows}
    with (art.EDGE / "holds.csv").open(encoding="utf8") as f:
        reader = csv.reader(f)
        header = next(reader)
        ledger = {(row[0], int(row[1])): row for row in reader}
    if old != ledger.keys():
        raise ValueError("Incomplete parent exceptions")
    roots, names = guard.read()
    xy = roots["xyz"][:, :2].astype(float)
    z = roots["xyz"][:, 2].astype(float) + meta["origin"][2]
    rad = roots["radius"].astype(float)
    high = z + roots["height"].astype(float)

    def retain(beam, m, t, reason, pad, optional=False):
        # Half pixel diagonals at 40 m (256 px) and 55 m (982 px),
        # rounded up. Use every intersecting volume, including hidden ones.
        hit, _ = cylinders(beam[None, :, :], xy, z - 0.45 - pad, high + pad, rad + pad)
        for i in np.flatnonzero(hit):
            key = names[i][:2]
            if key in ledger or (optional and names[i][2] != "habitat"):
                continue
            ledger[key] = [
                *names[i],
                int(roots["model"][i]),
                round(float(m), 4),
                t,
                round(rad[i], 5),
                "",
                reason,
            ]

    raw = art.checked(art.EDGE / "mixed/pixel-hits.csv", PIXELS)
    for line in csv.DictReader(raw.decode("utf8").splitlines()):
        n, pixel = int(line["station"]), int(line["pixel"])
        beam = pixel_beam(axis, n, pixel, float(line["range_m"]))
        retain(beam, axis[n, 2], n, f"road_pixel_{pixel}_pad_0.20m", 0.2)
    count = len(ledger) - len(old)
    for m, d, lateral, height in losses():
        beam = np.stack([eye(drive, m, -1.45, 1.4), eye(drive, m + d, lateral, height)])
        retain(
            beam,
            m,
            "",
            f"optional_raised_{d}m_side_{lateral}_height_{height}_pad_0.11m",
            0.11,
            True,
        )
    records["packets"] = {}
    for file, row in sorted(ledger):
        records["packets"].setdefault(file, []).append(row)
    OUT.mkdir(exist_ok=True, parents=True)
    data = (json.dumps(records, separators=(",", ":")) + "\n").encode()
    (OUT / "holds.json").write_bytes(data)
    with (OUT / "holds.csv").open("w", encoding="utf8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(ledger[k] for k in sorted(ledger))
    print(
        art.sha(data),
        len(ledger),
        "pavement",
        count,
        "raised",
        len(ledger) - len(old) - count,
    )
    return records


if __name__ == "__main__":
    generate()

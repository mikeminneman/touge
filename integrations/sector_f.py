"""Replay the independent, matched southern shoulder inspection.

Run from the project root. Uses private V9 registrations and the paired
sweep only. This is evidence for material choices, never a plant permit.
"""

import collections
import json
from pathlib import Path

import numpy as np

from integrations import growth_field as field
from integrations import sky_verge_route as route
from scripts.ground_survey import require
from touge.project import sha

HOME = Path(".work/skyline/lab/sectors/f")
SWEEP = HOME.parents[1] / "sweep"
REVIEW = "c71cb48d51df3e61e2c3d8d0b214e35ec04a873a9d21aec25f026e62a1280c7b"
REPORT = "cf5d2e05032eaec1066abbfe4f0bf539b64bfe64655b68600d02ea9146845f19"
PINS = {
    "sites": field.SITE_PIN,
    "limits": "6a2d284177f9322f9cc962c93785a33ece07f2a60e102d1b9a48daee55acc7e9",
    "field": "106677a2d655287c8552bd1b2b752eb0a257571811e4814bab0b0c2744b58a5c",
    "banks": "392ae094a21106af12b8b6962d726b57685a02b3d0318f37266f965b9d9f0c42",
}
BEGIN, END = 11300, 13596.883177445034
CONTROL = "bceeb93f22d4a11d"
VIEWS = ("v9", "lab")


def stations(first=BEGIN, end=END, pitch=50):
    require(0 <= first < end and pitch > 0, "Bad inspection bounds")
    return [(m, s) for m in range(first, int(np.ceil(end)), pitch) for s in "LR"]


def bin_mask(timed, left, m, side, end=END, pitch=50):
    require(side in "LR" and len(side) == 1 and pitch > 0 and m < end, "Bad bin")
    upper = timed <= end if m + pitch >= end else timed < m + pitch
    return (timed >= m) & upper & (left == (side == "L"))


def read(path, pin):
    require(sha(path) == pin, f"Changed review input {path.name}")
    return json.loads(path.read_bytes())


def validate_review(rows, keys):
    result = {}
    for r in rows:
        key = r["m"], r["side"]
        require(
            key not in result
            and type(key[0]) is int
            and r["kind"] in {"bare", "thin", "growing", "open", "uncertain"}
            and type(r["priority"]) is int
            and r["priority"] in range(4)
            and all(isinstance(r[k], str) and r[k].strip() for k in ("note", "action")),
            "Invalid shoulder review",
        )
        result[key] = r
    require(set(result) == set(keys), "Incomplete or unexpected review coverage")
    return result


def verify_frame(row, folder):
    m, side = row["m"], row["side"]
    file = f"{m}-{side}.jpg"
    require(
        type(m) is int
        and side in ("L", "R")
        and row["file"] == file
        and row["yaw"] == (-31 if side == "L" else 31)
        and row["height"] == 1.4
        and row["lateral"] == -1.45
        and row["pitch"] == -7
        and row["fov"] == 94,
        "Camera or path drift",
    )
    shots = row["views"]
    require(
        len(shots) == 2 and shots[0]["guide"] == shots[1]["guide"], "Mismatched guide"
    )
    for shot, sub in zip(shots, VIEWS, strict=True):
        require(
            (shot["w"], shot["h"]) == (982, 552)
            and sha(folder / sub / file) == shot["sha256"],
            "Changed capture",
        )


def inputs():
    report = read(SWEEP / "report.json", REPORT)
    require(report["id"] == CONTROL and report["length"] == END, "Changed sweep")
    entries = validate_review(read(HOME / "review.json", REVIEW), stations())
    expected = set(stations(BEGIN - 100))
    frames = {}
    for row in report["frames"]:
        key = row["m"], row["side"]
        if key in expected:
            require(key not in frames, "Duplicate camera")
            verify_frame(row, SWEEP)
            frames[key] = row
    require(expected == set(frames), "Incomplete sweep")
    return entries, frames


def samples():
    files = {k: field.HOME / (k + ".npz") for k in PINS}
    for k, path in files.items():
        require(sha(path) == PINS[k], f"Changed {k} register")
    with np.load(files["sites"]) as data:
        take = (data["timed"] >= BEGIN) & (data["timed"] <= END)
        result = {k: data[k][take] for k in data.files}
    with np.load(files["limits"]) as d:
        require(d["sites"].item() == PINS["sites"], "Different site order")
        for key in ("pavement_m", "soft_m", "hard_m"):
            result[key] = d[key][take]
    for key in ("banks", "field"):
        with np.load(files[key]) as d:
            result[key] = d["state"][take]
    obs = result["obs"]
    require(
        obs.shape == (take.sum(), 4)
        and np.all(obs[:, 1:] <= obs[:, :1])
        and np.all(obs <= 9)
        and np.isin(result["banks"], [0, 11, 12]).all(),
        "Observation or hold encoding changed",
    )
    return result


def counts(values):
    return dict(sorted(collections.Counter(values.tolist()).items()))


def tally(data, take):
    ids = np.flatnonzero(take)
    obs = data["obs"][ids]
    field_state = np.asarray(field.REASONS)[data["field"][ids]]
    return {
        "samples": len(ids),
        "habitat_prior": counts(data["habitat"][ids]),
        "direct_265mm": int((abs(data["residual"][ids]) <= 0.265).sum()),
        "three_neighbours": dict(
            zip(
                ("valid", "low", "middle", "upper"),
                (obs >= 3).sum(0).tolist(),
                strict=True,
            )
        ),
        "earlier_field_filter": counts(field_state),
        "additional_bank_veto": {
            field.REASONS[k]: int((data["banks"][ids] == k).sum()) for k in (11, 12)
        },
        "route_bank_gain_over_01": int((data["gain"][ids] > 0.01).sum()),
    }


def audit():
    reviews, frames = inputs()
    data = samples()
    idx, layers, _ = route.src.registered()
    xy = data["xy"]
    terrain = route.sample_cells(idx, xy)
    red = np.concatenate(
        [
            route.src.field_values(layers, chunk)[:, 0]
            for chunk in np.array_split(xy, 16)
        ]
    )
    before, after = route.material.response(
        terrain[:, 3:6], terrain[:, 6:10], red, terrain[:, -1]
    )
    data["gain"] = (after - before) * route.reserve_fade(xy)
    grade = np.rad2deg(np.arctan(np.linalg.norm(data["terrain"][:, 1:3], axis=1)))
    bank = (data["pavement_m"] >= 0.45) & (data["pavement_m"] < 8) & (grade >= 22)
    records = []
    observed = np.zeros(len(xy), dtype="u1")
    for key in stations():
        selected = bin_mask(data["timed"], data["left"], *key)
        observed += selected
        records.append(
            {
                **reviews[key],
                "guide": frames[key]["views"][0]["guide"],
                "all": tally(data, selected),
                "steep": tally(data, selected & bank),
            }
        )
    require((observed == 1).all(), "Sample lost or counted twice")
    return {
        "id": CONTROL,
        "sources": PINS,
        "sweep": REPORT,
        "review": REVIEW,
        "frames_verified": len(frames) * 2,
        "first_m": BEGIN,
        "last_m": END,
        "steep": tally(data, bank),
        "all": tally(data, observed == 1),
        "notes": [
            "Each row is a sampled location. Its 3 m neighbourhood overlaps other samples.",
            "Earlier field and additional thicket vetoes are separate. Neither describes the final placement count.",
            "Lab and V9 main views both exclude optional thickets. No planting proposed.",
            "Steep means 22 degrees or more, 0.45 to under 8 metres from pavement.",
        ],
        "bins": records,
    }


def write(path, record):
    require(path.resolve().parent == HOME.resolve(), "Use the sector F review folder")
    text = json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    with path.open("x", encoding="utf8", newline="\n") as out:
        out.write(text)
    print(path, sha(path))


if __name__ == "__main__":
    write(HOME / "audit.json", audit())

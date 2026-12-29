"""Generate the private loopback placement diagram from one reviewed rally plan."""

import hashlib
import json
from pathlib import Path

import numpy as np

from touge.acr import _require

REVIEW = Path(".work/skyline/rally-controls/reviewed-v2")
GROUND = Path(".work/skyline/event-ground-v2")
OUTPUT = Path("site/generated/projects/skyline/rally-controls/index.json")
SURVEY = "504f5715d4e4fb3285811a2f509527dea2562fe5387ffe66a200b4b80d375933"
EVENTS = "4b26e753d2769258a40cc76cf86a271344c10f56461ca099341955b13c48955d"
EDGES = "d5f0b3c66c0059299d20552bda025775bf95655a170a8ea00a5b6cadc728c82c"


def pinned(path, digest):
    data = path.read_bytes()
    _require(
        hashlib.sha256(data).hexdigest() == digest, "Changed rally input " + path.name
    )
    return json.loads(data)


def build():
    survey = pinned(REVIEW / "survey.json", SURVEY)
    events = pinned(REVIEW / "events.json", EVENTS)
    files = pinned(GROUND / "register.json", EDGES)
    instances = {a["id"]: a for a in events["instances"]}
    seen = []
    zones = {}
    for window in ("start", "finish", "stop", "layby"):
        placements = []
        for p in survey["placements"]:
            if p["window"] != window:
                continue
            item = instances[p["id"]]
            _require(
                p["ok"]
                and not p["reasons"]
                and p["placed_pivot"] == item["transform"]["position"],
                "Unreviewed rally transform",
            )
            seen.extend([p["id"], *p["attached"]])
            x, _, south = item["transform"]["position"]
            placements.append(
                {
                    "key": p["reference"],
                    "person": p["person"],
                    "side": p["side"],
                    "point": [round(x, 4), round(-south, 4)],
                    "outline": np.round(p["footprint"], 4).tolist(),
                    "guide": round(p["guide_m"], 2),
                    "timed": round(p["timed_m"], 2),
                    "gap": round(p["gaps_m"]["road"], 3),
                    "slope": round(p["contact_slope_deg"], 2),
                    "difference": round(p["max_mismatch_m"] * 1000, 2),
                    "extras": [
                        instances[i]["template"].removeprefix("event_")
                        for i in p["attached"]
                    ],
                }
            )
        f = GROUND / f"{window}.npz"
        _require(
            hashlib.sha256(f.read_bytes()).hexdigest() == files[window],
            "Changed ground cache",
        )
        with np.load(f) as ground:
            path = ground["path"]
            finish = float(ground["finish"])
        points = [p["timed"] for p in placements]
        centre = (min(points) + max(points)) / 2
        span = max(13, (max(points) - min(points)) / 2 + 5)
        cut = path[abs(path[:, 0] - centre) <= span]
        _require(
            len(cut) > 2 and np.all(np.diff(cut[:, 0]) > 0), "Invalid drive direction"
        )
        zones[window] = {"road": cut.round(4).tolist(), "items": placements}
    _require(
        len(instances) == events["count"] == len(seen) == 31
        and set(seen) == set(instances),
        "Lost or repeated rally marker",
    )
    return {
        "version": 1,
        "source": survey["source"],
        "finish": round(finish, 4),
        "count": events["count"],
        "zones": zones,
    }


def main():
    raw = json.dumps(build(), allow_nan=False, separators=(",", ":")).encode()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_bytes(raw)
    print(OUTPUT, len(raw), hashlib.sha256(raw).hexdigest())


if __name__ == "__main__":
    main()

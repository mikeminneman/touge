"""Second scan. Capture the local half of terrain atlas 38 without changing any original sweep."""

import json

import numpy as np

from integrations import sky_relief_review as review
from integrations import sky_relief_trace as trace
from scripts.ground_survey import require
from touge.project import sha

HOME = review.P / "edges"


def run():
    db = review.read(review.P / "depth.json", review.DEPTH)
    doc = trace.trace.control()
    entries = trace.sweep.ordered()
    boxes = trace.fragments(doc)
    views = trace.poses(doc, entries)
    result = []
    for (name, digest), entry, pose in zip(db, entries, views, strict=True):
        require(name == f"{entry['m']}-{entry['side']}", "Wrong camera")
        original = review.P / "depth" / (name + ".npz")
        require(sha(original) == digest, "Regional depth changed")
        trace.sweep.survey.verify_frame(entry, trace.sweep.SWEEP)
        frame = trace.frame(doc, entry, pose, boxes)
        landscape = (
            (frame["slot"] == 38) & (frame["dist"] > 225) & (frame["dist"] < 6200)
        )
        local = landscape & (frame["uv"][:, 0] >= 0.5)
        with np.load(original) as first:
            regional = np.flatnonzero(landscape & ~local)
            require(
                np.array_equal(first["idx"], regional)
                and np.array_equal(first["uv"], frame["uv"][regional])
                and np.array_equal(first["eye"], frame["eye"]),
                "Changed projection or geometry",
            )
        target = HOME / (name + ".npz")
        with target.open("xb") as stream:
            np.savez_compressed(
                stream,
                idx=np.flatnonzero(local).astype("u2"),
                matched=trace.screen(entry)[local],
                **{
                    key: frame[key][local].astype("f4")
                    for key in ["xyz", "norm", "dist", "uv"]
                },
            )
        result.append((name, sha(target)))
        if len(result) % 100 == 0:
            print(len(result), flush=True)
    with (HOME / "manifest.json").open("x", encoding="utf8") as f:
        json.dump(result, f)
    print(sha(HOME / "manifest.json"))


if __name__ == "__main__":
    HOME.mkdir(exist_ok=False)
    run()

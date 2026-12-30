"""Try the video path on four independent synthetic frames. Never write native inputs."""

from __future__ import annotations

import numpy as np
from PIL import Image

from .clip import evidence, import_clip
from .feedback import FIT, TEST, fit, gold, synthetic_view
from .studio import (
    FRAME,
    PRIVATE,
    WEB,
    digest,
    file_entry,
    publish,
    read,
    require,
    safe,
    scores,
    write,
)

ORDER = ("bend", "side", "lane", "approach")


def sequence(trial, name):
    """A stepped calibration reel. Each camera is an explicit keyframe, never interpolate across cuts."""
    import av
    import cv2

    work = PRIVATE / safe(trial)
    path = work / "reel.mkv"
    require(
        not path.exists() and not (work / "reel.json").exists(), "Use fresh benchmark"
    )
    jobs = []
    anchors = []
    with av.open(str(path), "w", format="matroska") as dest:
        stream = dest.add_stream("ffv1", rate=5)
        stream.width, stream.height, stream.pix_fmt = 1280, 720, "bgr0"
        for i, (key, angle) in enumerate(
            zip(ORDER, (3.2, -2.2, 1.7, -4.1), strict=True)
        ):
            pose, target, trans, job = synthetic_view(
                work, key, angle, ("ground", "road", "paint", "touge_vermilion")
            )
            rgb = cv2.warpPerspective(target, trans, (1280, 720))
            frame = av.VideoFrame.from_ndarray(rgb, format="rgb24")
            for packet in stream.encode(frame):
                dest.mux(packet)
            jobs.append(job)
            anchors.append([i / 5, pose["timed_m"]])
        for packet in stream.encode():
            dest.mux(packet)
    write(
        work / "reel.json",
        {
            "frame": FRAME,
            "file": path.name,
            "creator": "Touge",
            "title": "Four synthetic Minami views",
            "license": "Internal render",
            "source": "UE 5.6.1",
            "scope": "local benchmark only",
            "analysis": True,
            "local_review": True,
            "sha256": digest(path),
            "site": "Minami",
            "direction": 1,
            "anchors": anchors,
            "views": jobs,
        },
    )
    import_clip("reel.json", name, fixture=trial)


def masks(folder, case):
    def load(entry):
        p = folder / entry["file"]
        require(
            p.parent == folder and p.resolve() == p and digest(p) == entry["sha"],
            "Wrong mask",
        )
        with Image.open(p) as im:
            a = np.array(im)
        require(a.shape == (1080, 1920) and np.isin(a, [0, 1]).all(), "Bad binary mask")
        return a.astype(bool)

    return tuple(
        load(o)
        for o in [
            case["valid"],
            case["mask"],
            case["variants"]["height"]["mask"],
            case["variants"]["cover"]["mask"],
        ]
    )


def signal(valid, pred, lo, hi):
    # Never compensate for a missing distant canopy by filling a mown strip.
    summary = evidence(valid, pred, lo, hi)
    n = summary["usable"]
    require(
        n >= 128 and n >= 0.25 * summary["changed"],
        "Too little evidence where the low layer changes",
    )
    return [n, summary["full_votes"]]


def cases_for_fit(data):
    require(
        data.get("kind") == "clip"
        and data.get("frame") == FRAME
        and data.get("schema") == 1,
        "Wrong clip",
    )
    cases = {c["camera"]: c for c in data["cases"]}
    require(
        len(cases) == len(data["cases"])
        and set(ORDER) <= cases.keys()
        and all(c["site"] == "Minami" for c in cases.values()),
        "Need three independent Minami driver views and the separate lane check",
    )
    return cases


def propose(trial, name):
    folder = WEB / safe(name)
    index = folder / "index.json"
    data = read(index)
    cases = cases_for_fit(data)
    require("fit" not in data, "Use the original clip registration")
    samples = [signal(*masks(folder, cases[key])) for key in FIT]
    # A bounded starting point. The area response saturates and is not a direct estimate of plant count.
    # Compute the proposal from the training masks only. Audit flags never enter the estimator.
    require(
        all("low" in cases[key]["checks"] for key in ORDER),
        "Register the clip with local evidence checks",
    )
    flags = {key: cases[key]["checks"]["low"]["flags"] for key in ORDER}
    plan = {
        "clip": safe(name),
        "sha": digest(index),
        "synthetic": data["fixture"],
        "fit": FIT,
        "held": "lane",
        "flags": flags,
        "review_only": True,
        "signals": samples,
        "fraction": fit(samples),
    }
    require(0 < plan["fraction"] < 1, "No interior solution")
    work = PRIVATE / safe(trial)
    require(
        work.resolve() == work and not (work / "video-plan.json").exists(),
        "Use fresh plan",
    )
    if plan["synthetic"]:
        require(
            (work / "reel.mkv").is_file()
            and digest(work / "reel.mkv") == data["credit"]["sha256"],
            "Plan synthetic runs in the directory containing their source renders",
        )
    work.mkdir(parents=True, exist_ok=True)
    write(work / "video-plan.json", plan)
    print(plan)
    return plan


def assess(trial, run, outname):
    """Score a separate UE render on identical masks and on the untouched lane view."""
    work = PRIVATE / safe(trial)
    plan = read(work / "video-plan.json")
    folder = WEB / safe(plan["clip"])
    require(digest(folder / "index.json") == plan["sha"], "Changed reference")
    data = read(folder / "index.json")
    cases = cases_for_fit(data)
    request = read(work / safe(run) / "request.json")
    require(request["fraction"] == plan["fraction"], "Wrong density")

    def write_trial(out):
        import shutil

        from .studio import delta

        checks = {}

        def retain(entry):
            p = folder / entry["file"]
            require(
                p.parent == folder and p.resolve() == p and digest(p) == entry["sha"],
                "Changed source",
            )
            shutil.copyfile(p, out / p.name)

        data["cases"] = [cases[k] for k in ORDER]
        for c in data["cases"]:
            key = c["camera"]
            valid, pred, lo, hi = masks(folder, c)
            pose, low, high, capture = gold(work, key)
            require(
                pose == c["pose"]
                and np.array_equal(low[2], lo)
                and np.array_equal(high[2], hi),
                "Changed pilot",
            )
            for e in [c["image"], c["mask"], c["valid"], *c["models"].values()]:
                retain(e)
            for v in c["variants"].values():
                retain(v["image"])
                retain(v["mask"])
            im, off, mask = capture(run)
            require((delta(off, low[1]) <= 3).all(), "Changed backdrop")
            c["variants"]["candidate"] = {
                "image": file_entry(out, key + "-candidate", im, True),
                "mask": file_entry(out, key + "-candidate-mask", mask),
                "score": scores(pred, mask, valid),
            }
            c["held"] = key not in FIT
            checks[key] = [int(((t ^ pred) & valid).sum()) for t in (lo, mask, hi)]
        data["fit"] = dict(**plan, errors=checks, patches=len(request["subset"]))
        if data["fixture"]:
            # Ground truth is used only for the independent assessment, never for the proposal.
            totals = np.zeros(3, int)
            per_view = {}
            for key in TEST:
                _, lo, hi, capture = gold(work, key)
                truth = capture("target")[2]
                errors = [int((truth ^ im[2]).sum()) for im in (lo, capture(run), hi)]
                totals += errors
                per_view[key] = errors
            data["fit"].update(gold=totals.tolist(), per_view=per_view)
        print(data["fit"])
        write(out / "index.json", data)

    publish(safe(outname), write_trial)

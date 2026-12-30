"""Measure low layer, propose a bounded fraction and score another UE capture on unseen views."""

from __future__ import annotations

import numpy as np

from .camera import camera, lens, project, time_at
from .clip import decode, rectify, source
from .studio import (
    FRAME,
    PRIVATE,
    delta,
    digest,
    file_entry,
    footprint,
    pair,
    picture,
    publish,
    read,
    register,
    require,
    safe,
    scores,
    write,
)

FIT = ("bend", "side", "approach")
TEST = ("lane", "bank", "shelf", "recovery", "inside")


def fit(observations):
    """Through-origin estimate using two endpoint renders. Only approved roots are eligible."""
    x, y = np.asarray(observations, dtype=float).T
    require(
        len(x) >= 2 and np.isfinite([x, y]).all() and x @ x > 0,
        "No measurable low layer",
    )
    return round(float(np.clip(x @ y / (x @ x), 0, 1)), 3)


def gold(work, key):
    h, lo = pair(register("Minami", True), key)
    m, hi = pair(register("Minami"), key)
    require(m == h and np.array_equal(lo[0][1], hi[0][1]), "Different baseline")

    def capture(run):
        folder = work / run
        require(
            read(folder / "receipt.json")["request"] == digest(folder / "request.json"),
            "Wrong render receipt",
        )
        rgb = picture(folder / (key + ".png"))
        off = picture(folder / (key + "-bare.png"))
        require(
            not (delta(off, lo[0][1]) > 3).any(), "Unmatched test camera or lighting"
        )
        return rgb, off, footprint(rgb, off)

    return m, lo[1], hi[1], capture


def synthetic_view(work, key, angle_deg, geometry_types):
    """Project known landmarks for a calibration test. No image-based feature detection."""
    import math

    pose, _, _, capture = gold(work, key)
    target = capture("target")[0]
    k, r, eye = camera(pose)
    angle = math.radians(angle_deg)
    turn = np.array(
        [
            [math.cos(angle), -math.sin(angle), 0],
            [math.sin(angle), math.cos(angle), 0],
            [0, 0, 1.0],
        ]
    )
    src = lens(1280, 720, 86)
    transform = src @ turn @ np.linalg.inv(k)
    # Reserved groups never go into pose fitting.
    ground = PRIVATE.parent / "grass/editor/Exchange"
    geometry = np.vstack(
        [read(ground / (kind + ".json"))["pos"] for kind in geometry_types]
    ) * [0.01, -0.01, 0.01]
    q = (geometry - eye) @ r.T
    geometry = geometry[(q[:, 2] > 4) & (q[:, 2] < 42)]
    pix = project(geometry, src, turn @ r, eye)
    xy = project(geometry, k, r, eye)
    ok = (
        (pix > [35, 35]) & (pix < [1245, 685]) & (xy > [25, 25]) & (xy < [1895, 1055])
    ).all(axis=1)
    geometry, pix = geometry[ok], pix[ok]
    chosen = []
    dist = np.full(len(pix), np.inf)
    for _ in range(28):
        i = np.argmax(dist)
        chosen.append(i)
        dist = np.minimum(dist, np.linalg.norm(pix - pix[i], axis=1))
    marks = [
        {
            "enu_m": geometry[i].tolist(),
            "pixel": pix[i].round(2).tolist(),
            "hold": (n % 3 == 1),
        }
        for n, i in enumerate(chosen)
    ]
    job = {
        "camera": key,
        "hfov": 86,
        "size": [1280, 720],
        "region": [[0, 0], [1280, 0], [1280, 720], [0, 720]],
        "landmarks": marks,
    }
    return pose, target, transform, job


def fixture(work):
    """A genuine decoded video test with known camera roll and field of view, no road footage."""
    import av
    import cv2

    movie = work / "camera.mkv"
    require(not movie.exists(), "Choose a new benchmark")
    pose, target, transform, job = synthetic_view(
        work, "bend", 3.2, ("paint", "touge_vermilion")
    )
    with av.open(str(movie), "w", format="matroska") as dest:
        stream = dest.add_stream("ffv1", rate=10)
        stream.width, stream.height, stream.pix_fmt = 1280, 720, "bgr0"
        for n in range(11):
            shift = np.eye(3)
            shift[0, 2] = (n - 5) * 2
            rgb = cv2.warpPerspective(target, shift @ transform, (1280, 720))
            frame = av.VideoFrame.from_ndarray(rgb, format="rgb24")
            for packet in stream.encode(frame):
                dest.mux(packet)
        for packet in stream.encode():
            dest.mux(packet)
    doc = work / "camera.json"
    write(
        doc,
        {
            "frame": FRAME,
            "file": movie.name,
            "title": "Synthetic Minami control",
            "creator": "Touge",
            "license": "Internal render",
            "source": "UE 5.6.1",
            "scope": "local benchmark only",
            "analysis": True,
            "local_review": True,
            "sha256": digest(movie),
            "site": "Minami",
            "direction": 1,
            "anchors": [[0, 11207], [1, 11217]],
            "views": [job],
        },
    )
    path, manifest = source(doc, work)
    t = time_at(manifest["anchors"], pose["timed_m"], manifest["direction"])
    (item,) = decode(path, [t])
    aligned, valid, _warp, stats = rectify(item[2], manifest["views"][0], pose)
    error = delta(target, aligned)
    stats.update(
        time_s=item[1],
        mean_rgb_max=round(float(error[valid].mean()), 3),
        overlap=round(float(valid.mean()), 4),
    )
    require(stats["mean_rgb_max"] < 14, "Wrong time or registration")
    from PIL import Image

    Image.fromarray(aligned).save(work / "aligned.png")
    write(work / "pose.json", stats)
    return stats


def estimate(work):
    samples = []
    for key in FIT:
        _, lo, hi, capture = gold(work, key)
        target = capture("target")[2]
        samples.append(
            [int(hi[2].sum() - lo[2].sum()), int(target.sum() - lo[2].sum())]
        )
    plan = {"views": FIT, "counts": samples, "fraction": fit(samples)}
    require(0 < plan["fraction"] < 1, "Outside bounded test range")
    write(work / "proposal.json", plan)
    print(plan)


def results(work, out):
    plan = read(work / "proposal.json")
    chosen = read(work / "candidate/request.json")
    require(
        plan["fraction"] == chosen["fraction"],
        "Trial not rendered at suggested density",
    )
    data = []
    for key in (*FIT, *TEST):
        pose, lo, hi, capture = gold(work, key)
        target = capture("target")
        variants = {}
        for label, frames in [
            ("height", lo),
            ("candidate", capture("candidate")),
            ("cover", hi),
        ]:
            im, _, mask = frames
            variants[label] = {
                "score": scores(target[2], mask, np.ones_like(mask)),
                "image": file_entry(out, key + "-" + label, im, True),
                "mask": file_entry(out, key + "-" + label + "-mask", mask),
            }
        data.append(
            {
                "id": "trial-" + key,
                "camera": key,
                "site": "Minami",
                "pose": pose,
                "held": key in TEST,
                "variants": variants,
                "image": file_entry(out, key + "-target", target[0], True),
                "mask": file_entry(out, key + "-truth", target[2]),
            }
        )
    errors = {}
    for label in ("height", "candidate", "cover"):
        samples = [c["variants"][label]["score"] for c in data if c["held"]]
        errors[label] = sum(s["onlyFirst"] + s["onlySecond"] for s in samples)
    summary = {
        "schema": 1,
        "frame": FRAME,
        "kind": "trial",
        "cases": data,
        "errors": errors,
        "proposal": plan,
        "target": len(read(work / "target/request.json")["subset"]),
        "candidate": len(chosen["subset"]),
        "total": 3395,
        "pose_test": read(work / "pose.json"),
    }
    print(summary["errors"], summary["target"], summary["candidate"])
    write(out / "index.json", summary)


if __name__ == "__main__":
    import sys

    work = PRIVATE / safe(sys.argv[1])
    if sys.argv[2] == "estimate":
        estimate(work)
    elif sys.argv[2] == "fixture":
        print(fixture(work))
    elif sys.argv[2] == "score":
        publish(sys.argv[3], lambda out: results(work, out))
    else:
        raise ValueError("Use estimate, fixture or score")

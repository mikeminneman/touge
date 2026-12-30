"""Offline file ingestion. Decoding opens a local file handle and reads only video."""

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .camera import solve, time_at
from .masks import PRIVATE, ROOT, digest, require
from .studio import (
    FRAME,
    file_entry,
    footprint,
    models,
    pair,
    parse,
    picture,
    publish,
    read,
    register,
    safe,
    scores,
    vegetation,
    write,
)

INBOX = ROOT / "data/raw/vegetation-video"


def source(path, base):
    require(
        path.parent.resolve() == base and path.resolve() == path and path.is_file(),
        "Use a registered local manifest",
    )
    m = read(path)
    for k in ["file", "title", "creator", "license", "source", "sha256", "scope"]:
        require(
            isinstance(m.get(k), str) and m[k].strip(),
            "Missing source credit or rights information",
        )
    require(
        m.get("analysis") is True
        and m.get("local_review") is True
        and m.get("frame") == FRAME,
        "Missing analysis/display authorization or wrong route frame",
    )
    p = base / m["file"]
    require(
        p.name == m["file"]
        and p.parent == base
        and p.resolve() == p
        and p.is_file()
        and p.suffix.lower() in {".mkv", ".mp4", ".mov"},
        "Invalid local clip",
    )
    require(digest(p) == m["sha256"], "Clip changed")
    return p, m


def decode(path, targets):
    """Pick nearest PTS, rejecting gaps and extrapolation. No sound is read or written."""
    import av

    ordered = sorted(set(targets))
    require(
        ordered and np.isfinite(ordered).all() and min(ordered) >= 0,
        "No valid time request",
    )
    with (
        path.open("rb") as f,
        av.open(
            f,
            format="matroska" if path.suffix.lower() == ".mkv" else "mov",
            options={"enable_drefs": "0"},
        ) as video,
    ):
        require(len(video.streams.video) == 1, "Expected one picture track")
        stream = video.streams.video[0]
        require(
            stream.width * stream.height <= 3840 * 2160,
            "Use a rectilinear export up to UHD",
        )
        previous = None
        first = None
        for frame in video.decode(video=0):
            require(frame.pts is not None, "Frame with no timestamp")
            t = float(frame.pts * frame.time_base)
            if first is None:
                first = t
            t -= first
            require(
                previous is None or t > previous[0],
                "Non-monotone presentation timestamps",
            )
            while ordered and ordered[0] <= t + 1e-7:
                request = ordered.pop(0)
                ts, image = min(
                    [(t, frame)] + ([previous] if previous else []),
                    key=lambda x: abs(x[0] - request),
                )
                require(abs(ts - request) <= 0.06, "Timestamp gap above 60 ms")
                yield request, ts, image.to_ndarray(format="rgb24")
            if not ordered:
                return
            previous = (t, frame)
        raise ValueError("Clip ends before requested frame")


def rectify(rgb, job, pose):
    import cv2

    height, width = rgb.shape[:2]
    require(job["size"] == [width, height], "Source resolution changed")
    warp, checks = solve(pose, job["landmarks"], width, height, job["hfov"])
    include = Image.new("L", (width, height), 0)
    painter = ImageDraw.Draw(include)
    polygons = [(job["region"], 1)] + [(e, 0) for e in job.get("ignore", [])]
    for points, colour in polygons:
        a = np.asarray(points, dtype=float)
        require(
            a.ndim == 2
            and a.shape[1] == 2
            and len(a) >= 3
            and ((a >= 0) & (a <= [width, height])).all(),
            "Invalid region polygon",
        )
        painter.polygon([tuple(row) for row in points], fill=colour)
    region = (
        cv2.warpPerspective(
            np.asarray(include), warp, (1920, 1080), flags=cv2.INTER_NEAREST
        )
        > 0
    )
    require(region.sum() >= 500, "No matched overlap")
    rgb[~np.asarray(include, dtype=bool)] = 0
    return cv2.warpPerspective(rgb, warp, (1920, 1080)), region, warp, checks


def broad(first, second):
    valid = (first > 0) & (second > 0) & (vegetation(first) == vegetation(second))
    return valid, vegetation(first) & valid


def evidence(valid, pred, lo, hi, truth=None):
    """Separately audit the narrow region affected by changing the low layer."""
    change = lo ^ hi
    usable = change & valid
    total = int(change.sum())
    n = int(usable.sum())
    report = {
        "changed": total,
        "usable": n,
        "full_votes": int(((pred == hi) & usable).sum()),
    }
    flags = []
    if n < 128 or n < 0.25 * total:
        flags.append("Too few comparable pixels")
    if truth is not None:
        errors = int(((pred ^ truth) & usable).sum())
        report.update(errors=errors, known_full=int(((truth == hi) & usable).sum()))
        if n and errors > 0.10 * n:
            flags.append("Local error exceeds 10%")
    else:
        flags.append("Independent labels required")
    report.update(flags=flags)
    return report


def import_clip(manifest, name, *, fixture=None):
    base = INBOX if fixture is None else PRIVATE / safe(fixture)
    movie, m = source(base / manifest, base)
    require(
        m["site"] in ("Minami", "Nagao") and m["direction"] == 1,
        "Only southbound pilot renders are registered",
    )
    reg = register(m["site"], m["site"] == "Minami")

    def build(out):
        jobs = {}
        for job in m["views"]:
            key = safe(job["camera"])
            require(
                key in reg[1] and not reg[1][key]["offset_m"], "Unknown drive camera"
            )
            request = time_at(m["anchors"], reg[1][key]["timed_m"], m["direction"])
            require(
                request not in jobs and key not in [x["camera"] for x in jobs.values()],
                "Duplicate camera/time",
            )
            jobs[request] = job
        engines = models()
        cases = []
        for request, ts, rgb in decode(movie, jobs):
            entry = jobs[request]
            key = entry["camera"]
            pose, frames = pair(reg, key)
            stem = "clip-" + key
            aligned, roi, warp, checks = rectify(rgb, entry, pose)
            available = {
                "original": frames[0],
                "height" if m["site"] == "Minami" else "cover": frames[1],
            }
            if m["site"] == "Minami":
                other = register("Minami")
                if key in other[1]:
                    b, images = pair(other, key)
                    require(
                        b == pose and np.array_equal(images[0][1], frames[0][1]),
                        "Changed studio",
                    )
                    available["cover"] = images[1]
            # Publish only approved pixels. Source media and original identifiers never leave the inbox.
            visible = aligned.copy()
            visible[~roi] = 0
            predictions = parse(out, stem, visible, engines)
            valid, plants = broad(
                *[np.asarray(Image.open(out / o["file"])) for o in predictions.values()]
            )
            valid &= roi
            checks["overlap_share"] = round(float(valid.sum() / roi.sum()), 4)
            truth = None
            if fixture is not None:
                truth = footprint(
                    picture(base / "target" / (key + ".png")),
                    picture(base / "target" / (key + "-bare.png")),
                )
                checks["agreement_truth"] = scores(truth, plants, valid)
            require(valid.sum() >= 500, "No usable agreement inside region")
            variants = {}
            for label, (im, _, mask) in available.items():
                variants[label] = {
                    "image": file_entry(out, stem + "-" + label, im, True),
                    "mask": file_entry(out, stem + "-" + label + "-mask", mask),
                    "score": scores(plants, mask, valid),
                }
            if "height" in available and "cover" in available:
                checks["low"] = evidence(
                    valid, plants, available["height"][2], available["cover"][2], truth
                )
            cases.append(
                {
                    "id": stem,
                    "camera": key,
                    "site": m["site"],
                    "pose": pose,
                    "seconds": ts,
                    "request": request,
                    "checks": checks,
                    "warp": warp.tolist(),
                    "image": file_entry(out, stem, visible, True),
                    "variants": variants,
                    "models": predictions,
                    "valid": file_entry(out, stem + "-valid", valid),
                    "mask": file_entry(out, stem + "-plants", plants),
                }
            )
        require(len(cases) == len(jobs) > 0, "Missing shots")
        write(
            out / "index.json",
            {
                "schema": 1,
                "frame": FRAME,
                "kind": "clip",
                "fixture": fixture is not None,
                "cases": cases,
                "credit": {
                    k: m[k] for k in ("title", "creator", "source", "license", "sha256")
                },
            },
        )

    publish(name, build)


if __name__ == "__main__":
    import sys

    import_clip(
        Path(sys.argv[1]),
        sys.argv[2],
        fixture=sys.argv[3] if len(sys.argv) > 3 else None,
    )

"""CPU terrain-only views of the optional edge variants and fixed control windows."""

import json

import numpy as np
from PIL import Image

from integrations import sky_relief_edge as edge
from integrations import sky_relief_edge_page as page
from integrations import sky_relief_review as review
from integrations import sky_relief_trace as trace
from scripts.ground_survey import require

s = review.s
CASES = ("7500-R", "8650-L", "4100-R", "4150-R", "7550-R", "8450-R", "4250-R")
CHECKS = {
    6: (355, 142, 713, 274),
    13: (291, 319, 404, 333),
    15: (5, 245, 173, 274),
    "13150-L": (482, 385, 778, 469),
}


def strongest(score, width, height):
    """Integral-image sum. Select one crop shared by all four treatments."""
    require(
        score.ndim == 2
        and 0 < height <= len(score)
        and 0 < width <= score.shape[1]
        and np.isfinite(score).all()
        and (score >= 0).all()
        and score.any(),
        "Invalid comparison",
    )
    ii = np.pad(score.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    totals = (ii[height:, width:] - ii[height:, :-width]) - (
        ii[:-height, width:] - ii[:-height, :-width]
    )
    y, x = np.unravel_index(np.argmax(totals), totals.shape)
    return int(x), int(y)


def measure(doc, tex, fields, boxes, camera, pose, options, crop, check):
    f = trace.frame(doc, camera, pose, boxes, 1002, 564)
    valid = (f["slot"] == 38) & (f["dist"] > 255) & (f["dist"] < 4150)
    y, x = np.divmod(np.flatnonzero(valid), 1002)
    frame = {k: f[k][valid] for k in ("xyz", "uv", "norm", "dist")}
    frame["eye"] = f["eye"]
    control = review.evaluate(
        frame, tex, fields, options["fine"][0], variant=review.fine
    )[0]
    after = {
        name: edge.compare(frame, control, *pair) for name, pair in options.items()
    }
    fine, w = after["fine"]
    report = {"projected": len(w), "changes": {}}
    if check:
        x0, y0, x1, y1 = check
        k = (x >= x0) & (x < x1) & (y >= y0) & (y < y1)
        report["control"] = {"box": check, "vista": int(k.sum())}
        require(
            all(np.array_equal(fine[k], rgb[k]) for rgb, _ in after.values()),
            "Fixed window changed",
        )
    # Keep projections fixed. This detects a change of sampling phase or a
    # hard range threshold, independently of pixel resampling and occlusion.
    shifted = {**frame, "eye": f["eye"] + [0.556, 0.0, 0.0]}
    shifted["dist"] = np.linalg.norm(shifted["xyz"] - shifted["eye"], axis=1)
    motion, _ = edge.compare(shifted, control, *options["extended"])
    last = after["extended"][0]
    report["fixed_peak"] = round(
        float(np.max(abs(last - motion) * 255, initial=0.0)), 5
    )
    for name, (rgb, weight) in after.items():
        dy = np.abs((rgb - fine) @ s.LUMA * 255.0)
        report["changes"][name] = [
            int((weight > w + 0.1).sum()),
            int((dy >= 1).sum()),
            int((dy >= 5).sum()),
        ]
    strip = None
    if crop:
        score = np.zeros((564, 1002))
        score[y, x] = np.minimum(10, np.max(abs(last - fine), axis=1) * 255)
        x0, y0 = strongest(score, 236, 139)
        report["window"] = [x0, y0, x0 + 236, y0 + 139]
        visible = (x >= x0) & (x < x0 + 236) & (y >= y0) & (y < y0 + 139)
        samples = []
        for rgb, _ in after.values():
            im = np.full((139, 236, 3), [126.0, 136.0, 154.0])
            im[y[visible] - y0, x[visible] - x0] = rgb[visible] * 255
            samples.append(im)
        strip = np.hstack(samples)
    return report, strip


def trial():
    doc = trace.trace.control()
    fields = s.masks(doc)
    tex = s.camera.textures(doc)[38]
    boxes = trace.fragments(doc)
    views = {str(row["m"]) + "-" + row["side"]: row for row in trace.sweep.ordered()}
    for i in (6, 13, 15):
        m, yaw, pitch = s.POSES[i]
        views[i] = {
            "m": m,
            "yaw": yaw,
            "pitch": pitch,
            "height": 1.4,
            "lateral": -1.45,
            "fov": 81,
        }
    base, obs, alt, _ = page.propose()
    options = {
        "fine": (base, False),
        "charts": (base, True),
        "lp": (obs, True),
        "extended": (alt, True),
    }
    names = [*CASES, *CHECKS]
    poses = trace.poses(doc, [views[k] for k in names])
    output = {}
    strips = []
    for key, pose in zip(names, poses, strict=True):
        row, strip = measure(
            doc,
            tex,
            fields,
            boxes,
            views[key],
            pose,
            options,
            key in CASES,
            CHECKS.get(key),
        )
        output[str(key)] = row
        if strip is not None:
            strips.append(strip)
        print(key, row["changes"]["extended"], row["fixed_peak"], flush=True)
    image = Image.fromarray(np.clip(np.vstack(strips), 0, 255).astype("u1"))
    path = page.TARGET / "inspect.json"
    if path.exists():
        require(
            json.loads(path.read_bytes()) == json.loads(json.dumps(output)),
            "Camera mismatch",
        )
    else:
        with path.open("x", encoding="utf8") as f:
            json.dump(output, f, indent=1, allow_nan=False)
        with (page.TARGET / "inspect.png").open("xb") as stream:
            image.save(stream, "PNG")


if __name__ == "__main__":
    trial()

"""Register a rectified frame to a B43 camera with held-out 3-D landmarks."""

import numpy as np

from .masks import require


def lens(width, height, fov):
    require(
        25 <= fov <= 130 and width > 0 and height > 0,
        "Unknown rectilinear field of view",
    )
    f = width / (2 * np.tan(np.deg2rad(fov / 2)))
    return np.array([[f, 0, width / 2], [0, f, height / 2], [0, 0, 1.0]], float)


def camera(pose):
    # Local east, north, up metres around the UE studio anchor. Image X right, Y down.
    yaw, pitch = np.deg2rad([pose["yaw"], pose["pitch"]])
    c, s = np.cos(yaw), np.sin(yaw)
    a, b = np.cos(pitch), np.sin(pitch)
    axes = np.array([[-s, -c, 0], [b * c, -b * s, -a], [a * c, -a * s, b]])
    eye = np.asarray(pose["position_cm"]) * [0.01, -0.01, 0.01]
    return lens(1920, 1080, pose["fov"]), axes, eye


def project(xyz, k, r, eye):
    q = (xyz - eye) @ r.T
    require((q[:, 2] > 0.05).all(), "Landmark behind camera")
    return (q @ k.T)[:, :2] / q[:, 2:3]


def solve(pose, points, width, height, fov):
    import cv2

    k, r, eye = camera(pose)
    src = lens(width, height, fov)
    world = np.array([p["enu_m"] for p in points], float)
    uv = np.array([p["pixel"] for p in points], float)
    held = np.asarray([p["hold"] for p in points])
    require(
        held.dtype == bool and held.sum() >= 4 and (~held).sum() >= 8,
        "Need eight fit and four independent check points",
    )
    require(
        world.shape == (len(held), 3)
        and uv.shape == (len(held), 2)
        and np.isfinite(world).all()
        and np.isfinite(uv).all()
        and ((uv >= 0) & (uv < [width, height])).all(),
        "Malformed landmarks",
    )
    require(
        len(np.unique(world.round(3), axis=0)) == len(points)
        and len(np.unique(uv.round(1), axis=0)) == len(points),
        "Duplicate landmark",
    )
    for take in (~held, held):
        require(
            np.ptp(uv[take, 0]) > width * 0.12
            and np.ptp(uv[take, 1]) > height * 0.06
            and cv2.contourArea(cv2.convexHull(uv[take].astype("f")))
            > width * height * 0.003,
            "Weak landmark spread",
        )
    rv = cv2.Rodrigues(r)[0]
    tv = (-r @ eye).reshape(3, 1)
    ok, rv, tv, inliers = cv2.solvePnPRansac(
        world[~held],
        uv[~held],
        src,
        None,
        rv,
        tv,
        True,
        iterationsCount=300,
        reprojectionError=width * 0.0025,
        confidence=0.999,
        flags=cv2.SOLVEPNP_ITERATIVE,
    )
    require(
        ok and inliers is not None and len(inliers) >= max(8, 0.85 * (~held).sum()),
        "Landmark calibration failed",
    )
    ids = np.flatnonzero(~held)[inliers.ravel()]
    rv, tv = cv2.solvePnPRefineLM(world[ids], uv[ids], src, None, rv, tv)
    rotation = cv2.Rodrigues(rv)[0]
    centre = (-rotation.T @ tv).ravel()
    distance = float(np.linalg.norm(centre - eye))
    err = np.linalg.norm(project(world, src, rotation, centre) - uv, axis=1)
    # This warp only compensates rotation and intrinsics. Check residual parallax and refuse translation.
    warp = k @ r @ rotation.T @ np.linalg.inv(src)
    warped = cv2.perspectiveTransform(uv[None, :, :], warp)[0]
    reproj = np.linalg.norm(warped - project(world, k, r, eye), axis=1)
    stats = {
        "fit": len(ids),
        "held": int(held.sum()),
        "eye_error_m": round(distance, 5),
        "check_px": round(float(err[held].max()), 3),
        "warp_px": round(float(reproj[held].max()), 3),
    }
    require(
        distance <= 0.40
        and err[held].max() <= 0.003 * width
        and reproj[held].max() <= 7.0
        and reproj[ids].max() <= 7.0,
        f"Camera or independent checks outside tolerance {stats}",
    )
    return warp / warp[2, 2], stats


def anchors(samples, direction):
    values = np.asarray(samples, dtype=float)
    require(
        direction in (-1, 1)
        and values.ndim == 2
        and values.shape[1] == 2
        and len(values) >= 2
        and np.isfinite(values).all()
        and values.min() >= 0
        and (np.diff(values[:, 0]) > 0).all()
        and (direction * np.diff(values[:, 1]) > 0).all(),
        "Invalid time/station order. Split the clip at edits and stops",
    )
    return values


def time_at(samples, station, direction):
    a = anchors(samples, direction)[::direction]
    require(a[0, 1] <= station <= a[-1, 1], "Station outside this continuous shot")
    return float(np.interp(station, a[:, 1], a[:, 0]))

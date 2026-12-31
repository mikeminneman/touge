"""Local V9 driver and reverse checks. Geometry only, no plants or alpha testing."""

import numpy as np

from integrations import sky_civil_edge_source as src
from integrations import sky_verge_camera as cam
from touge.acr import _require

VIEWS = (
    (13050, -31),
    (13065, -31),
    (13083, -149),
    (13100, -31),
    (13130, -31),
    (13150, -31),
    (13165, -149),
)
SIZE = (491, 276)


def pose(path, timed, yaw):
    g = np.interp(timed, path[:, 4], path[:, 0])
    a, p, b = np.stack(
        [np.interp([g - 2, g, g + 5], path[:, 0], path[:, j]) for j in (1, 2, 3)],
        axis=1,
    )
    d = b - a
    direction = np.arctan2(d[1], d[0])
    h = direction - np.deg2rad(yaw)
    forward = 1 if yaw > -90 else -1
    pitch = forward * np.arctan2(d[2], np.linalg.norm(d[:2])) - np.deg2rad(7.0)
    c, s = np.cos(h), np.sin(h)
    t, u = np.sin(pitch), np.cos(pitch)
    eye = p + np.array(
        [-1.45 * forward * np.sin(direction), 1.45 * forward * np.cos(direction), 1.4]
    )
    return eye, np.array([[s, -c, 0], [-t * c, -t * s, u], [u * c, u * s, t]])


def clip(tri, slots):
    z = tri[:, :, 2]
    more = []
    ids = []
    for k in np.flatnonzero((z.min(1) < cam.NEAR) & (z.max(1) >= cam.NEAR)):
        out = []
        for a, b in zip(tri[k], np.roll(tri[k], -1, axis=0), strict=True):
            if a[2] >= cam.NEAR:
                out.append(a)
            if (a[2] >= cam.NEAR) != (b[2] >= cam.NEAR):
                p = a + (b - a) * ((cam.NEAR - a[2]) / (b[2] - a[2]))
                p[2] = cam.NEAR
                out.append(p)
        for i in range(1, len(out) - 1):
            more.append([out[0], out[i], out[i + 1]])
            ids.append(slots[k])
    if more:
        return np.concatenate([tri, more]), np.r_[slots, ids]
    return tri, slots


def views(index, vertices):
    path = np.frombuffer(src.v9.packet(index["drive"]), dtype="<f8").reshape(-1, 6)
    width, height = SIZE
    j, i = np.indices((height, width))
    tx = np.tan(np.deg2rad(47.0))
    ty = tx * height / width
    rays = np.c_[
        ((i.ravel() + 0.5) / width * 2 - 1) * tx,
        (1 - (j.ravel() + 0.5) / height * 2) * ty,
    ]
    report = []
    for timed, yaw in VIEWS:
        eye, frame = pose(path, timed, yaw)
        x, y = eye[:2]
        shapes = [vertices["xyz"].reshape(-1, 3, 3)]
        ids = [np.full(len(vertices) // 3, 100)]
        # Mark the old wire and posts only in the exactly registered replacement cell.
        for slot, v, f in src.v9.triangles(index, (x - 65, y - 65, x + 65, y + 65)):
            if slot in (0, 15, 21, 38):
                continue
            q = v["xyz"][f]
            label = np.full(len(f), slot)
            if slot in (31, 34):
                label[(np.floor(q[:, :, :2].mean(1) / 128) == [25, -66]).all(1)] = 99
            shapes.append(q)
            ids.append(label)
        tri = (np.vstack(shapes) - eye) @ frame.T
        mask = (tri[:, :, 2].max(1) >= cam.NEAR) & (tri[:, :, 2].min(1) < 60)
        for col, limit in enumerate([tx, ty]):
            mask &= (tri[:, :, col] < tri[:, :, 2] * limit).any(1) & (
                tri[:, :, col] > -tri[:, :, 2] * limit
            ).any(1)
        q, s = clip(tri[mask], np.concatenate(ids)[mask])
        z, first = cam.screen_hits(q[s >= 99], s[s >= 99], rays)
        use = (first >= 99) & (z <= 60)

        def project(skip, q=q, s=s, use=use):
            return cam.screen_hits(q[s != skip], s[s != skip], rays[use])[1]

        old, new = project(100), project(99)
        blocked = np.isin(old, [2, 3, 6, 9, 10, 11]) & (new == 100)
        _require(not blocked.any(), "Road or marker hidden")
        report.append(
            {
                "timed_m": timed,
                "yaw": yaw,
                "eye": eye.tolist(),
                "ray_count": int(use.sum()),
                "old_visible": int((old == 99).sum()),
                "stone_visible": int((new == 100).sum()),
                "changed": int(((old == 99) | (new == 100)).sum()),
                "road_or_marker_loss": int(blocked.sum()),
            }
        )
    _require(sum(r["stone_visible"] > 0 for r in report) >= 4, "Unseen alternative")
    return report

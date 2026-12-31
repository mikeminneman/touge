"""CPU reprojection for the V9 driver views. Opaque mesh only, no plants or HUD."""

import numpy as np
import shapely as sh

from integrations import sky_verge_survey as survey
from touge.acr import _require

POSES = {"nagao": (0.0, -4.0), "hakone": (483.0, -4.0)}
NEAR = 0.12  # V9 clip z is 0.24 minus eye-space depth and w equals depth.


def camera(index, name):
    timed, pitch = POSES[name]
    path = np.frombuffer(survey.packet(index["drive"]), dtype="<f8").reshape(-1, 6)
    _require(
        len(path) == 17491 and (np.diff(path[:, 4]) > 0).all(), "Changed driver route"
    )
    guide = np.interp(timed, path[:, 4], path[:, 0])
    a, p, b = np.array(
        [
            np.interp([guide - 2, guide, guide + 5], path[:, 0], path[:, j])
            for j in (1, 2, 3)
        ]
    ).T
    tangent = b - a
    direction = np.arctan2(tangent[1], tangent[0])
    tilt = np.arctan2(tangent[2], np.linalg.norm(tangent[:2])) + np.deg2rad(pitch)
    c, s = np.cos(direction), np.sin(direction)
    t, u = np.sin(tilt), np.cos(tilt)
    eye = p + np.array([-1.45 * s, 1.45 * c, 1.4])
    frame = np.array([[s, -c, 0], [-t * c, -t * s, u], [u * c, u * s, t]])
    return eye, frame


def screen_hits(vertices, slots, rays):
    """Positive depth triangles meeting a sample centre. Resolve by nearest hit."""
    facing = (vertices[:, :, 2] >= NEAR).all(1)
    tri = vertices[facing]
    source = slots[facing]
    projected = tri[:, :, :2] / tri[:, :, 2:]
    pair = sh.STRtree(sh.polygons(projected)).query(
        sh.points(rays), predicate="intersects"
    )
    px, face = pair
    corners = projected[face]
    sides = corners[:, 1:] - corners[:, :1]
    ok = abs(np.linalg.det(sides)) > 1.0e-13
    px = px[ok]
    face = face[ok]
    uv = np.einsum("ij,ijk->ik", rays[px] - corners[ok, 0], np.linalg.inv(sides[ok]))
    depth = 1 / np.sum(np.c_[1 - uv.sum(1), uv] / tri[face, :, 2], axis=1)
    order = np.lexsort((depth, px))
    _, first = np.unique(px[order], return_index=True)
    ids = order[first]
    z = np.zeros(len(rays))
    slot = np.full(len(rays), -1)
    z[px[ids]] = depth[ids]
    slot[px[ids]] = source[face[ids]]
    return z, slot


def capture(index, name, width=491, height=277):
    """Project the front 60 m to a half-resolution display sample grid."""
    eye, frame = camera(index, name)
    x, y = eye[:2]
    tx = np.tan(np.deg2rad(81.0 / 2))
    ty = tx * height / width
    shapes = []
    sections = []
    for slot, v, f in survey.triangles(index, (x - 65, y - 65, x + 65, y + 65)):
        if slot in (0, 15, 21, 38):
            continue
        tri = (v["xyz"][f] - eye) @ frame.T
        keep = (tri[:, :, 2].min(1) < 60) & (tri[:, :, 2].max(1) >= NEAR)
        for j, limit in ((0, tx), (1, ty)):
            keep &= ((tri[:, :, j] - limit * tri[:, :, 2]) < 0).any(1) & (
                (tri[:, :, j] + limit * tri[:, :, 2]) > 0
            ).any(1)
        if keep.any():
            shapes.append(tri[keep])
            sections.append(np.full(keep.sum(), slot))
    # Clip faces crossing the near plane before projection. A clipped
    # quadrilateral is split only for this local ray query.
    tri = np.concatenate(shapes)
    slots = np.concatenate(sections)
    extra = []
    labels = []
    for verts, s in zip(
        tri[tri[:, :, 2].min(1) < NEAR],
        slots[tri[:, :, 2].min(1) < NEAR],
        strict=True,
    ):
        out = []
        for a, b in zip(verts, np.roll(verts, -1, axis=0), strict=True):
            if a[2] >= NEAR:
                out.append(a)
            if (a[2] >= NEAR) != (b[2] >= NEAR):
                pt = a + (b - a) * ((NEAR - a[2]) / (b[2] - a[2]))
                pt[2] = NEAR
                out.append(pt)
        for i in range(1, len(out) - 1):
            extra.append([out[0], out[i], out[i + 1]])
            labels.append(s)
    if extra:
        tri = np.concatenate([tri, extra])
        slots = np.r_[slots, labels]
    j, i = np.indices((height, width))
    rays = np.c_[
        ((i.ravel() + 0.5) / width * 2 - 1) * tx,
        (1 - (j.ravel() + 0.5) / height * 2) * ty,
    ]
    z, slot = screen_hits(tri, slots, rays)
    xyz = eye + np.c_[rays, np.ones(len(rays))] * z[:, None] @ frame
    return {
        "eye": eye,
        "size": np.array([width, height]),
        "world": xyz,
        "slot": slot,
        "depth": z,
    }


def gather(view, d):
    xy = view["world"][:, :2]
    w, h = view["size"]
    uv = np.floor((xy - d["origin"]) / survey.PIXEL).astype(int)
    valid = d["valid"]
    table = np.full(valid.shape, -1)
    table[valid] = np.arange(valid.sum())
    good = (
        ((uv >= 0) & (uv < valid.shape[::-1])).all(1)
        & np.isin(view["slot"], [1, 12])
        & (view["depth"] <= 60)
    )
    j, i = np.indices((h, w))
    ids = np.full(len(xy), -1)
    ids[good] = table[uv[good, 1], uv[good, 0]]
    return ids, ((j > h * 0.40) & (i < w * 0.48)).ravel()

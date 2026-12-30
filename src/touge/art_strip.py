"""A transferable diagnostic road cross section, fully separate from exports.

Use local ENU floats and full original road rows for display. The adjacent
temporary strips share the exact two edge columns. Topology is implicit
only after proving the specific generated grid contract for every face.
"""

import zlib
from hashlib import sha256

import numpy as np


def prove(faces, n, width):
    if (
        width < 2
        or n < 2
        or faces.shape != (2 * (n - 1) * (width - 1), 3)
        or faces.dtype.kind not in "iu"
    ):
        raise ValueError("Unrecognised deck topology")
    half = len(faces) // 2
    for first in range(0, half, 100000):
        last = min(first + 100000, half)
        ordinal = np.arange(first, last)
        start = ordinal + ordinal // (width - 1)
        for offset, tri in [(0, [0, width, width + 1]), (half, [0, width + 1, 1])]:
            if not np.array_equal(
                faces[first + offset : last + offset], start[:, None] + tri
            ):
                raise ValueError("Changed deck triangle or diagonal")


def pack(mesh, capture):
    strip, weights, guide = (capture[k] for k in ("strip", "mask", "rows"))
    n = len(guide)
    if (
        n < 2
        or n != len(mesh["station"])
        or len(mesh["vertices"]) % n
        or not np.isfinite(guide).all()
        or not (np.diff(guide.astype("<f4")) > 0).all()
    ):
        raise ValueError("Unregistered strip rows")
    original = mesh["vertices"].reshape(n, -1, 3)
    width = original.shape[1]
    prove(mesh["faces"], n, width)
    center = mesh["centerline"]
    if (
        strip.shape != (n, 2, 11, 3)
        or weights.shape != (n, 2, 11, 4)
        or weights.dtype != np.uint8
        or weights[:, :, 0, :].any()
        or weights[:, :, :, 2:].any()
        or center.shape != (n, 3)
        or any(not np.isfinite(t).all() for t in (strip, original, center))
        or not np.array_equal(
            original[:, [0, -1]].astype("<f4"), strip[:, :, 0].astype("<f4")
        )
    ):
        raise ValueError("Moved contact or unsupported transfer channel")
    # Temporary IDW strips can fold at sharp turns. Do not draw those cells.
    cols = width + 20
    vertex = np.zeros(
        (n, cols),
        dtype=[
            ("p", "<f4", 3),
            ("living", "u1"),
            ("shade", "u1"),
            ("skip", "u1"),
            ("pad", "u1"),
        ],
    )
    vertex["p"][:, 10 : 10 + width] = original
    for side, section in [(0, slice(9, None, -1)), (1, slice(-10, None))]:
        vertex["p"][:, section] = strip[:, side, 1:]
        vertex["living"][:, section] = weights[:, side, 1:, 0]
        vertex["shade"][:, section] = weights[:, side, 1:, 1]
    for lo in [0, cols - 11]:
        xy = vertex["p"][:, lo : lo + 11, :2].astype(float)
        a, b, c, d = xy[:-1, :-1], xy[1:, :-1], xy[1:, 1:], xy[:-1, 1:]

        def flip(u, v):
            return u[..., 0] * v[..., 1] - u[..., 1] * v[..., 0] <= 0

        flag = flip(b - a, c - a) | flip(c - a, d - a)
        vertex["skip"][:-1, lo : lo + 10] = flag
    path = np.column_stack([guide, center]).astype("<f4")
    clear = np.count_nonzero(vertex["skip"])
    raw = path.tobytes() + vertex.tobytes()
    blob = zlib.compress(raw, level=5)
    return blob, {
        "version": 1,
        "rows": n,
        "width": width,
        "cols": cols,
        "held": int(clear),
        "size": len(raw),
        "bytes": len(blob),
        "digest": sha256(blob).hexdigest(),
        "unpacked": sha256(raw).hexdigest(),
        "deck_faces": len(mesh["faces"]),
    }

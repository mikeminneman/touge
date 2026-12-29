"""Optional, individually raised Hakone gable letters in roof-local metres.

Both photographs show pale capitals on the two shallow runs and a clear peak.
The outlines, spacing, depth and colour are estimates. No font or image is
sampled. The existing warm white, cream and terracotta atlas tiles suffice.
"""

from functools import cache
from itertools import pairwise

import numpy as np
import shapely as sh

from integrations.toll_geometry import X, Y, Z
from touge.acr import _require

CAP_M = 0.42
GAP_M = 0.38
RELIEF_M = 0.035
INSET_M = 0.003

# Original Roman capitals in hundredths of the cap height. Each line is one
# contour, traced in an XY drawing plane with Y up. Only A and O have counters.
_OUTLINES = {
    "H": """
        0 0  0 7  8 9  8 91  0 93  0 100  33 100  33 93  25 91
        25 58  57 58  57 91  49 93  49 100  82 100  82 93  74 91
        74 9  82 7  82 0  49 0  49 7  57 9  57 46  25 46  25 9  33 7  33 0
    """,
    "A": """
        0 0  0 7  7 9  37 100  51 100  81 9  88 7  88 0  52 0
        52 7  62 9  56 28  26 28  20 9  30 7  30 0
        / 30 40  52 40  41 76
    """,
    "K": """
        0 0  0 7  8 9  8 91  0 93  0 100  33 100  33 93  25 91
        25 52  59 91  50 93  50 100  83 100  83 93  75 91  46 58
        78 9  85 7  85 0  50 0  50 7  58 9  34 46  25 36  25 9  33 7  33 0
    """,
    "N": """
        0 0  0 7  8 9  8 91  0 93  0 100  26 100  63 33  63 91
        54 93  54 100  83 100  83 93  75 91  75 0  62 0  20 74
        20 9  29 7  29 0
    """,
    "E": """
        0 0  0 7  8 9  8 91  0 93  0 100  67 100  68 76  60 76
        56 89  25 89  25 58  46 58  48 68  56 68  56 37  48 37  46 47
        25 47  25 11  57 11  62 26  70 26  68 0
    """,
    "Y": """
        22 0  22 7  33 9  33 41  6 91  0 93  0 100  35 100  35 93
        26 91  45 54  64 91  55 93  55 100  84 100  84 93  78 91
        50 41  50 9  61 7  61 0
    """,
    "L": """
        0 0  0 7  8 9  8 91  0 93  0 100  35 100  35 93  25 91  25 11
        54 11  59 27  67 27  65 0
    """,
    "I": "0 0  0 7  10 9  10 91  0 93  0 100  37 100  37 93  27 91  27 9  37 7  37 0",
}


def _curve(start, *segments):
    """Cubic outline segments, with straight cuts at the ends of the S."""
    points = [np.array(start)]
    for segment in segments:
        if len(segment) == 2:
            points.append(np.array(segment))
            continue
        a = points[-1]
        b, c, d = np.reshape(segment, (3, 2))
        for t in (0.2, 0.4, 0.6, 0.8, 1.0):
            s = 1 - t
            points.append(s**3 * a + 3 * t * s**2 * b + 3 * t**2 * s * c + t**3 * d)
    return points


@cache
def _glyph(char):
    if char == "O":
        t = np.arange(24) * np.pi / 12
        uv = np.column_stack([np.cos(t), np.sin(t)])
        rings = [(41, 50) + uv * r for r in ((41, 51), (23, 40))]
    elif char == "S":
        rings = [
            _curve(
                (58, 71),
                (54, 84, 49, 90, 35, 90),
                (25, 90, 18, 85, 18, 76),
                (18, 55, 68, 58, 68, 29),
                (68, 9, 53, -1, 33, -1),
                (19, -1, 8, 3, 1, 8),
                (0, 32),
                (9, 32),
                (13, 17, 21, 10, 34, 10),
                (46, 10, 52, 17, 52, 25),
                (52, 46, 2, 42, 2, 73),
                (2, 91, 17, 101, 35, 101),
                (48, 101, 59, 97, 66, 93),
                (66, 71),
            )
        ]
    else:
        rings = [
            np.fromstring(ring, sep=" ").reshape(-1, 2)
            for ring in _OUTLINES[char].split("/")
        ]
    shape = sh.orient_polygons(sh.Polygon(rings[0], rings[1:]))
    _require(shape.is_valid, "Invalid Hakone letter outline")
    triangles = sh.orient_polygons(sh.constrained_delaunay_triangles(shape))
    _require(abs(triangles.area - shape.area) < 1e-6, "Inconsistent Hakone letter fill")
    return shape, triangles


def _fascias(g):
    """Check all eight original sign faces before changing any of them."""
    faces = g.parts.get("roof", [])
    _require(g.roof.get("knee_m") and faces, "Expected a complete Hakone gable")
    knee = g.roof["knee_m"]
    ends = (-7.94, -knee, 0.0, knee, 7.94)
    result = {}
    for i, key in enumerate(("HAKO", "NE", "SK", "YLINE")):
        candidates = [
            j for j, (_, uv) in enumerate(faces) if np.array_equal(uv, g.tiles[key])
        ]
        _require(len(candidates) == 2, "Missing or repeated Hakone fascia")
        for j in candidates:
            points, _ = faces[j]
            side = 1 if points[0, 0] > 0 else -1
            p, q = [g.point(side, side * y) for y in ends[i : i + 2]]
            expected = (
                np.array([p, q, q, p])
                + side * 0.052 * X
                + np.outer([0.10, 0.10, -0.58, -0.58], Z)
            )
            _require(
                (side, i) not in result
                and points.shape == (4, 3)
                and np.allclose(points, expected, atol=1e-7, rtol=0),
                "Moved or mirrored Hakone fascia",
            )
            result[side, i] = j
    return result


def _solid(char, origin, right, up, normal, tiles):
    """Closed solid with independent contour edges and hard cap normals."""
    shape, triangles = _glyph(char)

    def plane(points):
        x, y = np.asarray(points).T
        return origin + CAP_M / 100 * (np.outer(x, right) + np.outer(y, up))

    for triangle in triangles.geoms:
        xy = np.asarray(triangle.exterior.coords)[:3]
        p = plane(xy)
        # Use continuous UVs across the face. The atlas has subtle weathering.
        tl, tr, _, bl = tiles["white"]
        uv = (
            tl
            + np.outer(0.12 + 0.0076 * xy[:, 0], tr - tl)
            + np.outer(0.88 - 0.0076 * xy[:, 1], bl - tl)
        )
        # Station.meshes reverses its input winding. Face the cap outwards.
        yield (p + RELIEF_M * normal)[::-1], uv[::-1]
        yield p - INSET_M * normal, tiles["cream"][:3]
    for ring in sh.get_rings(shape):
        points = plane(ring.coords)
        for a, b in pairwise(points):
            yield (
                np.array(
                    [
                        a + RELIEF_M * normal,
                        b + RELIEF_M * normal,
                        b - INSET_M * normal,
                        a - INSET_M * normal,
                    ]
                ),
                tiles["cream"],
            )


def _word(points, side, text, tiles):
    run = points[1] - points[0]
    span = np.linalg.norm(run)
    right = run / span
    normal = np.cross(right, Z)
    normal /= np.linalg.norm(normal)
    up = np.cross(normal, right)
    _require(
        normal @ X * side > 0.99 and right @ Y * side > 0.95 and up @ Z > 0.95,
        "Invalid Hakone letter direction",
    )
    widths = [_glyph(c)[0].bounds[2] * CAP_M / 100 for c in text]
    length = sum(widths) + GAP_M * (len(text) - 1)
    margin = (span - length) / 2
    _require(margin > 0.24, "Hakone lettering crosses the fascia knee")
    start = points.mean(axis=0) - right * length * 0.5 - up * CAP_M * 0.5
    run_offset = 0.0
    parts = []
    letters = []
    for char, width in zip(text, widths, strict=True):
        anchor = start + right * run_offset
        parts.extend(_solid(char, anchor, right, up, normal, tiles))
        letters.append({"letter": char, "base_m": anchor.tolist(), "width_m": width})
        run_offset += width + GAP_M
    return parts, {
        "side": side,
        "word": text,
        "right": right.tolist(),
        "up": up.tolist(),
        "normal": normal.tolist(),
        "margin_m": float(margin),
        "letters": letters,
    }


def apply(g):
    """Apply once to a fresh Hakone Station after layout and before mesh export.

    Return a JSON-safe receipt. Each base is the lower-left of the capital's
    metric box on the board. The rounded letters have a 1% optical overshoot.
    """
    faces = _fascias(g)
    roof = g.parts["roof"]
    additions, runs = [], []
    for side in (-1, 1):
        for index, word in ((0, "HAKONE"), (3, "SKYLINE")):
            pieces, run = _word(roof[faces[side, index]][0], side, word, g.tiles)
            additions.extend(pieces)
            runs.append(run)
    for j in faces.values():
        roof[j] = roof[j][0], g.tiles["terra"]
    roof.extend(additions)
    return {
        "frame": "Hakone roof-local metres, X forward, Y left, Z above centre grade",
        "cap_m": CAP_M,
        "gap_m": GAP_M,
        "relief_m": RELIEF_M,
        "inset_m": INSET_M,
        "triangles_added": sum(len(p) - 2 for p, _ in additions),
        "runs": runs,
    }

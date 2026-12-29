"""Photo-informed construction details. All dimensions below are visual estimates.

Only Station's survey profile, axes and ground trend come directly from laser fits.
The cabin and plinths do not change the archived kerbs, road, paint or collision.
"""

from itertools import pairwise

import numpy as np

from integrations.toll_geometry import X, Y, Z

SIDES = (-1, 1)


def roof_shell(g, north):
    """Common top edge between adjacent facets, including the folded rain channel."""
    g.group = "roof"
    for i, (lo, hi) in enumerate(pairwise(g.y)):
        q = np.array([g.point(-1, lo), g.point(1, lo), g.point(1, hi), g.point(-1, hi)])
        if north:
            depth = np.where(abs(q[:, 1]) > 8, q[:, 2] - 5.27, 0.46)[:, None]
            g.skin(
                "tin" if i in (4, 5, 6, 7) else "seal",
                q,
                q - depth * Z,
                sides="terra",
                base="soffit",
            )
        else:
            g.skin("steel", q, q - 0.31 * Z, sides="lip", base="cream")
        # Standing seams follow the fall. They terminate inside the folded edges.
        if not north or i in (4, 5, 6, 7):
            for x in np.linspace(
                -6.85 if north else -3.76, 6.85 if north else 3.76, 33 if north else 21
            ):
                g.bar(
                    "terra" if north else "seal",
                    [x, lo, g.top(x, lo) + 0.01],
                    [x, hi, g.top(x, hi) + 0.01],
                    0.029,
                    0.033,
                )
    for side in SIDES:
        y = side * g.y[-1]
        a, b = g.point(-1, y), g.point(1, y)
        g.bar(
            "terra" if north else "lip",
            a - Z * 0.19,
            b - Z * 0.19,
            0.08,
            0.44 if north else 0.37,
        )
        g.bar("cream" if north else "iron", a - Z * 0.42, b - Z * 0.42, 0.09, 0.042)


def gable(g):
    roof_shell(g, True)
    for side in SIDES:
        # Fascia projects away from the centre on both approaches.
        # Each word reads left-to-right in the facing direction.
        edges = np.array([-7.94, -g.y[7], 0, g.y[7], 7.94]) * side
        for a, b, word in zip(
            edges[:-1], edges[1:], ("HAKO", "NE", "SK", "YLINE"), strict=True
        ):
            p, q = g.point(side, a), g.point(side, b)
            g.panel(
                word,
                (p + q) / 2 + 0.052 * side * X - 0.24 * Z,
                q - p,
                Z * 0.68,
                0.088,
                "terra",
            )
            g.bar("cream", p - 0.58 * Z, q - 0.58 * Z, 0.064, 0.028)
            g.bar("terra", p + 0.094 * Z, q + 0.094 * Z, 0.07, 0.032)
        for x in np.linspace(0.75, 6.05, 13):
            a = side * x
            g.bar(
                "seal",
                [a, -7.92, g.top(a, -7.92) - 0.47],
                [a, -3.06, g.top(a, -3.06) - 0.47],
                0.028,
                0.043,
            )
            g.bar(
                "seal",
                [a, 3.06, g.top(a, 3.06) - 0.47],
                [a, 7.92, g.top(a, 7.92) - 0.47],
                0.028,
                0.043,
            )
    # Open triangular bays under the ridge, with sunlight passing through.
    g.bar(
        "iron", [-7.7, 0, g.top(0, 0) - 0.50], [7.7, 0, g.top(0, 0) - 0.50], 0.15, 0.12
    )
    for x in (-6.10, 0, 6.10):
        g.box("terra", x, 0, 6.19, 0.29, 6.65, 0.39)
        g.box("iron", x, 0, 5.99, 0.33, 6.68, 0.06)
        g.bar("iron", [x, 0, 6.29], [x, 0, 8.29], 0.073)
        for s in SIDES:
            g.bar("iron", [x, 0, 7.7], [x, s * 2.79, 6.31], 0.075)
            g.bar("iron", [x, 0, 8.28], [x, 3.19 * s, g.top(x, 3.19 * s) - 0.49], 0.135)
            g.bar("terra", [x, 3.10 * s, 6.28], [x, 7.78 * s, 5.32], 0.29, 0.37)
            g.bar("iron", [x, 3.10 * s, 6.09], [x, 7.78 * s, 4.95], 0.31, 0.06)
    g.group = "frame"
    for s in SIDES:
        y = 7.76 * s
        for x in (-6.10, 0, 6.10):
            # Six measured outer face clusters, taper and inward return inferred.
            g.bed(
                x,
                y,
                1.16,
                0.99,
                [(-0.52, 0, ""), (0.38, 0.016, "cast"), (0.46, 0.066, "stone")],
            )
            square = np.array([[-1, -1, 0], [1, -1, 0], [1, 1, 0], [-1, 1, 0]])
            g.skin(
                "stone",
                [x, y, 5.15] + square * [0.205, 0.217, 0],
                [x, y, 0.32] + square * [0.387, 0.414, 0],
            )
            g.box("iron", x, y, 5.02, 0.53, 0.54, 0.18)
            g.box("seal", x, y, 4.86, 0.48, 0.50, 0.13)
        # Wing walls and glazed lower courses, stepped below the roof.
        for d in SIDES:
            steps = np.linspace(0, 9.44, 22)
            height = 4.4 - 0.046 * steps**2
            for i, (p, q) in enumerate(pairwise(steps)):
                h, k = height[i : i + 2]
                a = np.array([p * d, y, h])
                b = np.array([q * d, y, k])
                g.bar("seal", a, b, 0.275, 0.095)
                if d < 0:
                    a, b = b, a
                top = np.array(
                    [a - 0.108 * Y, b - 0.108 * Y, b + 0.108 * Y, a + 0.108 * Y]
                )
                bottom = top.copy()
                bottom[:, 2] = -0.36
                g.skin("stone", top, bottom)
            for side in SIDES:
                v = y + 0.115 * side
                g.box("glass1", 3.05 * d, v, 0.96, 5.51, 0.037, 1.07)
                for z in (0.42, 0.69, 0.96, 1.23, 1.50):
                    g.box("seal", 3.05 * d, v, z, 5.55, 0.057, 0.037)
                for dx in np.linspace(0.29, 5.81, 12):
                    g.box("seal", d * dx, v, 0.96, 0.026, 0.063, 1.11)
        g.bar("seal", [-6.23, y, 5.11], [6.23, y, 5.11], 0.3, 0.26)


def ash_canopy(g):
    roof_shell(g, False)
    a = g.half[0]
    for side in SIDES:
        g.bar(
            "lip",
            g.point(side, g.y[0]) + Z * 0.008,
            g.point(side, g.y[1]) + Z * 0.008,
            0.061,
            0.056,
        )
        for y in np.linspace(-7.5, 7.5, 7):
            p = g.point(side, y) + X * 0.012 * side
            g.bar("iron", p, p - Z * 0.31, 0.022)
        for x in (-3.53, -1.4, 0, 1.4, 3.53):
            g.bar(
                "seal",
                [x, 0, g.top(x, 0) - 0.32],
                [x, 8.48 * side, g.top(x, 8.48 * side) - 0.32],
                0.025,
            )
    # Twin hangers on each enamel letter plate. Only the Pass approach
    # establishes this legend. The opposite fascia is left plain.
    for i, char in enumerate("芦ノ湖スカイライン"):
        y = (i - 4) * 0.96
        p = g.point(1, y) - 0.11 * X
        g.panel(char, p + 0.464 * Z, 0.748 * Y, 0.758 * Z, 0.05, "steel")
        for d in SIDES:
            q = p + 0.252 * d * Y - 0.041 * X
            g.bar("iron", q - 0.04 * Z, q + 0.66 * Z, 0.035)
            g.bar("seal", q + 0.47 * Z, q - 0.35 * X, 0.027)
    for x in (-2.31, 2.31):
        z = g.top(x, 0) - 0.535
        for off, h, b in (
            (0, 0.47, 0.235),
            (0.205, 0.065, 0.39),
            (-0.205, 0.065, 0.39),
        ):
            g.bar("cream", [x, -6.14, z + off], [x, 6.14, z + off], b, h)
        for y in (-6.12, 6.12):
            g.bar("seal", [x, y, z], [x * 1.58, y * 1.31, g.top(x, y) - 0.57], 0.064)
    # Destination board hung under the transverse header.
    g.panel("distance", [2.65, -0.48, 3.91], 1.36 * Y, 0.70 * Z, 0.054, "seal")
    for y in (-0.97, 0.01):
        g.bar("seal", [2.61, y, 4.24], [2.31, y, 4.66], 0.052)
    for y in (-1.91, 1.74):
        for x in (-2.81, 2.82):
            g.bar("iron", [x, y, 4.77], [x, y, 5.08], 0.056)
            g.box("seal", x, y, 4.71, 0.49, 0.31, 0.17)
            g.box("lamp", x, y, 4.612, 0.41, 0.249, 0.034)
    g.group = "frame"
    for s in SIDES:
        y = -5.47 if s < 0 else 5.32
        for x in (-2.31, 2.31):
            v = y if s < 0 else y + 0.072 * x
            g.box("cast", x, v, 0.23, 1.05, 1.02, 0.81)
            g.box("white", x, v, 0.61, 1.08, 1.05, 0.28)
            g.box("red", x, v, 0.655, 1.086, 1.056, 0.076)
            for d in SIDES:
                p = [x, v + 0.12 * d, 0.57]
                q = [x, v + 0.71 * d, g.top(x, v + 0.71 * d) - 0.29]
                g.bar("maroon", p, q, 0.47, 0.49)
                # narrow edge returns on the welded box sections
                for k in SIDES:
                    shift = 0.224 * k * X + 0.215 * d * Y
                    g.bar("lip", p + shift, q + shift, 0.043)
                g.box("iron", x, v + 0.71 * d, q[2] - 0.056, 0.49, 0.60, 0.11)
            if x > 0 and s < 0:
                g.panel("rateS", [x + 0.31, v, 2.24], 1.02 * Y, 0.91 * Z, 0.087)
    # Hooded pairs under the overhang. Lens colours do not encode a live phase.
    for s in SIDES:
        for y in (-7.61, -2.75, 2.22, 7.57):
            x = s * (a - 0.36)
            z = g.top(x, y) - 0.58
            g.bar("steel", [x, y, z], [x, y, z + 0.35], 0.065)
            g.box("steel", x, y, z, 0.19, 0.64, 0.315)
            for d in SIDES:
                v = y + 0.154 * d
                g.tube("dark", [x, v, z], [x + s * 0.17, v, z], 0.129)
                g.tube(
                    "ruby" if d * s > 0 else "green",
                    [x + s * 0.17, v, z],
                    [x + s * 0.184, v, z],
                    0.103,
                )
                g.box("iron", x + s * 0.21, v, z + 0.122, 0.25, 0.237, 0.033)


def cabin(g, y, width, length, height, base, *, north=False, secondary=False):
    """A glazed ticket office with a sill, recessed doors and an external tray."""
    g.group = "booth"
    wall = "steel" if north else "tile"
    trim = "lip" if north else "iron"
    end, half = length / 2, width / 2

    def box(mat, x, v, h, a, b, c):
        g.box(mat, x, y + v, base + h, a, b, c)

    box("cast", 0, 0, 0.025, length + 0.06, width + 0.06, 0.16)
    box(wall, 0, 0, 0.486, length, width, 0.828)
    box("dark", 0, 0, 1.46, length - 0.078, width - 0.078, 1.18)
    box("seal", 0, 0, 0.11, length + 0.016, width + 0.016, 0.127)
    box("steel", 0, 0, 0.883, length + 0.07, width + 0.07, 0.071)
    box(wall, 0, 0, (height + 1.97) / 2, length, width, height - 1.97)
    box(trim, 0, 0, height - 0.033, length + 0.18, width + 0.18, 0.15)
    box("steel", 0, 0, height + 0.05, length + 0.21, width + 0.21, 0.04)
    for d in SIDES:
        # Glazed ends looking down each approach, with caulked frames.
        box(trim, d * (end - 0.023), 0, 1.46, 0.085, width - 0.061, 1.17)
        for k in SIDES:
            box(wall, d * (end - 0.071), k * (half - 0.065), 1.45, 0.15, 0.13, 1.16)
            g.panel(
                "glass1" if k > 0 else "glass0",
                [d * (end + 0.025), y + k * (half - 0.12) / 2, base + 1.46],
                d * Y * (half - 0.165),
                Z * 1.01,
                0.014,
                trim,
            )
        box("seal", d * (end + 0.042), 0, 1.78, 0.026, width - 0.216, 0.035)
        box(trim, 0, d * (half - 0.014), 1.46, length - 0.29, 0.07, 1.16)
        # Ticket window and glazed sliding service door, mirrored on the return side.
        for i, (a, b) in enumerate(
            zip([-0.91, -0.28, 0.151, 0.50], [-0.28, 0.151, 0.50, 0.91], strict=True)
        ):
            x = d * (a + b) * end / 2
            w = (b - a) * end - 0.044
            depth = d * (half + 0.029)
            if i == 1:
                box(wall, x, d * (half - 0.024), 1.47, w, 0.18, 1.21)
                box("blue", x, d * (half + 0.077), 1.17, w * 0.75, 0.023, 0.26)
                g.panel(
                    "notice",
                    [x, y + d * (half + 0.093), base + 1.17],
                    -d * X * (w * 0.73),
                    0.25 * Z,
                    0.009,
                )
                box("slat", x, d * (half + 0.02), 0.37, w * 0.78, 0.058, 0.28)
                continue
            if i > 1:
                box(trim, x, depth, 1.03, w + 0.036, 0.057, 1.924)
                box("seal", x, d * (half + 0.066), 0.39, w - 0.065, 0.016, 0.57)
                if i == 3:
                    box(
                        "steel",
                        x - 0.31 * d * w,
                        d * (half + 0.10),
                        0.96,
                        0.03,
                        0.063,
                        0.28,
                    )
                depth = d * (half + 0.079)
            g.panel(
                f"glass{i % 2}",
                [x, y + depth, base + 1.39],
                -d * X * (w - 0.043),
                1.069 * Z,
                0.025,
                trim,
            )
            if i == 0:
                box("seal", x, d * (half + 0.066), 1.77, w, 0.045, 0.043)
                box(trim, x, d * (half + 0.091), 0.989, w * 0.61, 0.15, 0.155)
                box("steel", x, d * (half + 0.11), 0.925, w * 0.85, 0.25, 0.039)
                box("dark", x, d * (half + 0.18), 0.999, w * 0.49, 0.026, 0.057)
                box(
                    "white", x + w * 0.31, d * (half + 0.063), 1.536, 0.18, 0.012, 0.252
                )
        box("seal", 0.34 * d * end, d * (half + 0.059), 2.04, end, 0.154, 0.048)
        box("white", 0.31 * d * end, d * (half + 0.124), 2.11, 0.29, 0.12, 0.105)
        if not north:
            box("seal", d * (end - 0.1), d * (half + 0.051), 1.11, 0.042, 0.042, 2.21)
    if not north and not secondary:
        # Clear the 105 mm projecting corner flashing with the display face.
        g.panel("rateS", [end + 0.134, y, base + 2.11], Y * 1.065, Z * 0.87, 0.126)
    if north:
        box("blue", 0, 0, 2.18, length + 0.033, width + 0.033, 0.18)
        for d in SIDES:
            box("iron", d * (end - 0.12), 0, height + 0.16, 0.22, 0.16, 0.45)
            box("steel", d * (end - 0.076), 0, height - 0.14, 0.135, width + 0.04, 0.62)
            g.panel(
                "rateN",
                [d * (end + 0.134), y, base + height - 0.12],
                d * Y * 1.07,
                Z * 1.02,
                0.159,
            )
            box("dark", d * (end - 0.06), 0, height + 0.725, 0.21, 0.38, 0.742)
            for h, color in ((0.56, "green"), (0.88, "ruby")):
                z = base + height + h
                g.tube("iron", [d * end, y, z], [d * (end + 0.125), y, z], 0.148)
                g.tube(
                    color, [d * (end + 0.125), y, z], [d * (end + 0.135), y, z], 0.112
                )
                box("dark", d * (end + 0.11), 0, height + h + 0.131, 0.246, 0.31, 0.034)


def planting(g, x, y, z, length, skew=0):
    """Small irregular crowns, clipped to a narrow bed, with a continuous soil strip."""
    g.group = "fittings"
    g.bed(
        x,
        y,
        length,
        0.67,
        [(z - 0.08, 0.01, ""), (z + 0.01, 0.011, "soil")],
        skew=skew,
        slope=0.015,
    )
    rng = np.random.default_rng(int(abs(x) * 3123))
    theta = np.arange(8) * np.pi / 4
    for i, u in enumerate(
        np.linspace(-length * 0.39, length * 0.39, int(length / 0.34))
    ):
        centre = np.array(
            [x + u, y + u * skew + rng.uniform(-0.09, 0.09), z + 0.17 + 0.015 * u]
        )
        scale = rng.uniform(0.25, 0.39, 3)
        rings = []
        for h, r in ((-0.77, 0.45), (0.06, 1.0), (0.84, 0.59)):
            points = np.c_[np.cos(theta) * r, np.sin(theta) * r, np.full(8, h)]
            rings.append(
                centre + scale * (points + rng.uniform(-0.26, 0.26, points.shape))
            )
        for j in range(8):
            k = (j + 1) % 8
            for a, b in pairwise(rings):
                g.put(f"leaf{(i + j) % 3}", [b[j], b[k], a[k], a[j]])
            g.put("leaf2", [centre + 1.21 * scale[2] * Z, b[k], b[j]])


def layout(g, name):
    if name == "hakone":
        gable(g)
        g.group = "island"
        for y, width in ((-2.56, 2.04), (2.59, 1.39)):
            g.bed(
                0,
                y,
                22.09,
                width,
                [
                    (-0.24, 0, ""),
                    (0.27, 0.115, "coral"),
                    (0.31, 0.132, "red"),
                    (0.39, 0.166, "coral"),
                    (0.426, 0.181, "red"),
                    (0.51, 0.214, "coral"),
                    (0.534, 0.25, "stone"),
                ],
                slope=0.0164,
            )
        # The wider of the two internal dividers carries the collector cabin.
        # The original driving mesh passes on the far side of the narrower one.
        y = -2.56
        cabin(g, y, 1.36, 4.82, 2.59, 0.52, north=True)
        g.group = "fittings"
        for side in SIDES:
            for v in (y, 2.59):
                x = side * 7.27
                planting(g, x, v, 0.53 + 0.0164 * x, 4.42)
            for v in (y - 0.61, y + 0.61):
                a = [3.24 * side, v, 0.53 + 0.053 * side]
                g.tube("seal", a, a + 0.56 * Z, 0.046)
                g.tube("steel", a + 0.56 * Z, [2.40 * side, v, 1.10], 0.043)
            g.box("hazard", 3.85 * side, y, 0.86, 0.23, 0.42, 0.82)
            g.box("brass", 3.85 * side, y, 1.286, 0.24, 0.44, 0.047)
        return [0, y, 1.82], [4.82, 1.36, 2.59]
    ash_canopy(g)
    g.group = "island"
    # The +v and middle rows follow the archived, more oblique, lane.
    # The detached row outside that lane still follows the laser axis.
    for x, y, length, width, skew in (
        (0, -5.47, 15.45, 1.55, 0),
        (-0.48, -0.93, 17.15, 1.36, 0.083),
        (0.25, 5.32, 14.25, 1.29, 0.074),
    ):
        g.bed(
            x,
            y,
            length,
            width,
            [(-0.39, 0, ""), (0.231, 0.01, "cast"), (0.262, 0.049, "white")],
            skew=skew,
            slope=0.012,
        )
        for s in SIDES:
            d = s * (length * 0.5 - 0.62)
            z = 0.012 * d
            g.bed(
                x + d,
                y + d * skew,
                1.31,
                1.17,
                [
                    (z + 0.17, 0.00, ""),
                    (z + 0.57, 0.105, "hazard"),
                    (z + 0.642, 0.12, "red"),
                    (z + 0.72, 0.14, "white"),
                ],
            )
            if s > 0 and abs(y) < 1:
                g.box("brass", x + d, y + d * skew, z + 1.04, 0.24, 0.28, 0.69)
                for h in (z + 0.88, z + 1.19):
                    g.tube(
                        "dark",
                        [x + d + 0.12, y + d * skew, h],
                        [x + d + 0.18, y + d * skew, h],
                        0.102,
                    )
                    g.box(
                        "seal",
                        x + d + 0.19,
                        y + d * skew,
                        h + 0.104,
                        0.161,
                        0.222,
                        0.029,
                    )
    # Plinth spans the small differences of level on the existing crossfall.
    y = -0.73
    for v in (y, -5.47):
        g.box("cast", 0, v, 0.246, 4.12 if v == y else 3.54, 1.27, 0.157)
    cabin(g, y, 1.21, 4.01, 2.38, 0.282)
    cabin(g, -5.47, 1.19, 3.51, 2.38, 0.282, secondary=True)
    for s in SIDES:
        x = 4.80 * s
        planting(g, x, -0.89 + 0.083 * x, 0.263 + 0.012 * x, 4.03, 0.083)
        planting(g, x, 5.32 + 0.074 * x, 0.263 + 0.012 * x, 2.43, 0.074)
    return [0, y, 1.47], [4.01, 1.21, 2.38]

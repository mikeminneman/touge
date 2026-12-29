"""Small buildings at Nagao and Minami. Dimensions in metres, elevations in LAS Z.

Retain the registered eave outline. The walls below it, fixtures, shutter
spacing and colours are visual interpretations. No photographed pixels.
"""

from collections import defaultdict
from itertools import pairwise

import numpy as np
import shapely as sh
from PIL import Image

from integrations.route_signs import SIZE, rect
from integrations.toll_geometry import Station, X, Y, Z
from touge.acr import _require

# Threshold datums follow displayed foreground at the doors, not a change
# to the ground survey. Side and rear foundation skirts extend into grade.
LEVELS = {"N1": 958.12, "N2": 957.46, "S1": 908.17, "S2": 908.78, "S3": 909.69}
PALETTE = {
    "clay": (153, 78, 55),
    "rust": (111, 53, 41),
    "tin": (73, 86, 94),
    "zinc": (172, 178, 175),
    "rail": (81, 85, 84),
    "edge": (51, 50, 45),
    "soffit": (102, 93, 79),
    "base": (137, 136, 127),
    "mortar": (206, 196, 173),
    "cream": (222, 214, 193),
    "rib": (194, 188, 167),
    "smoke": (109, 105, 92),
    "shutter": (190, 186, 171),
    "sash": (209, 207, 194),
    "glass": (55, 68, 70),
    "shade": (39, 42, 40),
}


def atlas():
    sheet, tiles = Image.new("RGB", (1024, 1024)), {}
    rng = np.random.default_rng(70570105)
    y, x = np.clip((np.indices((256, 256)) - 7) / 242, 0, 1)
    for number, (name, tone) in enumerate(PALETTE.items()):
        grain = 5 if name == "base" else 2
        streak = np.interp(x, np.linspace(0, 1, 78), rng.uniform(0, 1, 78))
        shade = rng.normal(size=x.shape) * grain + (streak - 0.5) * 4
        if name in ("mortar", "rib", "smoke", "cream", "shutter"):
            shade -= 43 * np.exp(-y * 9) + 18 * np.exp((y - 1) * 11)
            shade -= 12 * streak**6 * (1 - y)
        if name in ("rib", "smoke"):
            shade += 8 * np.sin(x * 2 * np.pi * 19) - 11 * ((x * 19) % 1 < 0.12)
        if name == "shutter":
            shade += 15 * np.sin(y * 2 * np.pi * 40) - 17 * ((y * 40) % 1 < 0.17)
            shade -= 35 * np.exp(-np.minimum(x, 1 - x) * 38)
        if name == "base":
            shade -= 16 * np.exp(-y * 4) + 19 * y**2
        if name == "glass":
            shade += 47 * (0.48 - y) + 13 * np.sin(x * 7 + y * 0.3)
            shade += 16 * (np.sin(x * 5 + y * 3) > 0.8)
            shade -= 20 * np.exp(-np.minimum(x, 1 - x) * 15)
        if name in ("clay", "tin", "zinc"):
            shade += (streak - 0.5) * 5 - 8 * y**2
        u, v = 256 * (number % 4), 256 * (number // 4)
        sheet.paste(
            Image.fromarray(np.clip(tone + shade[:, :, None], 0, 255).astype("u1")),
            (u, v),
        )
        tiles[name] = rect(u + 7, v + 7, 242, 242) * (SIZE / sheet.width)
        if name in ("rail", "edge", "sash", "rust", "soffit", "shade"):
            # Narrow roof seams can span many pixels in one direction
            # but less than one across. Keep coarse mips away from adjacent tiles.
            tile = tiles[name]
            tiles[name] = tile.mean(0) + 0.095 * (tile - tile.mean(0))
    return sheet, tiles


def rotation(angle):
    c, s = np.cos(np.radians(angle)), np.sin(np.radians(angle))
    return np.array([[c, s], [-s, c]])


def plan(spec):
    if "outline" in spec:
        return sh.Polygon(spec["outline"])
    a, b = np.array(spec["size"]) * 0.5
    return sh.box(-a, -b, a, b)


def edges(shape):
    for a, b in pairwise(sh.get_coordinates(sh.orient_polygons(shape))):
        if a[0] * b[0] < 0:
            m = a - a[0] / (b[0] - a[0]) * (b - a)
            yield a, m
            yield m, b
        else:
            yield a, b


class House(Station):
    """Local x along travel, y left before the recorded yaw. +Z is up."""

    def __init__(self, record, gate, tiles):
        spec = record["original"]
        self.id = spec["id"]
        self.group = self.id
        self.tiles = tiles
        self.parts = defaultdict(list)
        self.landings = []
        self.shape = plan(spec)
        self.wall = sh.buffer(self.shape, -0.39, join_style="mitre")
        _require(
            self.wall.geom_type == "Polygon" and self.wall.area > 15,
            "Broken eave setback",
        )
        self.angle = rotation(spec["angle_deg"])
        self.centre = np.array(spec["centre"])
        self.fit = record
        self.level = LEVELS[self.id]
        guide = np.array([gate["forward_EN"], gate["left_EN"]])
        self.basis = np.eye(3)
        self.basis[:2, :2] = self.angle @ guide
        self.base = np.r_[self.centre @ guide + gate["origin_EN_m"], self.level]
        self.paint = {
            "N1": "mortar",
            "N2": "rib",
            "S1": "smoke",
            "S2": "rib",
            "S3": "cream",
        }[self.id]
        self.metal = {"N1": "clay", "S3": "zinc"}.get(self.id, "tin")
        self.trim = "rust" if self.id == "N1" else "rail"
        self.flat = not any(spec["slopes"])

    def high(self, p):
        r = self.fit
        x, y = (p @ self.angle + self.centre - r["center_uv_m"]) @ rotation(
            r["yaw_deg"]
        ).T
        return (
            r["z0_m"]
            - self.level
            + x * r["slope_x_lo" if x < 0 else "slope_x_hi"]
            + y * r["slope_y"]
        )

    def eave(self, p, h=0):
        return np.r_[p, self.high(p) + h]

    def shell(self):
        # The N1 stepped outline is orthogonal. Cut at every return and
        # the ridge, keeping a common edge lattice on adjacent roof panels.
        xs, ys = sh.get_coordinates(self.shape).T
        for a, b in pairwise(np.unique(np.r_[xs, 0.0])):
            for c, d in pairwise(np.unique(ys)):
                if sh.contains_xy(self.shape, (a + b) / 2, (c + d) / 2):
                    rim = np.array(
                        [
                            self.eave(np.array(p))
                            for p in [(a, c), (b, c), (b, d), (a, d)]
                        ]
                    )
                    self.put(self.metal, rim[::-1])
                    self.put("soffit", rim - 0.17 * Z)
        for a, b in edges(self.shape):
            top, end = self.eave(a), self.eave(b)
            self.put(self.trim, [top, end, end - 0.17 * Z, top - 0.17 * Z])
            self.bar(self.metal, top - 0.025 * Z, end - 0.025 * Z, 0.044, 0.063)
            if abs(a[0] - b[0]) < 1e-6:
                out = np.sign(b[1] - a[1]) * X
                self.bar(
                    "rail",
                    top + 0.034 * out - 0.16 * Z,
                    end + 0.034 * out - 0.16 * Z,
                    0.109,
                    0.106,
                )
        if not self.flat:
            self.bar(
                self.metal,
                self.eave(np.array([0.0, ys.min()]), 0.014),
                self.eave(np.array([0.0, ys.max()]), 0.014),
                0.17,
                0.085,
            )
        for y in np.arange(ys.min() + 0.25, ys.max() - 0.09, 0.51):
            line = sh.intersection(sh.LineString([(-30, y), (30, y)]), self.shape)
            for run in sh.get_parts(line):
                a, b = sh.get_coordinates(run)
                for x0, x1 in pairwise(sorted({a[0], b[0], np.clip(0.0, a[0], b[0])})):
                    if x1 - x0 > 0.03:
                        self.bar(
                            self.trim,
                            self.eave(np.array([x0, y]), 0.008),
                            self.eave(np.array([x1, y]), 0.008),
                            0.027,
                            0.027,
                        )
        for a, b in edges(self.wall):
            length = np.linalg.norm(b - a)
            u = np.r_[(b - a) / length, 0.0]
            n = np.cross(u, Z)
            top, end = self.eave(a, -0.12), self.eave(b, -0.12)
            bottom = -1.35
            divisions = np.linspace(0, 1, 1 + int(np.ceil(length / 3.1)))
            for t, v in pairwise(divisions):
                p, q = top + t * (end - top), top + v * (end - top)
                # S1 has a physically open bay. Shade its back wall at depth.
                if self.id == "S1" and n[1] < -0.9:
                    self.put(self.paint, [p, q, [*q[:2], 2.02], [*p[:2], 2.02]])
                else:
                    self.put(self.paint, [p, q, [*q[:2], 0.22], [*p[:2], 0.22]])
                    self.put(
                        "base",
                        [
                            [*p[:2], 0.22],
                            [*q[:2], 0.22],
                            [*q[:2], bottom],
                            [*p[:2], bottom],
                        ],
                    )
            self.bar("soffit", top - 0.076 * Z, end - 0.076 * Z, 0.072, 0.19)
            if self.id != "S1" or n[1] > -0.9:
                self.bar("base", np.r_[a, 0.22], np.r_[b, 0.22], 0.085, 0.075)
            if abs(a[0]) > 0.01:
                self.bar(self.trim, np.r_[a, -0.35], top, 0.082, 0.082)
        # Downpipes with elbows landing behind the drip rail.
        for side in (-1, 1):
            x = self.wall.bounds[0 if side < 0 else 2]
            line = sh.intersection(
                self.wall,
                sh.LineString([(x - side * 0.04, -10), (x - side * 0.04, 10)]),
            )
            y = sh.get_coordinates(line)[:, 1].min() + 0.25
            at = np.array([x + side * 0.072, y, 0.0])
            toe = at - 0.34 * Z
            gutter = self.eave(at[:2] + side * 0.356 * X[:2], -0.17)
            neck = at + (gutter[2] - 0.32) * Z
            for a, b in ((toe, neck), (neck, gutter)):
                self.tube("rail", a, b, 0.047, 8)
            for h in (0.42, neck[2] - 0.24):
                self.tube("zinc", at + h * Z, at + (h + 0.047) * Z, 0.056, 8)

    def frontage(self, axis, offset):
        return Face(self, axis, offset)

    def draw(self):
        self.shell()
        a, b, c, d = self.wall.bounds
        front = self.frontage(X, b)
        left = self.frontage(-Y, a)
        right = self.frontage(Y, c)
        if self.id == "N1":
            # Three tall shutters in the raised gable with a lower returning bay.
            for x in (-4.4, -0.69, 3.06):
                front.shutter(x, 3.38, 3.71)
            front.door(-8.18, 1.09, rise=0.186)
            front.landing([-9.35, -6.33], [0.206, 0.206], 1.22, 0.012)
            front.landing(
                [-6.33, -2.55, 1.18, 5.08], [-0.037, -0.029, 0.029, 0.116], 2.03, 0.03
            )
            front.window(-6.9, 1.01, 0.83, 1.15, 2)
            front.grille(-0.7, 4.91, 1.05, 0.43)
            for x in (-5.98, 0.95, 4.56):
                front.lamp(x, 4.22)
            annex = self.frontage(X, -2.51)
            annex.window(-13.4, 2.94, 0.98, 1.43, 4)
            annex.door(-10.86, 1.02)
            annex.landing([-15.2, -12.4, -9.87], [0.023, 0.023, 0.023], 1.39, 0.026)
            for y in (-2.68, 0.52, 3.33):
                right.window(y, 2.42, 1.04, 1.42, 3)
                right.window(y, 2.42, 3.37, 0.86, 3)
            right.utility(2.84)
            self.tube("rail", [0, 0.5, 6.23], [0, 0.5, 8.68], 0.037, 8)
            self.bar("rail", [-0.68, 0.5, 8.66], [0.68, 0.5, 8.66], 0.046, 0.052)
        elif self.id == "N2":
            front.window(-1.85, 2.19, 0.87, 1.33, 3)
            front.door(0.12, 0.99)
            front.window(1.91, 1.91, 0.98, 1.18, 3)
            front.grille(0, 3.23, 0.84, 0.44)
            left.window(2.42, 3.04, 0.92, 1.25, 4)
            left.door(-1.78, 1.18)
            left.landing([-3.19, -0.34], [0.01, 0.01], 1.45, 0.028)
            left.lamp(-1.78, 2.35)
            right.utility(-2.6)
            self.cross_gable()
        elif self.id == "S1":
            self.open_bay(front, b)
            front.landing([-2.39, 0, 2.39], [0.024, 0.024, 0.024], 2.34, 0.019)
            front.grille(0, 2.57, 0.66, 0.36)
            right.window(-1.35, 2.35, 1.02, 0.71, 3)
            left.grille(-1.6, 1.56, 1.68, 0.52)
        elif self.id == "S2":
            front.shutter(-5.41, 3.34, 2.25)
            front.window(-2.02, 2.15, 1, 1.02, 3)
            front.door(0.11, 1.2)
            front.landing(
                [-7.32, -3.5, -0.96, 1.24],
                [-0.077, -0.077, -0.077, -0.077],
                2.02,
                0.055,
            )
            for x in (2.62, 5.75):
                front.window(x, 2.48, 0.94, 1.11, 3)
            front.lamp(0.11, 2.39)
            left.window(1.43, 2.23, 0.87, 1.19, 3)
            right.window(-1.38, 2.19, 0.94, 1.03, 3)
            right.utility(1.3)
            self.box("rail", -0.35, 0.14, 3.16, 0.74, 0.65, 0.43)
            self.tube("zinc", [-0.35, 0.14, 3.28], [-0.35, 0.14, 3.8], 0.189)
            self.box("tin", -0.35, 0.14, 3.83, 0.63, 0.63, 0.12)
        else:
            front.window(-3.18, 2.08, 0.91, 0.93, 3)
            front.door(-1.18, 0.97)
            front.landing(
                [-4.35, -1.78, 0.3, 2.76], [-0.081, -0.081, -0.081, 0.011], 1.45, 0.034
            )
            front.window(1.11, 2.58, 0.88, 1.03, 4)
            front.grille(3.4, 1.63, 0.94, 0.51)
            left.window(0.23, 2.26, 0.85, 1.05, 3)
            right.window(0.55, 1.52, 1, 0.83, 2)
            right.utility(-1.07)
        rear = self.frontage(-X, d)
        rear.grille(0 if self.id != "N1" else 1.0, 1.69, 1.04, 0.4)

    def cross_gable(self):
        # N2: the transverse ridge meets the main roof. Extend only the
        # eave over the approach door, keeping its underlying wall in place.
        for side in [-1, 1]:
            ridge = np.array([-4.77, 1.81, 3.44])
            edge = ridge + side * 2.04 * Y - 0.826 * Z
            q = np.array([ridge, edge, edge + 1.13 * X, ridge + 2.96 * X])
            if side > 0:
                q = q[::-1]
            self.skin("tin", q, q - 0.127 * Z, sides="rail", base="soffit")
            self.bar("rail", ridge, edge, 0.07, 0.098)
            self.put(
                "smoke",
                [
                    ridge + 0.54 * X - 0.12 * Z,
                    edge + 0.54 * X - 0.12 * Z,
                    ridge + 0.54 * X - 0.946 * Z,
                ]
                if side < 0
                else [
                    ridge + 0.54 * X - 0.12 * Z,
                    ridge + 0.54 * X - 0.946 * Z,
                    edge + 0.54 * X - 0.12 * Z,
                ],
            )
        self.box("rail", -4.115, 1.81, 2.505, 0.45, 4.1, 0.125)

    def open_bay(self, face, b):
        for x in (-2.57, 2.57):
            self.box("smoke", x, b, 0.77, 0.57, 0.19, 2.53)
            self.box("sash", x, b - 0.13, 0.77, 0.072, 0.14, 2.53)
            self.box("edge", x * 0.87, b + 1.12, 0.76, 0.08, 2.32, 2.51)
        self.box("shade", 0, b + 2.25, 0.87, 4.72, 0.09, 2.95)
        self.box("edge", 0, b + 1.14, 2.04, 4.56, 2.32, 0.09)
        self.box("base", 0, b + 0.95, -0.17, 4.76, 2.87, 0.39)
        self.box("edge", 0, b - 0.03, 2.043, 4.62, 0.19, 0.105)
        for z in (0.64, 1.18, 1.65):
            self.box("rail", 1.22, b + 2.03, z, 1.53, 0.29, 0.064)
        for x in (0.5, 1.94):
            self.box("rail", x, b + 1.9, 0.903, 0.048, 0.047, 1.79)
        face.lamp(0, 2.21)


class Face:
    """Position wall components with the same outward depth on all four walls."""

    def __init__(self, house, right, offset):
        self.house = house
        self.right = right
        self.out = np.cross(right, Z)
        self.base = np.abs(self.out) * offset

    def point(self, x, z, d):
        return self.base + self.right * x + Z * z + self.out * d

    def trim(self, mat, x, z, w, h, d=0.089, t=0.065):
        self.house.block(mat, self.point(x, z, d), self.right * w, Z * h, self.out * t)

    def sheet(self, mat, x, z, w, h, d):
        start = len(self.house.parts[self.house.group])
        self.house.panel(mat, self.point(x, z, d), self.right * w, Z * h, 0.027, "edge")
        if mat == "glass":
            # Vary the reflection between adjacent sashes without changing the frame.
            part = self.house.parts[self.house.group]
            points, uv = part[start]
            scale = 0.54 + 0.33 * np.cos(x * 2 + z) ** 2
            part[start] = (
                points,
                uv * scale + (1 - scale) * uv[int(abs(x * 17 + z * 2)) % 4],
            )

    def landing(self, offsets, heights, depth, fall):
        """Short sloping concrete panels with joints and a buried perimeter."""
        for (a, h), (b, k) in pairwise(zip(offsets, heights, strict=True)):
            rim = np.array(
                [
                    self.point(a, h - fall, depth),
                    self.point(b, k - fall, depth),
                    self.point(b, k, -0.02),
                    self.point(a, h, -0.02),
                ]
            )
            self.house.skin("base", rim, rim - 0.72 * Z, sides="base")
            self.house.landings.append(rim)
            self.house.bar("rail", rim[0] + 0.002 * Z, rim[3] + 0.002 * Z, 0.016, 0.009)

    def window(self, x, w, sill, h, panes):
        z = sill + h / 2
        self.trim("edge", x, z, w + 0.117, h + 0.119, 0.041, 0.088)
        step = w / panes
        for i in range(panes):
            self.sheet(
                "glass",
                x - w / 2 + step * (i + 0.5),
                z,
                step - 0.018,
                h,
                0.097 + 0.006 * (i % 2),
            )
        for i in range(panes + 1):
            self.trim("sash", x - w / 2 + step * i, z, 0.042, h + 0.064, 0.113, 0.058)
        for side in (-1, 1):
            self.trim("sash", x, z + side * h * 0.5, w + 0.103, 0.049, 0.117, 0.065)
        if h > 1.18:
            self.trim("rail", x, z + h * 0.226, w, 0.036, 0.13, 0.036)
        self.trim("zinc", x, sill - 0.05, w + 0.18, 0.058, 0.096, 0.237)
        self.trim("rail", x, sill + h + 0.089, w + 0.24, 0.064, 0.14, 0.31)

    def shutter(self, x, w, h):
        self.sheet("shutter", x, h / 2 - 0.19, w, h + 0.36, 0.064)
        for side in (-1, 1):
            self.trim(
                "rail", x + side * w / 2, h / 2 - 0.14, 0.123, h + 0.47, 0.105, 0.175
            )
            self.trim(
                "zinc",
                x + side * (w / 2 - 0.081),
                h / 2 - 0.14,
                0.028,
                h + 0.47,
                0.133,
                0.073,
            )
            self.trim("rail", x + side * w * 0.305, 0.33, 0.24, 0.038, 0.102, 0.065)
        self.trim("edge", x, h + 0.035, w + 0.26, 0.197, 0.153, 0.326)
        self.trim("zinc", x, h + 0.149, w + 0.32, 0.193, 0.189, 0.382)
        for z in (0.089, h - 0.079):
            self.trim("rail", x, z, w, 0.067, 0.082, 0.045)

    def door(self, x, w, rise=0):
        self.base += rise * Z
        self.trim("edge", x, 0.91, w + 0.132, 2.38, 0.066, 0.145)
        self.sheet("rail", x, 1.003, w, 2.03, 0.153)
        self.sheet("glass", x, 1.481, w - 0.193, 0.884, 0.171)
        self.trim("zinc", x, 1.47, 0.041, 0.91, 0.194, 0.039)
        self.trim("zinc", x, 1.018, w - 0.115, 0.046, 0.197, 0.043)
        self.trim("sash", x + w * 0.31, 0.916, 0.172, 0.039, 0.216, 0.073)
        self.trim("zinc", x, 0.166, w - 0.06, 0.185, 0.169, 0.028)
        self.trim("base", x, -0.192, w + 0.43, 0.481, 0.294, 0.61)
        self.trim("rail", x, 2.152, w + 0.45, 0.091, 0.279, 0.599)
        self.trim("zinc", x, 2.202, w + 0.49, 0.037, 0.298, 0.616)
        self.base -= rise * Z

    def grille(self, x, z, w, h):
        self.trim("edge", x, z, w + 0.07, h + 0.08, 0.037, 0.087)
        for dz in np.arange(-h * 0.5, h * 0.5, 0.078):
            self.trim("rail", x, z + dz, w, 0.041, 0.105, 0.073)

    def lamp(self, x, z):
        self.trim("edge", x, z, 0.54, 0.16, 0.11, 0.231)
        self.trim("cream", x, z - 0.053, 0.417, 0.098, 0.172, 0.139)

    def utility(self, x):
        self.trim("rail", x, 0.524, 1.134, 0.84, 0.177, 0.389)
        self.trim("sash", x, 0.531, 1.072, 0.799, 0.21, 0.409)
        p = self.point(x - 0.134, 0.51, 0.437)
        self.house.tube("edge", p - 0.031 * self.out, p, 0.308, 20)
        for i in range(-3, 4):
            self.trim(
                "zinc",
                x - 0.134,
                0.51 + 0.074 * i,
                0.59 * np.sqrt(1 - (i / 4) ** 2),
                0.021,
                0.452,
                0.019,
            )
        self.trim("rail", x + 0.352, 0.596, 0.252, 0.541, 0.418, 0.071)
        self.trim("zinc", x + 0.678, 1.14, 0.042, 1.887, 0.083, 0.054)
        for i in (-1, 1):
            self.trim("base", x + i * 0.391, -0.094, 0.18, 0.434, 0.228, 0.512)

"""Small solid modelling primitives in each measured canopy's frame. Metres."""

from collections import defaultdict
from itertools import pairwise

import numpy as np

from integrations.stage_preview import packed
from touge.acr import _require

X, Y, Z = np.eye(3)


class Station:
    def __init__(self, gate, tiles):
        self.tiles = tiles
        self.parts = defaultdict(list)
        self.group = "roof"
        self.roof = roof = gate["roof"]
        self.road = road = gate["road"]
        basis = np.array([gate["forward_EN"], gate["left_EN"]])
        yaw = np.radians(roof["yaw_deg"])
        c, s = np.cos(yaw), np.sin(yaw)
        rotate = np.array([[c, s], [-s, c]])
        self.basis = np.eye(3)
        self.basis[:2, :2] = rotate @ basis
        uv = np.asarray(roof["center_uv_m"])
        vertical = np.array([road["slope_u"], road["slope_v"]])
        self.grade = rotate @ vertical
        self.base = np.r_[
            gate["origin_EN_m"] + uv @ basis, road["z0_m"] + uv @ vertical
        ]
        self.y, self.z = np.array(roof["profile_yz_m"]).T
        self.z = self.z - self.base[2]
        self.half = np.array(roof["profile_lengths_m"]) / 2
        _require(
            np.allclose(self.basis @ self.basis.T, np.eye(3))
            and np.linalg.det(self.basis) > 0
            and np.all(np.diff(self.y) > 0)
            and len(self.half) == len(self.y)
            and np.all(self.z > 4),
            "Invalid toll survey frame",
        )

    def top(self, x, y):
        return np.interp(y, self.y, self.z) + self.roof["slope_x"] * x

    def point(self, side, y):
        x = side * np.interp(y, self.y, self.half)
        return np.array([x, y, self.top(x, y)])

    def put(self, material, points):
        self.parts[self.group].append(
            (np.array(points), self.tiles[material][: len(points)])
        )

    def meshes(self, origin):
        for key, faces in self.parts.items():
            p, uv = zip(*faces, strict=True)
            f = []
            i = 0
            for q in p:
                if len(q) == 4:
                    f.extend(((i, i + 3, i + 2), (i + 2, i + 1, i)))
                else:
                    f.append((i, i + 2, i + 1))
                i += len(q)
            v, index = packed(
                np.vstack(p) @ self.basis + (self.base - origin),
                np.asarray(f),
                np.vstack(uv),
            )
            yield key, v, index.reshape(-1, 3)

    def skin(self, material, top, bottom, *, sides=None, base=None):
        """Rings run anticlockwise as seen from above. Top face runs TL→TR."""
        self.put(material, top[[3, 2, 1, 0]])
        self.put(base or material, bottom)
        for i in range(4):
            j = (i + 1) % 4
            self.put(sides or material, [top[i], top[j], bottom[j], bottom[i]])

    def block(self, mat, centre, u, v, w):
        rim = np.array([-u - v, u - v, u + v, -u + v]) * 0.5 + centre
        self.skin(mat, rim + w * 0.5, rim - w * 0.5)

    def box(self, mat, x, y, z, a, b, h):
        self.block(mat, [x, y, z], X * a, Y * b, Z * h)

    def bar(self, mat, start, end, width, depth=None):
        direction = np.subtract(end, start)
        cross = np.cross(
            Z if abs(direction @ Z) < 0.99 * np.linalg.norm(direction) else X, direction
        )
        cross /= np.linalg.norm(cross)
        up = np.cross(direction, cross) / np.linalg.norm(direction)
        self.block(
            mat,
            (np.add(start, end)) * 0.5,
            direction,
            cross * width,
            up * (depth or width),
        )

    def panel(self, mat, centre, right, up, depth=0.032, frame="seal"):
        normal = np.cross(right, up)
        normal /= np.linalg.norm(normal)
        a = centre + np.array([-right + up, right + up, right - up, -right - up]) * 0.5
        b = a - depth * normal
        self.put(mat, a)
        self.put(frame, b[[1, 0, 3, 2]])
        for i in range(4):
            j = (i + 1) % 4
            self.put(frame, [a[j], a[i], b[i], b[j]])

    def tube(self, mat, start, end, radius, n=12):
        axis = np.subtract(end, start)
        axis = axis / np.linalg.norm(axis)
        a = np.cross(axis, Z if abs(axis[2]) < 0.95 else X)
        a /= np.linalg.norm(a)
        b = np.cross(axis, a)
        theta = np.arange(n) * 2 * np.pi / n
        ring = radius * (np.outer(np.cos(theta), a) + np.outer(np.sin(theta), b))
        lo, hi = ring + start, ring + end
        for i in range(n):
            j = (i + 1) % n
            self.put(mat, [hi[i], hi[j], lo[j], lo[i]])
            self.put(mat, [end, hi[j], hi[i]])
            self.put(mat, [start, lo[i], lo[j]])

    def bed(self, x, y, length, width, levels, *, skew=0, slope=0):
        """Rounded foot with batter, sloping along grade. Each tier has its own rim."""
        dx = (length - width) / 2

        def loop(height, inset):
            angle = np.linspace(-np.pi / 2, np.pi / 2, 9)
            theta = np.r_[angle, angle + np.pi]
            u = np.repeat([float(dx), -float(dx)], 9)
            u += (width * 0.5 - inset) * np.cos(theta)
            return np.column_stack(
                (
                    x + u,
                    y + skew * u + (width * 0.5 - inset) * np.sin(theta),
                    height + slope * u,
                )
            )

        for (z, r, _), (h, k, mat) in pairwise(levels):
            lower, upper = loop(z, r), loop(h, k)
            for i in range(len(upper)):
                j = (i + 1) % len(upper)
                self.put(mat, [upper[i], upper[j], lower[j], lower[i]])
                if h == levels[-1][0]:
                    self.put(mat, [[x, y, h], upper[j], upper[i]])
                if z == levels[0][0]:
                    self.put(mat, [[x, y, z], lower[i], lower[j]])

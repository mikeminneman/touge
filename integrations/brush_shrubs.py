"""Original evergreen understory meshes. Positions are local ENU metres.

Both detail levels follow the same branches. The far mesh replaces each folded
leaf by a broad kite and reduces the stem cross sections. Use a two-sided
material for the leaves. RGB values are sRGB, including a little canopy shade.
"""

from math import cos, pi, sin

import numpy as np

UP = np.array([0.0, 0.0, 1.0])
GOLDEN = pi * (3 - 5**0.5)
# Fraction along the blade and half-width. The small indentations on holly
# are rounded crenations. Skimmia has a longer petiole and nearly entire edges.
SKIMMIA = ((0.12, 0.07), (0.31, 0.64), (0.59, 1), (0.8, 0.78), (0.94, 0.33))
HOLLY = ((0.09, 0.12), (0.26, 0.76), (0.49, 1), (0.61, 0.91), (0.72, 0.96), (0.9, 0.62))


def _radial(angle):
    return np.array([cos(angle), sin(angle), 0.0])


def _unit(v):
    return v / np.linalg.norm(v)


class _Shrub:
    def __init__(self, holly, variant, lod):
        self.holly = holly
        self.variant = variant
        self.far = lod == 1
        self.rand = np.random.default_rng(38771 + 97 * variant + 37 * holly).uniform
        self.xyz, self.rgb, self.faces = [], [], []

    def point(self, p, color):
        self.xyz.append(p)
        self.rgb.append(color)
        return len(self.xyz) - 1

    def stem(self, path, radius, young):
        """Sweep a taper through the bends with a transported radial axis."""
        sides = 3 if self.far else 4 if young else 6
        color = np.array([0.29, 0.32, 0.14] if young else [0.29, 0.22, 0.16])
        axis = _unit(path[1] - path[0])
        u = np.eye(3)[np.argmin(abs(axis))]
        for i, p in enumerate(path):
            along = i / (len(path) - 1)
            if self.far and young and i == len(path) - 1:
                apex = self.point(p, color)
                ring = apex - sides
                for j in range(sides):
                    self.faces.append((ring + j, ring + (j + 1) % sides, apex))
                return
            axis = _unit(path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)])
            u = _unit(u - axis * (u @ axis))
            v = np.cross(axis, u)
            base = len(self.xyz)
            for j in range(sides):
                a = j * 2 * pi / sides
                normal = u * cos(a) + v * sin(a)
                depth = 0.70 + 0.32 * along + 0.12 * normal[2] + 0.07 * sin(3 * a)
                self.point(p + radius * (1 - 0.71 * along) * normal, color * depth)
                if i:
                    lo, hi = base + j - sides, base + (j + 1) % sides - sides
                    self.faces.extend(
                        [(lo, hi, hi + sides), (lo, hi + sides, lo + sides)]
                    )
            if i in (0, len(path) - 1):
                for j in range(1, sides - 1):
                    tri = (base, base + j, base + j + 1)
                    self.faces.append(tri if i else tri[::-1])

    def leaf(self, p, bearing, pitch, length, tint):
        # Draw all variations before choosing the tessellation so shoots and
        # leaf tips agree exactly when the level of detail changes.
        rand = self.rand
        half = length * (rand(0.22, 0.265) if self.holly else rand(0.15, 0.20))
        bow, sway, roll, curl, skew = rand(
            [0.045, -0.038, -0.24, 0.09, -0.10], [0.12, 0.038, 0.24, 0.26, 0.10]
        )
        d = _radial(bearing)
        side = _radial(bearing + pi / 2)
        axis = d * cos(pitch) + UP * sin(pitch)
        normal = UP * cos(pitch) - d * sin(pitch)
        base = self.point(p, tint * 0.64)
        tip = self.point(p + axis * length, tint * 1.04)
        mid = p + length * (0.5 * axis + sway * side + bow * normal)
        if self.far:
            wing = 1.20 * half * (side + roll * normal)
            left = self.point(mid + wing, tint * 0.98)
            right = self.point(mid - wing, tint * 0.9)
            self.faces.extend([(base, right, tip), (base, tip, left)])
            return

        # A bowed midrib, twisted margins and unequal lobes catch the light.
        # Build the two surfaces from base to tip with the upper face CCW.
        def blade(t):
            return p + length * (
                t * axis + 4 * t * (1 - t) * (sway * side + bow * normal)
            )

        lower = self.point(mid if self.holly else blade(0.28), tint * 1.08)
        upper = lower if self.holly else self.point(blade(0.78), tint * 1.14)
        for sign in (-1, 1):
            prev, rib = base, lower
            for t, width in HOLLY if self.holly else SKIMMIA:
                centre = blade(t)
                lift = sign * (roll + 0.22 * (t - 0.5)) - curl
                offset = (
                    half * width * (1 + sign * skew) * (sign * side + lift * normal)
                )
                light = 0.81 + 0.18 * t + 0.06 * sign + 0.12 * roll
                edge = self.point(centre + offset, tint * light)
                tri = (rib, prev, edge)
                self.faces.append(tri if sign < 0 else tri[::-1])
                if t >= 0.5 and rib != upper:
                    tri = (rib, edge, upper)
                    self.faces.append(tri if sign < 0 else tri[::-1])
                    rib = upper
                prev = edge
            tri = (rib, prev, tip)
            self.faces.append(tri if sign < 0 else tri[::-1])

    def shoot(self, anchor, bearing, reach, height, shade):
        rand = self.rand
        tip = anchor + reach * _radial(bearing) + height * UP
        joint = (
            anchor
            + 0.57 * reach * _radial(bearing + rand(-0.25, 0.25))
            + 0.42 * height * UP
        )
        self.stem([anchor, joint, tip], 0.00165 if self.holly else 0.0028, True)
        phase = rand(0, 2 * pi)
        count = int(rand(9, 13) if self.holly else rand(8, 12))
        for j in range(count):
            age = j / (count - 1)
            # Holly carries alternating small leaves along the shoot. Skimmia
            # crowds successive leaves around the terminal bud in a loose rosette.
            t = (
                0.13 + 0.87 * age
                if self.holly
                else 0.42 + 0.58 * (1 - (1 - age) ** 1.45)
            )
            p = (
                anchor + 2 * t * (joint - anchor)
                if t < 0.5
                else joint + (2 * t - 1) * (tip - joint)
            )
            angle = phase + j * GOLDEN + rand(-0.19, 0.19)
            pitch = -0.32 + 0.83 * age + rand(-0.23, 0.25)
            size = rand(0.023, 0.032) if self.holly else rand(0.056, 0.08)
            if j == count - 1:
                pitch += 0.32
                size *= 0.72
            old = [0.146, 0.266, 0.129] if self.holly else [0.157, 0.291, 0.149]
            young = [0.32, 0.432, 0.171] if self.holly else [0.35, 0.467, 0.188]
            tint = np.array(old) * (1 - age**3) + np.array(young) * age**3
            self.leaf(p, angle, pitch, size, tint * shade * rand(0.86, 1.12))

    def grow(self):
        rand = self.rand
        count = 5 + self.variant
        runners = []
        for i in range(count):
            angle = i * GOLDEN + rand(-0.32, 0.32)
            direction = _radial(angle)
            if self.holly:
                # A young, upright multi-stem plant with irregular laterals.
                rise = rand(0.19, 0.30) * (1 - 0.13 * self.variant)
                run = rand(0.045, 0.145) if i else 0.025
                steps = (0.18, 0.36, 0.53, 0.72, 0.86, 1.0)
            else:
                # Lying woody runners turn up out of the litter.
                rise = rand(0.104, 0.195) * (1 - 0.15 * self.variant)
                run = rand(0.14, 0.235) * (1 + 0.11 * self.variant)
                steps = (0.36, 0.67, 1.0)
            start = 0.005 * direction - 0.004 * UP
            path = [start]
            bend = rand(-0.30, 0.30)
            for t in steps:
                lateral = _radial(angle + bend * sin(pi * t) + rand(-0.08, 0.08))
                z = t if self.holly else 0.17 * t + 0.83 * t * t
                path.append(start + run * t * lateral + rise * z * UP)
            self.stem(path, 0.0057 if self.holly else 0.0067, False)
            if not self.holly:
                runners.append((path[1], angle))
            for j, t in enumerate(steps):
                a = angle + (-1) ** j * rand(0.42, 1.36)
                reach = rand(0.04, 0.094) * (1.15 - 0.39 * t)
                height = rand(0.05, 0.097) if self.holly else rand(0.074, 0.139)
                shade = rand(0.76, 0.94) + 0.18 * t
                self.shoot(path[j + 1], a, reach, height, shade)
                if self.holly and j == 4:
                    self.shoot(
                        path[j + 1],
                        angle - (a - angle),
                        reach * 0.79,
                        height * 0.81,
                        shade * 0.93,
                    )
        for node, angle in runners:
            # Short inward-growing shoots break up the opening over the crown.
            self.shoot(
                node,
                angle + rand(1.7, 2.8),
                rand(0.04, 0.085),
                rand(0.13, 0.22),
                rand(0.78, 1.02),
            )


def build(species: str, variant: int, lod: int):
    """Return positions, sRGB colours and CCW triangle indices at a soil pivot."""
    if species not in ("skimmia", "holly") or any(
        type(v) is not int or v not in (0, 1) for v in (variant, lod)
    ):
        raise ValueError("Expected skimmia or holly, variant 0/1 and LOD 0/1")
    shrub = _Shrub(species == "holly", variant, lod)
    shrub.grow()
    return (
        np.asarray(shrub.xyz, dtype=np.float32),
        np.asarray(shrub.rgb, dtype=np.float32),
        np.asarray(shrub.faces, dtype=np.uint32),
    )

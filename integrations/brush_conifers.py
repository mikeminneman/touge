"""Original opaque sugi and hinoki models, rooted at (0, 0, 0) in ENU metres.

Each limb, bole and foliage packet is an outward-wound closed shell. Components
overlap at joints. These are visual assets, not a watertight collision union.
The reference shapes follow the Forestry and Forest Products Research Institute
species accounts. Ages, dimensions, colours and crown architecture are artistic.
"""

from math import cos, pi, sin, sqrt, tau

import numpy as np

UP = np.array([0.0, 0.0, 1.0])


def _axis(angle):
    return np.array([cos(angle), sin(angle), 0.0])


class _Mesh:
    def __init__(self):
        self.xyz, self.color, self.faces = [], [], []

    def point(self, p, rgb):
        self.xyz.append(p)
        self.color.append(rgb)
        return len(self.xyz) - 1

    def bridge(self, a, b):
        for i in range(len(a)):
            self.faces.extend([(a[i - 1], a[i], b[i - 1]), (b[i - 1], a[i], b[i])])

    def cap(self, ring, tip, bottom=False):
        for i in range(len(ring)):
            a, b = ring[i - 1], ring[i]
            self.faces.append((b, a, tip) if bottom else (a, b, tip))

    def stem(self, path, radii, bark, flutes, twist=0.0):
        # Carry longitudinal ridges continuously through each bend.
        axis = UP if twist else path[-1] - path[0]
        u = _axis(twist) if twist else np.cross(axis, UP)
        u = u / np.linalg.norm(u)
        v = np.cross(axis, u)
        v /= np.linalg.norm(v)
        last = None
        for k, (p, r) in enumerate(zip(path, radii, strict=True)):
            ring = []
            for i, f in enumerate(flutes):
                a = tau * i / len(flutes) + k * twist
                rib = p + r * f * (u * cos(a) + v * sin(a))
                light = (1.0 + 1.6 * (f - 1)) * (
                    0.78 + 0.18 * sin(a + 0.3) + 0.10 * (k != 0)
                )
                ring.append(self.point(rib, bark * light))
            if last is not None:
                self.bridge(last, ring)
            else:
                self.cap(ring, self.point(p, bark * 0.55), True)
            last = ring
        self.cap(last, self.point(path[-1], bark * 0.88))

    def foliage(self, base, tip, side, width, depth, leaf, seed, sides, detailed=False):
        # Irregular cross sections around a shoot. Spreading branchlets are
        # flattened in the local vertical plane. Keep the shaded heart dark.
        axis = tip - base
        normal = np.cross(axis, side)
        normal /= np.linalg.norm(normal)
        sections = ((0.33, 0.91), (0.73, 0.78)) if detailed else ((0.48, 1.0),)
        last = None
        for k, (t, scale) in enumerate(sections):
            ring = []
            for i in range(sides):
                a = tau * i / sides + 0.27 * sin(seed + 2.2 * k)
                curve = sin(seed + 4.3 * i + 2.7 * k)
                along = t + curve * 0.085
                spread = scale * (0.96 + 0.14 * sin(seed + i * 1.8 + k))
                point = (
                    base
                    + axis * along
                    + spread * (side * width * cos(a) + normal * depth * sin(a))
                )
                light = 0.79 + 0.21 * along + 0.24 * sin(a) + 0.075 * curve
                ring.append(self.point(point, leaf * light))
            if last is not None:
                self.bridge(last, ring)
            else:
                self.cap(ring, self.point(base, leaf * 0.46), True)
            last = ring
        self.cap(last, self.point(tip, leaf * [1.25, 1.16, 1.03]))


def build(species: str, variant: int, lod: int):
    """Return xyz, opaque sRGB and CCW indices. LOD 0 retains the fine sprays."""
    if species not in ("sugi", "hinoki") or any(
        type(i) is not int or i not in (0, 1) for i in (variant, lod)
    ):
        raise ValueError(
            "Expected sugi or hinoki and integer variant and LOD in {0, 1}"
        )
    cedar = species == "sugi"
    # Choose the entire branch skeleton independently of display detail.
    rng = np.random.default_rng(43217 + variant * 119 + int(cedar) * 83)
    rand = rng.uniform
    height = ((16.8, 14.7) if cedar else (13.4, 15.3))[variant]
    skirt = ((0.24, 0.36) if cedar else (0.31, 0.22))[variant]
    radius = height * ((0.166, 0.186) if cedar else (0.232, 0.209))[variant]
    bole = height * (0.013 if cedar else 0.015)
    bark = np.array([0.42, 0.273, 0.19] if cedar else [0.395, 0.276, 0.195])
    green = np.array([0.205, 0.335, 0.246] if cedar else [0.26, 0.36, 0.187])
    lean = _axis(rand(0, tau)) * height * (0.017 if cedar else 0.031)
    phase = bend = rand(0, tau)
    stations = (0, 0.055, 0.39, 0.71, 0.975)
    # Both trunks and all branches follow this one piecewise-linear spine.
    knots = np.array([*stations, 1.0])
    spine = np.array(
        [
            height * t * UP
            + lean * t**1.5
            + _axis(bend + t * 7) * height * 0.005 * sin(pi * t)
            for t in knots
        ]
    )

    def centre(t):
        return np.array([np.interp(t, knots, axis) for axis in spine.T])

    mesh = _Mesh()
    if not lod:
        stations = sorted((*stations, 0.025, 0.18, 0.31, 0.6, 0.84, 0.92))
    ridges = [
        1 + 0.08 * sin(i * 2.7 + phase) + 0.055 * (-1) ** i
        for i in range(5 if lod else 12)
    ]
    mesh.stem(
        [centre(t) for t in stations],
        [bole * (1 - 0.96 * t + 0.58 * max(0, 1 - t / 0.067) ** 2) for t in stations],
        bark,
        ridges,
        0.043,
    )
    snags = [(rand(0.35, 0.9), rand(-0.03, 0.21)) for _ in range(8)]
    if not lod:
        # Partly self-pruned lower bole. Keep snags short and asymmetric.
        for k, (length, delta) in enumerate(snags):
            t = skirt * (0.51 + 0.057 * k)
            out = _axis(phase + k * 2.4) * length
            p = centre(t)
            mesh.stem(
                [p, p + out * 0.58 + UP * 0.08, p + out + UP * delta],
                [0.047, 0.031, 0.013],
                bark * 0.81,
                [1, 0.95, 1.05],
            )

    tiers = (14 if cedar else 12) - variant
    # The relatively narrow sugi has a tapering spire. Horizontal sprays
    # spread much further up the rounded, egg-shaped hinoki crown.
    for tier in range(tiers):
        phase += rand(0.74, 2.2)
        count = int(rng.integers(4, 7)) if tier < tiers - 2 else 4
        for k in range(count):
            f = (tier + rand(0.07, 0.88)) / tiers
            z = skirt + (0.954 - skirt) * f
            a = phase + tau * (k + rand(-0.23, 0.23)) / count
            envelope = (1 - f) ** 0.81 * (1 + 0.67 * f) if cedar else sqrt(1 - f**1.62)
            sweep = 1 + 0.099 * sin(3 * a + z * 6) + 0.055 * cos(a + variant)
            reach = (
                radius
                * envelope
                * rand(0.79, 1.10)
                * sweep
                * (0.74 + 0.26 * min(1, f * 6))
            )
            outward, side = _axis(a), _axis(a + pi / 2)
            lift = (0.01 + 0.32 * f if cedar else -0.04 + 0.18 * f) + rand(-0.16, 0.21)
            start = centre(z)
            end = start + reach * (outward + UP * lift + side * rand(-0.16, 0.16))
            knee = (
                start
                + 0.48 * (end - start)
                + reach * (UP * rand(-0.09, 0.07) + side * rand(-0.12, 0.12))
            )
            width = reach * rand(0.35, 0.49)
            depth = reach * rand(0.27, 0.38) if cedar else reach * rand(0.18, 0.239)
            depth = min(depth, (height - end[2]) * 0.72)
            seed = rand(0, tau)
            tint = green * rand(0.85, 1.15) * (0.75 + 0.35 * f)
            tint = tint + np.array([0.034, 0.022, -0.017]) * sin(seed * 3 + a)
            if lod:
                mesh.foliage(
                    start, end, side, width * 1.42, depth * 1.07, tint, seed, 5
                )
                continue
            # Save faces on wood buried in the upper canopy. Use those
            # triangles for secondary shoots that affect the silhouette.
            if tier < 3:
                r = max(0.014, 0.028 * reach)
                mesh.stem(
                    [start, knee, 0.29 * knee + 0.71 * end],
                    [r, 0.68 * r, 0.19 * r],
                    bark * 0.84,
                    [1, 1.03, 0.97],
                )
            mesh.foliage(
                start + 0.07 * (knee - start) if tier < 3 else start,
                end,
                side,
                width * 0.66,
                depth * 0.68,
                tint,
                seed,
                5,
                True,
            )
            # Pair staggered lateral shoots with independent inflections.
            # Sugi's lower tips hang. Hinoki branchlets form flattened fans.
            for j in range(6):
                sign = (-1) ** j
                t = 0.15 + j * 0.10 + 0.055 * sin(seed + 3 * j)
                root = start + t * (end - start)
                wing = (
                    width * sign * (1.22 + 0.35 * sin(seed + j * 2.7)) * (1 - 0.33 * t)
                )
                pitch = depth * (
                    1.04 * cos(seed + 2.36 * j) - 0.31
                    if cedar
                    else 0.94 * sin(seed + j)
                )
                tip = (
                    root
                    + (0.325 + 0.10 * sin(seed * 3 + j)) * (end - start)
                    + wing * side
                    + UP * pitch
                )
                cross = np.cross(UP, tip - root)
                cross /= np.linalg.norm(cross)
                mesh.foliage(
                    root,
                    tip,
                    cross,
                    width * 0.36,
                    depth * 0.49,
                    tint * (1.02 + 0.11 * cos(j + seed)),
                    seed + j,
                    4,
                )

    # Keep a common high point and pivot at both levels of detail.
    for i in range(1 if lod else 4):
        top = (
            centre(1)
            if i == 0
            else centre(0.976) + _axis(phase + 2.4 * i) * radius * 0.125
        )
        spread = radius * (0.067 if cedar else 0.13) * (1 if i == 0 else 0.47)
        mesh.foliage(
            centre(0.903),
            top,
            _axis(phase + i * 2.4),
            spread,
            spread,
            green * 1.09,
            phase + i,
            5 if lod else 7,
            not lod,
        )

    return (
        np.asarray(mesh.xyz, dtype=np.float32),
        np.asarray(mesh.color, dtype=np.float32),
        np.asarray(mesh.faces, dtype=np.uint32),
    )

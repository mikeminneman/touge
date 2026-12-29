"""Original silvergrass cutouts. Draw folded leaves, stems and flowering panicles."""

import io
import struct
from math import sqrt
from random import Random

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt

SIDE = 512  # Four independent sprays in a two-by-two atlas.
CLIP = 0.10


def _curve(a, b, c, d, steps=22):
    t = np.linspace(0, 1, steps + 1)[:, None]
    s = 1 - t
    return np.hstack([s**3, 3 * s * s * t, 3 * s * t * t, t**3]) @ np.array(
        [a, b, c, d]
    )


class _Spray:
    """A pile of cut stems, in back-to-front order. Drawing coordinates point up."""

    def __init__(self, variety, scale):
        self.rng = Random(78849 + variety * 9577)
        self.size = SIDE * scale
        self.color = Image.new("RGBA", (self.size, self.size))
        self.surface = Image.new("RGBA", (self.size, self.size))
        self.spec = Image.new("L", (self.size, self.size))
        self.albedo = ImageDraw.Draw(self.color)
        self.nra = ImageDraw.Draw(self.surface)
        self.reflection = ImageDraw.Draw(self.spec)
        self.wind = [0.047, -0.095, 0.036, 0.062][variety]
        self.tall = [0.89, 0.76, 0.81, 0.9][variety]

    def blade(self, path, width, pigment, *, culm=False):
        """Roll the blade slightly along its midrib and taper each half separately."""
        rng = self.rng
        t = np.linspace(0, 1, len(path))
        phase = rng.uniform(0, 6.28)
        roll = 0.72 * np.sin(phase + t * rng.uniform(1, 5.5))
        dx, dy = np.gradient(path, axis=0).T
        axis = np.column_stack([dy, -dx]) / np.hypot(dx, dy)[:, None]
        radius = width * (
            0.5 - 0.17 * t if culm else 0.5 * (1 - t**2.25) * (1 - 0.48 * roll**2)
        )
        center = path * [self.size, -self.size] + [0, self.size]
        offset = axis * radius[:, None] * [self.size, -self.size]
        mid = center + 0.32 * roll[:, None] * offset
        tone = rng.uniform(0.81, 1.09)
        straw = rng.random() < 0.16
        edges = center - offset, center + offset
        for j in range(len(path) - 1):
            lift = min(1.0, max(0.0, path[j, 1] / 0.78))
            light = (0.40 + 0.60 * sqrt(lift)) * tone
            tip = max(0.0, (t[j] - 0.68) * 3.1) if straw else 0
            for side, edge in zip((-1, 1), edges):
                tilt = 0.36 * roll[j] + side * (0.11 if culm else 0.25)
                nx, ny = axis[j] * tilt
                shade = light * (1 + 0.35 * tilt)
                rgb = tuple(
                    int(shade * (v * (1 - tip) + aged * tip))
                    for v, aged in zip(pigment, (181, 149, 79))
                )
                quad = [
                    tuple(mid[j]),
                    tuple(edge[j]),
                    tuple(edge[j + 1]),
                    tuple(mid[j + 1]),
                ]
                self.albedo.polygon(quad, (*rgb, 255))
                self.nra.polygon(
                    quad,
                    (
                        round(127.5 * (1 + nx)),
                        round(127.5 * (1 - ny)),
                        round(127.5 * (1 + sqrt(1 - tilt**2))),
                        int(221 - 34 * lift + 8 * side),
                    ),
                )
                self.reflection.polygon(quad, int(36 + 50 * lift + 16 * side))

    def leaves(self, x, vigor, count, old):
        r = self.rng.uniform
        for _ in range(count):
            sign = self.rng.choice((-1, 1))
            reach = r(0.045, 0.41)
            up = vigor * r(0.49, 1.18) * (1.13 - reach)
            summit = up * r(0.68, 1.08)
            tip = min(0.946, up * (1 - r(0.3, 4.1) * reach**2))
            if old:
                summit *= 0.62
                tip *= 0.33
            base = x + r(-0.078, 0.078)
            delta = sign * reach + self.wind * up
            margin = (0.973 - base) if delta > 0 else base - 0.027
            end = base + margin * np.tanh(delta / margin)
            # Upper leaves spring off the stem, outer leaves turn down at the tip.
            start = r(0.012, 0.024)
            bend = r(0.25, 0.73)
            path = _curve(
                (base, start),
                (base + r(-0.085, 0.085), summit * r(0.37, 0.75)),
                (base + bend * (end - base), min(0.95, summit * (0.86 + reach * 1.75))),
                (end, tip),
            )
            warm = r(0, 1)
            if old:
                pigment = (156, 131, 74)
            else:
                pigment = (63 + 49 * warm, 108 + 19 * warm, 57 - 13 * warm)
            self.blade(path, r(0.003, 0.009) if old else r(0.005, 0.016), pigment)

    def head(self, x, height, lean):
        """Fine radiating racemes on a partly bowed rachis."""
        r = self.rng.uniform
        base = x + 0.6 * lean
        stem = _curve((x, 0.014), (x - 0.04, 0.46), (base, 0.69), (base, height - 0.16))
        self.blade(stem, 0.006, (156, 150, 81), culm=True)
        stalk = _curve(
            stem[-1],
            (base, height - 0.07),
            (base + lean * 0.24, height),
            (base + lean, height),
        )
        self.blade(stalk, 0.0035, (186, 168, 111), culm=True)
        for j, (u, v) in enumerate(stalk[:-3]):
            s = 1 - j / len(stalk)
            du = r(0.015, 0.048) * (-1) ** j * s + lean * 0.4
            dv = r(0.027, 0.075) * s
            sprig = _curve(
                (u, v),
                (u + du * 0.16, v + dv * 0.55),
                (u + du * 0.6, v + dv),
                (u + du, v + dv),
                6,
            )
            self.blade(sprig, 0.0027, (193, 165, 116))
            for a, b in sprig[1:-1]:
                delta = r(-0.008, 0.008)
                self.blade(
                    np.array(
                        [
                            [a, b],
                            [a + delta, b + 0.008],
                            [a + delta + 0.004, b + r(0.011, 0.021)],
                        ]
                    ),
                    r(0.002, 0.0055),
                    (208, 194, 157),
                )

    def paint(self, variety):
        r = self.rng.uniform
        clumps = [0.23, 0.42, 0.57, 0.75]
        self.rng.shuffle(clumps)
        for i, middle in enumerate(clumps):
            x = middle + r(-0.048, 0.048)
            vigor = self.tall * r(0.71, 1.0)
            self.leaves(x, vigor, 7, True)
            self.leaves(x, vigor, 33, False)
            if variety == 2 and i in (0, 2):
                self.head(x, 0.958 if i == 0 else 0.885, r(0.042, 0.086))
        for x in (0.32, 0.48, 0.66):
            self.leaves(x, r(0.27, 0.53), 8, False)
        return self.color, self.surface, self.spec


def _average(data, factor):
    n = len(data) // factor
    return data.reshape(n, factor, n, factor, -1).mean(axis=(1, 3))


def _samples(variety, scale):
    color, surface, spec = _Spray(variety, scale).paint(variety)
    # Work in linear light with coverage-weighted samples. Normal and
    # specular buffers are zero outside drawn leaves.
    rgb = np.asarray(color, dtype="f") / 255
    rgb[:, :, :3] = ((rgb[:, :, :3] + 0.055) / 1.055) ** 2.4
    rgb[:, :, :3] *= rgb[:, :, 3:]
    return np.dstack(
        [
            _average(rgb, scale),
            _average(np.asarray(surface, dtype="f"), scale) / 255,
            _average(np.asarray(spec, dtype="f"), scale) / 255,
        ]
    )


def _coverage(mask, area):
    """Match projected area at the shader's alpha test in each tile separately."""
    n = round(mask.size * area)
    if n == 0:
        return np.zeros_like(mask)
    cutoff = np.partition(mask.ravel(), -n)[-n]
    # Resolve ties between partially covered texels by their neighbouring fill.
    selected = mask > cutoff
    ties = np.flatnonzero(mask == cutoff)
    if len(ties) > 1:
        padded = np.pad(mask, 1)
        score = (
            padded[2:, 1:-1] + padded[:-2, 1:-1] + padded[1:-1, 2:] + padded[1:-1, :-2]
        )
        ties = ties[np.argsort(-score.flat[ties], kind="stable")]
    selected.flat[ties[: n - selected.sum()]] = True
    lo = mask * (0.095 / max(cutoff, 1e-6))
    hi = 0.105 + (mask - cutoff) * (0.895 / max(1 - cutoff, 1e-6))
    return np.where(selected, np.where(mask == 1, 1, hi), lo)


def _tile(data, area):
    a = data[:, :, 3]
    # Straight RGB with nearest-leaf bleed on each side of every cutout.
    # Bound the search to this spray to prevent colour leaks from its neighbours.
    nearest = distance_transform_edt(
        a == 0, return_distances=False, return_indices=True
    )
    pixels = data[tuple(nearest)]
    pixels /= pixels[:, :, 3:4].copy()
    rgb = 1.055 * pixels[:, :, :3] ** (1 / 2.4) - 0.055
    color = np.dstack([rgb, _coverage(a, area)])
    normal = pixels[:, :, 4:8]
    v = normal[:, :, :3] * 2 - 1
    normal[:, :, :3] = 0.5 + 0.5 * v / np.linalg.norm(v, axis=2, keepdims=True)
    spec = np.repeat(pixels[:, :, 8:], 3, axis=2)
    return [np.rint(x.clip(0, 1) * 255).astype("u1") for x in (color, normal, spec)]


def atlas(scale=3):
    """ColorOpacity, NormalRoughness and SpecularMask, largest mip first.

    Normal RGB is tangent space, positive Y toward increasing V. Roughness
    in alpha is an authoring convention pending validation on the native MIC.
    """
    tiles = [_samples(i, scale) for i in range(4)]
    area = [float(t[:, :, 3].mean()) for t in tiles]
    levels = {"color": [], "normal": [], "spec": []}
    while len(tiles[0]) > 1:
        maps = [_tile(t, coverage) for t, coverage in zip(tiles, area)]
        for name, (a, b, c, d) in zip(levels, zip(*maps)):
            if name == "color" or len(a) < SIDE:
                levels[name].append(np.vstack([np.hstack([a, b]), np.hstack([c, d])]))
        tiles = [_average(tile, 2) for tile in tiles]
    # At one texel per spray, round the coverage of the atlas as a whole.
    tiny = np.vstack(tiles).reshape(2, 2, -1)
    for pixels in (tiny, _average(tiny, 2)):
        for chain, mip in zip(levels.values(), _tile(pixels, sum(area) / 4)):
            chain.append(mip)
    return levels


def _blocks(pixels, name):
    # Pad terminal 2x2 and 1x1 levels to a complete BC block.
    size = len(pixels)
    if size < 4:
        pixels = np.pad(pixels, ((0, 4 - size), (0, 4 - size), (0, 0)), mode="edge")
    f = io.BytesIO()
    Image.fromarray(pixels).save(
        f, "DDS", pixel_format="DXT1" if name == "spec" else "DXT5"
    )
    payload = f.getvalue()[128:]
    if name != "color":
        return payload
    # Give DXT5 alpha fixed 0,255 endpoints. Its interpolants 51,102,153,204
    # put the nearest-neighbour boundary at 25.5, exactly the 0.10 clip.
    blocks = np.frombuffer(payload, dtype="u1").reshape(-1, 16).copy()
    alpha = pixels[:, :, 3].reshape(len(pixels) // 4, 4, -1, 4).transpose(0, 2, 1, 3)
    indices = np.array([0, 2, 3, 4, 5, 1], dtype=np.uint64)[
        np.rint(alpha / 51).astype("u1")
    ]
    packed = (indices.reshape(-1, 16) << (3 * np.arange(16, dtype=np.uint64))).sum(
        axis=1
    )
    blocks[:, 0:2] = [0, 255]
    blocks[:, 2:8] = packed.astype("<u8").view("u1").reshape(-1, 8)[:, :6]
    return blocks.tobytes()


def dds(chain, name):
    """Legacy DXT5 colour is sRGB to acr-ref. Use explicit DXGI linear maps."""
    size = len(chain[0])
    if name not in ("color", "normal", "spec") or size & (size - 1):
        raise ValueError("Unknown map or non-power-of-two atlas")
    if len(chain) != size.bit_length() or any(
        mip.shape != (size >> i, size >> i, 3 if name == "spec" else 4)
        or mip.dtype != np.uint8
        for i, mip in enumerate(chain)
    ):
        raise ValueError("Invalid mip chain")
    blocks = [_blocks(mip, name) for mip in chain]
    fourcc = b"DXT5" if name == "color" else b"DX10"
    header = struct.pack(
        "<4s7I44x2I4s20xI16x",
        b"DDS ",
        124,
        0xA1007,
        size,
        size,
        len(blocks[0]),
        0,
        len(chain),
        32,
        4,
        fourcc,
        0x401008,
    )
    if name != "color":
        header += struct.pack("<5I", 77 if name == "normal" else 71, 3, 0, 1, 0)
    return header + b"".join(blocks)

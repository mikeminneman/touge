"""Near regional foliage colour with explicit coverage, extent and block guards.

No projection, location, species, season, or favourite view is assumed here.
Coordinates are projected metres. A caller supplies the registered inverse chart
and the forbidden surfaces. Colour is modified only in the review corridor.
"""

import struct
from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree

from .ground_finish import smooth


@dataclass(frozen=True)
class Mosaic:
    """Array axes run east then north. Every cell is one square metre."""

    origin: np.ndarray
    data: np.ndarray

    @classmethod
    def join(cls, sheets, limit=80_000_000):
        if not sheets:
            raise ValueError("No survey windows")
        anchors = np.asarray([xy for xy, _ in sheets])
        if (
            anchors.shape != (len(sheets), 2)
            or not np.equal(anchors, np.floor(anchors)).all()
        ):
            raise ValueError("Survey windows must share a metre lattice")
        anchors = anchors.astype(int)
        start = anchors.min(0)
        size = (anchors + np.array([v.shape[:2] for _, v in sheets])).max(0) - start
        if not 0 < int(size[0]) * int(size[1]) <= limit:
            raise ValueError("Unexpected forest survey bounds")
        field = np.zeros((*size, 4), dtype="u1")
        occupied = np.zeros(size, dtype=bool)
        for (x, y), (_, a) in zip(anchors - start, sheets, strict=True):
            if (
                a.dtype != np.uint8
                or a.ndim != 3
                or a.shape[2] != 4
                or not a.size
                or np.max(a) > 1
            ):
                raise ValueError("Invalid survey sample")
            sl = np.s_[x : x + a.shape[0], y : y + a.shape[1]]
            if occupied[sl].any() or (a[:, :, 1:] > a[:, :, :1]).any():
                raise ValueError("Overlapping surveys or unsupported cover")
            occupied[sl] = True
            field[sl] = a
        return cls(start, field)

    def lookup(self, xy):
        pos = np.floor(xy).astype(np.int64) - self.origin
        valid = ((pos >= 0) & (pos < self.data.shape[:2])).all(axis=1)
        out = np.zeros((len(xy), 4), dtype="u1")
        out[valid] = self.data[tuple(pos[valid].T)]
        return out


def footprint(centres, extent, route_xy, reach, mosaic):
    """Subsample registered axis-aligned texel footprints with a fixed 7 × 7 rule."""
    if (
        centres.ndim != 2
        or centres.shape[1] != 2
        or centres.shape != extent.shape
        or not np.isfinite(centres).all()
        or not np.isfinite(extent).all()
        or np.any(extent <= 0)
        or not 0 < reach <= 1000
    ):
        raise ValueError("Invalid land sampling footprint")
    distance = cKDTree(route_xy).query(centres, distance_upper_bound=reach)[0]
    cells = np.zeros((len(centres), 4))
    active = np.isfinite(distance)
    for i in range(-3, 4):
        for j in range(-3, 4):
            cells[active] += mosaic.lookup(
                centres[active] + extent[active] * [i / 7, j / 7]
            )
    return cells / 49, distance


def suggest(base, coverage, d, reach):
    """Low repeated returns, taller scrub and overhead returns share a hue family.

    A saturated clearing is not evidence for growth. Do not paint at sites
    without support or use an unexplained binary 'unclassified means trees' rule.
    """
    if (
        base.dtype != np.uint8
        or base.shape != (len(d), 3)
        or coverage.shape != (len(d), 4)
        or not np.isfinite(coverage).all()
        or np.any(coverage < 0)
        or np.any(coverage > 1)
        or np.any(coverage[:, 1:] > coverage[:, :1])
        or np.isnan(d).any()
        or np.any(d < 0)
        or not np.isfinite(reach)
        or reach <= 0
    ):
        raise ValueError("Invalid area support")
    valid, low, mid, high = coverage.T
    quality = smooth(0.44, 0.80, valid)
    strength = smooth(0.22, 0.69, np.maximum(np.maximum(low, mid), high))
    trees = smooth(0.095, 0.75, high)
    scrub = smooth(0.16, 0.64, mid) * (1 - trees)
    meadow = 1.0 - scrub - trees
    opacity = quality * strength * (1 - smooth(0.44 * reach, reach, d))
    # Keep the measured regional contrast. The near material should be
    # warmer than the distant skyline and darken gently under high returns.
    y = base @ np.array([0.2126, 0.7152, 0.0722])
    target = (
        trees[:, None] * [56.0, 67.0, 54.0]
        + scrub[:, None] * [78.0, 85.0, 55.0]
        + meadow[:, None] * [92.0, 96.0, 61.0]
    )
    target += np.clip((y - 66) * 0.33, -12.0, 13.0)[:, None]
    opacity *= 1 - smooth(115, 155, y)
    weight = np.minimum(0.86, opacity)
    proposal = (
        np.rint(base + weight[:, None] * (target - base)).clip(0, 255).astype("u1")
    )
    return proposal, weight


def layouts(raw):
    """Enumerate a square, complete BC1 chain including the two padded tail mips."""
    if len(raw) < 128 or raw[:4] != b"DDS " or raw[84:88] != b"DXT1":
        raise ValueError("Expected complete BC1 DDS")
    size, width = struct.unpack_from("<II", raw, 12)
    levels = struct.unpack_from("<I", raw, 28)[0]
    if (
        size != width
        or size < 4
        or size > 8192
        or size & (size - 1)
        or levels != size.bit_length()
    ):
        raise ValueError("Expected square power-of-two full mip chain")
    runs = []
    start = 128
    for i in range(levels):
        n = size >> i
        end = start + 8 * max(1, n // 4) ** 2
        runs.append((n, start, end))
        start = end
    if end != len(raw):
        raise ValueError("Truncated or extended texture")
    return runs


def _blocks(a):
    h, w = a.shape[:2]
    return (
        a.reshape(h // 4, 4, w // 4, 4, *a.shape[2:])
        .swapaxes(1, 2)
        .reshape(-1, 4, 4, *a.shape[2:])
    )


def _half(a):
    h, w = a.shape[:2]
    return a.reshape(h // 2, 2, w // 2, 2, *a.shape[2:]).mean(axis=(1, 3))


def apply(raw, delta, free, encode, decode, max_levels=3, max_spill=8):
    """Re-encode selected 4 × 4 blocks only, retain the source outside edits.

    The caller supplies a signed RGB delta and a protected area mask. Never
    recompress a block touching a protected pixel, even for a lower mip level.
    Bound palette drift at unselected texels, reject a block if the codec
    cannot preserve them or increases the deviation from the requested result.
    """
    runs = layouts(raw)
    side = runs[0][0]
    if (
        delta.shape != (side, side, 3)
        or free.shape != (side, side)
        or free.dtype != bool
        or not np.isfinite(delta).all()
        or not 0 < max_levels <= len(runs)
        or max_spill < 0
        or np.any(delta[~free])
    ):
        raise ValueError("Invalid or unguarded regional colour change")
    result = bytearray(raw)
    report = []
    for step, (n, start, end) in enumerate(runs):
        if n < 4 or step >= max_levels:
            break
        permitted = _blocks(free).all(axis=(1, 2))
        change = _blocks(delta)
        painted = abs(change).max(axis=3) >= 0.5
        chosen = np.flatnonzero(permitted & painted.any(axis=(1, 2)))
        accepted = np.array([], dtype=int)
        leakage = 0
        if len(chosen):
            offset = np.frombuffer(raw[start:end], dtype="V8")
            control = (
                decode(offset[chosen].tobytes(), 4, 4 * len(chosen))
                .reshape(-1, 4, 4, 3)
                .astype(float)
            )
            want = np.clip(np.rint(control + change[chosen]), 0, 255)
            encoded = encode(want.astype("u1").reshape(-1, 4, 3))
            decoded = (
                decode(encoded, 4, 4 * len(chosen)).reshape(-1, 4, 4, 3).astype(float)
            )
            diff = np.abs(decoded - control)
            drift = np.where(painted[chosen], 0, diff.max(axis=3)).max(axis=(1, 2))
            improved = np.abs(want - decoded).sum((1, 2, 3)) < np.abs(
                want - control
            ).sum((1, 2, 3))
            take = (drift <= max_spill) & improved
            accepted = chosen[take]
            leakage = int(np.max(drift[take], initial=0))
            updated = offset.copy()
            updated[accepted] = np.frombuffer(encoded, dtype="V8")[take]
            result[start:end] = updated.tobytes()
        report.append(
            {
                "mip": step,
                "size": n,
                "requested": int(painted.any(axis=(1, 2)).sum()),
                "eligible": len(chosen),
                "changed": len(accepted),
                "max_spill": leakage,
            }
        )
        delta = _half(delta)
        free = _half(free) == 1
    return bytes(result), report


def verify(source, proposal, free, levels=3):
    """An independent byte comparison of every protected block and mip."""
    layout = layouts(source)
    if source[:128] != proposal[:128] or layouts(proposal) != layout:
        raise ValueError("Texture structure changed")
    side = layout[0][0]
    if free.shape != (side, side) or free.dtype != bool:
        raise ValueError("Incorrect clearance register")
    result = []
    for level, (n, lo, hi) in enumerate(layout):
        a = np.frombuffer(source[lo:hi], dtype="V8")
        b = np.frombuffer(proposal[lo:hi], dtype="V8")
        touched = np.flatnonzero(a != b)
        if len(touched):
            if level >= levels or n < 4:
                raise ValueError("Unexpected small mip edit")
            # Read directly against the full-resolution mask, independently
            # of the propagation used during encoding.
            y, x = np.divmod(touched, n // 4)
            span = 4 << level
            for dy in range(span):
                for dx in range(span):
                    if not free[y * span + dy, x * span + dx].all():
                        raise ValueError("Changed protected regional block")
        result.append(len(touched))
    return result

"""Skyline 4.201 vegetation proposals. No package, site selection or clearance edits.

Inputs are local ENU metres. Bounds are relative to the mesh pivot in the
upright rest pose. Apply scale once, rotate then test against actual terrain.
The caller chooses eligible sites. A proposal never grants permission to plant.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType

import numpy as np


@dataclass(frozen=True, slots=True)
class Species:
    """Unit-scale mesh in metres. Visible heights for native brushes are nominal."""

    mesh: str
    radius_m: float
    height_m: float
    bottom_m: float
    visible_m: float
    sink_m: float
    native: bool
    triangles: tuple[int, ...]
    leaf_m: float
    half_xy_m: tuple[float, float]
    plume: bool


def _fan(name, top, leaf, plume=0.0):
    cover = name == "Cover"
    return Species(
        f"/Game/TougeBrush/Sward/SM_Susuki_{name}",
        1.357402 if cover else 1.409765,
        top,
        -0.10,
        max(leaf, plume),
        0.0,
        False,
        (32, 16, 10) if cover else (120, 56, 24),
        leaf,
        (1.2186, 1.356344) if cover else (1.265248, 1.402065),
        plume > 0,
    )


def _brush(path, radius, top, bottom, triangles, half):
    return Species(
        "/Game/Foliage/GroundCover/" + path,
        radius,
        top,
        bottom,
        top,
        0.02,
        True,
        (triangles,),
        top,
        half,
        False,
    )


COVER = "touge_susuki_cover"
CUT = "touge_susuki_cut"
FRINGE = "touge_susuki_fringe"
EARLY = "touge_susuki_early"
FIELD = "touge_susuki_field"
SILVER = "touge_susuki_silver"
HIGH = "touge_susuki_high"
CREST = "touge_susuki_crest"
GRASS_TALL = "acrmg_decor_grasstall_01"
WILLOW = "acrmg_decor_willow_01"
HIGH_GRASS = "acrmg_decor_highgrass_01"

# Radius is an all-LOD horizontal vertex bound, never nominal leaf coverage.
# For native foliage use the farthest orbital corner of the measured box
# about the root, not the engine sphere about its offset centre. Probe b23c1170.
# Round bounds outwards to a micrometre. No sway or placement padding added.
PALETTE = MappingProxyType(
    {
        COVER: _fan("Cover", 1.05, 0.84739173),
        CUT: _fan("Cut", 1.05, 0.93923130),
        FRINGE: _fan("Fringe", 1.239, 1.10919648),
        EARLY: _fan("Early", 1.365, 1.03365636, 1.33760335),
        FIELD: _fan("Field", 1.575, 1.11863895, 1.54367618),
        SILVER: _fan("Silver", 1.806001, 1.18473651, 1.77035630),
        HIGH: _fan("High", 2.0475, 1.27916166, 2.00734006),
        CREST: _fan("Crest", 2.289, 1.38302929, 2.24432382),
        GRASS_TALL: _brush(
            "Greece/GrassTall/SM_GrassTall_01",
            0.501576,
            0.306061,
            -0.040496,
            97,
            (0.350899, 0.358397),
        ),
        WILLOW: _brush(
            "Willow/SM_Willow_01",
            0.637857,
            0.501184,
            -0.036917,
            54,
            (0.456388, 0.445614),
        ),
        HIGH_GRASS: _brush(
            "Greece/HighGrass/SM_HighGrass_01",
            1.311769,
            1.361248,
            -0.238613,
            27,
            (0.755711, 1.072213),
        ),
    }
)

# All fifteen legend/code pairs in the registered Skyline Ministry clip.
# "Managed" covers two categories which may be off limits. An independent
# eligibility decision is required on every surface including lawns.
_LEGENDS = (
    ("ハコネダケ群落", "250105", "bamboo"),
    ("岩角地・風衝地低木群落", "190000", "scrub"),
    ("ススキ群団（V）", "250200", "grass"),
    ("アズマネザサ－ススキ群集", "450101", "mixed"),
    ("フジアカショウマ－シモツケソウ群集", "210201", "grass"),
    ("路傍・空地雑草群落", "570100", "mixed"),
    ("クリ－コナラ群集", "410101", "wood"),
    ("クリ－ミズナラ群集", "220102", "wood"),
    ("スギ・ヒノキ・サワラ植林", "540100", "wood"),
    ("モミ植林", "541101", "wood"),
    ("ヤマボウシ－ブナ群集", "130101", "wood"),
    ("ゴルフ場・芝地", "560100", "managed"),
    ("牧草地", "560200", "managed"),
    ("市街地", "580100", "unknown"),
    ("緑の多い住宅地", "580101", "unknown"),
)
HABITATS = MappingProxyType(
    {s: group for legend, code, group in _LEGENDS for s in (legend, code, group)}
)


def habitat_group(habitat):
    """Normalize a scalar Japanese legend, six-digit MOE code or short group."""
    return HABITATS.get(str(habitat).strip().lower(), "unknown")


def habitat_groups(habitat):
    """Vectorized habitat_group. Return a Unicode array with the input shape."""
    a = np.asarray(habitat)
    if a.dtype.kind not in "US":
        a = a.astype(str)
    names, inv = np.unique(a, return_inverse=True)
    return np.asarray([habitat_group(s) for s in names], dtype="U7")[inv].reshape(
        a.shape
    )


@dataclass(frozen=True, slots=True)
class Choice:
    """Scalar choice, or same-shaped arrays from select_many. Positive XY and Z scales."""

    key: str | np.ndarray
    role: str | np.ndarray
    scale_xy: float | np.ndarray
    scale_z: float | np.ndarray
    yaw_rad: float | np.ndarray
    radius_m: float | np.ndarray
    height_m: float | np.ndarray
    sink_m: float | np.ndarray
    visible_m: float | np.ndarray
    inferred: bool | np.ndarray
    bottom_m: float | np.ndarray
    native: bool | np.ndarray


# Integer indices remain local. The public identity is always the existing template.
_COVER, _CUT, _FRINGE, _EARLY, _FIELD, _SILVER, _HIGH, _CREST, _TUFT, _SHRUB, _REED = (
    range(11)
)
_KEYS = np.asarray(tuple(PALETTE))
_SPECS = tuple(PALETTE.values())
_TIP = np.array([p.visible_m for p in _SPECS])
_TOP = np.array([p.height_m for p in _SPECS])
_RADIUS = np.array([p.radius_m for p in _SPECS])
_BOTTOM = np.array([p.bottom_m for p in _SPECS])
_SINK = np.array([p.sink_m for p in _SPECS])
_NATIVE = np.array([p.native for p in _SPECS])
LAYERS = ("mow", "cut", "low", "understory", "middle")


def _random(i, j, seed, stream):
    """Position hash in [0,1). Unsigned wrap is intentional, never stateful."""
    a = i.astype(np.uint64) * np.uint64(0xD6E8FEB86659FD93)
    b = j.astype(np.uint64) * np.uint64(0xA5A3564E27F8862D)
    h = (a ^ b) + np.uint64((seed + stream * 0x9E3779B97F4A7C15) & ((1 << 64) - 1))
    h = (h ^ (h >> 30)) * np.uint64(0xBF58476D1CE4E5B9)
    h = (h ^ (h >> 27)) * np.uint64(0x94D049BB133111EB)
    return ((h ^ (h >> 31)) >> 11).astype(float) * (2.0**-53)


def _clumps(u, v, seed, stream):
    # Smoothly interpolate four persistent noise samples. The phase avoids a
    # common knot at the origin in the two rotated fields.
    u = u + 0.37
    v = v - 0.61
    i, j = np.floor(u).astype(np.int64), np.floor(v).astype(np.int64)
    du, dv = u - i, v - j
    a, b = du * du * (3 - 2 * du), dv * dv * (3 - 2 * dv)
    low = (1 - a) * _random(i, j, seed, stream) + a * _random(i + 1, j, seed, stream)
    high = (1 - a) * _random(i, j + 1, seed, stream) + a * _random(
        i + 1, j + 1, seed, stream
    )
    return (1 - b) * low + b * high


def _bounded(a, name, lo, hi):
    if not np.all(np.isfinite(a) & (a >= lo) & (a <= hi)):
        raise ValueError(f"Invalid {name}, expected finite values in [{lo},{hi}]")


def _arrays(x, y, edge_m, habitat, layer, height_m, shade, exposure, season):
    # Normalize distinct legend strings before broadcasting for memory efficiency.
    sh = np.asarray(shade, dtype=float)
    ex = 1.0 - sh if exposure is None else np.asarray(exposure, dtype=float)
    ls = np.asarray(layer, dtype=str)
    if not np.isin(ls, LAYERS).all():
        raise ValueError(f"Choose a layer in {LAYERS}")
    h = 1.0 if height_m is None else np.asarray(height_m, dtype=float)
    arrays = np.broadcast_arrays(
        np.asarray(x, dtype=float),
        np.asarray(y, dtype=float),
        np.asarray(edge_m, dtype=float),
        habitat_groups(habitat),
        ls,
        h,
        sh,
        ex,
        np.asarray(season, dtype=float),
    )
    shape = arrays[0].shape
    x, y, d, g, layer, h, sh, ex, season = [a.reshape(-1) for a in arrays]
    _bounded(x, "local east", -1e6, 1e6)
    _bounded(y, "local north", -1e6, 1e6)
    _bounded(d, "distance beyond edge", 0, 1e6)
    _bounded(sh, "shade", 0, 1)
    _bounded(ex, "exposure", 0, 1)
    _bounded(season, "season", 0, 1)
    if not (np.isfinite(h) & (h > 0)).all():
        raise ValueError("height_m must be finite and positive")
    return shape, x, y, d, g, layer, h, sh, ex, season


def select_many(
    x,
    y,
    edge_m,
    habitat,
    *,
    layer="low",
    height_m=None,
    shade=0.0,
    exposure=None,
    seed=0,
    season=0.65,
):
    """Choose a form for each eligible site. NumPy broadcast in, Choice of arrays out.

    edge_m is unsigned horizontal distance beyond pavement. shade and exposure
    are in [0,1], with exposure defaulting to 1-shade. season is the relative
    flowering strength, 0 for leaf only. height_m targets a visible plant tip
    above ground, subject to the layer and habitat limits. It is not a clearance.
    Yaw is in grass_field.tangent's convention (east through south). No thinning
    or height support is inferred from return counts. Caller supplies layer.
    """
    if not isinstance(seed, (int, np.integer)) or isinstance(seed, (bool, np.bool_)):
        raise TypeError("Expected integer seed")
    seed = int(seed)
    shape, x, y, d, g, layer, h, shade, ex, season = _arrays(
        x, y, edge_m, habitat, layer, height_m, shade, exposure, season
    )
    # A persistent wide-scale stand, smaller clumps and millimetre root jitter.
    # Both fields depend on EN only. No cell index, guide direction or point order.
    stand = _clumps((0.8 * x + 0.6 * y) / 21.0, (0.8 * y - 0.6 * x) / 14.0, seed, 1)
    patch = _clumps((0.6 * x - 0.8 * y) / 6.5, (0.8 * x + 0.6 * y) / 4.0, seed, 2)
    i, j = np.rint(x * 1000).astype(np.int64), np.rint(y * 1000).astype(np.int64)
    pick = _random(i, j, seed, 3)
    varied = _random(i, j, seed, 4)
    size = _random(i, j, seed, 5)
    yaw = _random(i, j, seed, 6) * (2 * np.pi)
    mass = np.clip(0.5 + 1.55 * (0.52 * stand + 0.48 * patch - 0.5), 0.0, 1.0)
    leaf = 0.70 * patch + 0.30 * pick
    light = ex * (1 - 0.70 * shade)
    wood = (g == "wood") | (shade > 0.72) | (ex < 0.18)
    scrub = g == "scrub"
    bamboo = g == "bamboo"
    grass = g == "grass"
    mixed = g == "mixed"
    fallback = (g == "unknown") | (g == "managed")
    mow = layer == "mow"
    cut = (layer == "cut") | (d <= 1.45 + 0.85 * stand) | fallback
    under = (layer == "understory") | ((layer == "low") & wood)
    middle = (layer == "middle") & ~cut
    # Short blades on the lip, discontinuous woody understory, broad irregular
    # middle banks. Only a supported middle layer can produce a seed head.
    mat = 0.18 + 0.14 * mass + 0.06 * varied
    bank = np.where(
        wood,
        0.34 + 0.32 * mass,
        np.where(
            scrub,
            0.48 + 0.57 * mass,
            np.where(bamboo, 0.82 + 0.82 * mass, 1.13 + 0.7 * mass),
        ),
    )
    ramp = np.clip((d - 2.1 - 0.8 * stand) / 4.2, 0.0, 1.0)
    bank = bank * (0.56 + 0.44 * ramp) + 0.12 * (varied - 0.5)
    if height_m is None:
        h = np.where(
            middle, bank, np.where(under, 0.21 + 0.30 * mass + 0.07 * varied, mat)
        )
    # Short form remains usable even when an over-large target is supplied.
    h = np.where(middle, np.clip(h, 0.13, 1.95), np.clip(h, 0.13, 0.68))
    h = np.where(cut, np.minimum(h, 0.32), h)
    mow = mow | (h < 0.145)
    h = np.where(mow, np.minimum(h, 0.119 + 0.006 * mass + 0.003 * varied), h)

    mode = np.full(len(x), _COVER, dtype=np.int8)
    # A small native tuft breaks up fans near the driver. In woods the lower,
    # broader Willow separates the shrub silhouette from the surrounding tufts.
    mode[(h >= 0.16) & (h <= 0.45) & (leaf < 0.28)] = _TUFT
    mode[(leaf > 0.72) | (h > 0.42)] = _CUT
    woody = ~cut & ~mow & (h >= 0.26) & (h <= 0.78)
    mode[
        woody
        & (
            (under & (leaf > 0.31))
            | (scrub & (leaf > 0.34))
            | (wood & (leaf > 0.28))
            | (mixed & (leaf > 0.69))
            | (bamboo & (leaf > 0.68))
        )
    ] = _SHRUB
    # Above the fitted willow range use leaf fans or the cheaper upright
    # HighGrass proxy. This expresses mass only, never identifiable bamboo.
    taller = ~cut & (h > 0.70) & (mode != _SHRUB)
    mode[taller] = _FRINGE
    reed_share = np.where(bamboo | wood, 0.59, 0.41)
    mode[taller & (h >= 0.73) & ((leaf < reed_share) | (h > 1.27))] = _REED
    fertile = (
        middle & ~wood & (grass | mixed | scrub) & (h >= 0.82) & (d > 5.4 + 0.7 * stand)
    )
    # Flowering is organized into stands and recedes into shelter. Keep the
    # windswept shrub community largely leaf-only, even in strong light.
    bloom = season * light * np.where(grass, 1.04, np.where(mixed, 0.84, 0.40))
    flowers = fertile & ((0.54 * stand + 0.25 * patch + 0.21 * pick) > (1 - bloom))
    plume = np.clip(
        (h - 1.0) / 0.9 + 0.60 * (patch - 0.5) + 0.36 * (pick - 0.5), 0.0, 1.0
    )
    # Do not stretch a short or a tall variant far outside its authored scale.
    plume = np.clip(
        plume,
        np.clip((h - 1.49) * 1.45, 0.0, 1.0),
        np.clip((h - 0.85) * 1.55, 0.0, 1.0),
    )
    mode[flowers] = _EARLY + np.searchsorted([0.24, 0.48, 0.68, 0.85], plume[flowers])
    mode[mow] = _COVER

    # Convert from visible tip to the actual mesh scales. Only Susuki can
    # conform to a slope. Native references need uniform scale and yaw only.
    native = _NATIVE[mode]
    sink = _SINK[mode]
    scale = (h + sink) / _TIP[mode]
    width = 0.50 + 0.28 * size + 0.14 * mass + 0.08 * stand
    width = np.where(cut, 0.33 + 0.23 * size + 0.08 * mass, width)
    width = np.where(middle & (h > 0.75), 0.63 + 0.28 * size + 0.14 * mass, width)
    width = np.where(mow, 0.29 + 0.15 * size, width)
    # A root near the shoulder can choose a narrower fan before final screening.
    # The caller must still perform the full rotated envelope and contact tests.
    width = np.minimum(width, np.maximum(0.16, (d - 0.81) / _RADIUS[mode]))
    scale = np.where(native, np.clip(scale, 0.55, 1.6), np.clip(scale, 0.14, 1.16))
    width = np.where(native, scale, width)
    role = np.where(
        mow,
        "mow",
        np.where(
            cut, "cut", np.where(middle, "middle", np.where(under, "understory", "low"))
        ),
    )
    role = np.where(flowers, "plume", role)
    role = np.where(mode == _SHRUB, "shrub", role)
    keys = _KEYS[mode]
    arrays = (
        keys,
        role,
        width,
        scale,
        yaw,
        width * _RADIUS[mode],
        scale * _TOP[mode],
        sink,
        scale * _TIP[mode] - sink,
        fallback,
        scale * _BOTTOM[mode],
        native,
    )
    return Choice(*(v.reshape(shape) for v in arrays))


def select(x, y, edge_m, habitat, **kwargs):
    """Single-site equivalent of select_many, returning Python primitives."""
    from dataclasses import fields

    batch = select_many(x, y, edge_m, habitat, **kwargs)
    if batch.key.ndim != 0:
        raise ValueError("Use select_many for arrays")
    return Choice(*(getattr(batch, f.name).item() for f in fields(Choice)))

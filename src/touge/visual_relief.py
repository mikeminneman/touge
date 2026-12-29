"""Optional registered west and north terrain extension. Local east, north, up in metres."""

import numpy as np
from PIL import Image
from scipy.interpolate import LinearNDInterpolator
from scipy.ndimage import map_coordinates
from scipy.spatial import Delaunay

from . import horizon, satellite, visual
from .horizon import _check

# Fixed bands keep the original high-detail survey projection in the inner chart.
# No camera, baked fog, vertical offset, lod switch, or separate sky material.
BAND = 448 / 2048
PROFILES = ("off", "lean", "balanced", "refined")


def _strip(vertices, faces):
    lo, hi = vertices[:, :2].min(0), vertices[:, :2].max(0)
    span = int(hi[0] - lo[0])
    _check(
        span > 0 and span % 192 == 0 and np.all(hi - lo == span),
        "Expected registered square regional lattice",
    )
    count = 4 * span // 96
    core, ground = vertices[:-count], faces[: -2 * count]
    original, expected = horizon._skirts(
        core.astype(float), ground, (lo + hi) / 2, span / 2
    )
    # The upstream skirt subtracts 500 m before the f32 export, not after it.
    _check(
        np.array_equal(original[:, :2], vertices[:, :2])
        and np.allclose(original[:, 2], vertices[:, 2], rtol=0, atol=0.00015)
        and np.array_equal(expected, faces),
        "Unexpected regional edge or skirt",
    )
    _check(np.all((ground >= 0) & (ground < len(core))), "Invalid regional faces")
    # A reconstructed skirt alone cannot tell if a face on the old side is
    # missing. Require one correctly wound surface edge per perimeter step.
    loop = expected[-2 * count : -count, 0]
    border = np.zeros(len(core), bool)
    border[loop] = True
    edge = ground[border[ground].sum(1) >= 2][:, [[0, 1], [1, 2], [2, 0]]].reshape(
        -1, 2
    )
    edge = edge[border[edge].all(1)]
    steps = np.full(len(core), -1)
    steps[loop] = np.arange(count)
    i, j = steps[edge].T
    adjacent = ((j - i) % count == 1) | ((i - j) % count == 1)
    _check(
        np.array_equal(np.sort(i[adjacent]), np.arange(count))
        and np.all((j[adjacent] - i[adjacent]) % count == 1)
        and np.all(
            np.linalg.norm(np.diff(core[np.r_[loop, loop[0]], :2], axis=0), axis=1)
            == 96
        ),
        "Unpaired or shifted original perimeter edge",
    )
    return core, ground, np.array([lo[0], hi[1]]), span


def _points(span, reach, focus, profile):
    """New points in west/north relative to the inner NW corner."""
    step = 288 if profile == "balanced" else 576
    regions = []
    for size, radius in [
        (step, np.inf),
        (step // 3, 6550),
        (step // 6, 2850),
        (step // 12, 1080),
    ]:
        # One nested integer lattice avoids almost-coincident samples at LOD changes.
        axes = [
            np.r_[np.arange(-(span // size) * size, r + 1, size), -span, r]
            for r in reach
        ]
        x, y = np.meshgrid(*axes)
        keep = (x > 0) | (y > 0)
        if np.isfinite(radius):
            keep &= (x - focus[0]) ** 2 + (y - focus[1]) ** 2 <= radius**2
        regions.append(np.c_[x[keep], y[keep]])
    # The west and north portions share the entire positive north axis.
    return np.unique(np.vstack(regions), axis=0)


def _refine_west(border, border_z, extra, z, origin, nw, span, reach, heights):
    """Add only missed crests. No change to existing positions or measured heights."""
    west, north = reach
    axes = np.arange(48, west, 48), np.arange(-span + 48, north, 48)
    _check(len(axes[0]) * len(axes[1]) <= 500000, "Outside refinement window")
    grid = np.stack(np.meshgrid(*axes), axis=-1).reshape(-1, 2)
    dem, pins = heights(grid * [-1, 1] + nw + origin)
    _check(np.isfinite(dem).all(), "Missing adaptive heights")
    budget = 3800
    for size in (288, 144):
        p = np.vstack([border, extra])
        h = np.r_[border_z, z].astype("<f4")
        use = p[:, 0] >= 0
        prediction = LinearNDInterpolator(p[use], h[use])(grid)
        _check(np.isfinite(prediction).all(), "Outside western lattice")
        # One maximum per cell. Stable ties keep sampling repeatable.
        miss = dem - prediction
        idx = np.flatnonzero(miss > 15)
        rank = idx[np.argsort(-miss[idx], kind="stable")]
        _, first = np.unique(grid[rank] // size, axis=0, return_index=True)
        add = rank[np.sort(first)[:budget]]
        add = add[np.lexsort((grid[add, 1], grid[add, 0]))]
        extra = np.vstack([extra, grid[add]])
        z = np.r_[z, dem[add]]
        budget -= len(add)
        if not len(add) or budget == 0:
            break
    return extra, z, pins


def _stitch(points, ids, span):
    w, n = points.T
    faces = []
    for selection in [(w >= 0), (w <= 0) & (n >= 0)]:
        mesh = Delaunay(points[selection])
        _check(len(mesh.coplanar) == 0, "Skipped a border vertex")
        faces.append(np.flatnonzero(selection)[mesh.simplices[:, ::-1]])
    faces = np.vstack(faces)
    # Signed area is clockwise in west/north, counterclockwise in east/north.
    a, b, c = points[faces].transpose(1, 0, 2)
    area = (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]) - (b[:, 0] - a[:, 0]) * (
        c[:, 1] - a[:, 1]
    )
    width, height = points.max(0)
    _check(
        np.all(area > 0)
        and area.sum() == 2 * ((span + width) * (span + height) - span**2),
        "Far relief overlap or gap",
    )
    # Validate every incidence-one edge. No hidden T-junctions on either join.
    edges = np.sort(faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1)
    edges, count = np.unique(edges, axis=0, return_counts=True)
    _check(count.max() == 2, "Non-manifold far edge")
    edge = points[edges[count == 1]]
    outer = np.any(
        np.all(edge == [width, height], axis=1) | np.all(edge == -span, axis=1), axis=1
    )
    inner = edge[~outer]
    _check(
        len(inner) == 2 * span // 96
        and (inner <= 0).all()
        and np.all(np.abs(inner[:, 1] - inner[:, 0]).sum(1) == 96),
        "Gap at existing terrain seam",
    )
    return ids[faces]


def _skirt(vertices, faces):
    xy = vertices[:, :2]
    lo, hi = xy.min(0), xy.max(0)
    indices = np.flatnonzero(((xy == lo) | (xy == hi)).any(1))
    centred = xy[indices] - (lo + hi) / 2
    top = indices[np.argsort(np.arctan2(centred[:, 1], centred[:, 0]))]
    low = np.arange(len(top)) + len(vertices)
    skirt = vertices[top].copy()
    skirt[:, 2] -= 500
    t, l = np.roll(top, -1), np.roll(low, -1)
    return np.vstack([vertices, skirt]), np.vstack(
        [faces, np.c_[top, low, t], np.c_[t, low, l]]
    ).astype("<u4")


def extend(vertices, faces, origin, settings, profile, heights):
    """Keep every original surface face. Only the vertical closure is rebuilt."""
    _check(
        profile in PROFILES[1:] and settings["crs"] == "EPSG:6676",
        "Invalid relief profile or CRS",
    )
    core, ground, nw, span = _strip(vertices, faces)
    reach = np.array([settings["west_m"], settings["north_m"]])
    _check(np.all(reach > 0) and np.all(reach % 96 == 0), "Unaligned extension")
    focus = (np.array(settings["focus_en_m"]) - origin - nw) * [-1, 1]
    _check(
        np.all(focus < reach) and np.all(focus > -span) and np.any(focus > 0),
        "Focus outside far relief",
    )
    p = (core[:, :2] - nw) * [-1, 1]
    rim = np.flatnonzero((p == 0).any(1))
    wanted = np.zeros((2 * span // 96 + 1, 2))
    wanted[1 : span // 96 + 1, 0] = wanted[span // 96 + 1 :, 1] = -np.arange(
        96, span + 1, 96
    )
    _check(
        np.array_equal(np.unique(p[rim], axis=0), np.unique(wanted, axis=0))
        and len(rim) == len(wanted),
        "Misregistered outer lattice",
    )
    extra = _points(span, reach, focus, profile)
    xy = extra * [-1, 1] + nw
    z = np.zeros(len(xy))
    tiles = {}

    def register(sources):
        # Overlapping passes can read the same tile. Check each digest before
        # merging so a later read cannot conceal a changed source.
        _check(
            sources.items() <= settings["tiles"].items(), "Unreviewed far relief sample"
        )
        tiles.update(sources)

    for m in (extra[:, 0] > 0, extra[:, 0] <= 0):
        z[m], sources = heights(xy[m] + origin)
        register(sources)
    if profile == "refined":
        extra, z, pins = _refine_west(
            p[rim], core[rim, 2], extra, z, origin, nw, span, reach, heights
        )
        register(pins)
        xy = extra * [-1, 1] + nw
    ids = np.r_[rim, np.arange(len(extra)) + len(core)]
    far = _stitch(np.vstack([p[rim], extra]), ids, span)
    _check(np.isfinite(z).all(), "Unreviewed far relief sample")
    points = np.vstack([core, np.c_[xy, z]]).astype("<f4")
    v, f = _skirt(points, np.vstack([ground, far]))
    _check(
        len(f) < 590000 and 0 < len(f) - len(faces) < 100000,
        "Outside the relief triangle budget",
    )
    return (
        v,
        f,
        {
            "profile": profile,
            "west_m": int(reach[0]),
            "north_m": int(reach[1]),
            "band": BAND,
            "center_en_m": (nw + [span / 2, -span / 2]).tolist(),
            "core_span_m": span,
            "triangles_added": len(f) - len(faces),
            "core_faces": len(ground),
            "peak_enh_m": (points[points[:, 2].argmax()] + [*origin, 0.0]).tolist(),
            "tiles": tiles,
        },
    )


def uv(xy, info):
    """Continuous projection across the two latitude/longitude bands in survey metres."""
    center = np.array(info["center_en_m"])
    radius = info["core_span_m"] / 2
    reach = np.array([info["west_m"], info["north_m"]])
    d = (xy - center) * [1, -1]
    band = info["band"]
    edge = band + (1 - band) * 0.005
    inner = band + (1 - band) * horizon.colour_uv(xy, center, radius)
    outer = edge + (d + radius) * (edge - 0.005) / reach
    return np.where(d < -radius, outer, inner).astype("<f4")


def offsets(q, info):
    """Inverse UV -> two signed axis offsets, positive east and south."""
    radius = info["core_span_m"] / 2
    reach = np.array([info["west_m"], info["north_m"]])
    band = info["band"]
    edge = band + (1 - band) * 0.005
    inner = horizon.atlas_offset((q - band) / (1 - band), radius)
    outer = (q - edge) * reach / (edge - 0.005) - radius
    return np.where(q < edge, outer, inner)


def overview(rgb, info, width=1024):
    """Unwarp the actual BC1 colour for a north-up local map."""
    radius = info["core_span_m"] / 2
    extra = np.array([info["west_m"], info["north_m"]])
    height = round(width * (2 * radius + extra[1]) / (2 * radius + extra[0]))
    x, y = [
        (np.arange(n) + 0.5) / n * (2 * radius + e) - radius - e
        for n, e in zip((width, height), extra)
    ]
    coords = np.stack(np.meshgrid(x, -y), axis=-1) + info["center_en_m"]
    sample = (uv(coords, info) * len(rgb) - 0.5).transpose(2, 0, 1)[::-1]
    out = np.stack(
        [
            map_coordinates(c, sample, order=1, mode="nearest")
            for c in rgb.transpose(2, 0, 1)
        ],
        axis=-1,
    )
    return Image.fromarray(out)


def reviewed_mask(classes, bounds, review):
    """Allow SCL 11 only in a separately checked high-altitude snow footprint."""
    _check(
        classes.dtype == np.uint8 and np.all(classes <= 11), "Unknown Sentinel class"
    )
    y, x = np.where(classes == 11)
    if not len(x):
        return classes, 0
    e, n = bounds[0] + 20 * x + 10, bounds[3] - 20 * y - 10
    w, s, r, t = review
    _check(((e > w) & (e < r) & (n > s) & (n < t)).all(), "Unreviewed snow or ice")
    mask = classes.copy()
    mask[y, x] = 5  # valid surface for the shared compositor, preserve all TCI values
    return mask, len(x)


class Mosaic:
    """Overlap-weighted windows from the same pass as the original atlas."""

    def __init__(self, base, settings, cache, *, recover_snow=False):
        self.transform = base.transform
        self.parts = [(base.metadata["bounds"], base.rgb)]
        self.sources = []
        groups = {s["id"][:4] + s["id"][10:] for s in base.metadata["scenes"]}
        _check(
            len(groups) == 1 and base.metadata["epsg"] == 32654,
            "Expected one reviewed UTM 54N pass",
        )
        total = 0
        if recover_snow:
            band = settings.get("snow_band")
            _check(
                band
                and band["bounds"] == settings["snow_review_utm54n"]
                and sum(s["id"] == band["id"] for s in settings["windows"]) == 1,
                "Unregistered snow band",
            )
        _check(
            len({s["id"] for s in settings["windows"]}) == len(settings["windows"]),
            "Duplicate satellite window",
        )
        for scene in settings["windows"]:
            bounds = scene["bounds"]
            satellite._validate(
                {"epsg": scene["epsg"], "bounds": bounds, "scenes": [scene]}
            )
            _check(
                scene["id"][:4] + scene["id"][10:] in groups and scene["epsg"] == 32654,
                "Wrong overpass or coordinate system",
            )
            rgb, classes = satellite.acquire(scene, scene["epsg"], bounds, cache)
            mask, n = reviewed_mask(classes, bounds, settings["snow_review_utm54n"])
            snow = None
            if recover_snow and scene["id"] == band["id"]:
                from .visual_snow import recover

                _check(n > 0, "No classified snow within registered scene")
                rgb, snow = recover(rgb, classes, scene, band, cache)
            image, stats = satellite.compose([(rgb, mask)])
            if snow:
                stats["snow_recovery"] = {"source": band, "comparison": snow}
            self.parts.append((bounds, image))
            self.sources.append(dict(**scene, quality=stats, snow_cells=n))
            total += n
        _check(total > 0, "Missing reviewed snow coverage")

    def __call__(self, xy):
        e, n = self.transform.transform(*xy.T, errcheck=True)
        out = np.zeros((len(e), 3), dtype="f4")
        weights = np.zeros(len(e), dtype="f4")
        for (w, s, r, t), rgb in self.parts:
            gap = np.minimum(np.minimum(e - w, r - e), np.minimum(n - s, t - n))
            use = gap >= 5
            if not np.any(use):
                continue
            rc = [(t - n[use]) / 10 - 0.5, (e[use] - w) / 10 - 0.5]
            weight = np.minimum(gap[use] / 1500, 1).astype("f4")
            weights[use] += weight
            for i in range(3):
                out[use, i] += weight * map_coordinates(
                    rgb[:, :, i], rc, order=1, mode="nearest"
                )
        _check(np.all(weights > 0), "Gap in reviewed Sentinel windows")
        return np.rint(out / weights[:, None]).clip(0, 255).astype("u1")


def atlas(core, origin, info, mosaic, grade):
    """Keep the original inner colour layer. Area-sample outer slopes before BC1."""
    size = len(core)
    cut = int(size * info["band"])
    _check(
        core.shape == (size, size, 3) and size >= 64 and cut == size * info["band"],
        "Unexpected regional texture",
    )
    centre = origin + info["center_en_m"]
    reach = np.array([info["west_m"], info["north_m"]])
    radius = info["core_span_m"] / 2
    out = np.empty_like(core)
    out[cut:, cut:] = np.asarray(
        Image.fromarray(core).resize((size - cut, size - cut), Image.Resampling.LANCZOS)
    )
    # Replace the old clamped 0.5% pad as well. The true seam is at the next
    # eight texels on a 2048 atlas. Leaving them in stretches a single colour
    # across hundreds of metres of new terrain.
    cut += int(np.floor((size - cut) * 0.005 + 0.5))
    # A four-tap footprint suppresses aliasing in the remote snow channels.
    for start in [*range(0, cut, 64), *range(cut, size, 64)]:
        end = min(start + 64, size, cut if start < cut else size)
        width = size if start < cut else cut
        yy, xx = np.mgrid[start:end, :width]
        tex = np.column_stack([xx.ravel(), yy.ravel()])
        accum = np.zeros((len(tex), 3), dtype="f4")
        for off in [(0.25, 0.25), (0.75, 0.25), (0.25, 0.75), (0.75, 0.75)]:
            delta = offsets((tex + off) / size, info).clip(-radius - reach, radius)
            accum += mosaic(centre + delta * [1, -1])
        rgb = np.rint(accum / 4).astype("u1")
        out[start:end, :width] = grade(rgb).reshape(end - start, width, 3)
    return out


def prepare(
    vertices,
    faces,
    origin,
    core,
    sampler,
    profile,
    settings,
    relief_cache,
    sentinel_cache,
    *,
    graded,
    core_tiles,
):
    """Produce additional scenery only. Fail closed on unpinned or incomplete inputs."""
    _check(
        core_tiles and core_tiles.items() <= settings["tiles"].items(),
        "Unreviewed core terrain tiles",
    )
    v, f, info = extend(
        vertices,
        faces,
        origin,
        settings,
        profile,
        lambda xy: horizon.regional_heights(relief_cache, xy),
    )
    _check(
        {**core_tiles, **info["tiles"]} == settings["tiles"],
        "Incomplete terrain registration",
    )
    mosaic = Mosaic(
        sampler, settings, sentinel_cache, recover_snow=profile == "refined"
    )
    info["satellite_windows"] = mosaic.sources
    rgb = atlas(core, origin, info, mosaic, visual.ridge if graded else lambda c: c)
    mapping = uv(v[:, :2], info)
    _check(np.all((mapping > 0) & (mapping < 1)), "Relief outside atlas")
    return v, f, mapping, rgb, info

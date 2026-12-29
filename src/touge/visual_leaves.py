"""Procedural branch colour for the surveyed distant canopy.

Inputs use absolute east, north and survey height in metres. The original
survey layer supplies the low frequencies. The smaller sprays are inferred.
The UV layout changes how a fixed number of texels are spent on the surface.
"""

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree


def _sprays(vertices, faces, xyz):
    """Place small groups in local tangent planes, proportional to 3D area."""
    rng = np.random.default_rng(9637)
    a, b, c = vertices[faces].transpose(1, 0, 2)
    n = np.cross(b - a, c - a)
    area = np.linalg.norm(n, axis=1) * 0.5
    if not 1.05 <= area.sum() < 500000:
        raise ValueError("Unsupported grove area")
    chosen = rng.choice(len(faces), int(area.sum() / 1.05), p=area / area.sum())
    weights = rng.exponential(size=(len(chosen), 3))
    weights /= weights.sum(axis=1, keepdims=True)
    centre = np.einsum("ij,ijk->ik", weights, vertices[faces[chosen]])
    normal = n[chosen] / (2 * area[chosen, None])

    def unit(v):
        return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)

    u = unit(np.cross(normal, rng.standard_normal(centre.shape)))
    tangent = unit(np.cross(normal, u))
    count = 5
    angle = (
        rng.normal(0, 0.36, (len(chosen), count)) + np.arange(count) * 2 * np.pi / count
    )
    spokes = (
        np.cos(angle)[..., None] * u[:, None, :]
        + np.sin(angle)[..., None] * tangent[:, None, :]
    )
    shape = (*spokes.shape[:2], 1)
    twig = centre[:, None, :] + spokes * rng.uniform(0.09, 0.71, shape)
    twig += normal[:, None, :] * rng.normal(0, 0.083, shape)
    twig = twig.reshape(-1, 3)
    axis = spokes.reshape(-1, 3)
    widths = rng.uniform(0.14, 0.33, len(twig))
    hue = np.repeat(rng.normal(size=len(chosen)), count)
    value = np.repeat(rng.normal(size=len(chosen)), count)
    across = unit(np.cross(np.repeat(normal, count, axis=0), axis))
    lookup = cKDTree(twig)
    result = np.empty((len(xyz), 2))
    for j in range(0, len(xyz), 16384):
        rows = slice(j, j + 16384)
        d, i = lookup.query(xyz[rows], k=min(6, len(twig)))
        rel = xyz[rows, None, :] - twig[i]
        front = np.sum(rel * axis[i], axis=2)
        side = np.sum(rel * across[i], axis=2)
        tip = 1 + 0.12 * np.cos(53 * front + (i % 17) * 0.75) * np.cos(42 * side)
        dist2 = np.maximum(0, d * d - 0.58 * front**2 + 0.62 * side**2)
        light = np.clip(1 + 0.16 * value[i], 0.69, 1.25)
        strength = np.exp(-0.81 * dist2 * (tip / widths[i]) ** 2) * light
        best = i[np.arange(len(i)), strength.argmax(1)]
        result[rows, 0] = 0.68 * strength.max(1) + 0.32 * np.clip(
            strength.sum(1) / 2, 0, 1
        )
        result[rows, 1] = hue[best]
    return result.T


def _locate(vertices, faces, uv, size):
    """Interpolate the source point of each covered mip-zero texel."""
    from matplotlib.tri import Triangulation

    st = np.asarray(uv, float)
    if st.shape != (len(vertices), 2) or not ((st > 0) & (st < 1)).all():
        raise ValueError("Invalid canopy UVs")
    a, b, c = st[faces].transpose(1, 0, 2)
    det = (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]) - (b[:, 0] - a[:, 0]) * (
        c[:, 1] - a[:, 1]
    )
    if not (det > 0).all():
        raise ValueError("Folded canopy UVs")
    tree = Triangulation(st[:, 0], -st[:, 1], triangles=faces.copy()).get_trifinder()
    y, x = np.indices((size, size))
    pos = (np.stack([x, y], axis=-1) + 0.5) / size
    hit = tree(pos[:, :, 0], -pos[:, :, 1])
    covered = hit >= 0
    if not covered.any():
        raise ValueError("No canopy texels")
    ids = faces[hit[covered]]
    a, b, c = st[ids].transpose(1, 0, 2)
    q = np.linalg.solve(
        np.stack([b - a, c - a], axis=-1), (pos[covered] - a)[:, :, None]
    )[:, :, 0]
    w = np.column_stack([1 - q.sum(1), q])
    if w.min() < -1e-6:
        raise ValueError("Canopy texel extrapolates")
    return covered, np.einsum("ij,ijk->ik", w, vertices[ids])


def _field(xyz, period, seed):
    rng = np.random.default_rng(seed)
    noise = rng.normal(size=(69, 71, 67))
    rotation, _ = np.linalg.qr(rng.normal(size=(3, 3)))
    return (
        ndi.map_coordinates(
            noise, (xyz @ rotation).T / period, order=1, mode="grid-wrap"
        )
        * 1.82
    )


def _colour(vertices, faces, xy0, extent, uv, base, strength=0.93):
    """Keep low-frequency LP and satellite variation behind the new sprays."""
    size = len(base)
    valid, xyz = _locate(vertices, faces, uv, size)
    flat = (xyz[:, :2] - xy0) / extent * [1, -1] + [0, 1]

    def sample(sigma):
        tex = ndi.gaussian_filter(base.astype(float), (sigma, sigma, 0))
        indices = (flat[:, ::-1] * size - 0.5).T
        return np.column_stack(
            [
                ndi.map_coordinates(channel, indices, order=1, mode="nearest")
                for channel in tex.transpose(2, 0, 1)
            ]
        )

    low = 0.62 * sample(4.8) + 0.38 * sample(1.35)
    spray, hue = _sprays(vertices, faces, xyz)
    group = _field(xyz, 0.63, 119)
    panel = 0.75 * np.tanh(0.47 * _field(xyz, 3.6, 984) + 0.31 * hue + 0.35 * group)
    colour = low + [2.2, 0.9, -4.1] + panel[:, None] * [5.2, 2.1, -4.5]
    branches = np.tanh(
        0.50 * _field(xyz, 1.33, 418) + 0.60 * group + 0.35 * _field(xyz, 0.29, 419)
    )
    detail = (
        0.36 * np.tanh(2.5 * (spray - 0.42))
        + 0.055 * group
        + 0.082 * _field(xyz, 0.153, 516)
        + 0.10 * branches
    )
    # Pad atlas voids with the nearest covered colour before building mipmaps.
    row, col = ndi.distance_transform_edt(
        ~valid, return_indices=True, return_distances=False
    )

    def fill(samples):
        texture = np.zeros_like(base, dtype=float)
        texture[valid] = np.rint(np.clip(samples, 0, 255))
        return texture[row, col]

    flat = fill(colour)
    image = fill(colour * (1 + detail)[:, None])
    smooth = ndi.gaussian_filter(image, (4, 4, 0))
    rgb = flat + strength * (image - smooth) + 0.20 * (smooth - flat)
    rgb = np.clip(rgb, flat * 0.44, flat * 1.66)
    rgb += ((rgb[..., 1] - flat[..., 1]) / 30)[..., None] * [2, 1, -4]
    return np.rint(np.clip(rgb, 0, 255)).astype(np.uint8)


def _exposure(guide, vertices, faces):
    """Approximate projected area from both directions along the guide."""
    if tuple(guide[0]) > tuple(guide[-1]):
        guide = guide[::-1]
    distance = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(guide, axis=0), axis=1))]
    if (np.diff(distance) <= 0).any() or distance[-1] > 200000:
        raise ValueError("Invalid guide length")
    stations = np.linspace(0, distance[-1], int(np.ceil(distance[-1] / 8)) + 1)
    eyes = np.column_stack([np.interp(stations, distance, col) for col in guide.T])
    low, high = vertices[:, :2].min(0), vertices[:, :2].max(0)
    eyes = eyes[np.all((eyes >= low - 450) & (eyes <= high + 450), axis=1)]
    a, b, c = vertices[faces].transpose(1, 0, 2)
    normal = np.cross(b - a, c - a)
    if not np.all(normal[:, 2] > 0):
        raise ValueError("Expected upward grove faces")
    centres = (a + b + c) / 3
    # Favour a low view into the crowns. This does not set the road elevation.
    dz = np.percentile(centres[:, 2], 20) - centres[:, 2]
    dose = np.zeros(len(faces))
    for k in range(0, len(eyes), 128):
        samples = eyes[k : k + 128]
        for j in range(0, len(faces), 2048):
            rows = slice(j, j + 2048)
            e = samples[:, 0] - centres[rows, 0, None]
            n = samples[:, 1] - centres[rows, 1, None]
            d2 = np.maximum(e * e + n * n, 1.0)
            facing = (
                e * normal[rows, 0, None]
                + n * normal[rows, 1, None]
                + dz[rows, None] * normal[rows, 2, None]
            ) / np.sqrt(d2)
            # Keep a small share for the tops of broad crowns. A second
            # inverse-square weight favours the front stand over hidden trees.
            area = np.maximum(0, facing) + 0.025 * normal[rows, 2, None]
            dose[rows] += np.where(d2 < 450**2, area / (d2 * d2), 0).sum(1)
    if not np.any(dose > 0):
        raise ValueError("No guide samples near grove")
    return centres, dose


def _layout(vertices, faces, box, step, guide):
    centres, dose = _exposure(guide, vertices, faces)
    extent = box[2:] - box[:2]
    size = np.ceil(extent / step).astype(int)
    cells = tuple(np.floor((centres[:, :2] - box[:2]) * (size / extent)).astype(int).T)
    accumulated = np.zeros(size)
    np.add.at(accumulated, cells, dose)
    weight = ndi.gaussian_filter(accumulated, 1.45, mode="constant")[cells]
    weight = np.minimum(1.4, weight / max(1e-18, np.percentile(weight, 96)))
    fine = np.zeros(size)
    np.add.at(fine, cells, weight)
    area = ndi.gaussian_filter(fine, 2.7, mode="nearest") ** 1.05
    # Keep at least 60% even on faces seen from other roads. With less,
    # bilinear filtering at a submerged lip reached across a full metre.
    budget = 0.60 + 0.40 * area / area.mean()
    up = np.r_[0, np.cumsum(budget.mean(0))]
    up /= up[-1]
    along = 0.12 * budget + 0.88 * budget.mean(1)[:, None]
    east = np.cumsum(np.pad(along, ((1, 0), (0, 0))), axis=0)
    east /= east[-1]
    # All points on each row use the same increasing E function, even where
    # the triangulation changes direction. Adjacent rows never exchange order.
    i, j = ((vertices[:, :2] - box[:2]) * (size / extent)).T
    col = np.floor(i).astype(int)
    row = np.floor(j).astype(int)
    u = east[col, row] + (east[col + 1, row] - east[col, row]) * (i - col)
    v = np.interp(j, np.arange(len(up)), up)
    return np.column_stack([u, 1 - v]).astype("<f4")


def finish(points, triangles, cfg, guide, rgb, *, strength=0.93):
    """Return UVs and one atlas. Do not change any vertices, faces or materials."""
    if not 0 <= strength <= 1:
        raise ValueError("Leaf strength must be between zero and one")
    box = np.asarray(cfg["box"], dtype=float)
    step = cfg["step_m"]
    vertices = np.asarray(points, dtype=float)
    faces = np.asarray(triangles)
    guide = np.asarray(guide, dtype=float)
    if not (
        box.shape == (4,)
        and step in (2, 3, 4)
        and np.isfinite(box).all()
        and np.all((box[2:] - box[:2] >= 32) & (box[2:] - box[:2] <= 512))
        and vertices.ndim == 2
        and vertices.shape[1] == 3
        and len(vertices)
        and np.isfinite(vertices).all()
        and np.all((vertices[:, :2] > box[:2]) & (vertices[:, :2] < box[2:]))
        and faces.ndim == 2
        and faces.shape[1] == 3
        and 0 < len(faces) <= 100000
        and faces.dtype.kind in "iu"
        and faces.min() >= 0
        and faces.max() < len(vertices)
        and guide.ndim == 2
        and guide.shape[1] == 2
        and len(guide) >= 2
        and np.isfinite(guide).all()
        and rgb.dtype == np.uint8
        and rgb.shape == (512, 512, 3)
    ):
        raise ValueError("Mismatched grove, source bounds or guide")
    uv = _layout(vertices, faces, box, step, guide)
    return uv, _colour(vertices, faces, box[:2], box[2:] - box[:2], uv, rgb, strength)

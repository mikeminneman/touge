"""Check smoothness independently of topological continuity at survey borders."""

import numpy as np

from .road import robust_fit


def grid_steps(m, threshold=0.005, *, transverse_reference=None):
    """Measure abrupt slope changes without treating a constant grade as a crack.

    The second difference on the uniform lattice reports the change in height
    increment over adjacent steps. It is a smoothness diagnostic, not a gap.
    """
    grid = m["vertices"].reshape(len(m["station"]), -1, 3)
    z = grid[:, :, 2]
    longitudinal = np.abs(np.diff(z, n=2, axis=0))
    transverse = np.abs(np.diff(z, n=2, axis=1))
    raw = float(transverse.max())
    if transverse_reference is not None:
        # Compare quadratic crown at the original 20 cm pitch. Also check
        # every raw height against the polynomial before rescaling its curvature.
        step = m["widths"] / (z.shape[1] - 1)
        d = np.arange(z.shape[1]) - z.shape[1] // 2
        y = step[:, None] * d
        expected = (
            z[:, [z.shape[1] // 2]]
            + m["bank"][:, None] * y
            + m["crown"][:, None] * y**2
        )
        if not np.allclose(z, expected, rtol=0, atol=1e-6):
            raise ValueError("Transverse height discontinuity")
        transverse *= np.minimum(1, transverse_reference / step[:, None]) ** 2
    peak = max(longitudinal.max(), transverse.max())
    if not np.isfinite(peak) or peak > threshold:
        raise ValueError(f"Abrupt height change {peak * 1000:.2f} mm on road grid")
    return {
        **(
            {"raw_transverse_change_m": raw, "reference_m": transverse_reference}
            if transverse_reference is not None
            else {}
        ),
        "max_longitudinal_change_m": float(longitudinal.max()),
        "max_transverse_change_m": float(transverse.max()),
    }


def borders(road, mesh):
    """Inspect crossings of original 400 x 300 m LP sheets.

    Compare robust one-sided predictions at common XY stations. No source
    correction is inferred from these differences.
    """
    grid = mesh["vertices"].reshape(len(mesh["station"]), -1, 3) + mesh["origin"]
    samples = road["ground"][~road["test"]]
    s = mesh["station"]
    centre = grid[:, grid.shape[1] // 2]
    checks = []
    for axis, pitch in enumerate((400, 300)):
        sheet = np.floor(grid[:, :, axis] / pitch)
        cross = sheet[:-1] != sheet[1:]
        for i in np.flatnonzero(cross[:, grid.shape[1] // 2]):
            limit = (
                max(sheet[i, grid.shape[1] // 2], sheet[i + 1, grid.shape[1] // 2])
                * pitch
            )
            vec = centre[i + 1, :2] - centre[i, :2]
            fraction = (limit - centre[i, axis]) / vec[axis]
            pos = centre[i, :2] + fraction * vec
            station = s[i] + fraction * (s[i + 1] - s[i])
            t = vec / np.linalg.norm(vec)
            points = samples[np.linalg.norm(samples[:, :2] - pos, axis=1) < 4]
            dz = []
            # Five offsets along the border. Retain both sides only when they
            # have nearby support, avoiding extrapolation from an empty shoulder.
            for offset in np.arange(-1.5, 1.51, 0.75):
                xy = pos.copy()
                xy[1 - axis] += offset
                fits = []
                for side in (-1, 1):
                    p = points[(points[:, axis] - limit) * side > 0]
                    r = p[:, :2] - xy
                    radius = np.linalg.norm(r, axis=1)
                    ok = radius < 2.5
                    if ok.sum() < 35 or radius.min() > 0.65:
                        break
                    b, _ = robust_fit(r[ok] @ t, r[ok] @ [-t[1], t[0]], p[ok, 2])
                    fits.append(b[0])
                if len(fits) == 2:
                    dz.append(float(fits[1] - fits[0]))
            nearby = np.abs(s[:-1] - station) < 8
            pairs = np.nonzero(cross & nearby[:, None])
            ii, jj = pairs
            valid = (ii >= 1) & (ii < len(s) - 2)
            ii, jj = ii[valid], jj[valid]
            rise = np.diff(grid[:, :, 2], axis=0)
            change = (
                max(
                    float(abs(rise[ii, jj] - rise[ii + shift, jj]).max())
                    for shift in (-1, 1)
                )
                if len(ii)
                else None
            )
            checks.append(
                {
                    "station_m": float(station),
                    "axis": ["easting", "northing"][axis],
                    "border_m": float(limit),
                    "crossing_columns": len(set(jj)),
                    "max_change_m": change,
                    "source_deltas_m": dz,
                    "source_review": len(dz) < 3 or max(map(abs, dz)) > 0.03,
                }
            )
    return sorted(checks, key=lambda x: x["station_m"])

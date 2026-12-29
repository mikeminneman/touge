"""Local-only, measured sections of the departure island at the Hakone toll."""

import zipfile
from pathlib import Path

import laspy
import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from touge import junctions, project, road, survey
from touge.acr import _require


class Frame:
    """Forward guide metres, signed left offset from fitted path, LAS elevation."""

    def __init__(self, fit):
        self.fit = fit
        self.s = fit["s"]
        self.tangent, self.normal = road.frame(fit["xy"])
        self.tree = cKDTree(fit["xy"])

    def check_anchors(self, guide, lane):
        """Replay the interior of junctions.build away from all transitions."""
        initial = survey.stations(guide, self.s)
        path = junctions.anchors(lane, self.s)
        offset = road.frame(road.smooth(initial, 10))[1] * path[:, :1]
        xy = road.smooth(initial + offset, 5)
        edges = road.smooth(path[:, 1:], 5)
        use = (self.s >= 740) & (self.s <= 870)
        _require(
            lane["start"] < 740
            and lane["end"] > 870
            and use.any()
            and np.array_equal(xy[use], self.fit["xy"][use])
            and np.array_equal(edges[use], self.fit["edges"][use]),
            "Fitted through path or edges differ from lane anchors",
        )
        return {
            "max_smoothing_shift_m": float(
                np.max(np.linalg.norm((xy - initial - offset)[use], axis=1))
            ),
            "max_right_width_change_m": float(
                np.max(abs((edges[:, 0] - path[:, 1])[use]))
            ),
        }

    def interpolate(self, q, values):
        return np.stack([np.interp(q, self.s, col) for col in values.T], axis=-1)

    def map(self, q, off):
        return (
            self.interpolate(q, self.fit["xy"])
            + self.interpolate(q, self.normal) * np.asarray(off)[..., None]
        )

    def project(self, p):
        i = self.tree.query(p[:, :2])[1]
        dx = p[:, :2] - self.fit["xy"][i]
        return self.s[i] + np.sum(dx * self.tangent[i], axis=1), np.sum(
            dx * self.normal[i], axis=1
        )

    def deck_height(self, q, off):
        def at(key):
            return np.interp(q, self.s, self.fit[key])

        return at("z") + at("bank") * off + at("crown") * off**2

    def local_offset(self, q, vertices, faces):
        """Cut the actual projected triangles along a fitted cross section."""
        c = self.map(q, 0.0)
        n = self.interpolate(q, self.normal)
        n /= np.linalg.norm(n)
        delta = vertices[:, :2] - c
        d = delta @ (n[::-1] * [1, -1])
        select = (d[faces].min(1) <= 0) & (d[faces].max(1) > 0)
        if not select.any():
            return None
        tri = vertices[faces[select]]
        a = d[faces[select]]
        b = np.roll(a, -1, axis=1)
        i, j = np.where((a <= 0) != (b <= 0))
        p = tri[i, j]
        t = (a[i, j] / (a[i, j] - b[i, j]))[:, None]
        crossing = p + t * (tri[i, (j + 1) % 3] - p)
        y = (crossing[:, :2] - c) @ n
        return float(y.min()), float(y.max()), float(crossing[:, 2].max())


def survey_inputs(folder, frame, inventory):
    """Use only the local registered original LP archives, retaining strip IDs."""
    select = (frame.s >= 755) & (frame.s <= 867)
    polygon = sh.LineString(frame.fit["xy"][select]).buffer(13)
    lo, hi = np.array(polygon.bounds).reshape(2, 2)
    root = folder.resolve().parents[1] / "raw/2019/LP"
    photos, points, hashes = [], [], {}
    for tile in survey.tiles(polygon):
        rel = Path(tile[:2]) / tile[2:4] / tile[4:6] / (tile + ".zip")
        laser, photo = root / "Ground" / rel, root / "Ortho" / rel
        hashes[tile] = {"lp": project.sha(laser), "ortho": project.sha(photo)}
        photos.append(photo)
        with zipfile.ZipFile(laser) as z:
            (member,) = [name for name in z.namelist() if name.lower().endswith(".las")]
            with z.open(member) as data, laspy.open(data) as src:
                _require(
                    inventory[tile]["points"] == src.header.point_count,
                    "Local sheet inventory differs",
                )
                for c in src.chunk_iterator(500000):
                    use = (
                        (c.x >= lo[0])
                        & (c.x <= hi[0])
                        & (c.y >= lo[1])
                        & (c.y <= hi[1])
                    )
                    if not use.any():
                        continue
                    p = np.c_[
                        c.x[use],
                        c.y[use],
                        c.z[use],
                        c.classification[use],
                        c.intensity[use],
                        c.point_source_id[use],
                    ]
                    points.append(p[sh.contains_xy(polygon, p[:, 0], p[:, 1])])
    return np.vstack(points), photos, hashes


def crest(off, dz, *, single_strip=False):
    """Strongest broad local rise relative to both flanks. Never bridge a gap."""
    if len(off) < 60:
        return None
    y = np.arange(-10.0, -0.4, 0.05)
    order = np.argsort(off)
    off, dz = off[order], dz[order]

    def bins(half):
        med = np.full(len(y), np.nan)
        lo, hi = np.searchsorted(off, y - half), np.searchsorted(off, y + half)
        for j in np.flatnonzero(hi - lo >= 3):
            med[j] = np.median(dz[lo[j] : hi[j]])
        return med

    wide = bins(0.21)
    d = 21  # 1.05 m at 5 cm pitch
    score = wide[d:-d] - np.maximum(wide[: -2 * d], wide[2 * d :])
    valid = (y[d:-d] <= -2.15) & (y[d:-d] >= -8.15) & np.isfinite(score)
    if not valid.any() or score[valid].max() < 0.052:
        return None
    peak = np.argmax(np.where(valid, score, -np.inf)) + d
    axis = y[peak]
    low = (off >= axis - 1.38) & (off <= axis - 0.78)
    high = (off >= axis + 0.78) & (off <= axis + 1.38)
    core = abs(off - axis) <= 0.24
    if min(low.sum(), core.sum(), high.sum()) < 4:
        return None
    left, top, right = [np.median(dz[mask]) for mask in (low, core, high)]
    if min(top - left, top - right) < 0.047:
        return None
    line = np.interp(y, [axis - 1.08, axis + 1.08], [left, right])
    profile = bins(0.182 if single_strip else 0.112) - line
    support = profile >= 0.5 * (top - 0.5 * (left + right))
    if not support[peak]:
        return None
    i = j = peak
    while i and support[i - 1]:
        i -= 1
    while j < len(y) - 1 and support[j + 1]:
        j += 1
    width = y[j] - y[i] + 0.05
    if not 0.38 <= width <= 1.55:
        return None
    centre = (y[j] + y[i]) / 2
    bands = (
        (off >= centre - 1.4) & (off <= centre - 0.75),
        abs(off - centre) < 0.30,
        (off >= centre + 0.75) & (off <= centre + 1.4),
    )
    if not all(mask.any() for mask in bands):
        return None
    outer, top, inner = [np.median(dz[mask]) for mask in bands]
    return {
        "centre_m": float(centre),
        "width_m": float(width),
        "inner_m": float(centre + width / 2),
        "rise_m": float(top - (outer + inner) / 2),
        "support": [int(mask.sum()) for mask in bands],
    }


def sections(stations, p, q, off, dz):
    """Cross-check the aggregate with separate flight passes from the same survey."""
    allowed = (off >= -10.5) & (off <= -0.25) & (abs(dz) <= 0.39)
    q, off, dz, strip = q[allowed], off[allowed], dz[allowed], p[allowed, 5]
    records = []
    for s in stations:
        local = abs(q - s) <= 0.85
        data = crest(off[local], dz[local])
        row = {"station_m": float(s), "survey": data, "strips": {}, "holds": []}
        records.append(row)
        if data is None:
            row["holds"].append("no continuous crest support")
            continue
        wider = abs(q - s) <= 1.15
        for code in np.unique(strip[wider]):
            test = wider & (strip == code)
            found = crest(off[test], dz[test], single_strip=True)
            if found:
                row["strips"][str(int(code))] = found["centre_m"]
        centers = list(row["strips"].values())
        if len(centers) < 2:
            row["holds"].append("fewer than two strip profiles")
        elif np.ptp(centers) > 0.15:
            row["holds"].append("strip centre spread above 15 cm")
        if data["rise_m"] < 0.10:
            row["holds"].append("low relative rise")
    return records


def context(frame, photos, rows):
    """Compare the registered crest colour with adjacent surfaces, without classification."""
    active = [r for r in rows if r["survey"]]
    _require(active, "No supported median sections")
    s = np.array([r["station_m"] for r in active])
    y = np.array([r["survey"]["centre_m"] for r in active])
    x = s[:, None, None] + np.arange(-2, 3)[None, :, None] * 0.2
    offset = y[:, None, None] + np.array([-1.1, -0.2, 0, 0.2, 1.1])[None, None, :]
    rgb = survey.orthophoto(photos, frame.map(x, offset)).astype(float)
    _require((rgb.max(-1) > 0).all(), "Missing orthophoto pixels")
    on = np.median(rgb[:, :, 1:-1], axis=(1, 2))
    side = np.median(rgb[:, :, [0, -1]], axis=(1, 2))
    for row, col, flank in zip(active, on, side, strict=True):
        row["survey"]["centre_rgb"] = col.tolist()
        row["survey"]["adjacent_rgb"] = flank.tolist()


def edge_trace(frame, photos, p, q, y, dz, paint):
    """Check the existing right stripe against local brightness only, without inferring a line."""
    vertices, faces = paint
    _, offset = frame.project(vertices)
    negative = faces[(offset[faces] < -0.5).all(1)]
    stations = np.arange(761.0, 801.0, 0.5)
    centers = []
    for station in stations:
        edge = frame.local_offset(station, vertices, negative)
        _require(
            edge and 0.08 < edge[1] - edge[0] < 0.22, "Ambiguous archived right stripe"
        )
        centers.append((edge[0] + edge[1]) / 2)
    centers = np.asarray(centers)
    # Use narrow sidebands near the visual stripe, no extrapolation from cadence.
    sample = stations[:, None, None] + np.arange(-2, 3)[None, :, None] * 0.2
    lateral = centers[:, None, None] + np.arange(-4, 5)[None, None, :] * 0.2
    rgb = survey.orthophoto(photos, frame.map(sample, lateral)).astype(float)
    _require((rgb.max(-1) > 0).all(), "Missing stripe image coverage")
    brightness = rgb.mean(-1)
    contrast = np.median(brightness[:, :, 3:6].max(-1), axis=1) - np.median(
        brightness[:, :, [0, 1, 7, 8]], axis=(1, 2)
    )
    edge_rows = []
    for x, off, level in zip(stations, centers, contrast, strict=True):
        use = (abs(q - x) < 0.65) & (p[:, 3] == 2) & (abs(dz) < 0.13)
        distance = abs(y[use] - off)
        intensities = p[use, 4]
        core = intensities[distance < 0.20]
        background = intensities[(distance >= 0.55) & (distance <= 0.95)]
        ratio = None
        if len(core) >= 4 and len(background) >= 8 and np.median(background) > 0:
            ratio = float(np.median(core) / np.median(background))
        edge_rows.append(
            {
                "station_m": float(x),
                "signed_offset_m": float(off),
                "photo_contrast": float(level),
                "laser_ratio": ratio,
                "laser_counts": [len(core), len(background)],
            }
        )
    return edge_rows

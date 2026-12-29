"""Recover the two Skyline canopy sections and local road planes from FY2019 LP."""

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import laspy
import numpy as np
import shapely as sh
from scipy.optimize import least_squares

from touge import aprons, survey
from touge.acr import _require

GUIDE = Path("routes/skylines.geojson")
GUIDE_SHA256 = "89a51c9fbfc187d2a8d44aaec8b030fa54a470bcf94d5a14570440dff567814d"
SITES = {
    "hakone": (
        749.0,
        "08MF7057",
        "31bfcafebc71d788f57a4c42574da927b0bf546bec00e42bd9f24aad08b54c60",
    ),
    "minami": (
        12939.5,
        "08NF0105",
        "dd1b8489b453b1f1137d3ef8c97ce1583daed1717c56a022de1e85153e978b39",
    ),
}


def frame(at, station):
    s = np.array([station])
    origin = at(s, np.zeros(1))[0]
    left = at(s, np.ones(1))[0] - origin
    axes = np.array([left[::-1] * [1, -1], left])
    _require(abs(np.linalg.det(axes) - 1) < 1e-6, "Invalid guide frame")
    return origin, axes


def crop(origin, axes, code, digest):
    box = sh.Polygon(
        np.array([[-20, -15], [20, -15], [20, 15], [-20, 15]]) @ axes + origin
    )
    _require(list(survey.tiles(box)) == [code], "Unregistered survey sheet")
    path = (
        survey.RAW
        / "2019/LP/Ground"
        / code[:2]
        / code[2:4]
        / code[4:6]
        / (code + ".zip")
    )
    with path.open("rb") as fp:
        _require(
            hashlib.file_digest(fp, "sha256").hexdigest() == digest,
            "Unregistered LP archive",
        )
    pieces = []
    with (
        ZipFile(path) as archive,
        archive.open(code + ".las") as fp,
        laspy.open(fp) as data,
    ):
        for p in data.chunk_iterator(300000):
            uv = (np.column_stack([p.x, p.y]) - origin) @ axes.T
            take = (abs(uv[:, 0]) <= 20) & (abs(uv[:, 1]) <= 15)
            if take.any():
                pieces.append(
                    np.column_stack(
                        [
                            uv[take],
                            p.z[take],
                            p.classification[take],
                            p.point_source_id[take],
                        ]
                    )
                )
    _require(bool(pieces), "No LP returns")
    return np.vstack(pieces)


def residuals(delta):
    median, p95 = np.percentile(abs(delta), [50, 95])
    return {"n": len(delta), "median_abs_m": median, "p95_abs_m": p95}


def fit(func, initial, scale=0.02):
    result = least_squares(func, initial, loss="soft_l1", f_scale=scale)
    _require(result.success and np.isfinite(result.x).all(), "Survey fit failed")
    return result.x


def plane(u, v, z):
    _require(
        len(u) >= 100 and np.ptp(u) > 3 and np.ptp(v) > 6, "Incomplete plane support"
    )
    return fit(lambda a: a[0] + a[1] * u + a[2] * v - z, [np.median(z), 0, 0])


def road_samples(site, p):
    u, v, _, c, _ = p.T
    # Keep three open strips away from median, booth and verge returns.
    if site == "hakone":
        lanes = (abs(v + 5.6) < 1.1) | (abs(v) < 1.5) | (abs(v - 5.1) < 1.3)
    else:
        lanes = (abs(v - 1.9) < 1.1) | (abs(v - 6.55) < 1.3) | (abs(v - 11) < 1.1)
    return p[(c == 2) & lanes & (abs(u) < 12), :3]


def road_fit(site, p):
    u, v, z = road_samples(site, p).T
    _require(
        u.min(initial=0) < -10 and u.max(initial=0) > 10, "Need both road approaches"
    )
    z0, du, dv = plane(u, v, z)
    return {
        "z0_m": z0,
        "slope_u": du,
        "slope_v": dv,
        "fit": residuals(z - z0 - du * u - dv * v),
        "central_samples": int((abs(u) < 3).sum()),
    }


def rotation(theta):
    c, s = np.cos(theta), np.sin(theta)
    return np.array([[c, s], [-s, c]])


def gable(u, v, z):
    """Fit Hakone main panels, then estimate projecting ends and folded edges."""
    use = (abs(u - 0.7) < 6.9) & (abs(v + 0.25) < 7.8)
    _require(use.sum() > 500 and np.ptp(v[use]) > 15, "Incomplete Hakone roof")

    def error(a):
        angle, offset, peak, knee, steep, shallow, sx = a
        x, y = rotation(angle) @ np.vstack([u[use] - 0.7, v[use] - offset])
        return (
            peak
            + sx * x
            - steep * np.minimum(abs(y), knee)
            - shallow * np.maximum(abs(y) - knee, 0)
            - z[use]
        )

    params = fit(error, [0, -0.25, 967, 3, 0.55, 0.2, 0])
    angle, offset, peak, knee, steep, shallow, sx = params
    _require(
        2 < knee < 4 and 0.45 < steep < 0.75 and 0.15 < shallow < 0.35,
        "Unsupported compound pitch",
    )
    R = rotation(angle)
    x, y = R @ np.vstack([u - 0.7, v - offset])
    d = abs(y)
    panel = d < 7.85
    rise = -steep * np.minimum(d, knee) - shallow * np.maximum(d - knee, 0)
    # Measure both end lines independently in half-metre transverse bands.
    edges = []
    for a in np.arange(0.25, 8, 0.5):
        band = (abs(d - a) < 0.25) & panel & (abs(z - peak - rise - sx * x) < 0.15)
        _require(band.sum() >= 20, "Insufficient gable edge evidence")
        edges.append([np.median(rise[band]), *np.percentile(x[band], [0.25, 99.75])])
    dz, lo, hi = np.array(edges).T
    dx = np.median((hi + lo) * 0.5)
    span, flare = fit(lambda a: a[0] + a[1] * dz - (hi - lo), [15, 0.5], 0.06)
    _require(0.2 < flare < 0.8, "Missing raked fascia")
    center = np.array([0.7, offset]) + dx * R[0]
    peak += sx * dx
    # Locate the two step transitions from pooled outer-edge samples.
    zc = z - sx * (x - dx)
    widths = np.arange(7.6, 8.61, 0.04)
    bands = [zc[abs(d - w) < 0.02] for w in widths]
    _require(all(len(band) for band in bands), "Missing gutter returns")
    levels = [np.median(band) for band in bands]
    low = widths[np.array(levels) < peak - 3.16]
    _require(len(low) >= 4 and np.isfinite(levels).all(), "Missing gutter returns")
    drop, lip = low.min() - 0.02, low.max() + 0.02
    outer = np.percentile(d, 99.8)
    _require(lip - drop > 0.2 and outer - lip > 0.10, "Incomplete lip or trough")
    trough_z = np.median(zc[(d > drop + 0.07) & (d < lip - 0.07)])
    lip_z = np.median(zc[d > lip + 0.06])
    zk = peak - knee * steep
    ze = zk - (drop - 0.04 - knee) * shallow
    side = [
        [knee, zk],
        [drop - 0.04, ze],
        [drop + 0.04, trough_z],
        [lip - 0.04, trough_z],
        [lip + 0.04, lip_z],
        [outer, lip_z],
    ]
    section = np.array([[-d, z] for d, z in reversed(side)] + [[0, peak]] + side)
    lengths = span + flare * (np.maximum(section[:, 1], ze) - peak)
    return {
        "center_uv_m": center,
        "yaw_deg": np.degrees(angle),
        "width_m": outer * 2,
        "length_m": span,
        "slope_x": sx,
        "profile_yz_m": section,
        "profile_lengths_m": lengths,
        "pitch_inner": steep,
        "pitch_outer": shallow,
        "knee_m": knee,
        "panel_fit": residuals(error(params)),
        "end_span_fit": residuals(span + flare * dz - (hi - lo)),
    }


def low_roof(u, v, z):
    """Find the skew of the two long edges before fitting Minami's fall."""
    edges = []
    for a in np.arange(-3, 12, 0.7):
        strip = u[abs(v - a) < 0.35]
        _require(len(strip) > 20, "Incomplete Minami edge")
        edges.append([a, *np.percentile(strip, [0.5, 99.5])])
    ys, lo, hi = np.array(edges).T

    def error(a):
        return np.r_[a[0] + a[2] * ys - lo, a[1] + a[2] * ys - hi]

    limits = fit(error, [lo.mean(), hi.mean(), 0], 0.07)
    angle = -np.arctan(limits[2])
    R = rotation(angle)
    xy = np.stack([u, v], axis=1) @ R.T
    bounds = np.percentile(xy, [0.2, 99.8], axis=0)
    center = bounds.mean(axis=0)
    x, y = (xy - center).T
    length, width = bounds[1] - bounds[0]
    use = (abs(x) < length / 2 - 0.55) & (abs(y) < width / 2 - 0.45)
    z0, sx, sy = plane(x[use], y[use], z[use])
    ends = np.array([-0.5, 0.5]) * width
    return {
        "center_uv_m": center @ R,
        "yaw_deg": np.degrees(angle),
        "width_m": width,
        "length_m": length,
        "slope_x": sx,
        "slope_y": sy,
        "profile_yz_m": np.column_stack([ends, z0 + sy * ends]),
        "profile_lengths_m": [length, length],
        "panel_fit": residuals((z - z0 - sx * x - sy * y)[use]),
        "edge_fit": residuals(error(limits)),
    }


def roof_samples(site, p):
    u, v, z, c, _ = p.T
    if site == "hakone":
        bounds = (
            (abs(u - 0.7) < 8.5) & (abs(v + 0.25) < 8.8) & (z > 963.6) & (z < 967.6)
        )
    else:
        bounds = (
            (abs(u) < 5.25) & (v > -5.25) & (v < 13.35) & (z > 913.05) & (z < 913.65)
        )
    return p[bounds & (c != 2), :3]


def roof_fit(site, p):
    points = roof_samples(site, p)
    func = gable if site == "hakone" else low_roof
    roof = func(*points.T)
    _require(
        16 < roof["width_m"] < 18
        and (
            14 < roof["length_m"] < 17 if site == "hakone" else 7 < roof["length_m"] < 9
        )
        and abs(roof["yaw_deg"]) < 10
        and roof["panel_fit"]["p95_abs_m"] < 0.08,
        "Check canopy size, yaw and panel support",
    )
    x, y = (
        (points[:, :2] - roof["center_uv_m"]) @ rotation(np.radians(roof["yaw_deg"])).T
    ).T
    predicted = np.interp(y, *roof["profile_yz_m"].T) + x * roof["slope_x"]
    roof["fit"] = residuals(predicted - points[:, 2])
    return roof


def measure(site, p):
    _require(
        site in SITES and p.ndim == 2 and p.shape[1] == 5 and np.isfinite(p).all(),
        "Invalid survey cloud",
    )
    roof = roof_fit(site, p)
    road = road_fit(site, p)
    strips = {}
    for number in np.unique(p[:, 4]):
        part = p[p[:, 4] == number]
        r = roof_fit(site, part)
        ground = road_fit(site, part)
        strips[str(int(number))] = {
            k: r[k]
            for k in ("center_uv_m", "yaw_deg", "width_m", "length_m", "panel_fit")
        }
        strips[str(int(number))].update(
            roof_center_z_m=np.interp(0, *r["profile_yz_m"].T), road_z0_m=ground["z0_m"]
        )
    return {"roof": roof, "road": road, "flight_strips": strips}


def rounded(data):
    if isinstance(data, dict):
        return {k: rounded(v) for k, v in data.items()}
    if isinstance(data, (np.ndarray, list)):
        return [rounded(v) for v in data]
    if isinstance(data, (float, np.floating)):
        return round(float(data), 6)
    return data


def plot(path, gates, clouds):
    """Private engineering plate. Project samples onto the transverse roof section."""
    from matplotlib.figure import Figure
    from matplotlib.ticker import MultipleLocator

    ink, muted, fit_color, paper = "#142f3f", "#526977", "#c54e29", "#f7f6f1"
    fig = Figure(figsize=(15, 11), facecolor=paper)
    axes = fig.subplots(2, 2, width_ratios=[1, 1.84])
    fig.subplots_adjust(
        left=0.055, right=0.977, top=0.86, bottom=0.093, wspace=0.17, hspace=0.4
    )
    fig.text(
        0.045,
        0.95,
        "Skyline toll gates    /    Airborne laser survey",
        color=ink,
        fontsize=22,
        weight="bold",
    )
    fig.text(
        0.045,
        0.916,
        "PLAN     u forward, v left     /     SECTION     Looking forward at the roof midpoint     /     Elevation in original LAS metres",
        color=muted,
        fontsize=11,
    )
    for (plan, section), (site, record) in zip(axes, gates.items(), strict=True):
        for ax in (plan, section):
            ax.set_facecolor("#fffefb")
            ax.set_axisbelow(True)
            ax.grid(color="#e0e5e6", lw=0.7)
            ax.spines[:].set_visible(False)
            ax.tick_params(colors=muted, labelsize=9, length=0, pad=6)
            ax.ticklabel_format(useOffset=False)
        r, d = record["roof"], record["road"]
        p = clouds[site]
        roof = roof_samples(site, p)
        road = road_samples(site, p)
        center = np.array(r["center_uv_m"])
        R = rotation(np.radians(r["yaw_deg"]))
        y, z = np.array(r["profile_yz_m"]).T
        lengths = np.array(r["profile_lengths_m"])
        outline = (
            np.vstack(
                [
                    np.column_stack([lengths / 2, y]),
                    np.column_stack([-lengths[::-1] / 2, y[::-1]]),
                ]
            )
            @ R
            + center
        )
        plan.set_title(
            f"{site.upper()}    /    Guide {record['guide_anchor_m']:,.1f} m",
            fontsize=14,
            color=ink,
            weight="bold",
            loc="left",
            pad=12,
        )
        plan.scatter(*road[:, :2].T, s=2, color="#628977", linewidths=0)
        plan.scatter(*roof[:, :2].T, s=2.8, color="#396d89", linewidths=0)
        plan.plot(*np.vstack([outline, outline[0]]).T, color=fit_color, lw=1.6)
        plan.plot(
            *(np.array([[0, -10], [0, 10]]) @ R + center).T, ls="--", lw=1, color=ink
        )
        plan.set(
            xlim=(-13, 13),
            ylim=(center[1] - 10, center[1] + 10),
            xlabel="u  (m)",
            ylabel="v  (m)",
            aspect="equal",
        )
        section.set_title(
            f"{r['length_m']:.2f} × {r['width_m']:.2f} m     /     Yaw {r['yaw_deg']:+.2f}°     /     {r['panel_fit']['n']:,} panel samples",
            loc="left",
            pad=12,
            color=ink,
            fontsize=13,
        )
        gradient = np.array([d["slope_u"], d["slope_v"]])
        road_z = d["z0_m"] + center @ gradient
        x0, y0 = ((roof[:, :2] - center) @ R.T).T
        x1, y1 = ((road[:, :2] - center) @ R.T).T
        section.scatter(
            y0, roof[:, 2] - x0 * r["slope_x"], s=6, color="#396d89", linewidths=0
        )
        section.scatter(
            y1, road[:, 2] - x1 * (R[0] @ gradient), s=5, color="#628977", linewidths=0
        )
        section.plot(y, z, "o-", color=fit_color, lw=1.35, ms=3)
        section.plot(y, road_z + y * (R[1] @ gradient), "--", color=fit_color, lw=1.5)
        section.set(
            xlim=(12.25, -12.25),
            ylim=(road_z - 0.72, road_z + 9.75),
            aspect="equal",
            xlabel="Roof transverse y  (m)      •      positive left",
            ylabel="Elevation  (m)",
        )
        section.yaxis.set_major_locator(MultipleLocator(2))
        top = np.interp(0, y, z)
        section.annotate(
            f"{top:.3f} m",
            (0, top),
            xytext=(0, 12),
            textcoords="offset points",
            ha="center",
            fontsize=10,
            color=ink,
            weight="bold",
        )
        kind = (
            f"Inner pitch {r['pitch_inner'] * 100:.1f}%    /    Outer pitch {r['pitch_outer'] * 100:.1f}%    /    Knees at ±{r['knee_m']:.2f} m"
            if site == "hakone"
            else f"Fall to left {z[0] - z[-1]:.3f} m    /    Cross slope {100 * r['slope_y']:+.2f}%    /    Forward slope {100 * r['slope_x']:+.2f}%"
        )
        section.text(
            0.045,
            0.36,
            kind,
            transform=section.transAxes,
            fontsize=11,
            color=ink,
            weight="bold",
        )
        section.text(
            0.045,
            0.252,
            f"Top above road {top - road_z:.3f} m     /     Road {road_z:.3f} m     /     Panel P95 error {1000 * r['panel_fit']['p95_abs_m']:.0f} mm",
            transform=section.transAxes,
            fontsize=10.5,
            color=muted,
        )
    fig.text(
        0.045,
        0.026,
        "Blue   roof samples       Green   road samples       Orange   fit       Dashed road   interpolation",
        fontsize=10,
        color=ink,
    )
    fig.text(
        0.97,
        0.026,
        "VIRTUAL SHIZUOKA FY2019 via AIGID  •  CC BY 4.0    /    © OpenStreetMap contributors",
        ha="right",
        fontsize=8.5,
        color=muted,
    )
    path.parent.mkdir(exist_ok=True, parents=True)
    fig.savefig(path, dpi=140)


def run(plot_path=None):
    _require(
        hashlib.sha256(GUIDE.read_bytes()).hexdigest() == GUIDE_SHA256,
        "Unregistered guide",
    )
    at = aprons.frame(survey.route(GUIDE))
    gates = {}
    clouds = {}
    for site, (station, code, digest) in SITES.items():
        origin, axes = frame(at, station)
        p = crop(origin, axes, code, digest)
        clouds[site] = p
        gates[site] = dict(
            guide_anchor_m=station,
            origin_EN_m=origin.tolist(),
            forward_EN=axes[0].tolist(),
            left_EN=axes[1].tolist(),
            sheet=code,
            archive_sha256=digest,
            **rounded(measure(site, p)),
        )
    if plot_path is not None:
        plot(plot_path, gates, clouds)
    return {
        "guide_sha256": GUIDE_SHA256,
        "credit": "Processed Virtual Shizuoka FY2019 LP Ground, Shizuoka Prefecture via AIGID, CC BY 4.0. Guide © OpenStreetMap contributors, ODbL.",
        "frame": "EPSG:6676 east,north metres. Original LAS Z metres. u forward, v left. Positive yaw rotates u toward v.",
        "gates": gates,
    }


def write_register(path, data):
    """Match the repository's LF policy on Windows as well as Linux."""
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--plot", type=Path, help="Optional local plan and section PNG")
    args = parser.parse_args()
    write_register(args.out, run(args.plot))

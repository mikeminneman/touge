"""Fit FY2019 roof planes within the five reviewed station-side landmarks."""

import argparse
import hashlib
import json
import tomllib
from pathlib import Path
from zipfile import ZipFile

import laspy
import numpy as np
import shapely as sh

from integrations import toll_survey as ts
from touge import aprons, survey
from touge.acr import _require
from touge.project import sha

LANDMARKS = Path("routes/skyline.landmarks.toml")
PARENT = "9d1eabb20af8b9e3f3a0783b4882711bf0e64436953a2136cb180933c345782f"
REGISTER = Path("routes/skyline.toll-neighbours.json")
PIN = "8a96fe60ad51d9f9c3bd94297225270bc522c8382a5e28bd2030e8b6a9c19176"
WINDOW = {"hakone": (-50, 2, -10, 24), "minami": (-32, 16, 44, 39)}
IDS = ("N1", "N2", "S1", "S2", "S3")


def anchors():
    _require(
        sha(LANDMARKS) == PARENT and sha(ts.GUIDE) == ts.GUIDE_SHA256,
        "Changed landmark anchors or guide",
    )
    cfg = tomllib.loads(LANDMARKS.read_text("utf-8"))
    _require(
        cfg["guide_sha256"] == ts.GUIDE_SHA256
        and tuple(r["id"] for r in cfg["roof"]) == IDS,
        "Wrong roofs",
    )
    return cfg["roof"]


def cloud(site, origin, axes):
    _, code, digest = ts.SITES[site]
    bounds = sh.box(*WINDOW[site])
    projected = sh.Polygon(sh.get_coordinates(bounds) @ axes + origin)
    _require(list(survey.tiles(projected)) == [code], "Wrong neighbour sheet")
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
            "Changed LP archive",
        )
    crops = []
    with (
        ZipFile(path) as archive,
        archive.open(code + ".las") as fp,
        laspy.open(fp) as data,
    ):
        for p in data.chunk_iterator(300000):
            uv = (np.column_stack([p.x, p.y]) - origin) @ axes.T
            inside = sh.contains_xy(bounds, *uv.T)
            if inside.any():
                crops.append(
                    np.column_stack(
                        [
                            uv[inside],
                            p.z[inside],
                            p.classification[inside],
                            p.point_source_id[inside],
                        ]
                    )
                )
    _require(bool(crops), "Empty roof crop")
    return np.vstack(crops)


def outline(item):
    if "outline" in item:
        local = np.asarray(item["outline"])
    else:
        local = (
            np.array([[-0.5, -0.5], [0.5, -0.5], [0.5, 0.5], [-0.5, 0.5]])
            * item["size"]
        )
    R = ts.rotation(np.radians(item["angle_deg"]))
    return local @ R + item["centre"]


def roof_z(model, uv):
    rot = ts.rotation(np.radians(model["yaw_deg"]))
    x, y = np.moveaxis((np.asarray(uv) - model["center_uv_m"]) @ rot.T, -1, 0)
    return (
        model["z0_m"]
        + np.where(x < 0, model["slope_x_lo"], model["slope_x_hi"]) * x
        + model["slope_y"] * y
    )


def fit_panel(item, points):
    """Use the reviewed footprint for selection, independently solve the ridge."""
    center = np.array(item["centre"])
    theta = np.radians(item["angle_deg"])
    R = ts.rotation(theta)
    x, y = ((points[:, :2] - center) @ R.T).T
    z = points[:, 2]
    _require(
        len(x) > 100 and np.ptp(x) > 2 and np.ptp(y) > 2, "Insufficient roof support"
    )
    lo, hi = item["slopes"]
    if lo or hi:
        _require(
            min(lo, hi) > 0 and min((x > 0).sum(), (x < 0).sum()) > 40,
            "Both pitches required",
        )

        def err(a):
            dx, angle, h, low, high, fall = a
            X, Y = ts.rotation(angle) @ np.vstack([x - dx, y])
            return h + np.minimum(low * X, high * X) + fall * Y - z

        dx, dtheta, h, low, high, fall = ts.fit(
            err, [0, 0, item["top_z_m"], lo, -hi, 0]
        )
        _require(
            abs(dx) < 0.25 and abs(dtheta) < 0.05 and low > 0 > high,
            "Unsupported roof turn or pitch",
        )
        center = center + R[0] * dx
        theta += dtheta
    else:
        h, low, fall = (
            ts.plane(x, y, z)
            if np.ptp(y) > 6
            else ts.fit(
                lambda a: a[0] + a[1] * x + a[2] * y - z, [item["top_z_m"], 0, 0]
            )
        )
        high = low
    return {
        "center_uv_m": center,
        "yaw_deg": np.degrees(theta),
        "z0_m": h,
        "slope_x_lo": low,
        "slope_x_hi": high,
        "slope_y": fall,
    }


def forecourt(item, p):
    x, y = (
        (p[:, :2] - item["centre"]) @ ts.rotation(np.radians(item["angle_deg"])).T
    ).T
    if item["id"] == "N1":
        edge = np.where(x < -10.1, -2.9, -5.1)
        spans = (x > -16.25) & (x < 6.05)
    else:
        edge = -item["size"][1] / 2
        spans = abs(x) < item["size"][0] / 2
    samples = p[spans & (p[:, 3] == 2) & (y < edge - 0.3) & (y > edge - 5), 2]
    _require(
        len(samples) > 100 and abs(np.median(samples) - item["ground_z_m"]) < 0.2,
        "Unregistered forecourt grades",
    )
    return {
        "n": len(samples),
        "z_p05_median_p95_m": np.percentile(samples, [5, 50, 95]),
    }


def fit_roof(item, p):
    ring = outline(item)
    roof = sh.Polygon(ring)
    _require(roof.is_valid and roof.area > 10, "Invalid landmark ring")
    data = p[(p[:, 3] == 1) & sh.contains_xy(roof, *p[:, :2].T)]
    a, b = item["slopes"]
    prior = {
        "center_uv_m": item["centre"],
        "yaw_deg": item["angle_deg"],
        "z0_m": item["top_z_m"],
        "slope_x_lo": a,
        "slope_x_hi": -b,
        "slope_y": 0,
    }
    dz = data[:, 2] - roof_z(prior, data[:, :2])
    # N1's surveyed rear edge ran from v=20.15 to 20.10. Its 20.125 m
    # squared-off envelope in the landmark model contains two more returns.
    inliers = int((abs(dz) < 0.08).sum())
    if item["id"] == "N1":
        observed = ring.copy()
        observed[-2:, 1] = [20.15, 20.10]
        check = p[(p[:, 3] == 1) & sh.contains_xy(sh.Polygon(observed), *p[:, :2].T)]
        _require(
            (abs(check[:, 2] - roof_z(prior, check[:, :2])) < 0.08).sum()
            == item["inliers"],
            "Changed N1 surveyed edge",
        )
    _require(
        inliers == item["inliers"] + (2 if item["id"] == "N1" else 0),
        "Changed original LP support",
    )
    selection = sh.contains_xy(
        roof.buffer(-0.2, join_style="mitre"), *data[:, :2].T
    ) & (abs(dz) < 0.20)
    if item["id"] == "N2":
        # A secondary gable cuts the approach slope.
        selection &= ~((data[:, 0] < -43.9) & (data[:, 1] > 12.6) & (data[:, 1] < 17.2))
    samples = data[selection]
    model = fit_panel(item, samples)
    deltas = samples[:, 2] - roof_z(model, samples[:, :2])
    stats = ts.residuals(deltas)
    _require(stats["p95_abs_m"] < 0.075, "Ambiguous roof plane")
    refits = {}
    for flight in np.unique(samples[:, 4]):
        section = samples[samples[:, 4] == flight]
        subset = fit_panel(item, section)
        refits[str(int(flight))] = {**subset, "n": len(section)}
    _require(len(refits) >= 2, "Need overlapping flight strips")
    center = model["center_uv_m"]
    R = ts.rotation(np.radians(model["yaw_deg"]))
    grade = roof_z(model, ring)
    ridge = None
    if a > 0:
        cross = sh.LineString(center + np.array([[-20], [20]]) * R[1])
        points = sh.get_coordinates(cross.intersection(roof))
        _require(len(points) == 2, "Ambiguous main ridge")
        ridge = np.column_stack([points, roof_z(model, points)])
    local = (ring - item["centre"]) @ ts.rotation(np.radians(item["angle_deg"])).T
    return {
        **model,
        "outline_uv_m": ring,
        "ridge_uvz_m": ridge,
        "size_xy_m": np.ptp(local, axis=0),
        "corner_elevations_m": grade,
        "plan_area_m2": roof.area,
        "forecourt_z_m": item["ground_z_m"],
        "forecourt_samples": forecourt(item, p),
        "prior_fit": ts.residuals(dz[selection]),
        "fit": stats,
        "class_1_in_outline": len(data),
        "original_plane_inliers_in_placed_outline": inliers,
        "flight_strips": refits,
        "confidence": item["confidence"],
        "original": item,
    }


def cross_gable(p):
    """N2 return roof, fitted separately from the main gable."""
    u, v, z, c, _ = p.T
    pick = (
        (u > -47.25)
        & (u < -45.6)
        & (v > 12.65)
        & (v < 17.15)
        & (c == 1)
        & (abs(z - 960.9 + 0.4 * abs(v - 14.88)) < 0.14)
    )
    u, v, z = u[pick], v[pick], z[pick]
    _require(len(u) >= 100 and np.ptp(v) > 3.5, "Weak secondary gable")

    def error(a):
        cross, h, left, right, fall, skew = a
        d = v - cross - skew * (u + 46)
        return h + np.minimum(d * left, d * right) + fall * (u + 46) - z

    a = ts.fit(error, [14.88, 960.9, 0.4, -0.4, 0, 0])
    cross, z0, left, right, fall, skew = a
    return {
        "anchor_uvz_m": [-46.0, cross, z0],
        "slope_v_lo": left,
        "slope_v_hi": right,
        "slope_u": fall,
        "dv_du": skew,
        "approach_u_m": np.percentile(u, 0.5),
        "v_limits_m": np.percentile(v, [0.5, 99.5]),
        "fit": ts.residuals(error(a)),
        "confidence": "Secondary roof planes clear. Their wall lines and tie-in are inferred.",
    }


def returns(p, lower, upper):
    mask = (p[:, 3] == 1) & ((p[:, :3] > lower) & (p[:, :3] < upper)).all(axis=1)
    q = p[mask]
    _require(len(q) >= 8 and len(np.unique(q[:, 4])) >= 2, "Sparse roof detail")
    return {
        "n": len(q),
        "low_uvz_m": q[:, :3].min(axis=0),
        "high_uvz_m": q[:, :3].max(axis=0),
        "median_uvz_m": np.median(q[:, :3], axis=0),
        "strips": np.unique(q[:, 4]).astype(int).tolist(),
        "confidence": "Sparse elevated returns only. Shape, purpose and supports unknown.",
    }


def generate(plot_path=None):
    items = anchors()
    at = aprons.frame(survey.route(ts.GUIDE))
    sites, roofs, observations = {}, {}, {}
    clouds = {}
    for name, (station, sheet, digest) in ts.SITES.items():
        origin, axes = ts.frame(at, station)
        samples = cloud(name, origin, axes)
        clouds[name] = samples
        sites[name] = {
            "guide_anchor_m": station,
            "origin_EN_m": origin.tolist(),
            "forward_EN": axes[0].tolist(),
            "left_EN": axes[1].tolist(),
            "sheet": sheet,
            "archive_sha256": digest,
        }
        for item in items:
            if item["guide_m"] == station:
                roofs[item["id"]] = {
                    "site": name,
                    **ts.rounded(fit_roof(item, samples)),
                }
        if name == "hakone":
            observations["N1_high_returns"] = returns(
                samples, [-22.15, 15.1, 966.4], [-20.5, 15.9, 967.1]
            )
            observations["N2_cross_gable"] = cross_gable(samples)
        else:
            observations["S2_high_returns"] = returns(
                samples, [13.5, 29.7, 912.0], [14.7, 30.9, 913.1]
            )
    if plot_path is not None:
        plot(plot_path, clouds, roofs, observations["N2_cross_gable"])
    return {
        "landmarks_sha256": PARENT,
        "guide_sha256": ts.GUIDE_SHA256,
        "credit": "Processed Virtual Shizuoka FY2019 LP Ground, Shizuoka Prefecture via AIGID, CC BY 4.0. Guide © OpenStreetMap contributors, ODbL.",
        "frame": "EPSG:6676 east, north in metres. Original LAS Z. Site u forward, v left. Yaw rotates u toward v.",
        "method": "Retain reviewed eave envelopes. Refit planes on class 1 points inset 0.20 m and within 0.20 m vertically of the parent. Exclude N2 cross gable. Compare the same points. Flight strips share control.",
        "limits": "No wall lines, hidden ground, functions or finishes inferred. Extra observations are not building polygons.",
        "sites": sites,
        "roofs": roofs,
        "observations": ts.rounded(observations),
    }


def load():
    """Use the recorded fits and original footprints without private survey inputs."""
    raw = REGISTER.read_bytes()
    _require(hashlib.sha256(raw).hexdigest() == PIN, "Changed neighbour register")
    data = json.loads(raw)
    items = anchors()
    _require(
        data["landmarks_sha256"] == PARENT
        and data["guide_sha256"] == ts.GUIDE_SHA256
        and tuple(data["roofs"]) == IDS,
        "Wrong neighbour register",
    )
    for item in items:
        r = data["roofs"][item["id"]]
        _require(
            r["original"] == item
            and np.allclose(r["outline_uv_m"], outline(item), atol=1e-6, rtol=0)
            and np.allclose(
                roof_z(r, outline(item)), r["corner_elevations_m"], atol=2e-5, rtol=0
            ),
            "Changed roof envelope or anchor",
        )
    return data


def plot(path, clouds, roofs, cross):
    """Private plan and profile review, no survey returns in the route register."""
    from matplotlib.figure import Figure

    ink, muted, blue, red = "#172f43", "#546977", "#346788", "#c64927"
    fig = Figure(figsize=(16, 12), facecolor="#f8f7f2")
    axes = fig.subplots(4, 2, height_ratios=[2.2, 1, 1, 1])
    fig.subplots_adjust(
        left=0.055, right=0.98, top=0.87, bottom=0.095, wspace=0.165, hspace=0.55
    )
    fig.text(
        0.045,
        0.95,
        "Buildings beside the toll gates    /    Roof survey",
        fontsize=22,
        color=ink,
        weight="bold",
    )
    fig.text(
        0.045,
        0.916,
        "Plan in guide metres     •     u forward, v left          /          Sections in local roof metres     •     Original LAS elevation, individual scales",
        fontsize=11,
        color=muted,
    )
    for ax in axes.ravel():
        ax.set_facecolor("#fffefb")
        ax.set_axisbelow(True)
        ax.grid(color="#e2e7e9", lw=0.7)
        ax.spines[:].set_visible(False)
        ax.tick_params(colors=muted, labelsize=9, length=0, pad=6)
        ax.ticklabel_format(useOffset=False)
    for col, (site, group) in enumerate(
        [("hakone", ["N1", "N2"]), ("minami", ["S1", "S2", "S3"])]
    ):
        plan = axes[0, col]
        p = clouds[site]
        ground = p[p[:, 3] == 2]
        plan.scatter(*ground[:, :2].T, s=0.9, color="#b6ccbf", linewidths=0)
        plan.set_title(
            f"{site.upper()}    /    {ts.SITES[site][1]}",
            loc="left",
            pad=10,
            color=ink,
            weight="bold",
            fontsize=14,
        )
        plan.set(xlabel="u   (m)", ylabel="v   (m)", aspect="equal")
        if col == 0:
            plan.set(xlim=(-50, -12), ylim=(5, 23))
        else:
            plan.set(xlim=(-34, 44), ylim=(8, 45))
        for row, key in enumerate(group, 1):
            model = roofs[key]
            ring = np.array(model["outline_uv_m"])
            z0 = model["z0_m"]
            edge = sh.Polygon(ring)
            q = p[(p[:, 3] == 1) & sh.contains_xy(edge, *p[:, :2].T)]
            q = q[abs(q[:, 2] - roof_z(model, q[:, :2])) < 0.20]
            plan.scatter(
                *q[:, :2].T, s=1.7 if col == 0 else 1.0, color=blue, linewidths=0
            )
            plan.plot(*np.vstack([ring, ring[0]]).T, color=red, lw=1.2)
            if model["ridge_uvz_m"]:
                plan.plot(*np.array(model["ridge_uvz_m"])[:, :2].T, color=red, lw=1.5)
            plan.text(
                edge.centroid.x,
                edge.bounds[3] + 0.42,
                key,
                color=ink,
                fontsize=10,
                weight="bold",
                ha="center",
                va="bottom",
            )
            section = axes[row, col]
            x, y = (
                (q[:, :2] - model["center_uv_m"])
                @ ts.rotation(np.radians(model["yaw_deg"])).T
            ).T
            section.scatter(
                x,
                q[:, 2] - y * model["slope_y"],
                s=3,
                color=blue,
                alpha=0.6,
                linewidths=0,
            )
            line = np.array([x.min(), 0, x.max()])
            section.plot(
                line,
                z0 + line * [model["slope_x_lo"], 0, model["slope_x_hi"]],
                color=red,
                lw=1.55,
            )
            a, b = model["size_xy_m"]
            section.set_title(
                f"{key}     /     {a:.2f} × {b:.2f} m     /     Z {z0:.3f} m     /     P95 {model['fit']['p95_abs_m'] * 1000:.0f} mm",
                fontsize=11,
                weight="bold",
                color=ink,
                loc="left",
                pad=8,
            )
            section.set(ylabel="Z   (m)")
            if row == 3:
                section.set_xlabel("Roof x   (m)")
    u, v, z, c, _ = clouds["hakone"].T
    _, v0, z0 = cross["anchor_uvz_m"]
    d = v - v0 - cross["dv_du"] * (u + 46)
    sel = (
        (u > -47.25)
        & (u < -45.6)
        & (v > 12.65)
        & (v < 17.15)
        & (c == 1)
        & (abs(z - 960.9 + 0.4 * abs(v - 14.88)) < 0.14)
    )
    axes[0, 0].scatter(u[sel], v[sel], color="#efaf40", s=4, linewidths=0)
    ax = axes[3, 0]
    ax.scatter(
        d[sel], z[sel] - cross["slope_u"] * (u[sel] + 46), s=5, color=blue, linewidths=0
    )
    line = np.array([d[sel].min(), 0, d[sel].max()])
    ax.plot(
        line,
        z0 + line * [cross["slope_v_lo"], 0, cross["slope_v_hi"]],
        color=red,
        lw=1.55,
    )
    ax.set_title(
        f"N2    /    Secondary gable     /     Z {z0:.3f} m     /     {sel.sum()} samples",
        fontsize=11,
        weight="bold",
        color=ink,
        loc="left",
        pad=8,
    )
    ax.set(xlabel="Offset across secondary ridge   (m)", ylabel="Z   (m)")
    fig.text(
        0.045,
        0.029,
        "Blue   roof samples      Green   ground      Orange   fitted profiles and eaves      Gold   N2 projection",
        fontsize=9.5,
        color=ink,
    )
    fig.text(
        0.98,
        0.029,
        "VIRTUAL SHIZUOKA FY2019 via AIGID  •  CC BY 4.0    /    © OpenStreetMap contributors",
        fontsize=8,
        color=muted,
        ha="right",
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=140)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--plot", type=Path)
    args = parser.parse_args()
    ts.write_register(args.out, generate(args.plot))

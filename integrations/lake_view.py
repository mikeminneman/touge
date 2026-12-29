"""Reproduce a Lake View marshal fit. No mutation of the stage, paint or terrain."""

import json
from pathlib import Path

import numpy as np
import shapely as sh
import trimesh

from integrations import (
    civil_signs,
    landmarks,
    toll_sightlines,
)
from integrations import route_signs as rs
from integrations import toll_checks as checks
from integrations.dash_evidence import ortho_path
from integrations.plant_envelopes import envelopes
from touge import survey
from touge.acr import _require
from touge.project import sha

CONTROL = Path(".work/acr/checks/85a6a4f4208c4d56b7610209066d4731/paths.json")
OUT = Path(".work/reviews/layby")
SHEET = ortho_path(rs.SURVEY, "08MF9162")
FIELD = Path(".work/skyline/sward-toll/field.json")
CLOUD = rs.SURVEY.parent / "minami/cloud.npz"
GUIDE = 10960.0
CENTRES = np.array([[6.78, 10.37], [4.0, 7.0], [8.0, 6.4]])
SIZES = np.array([[5.5, 2.4], [1.1, 1.1], [1.1, 1.1]])
CROP = sh.Polygon([(0.66, 0.6), (0.66, 15.6), (12, 15.6), (19.9, 12.6), (23, 0.6)])
# Conservative polygon around the apparent vegetation, not a kerb survey.
ISLAND = sh.Polygon([(-4.8, 4.9), (-0.1, 4.9), (-0.1, 9.2), (-3.4, 10.6), (-4.8, 8.5)])
PINS = {
    "ortho": "91a2d8491b8110ee318c34fc85321c877070f2db27a4ea68aaddbdf4024290e0",
    "field": "4dad64dbf17cde32c4ac26e3dedbc705744bd47f633f6e09479f232a2a7d2fa5",
    "cloud": "6745d4f50700eaf57a1f1e95879aed77f284cd2091d2a8fe9f8355325f961b48",
    "index": civil_signs.ARCHIVE_PIN,
    "timing": "814a447124b2f4f79b1561540d71b55a9ef72e8292208e26df78c8ac42880bcc",
    "ride": toll_sightlines.RIDE_PIN,
    "report": "8fe4c8d229c2616a09377ff7f438f129d27e74556ddd24cdf90213efd755bea9",
    "stage": "15717756816a39d005d6e565bf742f14b2639dee04fcb3bbf053cfa8dffa268f",
    "collision": "eb76f47b2bc29c2f20256203da35877393d9ae4d19a8ca8a82a39d5d4ac3eb56",
}


def frame(path, origin):
    def at(g):
        return (
            np.array([np.interp(g, path[:, 7], path[:, i]) for i in (1, 2, 3)]) + origin
        )

    tangent = (at(GUIDE + 2) - at(GUIDE - 2))[:2]
    tangent /= np.linalg.norm(tangent)
    base = at(GUIDE)
    _require(
        np.allclose(base, [44957.650560, -88930.098972, 995.059452], atol=1e-5, rtol=0)
        and np.allclose(tangent, [0.99950933, 0.03132265], atol=1e-7, rtol=0),
        "Wrong Lake View anchor or direction",
    )
    return base, np.stack([tangent, tangent[::-1] * [-1, 1]])


def axes(degrees):
    t = np.radians(degrees)
    return np.array([[np.cos(t), np.sin(t)], [-np.sin(t), np.cos(t)]])


def footprints():
    return [
        sh.Polygon(
            sh.get_coordinates(sh.box(-x / 2, -y / 2, x / 2, y / 2)) @ axes(angle) + c
        )
        for (x, y), angle, c in zip(SIZES, [69, 0, 0], CENTRES, strict=True)
    ]


def sample(tri, xy):
    faces = checks.project(tri)
    i, j = sh.STRtree(faces).query(sh.points(xy), predicate="intersects")
    _require(len(np.unique(i)) == len(xy), "Ground coverage gap")
    z = checks.surface_at(tri[j], xy[i])
    levels = np.empty(len(xy))
    levels[i] = z
    _require(
        np.isfinite(z).all() and np.max(abs(z - levels[i])) < 0.0001,
        "Ambiguous support height",
    )
    return levels


def fit(ground, physical, returns, sites):
    records = []
    for dims, angle, c, poly in zip(SIZES, [69, 0, 0], CENTRES, sites, strict=True):
        rot = axes(angle)
        dx, dy = dims / 2
        x, y = np.mgrid[-dx:dx:11j, -dy:dy:9j].reshape(2, -1)
        grid = np.column_stack([x, y, np.ones_like(y)])
        xy = grid[:, :2] @ rot + c
        z = sample(ground, xy)
        plane = np.linalg.lstsq(grid, z, rcond=None)[0]
        error = float(abs(z - grid @ plane).max())
        gap = float(abs(sample(physical, xy) - z).max())
        lp = returns[sh.contains_xy(poly, *returns[:, :2].T)]
        _require(len(lp) >= 20, "Sparse LP check")
        deviation = lp[:, 2] - plane[2] - (lp[:, :2] - c) @ rot.T @ plane[:2]
        p95 = float(np.quantile(abs(deviation), 0.95))
        _require(
            error < 0.01
            and np.linalg.norm(plane[:2]) < 0.085
            and gap < 0.025
            and p95 < 0.04,
            "Uneven or displaced parking support",
        )
        records.append(
            {
                "centre_uv_m": c.tolist(),
                "angle_deg": angle,
                "dimensions_m": dims.tolist(),
                "axes_rise_and_elevation": plane.tolist(),
                "surface_m": float(z[len(z) // 2]),
                "peak_plane_error_m": error,
                "max_collision_gap_m": gap,
                "ground_points": len(lp),
                "lp_fit_p95_m": p95,
            }
        )
    return records


def smooth(polys, take):
    """Shorten a jagged mask edge only by flipping complete adjacent faces."""
    tree = sh.STRtree(polys)
    i, j = tree.query(polys, predicate="touches")
    side = sh.length(sh.intersection(polys[i], polys[j])) > 1e-5
    i, j = i[side], j[side]
    for _ in range(12):
        bad = take[i] != take[j]
        disagree = sh.length(sh.intersection(polys[i[bad]], polys[j[bad]]))
        delta = 2 * np.bincount(
            i[bad], weights=disagree, minlength=len(polys)
        ) - sh.length(polys)
        if delta.max() < 0.01:
            break
        take[delta.argmax()] ^= True
    return take


def paving(ground, sites, deck):
    faces = checks.project(ground)
    close = sh.intersects(faces, CROP.buffer(4))
    take = sh.contains(CROP, sh.centroid(faces))
    take[close] = smooth(faces[close], take[close])
    apron = sh.union_all(faces[take])
    _require(
        apron.geom_type == "Polygon"
        and apron.is_valid
        and not apron.interiors
        and 230 < apron.area < 245
        and abs(apron.area - sh.area(faces[take]).sum()) < 1e-8
        and ISLAND.distance(apron) > 0.2
        and apron.covers(sh.union_all(sites).buffer(1.5)),
        "Discontinuous or displaced apron",
    )
    for surface in deck:
        _require(
            sh.area(sh.intersection(checks.project(surface), apron)).sum() < 1e-6,
            "Apron overlaps road or paint",
        )
    return np.flatnonzero(take), apron


def setbacks(sites, meshes, min_gap=2.4):
    bodies = sh.distance(sites, np.array(sites)[:, None])
    _require(
        np.min(bodies[np.triu_indices(len(sites), k=1)]) > 0.6,
        "Insufficient staff separation",
    )
    gaps = {}
    for name, tri in meshes.items():
        if len(tri):
            gap = [
                float(sh.distance(area, checks.project(tri)).min()) for area in sites
            ]
            _require(min(gap) > min_gap, "Obstacle in marshal area")
            gaps[name] = gap
    _require(
        {"road", "paint", "touge_delineator"} <= gaps.keys(), "Missing B43 feature"
    )
    return gaps


def driver_checks(path, base, origin, basis, sites):
    # A conservative plan test covers every eye height and every object height.
    distance = np.arange(-35.0, 35.1, 0.5) + GUIDE

    def centres(g):
        return (
            np.stack([np.interp(g, path[:, 7], path[:, j]) for j in (1, 2)], axis=-1)
            + origin[:2]
            - base[:2]
        ) @ basis.T

    start = centres(distance)
    lateral = np.gradient(start, axis=0)[:, ::-1] * [-1, 1]
    lateral /= np.linalg.norm(lateral, axis=1)[:, None]
    rays = np.vstack(
        [
            np.stack([start + off * lateral, centres(distance + sign * look)], axis=1)
            for sign in (-1, 1)
            for off in toll_sightlines.OFFSETS
            for look in toll_sightlines.LOOK
        ]
    )
    gap = sh.distance(sh.linestrings(rays), sh.union_all(sites)).min()
    _require(gap > 0.5, "Blocked road sightline")
    return {"segments": len(rays), "nearest_plan_m": float(gap)}


def draw(out, image, sites, apron, decks, marker, summary):
    import matplotlib.pyplot as plt
    from matplotlib.collections import PolyCollection
    from matplotlib.patches import Polygon

    sea, ink, rust = "#00695f", "#172c40", "#b14119"
    fig = plt.figure(figsize=(14, 8.6), facecolor="#f7f6f2")
    fig.text(
        0.046, 0.934, "LAKE VIEW    /    SOUTHBOUND", size=11, weight="bold", color=sea
    )
    fig.text(
        0.045, 0.875, "Parking and marshal positions", size=25, weight="bold", color=ink
    )
    fig.text(
        0.954,
        0.933,
        "SKYLINE    •    4.CE.013    /    B43",
        ha="right",
        size=10,
        weight="bold",
        color=ink,
    )
    fig.text(
        0.954,
        0.88,
        "Guide 10,960 m    /    timed 10.705 km",
        ha="right",
        size=13,
        color=ink,
    )
    left = fig.add_axes([0.047, 0.325, 0.44, 0.48])
    right = fig.add_axes([0.54, 0.325, 0.42, 0.48])
    left.imshow(image, extent=[-17, 31, -6, 28])
    left.set_title(
        "01    Parking bays in the 2019 survey",
        loc="left",
        size=14,
        weight="bold",
        color=ink,
        pad=12,
    )
    for poly in sites:
        left.plot(*poly.exterior.xy, color="#003d41", lw=3)
        left.plot(*poly.exterior.xy, color="#ffea73", lw=1.4)
    for label, point, pos in [
        ("Planted island", (-2.3, 7.5), (-14, 12)),
        ("Parking row", (9.7, 22), (-4, 25)),
        ("Proposed car", (7.8, 11), (13, 15)),
    ]:
        left.annotate(
            label,
            xy=point,
            xytext=pos,
            color="white",
            size=9,
            weight="bold",
            bbox={"fc": ink, "pad": 4, "ec": "none"},
            arrowprops={"arrowstyle": "-", "color": ink, "lw": 1.6},
        )
    left.annotate(
        "To Minami",
        (11, -2),
        (-10, -2.4),
        arrowprops={"arrowstyle": "->", "color": ink, "lw": 2},
        weight="bold",
        color=ink,
    )
    right.set_title(
        "02    Ground and clearance envelopes",
        loc="left",
        size=14,
        weight="bold",
        color=ink,
        pad=12,
    )
    right.set_facecolor("#e1eadc")
    right.fill(*apron.exterior.xy, facecolor="#ced9dc", edgecolor="#627b88", lw=1.2)
    for tri, color in zip(decks, ["#596574", "#ffffff"], strict=True):
        right.add_collection(
            PolyCollection(
                tri[:, :, :2],
                facecolors=color,
                edgecolors="face",
                linewidth=0.35,
                antialiaseds=False,
            )
        )
    right.plot(*marker.centroid.xy, "o", color=rust, ms=6)
    for ix, poly in enumerate(sites):
        right.add_patch(Polygon(sh.get_coordinates(poly), fc=sea, ec="white", lw=1.35))
        right.text(
            *poly.centroid.coords[0],
            "CAR" if not ix else str(ix),
            va="center",
            ha="center",
            rotation=69 if not ix else 0,
            fontsize=10 if not ix else 8,
            weight="bold",
            color="white",
        )
    for label, point, pos in [
        ("Post", (11, 3.35), (13, 5.3)),
        ("Staff", (4, 7), (-2, 8.8)),
        ("Bay at 69°", (7.7, 12.4), (10.5, 13.9)),
    ]:
        right.annotate(
            label,
            xy=point,
            xytext=pos,
            weight="bold",
            size=10,
            color=ink,
            arrowprops={"arrowstyle": "-", "color": ink},
        )
    right.text(11.5, 9, "Apron option", weight="bold", size=10, color=ink)
    right.text(2, 1.35, "B43    →", weight="bold", size=11, color="white")
    right.set_xlim(-4, 24)
    right.set_ylim(-2.5, 17.5)
    for ax in (left, right):
        ax.set_aspect("equal")
        ax.set_xlabel("Forward along tangent  (m)", color=ink)
        ax.set_ylabel("Driver’s left  (m)", color=ink)
        ax.tick_params(colors=ink, labelsize=9)
        for sp in ax.spines.values():
            sp.set_visible(False)
    for x, label, big, note in summary:
        fig.text(x, 0.196, label, color=sea, weight="bold", size=10)
        fig.text(x, 0.15, big, color=ink, weight="bold", size=17)
        fig.text(x, 0.119, note, color=ink, size=10)
    fig.text(
        0.046,
        0.071,
        "Plan envelopes only. Grass collision remains in the parking area. The optional finish follows existing terrain faces and excludes the island.",
        color=ink,
        size=10,
    )
    fig.text(
        0.046,
        0.043,
        "Sources    Virtual Shizuoka FY2019 LP Ortho 08MF9162  •  © OpenStreetMap contributors  •  Touge B43 local alignment  •  Positions inferred for a rally closure",
        color=ink,
        size=9,
    )
    fig.savefig(out / "plan.png", dpi=145)
    plt.close(fig)


def metrics(gaps, distance, area, events):
    return [
        (
            0.046,
            "CAR TO PAINT",
            f"{gaps[0]:.2f} m",
            "Padded vehicle bounds" if events else "5.5 × 2.4 m envelope",
        ),
        (
            0.28,
            "STAFF TO PAINT",
            f"{min(gaps[1:]):.2f} m",
            "Closest padded footprint" if events else "Two 1.1 × 1.1 m envelopes",
        ),
        (0.512, "REPLAY SIGHTLINES", f"{distance:.2f} m", "Nearest in plan"),
        (0.757, "APRON OPTION", f"{area:.1f} m²", "Surface only, review pending"),
    ]


def event_sites(survey, local):
    """Match the exact plan origins to the padded, rotated asset bounds."""
    rows = [p for p in survey["placements"] if p["window"] == "layby"]
    _require(
        len(rows) == 3
        and rows[0]["reference"] == "security_car"
        and all(p["person"] for p in rows[1:]),
        "Incomplete crew",
    )
    sites = []
    for p, c in zip(rows, CENTRES, strict=True):
        s = sh.Polygon(local(np.array(p["footprint"])))
        x, y = p["size_m"][:2]
        _require(
            p["ok"] is True
            and np.linalg.norm(local(np.array(p["pivot_m"])) - c) < 0.001
            and s.is_valid
            and s.contains(sh.Point(*c))
            and abs(s.area - x * y) < 1e-6,
            "Displaced event reference",
        )
        sites.append(s)
    return sites, [p["timed_m"] for p in rows]


def review(events=None):
    job = json.loads(CONTROL.read_bytes())
    ir = Path(job["prepared"])
    files = {
        "index": rs.ARCHIVE / "index.json",
        "ride": rs.SITE / "ride/index.json",
        "timing": rs.SITE / "timing.json",
        "stage": ir / "stage.json",
        "report": Path(job["report"]),
        "field": FIELD,
        "cloud": CLOUD,
        "ortho": SHEET,
        "collision": ir / "collision.glb",
    }
    for key, digest in PINS.items():
        _require(sha(files[key]) == digest, f"Changed Lake View input {key}")
    scene, ride, timing, stage, report, field = (
        json.loads(files[k].read_bytes())
        for k in ("index", "ride", "timing", "stage", "report", "field")
    )
    _require(
        scene["frame"] == ride["frame"] == timing["frame"] == rs.FRAME
        and scene["origin"] == ride["origin"]
        and scene["archive"] == timing["archive"] == 43
        and timing["stage_sha256"] == PINS["stage"],
        "Mixed Lake View frame",
    )
    path = np.array(ride["path"])
    origin = np.array(scene["origin"])
    base, basis = frame(path, origin)
    sites = footprints()
    group = sh.union_all(sites)

    def local(xy):
        return (xy + origin[:2] - base[:2]) @ basis.T

    def south(uv):
        return (uv @ basis + (base - origin)[:2]) * [1, -1]

    def window(v, f):
        ids = np.flatnonzero(
            (np.linalg.norm(v[:, :2] - base[:2], axis=1) < 65)[f].any(1)
        )
        t = v[f[ids]].copy()
        t[:, :, :2] = (t[:, :, :2] - base[:2]) @ basis.T
        return ids, t

    indices, ground = window(*rs.read_mesh(rs.ARCHIVE, scene, "ground"))
    objects = {
        m["name"]: window(*rs.read_mesh(rs.ARCHIVE, scene, m["name"]))[1]
        for m in scene["meshes"]
        if m["name"] not in ("ground", "touge_vista", "touge_lake")
    }
    deck = [objects["road"], objects["paint"]]
    proposed = setbacks(sites, objects)
    event = None
    if events:
        survey_data = json.loads(events.read_bytes())
        _require(
            survey_data["source"] == sha(Path("routes/skyline.events.json")),
            "Stale event survey",
        )
        sites, times = event_sites(survey_data, local)
        event = {
            "times_m": times,
            "sha256": sha(events),
            "source": survey_data["source"],
            "padded_bounds_uv_m": [sh.get_coordinates(s).tolist() for s in sites],
        }
        group = sh.union_all(sites)
    # Keep the original survey boxes and the final reference checks independent.
    # The 0.8 m road reservation is also applied to the painted edge here.
    setbacks_m = setbacks(sites, objects, min_gap=0.8) if events else proposed
    rows, apron = paving(ground, sites, deck)
    physical = trimesh.load_scene(files["collision"], process=False)
    terrain = physical.geometry["collision_1"]
    _require(
        stage["collision"]["meshes"][1]["gltf_material"] == "GRS+"
        and len(terrain.faces) == stage["collision"]["meshes"][1]["triangles"],
        "Wrong contact layer",
    )
    v = terrain.vertices[:, [0, 2, 1]] * [1, -1, 1] + [origin[0], origin[1], 0]
    _, grass = window(v, terrain.faces)
    with np.load(CLOUD) as cloud:
        p = cloud["p"]
        keep = (
            (np.abs(p[:, 0] - base[0]) < 25)
            & (np.abs(p[:, 1] - base[1]) < 25)
            & (cloud["cls"] == 2)
        )
        lp = p[keep].astype(float)
        lp[:, :2] = (lp[:, :2] - base[:2]) @ basis.T
    placements = fit(ground, grass, lp, footprints())
    for c, item in zip(CENTRES, placements, strict=True):
        x, z = south(c)
        item["IR_east_height_south_m"] = [x, item["surface_m"], z]
        item["ENZ_m"] = [*(c @ basis + base[:2]), item["surface_m"]]
    wheels = (
        np.array([[x, y] for x in (-1.4, 1.4) for y in (-0.8, 0.8)]) @ axes(69)
        + CENTRES[0]
    )

    def nearest(seq):
        points = np.array([inst["transform"]["position"] for inst in seq])
        return float(
            sh.distance(group, sh.points(local(points[:, [0, 2]] * [1, -1]))).min()
        )

    def edge(layer):
        a = envelopes(scene, layer)
        return float((sh.distance(group, sh.points(local(a[:, :2]))) - a[:, 3]).min())

    obstacles = {
        "instance_origins": nearest(stage["objects"]["instances"]),
        "low_roots": nearest(field["instances"]),
        "tree_radii": edge("trees"),
        "cover_radii": edge("cover"),
    }
    _require(min(obstacles.values()) > 10, "Scenery at event position")
    sight = landmarks.check_cameras(
        [{"eaves_xz": south(sh.get_coordinates(s))} for s in sites],
        np.array(stage["centreline"]),
        report,
    )
    time = np.array(timing["samples"])
    result = {
        "frame": rs.FRAME,
        "inputs": PINS,
        "CRS": "EPSG:6676 east, north, raw LAS Z (metres)",
        "guide_m": GUIDE,
        "timed_m": float(np.interp(GUIDE, *time.T)),
        "base_ENZ_m": base.tolist(),
        "basis_uv_to_EN": basis.tolist(),
        "proposed_car_and_people": placements,
        "proxy_wheel_Z_m": sample(ground, wheels).tolist(),
        "proxy_wheel_max_collision_delta_m": float(
            abs(sample(ground, wheels) - sample(grass, wheels)).max()
        ),
        "survey_box_offsets_m": proposed,
        "event": event,
        "display_offsets_m": setbacks_m,
        "obstacles_m": obstacles,
        "driver": driver_checks(path, base, origin, basis, sites),
        "replay_count": len(report["cell"]["replay_cameras"]["cameras"]),
        "nearest_replay_m": sight,
    }
    image = survey.orthophoto(
        [SHEET],
        np.stack(
            np.meshgrid(np.arange(-16.95, 31, 0.1), np.arange(27.95, -6, -0.1)), axis=-1
        )
        @ basis
        + base[:2],
    )
    _require(np.all(image.max(axis=-1) > 0), "Incomplete map sheet")
    option = {
        "status": "Review only. No collision, overrides, heights or paint changed.",
        "mesh": "ground",
        "sha256": next(m["sha256"] for m in scene["meshes"] if m["name"] == "ground"),
        "frame": rs.FRAME,
        "selection": "Whole B43 preview faces, zero based. Rebind by corners before any native use.",
        "ids": indices[rows].tolist(),
        "area_m2": apron.area,
        "boundary_uv_m": sh.get_coordinates(apron).tolist(),
        "clearance_m": sh.distance(sites, apron.boundary).tolist(),
    }
    folder = OUT / "event" if events else OUT
    folder.mkdir(exist_ok=True, parents=True)
    for name, record in [("placement", result), ("apron", option)]:
        (folder / (name + ".json")).write_text(
            json.dumps(record, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
    draw(
        folder,
        image,
        sites,
        apron,
        deck,
        sh.union_all(checks.project(objects["touge_delineator"])).intersection(
            apron.buffer(1)
        ),
        metrics(setbacks_m["paint"], sight, apron.area, events),
    )
    print(folder, "ground faces", len(rows), "plan area", round(apron.area, 3), "m²")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--events",
        type=Path,
        help="Check the reviewed rally-controls survey.json as well",
    )
    review(parser.parse_args().events)

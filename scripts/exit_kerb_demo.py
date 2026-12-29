"""Local, flat-colour depth probes. These diagrams are generated from geometry alone."""

import itertools
import math
from html import escape

import numpy as np
import shapely as sh

from scripts import exit_kerb_geometry as geom
from touge.acr import _require as need

WIDTH, HEIGHT = 960, 540
CAMERAS = (745, 752, 754, 756)
PALETTE = (
    "#ddebef",
    "#40515d",
    "#fff8e6",
    "#718e62",
    "#68747a",
    "#465e69",
    "#9aaab3",
    "#d6dada",
)


def camera(ride, m):
    """Match pass.js and stage-model.mjs at the centred southbound toll lane."""
    path = np.array(ride["path"], float)
    need(
        np.all(np.diff(path[:, 0]) > 0)
        and np.all(np.diff(path[:, 7]) > 0)
        and any(a <= m <= b for a, b in ride["single_lane"]),
        "Expected centred lane camera",
    )
    stripe = np.interp(m, path[:, 7], path[:, 0])

    def point(d):
        return np.array([np.interp(d, path[:, 0], path[:, k]) for k in (1, 2, 3)])

    eye = point(stripe) + [0, 0, 1.4]
    x, y, z = point(stripe + 5) - point(stripe - 2)
    angle = math.atan2(y, x)
    pitch = math.atan2(z, math.hypot(x, y)) - math.radians(6)
    c, s = math.cos(angle), math.sin(angle)
    t, u = math.sin(pitch), math.cos(pitch)
    return eye, np.array([[s, -c, 0], [-t * c, -t * s, u], [u * c, u * s, t]])


def raster(tri, pose):
    """Double-sided pixel centres with reciprocal depth and bounded batches."""
    eye, axes = pose
    view = (tri - eye) @ axes.T
    focal = WIDTH * 0.5 / math.tan(math.radians(40.5))
    faces = np.full(WIDTH * HEIGHT, -1, np.int32)
    depth = np.zeros_like(faces, float)
    # The diagnostic deliberately excludes triangles crossing the 12 cm near plane.
    forward = np.flatnonzero(np.all(view[:, :, 2] > 0.12, axis=1))
    pts = view[forward]
    p = pts[:, :, :2] / pts[:, :, 2:3] * [focal, -focal] + [
        (WIDTH - 1) / 2,
        (HEIGHT - 1) / 2,
    ]
    lo = np.ceil(p.min(1)).astype(int).clip(0, [WIDTH, HEIGHT])
    hi = np.floor(p.max(1)).astype(int).clip(-1, [WIDTH - 1, HEIGHT - 1])
    size = np.maximum(hi - lo + 1, 0)
    count = size[:, 0] * size[:, 1]
    ids = np.flatnonzero(count)
    budget = count[ids].cumsum() // 200000
    for batch in np.split(ids, np.where(np.diff(budget))[0] + 1):
        if not len(batch):
            continue
        n = count[batch]
        ix = np.repeat(batch, n)
        seq = np.arange(len(ix)) - np.repeat(n.cumsum() - n, n)
        x = lo[ix, 0] + seq % size[ix, 0]
        y = lo[ix, 1] + seq // size[ix, 0]
        a, b, c = p[ix].transpose(1, 0, 2)
        bx, by = (b - a).T
        cx, cy = (c - a).T
        dx = x - a[:, 0]
        dy = y - a[:, 1]
        det = bx * cy - by * cx
        with np.errstate(invalid="ignore", divide="ignore"):
            u = (dx * cy - dy * cx) / det
            v = (dy * bx - dx * by) / det
        keep = (u >= 0) & (v >= 0) & (u + v <= 1)
        addr = WIDTH * y[keep] + x[keep]
        k = ix[keep]
        inv = (
            (1 - u[keep] - v[keep]) / pts[k, 0, 2]
            + u[keep] / pts[k, 1, 2]
            + v[keep] / pts[k, 2, 2]
        )
        np.maximum.at(depth, addr, inv)
        hit = depth[addr] == inv
        faces[addr[hit]] = forward[k[hit]]
    return faces.reshape(HEIGHT, WIDTH), depth.reshape(HEIGHT, WIDTH)


def classify(scene, labels, pose, cover):
    face, depth = raster(scene, pose)
    image = np.where(face < 0, 0, labels[face])
    i, j = np.nonzero(image == 3)
    focal = WIDTH * 0.5 / math.tan(math.radians(40.5))
    rays = np.c_[
        (j - (WIDTH - 1) / 2) / focal, ((HEIGHT - 1) / 2 - i) / focal, np.ones(len(i))
    ]
    world = pose[0] + (rays @ pose[1]) / depth[i, j, None]
    mask = np.zeros_like(image, bool)
    mask[i, j] = sh.contains_xy(cover, world[:, 0], -world[:, 1])
    return image, mask


def neighborhood(index, reader, foot):
    roles = {
        "road": 1,
        "paint": 2,
        "touge_flank": 2,
        "touge_approach_paint": 2,
        "ground": 3,
        "touge_apron": 4,
        "touge_gutter": 4,
        "touge_plaza_kerb": 6,
    }
    a, b = foot.centroid.coords[0]
    pieces = []
    classes = []
    for row in index["meshes"]:
        name = row["name"]
        if name in ("touge_grove", "touge_vista", "touge_lake"):
            continue
        v, f = reader(name)
        inside = (abs(v[:, 0] - a) < 67) & (abs(v[:, 1] + b) < 67)
        t = v[f[inside[f].any(1)], :3]
        if not len(t):
            continue
        pieces.append(t)
        classes.append(np.full(len(t), roles.get(name, 5), dtype="u1"))
    return np.vstack(pieces), np.concatenate(classes)


def furniture(scene, labels, foot, z0, panels, prior, trees):
    tri = (scene + [0, 0, z0])[:, :, [0, 2, 1]] * [1, 1, -1]
    lo = np.min(np.vstack([p.pts for p in panels]), 0)
    hi = np.max(np.vstack([p.pts for p in panels]), 0)
    near = (tri.max(1)[:, ::2] >= lo[::2] - 4).all(1) & (
        tri.min(1)[:, ::2] <= hi[::2] + 4
    ).all(1)
    before = np.isin(geom.corners(scene), geom.corners(prior))
    need(before.sum() == 20, "Prior island changed")
    items = tri[near & ~before & (labels >= 5)]
    distance = sh.distance(foot, sh.convex_hull(sh.multipoints(items[:, :, ::2])))
    above = items[:, :, 1].min(1) - hi[1]
    nearest = sh.distance(foot, sh.points(np.asarray(trees)[:, :2] * [1, -1])).min()
    gap = distance[above < 0.35].min()
    headroom = above[distance < 0.00001].min()
    need(
        nearest > 1 and gap > 0.35 and headroom > 5.5,
        "Nearby object requires inspection",
    )
    return {
        "other_decor_m": gap,
        "nearest_tree_m": nearest,
        "conservative_canopy_m": headroom,
    }


def lane_positions(ride, grid, station):
    """Check each camera against the linked centre knot in the collision mesh."""
    poses = {}
    for m in CAMERAS:
        eye, axes = camera(ride, m)
        target = np.array(
            [
                np.interp(m, station, values)
                for values in grid[:, grid.shape[1] // 2, :].T
            ]
        )
        point = eye[[0, 2, 1]] * [1, 1, -1] + [0, ride["origin"][2] - 1.4, 0]
        need(np.max(abs(target - point)) < 0.002, "Ride camera outside original lane")
        poses[m] = (eye, axes)
    return poses


def views(poses, index, reader, old, prior, patch, panels, foot, cover):
    z0 = index["origin"][2]
    v, labels = neighborhood(index, reader, foot)
    removed = geom.exact_ids(v, old)
    need((labels[removed] == 6).all(), "Island triangles lost their material")
    labels[removed] = 7
    keep = labels != 7
    clearance = furniture(
        v[keep], labels[keep], foot, z0, panels, prior, index["trees"]
    )
    new, f = patch
    trial = np.vstack((v[keep], new[f, :3]))
    colors = np.r_[labels[keep], np.full(len(f), 7, dtype="u1")]
    frames = {}
    for m in CAMERAS:
        pose = poses[m]
        a, was = classify(v, labels, pose, cover)
        b, now = classify(trial, colors, pose, cover)
        changed = a != b
        need(
            was.any()
            and not now.any()
            and np.all(b[was] == 7)
            and (a[changed] == 3).all()
            and (b[changed] == 7).all(),
            "Unexpected loss of lane, paint or support",
        )
        frames[m] = (a, b, was, now)
    return frames, clearance


def diagram(image, mask, label):
    """Compact SVG horizontal runs. Only derived class IDs enter the diagram."""
    height, width = image.shape
    paths = [[] for _ in PALETTE]
    for y, row in enumerate(image):
        stops = np.r_[0, np.flatnonzero(np.diff(row)) + 1, width]
        for a, b in itertools.pairwise(stops):
            if row[a]:
                paths[row[a]].append(f"M{a} {y}h{b - a}v1h{a - b}z")
    layers = "".join(
        f'<path fill="{color}" d="{"".join(runs)}"/>'
        for color, runs in zip(PALETTE, paths, strict=True)
        if runs
    )
    y, x = np.stack(np.nonzero(mask), axis=0).mean(1)
    pin = f"M{x + 70:.1f} {y - 87:.1f}l-70 74 2 -15m-2 15 15 -4"
    return f"""<svg viewBox="0 0 {width} {height}" role="img" aria-label="{escape(label)}">
      <rect width="100%" height="100%" fill="{PALETTE[0]}"/>
      <g shape-rendering="crispEdges">{layers}</g>
      <g class="pin" fill="none" stroke-linecap="round" stroke-linejoin="round">
        <path d="{pin}" stroke="#fff" stroke-width="9"/>
        <path d="{pin}" stroke="#aa4113" stroke-width="5"/>
      </g></svg>"""


def evidence_diagram(parts, data, cover, grid, chain):
    """Projected island footprint. No photographic or package textures."""

    def px(xz):
        guide, left, _ = geom.station_offsets(xz, grid, chain).T
        return np.c_[38 + 132 * (guide - 756), 275 - 145 * left]

    def path(geometry):
        pts = px(sh.get_coordinates(geometry))
        return "M" + " ".join(f"{x:.2f},{y:.2f}" for x, y in pts) + "z"

    content = [
        '<svg viewBox="0 0 620 320" role="img" aria-label="Plan showing the two concrete segments, orange overlap and survey points">'
    ]
    content.append(
        '<rect width="620" height="320" fill="#f8faf9"/><path d="M0 275h620v45H0z" fill="#40515d"/>'
    )
    for m in range(756, 761):
        x = 38 + 132 * (m - 756)
        content.append(
            f'<text x="{x}" y="27" fill="#374957" font-size="18" text-anchor="middle">{m} m</text>'
        )
    for j in (64, 66):
        content.append(
            f'<path d="{path(geom.hull(parts[j]))}" fill="#d8e0df" stroke="#40515d" stroke-width="1.5"/>'
        )
    for item in sh.get_parts(cover):
        if item.area > 1e-5:
            content.append(f'<path d="{path(item)}" fill="#efad73" stroke="#a84d20"/>')
    for group, color, r in [(1, "#886895", 1.8), (2, "#006961", 4.0)]:
        for x, y in px(data[data[:, 3] == group, :2]):
            content.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{color}"/>'
            )
    content.append(
        '<text x="22" y="304" fill="white" font-size="17">Through lane  →</text></svg>'
    )
    return "".join(content)


STYLE = """
*{box-sizing:border-box}body{margin:0;font:16px/1.5 system-ui,sans-serif;background:#f4f5f1;color:#192e36}main{max-width:1260px;margin:auto;padding:clamp(14px,3vw,40px)}
header{display:flex;gap:16px;justify-content:space-between;align-items:start;flex-wrap:wrap}
h1,h2,h3,p,figure{margin:0}h1{font-size:clamp(27px,4.4vw,46px);letter-spacing:-.04em;line-height:1.18;margin:6px 0 12px}
h2{font-size:21px;line-height:1.3;letter-spacing:-.02em}h3{font-size:16px}
.eyebrow,.caps{font-size:12px;letter-spacing:.1em;text-transform:uppercase;font-weight:750;color:#08645b}
.badge{padding:7px 13px;border:1px solid #bfcfcc;border-radius:50px;background:#fff;font-size:13px;font-weight:700}
small,footer,.quiet{color:#455d65;font-size:14px}.intro{max-width:80ch}
.panel,.metric,.info{border:1px solid #d7dfda;border-radius:14px;background:white}
.comparison{margin:28px 0 0}.frames{margin-top:14px}fieldset{border:0;padding:0;margin:0;min-width:0}
legend{font-weight:700;margin-bottom:10px}
.choice{position:absolute;opacity:0;width:1px;height:1px}
label,a{cursor:pointer}
.choice+label{display:inline-block;background:white;border:1px solid #bdcfc9;font-size:14px;font-weight:650;padding:9px clamp(9px,2.1vw,20px);border-radius:8px;margin-right:3px}
.choice:focus-visible+label{outline:3px solid #b95126;outline-offset:2px}
.choice:checked+label{color:white;background:#135d55;border-color:#135d55}
#pins{accent-color:#135d55;margin-inline:15px 7px}
#pins:not(:checked)~.frames .pin{display:none}
.pair{display:none;grid-template-columns:1fr 1fr;gap:14px}
.panel{overflow:hidden}.panel header{padding:13px 17px;gap:4px 12px;align-items:center}
svg{width:100%;height:auto;display:block}.panel span{font-size:14px;font-weight:650;color:#994314}
.panel .success{color:#00675c}.under{grid-column:1/-1;display:flex;align-items:center;gap:10px;justify-content:space-between;flex-wrap:wrap}
a{color:#075f58;text-underline-offset:3px;font-weight:650}.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:24px 0 16px}
.metric{padding:17px 18px;display:flex;flex-direction:column;gap:4px}
strong{font-weight:720}.number{font-size:clamp(22px,3vw,29px);font-weight:740;letter-spacing:-.03em}
.details{display:grid;grid-template-columns:1.05fr 1fr;gap:14px}.info{padding:clamp(14px,2vw,24px)}
.info p,.info svg{margin-top:12px}.info table{width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums;margin-top:15px}
th,td{text-align:right;padding:8px 0;border-bottom:1px solid #e5e9e8}th:first-child,td:first-child{text-align:left}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin:0 4px 0 5px}.dot:first-child{margin-left:0}
.notice{padding:17px 19px;background:#fff4e4;border-left:4px solid #ae541f;border-radius:6px;margin:18px 0;font-size:15px}
footer{padding-top:12px}footer p{margin:6px 0}
@media(max-width:760px){.metrics{grid-template-columns:1fr 1fr}.pair,.details{grid-template-columns:1fr}.pin-label{font-size:14px}.panel header{padding:9px 12px}}
@media(max-width:530px){#pins{display:block;margin:13px 0 -19px}.pin-label{padding-left:22px}.choice+label{margin:0 2px 3px 0;padding:8px 7px;font-size:13px}.metric{padding:12px}.number{font-size:21px}}
"""


def page(proof, assets, plan):
    version = int(proof["archive"])
    style = STYLE + "".join(
        f"#m{m}:checked~.frames .frame{m}{{display:grid}}" for m in CAMERAS
    )
    controls = []
    frames = []
    for m in CAMERAS:
        a, b, mask, residual = assets[m]
        checked = " checked" if m == 754 else ""
        controls.append(
            f'<input class="choice" type="radio" name="station" id="m{m}"{checked}><label for="m{m}">{m} m</label>'
        )
        href = f"../../../../pass.html?project=skyline&amp;map=0&amp;layer=reference&amp;vs={version}&amp;m={m}&amp;view=lane&amp;pitch=-6&amp;yaw=0"
        frames.append(f"""<section class="pair frame{m}">
            <figure class="panel"><header><h3>B{version} · Current island</h3><span>{int(mask.sum()):,} exposed pixels</span></header>
            {diagram(a, mask, f"Original gate at {m} m with ground cutting through the island")}</figure>
            <figure class="panel"><header><h3>Proposed cap</h3><span class="success">{int(residual.sum()):,} exposed pixels</span></header>
            {diagram(b, mask, f"Proposed gate at {m} m with the overlap cleared")}</figure>
            <div class="under"><small>Guide {m} m · Eye 1.4 m · Pitch −6° · 81° horizontal field · 960 × 540</small>
            <a href="{href}">Open B{version} lane view ↗</a></div></section>""")
    fit = proof["fit"]
    cost = proof["estimated_cost"]
    mat = proof["material"]
    lo = min(x["trial_mm"][0] for x in proof["sections"]["display"])
    hi = max(x["active_mm"] for x in proof["sections"]["collision"])
    prior = max(x["control_mm"][1] for x in proof["sections"]["collision"])
    rows = "".join(
        f"<tr><td>{int(k)}</td><td>{int(x['samples'])}</td><td>{x['median_control_mm']:.1f}</td><td>{x['median_trial_mm']:.1f}</td></tr>"
        for k, x in fit["flights"].items()
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer"><title>Hakone north toll · Exit island review</title><style>{style}</style></head><body><main>
<header><div><div class="eyebrow">Touge &nbsp; / &nbsp; Skyline &nbsp; / &nbsp; Northern toll</div><h1>Left island on the exit</h1></div>
<span class="badge">Display study · Unpackaged</span></header>
<p class="intro">Terrain breaks through the concrete at the end of the island. A shallow, shaped cap keeps the same footprint. The through lane, measured ground, paint and collision surface stay fixed.</p>
<fieldset class="comparison"><legend>Choose a driver position</legend>
{"".join(controls)}<input id="pins" type="checkbox" checked><label class="pin-label" for="pins">Show location</label>
<div class="frames">{"".join(frames)}</div></fieldset>
<div class="metrics">
<div class="metric"><small>Exposed footprint</small><span class="number">{proof["exposure_m2"]:.2f} m²</span><small>Across two boxes</small></div>
<div class="metric"><small>Clear of visible ground</small><span class="number">{lo:.1f} mm</span><small>Minimum over the cap</small></div>
<div class="metric"><small>Proposed cost</small><span class="number">+{mat["delta"]} faces</span><small>Same kerb material</small></div>
<div class="metric"><small>At changed triangles</small><span class="number">{hi:.1f} mm</span><small>Largest gap to collision</small></div></div>
<div class="details"><section class="info"><h2>Where the ground shows through</h2>
{plan}
<p class="quiet"><i class="dot" style="background:#efad73"></i>Overlap <i class="dot" style="background:#006961"></i>Ground returns <i class="dot" style="background:#886895"></i>Unclassified returns</p>
<p>The first ground return falls at {fit["station_m"][0]:.2f} m. The lead-in slope is inferred. The higher returns could include vegetation or hardware, so the proposal leaves them unresolved.</p></section>
<section class="info"><h2>How closely the top fits</h2>
<p>Airborne survey points from three flight strips give a median rise of {fit["rise_iqr_mm"][1]:.0f} mm above the left edge. The proposed surface rises by up to 45 mm over the existing concrete.</p>
<table><thead><tr><th>Flight</th><th>Points</th><th>B{version}</th><th>Proposal</th></tr></thead><tbody>{rows}
<tr><th>All</th><th>{fit["ground"]}</th><th>{fit["control_median_p95_mm"][0]:.1f}</th><th>{fit["trial_median_p95_mm"][0]:.1f}</th></tr></tbody></table>
<p class="quiet">Median absolute difference in millimetres. These observations informed the shape, so the comparison measures fit to the same survey.</p>
<p>Existing gaps to the collision surface reach {prior:.1f} mm near the edge. Those high areas keep their original heights. The kerb still has no collider.</p></section></div>
<div class="notice"><strong>For review only.</strong> The views show geometric depth in flat colours. They omit foliage, the distant landscape, lighting and triangles crossing the near plane. No in-game check has been made for this proposal.</div>
<footer><p>Forecast {cost["projected"]:,} merged faces from {cost["control"]:,} on B{version}. All {mat["unchanged"]:,} other kerb faces retain their positions, normals and UVs. Existing confidence holds remain.</p>
<p>{escape(proof["credit"])} &nbsp; <a href="review.json">Numerical checks</a></p></footer>
</main></body></html>"""

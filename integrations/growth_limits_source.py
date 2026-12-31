"""Read the private Detailed distribution and derive local plan-view exclusions.

Run only to prepare a new review. No native or preview sources are written.
"""

import argparse
import hashlib
import json
from contextlib import contextmanager
from pathlib import Path
from time import perf_counter

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from integrations import (
    art_control,
    event_assets,
    event_ground,
    toll_grass,
    utility_spans,
)
from touge import scenery
from touge.acr import _require
from touge.project import sha

ROOT = Path(".work/skyline/growth-limits")
DETAILED = Path(".work/skyline/detail-native/detailed")
OPS = Path(".work/skyline/rally-controls/reviewed-v2")
OSM = Path("data/processed/hakone/osm.geojson")
SUMMARY = "384cfe7cbd0460ca1a60b197595e113f94cba640d4e2b715a0af839ce367de58"
MESH = "6eca761091cedaaf1a2e997f371670c8fd3dfdbd7441fbdd7d38edbba4df85e2"
SURVEY = "504f5715d4e4fb3285811a2f509527dea2562fe5387ffe66a200b4b80d375933"
MAP = "f3bdf96ba6806c98c352b6ee7c68d32ebb6075c61634c5c546dd5347d718f620"
# Absolute offsets within Touge's verified visual export 882, including
# the Detailed parking transfer, new roofs, signs and changes of UV streams.
OFFSETS = (
    21,
    340,
    80640965,
    150447679,
    151491900,
    151492219,
    155102000,
    180828167,
    185908932,
    185952273,
    186742622,
    186894579,
    226802160,
    255243086,
    262706398,
    265363676,
    266199999,
    266200860,
    266375289,
    266387350,
    266803367,
    266937380,
    267182241,
    268058126,
    268564479,
    269876172,
    269904905,
    270501980,
    270510233,
    270538966,
    270563603,
    272085328,
    292782925,
    296256874,
    299307271,
    308753156,
    313992705,
    314006688,
    314323925,
    338009944,
)
PAVEMENT = {
    2: "road",
    6: "paint",
    7: "apron",
    9: "paint",
    10: "paint",
    11: "edge",
    37: "service",
}
SOLIDS = {
    3: "delineator",
    8: "gutter",
    16: "fixture",
    17: "fixture",
    18: "fixture",
    20: "kerb",
    21: "water",
    22: "building",
    23: "building",
    24: "building",
    25: "toll",
    26: "kerb",
    27: "kerb",
    28: "toll",
    29: "toll",
    30: "wall",
    32: "wall",
    33: "wall",
    34: "post",
    35: "toll",
    36: "kerb",
}
SOFT = {19: "median", 31: "rail"}


def registered(path, pin):
    _require(sha(path) == pin, f"Unregistered growth source {path.name}")
    return json.loads(path.read_bytes())


@contextmanager
def native():
    summary = registered(DETAILED / "summary.json", SUMMARY)
    folder = DETAILED / "dist"
    _require(
        len(summary["files"]) == 6
        and summary["mesh_sha256"] == MESH
        and summary["event_instances"] == 31
        and all(sha(folder / k) == v for k, v in summary["files"].items()),
        "Changed Detailed distribution",
    )
    with toll_grass._read(folder) as (data, index):
        base, _, table, _, _ = toll_grass._cell(data, index, 1892)
        offset, size, _ = table[882]
        start = base + offset
        with memoryview(data)[start : start + size] as raw:
            _require(
                size == summary["mesh_bytes"]
                and hashlib.sha256(raw).hexdigest() == MESH,
                "Wrong packed Detailed export",
            )
            yield raw


def mesh(raw, slot):
    with raw[OFFSETS[slot] : OFFSETS[slot + 1]] as section:
        return event_ground._section(section)


def project(tri):
    """Face polygons and their vertical or collapsed line and point cases."""
    return sh.convex_hull(sh.multipoints(tri[:, :, :2]))


def batches(tri, size=9):
    """Dissolve local groups only. Never clip triangles at bin boundaries."""
    cell = np.floor(np.mean(tri[:, :, :2], axis=1) / size).astype(np.int64)
    key = cell[:, 0] * 100000 + cell[:, 1]
    order = np.argsort(key, kind="stable")
    for ids in np.split(order, 1 + np.flatnonzero(np.diff(key[order]))):
        group = project(tri[ids])
        # Closed triangle soup includes coincident back faces and ribbons.
        yield sh.union_all(group)


def groups(tri):
    shapes = np.array(list(batches(tri)))
    _require(
        len(shapes) > 0 and sh.is_valid(shapes).all() and not sh.is_empty(shapes).any(),
        "Invalid civil surface",
    )
    return shapes


def mask(points, faces, items):
    """Identify source strips by all three native corners, irrespective of order."""
    q = np.vstack(list(utility_spans._quads(items)))[:, :, [0, 2, 1]] * [1, -1, 1]
    d = cKDTree(q.reshape(-1, 3)).query(points)[0]
    match = (d < 0.0005)[faces].all(1)
    _require(match.sum() == 4 * len(q), "Unregistered pole or path fence")
    return match


def split(v, f, slot, items):
    """Split shared material slots using the registered object geometry."""
    triangles = v[f]
    if slot == 7:
        _require(len(f) == 71523, "Changed parking transfer")
        yield "paved", "parking", triangles[-334:]
        yield "paved", "apron", triangles[:-334]
    elif slot == 31:
        fence = mask(v, f, items["fence"])
        wire = mask(v, f, items["wire"])
        _require(
            not (wire & fence).any() and fence.sum() == 1008 and wire.sum() == 728,
            "Unexpected cable split",
        )
        yield "hard", "post", triangles[fence]
        yield "soft", "wire", triangles[wire]
        yield "soft", "rail", triangles[~(wire | fence)]
    elif slot == 32:
        pole = mask(v, f, items["pole"])
        _require(pole.sum() == 256, "Missing utility poles")
        yield "hard", "pole", triangles[pole]
        yield "hard", "wall", triangles[~pole]
    elif slot in PAVEMENT:
        yield "paved", PAVEMENT[slot], triangles
    elif slot in SOLIDS:
        yield "hard", SOLIDS[slot], triangles
    else:
        yield "soft", SOFT[slot], triangles


def source():
    _, meta, _, _, _ = art_control._control(art_control.RELEASE)
    stage = registered(
        Path(meta["stage"]) / "stage.json",
        "15717756816a39d005d6e565bf742f14b2639dee04fcb3bbf053cfa8dffa268f",
    )
    obj = stage["objects"]
    poles = utility_spans._selection(obj)
    strips = utility_spans._selection(obj, utility=False)
    items = {
        "wire": {
            k: v for k, v in poles.items() if "cable" in v[0]["acr_strip"]["texture"]
        },
        "pole": {
            k: v for k, v in poles.items() if "cap" in v[0]["acr_strip"]["texture"]
        },
        "fence": {
            k: v
            for k, v in strips.items()
            if k.startswith("touge_path_fence_") and k.endswith("_post")
        },
    }
    return stage, items


def write_shapes(dest, kind, name, shapes):
    _require(
        all(sh.is_valid(shapes)) and not sh.is_empty(shapes).any(),
        "Empty or invalid footprint",
    )
    blob = ("\n".join(sh.to_wkb(shapes, hex=True)) + "\n").encode("ascii")
    out = dest / (kind + "-" + name + ".wkbhex")
    out.write_bytes(blob)
    return {
        "file": out.name,
        "sha256": sha(out),
        "class": kind,
        "reason": name.split(".")[0],
        "pieces": len(shapes),
    }


def compile_surfaces(dest):
    then = perf_counter()
    _, items = source()
    dest.mkdir(parents=True, exist_ok=False)
    pieces = []
    with native() as raw:
        for i in sorted(PAVEMENT.keys() | SOLIDS.keys() | SOFT.keys()):
            v, f = mesh(raw, i)
            for kind, code, tri in split(v, f, i, items):
                shapes = groups(tri)
                info = write_shapes(dest, kind, f"{code}.{i}", shapes)
                info.update(slot=i, triangles=len(tri))
                pieces.append(info)
                print(
                    round(perf_counter() - then, 1),
                    i,
                    code,
                    len(tri),
                    len(shapes),
                    int(sh.get_num_coordinates(shapes).sum()),
                    flush=True,
                )
    (dest / "surfaces.json").write_text(json.dumps(pieces, indent=2) + "\n")


def _check_events(survey, events):
    rows = survey["placements"]
    actual = {row["id"]: row for row in events["instances"]}
    _require(
        len(rows) == 27
        and len(actual) == events["count"] == 31
        and {k for row in rows for k in [row["id"], *row["attached"]]} == actual.keys(),
        "Incomplete event protection",
    )
    rings = []
    for row in rows:
        uid = row["id"]
        pad = sh.Polygon(row["footprint"])
        _require(
            row["ok"]
            and pad.is_valid
            and pad.contains(sh.Point(row["pivot_m"]))
            and actual[uid]["transform"]["position"] == row["placed_pivot"],
            "Displaced event footprint",
        )
        shapes = [pad]
        # The desk includes a laptop and radio. Protect all eight tilted corners
        # of each reference as well as the original padded ground rectangle.
        for k in (uid, *row["attached"]):
            actor = actual[k]
            tr = actor["transform"]
            _require(
                tr["scale"] == [1, 1, 1] and tr["matrix"] is None, "Scaled crew or prop"
            )
            x, y, z = np.array(
                event_assets.bounds(actor["template"].removeprefix("event_"))
            ).reshape(3, 2)
            corners = np.stack(np.meshgrid(x, y, z), axis=-1).reshape(-1, 3)
            pos = Rotation.from_quat(tr["rotation"]).apply(corners) + tr["position"]
            shapes.append(sh.convex_hull(sh.multipoints(pos[:, [0, 2]] * [1, -1])))
        rings.append(sh.union_all(shapes))
    return rings


def indexed(stage):
    reg = registered(DETAILED / "summary.json", SUMMARY)
    events = registered(OPS / "events.json", reg["events_sha256"])
    survey = registered(OPS / "survey.json", SURVEY)
    _require(
        sha(Path("routes/skyline.events.json")) == survey["source"],
        "Changed event plan",
    )
    yield "hard", "event", _check_events(survey, events)
    gates = []
    for a in stage["timing"]:
        if a["type"] in ("start", "finish"):
            g = stage["gates"][a["gate"]]
            endpoints = np.array([g["left"], g["right"]])[:, [0, 2]] * [1, -1]
            gates.append(sh.LineString(endpoints).buffer(2.25))
    _require(len(gates) == 2, "Missing control gantry")
    yield "hard", "gantry", gates
    validation = stage["validation"]
    for group, label, reason in [
        ("fixtures", "items", "fixture"),
        ("landmarks", "roofs", "building"),
    ]:
        field = "footprint_xz" if group == "fixtures" else "eaves_xz"
        yield (
            "hard",
            reason,
            [
                sh.Polygon(np.array(record[field]) * [1, -1])
                for record in validation[group][label]
            ],
        )
    # A mapped building or access remains protected even where no model exists.
    mapped = registered(OSM, MAP)
    main = {56759882, 936207227, 936207231, 936207225, 936207232, 327550662}
    parking = []
    houses = []
    access = []
    trails = []
    for feature in mapped["features"]:
        tags = feature["properties"]["tags"]
        road = tags.get("highway")
        if feature["properties"]["osm_id"] in main:
            continue
        geom = scenery._project(sh.geometry.shape(feature["geometry"]))
        local = sh.transform(sh.force_2d(geom), lambda x: x - art_control.ORIGIN[:2])
        if tags.get("amenity") == "parking":
            parking.append(local)
        elif "building" in tags:
            houses.append(local)
        elif road in {
            "secondary",
            "secondary_link",
            "tertiary",
            "motorway",
            "service",
            "unclassified",
            "track",
        }:
            # Assumed half widths only, not surveyed road limits or driving permissions.
            half = (
                1.55
                if road == "track"
                else (1.95 if road == "service" or tags.get("lanes") == "1" else 3.25)
            )
            access.append(local.buffer(half))
        elif road in {"path", "footway"}:
            trails.append(local.buffer(0.6))
    _require(
        len(parking) == 3 and len(houses) == 7 and access and trails,
        "Missing map reservations",
    )
    yield "hard", "mapped_parking", parking
    yield "hard", "mapped_roof", houses
    yield "hard", "branch", access
    yield "soft", "path", trails


def supports(raw, items):
    # The support meshes include open cylinders. Fill their interiors without
    # spanning adjacent posts, and validate the expected strip grouping.
    post, faces = mesh(raw, 34)
    body = post[faces].reshape(-1, 32 * 3, 3)
    _require(
        len(body) == 1426 and np.all(np.ptp(body[:, :, :2], axis=1) < 0.12),
        "Changed rail supports",
    )
    yield "hard", "post", sh.convex_hull(sh.multipoints(body[:, :, :2]))
    for name, label in (("fence", "post"), ("pole", "pole")):
        rings = [
            sh.convex_hull(sh.multipoints(q[:, :, [0, 2]].reshape(-1, 2) * [1, -1]))
            for q in utility_spans._quads(items[name])
        ]
        yield "hard", label, rings


def _under(beam, floor, over):
    """Lowest vertical gap beneath each straight span over clipped terrain."""
    from integrations.toll_checks import surface_at

    xy, owner = sh.get_coordinates(over, return_index=True)
    x = beam[:, 0, :2]
    v = beam[:, 1, :2] - x
    frac = ((xy - x[owner]) * v[owner]).sum(1) / np.maximum(
        (v[owner] ** 2).sum(1), 1.0e-14
    )
    h = beam[:, 0, 2] + 0.0
    z = h[owner] + np.clip(frac, 0.0, 1.0) * (beam[:, 1, 2] - h)[owner]
    return owner, z - surface_at(floor[owner], xy)


def low_rail(raw, items):
    """Keep plants below low sagging wires by removing only affected spans."""
    points, faces = mesh(raw, 31)
    other = mask(points, faces, items["fence"]) | mask(points, faces, items["wire"])
    quads = points.reshape(-1, 4, 3)[~other[::2]]
    # Flat rail ribbons have paired XY, with the underside at corners 2 and 3.
    upright = np.max(abs(quads[:, :2, :2] - quads[:, [3, 2], :2]), axis=(1, 2)) < 1e-7
    low = quads[upright][:, [3, 2]].copy()
    low[:, :, 2] = np.minimum(low[:, :, 2], quads[upright, :2, 2])
    _lines, ix = np.unique(low.reshape(-1, 6), axis=0, return_index=True)
    beam = low[ix]
    _require(
        np.all(np.linalg.norm(beam[:, 1, :2] - beam[:, 0, :2], axis=1) > 1e-6),
        "Collapsed cable",
    )
    trace = sh.linestrings(beam[:, :, :2])
    index = sh.STRtree(trace)
    floor_z = np.full(len(trace), np.inf)
    near = cKDTree(beam[:, :, :2].mean(1))
    length = np.linalg.norm(beam[:, 1, :2] - beam[:, 0, :2], axis=1).max() / 2
    for layer in (1, 5, 12, 13, 14, 19):
        p, f = mesh(raw, layer)
        for k in range(0, len(f), 65536):
            terrain = p[f[k : k + 65536]]
            centre = terrain[:, :, :2].mean(1)
            r = np.linalg.norm(terrain[:, :, :2] - centre[:, None, :], axis=2).max(1)
            dist = near.query(centre, distance_upper_bound=r.max() + length + 0.001)[0]
            local = terrain[dist <= r + length + 0.001]
            ground = sh.polygons(local[:, :, :2])
            i, j = index.query(ground, predicate="intersects")
            keep = sh.area(ground[i]) > 1e-11
            i, j = i[keep], j[keep]
            if len(j):
                owner, separation = _under(
                    beam[j], local[i], sh.intersection(trace[j], ground[i])
                )
                np.minimum.at(floor_z, j[owner], separation)
    block = ~np.isfinite(floor_z) | (floor_z <= 0.22)
    print(
        "Rail spans",
        len(beam),
        "low or unproven",
        block.sum(),
        "unknown",
        np.isinf(floor_z).sum(),
        "other tube faces",
        (~upright).sum(),
        flush=True,
    )
    return trace[block]


# Inferred edges on the FY2019 orthophoto, sampled on the same forward
# normals as B43. (Guide m, signed offset from local centreline in metres.)
# These are conservative access holds, not a proposal to extend the asphalt.
HOLDS = (
    ((0, -9), (16, -9), (44, -5)),
    (
        (612, 4),
        (630, 10),
        (646, 6),
        (675, 16),
        (709, 16),
        (725, 12),
        (752, 10),
        (767, 4),
    ),
    ((671, -4), (696, -13), (715, -21), (738, -20), (756, -13), (791, -10), (830, -4)),
    ((1832, 3), (1867, 10), (1893, 10), (1923, 4)),
    ((1830, -4), (1865, -8), (1910, -8), (1932, -4)),
    ((2110, 3), (2152, 17), (2165, 19), (2206, 4)),
    ((2108, -4), (2150, -11), (2195, -15), (2225, -19), (2243, -8)),
    ((3042, 3), (3077, 15), (3119, 15), (3145, 13), (3160, 4)),
    ((4908, -3), (4933, -14), (4967, -22), (4998, -21), (5030, -13), (5079, -4)),
    ((5411, -3), (5440, -10), (5498, -3)),
    ((5615, -3), (5639, -17), (5652, -14), (5687, -3)),
    ((6463, -3), (6476, -11), (6492, -15), (6502, -8), (6512, -3)),
    ((6688, -3), (6706, -15), (6730, -4)),
    (
        (7097, -4),
        (7117, -21),
        (7127, -24),
        (7148, -11),
        (7166, -9),
        (7183, -33),
        (7190, -35),
        (7215, -24),
        (7229, -4),
    ),
    ((7280, -3), (7304, -11), (7324, -4)),
    ((7420, -4), (7445, -9), (7528, -8), (7542, -3)),
    ((8022, -3), (8040, -12), (8053, -13), (8110, -4)),
    ((8668, -3), (8695, -17), (8719, -4)),
    ((8764, -3), (8800, -12), (8821, -12), (8841, -4)),
    ((9224, -3), (9277, -10), (9328, -12), (9374, -4)),
    ((9790, -4), (9818, -15), (9838, -3)),
    ((9977, -3), (10005, -12), (10026, -8), (10038, -25), (10053, -7), (10061, -3)),
    ((10094, -3), (10130, -17), (10157, -15), (10177, -4)),
    ((10170, 3), (10202, 9), (10224, 8), (10246, 3)),
    ((10306, -3), (10334, -9), (10373, -4)),
    ((10607, -3), (10630, -16), (10647, -13), (10669, -3)),
    ((11081, -3), (11088, -32), (11140, -32), (11143, -3)),
    ((11173, 4), (11205, 9), (11218, 8), (11228, 4)),
    ((11400, -3), (11440, -7), (11474, -7), (11496, -4)),
    ((12158, -3), (12183, -10), (12213, -3)),
    ((12860, 4), (12916, 11), (12941, 17), (12981, 15), (12997, 12), (13009, 4)),
    ((12858, -4), (12930, -11), (12949, -10), (12991, -4)),
    ((13522, 4), (13553, 8), (13572, 3)),
    ((13960, 4), (13989, 8), (14006, 10)),
    ((13956, -4), (13992, -8), (14006, -11)),
)


def _xy(path, g):
    return np.stack([np.interp(g, path[:, 7], path[:, j]) for j in (1, 2)], axis=-1)


def _band(path, nodes):
    g, d = np.array(nodes).T
    samples = np.unique(np.r_[g, np.arange(g.min(), g.max(), 2.0)])
    off = np.interp(samples, g, d)
    t = _xy(path, samples + 0.5) - _xy(path, samples - 0.5)
    left = t[:, ::-1] * [-1, 1] / np.linalg.norm(t, axis=1)[:, None]
    c = _xy(path, samples)
    side = c + off[:, None] * left
    # Avoid self-crossing rings on tight turns by constructing individual bays.
    a = np.stack((c[:-1], c[1:], side[1:], side[:-1]), axis=1)
    return sh.union_all(sh.convex_hull(sh.multipoints(a)))


def reserve():
    viewer = registered(
        art_control.WEB / "ride/index.json",
        "2eb62db44ef388b447e1f178324dee1d30ce68ca8fbd99ea01dc7d64c6228f51",
    )
    _require(
        viewer["frame"] == art_control.FRAME
        and tuple(viewer["origin"]) == art_control.ORIGIN,
        "Wrong guide",
    )
    path = np.array(viewer["path"])
    yield "hard", "turnout", [_band(path, row) for row in HOLDS]
    # Lake View extends across the far aisle and both parking rows. Do not
    # fill the visible planted island or the planted divider across the road.
    c = _xy(path, 10960)
    t = _xy(path, 10962) - _xy(path, 10958)
    t /= np.linalg.norm(t)
    basis = np.stack([t, [-t[1], t[0]]])

    def planar(ring):
        return sh.Polygon(np.array(ring) @ basis + c)

    lot = planar(
        [
            (-52, -5),
            (-48, 1),
            (-30, 17),
            (-4, 39),
            (4, 46),
            (16, 58),
            (28, 53),
            (35, 21),
            (42, -4),
            (59, -17),
            (40, -11),
            (20, -3),
            (0, 4),
            (-20, 2),
        ]
    )
    island = planar([(-4.8, 5), (-0.2, 5), (-0.2, 9), (-3.5, 10.3), (-4.8, 8)])
    south = planar(
        [
            (-27, -5),
            (-16, -4.5),
            (-13, -10),
            (4, -10),
            (31, -17),
            (53, -26),
            (73, -45),
            (59, -54),
            (35, -38),
            (10, -26),
            (-18, -19),
        ]
    )
    divider = planar(
        [(1, 27), (13, 23), (23, 18), (29, 9), (31, 9), (21, 34), (12, 42), (7, 41)]
    )
    _require(
        lot.is_valid and lot.contains(island) and lot.contains(divider),
        "Lake View island registration",
    )
    yield "hard", "lot_reserve", [lot - island - divider, south]


def physical():
    """Deck ribbon before paired TSD+ and RoadLine subdivisions."""
    from touge import terrain_ir

    _, meta, _, _, _ = art_control._control(art_control.RELEASE)
    folder = Path(meta["stage"])
    _require(
        sha(folder / "collision.glb")
        == registered(DETAILED / "summary.json", SUMMARY)["collision_sha256"],
        "Stale road collision",
    )
    stage, doc, data = terrain_ir._read(folder)
    v, t = terrain_ir._arrays(doc, data, 0, "TSD+")
    n = len(v) - stage["validation"]["paint"]["added_vertices"]
    _require(
        stage["validation"]["columns"] == 13 and n == 69960 * 13 and len(t) == 2428292,
        "Unregistered road grid",
    )
    grid = v[:n].reshape(-1, 13, 3)[:, :, [0, 2]] * [1, -1]
    out = []
    for j in range(0, len(grid) - 1, 64):
        patch = grid[j : j + 65]
        p = sh.Polygon(
            np.concatenate(
                [patch[0, :-1], patch[:-1, -1], patch[-1, :0:-1], patch[:0:-1, 0]]
            )
        )
        _require(p.is_valid, "Self crossing collision ribbon")
        out.append(p)
    return out


def extras():
    stage, items = source()
    yield from indexed(stage)
    yield from reserve()
    yield "hard", "deck", physical()
    with native() as raw:
        yield from supports(raw, items)
        yield "hard", "low_rail", low_rail(raw, items)


def register(dest):
    files = json.loads((dest / "surfaces.json").read_bytes())
    for j, (kind, code, shapes) in enumerate(extras()):
        print(code, len(shapes), flush=True)
        files.append(write_shapes(dest, kind, f"{code}.extra{j}", shapes))
    document = {
        "stage": "4.201",
        "frame": art_control.FRAME,
        "origin": art_control.ORIGIN,
        "summary": SUMMARY,
        "mesh": MESH,
        "survey": SURVEY,
        "osm": MAP,
        "layers": files,
    }
    with (dest / "manifest.json").open("x", encoding="utf8", newline="\n") as out:
        json.dump(document, out, sort_keys=True, separators=(",", ":"))
    print("manifest", sha(dest / "manifest.json"), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "name", help="New review directory under .work/skyline/growth-limits"
    )
    args = parser.parse_args()
    _require(
        args.name.isascii() and args.name.replace("-", "").isalnum(),
        "Expected a local review name",
    )
    dest = ROOT / args.name
    compile_surfaces(dest)
    register(dest)


if __name__ == "__main__":
    main()

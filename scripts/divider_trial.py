"""Local, depth-biased visual study of a survey-supported median.

Only the review viewer can load these patches. No builder or game writes.
All vertices are in the archive's ENU frame until the final draw call.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from touge import acr
from touge.acr import _require
from touge.project import sha
from touge.terrain import perimeter

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

import itertools

from integrations import plaza
from scripts import divider_paving, review_median

PLAZA = "touge_plaza_"
ROLES = ("kerb", "hazard", "reflector")
ARCHIVES = ROOT / "site/generated/projects/skyline"
SURVEY = ROOT / "data/processed/skyline"


def footprint(data, origin):
    """Build independent simple polygons. Never interpolate through a protected gap."""
    _require(
        data["schema"] == "touge.departure.v1"
        and data["epsg"] == 6676
        and data["trial"] is True
        and data["width_m"] == 0.52
        and data["step_m"] == 0.5,
        "Unknown anchor format",
    )
    runs = data["runs"]
    _require(
        len(runs) > 0 and data["count"] == sum(r["count"] for r in runs),
        "Missing station",
    )
    gaps = [[a["end"], b["start"]] for a, b in itertools.pairwise(runs)]
    _require(
        data["protected_gaps"] == gaps and all(a < b for a, b in gaps),
        "Broken protected gap",
    )
    polys = []
    for run in runs:
        rows = run["anchors"]
        s = np.array([r["s"] for r in rows])
        _require(
            len(s) == run["count"] >= 2
            and s[0] == run["start"]
            and s[-1] == run["end"]
            and (np.diff(s) == data["step_m"]).all(),
            "Discontinuous station grid",
        )
        for r in rows:
            _require(
                len(set(r["strips"])) >= 2
                and r["n_ground"] >= 5
                and 0 <= r["spread_m"] <= 0.15
                and 0.095 <= r["rise_m"] <= 0.28
                and r["lo"] <= r["v"] - 0.26
                and r["hi"] >= r["v"] + 0.26,
                "Insufficient crest support",
            )
        right, mid, left = (
            np.array([r[k + "_xy"] for r in rows], dtype=float) - origin[:2]
            for k in ("right", "center", "left")
        )
        _require(
            np.isfinite([right, mid, left]).all()
            and np.max(abs((right + left) * 0.5 - mid)) < 1e-5
            and np.max(abs(np.linalg.norm(right - left, axis=1) - 0.52)) < 1e-5
            and np.max(np.linalg.norm(np.diff(mid, axis=0), axis=1)) < 0.75,
            "Invalid centre or width",
        )
        polys.append(sh.Polygon(np.vstack([right, left[::-1]])))
    shape = sh.MultiPolygon(polys)
    _require(shape.is_valid and not shape.is_empty, "Crossing or overlapping strips")
    return shape


def read(folder, spec):
    name = spec["name"]
    _require(
        spec["file"] == name + ".bin" and "/" not in name and "\\" not in name,
        "Invalid mesh name",
    )
    blob = (folder / spec["file"]).read_bytes()
    _require(hashlib.sha256(blob).hexdigest() == spec["sha256"], "Archive file changed")
    n = spec["vertices"]
    _require(
        n > 0
        and spec["indices"] > 0
        and spec["indices"] % 3 == 0
        and len(blob) == n * 32 + spec["indices"] * 4,
        "Invalid buffer length",
    )
    p = np.frombuffer(blob, "<f4", n * 8).reshape(-1, 8)
    faces = np.frombuffer(blob, "<u4", offset=n * 32).reshape(-1, 3)
    _require(faces.max() < n and np.isfinite(p).all(), "Invalid mesh values")
    return p[:, :3], faces


def proxy_vertices(grid, station, base, start, end):
    """Reconstruct the hypothetical old kerb and its marker from the original deck."""
    _require(
        station[0] <= start < end <= station[-1] and (np.diff(station) > 0).all(),
        "Invalid control stations",
    )

    def rows(q):
        j = max(1, int(np.searchsorted(station, q)))
        edges = grid[j - 1 : j + 1, [0, -1]].astype(float)
        return edges[0] + (edges[1] - edges[0]) * (
            (q - station[j - 1]) / (station[j] - station[j - 1])
        )

    out = {k: [] for k in ROLES}
    for role, p, d, _ in plaza.island(rows, start, end, -1):
        for arr in (p, p + d):
            out[role].append(arr[:, [0, 2, 1]] * [1, -1, 1] - [0, 0, base])
    return {k: np.vstack(v) for k, v in out.items()}


def find_proxy(xyz, ids, expected, count):
    # Each original box has four sides and a top with two windings.
    # Match both orders to avoid including unrelated attached triangles.
    near = cKDTree(expected).query(xyz)[0] < 0.0001
    hits = near[ids]
    selected = np.flatnonzero(hits.all(1))
    _require(
        len(selected) == count and np.array_equal(hits.any(1), hits.all(1)),
        "Proxy faces are missing or shared",
    )
    seen = xyz[np.unique(ids[selected])]
    _require(np.max(cKDTree(seen).query(expected)[0]) < 0.0001, "Missing proxy corner")
    return selected.tolist()


def nearby(xyz, faces, region):
    lo, hi = np.asarray(region.bounds).reshape(2, 2)
    xy = xyz[faces, :2]
    keep = np.all(xy.max(1) >= lo - 1, axis=1) & np.all(xy.min(1) <= hi + 1, axis=1)
    p = xyz[faces[keep]].astype(float)
    return p, sh.polygons(p[:, :, :2])


def drape(points, faces, region, apron, road):
    """Clip to individual terrain planes. Retain the original ground underneath."""
    triangles, polys = nearby(points, faces, region)
    _require(len(road) > 0, "Missing road near the candidate")
    gap = float(np.min(sh.distance(region, road)))
    _require(gap >= 0.30, "Divider intrudes on the deck")
    surface = sh.intersection(polys, region)
    active = sh.area(surface) > 1e-12
    _require(np.any(active), "Missing ground support")
    retained = sh.intersection(apron, region)
    visible = sh.union_all(surface[active])
    pavement = sh.union_all(retained)
    _require(
        abs(visible.area - sh.area(surface).sum()) < 1e-7
        and sh.intersection(visible, pavement).area < 1e-7,
        "Overlapping support",
    )
    _require(
        sh.symmetric_difference(sh.union(visible, pavement), region).area < 1e-7,
        "Incomplete support",
    )
    flat, rounded, err, residual = on_planes(
        triangles[active], surface[active], visible
    )
    _require(
        float(np.min(sh.distance(rounded, road))) >= 0.30,
        "Rounded divider intrudes on the deck",
    )
    return flat, {
        "footprint_m2": region.area,
        "displayed_m2": visible.area,
        "apron_preserved_m2": pavement.area,
        "surface_faces": int(active.sum()),
        "triangles": len(flat) // 3,
        "min_clearance_m": gap,
        "rounding_m2": err,
        "plane_error_m": residual,
    }


def on_planes(triangles, surface, visible):
    faces_2d, owner = sh.get_parts(
        sh.constrained_delaunay_triangles(surface), return_index=True
    )
    _require(
        len(faces_2d) > 0 and abs(sh.area(faces_2d).sum() - visible.area) < 1e-7,
        "Incomplete triangulation",
    )
    xy = sh.get_coordinates(faces_2d).reshape(-1, 4, 2)[:, :3]
    src = triangles[owner]
    sides = src[:, 1:] - src[:, :1]
    normal = np.cross(sides[:, 0], sides[:, 1])
    _require(np.min(abs(normal[:, 2])) > 1e-10, "Vertical support")
    gradient = -normal[:, :2] / normal[:, 2, None]
    z = src[:, 0, 2, None] + np.sum(
        (xy - src[:, :1, :2]) * gradient[:, None, :], axis=2
    )
    vertices = np.dstack((xy, z)).astype("<f4")
    delta = vertices[:, 1:].astype(float) - vertices[:, :1]
    cp = np.cross(delta[:, 0], delta[:, 1])
    _require(np.min(abs(cp[:, 2])) > 1e-10, "Quantisation collapsed a face")
    flip = cp[:, 2] < 0
    vertices[flip] = vertices[flip, ::-1]
    normal = cp * np.sign(cp[:, 2:3])
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    pts = vertices.reshape(-1, 3)
    xyz = pts.astype(float)
    uv = xyz[:, :2] / 1.8
    flat = np.column_stack([xyz, np.repeat(normal, 3, axis=0), uv]).astype("<f4")
    # Measure each rounded vertex on its original face, including boundary edges.
    plane = src[:, 0, 2, None] + np.sum(
        (vertices[:, :, :2] - src[:, :1, :2]) * gradient[:, None, :], axis=2
    )
    residual = float(np.max(np.abs(plane - vertices[:, :, 2])))
    _require(
        np.isfinite(flat).all() and residual < 0.0001,
        "Lost contact with display ground",
    )
    # Bound the effect of binary32 rounding on both area and the deck setback.
    patches = sh.polygons(vertices[:, :, :2].astype(float))
    rounded = sh.union_all(patches)
    err = sh.symmetric_difference(rounded, visible).area
    _require(
        err < 0.004 and abs(sh.area(patches).sum() - rounded.area) < 1e-6,
        "Rounded patch drifted",
    )
    return flat, rounded, err, residual


def clipped_corners(terrain, road, collision, expected_overlap):
    """Avoid a whole-face veto where the two road perimeters differ.

    The unmodified terrain supports the patch. A tenth of a millimetre of
    inset guards binary32 rounding, not survey or construction tolerances.
    """
    tiles = sh.polygons(terrain[:, :, :2])
    whole = sh.union_all(tiles)
    deck = sh.intersection(collision, whole.envelope.buffer(1.0))
    _require(
        whole.intersection(road).area == 0
        and abs(whole.intersection(deck).area - expected_overlap) < 1e-8,
        "Unexpected deck overlap",
    )
    protect = sh.union_all([deck, road])
    inset = 0.0001
    safe = whole.buffer(-inset, join_style="mitre").difference(
        protect.buffer(inset, join_style="mitre")
    )
    clipped = sh.intersection(tiles, safe)
    _require((sh.area(clipped) > 1e-9).all(), "No viable paving remains on a face")
    flat, shape, err, delta = on_planes(terrain, clipped, safe)
    _require(
        shape.difference(whole).area == 0
        and shape.disjoint(protect)
        and abs(shape.area - safe.area) < 0.0005
        and shape.area > whole.area * 0.99,
        "Rounded asphalt crosses a protected edge or loses coverage",
    )
    return {
        "area": float(shape.area),
        "source_area": float(whole.area),
        "inset_m": inset,
        "remaining_m2": whole.area - shape.area,
        "rounding_m2": err,
        "plane_error_m": delta,
        "clearance_m": float(shape.distance(protect)),
        "triangles": len(flat) // 3,
        "points": flat.ravel().tolist(),
    }


def repair(grid, folder, scene, layer):
    # B38 collision is also pinned by the independent proxy report.
    _require(
        acr._position_digest(grid.reshape(-1, 3))
        == "2165c1872513821324073175777a62939a17a23a86996d0138262047c8d56175",
        "Unregistered B38 deck",
    )
    collision = sh.Polygon(perimeter(grid)[:, [0, 2]] * [1, -1])
    _require(collision.is_valid, "Invalid collision perimeter")
    disputed = sorted(set(layer["material"]["ids"]) - set(layer["strict"]["ids"]))
    meshes = {k["name"]: k for k in scene["meshes"]}
    p, faces = read(folder, meshes["ground"])
    terrain = p[faces[disputed]].astype(float)
    window = sh.union_all(sh.polygons(terrain[:, :, :2]))
    road = sh.union_all(
        [
            sh.union_all(nearby(*read(folder, meshes[k]), window)[1])
            for k in ("road", "paint", "touge_flank", "touge_approach_paint")
        ]
    )
    return clipped_corners(terrain, road, collision, layer["overlap_m2"])


def generate(data, folder):
    index = folder / "index.json"
    scene = json.loads(index.read_bytes())
    _require(
        scene["project"] == "skyline"
        and scene["axes"] == "ENU"
        and folder.name == "b" + str(scene["archive"]),
        "Mismatch with archive",
    )
    origin = np.asarray(scene["origin"])
    outline = footprint(data, origin)
    maps = {r["name"]: r for r in scene["meshes"]}
    _require(len(maps) == len(scene["meshes"]), "Duplicate preview layer")
    depends = {}

    def layer(name):
        record = maps[name]
        depends[name] = record["sha256"]
        return read(folder, record)

    with np.load(SURVEY / "road.npz") as r, np.load(SURVEY / "mesh.npz") as m:
        station = np.interp(m["station"], r["arc"], r["s"])
        _require(np.max(abs(m["origin"] - origin)) < 1e-7, "Wrong survey origin")
        grid = (
            acr._ir(m["vertices"], origin[2]).astype("<f4").reshape(len(station), -1, 3)
        )
    # This local review replaces the right-hand proxy only. Match the reviewed
    # segment, its 40 boxes and the two small pieces of the end marker exactly.
    _require(
        data["runs"][0]["start"] == 772
        and data["runs"][-1]["end"] == 852
        and data["protected_gaps"] == [[788, 791]],
        "Unregistered departure span",
    )
    expected = proxy_vertices(grid, station, origin[2], 772, 852)
    removed = {
        PLAZA + k: find_proxy(
            *layer(PLAZA + k), expected[k], 800 if k == "kerb" else 20
        )
        for k in ROLES
    }
    _, apron = nearby(*layer("touge_apron"), outline)
    road = np.concatenate(
        [
            nearby(*layer(k), outline)[1]
            for k in ("road", "paint", "touge_flank", "touge_approach_paint")
            if k in maps
        ]
    )
    flat, metrics = drape(*layer("ground"), outline, apron, road)
    metrics["removed"] = sum(len(a) for a in removed.values())
    return (
        flat,
        grid,
        {
            "schema": "touge.divider-study.v1",
            "project": scene["project"],
            "frame": scene["frame"],
            "archive": scene["archive"],
            "index": sha(index),
            "inputs": depends,
            "removed": removed,
            "measures": metrics,
            "breaks": data["protected_gaps"],
            "flagged": data["flagged_stations"],
            "credit": data["credit"],
            "binary": hashlib.sha256(flat.tobytes()).hexdigest(),
        },
    )


def reviewed_anchors(raw):
    """Reopen the registered survey. Do not accept edited or stale measurements."""
    current = review_median.review(
        ROOT / "routes/skyline.departure.toml", ROOT / "routes", ROOT / "data"
    )
    expected = json.dumps(current, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    _require(expected.encode("utf8") == raw, "Stale or edited survey review")
    return current


def publish(anchor, number, output, proxy=None):
    _require(type(number) is int and 1 <= number <= 9999, "Invalid archive")
    raw = anchor.read_bytes()
    data = reviewed_anchors(raw)
    flat, grid, trial = generate(data, ARCHIVES / "history" / f"b{number}")
    trial["receipt"] = hashlib.sha256(raw).hexdigest()
    if proxy:
        folder = ARCHIVES / "history" / f"b{number}"
        scene = json.loads((folder / "index.json").read_bytes())
        ground = next(m for m in scene["meshes"] if m["name"] == "ground")
        _require(
            trial["index"] == sha(folder / "index.json"), "Archive changed during study"
        )
        trial["paving"] = divider_paving.reviewed(
            json.loads(proxy.read_bytes()),
            scene,
            trial["receipt"],
            *read(folder, ground),
            footprint(data, np.array(scene["origin"])),
        )
        trial["paving"]["audit"] = sha(proxy)
        trial["paving"]["clip"] = repair(grid, folder, scene, trial["paving"])
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as temp:
        blob = Path(temp) / "divider.bin"
        file = Path(temp) / "trial.json"
        blob.write_bytes(flat.tobytes())
        file.write_text(
            json.dumps(
                trial, allow_nan=False, ensure_ascii=False, separators=(",", ":")
            ),
            encoding="utf8",
        )
        for path in (blob, file):
            path.replace(output / path.name)
    return trial["measures"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("anchors", type=Path)
    parser.add_argument("--archive", required=True, type=int)
    parser.add_argument("--proxy", type=Path, help="Optional B38 proxy material review")
    args = parser.parse_args()
    print(
        json.dumps(
            publish(
                args.anchors,
                args.archive,
                ARCHIVES / "divider" / f"b{args.archive}",
                args.proxy,
            ),
            indent=2,
        )
    )

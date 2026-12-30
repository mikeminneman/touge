"""Register the opt-in Minami hillside on a finished dry Skyline stage.

Inputs use local ENU metres, EPSG:6676 east/north and original survey heights.
Registration is separate from ordinary corridor, fringe and low-cover placement.
Only the reviewed static envelopes in the fixed survey register are admissible.
"""

import json
import math
import re
from collections import Counter
from pathlib import Path

from touge.acr import _require
from touge.project import sha

if __package__:
    from . import visual_native as native
else:
    import visual_native as native

SCHEME = "minami-canopy-v1"
REGISTER = "568274c5439dd9838209273b4529cbf0bd38154c285e8dbca5b10a86963d8eba"
# The certificate can be replayed after unrelated geometry updates only if all
# ground patches, ordered camera paths, target, guards and margins still match.
CERTIFICATE = "86e712970c94a912286955ef76dc6656adeacde799854e7965ffecd41deed63c"
WIDE = "acrmg_decor_blackpine03"
NARROW = "acrmg_decor_blackpine06"
COUNTS = {WIDE: 5, NARROW: 11}
BUDGET = 46316
# Nominal catalogue heights, calibrated scale denominators, largest horizontal
# half-axes, and conservative static radial limits over the full union of LODs.
BOUNDS = {WIDE: (15.4, 15.49, 5.0, 7.15), NARROW: (18.4, 18.59, 4.1, 5.81)}
SURFACES = {
    "surface_sha256": native.SURFACE,
    "apron_sha256": native.APRON,
    "gutter_sha256": native.GUTTER,
    "approach_sha256": native.APPROACH,
    "tapered_surface_sha256": native.TAPERED,
}
PLAN_KEYS = {
    "scheme",
    "project",
    "origin",
    "frame",
    "instances",
    "templates",
    "lod0_triangles",
    "parent_sha256",
    "parent_file_sha256",
    "sources",
    "inputs",
    "preview_sha256",
    "surfaces",
    "register_sha256",
    "pins",
    "proof",
    "checks",
}
PIN_KEYS = {"manifest", "report", "stage", "road", "overrides", "ground", "camera"}
ROOT_INPUTS = {
    *native.INPUTS,
    native.CAMERAS,
    "render/touge_grove.glb",
    "render/touge_grove.dds",
}


def _hash(value):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def _register():
    reg = json.loads(Path(__file__).with_name("minami_register.json").read_bytes())
    _require(
        native.digest(reg) == REGISTER
        and reg["scheme"] == SCHEME
        and reg["project"] == "skyline"
        and reg["crs"] == "EPSG:6676"
        and len(reg["cells"]) == 16,
        "Changed Minami survey register",
    )
    return reg


def _profiles(reg):
    rows = []
    origin = reg["origin"]
    for c in reg["cells"]:
        east, north = c["en"]
        x, y = east - origin[0], north - origin[1]
        z = c["display_z"]
        error = z + origin[2] - c["soil"]
        _require(
            c["support"] >= 0.95
            and c["strips"] >= 2
            and c["ground_distance"] <= 2
            and (c["strip_peak"] or c["grid_peak"])
            and abs(error) < 0.25
            and abs(z - c["collision_z"]) < 0.15
            and len(c["crest_profile_m"]) == 16,
            "Insufficient Minami support",
        )
        # The broad alternative is restricted to the registered group with
        # longer upper profiles or insufficient height for the narrower asset.
        factor = math.floor(min(1.3, (c["top"] - error) / 10.2) * 100000) / 100000
        measured = 10.2 * factor
        key = (
            WIDE
            if sum(c["crest_profile_m"]) / 16 >= 2.0 or measured < 18.59 * 0.55
            else NARROW
        )
        top, denominator, axis, radial = BOUNDS[key]
        scale = math.floor(measured / denominator * 100000) / 100000
        guess = [
            x,
            y,
            z - 0.10 - 0.65,
            z - 0.10 + measured + 0.65,
            radial * scale + 0.20,
        ]
        _require(
            c["scale"] == scale and 0.55 <= scale <= 1.3 and c["guard"] == guess,
            "Minami envelope exceeds registered survey",
        )
        rows.append(
            {
                "id": "minami_" + native.digest([SCHEME, key, east, north])[:16],
                "template": key,
                "position": [x, y, z],
                "scale": scale,
                "height": top * scale,
                "radius": axis * scale,
                "guard": guess,
            }
        )
    _require(
        Counter(row["template"] for row in rows) == COUNTS
        and len({v["id"] for v in rows}) == 16,
        "Changed Minami reference distribution",
    )
    return rows


def _checks(row):
    bounds = {
        "display_delta_m": (0, 0.25),
        "collision_delta_m": (0, 0.15),
        "foot_delta_m": (0, 0.098),
        "slope": (0, math.tan(math.radians(25))),
        "pavement_m": (8, 1e4),
        "apron_fixture_m": (8, 1e4),
        "prior_m": (6.51, 1e4),
        "spacing_m": (6.51, 1e4),
        "park_m": (50, 3e4),
        "replay_m": (0, 3e4),
    }
    _require(
        type(row) is dict
        and row.keys() == bounds.keys()
        and all(
            type(row[k]) in (int, float)
            and row[k] < hi
            and (row[k] >= 0 if k.endswith("_delta_m") or k == "slope" else lo < row[k])
            for k, (lo, hi) in bounds.items()
        ),
        "Invalid Minami clearance record",
    )


def read_plan(document):
    """Validate an optional companion without modifying the ordinary parent."""
    _require(
        type(document) is dict
        and set(document) == {"plan", "plan_sha256"}
        and type(document["plan"]) is dict
        and set(document["plan"]) == PLAN_KEYS
        and native.digest(document["plan"]) == document["plan_sha256"],
        "Invalid Minami document",
    )
    body = document["plan"]
    reg = _register()
    _require(
        body["register_sha256"] == REGISTER
        and all(body[k] == reg[k] for k in ("scheme", "project", "origin", "frame"))
        and body["templates"] == COUNTS
        and body["lod0_triangles"] == BUDGET
        and body["sources"] == reg["credits"]
        and native.digest(body["instances"]) == native.digest(_profiles(reg)),
        "Unregistered Minami rows or frame",
    )
    pins = body["pins"]
    surfaces = body["surfaces"]
    inputs = body["inputs"]
    _require(
        type(pins) is dict
        and set(pins) == PIN_KEYS
        and type(inputs) is dict
        and set(inputs) == ROOT_INPUTS
        and pins["stage"] == inputs["stage.json"]
        and pins["camera"] == inputs[native.CAMERAS]
        and type(surfaces) is dict
        and set(SURFACES) - {"tapered_surface_sha256"} <= set(surfaces) <= set(SURFACES)
        and all(
            _hash(v)
            for v in [
                *pins.values(),
                *surfaces.values(),
                *inputs.values(),
                body["parent_file_sha256"],
                body["parent_sha256"],
                body["preview_sha256"],
            ]
        ),
        "Incomplete Minami inputs",
    )
    _checks(body["checks"])
    proof = body["proof"]
    _require(
        type(proof) is dict
        and proof.get("segments") == 12406
        and proof.get("replay") == 16
        and proof.get("patches") == 773
        and proof.get("eyes") == 93
        and proof.get("instances") == 16
        and proof.get("path_points") == 69960
        and proof.get("min_separation_m", 0) > 0.06
        and proof.get("min_boundary_m", 0) > 0.075
        and proof.get("index_sha256") == body["preview_sha256"]
        and proof.get("ground_sha256") == pins["ground"]
        and native.digest(
            {
                k: v
                for k, v in proof.items()
                if k not in {"index_sha256", "ground_sha256"}
            }
        )
        == CERTIFICATE
        and all(_hash(v) for k, v in proof.items() if k.endswith("_sha256")),
        "Incomplete Minami foreground proof",
    )
    return body


# The original 1,417-site rule still applies to all earlier plans. These two
# plans add only ground cover. Each requires a freshly replayed companion.
BRUSH_PARENTS = {
    "015391e5317bda78df97bbe86e3a69858ea7be0e33a540dc3e189a075fe01a50": 16342,
    "ff39cc80227ec90b0d68dd4f54c6337ae8cfb549acabb887f165b206b5f11da7": 9844,
}


def parent_size(stamp):
    return BRUSH_PARENTS.get(stamp, 1417)


def _parent(doc, prepared, index, pins, reg):
    p = native._read_plan(doc, prepared)
    stamp = doc["plan_sha256"]
    checks = p["checks"]
    if stamp in BRUSH_PARENTS:
        checks = checks["original"]
    _require(
        not index["cover"]
        and "ground_cover" not in index["build"]
        and len(index["trees"]) == 3393
        and not index["build"].get("infill")
        and p["preview_sha256"] == pins["index"]
        and p["profile"] == "lean"
        and p.get("site_id") == native.SITE_ID
        and p["tall"] is True
        and p["axes"] == index["axes"] == "ENU"
        and p["targets"] == [reg["target"]]
        and all(reg[k] == p[k] == index[k] for k in ("project", "frame", "origin"))
        and len(p["stand"]["stems"]) == 24
        and p["stand"]["fringe"]["added"] == 15
        and p["stand"]["fringe"]["protected_deg"] == 5
        and p["stand"]["fringe"]["report_sha256"] == pins["report"]
        and len(p["sites"]) == parent_size(stamp)
        and checks["green_banks"],
        "Wrong Minami unplanted control or earlier plan",
    )
    _require(
        all(
            (prepared / path).is_file() == (key in p)
            and (key not in p or sha(prepared / path) == p[key])
            for key, path in SURFACES.items()
        ),
        "Mismatched Minami parent surfaces",
    )
    return p


def _mesh_gap(preview, index, xy, radius):
    """Test full triangle projections, including long building spans and aprons."""
    import numpy as np
    import shapely as sh

    from integrations import verge_sites

    # Only report the nearest gap if omitted faces provably cannot be closer.
    search = 100.0
    buf = float(np.max(radius)) + search
    low, high = xy.min(0) - buf, xy.max(0) + buf
    points = sh.points(xy)
    margin = np.full(len(points), np.inf)
    checked = set()
    for spec in index["meshes"]:
        if spec["kind"] in ("ground", "water", "vista"):
            continue
        vertices, faces = verge_sites._mesh(preview, index, spec["name"])
        checked.add(spec["name"])
        for i in range(0, len(faces), 65536):
            coords = vertices[faces[i : i + 65536], :2]
            crop = (coords.max(1) >= low).all(1) & (coords.min(1) <= high).all(1)
            if not crop.any():
                continue
            hulls = sh.convex_hull(sh.multipoints(coords[crop]))
            tree = sh.STRtree(hulls)
            margin = np.minimum(
                margin, sh.distance(hulls[tree.nearest(points)], points) - radius
            )
    _require(
        {"road", "touge_apron", "touge_gutter"} <= checked
        and np.all(margin > 8.0)
        and np.isfinite(margin).all()
        and margin.min() < search,
        "Minami crown near queue, apron, drains or buildings",
    )
    return float(margin.min())


def _feet(prepared, terrain, xy, reg):
    """Probe the complete contact ring on the two independent height fields."""
    import numpy as np

    from integrations import stage_preview, verge_sites
    from touge import terrain_ir

    angles = np.arange(24) * np.pi / 12
    ring = xy[:, None, :] + 0.18 * np.column_stack([np.cos(angles), np.sin(angles)])
    samples = np.concatenate([xy[:, None, :], ring], axis=1).reshape(-1, 2)

    def local(vertices, faces):
        low, high = samples.min(0) - 0.5, samples.max(0) + 0.5
        parts = []
        for i in range(0, len(faces), 65536):
            group = faces[i : i + 65536]
            points = vertices[group, :2]
            hits = (points.max(1) >= low).all(1) & (points.min(1) <= high).all(1)
            if hits.any():
                parts.append(group[hits])
        _require(parts, "Missing Minami root surface")
        return verge_sites._surface(vertices, np.vstack(parts), samples)

    ground, slope = local(*terrain)
    _, doc, data = terrain_ir._read(prepared)
    v, t = terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS)
    z0 = reg["origin"][2]
    collision, _ = local(stage_preview.local(v, z0), t)
    profile = np.array(
        [[r["display_z"], r["collision_z"], r["soil"]] for r in reg["cells"]]
    )
    _require(
        np.isfinite(ground + collision + slope).all()
        and np.allclose(ground[::25], profile[:, 0], rtol=0, atol=1.0e-7)
        and np.allclose(collision[::25], profile[:, 1], rtol=0, atol=1.0e-7),
        "Stale Minami root or mesh",
    )
    return {
        "display_delta_m": float(abs(ground[::25] + z0 - profile[:, 2]).max()),
        "collision_delta_m": float(abs(ground - collision).max()),
        "foot_delta_m": float(abs(ground.reshape(-1, 25) - ground[::25, None]).max()),
        "slope": float(slope.max()),
    }


def _replay(stage, report, prepared, origin, xy, radius):
    """Prove each static camera and its continuous road-tracking target fan."""
    import numpy as np
    import shapely as sh

    from integrations import utility_camera as cam

    info = stage["validation"]["utility"]["camera"]
    cfg, pin = cam._profile(stage["id"])
    _require(
        info["profile_sha256"] == pin
        and sha(prepared / cam.CAMERAS) == info["plan_sha256"],
        "Wrong Minami camera profile",
    )
    eyes, starts = cam.verify_poses(
        stage, report, cam._read(prepared / cam.CAMERAS), info, cfg
    )
    centres, arc, _ = cam._axis(stage)
    _require(
        len(eyes) == len(starts) == 93
        and np.all(np.diff(starts) > 0)
        and starts[0] <= arc[stage["timing"][0]["gate"]]
        and starts[-1] <= arc[-1],
        "Incomplete Minami replay coverage",
    )
    fans = []
    for eye, a, b in zip(eyes, starts, np.r_[starts[1:], arc[-1]], strict=True):
        seen = np.r_[a, arc[(arc > a) & (arc < b)], b]
        pts = np.r_[eye[None, :], cam._track(centres, arc, seen)]
        fans.append(sh.convex_hull(sh.multipoints(pts[:, [0, 2]] * [1, -1])))
    gap = sh.distance(np.array(fans)[:, None], sh.points(xy)[None, :]) - radius - 2.5
    _require(np.isfinite(gap).all() and np.min(gap) > 0, "Minami replay ray blocked")
    enu = eyes[:, [0, 2, 1]] * [1, -1, 1] - [0, 0, origin[2]]
    return enu, float(np.min(gap))


def generate(manifest, preview, survey, parent, *, routes=Path("routes")):
    """Create a separate opt-in companion for one dry manifest and parent."""
    import numpy as np
    from scipy.spatial import cKDTree

    from integrations import verge_corridor as vc
    from integrations import visual_fringe as vf
    from integrations import visual_planting
    from integrations import visual_woods as woods

    if __package__:
        from . import minami_screen
    else:
        import minami_screen
    reg = _register()
    rows = _profiles(reg)
    prepared, pins = visual_planting._control(manifest, preview, survey)
    preview_file = preview / "index.json"
    index = vc._read(preview_file)
    parent_hash = sha(parent)
    parent_doc = vc._read(parent)
    prev = _parent(parent_doc, prepared, index, pins, reg)
    stage, hashes, _, features, path, axis, origin, grid, terrain = vc._inputs(
        prepared, survey, preview
    )
    vc._register_routes(stage, routes, hashes)
    _require(
        stage["coordinates"]["origin"]["crs"] == reg["crs"]
        and np.array_equal(origin, reg["origin"]),
        "Stale Minami survey frame",
    )
    route = routes / "skyline.toml"
    edits = routes / "skyline.overrides.json"
    report = vc._read(manifest.parent / vc._read(manifest)["report"])
    ground = next(m for m in index["meshes"] if m["name"] == "ground")
    provenance = {
        "manifest": pins["manifest"],
        "report": pins["report"],
        "stage": pins["stage.json"],
        "road": sha(route),
        "overrides": sha(edits),
        "ground": ground["sha256"],
        "camera": sha(prepared / native.CAMERAS),
    }
    overrides = vc._read(edits)
    _require(
        all(
            f"lp/peak/{int(e)}/{int(n)}" not in overrides
            for e, n in (cell["en"] for cell in reg["cells"])
        ),
        "Minami placement overlaps a manual edit",
    )
    xy = np.array([row["position"][:2] for row in rows])
    envelopes = np.array([row["guard"] for row in rows])
    radius = envelopes[:, 4]
    park = vf._park(
        report, vc._table(route)["stage"]["park_footprint_en_m"], xy, radius
    )
    peaks = woods._peak_exclusions(survey, prepared, origin, routes)
    edge, prior = vf._unoccupied(
        stage,
        prepared,
        survey,
        preview,
        index,
        prev,
        origin,
        features,
        axis,
        grid,
        xy,
        radius,
        prev["stand"]["stems"],
        peaks,
    )
    near = cKDTree(xy).query(xy, k=2)[0][:, 1]
    eyes, separation = _replay(stage, report, prepared, origin, xy, radius)
    checks = dict(
        **_feet(prepared, terrain, xy, reg),
        pavement_m=float(edge.min()),
        apron_fixture_m=_mesh_gap(preview, index, xy, radius),
        prior_m=float(prior.min()),
        spacing_m=float(near.min()),
        park_m=float(park.min()),
        replay_m=separation,
    )
    _checks(checks)
    target = np.asarray(reg["target"]) - origin
    proof = minami_screen.verify_screen(preview, index, path, eyes, envelopes, target)
    body = {
        "scheme": SCHEME,
        "project": "skyline",
        "origin": reg["origin"],
        "frame": reg["frame"],
        "instances": rows,
        "templates": COUNTS,
        "lod0_triangles": BUDGET,
        "sources": reg["credits"],
        "parent_file_sha256": parent_hash,
        "parent_sha256": parent_doc["plan_sha256"],
        "preview_sha256": pins["index"],
        "inputs": prev["inputs"],
        "surfaces": {k: prev[k] for k in SURFACES if k in prev},
        "register_sha256": REGISTER,
        "checks": checks,
        "proof": proof,
        "pins": provenance,
    }
    result = {"plan": body, "plan_sha256": native.digest(body)}
    read_plan(result)
    _require(
        visual_planting._control(manifest, preview, survey) == (prepared, pins)
        and sha(parent) == parent_hash
        and sha(route) == provenance["road"]
        and sha(edits) == provenance["overrides"],
        "Changed Minami sources while checking",
    )
    return result


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("manifest", "preview", "survey", "parent"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--routes", type=Path, default=Path("routes"))
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--out", type=Path)
    target.add_argument("--verify", type=Path)
    args = parser.parse_args()
    result = generate(
        args.manifest, args.preview, args.survey, args.parent, routes=args.routes
    )
    if args.out:
        args.out.parent.mkdir(exist_ok=True, parents=True)
        with args.out.open("x", encoding="utf8", newline="\n") as stream:
            json.dump(
                result,
                stream,
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            )
    else:
        saved = json.loads(args.verify.read_bytes())
        read_plan(saved)
        _require(result == saved, "Different Minami registration replay")
    print(sha(args.out or args.verify), result["plan_sha256"], result["plan"]["checks"])


if __name__ == "__main__":
    main()

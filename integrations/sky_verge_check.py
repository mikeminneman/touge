"""Independent terrain, buffer, atlas and camera proof for optional verge detail."""

import hashlib
import json

import numpy as np
import shapely as sh

from integrations import sky_verge as vg
from integrations import sky_verge_camera as cam
from integrations import sky_verge_survey as src
from touge.acr import _require
from touge.project import sha

PIN = "c451bc1f72edf91ab69723471f5a8153d8329f6e76133d4308564050971d5bd7"


def unpack(doc, image):
    _require(
        doc["frame"] == src.gl.FRAME
        and doc["mesh"] == src.gv.MESH
        and doc["slots"] == [1, 12]
        and doc["width"] % 4 == 0
        and doc["pixel_m"] == src.PIXEL
        and doc["nagao_warning"] == vg.WARNING
        and doc["civil_sha256"] == src.gl.MANIFEST
        and doc["sources"] == src.FILES
        and doc["control"] == "bceeb93f22d4a11d"
        and set(doc["stations"]) == set(src.WINDOWS),
        "Wrong scene or warning",
    )
    _require(
        hashlib.sha256(image).hexdigest() == doc["sha256"]
        and len(image) == doc["height"] * doc["width"],
        "Incorrect R8 buffer",
    )
    array = np.frombuffer(image, "u1").reshape(doc["height"], doc["width"])
    seen = np.zeros(array.shape, bool)
    result = {}
    for name, rect in doc["stations"].items():
        x, y = rect["offset_px"]
        w, h = rect["width"], rect["height"]
        _require(
            0 <= x < x + w <= doc["width"]
            and 0 <= y < y + h <= doc["height"]
            and not seen[y : y + h, x : x + w].any(),
            "Overlapping or displaced tile",
        )
        seen[y : y + h, x : x + w] = True
        mask = array[y : y + h, x : x + w]
        _require(
            not np.any(mask == 128)
            and hashlib.sha256(mask.tobytes()).hexdigest() == rect["sha256"],
            "Unexpected tile bytes",
        )
        result[name] = mask
    _require(not array[~seen].any(), "Nonzero padding")
    return result


def terrain(idx, shape):
    faces = []
    for _, pts, indices in src.triangles(idx, shape.bounds, {1, 12}):
        faces.extend(sh.polygons(pts["xyz"][indices, :2]))
    surface = sh.union_all(faces)
    _require(
        len(faces) > 0 and surface.covers(shape),
        "Pixel extends beyond displayed terrain",
    )
    return len(faces)


def hollow(points, d):
    xy = d["xy"][points]
    corners = (
        xy[:, None]
        + src.PIXEL * np.array([[-0.5, -0.5], [-0.5, 0.5], [0.5, -0.5], [0.5, 0.5]])
    ).reshape(-1, 2)
    near, sight, report = src.start.hollow(corners)
    mark = src.art_boundary.station(
        np.c_[corners, np.repeat(d["plane"][points, 2], 4)], src.ac.path()
    )
    t = np.interp(
        mark.guide, *np.asarray(json.loads(src.start.TIMING.read_bytes())["samples"]).T
    )
    inside, clear = src.start.limits(t, 0, near, sight)
    _require(inside.all() and clear.all(), "Hollow buffer breached")
    return {
        "corners": len(t),
        "min_hull_m": sight.min() + 1.8,
        "min_point_m": near.min(),
        "min_station_offset_m": abs(t - 21).min(),
        "timed_m": [t.min(), t.max()],
        "returns": report,
    }


def check_support(name, doc, mask, d, groups):
    rect = doc["stations"][name]
    codes = mask[d["valid"]]
    _require(
        not mask[~d["valid"]].any()
        and np.array_equal(rect["origin_xy"], d["origin"])
        and np.array_equal(rect["axis_xy"], d["axis"][0]),
        "Tile registration changed",
    )
    # East first, north second. Test the entire decoded rectangle against the
    # recorded row order and gridded sample points.
    lookup = np.floor((d["xy"] - rect["origin_xy"]) / doc["pixel_m"]).astype(int)
    _require(
        np.array_equal(lookup, np.column_stack(np.nonzero(d["valid"]))[:, ::-1]),
        "Misaligned verge samples",
    )
    live = codes > 0
    blocked, held = vg.restrictions(name, d, groups)
    fits, green, muted = vg.evidence(d)
    _require(
        live.any()
        and not (live & (blocked | d["parking"] | ~fits | ~vg.warning_clear(d))).any(),
        "Unsupported terrain treatment",
    )
    _require(
        not ((codes > 128) & (~green | held)).any()
        and not ((codes < 128) & live & ~muted).any(),
        "Unsupported cover class",
    )
    _require(
        int((codes > 128).sum()) == rect["tip_cells"]
        and int(((codes < 128) & live).sum()) == rect["neutral_cells"],
        "Changed coverage",
    )
    return codes, held


def footprint(shape, tips, groups):
    closest = {}
    for kind, tree in groups.items():
        poly = tips if kind == "turnout" else shape
        index = tree.nearest(poly)
        if index is None:
            continue
        gap = tree.geometries[index].distance(poly)
        _require(
            gap >= (2 if kind in ("event", "gantry", "parking") else vg.PADDING),
            "Clipped civil " + kind,
        )
        closest[kind] = gap
    return closest


def projection(view, d, codes):
    ids, front = cam.gather(view, d)
    select = (ids >= 0) & front
    i = ids[select]
    valid = vg.warning_clear(d)[i]
    total = len(i)
    _require(total > 0, "Empty camera sample")
    uv = d["uv"][i]
    active = codes[i] > 0
    return {
        "size": view["size"].tolist(),
        "eye": view["eye"].tolist(),
        "samples": total,
        "changed": int(active.sum()),
        "clear_of_hollow": int(valid.sum()),
        "tips": int((codes[i] > 128).sum()),
        "field_zero": int((d["field"][i, 0] < 0.001).sum()),
        "field_median": np.median(d["field"][i, 0]),
        "nearest_forward_m": uv[active, 0].min() if active.any() else None,
        "coverage": float(active.mean()),
        "mean_effective_weight": np.mean((codes[i] % 128) / 127),
    }


def replay(folder=vg.HOME):
    info = json.loads(src.gv.checked(folder / "verge.json", PIN))
    tiles = unpack(info, (folder / info["file"]).read_bytes())
    idx, _, pads = src.registered()
    groups = vg.holds()
    result = {"source": PIN, "atlas": info["sha256"], "stations": {}}
    for name, mask in tiles.items():
        d = vg.checked(name)
        codes, held = check_support(name, info, mask, d, groups)
        footprint_shape = src.parking.pixels(mask > 0, d["origin"])
        tips = src.parking.pixels(mask > 128, d["origin"])
        _require(
            footprint_shape.is_valid
            and abs(footprint_shape.area - np.count_nonzero(codes) * src.PIXEL**2)
            < 0.000001,
            "R8 footprint mismatch",
        )
        for area in pads["areas"]:
            panel = np.frombuffer(src.packet(area["packet"]), "u1").reshape(
                *area["size"][::-1]
            )
            _require(
                footprint_shape.disjoint(src.parking.pixels(panel > 0, area["origin"])),
                "Touched plaza overlay",
            )
        view = cam.capture(idx, name)
        live = codes > 0
        lp = d["lp"][live]
        station = {
            "terrain_faces_examined": terrain(idx, footprint_shape),
            "coverage_m2": round(footprint_shape.area, 2),
            "tips_m2": round(tips.area, 2),
            "neutral_inside_turnout_m2": round(
                np.count_nonzero(live & held) * src.PIXEL**2, 2
            ),
            "min_civil_m": footprint(footprint_shape, tips, groups),
            "p95_abs_dz_m": np.quantile(abs(lp[:, 6] - d["plane"][live, 2]), 0.95),
            "max_abs_dz_m": abs(lp[:, 6] - d["plane"][live, 2]).max(),
            "max_nearest_m": lp[:, 0].max(),
            "max_local_rms_m": lp[:, 7].max(),
            "camera": projection(view, d, codes),
        }
        if name == "nagao":
            station["hollow"] = hollow(live, d)
        result["stations"][name] = station
        print(name, station["camera"], flush=True)
    return result


if __name__ == "__main__":
    result = replay()
    outfile = vg.HOME / "proof.json"
    with outfile.open("x", encoding="utf8", newline="\n") as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write("\n")
    print(sha(outfile))

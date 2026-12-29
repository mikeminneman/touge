"""Map guide metres to elapsed distance on a registered Skyline stage, offline.

Re-run against a local paths.json and matching --archive number. The default
destination is the private dashboard. Use --output for an isolated rehearsal.
The interpolation bound measures the encoded model, not survey accuracy.
"""

import argparse
import hashlib
import itertools
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from touge import acr, project, terrain_ir, width
from touge.acr import _require

SCHEMA = "touge.skyline-timing.v1"
LIMIT_M = 0.01
SITE = Path("site/generated/projects/skyline")


def gate_signature(stage):
    """Identify the same timing layout independently of its scenery."""
    payload = [
        stage[k]
        for k in ("length_m", "total_distance_m", "centreline", "gates", "timing")
    ]
    payload.append(stage["validation"]["gate_rows"])
    data = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode("utf8")).hexdigest()


def _read(path):
    return json.loads(path.read_bytes())


def _axis(values):
    return (
        values.ndim == 1
        and len(values) >= 2
        and values[0] == 0
        and np.isfinite(values).all()
        and np.all(np.diff(values) > 0)
    )


def _samples(guide, timed, required):
    """Keep each gate and split intervals at the worst error until bounded."""
    _require(
        _axis(guide)
        and guide.shape == timed.shape
        and np.isfinite(timed).all()
        and np.all(np.diff(timed) > 0),
        "Expected increasing guide and clock distances",
    )
    keep = np.zeros(len(guide), bool)
    keep[required] = True
    keep[[0, -1]] = True
    keys = np.flatnonzero(keep)
    stack = list(itertools.pairwise(keys))
    while stack:
        a, b = stack.pop()
        if b - a <= 1:
            continue
        interior = slice(a + 1, b)
        predicted = np.interp(guide[interior], guide[[a, b]], timed[[a, b]])
        error = abs(predicted - timed[interior])
        k = error.argmax()
        if error[k] > LIMIT_M:
            mid = a + 1 + k
            keep[mid] = True
            stack.extend([(a, mid), (mid, b)])
    maximum = float(np.max(abs(np.interp(guide, guide[keep], timed[keep]) - timed)))
    _require(maximum <= LIMIT_M, "Excess timing interpolation residual")
    return np.column_stack([guide[keep], timed[keep]]).tolist(), maximum


def _gates(stage, mesh, prepared):
    """Recreate the horizontal centreline distance used by the IR exporter."""
    meta = stage["validation"]
    gates = stage["gates"]
    rows = np.asarray(meta["gate_rows"])
    columns = meta["columns"]
    line, origin = mesh["centerline"], mesh["origin"]
    vertices = mesh["vertices"]
    n = len(line)
    _require(
        stage["schema"] == "acrxs/stage-ir"
        and stage["version"] == 2
        and stage["id"] == "skyline"
        and stage["direction"] == "forwards"
        and stage["track_type"] == "point_to_point"
        and stage["collision"]["file"] == "collision.glb"
        and type(columns) is int
        and columns >= 2
        and line.shape == (n, 3)
        and n >= 6
        and np.isfinite(line).all()
        and origin.shape == (3,)
        and np.isfinite(origin).all()
        and vertices.shape == (n * columns, 3)
        and np.isfinite(vertices).all()
        and mesh["widths"].shape == (n,)
        and rows.shape == (len(gates),)
        and len(gates) >= 6
        and rows.dtype.kind in "iu"
        and rows[0] == 0
        and rows[-1] == n - 1
        and np.all(rows[1:] > rows[:-1]),
        "Invalid Skyline stage or gate rows",
    )
    coords = stage["coordinates"]
    ref = coords["origin"]
    _require(
        coords["axes"] == "x east, y up, z south (metres)"
        and coords["frame"] == "Projected offsets, absolute survey elevation"
        and ref["crs"] == "EPSG:6676"
        and np.array_equal(origin[:2], [ref["easting"], ref["northing"]]),
        "Mismatched stage frame",
    )
    grid = vertices.reshape(n, columns, 3)
    middle = (grid[:, (columns - 1) // 2] + grid[:, columns // 2]) / 2
    _require(
        np.allclose(middle, line, atol=0.001, rtol=0)
        and np.array_equal(
            acr._ir(vertices, origin[2]).astype("<f4"), prepared[: len(vertices)]
        )
        and acr._position_digest(prepared[: len(vertices)]) == meta["position_sha256"],
        "Prepared collision grid differs from survey mesh",
    )
    distance = np.r_[
        0.0, np.cumsum(np.linalg.norm(np.diff(line[:, :2], axis=0), axis=1))
    ]
    centre = acr._ir(line, origin[2])
    edges = acr._ir(grid[rows][:, [0, -1]], origin[2])
    _require(
        _axis(distance)
        and np.array_equal(centre[rows], stage["centreline"])
        and np.array_equal(centre[rows], [g["crossing"] for g in gates])
        and np.array_equal(edges[:, 0], [g["right"] for g in gates])
        and np.array_equal(edges[:, 1], [g["left"] for g in gates])
        and np.array_equal(mesh["widths"][rows], [g["width"] for g in gates])
        and all(type(g["id"]) is int and g["id"] == i for i, g in enumerate(gates))
        and np.allclose(
            distance[rows], [g["distance"] for g in gates], rtol=0, atol=1e-7
        )
        and abs(stage["total_distance_m"] - distance[-1]) <= 1e-7,
        "Gate order, distance or position differs from export",
    )
    return rows, distance


def _clocks(stage, rows, station, guide, line):
    markers = stage["timing"]
    gates = stage["gates"]
    _require(
        [m["type"] for m in markers] == ["start", "time", "time", "finish"],
        "Expected start, two splits and finish",
    )
    start = markers[0]["distance"]
    forward = acr._ir(np.gradient(line, axis=0), 0.0)
    forward[:, 1] = 0.0
    forward /= np.linalg.norm(forward, axis=1)[:, None]
    clocks = []
    for i, m in enumerate(markers):
        key = m["gate"]
        _require(
            type(key) is int
            and 0 < key < len(gates) - 1
            and (not i or key > markers[i - 1]["gate"]),
            "Invalid clock gate order",
        )
        gate = gates[key]
        _require(
            type(m["split_id"]) is int
            and m["split_id"] == i
            and m["distance"] == gate["distance"]
            and m["distance_from_start"] == gate["distance"] - start
            and m["position"] == gate["crossing"]
            and np.asarray(m["forward"]).shape == (3,)
            and np.allclose(m["forward"], forward[rows[key]], rtol=0, atol=1e-10)
            and m["left"] == gate["left"]
            and m["right"] == gate["right"],
            "Clock no longer matches its gate",
        )
        row = rows[key]
        clocks.append(
            {
                "type": m["type"],
                "gate": key,
                "guide_m": float(guide[row]),
                "gate_m": m["distance"],
                "ride_m": float(station[row]),
                "timed_m": m["distance_from_start"],
            }
        )
    _require(
        stage["length_m"] == clocks[-1]["timed_m"],
        "Timed length differs from finish clock",
    )
    return clocks


def _ride(ride, index, frame, origin, guide, station, line):
    """The dashboard stores rounded path rows in survey stripe and guide units."""
    path = np.asarray(ride["path"], dtype=float)
    _require(
        ride["project"] == index["project"] == "skyline"
        and ride["guide"] == "skylines"
        and ride["frame"] == index["frame"] == frame
        and np.array_equal(ride["origin"], origin)
        and np.array_equal(index["origin"], origin)
        and path.ndim == 2
        and path.shape[1] == 8
        and np.isfinite(path).all()
        and _axis(path[:, 0])
        and _axis(path[:, 7]),
        "Stale ride or archive frame",
    )
    sampled = np.rint(np.interp(path[:, 0], station, np.arange(len(station)))).astype(
        int
    )
    _require(
        sampled[-1] == len(station) - 1
        and np.all(np.diff(sampled) > 0)
        and np.array_equal(
            path[:, [0, 1, 2, 3, 7]],
            np.column_stack([station[sampled], line[sampled], guide[sampled]]).round(5),
        ),
        "Viewer stations or positions differ from the mesh",
    )


def _mapping(stage, mesh, road, prepared, ride, index):
    station, arc, s = mesh["station"], road["arc"], road["s"]
    rows, distance = _gates(stage, mesh, prepared)
    _require(
        _axis(station)
        and _axis(arc)
        and _axis(s)
        and arc.shape == s.shape
        and len(station) == len(distance)
        and station[-1] == arc[-1],
        "Guide and survey station axes do not cover the mesh",
    )
    guide = np.interp(station, arc, s)
    _ride(
        ride,
        index,
        width.frame_id(road),
        mesh["origin"],
        guide,
        station,
        mesh["centerline"],
    )
    clocks = _clocks(stage, rows, station, guide, mesh["centerline"])
    # Include all breakpoints of both piecewise-linear maps before thinning.
    knots = np.union1d(station, arc)
    gate_knots = np.searchsorted(knots, station[rows])
    along = np.interp(knots, station, distance)
    along[gate_knots] = [g["distance"] for g in stage["gates"]]
    samples, error = _samples(
        np.interp(knots, arc, s), along - clocks[0]["gate_m"], gate_knots
    )
    return {
        "schema": SCHEMA,
        "project": "skyline",
        "guide": "skylines",
        "frame": ride["frame"],
        "gates": gate_signature(stage),
        "length_m": stage["length_m"],
        "total_distance_m": stage["total_distance_m"],
        "guide_length_m": float(s[-1]),
        "clocks": clocks,
        "samples": samples,
        "max_error_m": error,
    }


def timing(manifest, archive, root=Path(".")):
    """Bind the generated road, prepared collision and selected archived preview."""
    _require(type(archive) is int and 0 < archive < 10000, "Invalid archive number")
    run = _read(manifest)
    _require(run["id"] == "TougeSkylinePilot", "Expected a Skyline manifest")
    prepared = manifest.parent / run["prepared"]
    data = root / "data/processed/skyline"
    base = root / "build/skyline/stage"
    preview = root / SITE / "history" / f"b{archive}" / "index.json"
    ride = root / SITE / "ride/index.json"
    index = _read(preview)
    record = _read(data / "generation.json")
    _require(
        record["project"] == "skyline"
        and record["guide"] == "skylines.geojson"
        and type(index["archive"]) is int
        and index["archive"] == archive
        and record["frame"] == index["frame"]
        and record["inputs_sha256"]["skylines.geojson"]
        == project.sha(root / "routes/skylines.geojson"),
        "Archive, guide or generation register mismatch",
    )
    hashes = {}
    for path in (
        data / "mesh.npz",
        data / "road.npz",
        base / "stage.json",
        base / "collision.glb",
    ):
        key = path.relative_to(root).as_posix()
        digest = project.sha(path)
        _require(digest == record["artifacts_sha256"][key], "Stale generated " + key)
        if path.parent == data:
            _require(
                digest == index["hashes"][path.name], "Stale archived " + path.name
            )
        hashes[key] = digest
    for key, path in [
        ("report", manifest.parent / run["report"]),
        ("stage.json", prepared / "stage.json"),
        ("collision.glb", prepared / "collision.glb"),
    ]:
        hashes[key] = project.sha(path)
        _require(hashes[key] == index["hashes"][key], "Archive mismatch for " + key)
    stage, doc, raw = terrain_ir._read(prepared)
    original = _read(base / "stage.json")
    _require(
        gate_signature(original) == gate_signature(stage)
        and stage["length_m"] == index["length"]
        and original["validation"]["position_sha256"]
        == stage["validation"]["position_sha256"],
        "Prepared timing differs from generated stage",
    )
    vertices, _ = terrain_ir._arrays(doc, raw, 0, acr.CODE)
    with np.load(data / "mesh.npz") as mesh, np.load(data / "road.npz") as road:
        result = _mapping(stage, mesh, road, vertices, _read(ride), index)
    return {
        **result,
        "archive": archive,
        "collision_sha256": hashes["collision.glb"],
        "stage_sha256": hashes["stage.json"],
        "hashes": {
            **hashes,
            "guide": record["inputs_sha256"]["skylines.geojson"],
            "ride": project.sha(ride),
            "preview": project.sha(preview),
            "generation": project.sha(data / "generation.json"),
            "manifest": project.sha(manifest),
        },
        "credit": " · ".join(acr.HAKONE_CREDITS),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="Local reviewed paths.json")
    parser.add_argument("--archive", type=int, required=True)
    parser.add_argument("--output", type=Path, default=SITE / "timing.json")
    args = parser.parse_args()
    out = args.output
    _require(
        out.suffix.lower() == ".json"
        and not out.is_symlink()
        and not any(
            out.resolve().is_relative_to(folder.resolve())
            for folder in (
                Path("build"),
                Path("data"),
                Path("routes"),
                SITE / "history",
                SITE / "ride",
                SITE / "stage",
            )
        )
        and (
            not out.exists()
            or (
                out.resolve() == (SITE / "timing.json").resolve()
                and _read(out).get("schema") == SCHEMA
            )
        ),
        "Use the local timing feed or a fresh JSON path",
    )
    report = timing(args.manifest, args.archive)
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        target = Path(tmp) / out.name
        target.write_text(
            json.dumps(
                report, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            )
            + "\n",
            encoding="utf8",
            newline="\n",
        )
        target.replace(out)


if __name__ == "__main__":
    main()

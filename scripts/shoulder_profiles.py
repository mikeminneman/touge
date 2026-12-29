"""Write matched, local Skyline shoulder cross-sections from two checked builds."""

import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from scipy.spatial import cKDTree

from touge import acr, terrain_guard, terrain_ir
from touge.acr import _require
from touge.project import sha
from touge.terrain import perimeter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from integrations import apron
    from scripts import compare_stages
finally:
    sys.path.pop(0)

SITE = ROOT / "site/generated/projects/skyline"
SURVEY = ROOT / "data/processed/skyline"
OFFSETS = np.arange(5, 250, 10) / 100
SIDES = ("right", "left")
# Zero-based full grid row, side index, offset index, guide registration in m.
CASES = (
    ("bank", 34850, 1, 2, 6966.2293),
    ("drop-a", 49713, 0, 1, 9947.5366),
    ("drop-b", 49714, 0, 1, 9947.7368),
    ("north", 28006, 1, 3, 5597.0745),
    ("south", 31539, 1, 3, 6305.2293),
)


def read(path):
    return json.loads(path.read_bytes())


def registered(a, b, ride, archives, source):
    pair = (a, b)
    _require(
        [x["archive"] for x in pair] == [18, 19]
        and [x["recipe"].get("terrain_guard") for x in pair] == [False, True]
        and all(x["cost_receipt"] for x in pair)
        and all(
            a["controls"][k] == b["controls"][k]
            for k in ("collision", "route", "survey_grid")
        )
        and ride["project"] == "skyline"
        and ride["frame"],
        "Expected the paired Skyline B18 and B19 driving mesh",
    )
    for n, (x, archive) in enumerate(zip(pair, archives, strict=True), 18):
        _require(
            archive["archive"] == n
            and archive["frame"] == ride["frame"]
            and archive["origin"] == ride["origin"]
            and archive["project"] == ride["project"]
            and archive["hashes"]["report"] == x["registration"]["report"]
            and archive["hashes"]["render/touge_surface.glb"]
            == x["controls"]["compact_surface"]
            and all(
                archive["hashes"][k + ".npz"]
                == x["registration"]["source_" + k]
                == source[k]
                for k in ("mesh", "road")
            ),
            "Unregistered survey or archive",
        )


def query_grid(grid):
    """Same right/left order and 25 offsets as terrain_guard.corridor."""
    rim = grid[:, [0, -1], ::2].astype(float)
    normal = rim[:, 1] - rim[:, 0]
    width = np.linalg.norm(normal, axis=1)
    _require(np.all(width > 0), "Collapsed road section")
    rays = (normal / width[:, None])[:, None, None] * np.array([-1, 1])[
        None, :, None, None
    ]
    return (rim[:, :, None] + rays * OFFSETS[None, None, :, None]).reshape(-1, 2)


def measure(grid, source, displays):
    query = query_grid(grid)
    tree = cKDTree(perimeter(grid)[:, ::2])
    heights = []
    for points, faces in (source, *displays):
        z = terrain_guard._planes(points, faces, tree, query)
        _require(np.isfinite(z).all(), "Missing paired shoulder probes")
        heights.append(z.reshape(len(grid), 2, len(OFFSETS)))
    return heights


def summary(delta):
    error = np.abs(delta)
    peak = tuple(map(int, np.unravel_index(np.argmax(error), error.shape)))
    return {
        "over10": int((error > 0.10).sum()),
        "over20": int((error > 0.20).sum()),
        "p99": round(float(np.percentile(error, 99) * 100), 3),
        "worst": round(float(error.max() * 100), 3),
    }, peak


def profiles(grid, station, flags, heights, cases=CASES):
    collision, control, refined = heights
    _require(
        all(
            z.shape == (len(grid), 2, len(OFFSETS)) and np.isfinite(z).all()
            for z in heights
        )
        and len(station) == len(flags) == len(grid)
        and np.all(np.diff(station) > 0),
        "Unpaired shoulder samples",
    )
    old, first = summary(control - collision)
    new, last = summary(refined - collision)
    scenes = [
        ("before", *first, station[first[0]]),
        ("after", *last, station[last[0]]),
        *cases,
    ]
    sections = []
    for name, row, side, probe, expected in scenes:
        _require(abs(station[row] - expected) < 0.002, "Stale profile station")
        rim = grid[row, (0, -1)[side], 1]
        lines = [np.round((z[row, side] - rim) * 100, 3).tolist() for z in heights]
        sections.append(
            {
                "id": name,
                "row": row,
                "side": SIDES[side],
                "probe": probe,
                "guide": round(float(station[row]), 4),
                "widthReview": bool(flags[row]),
                "heightCm": lines,
            }
        )
    return {
        "before": old,
        "after": new,
        "probes": collision.size,
        "offsetCm": np.rint(OFFSETS * 100).astype(int).tolist(),
        "sections": sections,
    }


def generate(before, after):
    a, b = [compare_stages.inspect(x) for x in (before, after)]
    ride = read(SITE / "ride/index.json")
    archives = [read(SITE / f"history/b{n}/index.json") for n in (18, 19)]
    registered(
        a, b, ride, archives, {k: sha(SURVEY / (k + ".npz")) for k in ("mesh", "road")}
    )
    folders = [x.parent / read(x)["prepared"] for x in (before, after)]
    stage, doc, raw = terrain_ir._read(folders[0])
    validation = stage["validation"]
    rows = validation["gate_rows"][-1] + 1
    cols = validation["columns"]
    vertices, _ = terrain_ir._arrays(doc, raw, 0, acr.CODE)
    grid = vertices[: rows * cols].reshape(rows, cols, 3)
    with np.load(SURVEY / "mesh.npz") as mesh, np.load(SURVEY / "road.npz") as road:
        anchor = mesh["origin"]
        _require(
            np.allclose(anchor, ride["origin"], atol=1e-5, rtol=0)
            and acr._position_digest(acr._ir(mesh["vertices"], anchor[2]))
            == acr._position_digest(grid)
            == validation["position_sha256"],
            "Survey grid does not register to collision",
        )
        station = np.interp(mesh["station"], road["arc"], road["s"])
        flags = road["flags"][np.searchsorted(road["s"], station)]
    source = terrain_ir._arrays(doc, raw, 1, terrain_ir.GRASS)
    displays = [
        apron.surface(folder, read(folder / "stage.json"))[:2] for folder in folders
    ]
    data = profiles(grid, station, flags, measure(grid, source, displays))
    return {
        "schema": "touge/shoulders/1",
        "builds": [18, 19],
        "frame": ride["frame"],
        "reports": [x["registration"]["report"] for x in (a, b)],
        "collision": a["controls"]["collision"],
        "surfaces": [x["controls"]["compact_surface"] for x in (a, b)],
        **data,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path, help="B18 paths.json")
    parser.add_argument("after", type=Path, help="B19 paths.json")
    args = parser.parse_args()
    data = generate(args.before, args.after)
    dest = SITE / "shoulders/b19.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as temp:
        path = Path(temp) / dest.name
        path.write_text(
            json.dumps(data, allow_nan=False, separators=(",", ":")) + "\n",
            encoding="utf8",
        )
        path.replace(dest)
    print(data["probes"], "paired probes", data["before"], "to", data["after"])


if __name__ == "__main__":
    main()

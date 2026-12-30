"""Compare opaque bamboo GLB projections in an identical 2.0 x 1.7 m window.

Example from the repository root:
    uv run --frozen python scripts/brush_density.py FIRST.glb THICKET.glb

Twelve orthographic directions at 15 degree intervals span the distinct half
turn. Opposite views mirror these opaque masks and give the same fill. The
horizontal axis is perpendicular to a heading clockwise from north, z is up.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import trimesh

BANDS = {
    "overall": (0, 1.70),
    "lower": (0.15, 0.55),
    "middle": (0.55, 1.20),
    "top": (1.20, 1.70),
}


def silhouette(xy, faces, width, height):
    """Union of all opaque triangle spans at pixel centres. No backface culling."""
    # Half-open intervals on both axes avoid inflating very thin stems and
    # prevent double counting shared edges. Superseded spans stay opaque.
    delta = np.zeros((height, width + 1), dtype=np.int32)
    for start in range(0, len(faces), 512):
        tri = xy[faces[start : start + 512]]
        tri = np.take_along_axis(tri, tri[:, :, 1].argsort(axis=1)[:, :, None], axis=1)
        lo, hi = np.ceil(tri[:, [0, 2], 1] - 0.5).clip(0, height).astype(int).T
        count = hi - lo
        i = np.repeat(np.arange(len(tri)), count)
        if not len(i):
            continue
        row = np.arange(len(i)) + (lo - count.cumsum() + count)[i]
        y = row + 0.5
        # Intersect the long edge and the applicable one of the two short edges.
        part = (y >= tri[i, 1, 1]).astype(int)

        def hit(a, b, tri=tri, i=i, y=y):
            x0, y0 = tri[i, a].T
            x1, y1 = tri[i, b].T
            return (
                np.ceil(x0 + (y - y0) * (x1 - x0) / (y1 - y0) - 0.5)
                .clip(0, width)
                .astype(int)
            )

        a, b = hit(0, 2), hit(part, part + 1)
        np.add.at(delta, (row, np.minimum(a, b)), 1)
        np.add.at(delta, (row, np.maximum(a, b)), -1)
    return delta[:, :width].cumsum(axis=1, dtype=np.int32) > 0


def measure(path, ppm=600):
    model = trimesh.load(path, force="scene", process=False).to_geometry()
    vertices = np.asarray(model.vertices, dtype=np.float64)
    if not len(model.faces) or not np.isfinite(vertices).all():
        raise ValueError(f"Invalid triangle model {path}")
    east, up, minus_north = vertices.T
    north = -minus_north
    rows = []
    for deg in range(0, 180, 15):
        a = np.radians(deg)
        across = east * np.cos(a) - north * np.sin(a)
        screen = np.column_stack([across + 1, up]) * ppm
        mask = silhouette(screen, model.faces, 2 * ppm, round(1.7 * ppm))
        fill = {
            key: float(mask[round(z0 * ppm) : round(z1 * ppm)].mean()) * 100
            for key, (z0, z1) in BANDS.items()
        }
        rows.append(
            {
                "degrees": deg,
                **fill,
                "clipped": bool(
                    abs(across).max() > 1 or up.min() < 0 or up.max() > 1.7
                ),
            }
        )
    summary = {
        key: {
            stat: round(float(fn([r[key] for r in rows])), 3)
            for stat, fn in (("mean", np.mean), ("min", np.min), ("max", np.max))
        }
        for key in BANDS
    }
    return {
        "source": str(path),
        "triangles": len(model.faces),
        "ppm": ppm,
        "clipped_views": sum(r["clipped"] for r in rows),
        "fill_percent": summary,
        "views": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument(
        "--ppm", type=int, default=600, help="Pixels per metre, multiple of 20"
    )
    parser.add_argument(
        "--json", action="store_true", help="Include individual projections"
    )
    args = parser.parse_args()
    if args.ppm <= 0 or args.ppm % 20:
        parser.error("Use a positive multiple of 20 pixels per metre")
    files = args.files
    result = [
        measure(path, args.ppm) for path in dict.fromkeys(p.resolve() for p in files)
    ]
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for row in result:
            print(
                row["source"],
                row["triangles"],
                "triangles,",
                row["clipped_views"],
                "clipped views",
            )
            for band, stats in row["fill_percent"].items():
                print(
                    f"  {band:8}: {stats['mean']:6.2f}%   ({stats['min']:.2f} to {stats['max']:.2f}%)"
                )

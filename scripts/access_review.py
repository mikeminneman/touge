"""Export a local junction review. Use measured faces from one verified access pass."""

import argparse
import json
from pathlib import Path

import numpy as np
import shapely as sh

from integrations import apron, apron_review, landing_mobile, slip_road
from touge import project
from touge.acr import _require


def outlines(area):
    """Even-odd rings in local metres, including any excluded interiors."""
    return [
        [
            np.round(np.asarray(r.coords), 3).tolist()
            for r in [part.exterior, *part.interiors]
        ]
        for part in sh.get_parts(area)
        if part.geom_type == "Polygon" and not part.is_empty
    ]


def review(prepared, folder):
    stage = json.loads((prepared / "stage.json").read_bytes())
    record = slip_road.verify(prepared)
    cfg, _, _, origin, at, axes, kerb, _ = slip_road._registered(stage, folder)
    pts, faces, paved = apron.read_surface(prepared)
    old = set(paved)
    observed = landing_mobile.surface(
        folder, cfg, at * [1, -1] + origin, axes * [1, -1]
    )
    data = []
    for section, setup in zip(record["sections"], cfg["section"], strict=True):
        pairs = [(i, k) for k, row in section["groups"].items() for i in row["faces"]]
        triangles = pts[faces[[i for i, k in pairs]]]
        order = np.lexsort(triangles.reshape(-1, 9).T[::-1])
        t = triangles[order].astype(float)
        local = np.concatenate([(t[:, :, ::2] - at) @ axes.T, t[:, :, 1:2]], axis=2)
        codes, distance, error = landing_mobile.check(local, observed)
        _require(
            apron_review._hash(codes) == setup["mobile_sha256"],
            "Wrong mobile registration",
        )
        entries = []
        for index, src in enumerate(order):
            face, role = pairs[src]
            old.discard(face)
            coords = local[index, :, :2].round(4).ravel().tolist()
            entries.append(
                [
                    role,
                    int(codes[index]),
                    round(float(distance[index] * 1000), 1),
                    round(float(error[index] * 1000), 1) if codes[index] else None,
                    *coords,
                ]
            )
        data.append(
            {
                "name": section["name"],
                "area": round(section["added_m2"], 2),
                "ceiling": round(section["max_contact_error_m"] * 1000, 2),
                "faces": entries,
            }
        )
    frame = sh.box(-28, -8, 18, 47)
    paved_xy = (pts[faces[sorted(old)]][:, :, ::2] - at) @ axes.T
    mask = ((paved_xy.max(1) > [-28, -8]) & (paved_xy.min(1) < [18, 47])).all(1)
    asphalt = sh.coverage_union_all(sh.polygons(paved_xy[mask])).intersection(frame)
    grid = apron.surface(prepared, stage)[2]
    carriage = sh.Polygon((apron.perimeter(grid)[:, ::2] - at) @ axes.T).intersection(
        frame
    )
    return {
        "frame": cfg["frame"],
        "station": cfg["station_m"],
        "source": record["credit"],
        "digest": project.sha(prepared / "render/touge_apron.json"),
        "warning": record["warning"],
        "road": outlines(carriage),
        "prior": outlines(asphalt),
        "island": outlines(kerb),
        "sections": data,
        "origin": (at * [1, -1] + origin).tolist(),
        "axes": (axes * [1, -1]).tolist(),
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("prepared", type=Path)
    cli.add_argument("--survey", type=Path, default=Path("data/processed/skyline"))
    cli.add_argument(
        "--out", type=Path, default=Path("site/generated/projects/skyline/access.json")
    )
    args = cli.parse_args()
    out = review(args.prepared, args.survey)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(out, ensure_ascii=False, allow_nan=False, separators=(",", ":")),
        encoding="utf8",
    )
    print(out["digest"], sum(len(s["faces"]) for s in out["sections"]), "candidates")


if __name__ == "__main__":
    main()

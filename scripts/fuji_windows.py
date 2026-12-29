"""Pack local drive-by visibility samples into an immutable, archive-bound study."""

import argparse
import csv
import json
import re
from pathlib import Path

from touge.acr import _require
from touge.project import sha

EYES = ("centre", "low-left", "low-right")


def read_rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def samples(rows, eye, length):
    result = {}
    for row in rows:
        m = int(row["guide_m"])
        key = (row["direction"], m)
        n, f, s, v, t = (
            int(row[q])
            for q in ("cap", "framed", "solid_clear", "survey_clear", "trial_clear")
        )
        _require(
            row["eye"] == eye
            and key not in result
            and key[0] in ("N", "S")
            and 0 <= m <= length
            and 0 <= t <= v <= s <= f <= n
            and n > 0,
            "Invalid or duplicate visibility sample",
        )
        # The marker follows the rendered summit, independent of the fraction
        # visible lower down. Only the original inventory is actually drawn.
        seen = row["mesh_result"] in (
            "clear",
            "low_native",
            "prior_nine",
            "fringe_eleven",
        )
        result[key] = [n, s, v, t, int(seen)]
    return result


def pack(folder, archive, trackside, destinations, out):
    _require(not out.exists(), "Choose an unused study folder")
    tag = archive.name
    _require(re.fullmatch(r"b[1-9][0-9]*", tag), "Invalid build")
    pin = json.loads((folder / (tag + "-pin.json")).read_bytes())
    scene = json.loads((archive / "index.json").read_bytes())
    source = json.loads((trackside / "index.json").read_bytes())
    path = trackside / "path.bin"
    _require(
        sha(archive / "index.json") == pin["sceneIndex"]
        and tag == pin["archive"] == "b" + str(scene["archive"])
        and sha(trackside / "index.json") == pin["v4"]
        and sha(path) == source["pathSha256"] == pin["paths"]["sha"]
        and source["total"] == pin["paths"]["total"]
        and scene["frame"] == pin["mesh_frame"] == source["frame"]
        and scene["origin"] == pin["origin"] == source["origin"]
        and source["hashes"]["road.npz"] == scene["hashes"]["road.npz"]
        and scene["trees"] == source["trees"]
        and scene["axes"] == source["axes"] == "ENU",
        "Different stage, path or inventory",
    )
    files = [folder / (tag + "-" + eye + ".csv") for eye in EYES]
    views = [
        samples(read_rows(file), eye, source["total"])
        for file, eye in zip(files, EYES, strict=True)
    ]
    _require(
        views[0] and len(destinations) == len(set(destinations)),
        "Missing or duplicate views",
    )
    clips = []
    for name in destinations:
        _require(re.fullmatch(r"[NS][0-9]{1,5}", name), "Invalid guide view")
        direction, centre = name[0], int(name[1:])
        step = -1 if direction == "N" else 1
        start = centre - 120 * step
        _require(
            min(centre, source["total"] - centre) >= 120
            and all((direction, centre) in table for table in views),
            "Missing centre or incomplete guide range",
        )
        series = [
            [table.get((direction, start + i * step)) for i in range(241)]
            for table in views
        ]
        clips.append({"id": name, "series": series})
    data = {
        "type": "touge/fuji-drive/2",
        "archive": tag,
        "index": pin["sceneIndex"],
        "frame": scene["frame"],
        "origin": scene["origin"],
        "peak": pin["rendered_peak"],
        "pathSha256": sha(path),
        "pathRows": source["pathRows"],
        "total": source["total"],
        "samples": [sha(f) for f in files],
        "clips": clips,
    }
    out.mkdir(parents=True)
    (out / "path.bin").write_bytes(path.read_bytes())
    _require(sha(out / "path.bin") == data["pathSha256"], "Changed road path")
    target = out / "index.json"
    target.write_text(
        json.dumps(data, allow_nan=False, separators=(",", ":")), encoding="utf8"
    )
    print(sha(target), sum(f.stat().st_size for f in out.iterdir()))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("folder", "archive", "trackside", "out"):
        cli.add_argument(name, type=Path)
    cli.add_argument("destinations", nargs="+")
    pack(**vars(cli.parse_args()))

"""Compare the archived whole-row southern dashes with a tighter in-memory cut."""

import argparse
import csv
import hashlib
import json
import sys
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from touge import project
from touge.acr import _require

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from integrations import dash_evidence, flank_builder, south_dashes, vermilion
    from scripts.gap_length_mesh import Surface
    from scripts.gap_length_report import render
finally:
    sys.path.pop(0)

VIEWER = ROOT / "site/generated/projects/skyline"
SURVEY = ROOT / "data/processed/skyline"
FOCUS = 104  # one-based gap 105 in the Minami red panel run


def _read(path):
    return json.loads(path.read_bytes())


def _spans(mask):
    return np.flatnonzero(np.diff(np.r_[False, mask, False])).reshape(-1, 2)


def candidates(profile, bounds, registered):
    """Replay the original photo and LP search, including unsuccessful neighbours."""
    lp = _spans(profile["ratio"] <= 1.30)
    out = []
    for i, j in _spans(profile["photo"] < 19):
        start, end = [float(k / 5 + profile["lo"]) for k in (i, j)]
        if not (bounds[0] <= start < end <= bounds[1] and 19 <= j - i <= 27):
            continue
        pair = lp[(abs(lp[:, 0] - i) <= 3) & (abs(lp[:, 1] - j) <= 3)]
        row = {"start": start, "end": end, "gap": None, "reason": "No unique LP match"}
        if len(pair) == 1:
            limits = [start, end, *(pair[0] / 5 + profile["lo"])]
            try:
                dash_evidence.measure(profile, limits)
            except ValueError as exc:
                row["reason"] = str(exc)
            else:
                gap = registered.get(tuple(limits))
                row.update(
                    gap=gap, reason="Registered" if gap else "Outside a registered run"
                )
        out.append(row)
    local = [r for r in out if r["gap"] or r["reason"] == "Outside a registered run"]
    pitch = np.diff([r["start"] for r in local])
    for segment in np.split(
        np.arange(len(local)), np.flatnonzero((pitch < 8.75) | (pitch > 11.25)) + 1
    ):
        for k in segment:
            if len(segment) < 3 and local[k]["gap"] is None:
                local[k]["reason"] = f"Only {len(segment)} consecutive, need 3"
    return out


def _context(folder, origin, config, panels):
    positions = sorted(p["guide_m"] for p in panels if p["project"] == "minami")
    registered = {
        tuple(values): j + 1
        for j, values in enumerate(
            limits for band in config["band"] for limits in band["limits_m"]
        )
    }
    (band,) = [
        b
        for b in config["band"]
        if b["range_m"][0] < positions[0] < positions[-1] < b["range_m"][1]
    ]
    fit, profile = dash_evidence.profiles(
        folder, {**band, "frame": config["frame"]}, origin
    )
    rows = candidates(profile, (positions[0], positions[-1]), registered)
    _require(
        len(rows) == 12
        and [r["gap"] for r in rows if r["gap"]] == list(range(105, 112)),
        "Expected the reviewed Minami sequence",
    )
    return fit, rows, positions


def _archive(web, view, points, faces, key):
    """Match every ordered corner to the archived browser mesh in ENU."""
    (meta,) = [m for m in view["meshes"] if m["name"] == key]
    path = (web / meta["file"]).resolve()
    n = meta["vertices"]
    _require(
        path.is_relative_to(web.resolve())
        and project.sha(path) == meta["sha256"]
        and len(faces) * 3 == meta["indices"]
        and n == len(np.unique(faces))
        and path.stat().st_size == 32 * n + 12 * len(faces),
        "Stale archive geometry",
    )
    src = np.memmap(path, "<f4", "r", shape=(n, 8))[:, :3]
    ids = np.memmap(path, "<u4", "r", offset=32 * n, shape=faces.shape)
    enu = (points[:, [0, 2, 1]] * [1, -1, 1] - [0, 0, view["origin"][2]]).astype("<f4")
    _require(
        ids.max() < n and np.array_equal(src[ids], enu[faces]),
        "Archive corners changed",
    )


def _surface(stage, web, view, info, arrays, prior):
    """Replay sparse foreground patches and retain their exact faces as protected."""
    v, base, p = arrays
    a, w = south_dashes.fork_paint.partition(base, p, prior["faces"])
    _require(
        np.array_equal(w[info["faces"]], p[info["source_faces"]]), "Prior face mismatch"
    )
    protected = p[sorted(prior["faces"] + info["source_faces"])]
    points = v
    fixed = {}
    panels = None
    for name in ("flank", "inscription", "vermilion"):
        stem = "render/touge_" + name
        doc = _read(stage / (stem + ".json"))
        data = (stage / (stem + ".bin")).read_bytes()
        _require(
            hashlib.sha256(data).hexdigest()
            == doc["binary_sha256"]
            == view["hashes"][stem + ".bin"]
            and doc["collision_changed"] is False,
            "Stale foreground patch",
        )
        patch = flank_builder.decode(data, v, base)
        if name == "flank":
            rf = np.vstack([base, patch["append_faces"]])
            rf[patch["replace"]] = patch["replacement_faces"]
            points = np.vstack([v, patch["append_points"]])
            faces = rf[patch["flank_ids"]]
            a = np.vstack([np.delete(rf, patch["flank_ids"], axis=0), a[len(base) :]])
        else:
            points, a, faces = vermilion._preview(v, base, patch, points, a)
        fixed["letters" if name == "inscription" else name] = faces
        if name == "vermilion":
            panels = doc["panels"]
    a, w = south_dashes.fork_paint.partition(a, w, info["faces"])
    for key, faces in (
        ("road", a),
        ("paint", np.vstack([w, fixed["letters"]])),
        ("touge_vermilion", fixed["vermilion"]),
        ("touge_flank", fixed["flank"]),
    ):
        _archive(web, view, points, faces, key)
    return (points, a, w, fixed, base, p, protected), panels


def _load(paths, web, folder):
    source = _read(paths)
    stage = Path(source["prepared"])
    report = Path(source["report"])
    view = _read(web / "index.json")
    hashes = view["hashes"]
    _require(
        project.sha(report) == hashes["report"]
        and project.sha(stage / "stage.json") == hashes["stage.json"]
        and project.sha(stage / "collision.glb") == hashes["collision.glb"],
        "Archive or collision mismatch",
    )
    metadata = _read(stage / "stage.json")
    ref = metadata["coordinates"]["origin"]
    origin = np.array([ref["easting"], ref["northing"]])
    shape = (
        _read(stage / "render/touge_surface.json")["road"]["retained_rows"],
        metadata["validation"]["columns"],
    )
    data = _read(report)
    visual = data["cell"]["visuals"]
    for key in (
        "touge_south_dashes",
        "touge_center_dashes",
        "touge_flank",
        "touge_vermilion",
        "touge_inscription",
    ):
        name = "render/" + key + ".json"
        _require(
            project.sha(stage / name) == hashes[name] == visual[key]["sha256"],
            "Different foreground receipt",
        )

    info, arrays, prior = south_dashes._replay(stage)
    south_dashes.verify_info(info, data)
    _require(
        ref["crs"] == "EPSG:6676"
        and np.array_equal(origin, view["origin"][:2])
        and info["frame"] == view["frame"]
        and info["collision_sha256"] == hashes["collision.glb"]
        and info["surface_sha256"] == hashes["render/touge_gutter_surface.glb"]
        and info["collision_changed"] is False
        and len(info["windows"]) == 211,
        "Expected the verified forward Skyline surface",
    )
    config = tomllib.loads(
        (south_dashes.ROOT / "routes/skyline.south-dashes.toml").read_text("utf8")
    )
    # Verify the registered observations against the original local archive.
    observed = south_dashes._observe(folder, config, arrays, shape, origin)
    _require(
        south_dashes._digest(observed) == south_dashes._digest(info["windows"]),
        "Survey no longer reproduces registered gaps",
    )
    geometry, panels = _surface(stage, web, view, info, arrays, prior)
    fit, context, red = _context(folder, origin, config, panels)
    mesh = Surface(*geometry, shape, origin, fit, info["placement"], info["windows"])
    groups = [b["source_project"] for b in config["band"] for _ in b["limits_m"]]
    return stage, view, info, mesh, context, red, groups


def _summary(mask, flags, shared, before, after):
    selected = shared[mask]

    def lengths(a):
        return a[:, 1] - a[:, 0]

    def values(rows):
        chosen = rows[mask]
        midpoint = abs((chosen[:, :2] - selected).mean(1))
        return {
            "guide_m": lengths(chosen).sum(),
            "axis_m": chosen[:, 3].sum(),
            "area_m2": chosen[:, 2].sum(),
            "mean_abs_midpoint_m": midpoint.mean() if len(midpoint) else None,
            "max_abs_midpoint_m": midpoint.max() if len(midpoint) else None,
        }

    return {
        "count": len(selected),
        "flags": int(flags[mask].sum()),
        "shared_m": lengths(selected).sum(),
        "changed": int(
            np.count_nonzero((before[mask, :2] != after[mask, :2]).any(axis=1))
        ),
        "before": values(before),
        "after": values(after),
    }


def tabulate(mesh, groups, context, before, after, audit):
    red = np.isin(
        np.arange(1, len(groups) + 1), [r["gap"] for r in context if r["gap"]]
    )
    masks = {"all": np.ones(len(groups), bool), "red": red, "other": ~red}
    for name in dict.fromkeys(groups):
        masks[name] = np.array(groups) == name
    summary = {
        name: _summary(mask, mesh.flags, mesh.shared, before, after)
        for name, mask in masks.items()
    }
    costs = np.asarray(audit["triangles_by_gap"])
    _require(
        costs.sum() == audit["new_faces"] - audit["old_faces"], "Face totals disagree"
    )
    for name, mask in masks.items():
        summary[name]["extra_faces"] = int(costs[mask].sum())
    notes = {(h["gap"], h["end"]): h["reason"] for h in audit["held"]}
    rows = []
    for j, (old, new) in enumerate(zip(before, after, strict=True)):
        lo, hi = mesh.shared[j]
        p, q, a, b = mesh.limits[j]
        row = {
            "gap": j + 1,
            "section": groups[j],
            "minami_red": bool(red[j]),
            "flags": int(mesh.flags[j]),
            "start_decision": notes.get((j + 1, 0), "Split"),
            "end_decision": notes.get((j + 1, 1), "Split"),
            "added_triangles": int(costs[j]),
            "photo_start": p,
            "photo_end": q,
            "lp_start": a,
            "lp_end": b,
            "shared_start": lo,
            "shared_end": hi,
            "shared_m": hi - lo,
        }
        for prefix, x in (("archive", old), ("trial", new)):
            row[prefix + "_start"] = x[0]
            row[prefix + "_end"] = x[1]
            row[prefix + "_guide_m"] = x[1] - x[0]
            row[prefix + "_start_inset_m"] = x[0] - lo
            row[prefix + "_end_inset_m"] = hi - x[1]
            row[prefix + "_midpoint_error_m"] = (x[0] + x[1] - lo - hi) / 2
            row[prefix + "_axis_m"] = x[3]
            row[prefix + "_area_m2"] = x[2]
        rows.append(
            {
                k: round(float(v), 6) if isinstance(v, np.floating) else v
                for k, v in row.items()
            }
        )
    return summary, rows


def study(paths, archive, viewer, survey):
    _require(1 <= archive <= 9999, "Invalid archive")
    web = viewer / "history" / f"b{archive}"
    stage, view, info, mesh, context, red, groups = _load(paths, web, survey)
    held = [(q["start"], q["end"]) for q in context if not q["gap"]]
    before, after, audit, diagram = mesh.trial(FOCUS, held)
    _require(
        audit["paired_before"] == view["south_dashes"]["paired_edges"]
        and project.sha(stage / "collision.glb") == info["collision_sha256"],
        "Unverified input after trial",
    )
    summary, rows = tabulate(mesh, groups, context, before, after, audit)
    _require(
        audit["min_margin_m"] >= 0.1 and len(audit["withheld_white_faces"]) == 5,
        "Unsupported trial",
    )
    build = view["build"]
    stats = {
        "archive": archive,
        "frame": info["frame"],
        "report_sha256": view["hashes"]["report"],
        "source_sha256": info["sha256"],
        "unchanged_collision_sha256": info["collision_sha256"],
        "groups": info["groups"],
        "warning": info["warning"],
        "credit": info["credit"],
        "focus": rows[FOCUS],
        "context": context,
        "panels_m": red,
        "summary": summary,
        "checks": audit,
        "triangles_before": build["triangles"],
        "sections": build["sections"],
        "triangles_projected": build["triangles"]
        + audit["new_faces"]
        - audit["old_faces"],
        "physics": build["physics"],
    }
    return stats, rows, diagram


def publish(output, stats, rows, diagram):
    """Keep generated data separate, publish the HTML last."""
    _require(
        output.name == "gap-length" and not output.is_symlink(),
        "Use a dedicated gap-length directory",
    )
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as scratch:
        tmp = Path(scratch)
        (tmp / "metrics.json").write_text(
            json.dumps(stats, indent=2, allow_nan=False) + "\n", encoding="utf8"
        )
        with (tmp / "gaps.csv").open("w", newline="", encoding="utf8") as handle:
            table = csv.DictWriter(handle, list(rows[0]))
            table.writeheader()
            table.writerows(rows)
        render(tmp, stats, rows, diagram)
        for name in (
            "metrics.json",
            "gaps.csv",
            "gap-105.svg",
            "gap-105.png",
            "index.html",
        ):
            (tmp / name).replace(output / name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "paths", type=Path, help="Matching local paths.json for the archived surface"
    )
    parser.add_argument("--archive", type=int, default=37)
    parser.add_argument(
        "--viewer", type=Path, default=VIEWER, help="Directory containing history/bN"
    )
    parser.add_argument("--survey", type=Path, default=SURVEY)
    parser.add_argument("--output", type=Path, default=VIEWER / "gap-length")
    args = parser.parse_args()
    stats, rows, diagram = study(args.paths, args.archive, args.viewer, args.survey)
    publish(args.output, stats, rows, diagram)
    result = stats["summary"]["all"]
    print(
        f"{result['count']} gaps, {result['before']['guide_m']:.3f} to {result['after']['guide_m']:.3f} guide m"
    )
    print(args.output / "index.html")


if __name__ == "__main__":
    main()

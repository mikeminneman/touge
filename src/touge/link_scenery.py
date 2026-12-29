"""Transfer resolved geographic scenery to a continuous forward road.

The guide station is global. Arc length, edge distances and the road normal
are local to a fit. Never translate a source object's WGS84 footprint or Z.
"""

import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from . import road, scenery, survey, width


def _load(folder):
    with np.load(folder / "road.npz") as fit:
        r = {key: fit[key] for key in ("s", "arc", "xy", "edges")}
    n = len(r["s"])
    if (
        n < 2
        or not all(np.isfinite(v).all() for v in r.values())
        or r["xy"].shape != (n, 2)
        or r["edges"].shape != (n, 2)
        or np.any(r["edges"] <= 0)
        or np.any(np.diff(r["s"]) <= 0)
        or np.any(np.diff(np.round(r["arc"], 4)) <= 0)
        or np.any(np.linalg.norm(np.gradient(r["xy"], axis=0), axis=1) == 0)
    ):
        raise ValueError(f"Invalid forward road in {folder.name}")
    r["frame"] = width.frame_id(r)
    r["normal"] = road.frame(r["xy"])[1]
    return r


def _overrides(folder):
    return folder.parents[2] / "routes" / (folder.name + ".overrides.json")


def _inventory(folder, reserved=None):
    path = folder / "scenery.geojson"
    collection = json.loads(path.read_bytes())
    if collection.get("unmatched_overrides"):
        raise ValueError(f"Unmatched scenery edits in {folder.name}")
    features = {f["id"]: f for f in collection["features"]}
    stale = f"Regenerate stale scenery in {folder.name}"
    if len(features) != len(collection["features"]):
        raise ValueError(stale)
    edits = _overrides(folder)
    patches = json.loads(edits.read_bytes()) if edits.exists() else {}
    db = folder / "scenery.sqlite"
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        saved = {
            k: json.loads(v) for k, v in conn.execute("SELECT id, patch FROM overrides")
        }
        if saved != patches:
            raise ValueError(f"Regenerate stale scenery edits in {folder.name}")
        omitted = {
            k for (k,) in conn.execute("SELECT id FROM placements WHERE skipped")
        }
        # Relinking must not make a manual change to generated GeoJSON durable.
        query = "SELECT id,geometry_wgs84,properties FROM detections WHERE id NOT LIKE 'proposal/%'"
        seen = set()
        for uid, geom, props in conn.execute(query):
            detection = {
                "type": "Feature",
                "id": uid,
                "geometry": json.loads(geom),
                "properties": json.loads(props),
            }
            expected = scenery.resolve(detection, patches.get(uid, {}))
            # Do not rediscover the footprint of an edited or suppressed rail
            # under a new ID during an optional connected-route review.
            if reserved is not None and uid in patches:
                reserved.append(detection)
            if expected["properties"].get("skip"):
                if uid not in omitted:
                    raise ValueError(stale)
                continue
            if uid in omitted or json.loads(json.dumps(expected)) != features.get(uid):
                raise ValueError(stale)
            seen.add(uid)
        if seen != features.keys():
            raise ValueError(stale)
    return collection["features"], omitted


def _interp(s, r, key):
    return np.column_stack([np.interp(s, r["s"], col) for col in r[key].T])


def _remap(values, source, target):
    # Source station fields are published to 0.1 mm.
    arc = np.round(source["arc"], 4)
    a = np.asarray(values, dtype=float)
    if (
        a.ndim != 1
        or not len(a)
        or not np.isfinite(a).all()
        or a[0] < arc[0]
        or a[-1] > arc[-1]
        or np.any(np.diff(a) <= 0)
    ):
        raise ValueError("Invalid source scenery stations")
    guide = np.interp(a, arc, source["s"])
    full = np.interp(guide, target["s"], target["arc"]).round(4)
    if np.any(np.diff(full) <= 0):
        raise ValueError("Duplicate linked stations")
    return guide, full


def _trace(feature, source, target):
    p = feature["properties"]
    if p["frame"] != source["frame"]:
        raise ValueError(f"Stale source frame for {feature['id']}")
    p["source_frame"] = p["frame"]
    p["frame"] = target["frame"]
    if "samples" not in p and "stations_m" not in p:
        if not p.get("override"):
            raise ValueError(f"Missing trace stations for {feature['id']}")
        # Moving a footprint in a section override invalidates its old stations.
        for field in ("start_m", "end_m", "minimum_margin_m"):
            p.pop(field, None)
        return
    xyz = np.asarray(feature["geometry"]["coordinates"], dtype=float)
    if (
        xyz.ndim != 2
        or xyz.shape[1] != 3
        or len(xyz) < 2
        or not np.isfinite(xyz).all()
        or p["side"] not in ("right", "left")
    ):
        raise ValueError(f"Invalid trace geometry for {feature['id']}")
    xy = np.column_stack(survey.FWD.transform(*xyz[:, :2].T, errcheck=True))
    gutter = "samples" in p
    if gutter:
        samples = np.asarray(p["samples"], dtype=float)
        if (
            samples.shape != (len(xy), 4)
            or not np.allclose(samples[:, 1:3], xy, rtol=0, atol=0.002)
            or not np.allclose(samples[:, 3], xyz[:, 2], rtol=0, atol=0.001)
        ):
            raise ValueError("Gutter samples differ from the observed line")
        guide, full = _remap(samples[:, 0], source, target)
    else:
        guide, full = _remap(p["stations_m"], source, target)
    if len(xy) != len(guide):
        raise ValueError("Scenery stations differ from the observed line")
    side = int(p["side"] == "left")
    sign = 2 * side - 1
    old_delta = xy - _interp(guide, source, "xy")
    old_out = sign * _interp(guide, source, "normal")
    if np.any(np.sum(old_delta * old_out, axis=1) <= 0) or np.any(
        abs(np.sum(old_delta * old_out[:, ::-1] * [-1, 1], axis=1)) > 0.003
    ):
        raise ValueError(
            f"Trace is not registered to the source road for {feature['id']}"
        )
    if gutter:
        samples[:, 0] = full
        p["samples"] = samples.tolist()
        p["length_m"] = round(float(full[-1] - full[0]), 3)
        return
    out = sign * _interp(guide, target, "normal")
    out /= np.linalg.norm(out, axis=1)[:, None]
    delta = xy - _interp(guide, target, "xy")
    distance = np.sum(delta * out, axis=1)
    margin = distance - np.interp(guide, target["s"], target["edges"][:, side])
    p.update(start_m=full[0], end_m=full[-1], stations_m=full.tolist())
    if "echo_stations_m" in p:
        p["echo_stations_m"] = _remap(p["echo_stations_m"], source, target)[1].tolist()
    if "outward" in p:
        p["outward"] = out.round(8).tolist()
        p["margin_m"] = margin.round(4).tolist()
    p["minimum_margin_m"] = round(float(margin.min()), 3)
    # Keep every withheld source warning. Loss of alignment or clearance
    # can additionally disqualify a preview but never grant a new one.
    along = np.sum(delta * out[:, ::-1] * [-1, 1], axis=1)
    if np.any(abs(along) > 0.25) or np.any(distance <= 0):
        p["preview"] = p["partial_preview"] = False
        p["conflicts"] = [*p.get("conflicts", []), "changed_registration"]
    elif margin.min() < 0.25 and p.get("preview"):
        p["preview"] = False
        p["conflicts"] = [*p.get("conflicts", []), "linked_pavement_clearance"]


def _outside(features, target, intervals):
    """Cropped canopy rasters can extend into an unreviewed toll plaza."""
    peaks = [key for key in features if key.startswith("lp/peak/")]
    if not peaks:
        return set()
    coords = np.array([features[k]["geometry"]["coordinates"][:2] for k in peaks])
    xy = np.column_stack(survey.FWD.transform(*coords.T, errcheck=True))
    _, nearest = cKDTree(target["xy"]).query(xy)
    s = target["s"][nearest]
    covered = np.zeros(len(s), dtype=bool)
    for a, b in intervals:
        covered |= (a <= s) & (s <= b)
    return {k for k, ok in zip(peaks, covered, strict=True) if not ok}


def generate(folder: Path, sources):
    """Write a fresh SQLite and GeoJSON inventory. Keep section IDs for edits."""
    target = _load(folder)
    review = _overrides(folder).with_name(folder.name + ".rails.toml")
    surveyed = {}
    reserved = []
    features = {}
    omitted = set()
    intervals = []
    duplicates = 0
    for section in sources:
        if section.resolve() == folder.resolve():
            raise ValueError("Cannot link a stage to itself")
        source = _load(section)
        s = source["s"]
        if (
            s[0] < target["s"][0]
            or s[-1] > target["s"][-1]
            or (intervals and s[0] < intervals[-1][1])
            or np.max(np.linalg.norm(_interp(s, target, "xy") - source["xy"], axis=1))
            > 12
        ):
            raise ValueError(f"Source road {section.name} outside the common guide")
        intervals.append((s[0], s[-1]))
        lo, hi = np.interp(s[[0, -1]], target["s"], target["arc"])
        surveyed[section.name] = (section, source["frame"], lo, hi)
        records, skipped = _inventory(section, reserved)
        omitted.update(skipped)
        for f in records:
            key, p = f["id"], f["properties"]
            p["source_project"] = section.name
            if p.get("override"):
                p["source_override"] = True
            if "frame" in p:
                _trace(f, source, target)
            if key in features:
                duplicates += 1
                if not p.get("override"):
                    continue
                if features[key]["properties"].get("override"):
                    raise ValueError(f"Conflicting source overrides for {key}")
            features[key] = f
    if not intervals:
        raise ValueError("Expected source sections")
    outside = _outside(features, target, intervals)
    records = [f for k, f in features.items() if k not in omitted and k not in outside]
    if review.exists():
        from . import reviewed_rails

        records.extend(
            reviewed_rails.detect(review, folder, target, surveyed, records + reserved)
        )
    links = review.with_name(folder.name + ".rail_links.toml")
    if links.exists():
        from . import rail_links

        overrides = _overrides(folder)
        edits = json.loads(overrides.read_bytes()) if overrides.exists() else {}
        records.extend(
            rail_links.detect(links, folder, target, records, reserved, edits)
        )
    collection = scenery.write_collection(folder, _overrides(folder), records, [])
    return {
        "frame": target["frame"],
        "duplicates": duplicates,
        "section_skips": len(omitted),
        "outside_intervals": len(outside),
        "unmatched_overrides": collection["unmatched_overrides"],
        "categories": dict(
            Counter(f["properties"]["category"] for f in collection["features"])
        ),
    }

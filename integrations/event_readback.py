"""Independently read mounted event references in private Skyline comparisons.

Run python -m integrations.event_readback LABEL EVENTS_SHA256. Only reads
prebuilt private views. No stock meshes, images or cells are exported.
"""

import argparse
import json
import re
import shutil
import tempfile
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from integrations import event_assets as assets
from integrations import grass_native as base
from integrations import sward_native as native
from integrations import sward_readback as reference
from touge.acr import _require

ROOT = base.WORK / "skyline/event-native"
OUTPUT = base.WORK / "skyline/event-readback"
SOURCE = Path(__file__).parent / "event_reader/EventReadback.cs"
PAKS = reference.pilot.PAKS


def _read(label):
    _require(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,30}", label), "Invalid trial name")
    trial = ROOT / label
    for path in (trial / "view" / PAKS, trial / "dist", OUTPUT):
        _require(
            path.resolve() == path and path.is_relative_to(base.WORK),
            "Expected private files",
        )
    return trial


def _probe(trial):
    OUTPUT.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix=trial.name + "-", dir=OUTPUT))
    session = native.Trial(folder)
    session.env.update(
        ACR_GAME_DIR=str(trial / "view"), DOTNET_GCHeapHardLimit="60000000"
    )
    src = folder / "src"
    src.mkdir()
    project = src / "EventReadback.csproj"
    spec = (native.LAB / "BambooLab.csproj").read_text(encoding="utf8")
    _require(spec.count("AcrRef.BambooLab") == 1, "Changed local reader project")
    project.write_text(
        spec.replace("AcrRef.BambooLab", "AcrRef.EventReadback"), encoding="utf8"
    )
    shutil.copyfile(SOURCE, src / SOURCE.name)
    deps = folder / "offline"
    deps.mkdir()
    out = folder / "bin"
    session.run(
        native.DOTNET,
        "build",
        project,
        "-c",
        "Release",
        f"-p:Reader={native.READER}",
        "-o",
        out,
        "--source",
        deps,
        "-p:UseSharedCompilation=false",
        "-p:NuGetAudit=false",
        "-v:q",
    )
    oodle = "oodle-data-shared.dll"
    original = (
        next(
            (base.WORK / "skyline").glob(
                "minami-b43-*/reader/tools/acr-ref/bin/Release/net10.0/win-x64"
            )
        )
        / oodle
    )
    _require(
        base.digest(original) == reference.TOOL_PINS[oodle], "Missing reader dependency"
    )
    shutil.copyfile(original, out / oodle)
    session.run(native.DOTNET, out / "EventReadback.dll", base.RELATIVE, folder)
    return folder


def _object(path):
    return None if path is None else path + "." + path.rsplit("/", 1)[-1]


def _box(target, component):
    """World AABB in UE cm. Use double precision IR, independent of node bounds."""
    p, q, s = target
    rotate = Rotation.from_quat(q).as_matrix()
    center = p + rotate @ (np.asarray(component["origin"]) * s)
    radius = np.abs(rotate) @ (np.asarray(component["extent"]) * s)
    return np.array([center - radius, center + radius])


def _tree(nodes, boxes):
    """Require one connected tree covering each ordered instance exactly once."""
    _require(
        nodes and nodes[0]["first"] == 0 and nodes[0]["last"] == len(boxes) - 1,
        "Bad cluster interval",
    )
    pending = [0]
    seen = set()
    worst = 0.0
    while pending:
        i = pending.pop()
        _require(i not in seen and 0 <= i < len(nodes), "Repeated or missing cluster")
        seen.add(i)
        row = nodes[i]
        a, b = row["first"], row["last"]
        _require(0 <= a <= b < len(boxes), "Invalid cluster range")
        active = boxes[a : b + 1]
        expected = np.array([active[:, 0, :].min(0), active[:, 1, :].max(0)])
        actual = np.array([row["lo"], row["hi"]])
        _require(
            actual.shape == (2, 3) and np.isfinite(actual).all(),
            "Invalid cluster bounds",
        )
        error = float(np.max(np.abs(expected - actual)))
        # Cluster storage and CUE4Parse JSON round large world coordinates to float32.
        _require(error < 0.15, f"Cluster box error {error} cm")
        worst = max(worst, error)
        child, last = row["child"], row["through"]
        if child == last == -1:
            continue
        _require(i < child <= last < len(nodes), "Bad child cluster range")
        for k in range(child, last + 1):
            _require(nodes[k]["first"] == a, "Gap in cluster coverage")
            a = nodes[k]["last"] + 1
            pending.append(k)
        _require(a == b + 1, "Incomplete child range")
    _require(len(seen) == len(nodes), "Unreachable cluster")
    return worst


def _component(live, item, source):
    key = source["template"].removeprefix("event_")
    model = assets.template(key)
    mesh = model["mesh"]
    materials = model.get("materials", [])
    material = "|".join(x or "" for x in materials) or None
    static = key in assets.VEHICLES
    cls = "StaticMeshComponent" if static else reference.HISM
    _require(
        live["type"] == item["class"] == cls
        and live["size"] == item["bytes"] > 0
        and live["mesh"] == _object(mesh)
        and mesh == source["mesh"] == item["mesh"]
        and live["slots"] == list(map(_object, materials))
        and item["material"] == material
        and source.get("materials", []) == materials
        and item["templates"] == [model["template"]]
        and live["triangles"] > 0
        and live["lods"] > 0
        and assets._bounds(live["origin"], live["extent"]) == assets.bounds(key),
        "Changed event reference " + key,
    )
    if static:
        _require(
            live["profile"] == "NoCollision"
            and live["collision"] == "ECollisionEnabled::NoCollision"
            and not live["tree"]
            and live["nodes"] == 0
            and live["cull"] == [0, 0]
            and live["count"] == 1
            and live["relative"] == live["matrices"][0]
            and source.get("allow_static") is True,
            "Unexpected static component",
        )
    else:
        _require(
            live["disabled"] is True
            and live["cull"] == [22000, 28000]
            and live["nodes"] == len(live["tree"]) > 0,
            "Invalid HISM collision or culling",
        )
        identity = ((0.0,) * 3, (0.0, 0.0, 0.0, 1.0), (1.0,) * 3)
        _require(
            max(reference._errors(live["relative"], identity, set())) < 1e-6,
            "Moved HISM parent",
        )
    return key, static


def compare(events, receipt, decoded, placement):
    original = reference._index(events["instances"], "id")
    components = reference._index(receipt["component_list"], "export")
    mounted = reference._index(decoded, "name")
    _require(
        mounted.keys() == components.keys()
        and len(mounted) == receipt["components"]
        and sum(r["size"] for r in decoded) == receipt["bytes"]
        and len(original) == receipt["instances"],
        "Changed mounted inventory",
    )
    seen = set()
    roots = set()
    props = []
    worst = [0.0, 0.0, 0.0]
    max_box = 0.0
    people = statics = clusters = 0
    for index, live in enumerate(decoded, 1874):
        item = components[live["name"]]
        ids = item["ids"]
        _require(
            live["index"] == index
            and 0
            < len(ids)
            == live["count"]
            == item["instances"]
            == len(live["matrices"])
            and all(uid in original for uid in ids),
            "Unregistered event row",
        )
        first = original[ids[0]]
        key, static = _component(live, item, first)
        statics += int(static)
        clusters += live["nodes"]
        people_here = "custom_data" in assets.template(key)
        people += len(ids) if people_here else 0
        custom = []
        boxes = []
        for uid, matrix in zip(ids, live["matrices"], strict=True):
            source = original[uid]
            _require(
                uid not in seen
                and all(
                    source.get(k) == first.get(k)
                    for k in ("mesh", "materials", "template", "allow_static")
                )
                and source.get("collision", False) is False,
                "Changed event identity",
            )
            seen.add(uid)
            target = reference._pose(source["transform"], placement)
            errors = reference._errors(matrix, target, roots)
            _require(
                all(x < limit for x, limit in zip(errors, reference.LIMITS)),
                f"Pose drift {uid} {errors}",
            )
            worst = list(map(max, zip(worst, errors)))
            words = source.get("custom_data", [])
            _require(
                len(words) == (3 if people_here else 0)
                and all(type(x) is int and 0 <= x <= 0xFFFFFFFF for x in words),
                "Invalid event custom data",
            )
            custom.extend(words)
            bounds = _box(target, live)
            boxes.append(bounds)
            props.append({"id": uid, "asset": key, "box_ue_cm": bounds.tolist()})
        _require(
            live["custom"] == custom and live["stride"] == (3 if people_here else 0),
            "Different crowd custom data",
        )
        if not static:
            max_box = max(max_box, _tree(live["tree"], np.array(boxes)))
    _require(seen == original.keys(), "Missing event IDs")
    return {
        "events": len(seen),
        "components": len(components),
        "static": statics,
        "people": people,
        "clusters": clusters,
        "max_cluster_error_mm": max_box * 10,
        "max_translation_mm": worst[0],
        "max_scale_error": worst[1],
        "max_rotation_rad": worst[2],
        "geometry": props,
    }


def _preserved(paks, folder, count):
    _require(
        base.digest(folder / "initial.json") == reference.FIRST_MOUNTED,
        "Prior decoded scene changed",
    )
    base.pinned(reference.FIRST / "dist", reference.FIRST_PINS)
    packed = reference._packed_components(reference.FIRST / "dist")
    with reference.toll._read(paks) as (data, index):
        start, end, entries, _, names = reference.toll._cell(data, index, count)
        retained = reference._components(data, start, end, entries[:1874], names)
    size = reference._identical_components(packed, retained)
    bodies = reference._bodies(reference.FIRST / "dist", 1874)
    _require(
        len(bodies) == 856 and bodies == reference._bodies(paks, count),
        "Changed collision bodies",
    )
    return {
        "original_instances": 26634,
        "identical_components": len(packed),
        "identical_payload_bytes": size,
        "collision_bodies": len(bodies),
    }


def run(label, events_sha256):
    trial = _read(label)
    summary = json.loads((trial / "summary.json").read_bytes())
    paks = trial / "view" / PAKS
    dist = trial / "dist"
    digests = summary["files"]
    _require(
        set(digests) == set(base.BASE) == {p.name for p in dist.iterdir()}
        and summary["events_sha256"] == events_sha256,
        "Unexpected trial",
    )
    base.pinned(dist, digests)
    base.pinned(dist, reference.pilot.STATIC)
    base.pinned(paks, digests)
    events = reference._load(trial / "events.json", events_sha256)
    receipt = reference._load(trial / "components.json", summary["proof"])
    folder = _probe(trial)
    output = folder / "events-mounted.json"
    result = compare(
        events, receipt, json.loads(output.read_bytes()), reference._placement()
    )
    result.update(_preserved(paks, folder, 1874 + len(receipt["component_list"])))
    base.pinned(paks, digests)
    base.pinned(dist, digests)
    result.update(
        files=digests,
        events_sha256=events_sha256,
        proof=summary["proof"],
        mounted_sha256=base.digest(output),
        game_tested=False,
    )
    (folder / "bounds.json").write_text(
        json.dumps(result.pop("geometry"), allow_nan=False), encoding="utf8"
    )
    target = folder / "summary.json"
    target.write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label")
    parser.add_argument("events_sha256")
    args = parser.parse_args()
    print(run(args.label, args.events_sha256))

"""Render an isolated Nagao Silvergrass studio from registered Build 43 data.

Run after generating the field and its local review package:
    uv run --frozen python -m integrations.nagao_studio

Creates a new UE 5.6.1 project per invocation. No game input, cooking or deployment.
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from integrations import grass_review, verge_sites, visual_native
from integrations import grass_unreal as studio
from touge.acr import _require
from touge.project import sha

ROOT = studio.ROOT / ".work/skyline/nagao-studio"
FIELD = ROOT.parent / "nagao/field.json"
SITE = studio.SOURCE / "brush/nagao"
FIELD_SHA = "2929eff7689a12c7c243b71c0b80566a26c149ef99b952624b819f19465b82a7"
REVIEW_SHA = "731b6946135e747d058a1645983b2b3fe458c46200083fef6dffb37eef96a400"
PROJECT = "NagaoGrass.uproject"
LEVEL = "/Game/Nagao/L_Nagao"
STOPS = {
    "driver": (0, 0, 0),
    "bend": (98, 0, -20),
    "meadow": (68, 0, 30),
    "bank": (120, 12, -135),
    "close": (162, -12, 120),
}
# Crop in registered ENU. Pin the original ordered corner streams to catch
# missing pavement partitions, changed winding and misaligned vertices.
SURFACES = {
    "road": (27455, "30a0e68ed74b10ca"),
    "paint": (8440, "86c1dbbdd054a0ba"),
    "touge_flank": (7005, "e2baa9c620bca602"),
    "touge_apron": (1864, "c20eb7bd94174193"),
    "ground": (27612, "2751f61b2ff6b173"),
}


def _layer(vertices, faces, anchor, colour, pin):
    ids, back = np.unique(faces.ravel(), return_inverse=True)
    ordered = vertices[ids][back].astype("<f4")
    _require(
        (len(faces), hashlib.sha256(ordered.tobytes()).hexdigest()[:16]) == pin,
        "Changed Nagao surface corners",
    )
    pos = ((vertices[ids] - anchor) * [100, -100, 100]).astype("<f4")
    local_faces = back.reshape(-1, 3)
    a, b, c = pos[local_faces].astype(float).transpose(1, 0, 2)
    _require(
        np.all(np.cross(b - a, c - a)[:, 2] < 0), "Collapsed or reversed studio face"
    )
    return {"pos": pos.tolist(), "indices": back.tolist(), "color": colour}


def _survey():
    preview = studio.SOURCE / "history/b43"
    ride_file = studio.SOURCE / "ride/index.json"
    view_file = studio.SOURCE / "brush/views.json"
    index, ride, views = map(
        studio._read, (preview / "index.json", ride_file, view_file)
    )
    _require(
        sha(preview / "index.json") == views["preview"] == studio.PREVIEW
        and sha(view_file) == studio.VIEWS
        and views["ride"] == sha(ride_file)
        and index["frame"] == ride["frame"] == views["frame"]
        and ride["origin"] == index["origin"]
        and index["axes"] == "ENU",
        "Different Nagao archive or camera path",
    )
    path = np.asarray(ride["path"])
    times = np.asarray(views["timed"])
    start, end = np.interp([-45, 295], times, np.arange(len(times)))
    strip = path[(path[:, 0] >= start) & (path[:, 0] <= end), 1:3]
    lo, hi = strip.min(0) - 50, strip.max(0) + 50
    cameras = [
        dict(studio._camera(path, views, *values), stop=name)
        for name, values in STOPS.items()
    ]
    anchor = np.rint(studio._camera(path, views, 100)["eye"])
    for cam in cameras:
        cam["position_cm"] = (
            (np.asarray(cam.pop("eye")) - anchor) * [100, -100, 100]
        ).tolist()
    layers = {}
    for entry in index["meshes"]:
        # Everything through the residual ground is a surface partition.
        name = entry["name"]
        v, f = verge_sites._mesh(preview, index, name)
        xy = v[f, :2]
        chosen = f[np.all((xy.max(1) > lo) & (xy.min(1) < hi), axis=1)]
        if len(chosen):
            _require(name in SURFACES, "Unexpected Nagao ground layer")
            layers[name] = _layer(v, chosen, anchor, entry["color"], SURFACES[name])
        if name == "ground":
            terrain = v, chosen
            break
    _require(layers.keys() == SURFACES.keys(), "Incomplete Nagao pavement")
    return index, anchor, layers, terrain, cameras


def _poses(field, index, anchor, terrain):
    _require(
        field["archive"] == 43
        and field["preview"] == studio.PREVIEW
        and field["frame"] == index["frame"]
        and field["origin"] == index["origin"]
        and field["timed_m"] == [0, 200]
        and visual_native.digest(field["instances"]) == field["instances_sha256"],
        "Stale Nagao field",
    )
    # Patch X,Y are local east,north metres. Z is absolute survey height.
    # Rotation and scale are already in the UE east,south,up basis.
    rows = np.asarray(grass_review.local(field["patches"], index["origin"]))
    _require(
        len(rows) == field["count"] == len(field["instances"])
        and all(
            p["template"] == "touge_susuki" and p["transform"]["matrix"] is None
            for p in field["instances"]
        ),
        "Invalid field population",
    )
    native = [p["transform"] for p in field["instances"]]
    expected = np.asarray(field["patches"])[:, [0, 2, 1, 3, 5, 4, 6, 7, 9, 8]] * [
        1,
        1,
        -1,
        -1,
        -1,
        -1,
        1,
        1,
        1,
        1,
    ]
    _require(
        np.array_equal(
            [t["position"] + t["rotation"] + t["scale"] for t in native], expected
        ),
        "Stage and editor grass placements differ",
    )
    ground, _ = verge_sites._surface(*terrain, rows[:, :2])
    delta = np.abs(ground - rows[:, 2])
    _require(np.all(delta <= 0.101), "Plant outside the displayed terrain")
    rows[:, :3] = (rows[:, :3] - anchor) * [100, -100, 100]
    return rows.tolist(), float(delta.max())


def _template(name):
    """Retarget only private copies of the two shared editor entry points."""
    text = (
        (studio.TEMPLATE / name).read_text(encoding="utf8").replace("Minami", "Nagao")
    )
    if name == "Config/DefaultGame.ini":
        text = text.replace(
            "3E421A798CB34DC89D2713F5B8119AA2", "9CA17D69EBEB4607A1068027E7497EC8"
        )
    if name == "Scripts/bootstrap.py":
        old = "if d == 11300 and not offset:"
        _require(text.count(old) == 1, "Missing primary camera hook")
        text = text.replace(old, "if d == 0 and not offset:")
    if name == "Scripts/capture.py":
        old = '    frame("control", stops["bank"])'
        _require(text.count(old) == 1, "Missing bare control hook")
        text = text.replace(old, old + '\n    frame("startControl", stops["driver"])')
    return text


def prepare():
    stamp = sha(FIELD)
    _require(stamp == FIELD_SHA, "Changed Nagao field registration")
    field = studio._read(FIELD)
    index, anchor, layers, terrain, cameras = _survey()
    poses, delta = _poses(field, index, anchor, terrain)
    parent = studio.STUDY / "assets"
    counts = studio._assets(parent)
    _require(counts == [120, 56, 24], "Unexpected grass geometry")
    stage = studio._local(ROOT / uuid.uuid4().hex)
    stage.mkdir(parents=True)
    for folder in ("Content", "Config", "Scripts", "Exchange"):
        (stage / folder).mkdir()
    for name in (*studio.TEMPLATES, "Scripts/capture.py"):
        target = stage / name.replace("Minami", "Nagao")
        target.write_text(_template(name), encoding="utf8", newline="\n")
    payload = stage / "Exchange"
    for name in studio.FILES:
        shutil.copyfile(parent / name, payload / name)
        _require(sha(parent / name) == sha(payload / name), "Changed grass exchange")
    for name, layer in layers.items():
        studio._write(payload / (name + ".json"), layer)
    scene = {
        "archive": 43,
        "frame": index["frame"],
        "origin": index["origin"],
        "preview": studio.PREVIEW,
        "anchor_enu_m": anchor.tolist(),
        "field_sha256": stamp,
        "credits": field["credits"],
        "patches": len(poses),
        "max_ground_delta_m": delta,
        "triangles": counts,
        "cameras": cameras,
        "review_layers": {k: len(data["indices"]) // 3 for k, data in layers.items()},
    }
    studio._write(payload / "scene.json", scene)
    studio._write(payload / "poses.json", poses)
    studio._write(
        stage / "manifest.json",
        {
            p.relative_to(stage).as_posix(): sha(p)
            for p in sorted(stage.rglob("*"))
            if p.is_file()
        },
    )
    _require(sha(FIELD) == stamp, "Field changed during staging")
    return stage, scene


def _check_project(stage, scene):
    """The private scripts, exchange and cameras must match before rerender or publication."""
    _require(
        stage.parent == ROOT and studio._local(stage) == stage,
        "Expected a private Nagao studio",
    )
    expected = {
        name.replace("Minami", "Nagao")
        for name in (*studio.TEMPLATES, "Scripts/capture.py")
    }
    expected.update(
        "Exchange/" + name
        for name in (
            *studio.FILES,
            "poses.json",
            "scene.json",
            *(s + ".json" for s in SURFACES),
        )
    )
    checks = studio._read(studio._local(stage / "manifest.json"))
    _require(
        checks.keys() == expected
        and all(sha(studio._local(stage / k)) == v for k, v in checks.items())
        and scene == studio._read(stage / "Exchange/scene.json")
        and scene["field_sha256"] == FIELD_SHA
        and scene["review_layers"] == {k: v[0] for k, v in SURFACES.items()}
        and [c["stop"] for c in scene["cameras"]] == list(STOPS),
        "Stale Nagao project, cameras or surfaces",
    )


def _result(stage, scene):
    _check_project(stage, scene)
    record = studio._read(stage / "Saved/GrassReview.json")
    _require(
        record["manifest"] == sha(stage / "manifest.json")
        and record["patches"] == scene["patches"]
        and record["triangles"] == scene["triangles"]
        and record["level"] == LEVEL
        and (stage / "Content/Nagao/L_Nagao.umap").is_file(),
        "Invalid Nagao map",
    )
    return record


def _launch(stage, scene, action):
    _require(
        action in ("build", "capture")
        and stage.parent == ROOT
        and studio._local(stage) == stage,
        "Expected a private Nagao studio",
    )
    if action == "build":
        _check_project(stage, scene)
        _require(not any((stage / "Content").iterdir()), "Expected an empty project")
    else:
        _result(stage, scene)
    binary = studio.engine()
    args = studio.command(stage, binary, action)
    args[1] = str(stage / PROJECT)
    if action == "capture":
        args[2] = LEVEL
    script = stage / "Scripts" / ("bootstrap.py" if action == "build" else "capture.py")
    _require(args[-1].startswith("-ExecutePythonScript="), "Unexpected editor command")
    args = (
        subprocess.list2cmdline(args[:-1])
        + ' -ExecutePythonScript="'
        + script.as_posix()
        + '"'
    )
    log = stage / (action + ".log")
    with log.open("xb") as stream:
        subprocess.run(
            args,
            cwd=stage,
            check=True,
            stdout=stream,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    _result(stage, scene)


def _visibility(control, view):
    with Image.open(control) as a, Image.open(view) as b:
        diff = np.abs(
            np.array(a.convert("RGB"), dtype=np.int16)
            - np.array(b.convert("RGB"), dtype=np.int16)
        )
        return int((diff.max(2) > 12).sum())


def publish(stage, scene):
    record = _result(stage, scene)
    field = studio._read(FIELD)
    public = studio._read(SITE / "field.json")
    _require(
        sha(FIELD) == scene["field_sha256"]
        and sha(SITE / "field.json") == REVIEW_SHA
        and public["frame"] == scene["frame"]
        and public["patches"] == grass_review.local(field["patches"], field["origin"])
        and public["meshes"]
        == [studio._read(stage / "Exchange" / f"grass-{i}.json") for i in range(3)],
        "Studio and dashboard disagree",
    )
    frames = {}
    for name in (*STOPS, "lod0", "lod1", "lod2", "control", "startControl"):
        path = studio._local(stage / "Saved/GrassRenders" / (name + ".png"))
        with Image.open(path) as im:
            _require(
                im.format == "PNG"
                and im.size == (1280, 720)
                and np.std(im.convert("RGB")) > 5,
                "Blank studio capture: " + name,
            )
        frames[name] = path
    detail = studio._silhouette(frames)
    changed = _visibility(frames["startControl"], frames["driver"])
    result = {
        "field": sha(SITE / "field.json"),
        "engine": record["engine"],
        "stops": STOPS,
        "upper_bank": detail,
        "start_changed_pixels": changed,
        "layers": scene["review_layers"],
        "frames": {k: sha(v) for k, v in frames.items()},
    }
    _require(not (SITE / "studio").exists(), "Existing Nagao studio must be preserved")
    with TemporaryDirectory(dir=SITE, prefix="new-") as work:
        tmp = Path(work) / "studio"
        tmp.mkdir()
        for img in frames.values():
            shutil.copyfile(img, tmp / img.name)
        studio._write(tmp / "index.json", result)
        tmp.rename(SITE / "studio")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--render-only",
        action="store_true",
        help="Inspect the private frames before publishing",
    )
    parser.add_argument("--publish", type=Path, help="Previously rendered Nagao studio")
    args = parser.parse_args()
    if args.publish:
        stage = studio._local(args.publish.absolute())
        _require(stage.parent == ROOT, "Expected Nagao project")
        scene = studio._read(stage / "Exchange/scene.json")
    else:
        stage, scene = prepare()
        print(stage, flush=True)
        for action in ("build", "capture"):
            print(action, flush=True)
            _launch(stage, scene, action)
    if not args.render_only:
        print(json.dumps(publish(stage, scene), indent=2))


if __name__ == "__main__":
    main()

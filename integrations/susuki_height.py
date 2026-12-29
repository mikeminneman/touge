"""Minami UE-only matched views, reusing the frozen B43 studio as the control."""

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation

from integrations import grass_assets as art
from integrations import grass_field as field
from integrations import grass_textures as maps
from integrations import grass_unreal as studio
from touge.acr import _require
from touge.project import sha

ORIGINAL = studio.STUDY / "editor"
ROOT = studio.STUDY.parent / "minami-height"
WEB = studio.SOURCE / "brush/minami-height"
CONTROL = "50c6730321e937914a4fa7f9f7c827f6c3a5e0b4f7232bcbe6bd15028978f354"
JOB = studio.ROOT / ".work/acr/checks/85a6a4f4208c4d56b7610209066d4731/paths.json"
# Each mesh keeps the original roots, UV boundaries, width and triangle budget.
# Values are separate vertical factors for leafy fans and flower-bearing fans.
SHAPES = {
    "Cut": (1.0, 0),
    "Fringe": (1.18, 0),
    "Early": (1.10, 1.30),
    "Field": (1.19, 1.50),
    "Silver": (1.26, 1.72),
    "High": (1.36, 1.95),
    "Crest": (1.47, 2.18),
}
# Timed metres, camera offset in metres, yaw clockwise from road, pitch offset, eye height.
VIEWS = {
    "forward": (11212, 0, 0, -5, 1.33),
    "bend": (11212, 0, -35, -5, 1.33),
    "lane": (11340, 0, 21, -5, 1.33),
    "approach": (11358, 0, -46, -4, 1.33),
    "side": (11226, 0, -74, -4, 1.33),
    "shelf": (11210, -12, 12, -11, 1.50),
    "bank": (11369, -21, 138, -11, 1.50),
    "recovery": (11369, -21, 138, -6, 1.33),
    "inside": (11246, 12, -150, -6, 1.33),
    "lip": (11216, -12, 62, -5, 1.33),
    "pass": (11210, 0, -53, -6, 1.33),
    "summit": (11367, 0, -65, -2, 1.33),
}
LEVEL = "/Game/Minami/L_Mature"


def author_maps(source, dest):
    """Repaint just the flowering quadrant with low leaves and long bare culms."""
    spray = maps._Spray(2, 3)
    spray.tall = 0.49
    color, normal, spec = spray.paint(2)
    rgba = np.asarray(color, dtype="f") / 255
    rgba[:, :, :3] = ((rgba[:, :, :3] + 0.055) / 1.055) ** 2.4 * rgba[:, :, 3:]
    data = np.dstack(
        [
            maps._average(rgba, 3),
            maps._average(np.asarray(normal, dtype="f"), 3) / 255,
            maps._average(np.asarray(spec, dtype="f"), 3) / 255,
        ]
    )
    cover = float(data[:, :, 3].mean())
    small = maps._average(data, 2)
    tiles = [maps._tile(data, cover)[0], *maps._tile(small, cover)[1:]]
    for name, tile in zip(("color", "normal", "spec"), tiles, strict=True):
        with Image.open(source / (name + ".png")) as original:
            atlas = np.array(original)
        half = len(tile)
        atlas[half:, :half] = tile
        Image.fromarray(atlas).save(dest / ("long_" + name + ".png"))


def shape(model, lod):
    leaf, flower = SHAPES[model]
    base = art.mesh(lod)
    pos = np.asarray(base["pos"])
    uv = np.asarray(base["uv"])
    # The lower left tile carries the paired plumes. Remove heads on the cut lip.
    blooms = (uv[:, 0] < 0.5) & (uv[:, 1] > 0.5)
    if not flower:
        uv[blooms, 1] -= 0.5
    pos[:, 2] = np.where(
        pos[:, 2] > 0, pos[:, 2] * np.where(blooms, flower or leaf, leaf), pos[:, 2]
    )
    return dict(base, pos=pos.round(5).tolist(), uv=uv.round(8).tolist())


def heights(mesh, png):
    """Visible top of green blades and straw-coloured plumes, in local metres."""
    with Image.open(png) as src:
        image = np.asarray(src, dtype=int)
    uv = np.asarray(mesh["uv"])
    z = np.asarray(mesh["pos"])[:, 2] / 100
    green, plume = 0.0, 0.0
    for i in range(4):
        row, col = divmod(i, 2)
        tile = image[row * 512 : row * 512 + 512, col * 512 : col * 512 + 512]
        mask = tile[:, :, 3] > 25
        ids = ((uv[:, 0] > 0.5) == bool(col)) & ((uv[:, 1] > 0.5) == bool(row))
        if not ids.any():
            continue
        top = z[ids].max()

        def tip(pixels, mask=mask, top=top):
            y = np.flatnonzero((mask & pixels).any(1))[0]
            return (top + 0.1) * (1 - (y + 0.5 - 2) / 508) - 0.1

        green = max(green, tip(tile[:, :, 1] > tile[:, :, 0] + 10))
        if i == 2:
            plume = tip(tile[:, :, 0] > 165)
    return np.array([green, plume])


def distribute(xy, distance, scale, tops):
    # Contiguous waves of taller heads rather than independent random spikes.
    x, y = xy.T
    wave = (
        0.5
        + 0.22 * np.sin(0.20 * x + 0.32 * y)
        + 0.17 * np.cos(0.37 * x - 0.09 * y)
        + 0.12 * np.sin(0.7 * x - 0.3 * y)
    )
    target = (
        1.28
        + 0.51 * wave
        + 0.77 * np.maximum(wave - 0.69, 0)
        + 0.052 * np.sin(x * 27 + y * 13)
    )
    target = np.clip(target, 1.30, 1.96)
    target *= np.interp(distance, [5.4, 6.8], [0.68, 1.0])
    models = list(SHAPES)[2:]
    h = scale[:, None] * [tops[k][1] for k in models]
    cost = np.abs(h - target[:, None]) + 10 * (h > 2.0)
    selected = np.array(models)[np.argmin(cost, axis=1)]
    selected[distance < 5.4] = "Fringe"
    selected[
        (distance <= 4) | ((distance < 5.4) & (tops["Fringe"][0] * scale > 1.0))
    ] = "Cut"
    return selected


def locations(rows, scene, *, start=11200, remote=1396):
    """The same projected distances and B43 road grid as the original pilot."""
    vc = field.vc
    config = vc._read(JOB)
    prepared = Path(config["prepared"])
    preview = vc._read(field.PREVIEW / "index.json")
    _require(
        sha(field.PREVIEW / "index.json") == studio.PREVIEW
        and sha(prepared / "stage.json") == preview["hashes"]["stage.json"]
        and sha(field.FOLDER / "mesh.npz") == preview["hashes"]["mesh.npz"],
        "Changed B43 survey",
    )
    stage = vc._read(prepared / "stage.json")
    with np.load(field.FOLDER / "mesh.npz") as mesh:
        path, _ = vc.stage_preview.station_path(stage, mesh)
        origin = np.asarray(scene["origin"])
        _require(
            np.allclose(origin, mesh["origin"], rtol=0, atol=1e-6), "Changed origin"
        )
        ir = (
            vc.acr._ir(mesh["vertices"], origin[2])
            .astype("<f4")
            .reshape(len(path), -1, 3)
        )
        grid = vc.stage_preview.local(ir, origin[2])
    xy = rows[:, :2]
    t = field.sites._station(path, xy)
    i = np.searchsorted(path[:, 0], t).clip(0, len(path) - 1)
    left, right = grid[i, -1, :2], grid[i, 0, :2]
    n = left - right
    n /= np.linalg.norm(n, axis=1)[:, None]
    side = ((xy - (left + right) / 2) * n).sum(1) > 0
    d = (np.where(side[:, None], xy - left, right - xy) * n).sum(1)
    _require(
        t.min() >= start and t.max() <= start + 200 and (d > 20).sum() == remote,
        "Wrong pilot strip",
    )
    control = field.brush.registered_parent(
        vc._read(Path(config["plant_plan"])), stage, preview
    )
    return d, path[:, 1:4] + [0, 0, 1.32], np.asarray(control["targets"]) - origin


def views(scene, stops=VIEWS):
    ride = studio._read(studio.SOURCE / "ride/index.json")
    source = studio._read(studio.SOURCE / "brush/views.json")
    _require(
        sha(studio.SOURCE / "brush/views.json") == studio.VIEWS
        and sha(studio.SOURCE / "ride/index.json") == source["ride"],
        "Changed Minami camera registration",
    )
    result = {}
    for key, (s, offset, yaw, pitch, height) in stops.items():
        cam = studio._camera(np.asarray(ride["path"]), source, s, offset, yaw)
        cam["pitch"] += pitch - (-11 if offset else -5)
        cm = (np.asarray(cam.pop("eye")) - scene["anchor_enu_m"]) * [100, -100, 100]
        cm[2] += 100 * (height - (1.50 if offset else 1.33))
        result[key] = dict(cam, position_cm=cm.tolist(), height=height, turn=yaw)
    return result


def screen(rows, origin, model, collection, eyes, targets, stamp, *, strict=False):
    """Every root stays inside the pilot clearance radius. Test new vertical bounds."""
    rotation = Rotation.from_quat(rows[:, 3:7]).as_matrix()
    up = rotation[:, :, 2]
    gradient = np.c_[-up[:, 0], up[:, 1]] / up[:, 2:3]
    pivot = rows[:, 2] - origin[2]
    radius, low, top = field.envelope(pivot, gradient, rows[:, 7:])
    high = top.copy()
    safe = np.ones(len(rows), bool)
    for kind, levels in collection.items():
        ids = np.flatnonzero(model == kind)
        if not len(ids):
            continue
        points = np.vstack([level["pos"] for level in levels]) / 100
        shape = points * rows[ids, None, 7:]
        offsets = shape @ rotation[ids].transpose(0, 2, 1)
        radial = np.linalg.norm(offsets[:, :, :2], axis=-1).max(axis=1)
        safe[ids] &= radial + 0.015 <= radius[ids]
        _require(
            np.all(pivot[ids] + offsets[:, :, 2].min(1) >= low[ids]),
            "Root depth changed",
        )
        high[ids] = np.maximum(top[ids], pivot[ids] + offsets[:, :, 2].max(1) + 0.015)
    counts = {"width": int((~safe).sum())}
    xy = rows[:, :2]

    def summit(keep, ceil):
        for target in targets:
            for ids in np.array_split(
                np.flatnonzero(keep), max(6, (len(rows) + 799) // 800)
            ):
                if len(ids):
                    keep[ids] &= field.brush.summit_clear(
                        eyes, target, xy[ids], low[ids], ceil[ids], radius[ids]
                    )
        return keep

    summit(safe, high)
    counts["fuji"] = int((~safe).sum()) - counts["width"]
    ids = np.flatnonzero(safe)
    safe[ids] &= field.lake(xy[ids], radius[ids], low[ids], high[ids], stamp)
    counts["lake"] = int((~safe).sum()) - counts["width"] - counts["fuji"]
    if strict:
        _require(
            safe.all(),
            f"Combined field conflicts with protected views or width {counts}",
        )
        return counts
    # Non-flowering geometry has unchanged dimensions and a leaf-only UV tile.
    model[~safe] = "Cut"
    high[~safe] = top[~safe]
    _require(
        summit(np.ones(len(rows), bool), high).all()
        and field.lake(xy, radius, low, high, stamp).all(),
        "Unresolved protected view",
    )
    return counts


def stats(d, scale, model, tops):
    def summary(v):
        return np.percentile(v, [10, 50, 90, 100]).round(3).tolist() if len(v) else []

    was = tops["Original"] * scale[:, None]
    new = np.array([tops[k] for k in model]) * scale[:, None]
    out = {}
    for label, ids in (
        ("verge", d <= 4),
        ("transition", (d > 4) & (d < 6.8)),
        ("field", d >= 6.8),
    ):
        heights = new[ids].max(1)
        head = new[ids, 1]
        out[label] = {
            "count": int(ids.sum()),
            "original": summary(was[ids].max(1)),
            "revised": summary(heights),
            "leaf": summary(new[ids, 0]),
            "flowering": int((head > 0).sum()),
            "plume": summary(head[head > 0]),
            "tall": int((heights >= 1.7).sum()),
        }
    return out


def prepare(dest):
    _require(not dest.exists(), "Use a fresh Minami height study")
    scene = studio.verify(ORIGINAL)
    studio._result(ORIGINAL, scene)
    data = studio.STUDY / "field.json"
    _require(
        scene["field_sha256"] == sha(data) == CONTROL
        and scene["review_layers"]["touge_vermilion"] == 985,
        "Wrong original studio",
    )
    raw = studio._read(data)
    rows = np.array(raw["patches"])
    source = ORIGINAL / "Exchange"
    poses = studio._read(source / "poses.json")
    _require(
        len(poses) == len(rows) == 3905
        and np.array_equal(np.asarray(poses)[:, 3:], rows[:, 3:]),
        "Changed pilot orientations or scales",
    )
    d, eyes, targets = locations(rows, scene)
    scale = rows[:, 9] / Rotation.from_quat(rows[:, 3:7]).as_matrix()[:, 2, 2]
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        project = Path(tmp) / "lab"
        project.mkdir()
        exchange = project / "Study"
        exchange.mkdir()
        for item in studio.TEMPLATES:
            (project / item).parent.mkdir(exist_ok=True)
            shutil.copyfile(ORIGINAL / item, project / item)
        # Content only, never the old project's runtime caches or cooked files.
        shutil.copytree(ORIGINAL / "Content/Minami", project / "Content/Minami")
        author_maps(source, exchange)
        collection = {key: [shape(key, lod) for lod in range(3)] for key in SHAPES}
        tops = {
            k: heights(v[0], exchange / "long_color.png") for k, v in collection.items()
        }
        tops["Original"] = heights(art.mesh(0), source / "color.png")
        model = distribute(rows[:, :2], d, scale, tops)
        stamp = {k: raw[k] for k in ("frame", "archive", "preview")}
        counts = screen(
            rows, np.array(scene["origin"]), model, collection, eyes, targets, stamp
        )
        groups = {
            k: np.flatnonzero(model == k).tolist()
            for k in collection
            if (model == k).any()
        }
        for k in groups:
            studio._write(exchange / (k + ".json"), collection[k])
        studio._write(exchange / "poses.json", poses)
        studio._write(exchange / "groups.json", groups)
        report = {
            "control": CONTROL,
            "engine": "5.6.1",
            "cameras": views(scene),
            "count": len(rows),
            "stats": stats(d, scale, model, tops),
            "held": counts,
            "patches": {k: len(v) for k, v in groups.items()},
            "triangles": scene["triangles"],
        }
        studio._write(exchange / "report.json", report)
        studio._write(
            project / "study.json",
            {
                p.relative_to(project).as_posix(): sha(p)
                for p in project.rglob("*")
                if p.is_file()
            },
        )
        project.rename(dest)
        print(json.dumps({k: v for k, v in report.items() if k != "cameras"}, indent=2))


def verify(project):
    _require(
        studio._local(project) != ORIGINAL and project.is_relative_to(ROOT),
        "Wrong project path",
    )
    hashes = studio._read(project / "study.json")
    _require(
        all(sha(studio._local(project / f)) == digest for f, digest in hashes.items())
        and hashes["Scripts/bootstrap.py"] == sha(ORIGINAL / "Scripts/bootstrap.py"),
        "Changed control map or height study",
    )
    return studio._read(project / "Study/report.json")


def run(project, action):
    report = verify(project)
    if action == "publish":
        publish(project, report)
        return
    binary = studio.engine()
    _require(binary is not None, "Missing UE 5.6.1")
    if action == "build":
        _require(
            not (project / "Content/Minami/L_Mature.umap").exists(), "Already built"
        )
    args = studio.command(project, binary, "build" if action == "build" else "capture")
    if action == "after":
        args[2] = LEVEL
    script = Path(__file__).with_name("susuki_editor.py").resolve()
    command = [*args[:-1], "-ExecutePythonScript=" + str(script)]
    if os.name == "nt":
        command = (
            subprocess.list2cmdline(args[:-1])
            + ' -ExecutePythonScript="'
            + script.as_posix()
            + '"'
        )
    saved = project / "Saved"
    saved.mkdir(exist_ok=True)
    receipt = saved / (action + ".json")
    _require(not receipt.exists(), "A completed pass exists")
    with (saved / (action + ".log")).open("w") as log:
        subprocess.run(
            command, cwd=project, stdout=log, stderr=subprocess.STDOUT, check=True
        )
    verify(project)
    _require(
        receipt.exists() and studio._read(receipt)["count"] == report["count"],
        "Missing Unreal receipt. See " + action + ".log",
    )
    print("Verified", action, flush=True)


def _pixels(path):
    with Image.open(path) as frame:
        _require(
            frame.size == (1920, 1080) and frame.format == "PNG", "Missing 1080p render"
        )
        rgb = np.asarray(frame.convert("RGB"), dtype=np.int16)
        _require(rgb.std() > 10, "Blank render")
        return rgb


def compare(original, revised, bare, other):
    background = np.abs(bare - other).max(axis=2)
    _require(float((background > 3).mean()) < 0.0001, "Bare cameras or light disagree")
    return {
        "bare_changed": int((background > 3).sum()),
        "changed": int((np.abs(original - revised).max(axis=2) > 12).sum()),
        "before": int((np.abs(original - bare).max(axis=2) > 12).sum()),
        "after": int((np.abs(revised - other).max(axis=2) > 12).sum()),
    }


def publish(project, report, destination=WEB, *, points=None):
    _require(not destination.exists(), "Use an empty comparison destination")
    saved = project / "Saved"
    for action in ("build", "before", "after"):
        rec = studio._read(saved / (action + ".json"))
        _require(
            rec["control"] == (CONTROL if points is None else report["control"])
            and rec["engine"].split("-")[0] == "5.6.1"
            and rec["count"]
            == (
                report.get("original_count", 3905)
                if action == "before"
                else report["count"]
            )
            and rec["action"] == action,
            "Unverified Unreal pass",
        )
    with TemporaryDirectory(dir=destination.parent) as td:
        folder = Path(td) / "height"
        folder.mkdir()
        for name, view in report["cameras"].items():

            def frame(side, suffix="", name=name):
                return saved / side / (name + suffix + ".png")

            diff = compare(
                *[
                    _pixels(frame(side, suffix))
                    for suffix in ("", "-bare")
                    for side in ("before", "after")
                ]
            )
            view["diff"] = diff
            view["images"] = {}
            print(name, diff)
            for side in ("before", "after"):
                path = frame(side)
                view["images"][side] = sha(path)
                shutil.copyfile(path, folder / (name + "-" + side + ".png"))
        if points is not None:
            studio._write(folder / "gaps.json", points)
            report["map_sha256"] = sha(folder / "gaps.json")
        studio._write(folder / "index.json", report)
        folder.rename(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "actions", choices=["prepare", "build", "before", "after", "publish"], nargs="+"
    )
    parser.add_argument("--folder", default="studio")
    args = parser.parse_args()
    _require(args.folder.isidentifier(), "Invalid study name")
    project = ROOT / args.folder
    for action in args.actions:
        if action == "prepare":
            prepare(project)
        else:
            run(project, action)

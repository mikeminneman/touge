"""Build the separate Minami and Nagao visual pilots with ground infill.

Outputs are original inputs for the lead's native writer. No packing, install or
stage edits. Run the two configurations independently or in sequence.
"""

import argparse
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation

from integrations import grass_assets as art
from integrations import grass_textures as tex
from integrations import grass_unreal as ue
from integrations import nagao_studio as nagao
from integrations import susuki_height as height
from integrations import sward
from touge.acr import _require
from touge.project import sha

NAGAO = {
    "bend": (98, 0, -20, -5, 1.33),
    "hollow": (0, 0, 0, -5, 1.33),
    "shoulder": (100, 0, -58, -5, 1.33),
    "side": (160, 0, -72, -6, 1.33),
    "approach": (65, 0, 30, -5, 1.33),
    "bank": (120, 12, -135, -11, 1.5),
    "recovery": (162, -12, 120, -6, 1.33),
    "inside": (95, -12, 75, -5, 1.33),
}
SOURCE = height.ROOT / "studio/Study"
WEB = ue.SOURCE / "brush/groundcover"


def textures(folder):
    tiles = [tex._samples(i, 3) for i in range(4)]
    spray = tex._Spray(2, 3)
    spray.tall = 0.49
    color, normal, spec = spray.paint(2)
    rgb = np.asarray(color, dtype="f") / 255
    rgb[:, :, :3] = ((rgb[:, :, :3] + 0.055) / 1.055) ** 2.4 * rgb[:, :, 3:]
    tiles[2] = np.dstack(
        [
            tex._average(rgb, 3),
            tex._average(np.asarray(normal, dtype="f"), 3) / 255,
            tex._average(np.asarray(spec, dtype="f"), 3) / 255,
        ]
    )
    area = [float(t[:, :, 3].mean()) for t in tiles]
    levels = {"color": [], "normal": [], "spec": []}
    while len(tiles[0]) > 1:
        data = [tex._tile(t, cover) for t, cover in zip(tiles, area, strict=True)]
        for name, (a, b, c, d) in zip(levels, zip(*data, strict=True), strict=True):
            if name == "color" or len(a) < tex.SIDE:
                levels[name].append(np.vstack([np.hstack([a, b]), np.hstack([c, d])]))
        tiles = [tex._average(tile, 2) for tile in tiles]
    tiny = np.vstack(tiles).reshape(2, 2, -1)
    for small in (tiny, tex._average(tiny, 2)):
        for chain, mip in zip(
            levels.values(), tex._tile(small, sum(area) / 4), strict=True
        ):
            chain.append(mip)
    for name, chain in levels.items():
        with Image.open(SOURCE / ("long_" + name + ".png")) as original:
            _require(
                np.array_equal(np.array(original), chain[0]),
                "Original authoring maps changed",
            )
        (folder / (name + ".dds")).write_bytes(tex.dds(chain, name))
        _require(
            (folder / (name + ".dds")).read_bytes()[:4] == b"DDS ", "Missing map header"
        )
    return levels


def assets(trial):
    dest = sward.ROOT / trial / "assets"
    _require(not dest.exists(), "Use a fresh foliage input folder")
    with TemporaryDirectory(dir=dest.parent) as td:
        folder = Path(td) / "assets"
        folder.mkdir()
        levels = textures(folder)
        for key in [*height.SHAPES, "Cover"]:
            target = folder / key
            target.mkdir()
            shapes = (
                ue._read(SOURCE / (key + ".json"))
                if key != "Cover"
                else [sward.mesh(i) for i in range(3)]
            )
            for i, model in enumerate(shapes):
                ue._write(target / f"grass-{i}.json", model)
            (target / "grass.glb").write_bytes(art.glb(shapes[0], levels))
        check = {
            p.relative_to(folder).as_posix(): sha(p)
            for p in folder.rglob("*")
            if p.is_file()
        }
        ue._write(folder / "hashes.json", check)
        folder.rename(dest)


def instances(name, raw, rows, groups):
    out = {}
    for key, ids in groups.items():
        item = []
        for i in ids:
            x, y, z, a, b, c, w, sx, sy, sz = rows[i]
            tr = {
                "position": [x, z, -y],
                "rotation": [-a, -c, -b, w],
                "scale": [sx, sz, sy],
                "matrix": None,
            }
            if i < len(raw["instances"]):
                ref = raw["instances"][i]
                _require(tr == ref["transform"], "Changed original transform")
                uid = ref["id"]
            else:
                uid = "sward_" + sward.gf.native.digest([name, x, y])[:16]
            item.append(
                {
                    "id": uid,
                    "template": "touge_susuki_" + key.lower(),
                    "kind": "basic",
                    "tag": None,
                    "transform": tr,
                }
            )
        out[key] = item
    _require(
        len({o["id"] for group in out.values() for o in group}) == len(rows),
        "Duplicate vegetation identity",
    )
    return out


def prepare(base, name):
    project = base / "studio"
    _require(not project.exists(), "Preserve prior studio")
    if name == "Minami":
        original = height.ORIGINAL
        raw = ue._read(ue.STUDY / "field.json")
        scene = ue.verify(original)
        cameras = {
            k: v
            for k, v in height.VIEWS.items()
            if k
            in (
                "bend",
                "side",
                "lane",
                "approach",
                "bank",
                "shelf",
                "recovery",
                "inside",
            )
        }
    else:
        (original,) = [
            p for p in nagao.ROOT.iterdir() if (p / "Saved/GrassReview.json").is_file()
        ]
        raw = ue._read(nagao.FIELD)
        scene = ue._read(original / "Exchange/scene.json")
        nagao._check_project(original, scene)
        _require(
            scene["field_sha256"] == nagao.FIELD_SHA == sha(nagao.FIELD),
            "Unregistered Nagao",
        )
        cameras = NAGAO
    rows = np.array(raw["patches"])
    original_count = len(rows)
    _require(original_count == scene["patches"], "Missing original roots")
    origin = np.asarray(scene["origin"])
    anchor = np.asarray(scene["anchor_enu_m"])
    audit = ue._read(base / "audit.json")
    extra = np.asarray(ue._read(base / "cover.json"))
    _require(
        len(extra) == audit["additional"]
        and audit["origin"] == origin.tolist()
        and audit["timestamp_range"] == list(sward.BANDS[name]),
        "Incorrect cover register",
    )
    d, eyes, targets = height.locations(
        rows, scene, start=sward.BANDS[name][0], remote=raw["stats"]["beyond_20_m"]
    )
    scale = rows[:, 9] / Rotation.from_quat(rows[:, 3:7]).as_matrix()[:, 2, 2]
    models = {k: ue._read(SOURCE / (k + ".json")) for k in height.SHAPES}
    tops = {
        k: height.heights(m[0], SOURCE / "long_color.png") for k, m in models.items()
    }
    tops["Original"] = height.heights(art.mesh(0), original / "Exchange/color.png")
    types = height.distribute(rows[:, :2], d, scale, tops)
    holds = height.screen(
        rows,
        origin,
        types,
        models,
        eyes,
        targets,
        {k: raw[k] for k in ("archive", "frame", "preview")},
    )
    groups = {
        k: np.flatnonzero(types == k).tolist() for k in models if (types == k).any()
    }
    if name == "Minami":
        _require(
            groups == ue._read(SOURCE / "groups.json"), "Minami height control changed"
        )
    combined = np.vstack([rows, extra])
    groups["Cover"] = list(range(len(rows), len(combined)))
    models["Cover"] = [sward.mesh(i) for i in range(3)]
    poses = combined.copy()
    poses[:, 2] -= origin[2]
    poses[:, :3] = (poses[:, :3] - anchor) * [100, -100, 100]
    _require(
        np.allclose(
            poses[:original_count],
            ue._read(original / "Exchange/poses.json"),
            atol=1e-6,
            rtol=0,
        ),
        "Changed studio poses",
    )
    native = instances(name, raw, combined.tolist(), groups)
    low_triangles = [len(m["indices"]) // 3 for m in models["Cover"]]
    report = {
        "profile": name,
        "control": scene["field_sha256"],
        "original_count": original_count,
        "cameras": height.views(scene, cameras),
        "count": len(combined),
        "stats": height.stats(d, scale, types, tops),
        "held": holds,
        "patches": {k: len(v) for k, v in groups.items()},
        "triangles": [120, 56, 24],
        "low_triangles": low_triangles,
        "audit": audit,
    }
    with TemporaryDirectory(dir=base) as temp:
        tmp = Path(temp) / "studio"
        study = tmp / "Study"
        study.mkdir(parents=True)
        for f in ue.TEMPLATES:
            target = f.replace("Minami", name)
            (tmp / target).parent.mkdir(exist_ok=True)
            shutil.copyfile(original / target, tmp / target)
        shutil.copytree(original / "Content" / name, tmp / "Content" / name)
        for key in groups:
            ue._write(study / (key + ".json"), models[key])
        for f in ("long_color.png", "long_normal.png", "long_spec.png"):
            shutil.copyfile(SOURCE / f, study / f)
        ue._write(study / "poses.json", poses.tolist())
        ue._write(study / "groups.json", groups)
        ue._write(study / "report.json", report)
        ue._write(
            study / "native.json",
            {
                "control": scene["field_sha256"],
                "frame": scene["frame"],
                "origin": origin.tolist(),
                "site": name,
                "template_root": "/Game/TougeBrush/Sward",
                "material": "MI_susuki",
                "collision": False,
                "cull_cm": [10000, 15000],
                "groups": native,
            },
        )
        ue._write(
            tmp / "study.json",
            {
                p.relative_to(tmp).as_posix(): sha(p)
                for p in tmp.rglob("*")
                if p.is_file()
            },
        )
        tmp.rename(project)
    print(
        name,
        "groups",
        report["patches"],
        "outer height",
        report["stats"]["field"],
        flush=True,
    )


def render(base, name, action):
    project = base / "studio"
    binary = ue.engine()
    _require(
        binary is not None
        and project.resolve() == project
        and project.is_relative_to(sward.ROOT),
        "Invalid editor",
    )
    args = ue.command(project, binary, "build" if action == "build" else "capture")
    args[1] = str(project / (name + "Grass.uproject"))
    if action != "build":
        args[2] = "/Game/" + name + "/L_" + ("Mature" if action == "after" else name)
    script = Path(height.__file__).with_name("susuki_editor.py")
    saved = project / "Saved"
    saved.mkdir(exist_ok=True)
    receipt = saved / (action + ".json")
    _require(not receipt.exists(), "Preserve completed pass")
    cmd = [*args[:-1], "-ExecutePythonScript=" + str(script)]
    if os.name == "nt":
        cmd = (
            subprocess.list2cmdline(args[:-1])
            + ' -ExecutePythonScript="'
            + script.as_posix()
            + '"'
        )
    with (saved / (action + ".log")).open("w") as stream:
        subprocess.run(
            cmd, cwd=project, stdout=stream, stderr=subprocess.STDOUT, check=True
        )
    report = ue._read(project / "Study/report.json")
    _require(
        receipt.exists()
        and ue._read(receipt)["count"]
        == report["original_count" if action == "before" else "count"],
        f"Unverified {name} {action}. Check {saved}",
    )
    print(name, action, "passed", flush=True)


def verify(base, name):
    """Reread the native inputs and screen the final combined populations."""
    study = base / "studio/Study"
    report = ue._read(study / "report.json")
    native = ue._read(study / "native.json")
    groups = ue._read(study / "groups.json")
    assets = base.parent / "assets"
    for file, digest in ue._read(assets / "hashes.json").items():
        _require(sha(assets / file) == digest, "Modified native input")
    raw_path = ue.STUDY / "field.json" if name == "Minami" else nagao.FIELD
    _require(sha(raw_path) == report["control"] == native["control"], "Wrong control")
    raw = ue._read(raw_path)
    rows = np.array(raw["patches"])
    full = np.vstack([rows, ue._read(base / "cover.json")])
    _require(
        instances(name, raw, full.tolist(), groups) == native["groups"], "Wrong export"
    )
    _, eyes, targets = height.locations(
        rows, native, start=sward.BANDS[name][0], remote=raw["stats"]["beyond_20_m"]
    )
    models = {}
    labels = np.full(len(full), "", dtype="U12")
    for key, ids in groups.items():
        levels = [ue._read(assets / key / f"grass-{i}.json") for i in range(3)]
        _require(
            levels == ue._read(study / (key + ".json")),
            "Studio and export geometry differ",
        )
        models[key] = levels
        labels[ids] = key
    _require((labels != "").all(), "Omitted pilot root")
    result = height.screen(
        full,
        np.asarray(native["origin"]),
        labels,
        models,
        eyes,
        targets,
        {k: raw[k] for k in ("archive", "frame", "preview")},
        strict=True,
    )
    checks = {
        "path_samples": len(eyes),
        "conflicts": result,
        "native": sha(study / "native.json"),
        "assets": sha(assets / "hashes.json"),
        "samples": sha(base / "samples.npz"),
    }
    ue._write(base / "verified.json", checks)
    print(name, checks, flush=True)


def diagram(audit, records):
    from collections import Counter

    reasons = records["reason"].tolist()
    _require(
        Counter(reasons) == audit["counts"]
        and len(reasons) == audit["samples"]
        and set(reasons) <= set(sward.LABELS)
        and np.isfinite(records["edge"]).all()
        and np.isfinite(records["timed"]).all()
        and ((records["edge"] >= 0) & (records["edge"] <= 32)).all()
        and (
            (records["timed"] >= audit["timestamp_range"][0])
            & (records["timed"] <= audit["timestamp_range"][1])
        ).all(),
        "Unregistered gap sample",
    )
    legend = list(sward.LABELS)
    return {
        "keys": legend,
        "labels": sward.LABELS,
        "unknown": list(sward.UNKNOWN),
        "points": [
            [round(t, 2), round(-edge if left else edge, 2), legend.index(label)]
            for t, edge, left, label in zip(
                records["timed"].tolist(),
                records["edge"].tolist(),
                records["left"],
                reasons,
                strict=True,
            )
        ],
    }


def review(base, name):
    studio = base / "studio"
    report = ue._read(studio / "Study/report.json")
    checks = ue._read(base / "verified.json")
    _require(
        checks["native"] == sha(studio / "Study/native.json")
        and checks["samples"] == sha(base / "samples.npz")
        and checks["assets"] == sha(base.parent / "assets/hashes.json")
        and not any(checks["conflicts"].values()),
        "Unverified export",
    )
    report.update(engine="5.6.1", verification=checks)
    with np.load(base / "samples.npz") as records:
        points = diagram(report["audit"], records)
    WEB.mkdir(exist_ok=True)
    height.publish(studio, report, WEB / name, points=points)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("trial")
    cli.add_argument(
        "actions",
        nargs="+",
        choices=["assets", "prepare", "build", "before", "after", "verify", "review"],
    )
    cli.add_argument("--site", choices=tuple(sward.BANDS))
    args = cli.parse_args()
    _require(args.trial.isidentifier(), "Invalid trial")
    for action in args.actions:
        if action == "assets":
            assets(args.trial)
        else:
            for name in [args.site] if args.site else ["Nagao", "Minami"]:
                base = sward.ROOT / args.trial / name
                if action == "prepare":
                    prepare(base, name)
                elif action == "verify":
                    verify(base, name)
                elif action == "review":
                    review(base, name)
                else:
                    render(base, name, action)

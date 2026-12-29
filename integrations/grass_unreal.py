"""Build and check a private Minami authoring project. No ACR installation input."""

import argparse
import json
import os
import shutil
import subprocess
import time
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import trimesh
from PIL import Image

from integrations import verge_sites, visual_native
from touge.acr import _require
from touge.project import sha

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / ".work/reviews/brush/grass"
SOURCE = ROOT / "site/generated/projects/skyline"
TEMPLATE = Path(__file__).with_name("grass_editor")
PREVIEW = "33071123a5d615029ea09efd55387ce42f9ccc182cd91c352aea24b511bb0a58"
VIEWS = "e20b9f90db243ad64dbc4bd8b840f664b9055a7e890b7e8b1bbbff4cce12452a"
PROJECT = "MinamiGrass.uproject"
LEVEL = "/Game/Minami/L_Minami"
SURFACES = ("road", "ground", "paint", "touge_vermilion")
FILES = ("color.png", "normal.png", "spec.png", "grass.glb") + tuple(
    f"grass-{i}.json" for i in range(3)
)
# Timed metres, signed lateral offset in metres, clockwise yaw in degrees.
# Keep these paired with the five stops on the field review page.
STOPS = {
    "driver": (11340, 0, 21),
    "bend": (11212, 0, -35),
    "meadow": (11210, -12, 12),
    "bank": (11369, -21, 138),
    "close": (11246, 12, -150),
}
TEMPLATES = (
    PROJECT,
    "Config/DefaultEngine.ini",
    "Config/DefaultGame.ini",
    "Scripts/bootstrap.py",
)


def _read(path):
    return json.loads(path.read_bytes())


def _write(path, data):
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(data, stream, allow_nan=False, separators=(",", ":"))


def _local(path):
    _require(
        path.resolve() == path and not path.is_symlink(),
        "Linked or indirect project path",
    )
    return path


def _position(path, distance):
    return np.array([np.interp(distance, path[:, 0], axis) for axis in path[:, 1:4].T])


def _camera(path, views, timed, offset=0, look=None):
    """Match brush.mjs offsetCamera and stage-model.mjs camera in the original ENU."""
    d = np.interp(timed, views["timed"], np.arange(len(views["timed"])))
    east, north, up = _position(path, d)
    x, y, z = _position(path, d + 5) - _position(path, d - 2)
    angle = np.arctan2(y, x)
    pitch = np.degrees(np.arctan2(z, np.hypot(x, y)))
    height, lateral, turn, tilt = 1.33, -1.45, 0, -5
    if offset:
        h = views["height"][views["offsets"].index(offset)]
        i = int(d)
        _require(None not in h[i : i + 2], "Recovery camera has no ground")
        ground = np.interp(d, [i, i + 1], h[i : i + 2])
        slope = 0 if h[i + 7] is None else np.degrees(np.arctan2(h[i + 7] - ground, 7))
        height, lateral = 1.6 + ground, offset
        turn, tilt = -np.sign(offset) * 18, np.clip(slope, -16, 28) - 6
        if look is not None:
            height, tilt = 1.5 + ground, -11
    if look is not None:
        turn = look
    return {
        "timed_m": timed,
        "offset_m": offset,
        "fov": 81,
        "eye": [
            east + lateral * np.sin(angle),
            north - lateral * np.cos(angle),
            up + height,
        ],
        "yaw": float(-np.degrees(angle) + turn),
        "pitch": float(pitch + tilt),
    }


def _check_bands(layers, triangles=985, boundary=861):
    """B43's transverse bands replace asphalt triangles, leaving holes if omitted."""

    def edges(layer):
        xyz = list(map(tuple, layer["pos"]))
        f = np.asarray(layer["indices"]).reshape(-1, 3)
        return Counter(
            (xyz[a], xyz[b])
            for a, b in zip(f.ravel(), np.roll(f, -1, axis=1).ravel(), strict=True)
        )

    bands = layers.get("touge_vermilion")
    _require(
        bands and len(bands["indices"]) == 3 * triangles,
        "Missing Minami transverse bands",
    )
    painted = edges(bands)
    road = edges(layers["road"])
    outside = [(b, a) for (a, b) in painted if not painted[b, a]]
    _require(
        len(outside) == boundary
        and all(v == 1 for v in painted.values())
        and all(road[e] == 1 and not road[e[::-1]] for e in outside),
        "Unpaired Minami band edge",
    )


def _survey(source):
    preview = source / "history/b43"
    ride_file, view_file = source / "ride/index.json", source / "brush/views.json"
    _require(
        sha(preview / "index.json") == PREVIEW and sha(view_file) == VIEWS,
        "Unregistered Build 43 preview",
    )
    index, ride, views = map(_read, (preview / "index.json", ride_file, view_file))
    _require(
        index["frame"] == ride["frame"] == views["frame"]
        and ride["origin"] == index["origin"]
        and views["preview"] == PREVIEW
        and views["ride"] == sha(ride_file)
        and index["archive"] == 43
        and index["axes"] == "ENU",
        "Survey, ride and Minami views disagree",
    )
    path = np.asarray(ride["path"])
    times = np.asarray(views["timed"])
    _require(
        np.all(np.diff(times) > 0) and times[0] < 11160 and times[-1] > 11460,
        "Incomplete Minami path",
    )
    begin, end = np.interp([11160, 11460], times, np.arange(len(times)))
    strip = path[(path[:, 0] >= begin) & (path[:, 0] <= end), 1:3]
    lo, hi = strip.min(0) - 50, strip.max(0) + 50
    cameras = [_camera(path, views, t) for t in range(11200, 11401, 25)]
    cameras += [_camera(path, views, 11300, k) for k in (-12, 12, -21, 21)]
    cameras += [
        dict(_camera(path, views, *values), stop=name) for name, values in STOPS.items()
    ]
    anchor = np.rint(cameras[4]["eye"])
    for c in cameras:
        c["position_cm"] = (
            (np.array(c.pop("eye")) - anchor) * [100, -100, 100]
        ).tolist()
    layers = {}
    for name in SURFACES:
        vertices, faces = verge_sites._mesh(preview, index, name)
        xy = vertices[faces, :2]
        keep = np.all((xy.max(1) > lo) & (xy.min(1) < hi), axis=1)
        ids, inverse = np.unique(faces[keep].ravel(), return_inverse=True)
        p, f = vertices[ids], inverse.reshape(-1, 3)
        if name == "ground":
            terrain = p, f
        _require(len(f) > 0, "Missing surveyed layer")
        # Keep whole triangles. UE reverses the cross product, matching the Y reflection.
        data = ((p - anchor) * [100, -100, 100]).astype("<f4")
        a, b, c = data[f].astype(float).transpose(1, 0, 2)
        _require(
            np.all(np.cross(b - a, c - a)[:, 2] < 0),
            "Reversed or collapsed survey triangle",
        )
        # Mean sRGB of the Touge vermilion proxy. No texture import is needed.
        colour = (
            "#7b4a3f"
            if name == "touge_vermilion"
            else next(m["color"] for m in index["meshes"] if m["name"] == name)
        )
        layers[name] = {
            "pos": data.tolist(),
            "indices": inverse.tolist(),
            "color": colour,
        }
    _check_bands(layers)
    return index, anchor, layers, terrain, cameras


def _poses(field, index, anchor, terrain):
    _require(
        field["archive"] == 43
        and field["preview"] == PREVIEW
        and field["frame"] == index["frame"]
        and field["origin"] == index["origin"]
        and field["timed_m"] == [11200, 11400],
        "Wrong Minami frame or interval",
    )
    _require(
        visual_native.digest(field["instances"]) == field["instances_sha256"]
        and all(
            t["template"] == "touge_susuki" and t["transform"]["matrix"] is None
            for t in field["instances"]
        ),
        "Stale or incompatible grass instances",
    )
    rows = np.asarray(field["patches"], dtype=float)
    _require(
        rows.shape == (field["count"], 10)
        and len(rows) > 0
        and np.isfinite(rows).all()
        and (rows[:, 7:] > 0).all()
        and np.allclose(np.linalg.norm(rows[:, 3:7], axis=1), 1, rtol=0, atol=2e-7)
        and len(np.unique(rows[:, :2], axis=0)) == len(rows),
        "Invalid grass transforms",
    )
    native = np.array(
        [
            t["transform"]["position"]
            + t["transform"]["rotation"]
            + t["transform"]["scale"]
            for t in field["instances"]
        ]
    )
    expected = rows[:, [0, 2, 1, 3, 5, 4, 6, 7, 9, 8]] * [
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
    _require(np.array_equal(native, expected), "Editor and stage transforms disagree")
    # X and Y are local metres, but input height is absolute. Rotations and
    # scales are already UE components in east/south/up order. Never mirror twice.
    rows[:, 2] -= index["origin"][2]
    surface, _ = verge_sites._surface(*terrain, rows[:, :2])
    gap = np.abs(surface - rows[:, 2])
    _require(np.all(gap <= 0.101), "Grass root outside the displayed ground")
    rows[:, :3] = (rows[:, :3] - anchor) * [100, -100, 100]
    return rows.tolist(), float(gap.max())


def _geometry(data):
    vertices, uv, idx = map(np.asarray, (data["pos"], data["uv"], data["indices"]))
    _require(
        vertices.ndim == 2
        and vertices.shape[1] == 3
        and np.isfinite(vertices).all()
        and uv.shape == (len(vertices), 2)
        and ((uv >= 0) & (uv <= 1)).all()
        and idx.ndim == 1
        and idx.size > 0
        and idx.size % 3 == 0
        and idx.dtype.kind in "ui"
        and idx.min() >= 0
        and idx.max() < len(vertices),
        "Invalid grass buffers",
    )
    a, b, c = vertices[idx.reshape(-1, 3)].transpose(1, 0, 2)
    _require(
        np.all(np.linalg.norm(np.cross(b - a, c - a), axis=1) > 1e-8)
        and np.linalg.norm(vertices[:, :2], axis=1).max() <= 145.01
        and -10.01 <= vertices[:, 2].min() <= 0
        and 10 <= vertices[:, 2].max() <= 105.01,
        "Invalid grass envelope, scale or winding area",
    )
    return idx.size // 3


def _assets(folder):
    maps = {}
    for name, size, mode in (
        ("color", 1024, "RGBA"),
        ("normal", 512, "RGBA"),
        ("spec", 512, "RGB"),
    ):
        with Image.open(folder / (name + ".png")) as image:
            _require(
                image.format == "PNG"
                and image.size == (size, size)
                and image.mode == mode,
                f"Unexpected {name} channels or dimensions",
            )
            image.load()
            maps[name] = np.array(image)
            if name == "color":
                low, high = image.getextrema()[3]
                _require(low < 25 < high, "Missing grass alpha mask")
    levels = [_read(folder / f"grass-{i}.json") for i in range(3)]
    lods = [_geometry(lod) for lod in levels]
    _require(lods[0] > lods[1] > lods[2] > 0, "Expected decreasing grass LOD costs")
    (mesh,) = trimesh.load_scene(folder / "grass.glb", process=False).geometry.values()
    mat = mesh.visual.material
    normals = maps["normal"][:, :, :3].copy()
    normals[:, :, 1] = (
        255 - normals[:, :, 1]
    )  # glTF uses the other tangent Y convention.
    _require(
        np.array_equal(mesh.faces.ravel(), levels[0]["indices"])
        and np.allclose(
            mesh.vertices[:, [0, 2, 1]] * 100, levels[0]["pos"], atol=0.00001, rtol=0
        )
        and np.allclose(
            mesh.visual.uv * [1, -1] + [0, 1], levels[0]["uv"], atol=1e-7, rtol=0
        )
        and mat.doubleSided
        and mat.alphaMode == "MASK"
        and mat.alphaCutoff == 0.10
        and np.array_equal(mat.baseColorTexture, maps["color"])
        and np.array_equal(mat.normalTexture, normals)
        and np.array_equal(
            np.asarray(mat.metallicRoughnessTexture)[:, :, 1], maps["normal"][:, :, 3]
        )
        and np.all(np.ptp(maps["spec"], axis=2) == 0),
        "Grass GLB and UE buffers or material maps disagree",
    )
    return lods


def prepare(study=STUDY, source=SOURCE):
    target = _local(study / "editor")
    _require(
        not target.exists(),
        "Use check to inspect the existing project. It will not be replaced.",
    )
    field = _local(study / "field.json")
    sources = {f: _local(study / "assets" / f) for f in FILES}
    hashes = {file: sha(file) for file in [field, *sources.values()]}
    index, anchor, layers, terrain, cameras = _survey(source)
    patches = _read(field)
    poses, error = _poses(patches, index, anchor, terrain)
    lods = _assets(study / "assets")
    scene = {
        "archive": 43,
        "frame": index["frame"],
        "origin": index["origin"],
        "preview": PREVIEW,
        "anchor_enu_m": anchor.tolist(),
        "field_sha256": hashes[field],
        "credits": patches["credits"],
        "patches": len(poses),
        "max_ground_delta_m": error,
        "triangles": lods,
        "cameras": cameras,
        "review_layers": {
            name: len(layer["indices"]) // 3 for name, layer in layers.items()
        },
    }
    with TemporaryDirectory(dir=study) as tmp:
        project = Path(tmp) / "MinamiGrass"
        for d in ("Config", "Content", "Scripts", "Exchange"):
            (project / d).mkdir(parents=True)
        for f in TEMPLATES:
            shutil.copyfile(TEMPLATE / f, project / f)
        payload = project / "Exchange"
        for f, path in sources.items():
            shutil.copyfile(path, payload / f)
            _require(
                sha(payload / f) == hashes[path], "Grass exchange changed during copy"
            )
        for name, mesh in layers.items():
            _write(payload / f"{name}.json", mesh)
        _write(payload / "poses.json", poses)
        _write(payload / "scene.json", scene)
        _write(
            project / "manifest.json",
            {
                str(p.relative_to(project).as_posix()): sha(p)
                for p in sorted(project.rglob("*"))
                if p.is_file()
            },
        )
        _require(
            all(sha(f) == stamp for f, stamp in hashes.items()), "Grass inputs changed"
        )
        verify(project)
        project.rename(target)
    return target


def verify(project):
    """Check the generated project without loading engine modules or installed games."""
    _local(project)
    _require(_local(project / "Content").is_dir(), "Missing editor Content")
    names = [*FILES, "scene.json", "poses.json", *(s + ".json" for s in SURFACES)]
    checks = _read(_local(project / "manifest.json"))
    _require(
        set(checks) == set(TEMPLATES) | {"Exchange/" + s for s in names}
        and all(sha(_local(project / f)) == digest for f, digest in checks.items())
        and all(checks[f] == sha(TEMPLATE / f) for f in TEMPLATES),
        "Stale editor project, script or exchange",
    )
    folder = project / "Exchange"
    scene = _read(folder / "scene.json")
    _require(
        scene["preview"] == PREVIEW
        and scene["triangles"] == _assets(folder)
        and len(_read(folder / "poses.json")) == scene["patches"],
        "Wrong Minami assets or placements",
    )
    return scene


def engine(root=None):
    candidates = (
        [root]
        if root
        else [
            Path.home() / "Epic Games/UE_5.6",
            Path(os.environ.get("ProgramFiles", "C:/Program Files"))
            / "Epic Games/UE_5.6",
        ]
    )
    installs = (
        Path(os.environ.get("ProgramData", "C:/ProgramData"))
        / "Epic/UnrealEngineLauncher/LauncherInstalled.dat"
    )
    if not root and installs.is_file():
        candidates += [
            Path(x["InstallLocation"])
            for x in _read(installs)["InstallationList"]
            if x["AppName"] == "UE_5.6"
        ]
    for base in candidates:
        version = base / "Engine/Build/Build.version"
        binary = base / "Engine/Binaries/Win64"
        if version.is_file() and all(
            (binary / f).is_file() for f in ("UnrealEditor.exe", "UnrealEditor-Cmd.exe")
        ):
            v = _read(version)
            if [v.get(k + "Version") for k in ("Major", "Minor", "Patch")] == [5, 6, 1]:
                return binary.resolve()
    return None


def command(project, binary, action):
    """Return argument vectors for the separate editor project only."""
    _require(
        action in ("open", "build", "cook", "capture") and binary is not None,
        "UE 5.6.1 editor is required",
    )
    editor = binary / (
        "UnrealEditor.exe" if action == "open" else "UnrealEditor-Cmd.exe"
    )
    args = [str(editor), str(project / PROJECT)]
    if action == "open":
        return args + [LEVEL, "-NoP4", "-NoSplash"]
    if action == "build":
        args += ["/Engine/Maps/Entry"]
    elif action == "capture":
        args += [LEVEL, "-NoTextureStreaming"]
    args += [
        "-NoP4",
        "-NoSplash",
        "-unattended",
        "-nosound",
        "-stdout",
        "-FullStdOutLogOutput",
        "-CoreLimit=4",
    ]
    if action in ("build", "capture"):
        script = (
            project / "Scripts/bootstrap.py"
            if action == "build"
            else TEMPLATE / "Scripts/capture.py"
        )
        return args + ["-RenderOffscreen", "-ExecutePythonScript=" + str(script)]
    return args + [
        "-run=Cook",
        "-TargetPlatform=Windows",
        "-Map=" + LEVEL,
        "-unversioned",
    ]


def _result(project, scene):
    receipt = _read(_local(project / "Saved/GrassReview.json"))
    _require(
        receipt["manifest"] == sha(project / "manifest.json")
        and receipt["patches"] == scene["patches"]
        and receipt["triangles"] == scene["triangles"]
        and _local(project / "Content/Minami/L_Minami.umap").is_file(),
        "Unverified editor output",
    )


def _renders(project):
    captures = _local(project / "Saved/GrassRenders")
    paths = {}
    for stop in (*STOPS, "lod0", "lod1", "lod2", "control"):
        path = _local(captures / (stop + ".png"))
        with Image.open(path) as im:
            _require(
                im.format == "PNG"
                and im.size == (1280, 720)
                and np.std(im.convert("RGB")) > 5,
                "Missing or blank editor capture " + stop,
            )
        paths[stop] = path
    _require(
        len({sha(p) for p in paths.values()}) == len(paths),
        "Duplicate studio frames. Check the grass visibility and LOD switches.",
    )
    return paths


def _silhouette(frames):
    """Compare matched upper bank pixels with a no-grass camera control."""

    def rgb(name):
        with Image.open(frames[name]) as img:
            return np.asarray(img.convert("RGB"), dtype=np.int16)

    control = rgb("control")
    masks = {
        name: np.max(np.abs(rgb(name) - control), axis=2) > 12
        for name in ("lod0", "lod1", "lod2", "bank")
    }
    full = masks["lod0"]
    _require(full.any() and not full.all(), "Empty or mismatched bare hillside")
    return {
        name: {
            "pixels": int(mask.sum()),
            "retained": float(mask[full].mean()),
            "extra": int((mask & ~full).sum()),
        }
        for name, mask in masks.items()
    }


def studio_review(project, scene, dest):
    """Publish only local studio PNGs on the same registered pilot as the browser."""
    from integrations.grass_review import PINS

    _require(
        scene["field_sha256"] == PINS["field.json"]
        and (dest.parent / "field.json").is_file()
        and not dest.exists(),
        "Expected the registered review with no prior studio export",
    )
    frames = _renders(project)
    with TemporaryDirectory(dir=dest.parent) as work:
        tmp = Path(work) / "studio"
        tmp.mkdir()
        for path in frames.values():
            shutil.copyfile(path, tmp / path.name)
        _write(
            tmp / "index.json",
            {
                "field": sha(dest.parent / "field.json"),
                "engine": _read(project / "Saved/GrassReview.json")["engine"],
                "stops": STOPS,
                "upper_bank": _silhouette(frames),
                "layers": scene["review_layers"],
                "frames": {name: sha(path) for name, path in frames.items()},
            },
        )
        tmp.rename(dest)


def run(action, root=None):
    project = prepare() if action == "prepare" else STUDY / "editor"
    scene = verify(project)
    binary = engine(root)
    summary = dict(
        project=str(project / PROJECT),
        editor=str(binary) if binary else None,
        **{
            k: scene[k]
            for k in ("patches", "triangles", "max_ground_delta_m", "review_layers")
        },
    )
    if action in ("prepare", "check"):
        return summary
    if action == "review":
        _result(project, scene)
        studio_review(project, scene, SOURCE / "brush/grass/studio")
        return summary
    args = command(project, binary, action)
    if action == "build":
        _require(
            not any((project / "Content").iterdir())
            and not (project / "Saved/GrassReview.json").exists(),
            "Editor bootstrap requires empty Content",
        )
    else:
        _result(project, scene)
    if action == "open":
        subprocess.Popen(args, cwd=project)
        return summary
    if action == "cook":
        _require(
            not _local(project / "Saved/Cooked/Windows").exists(),
            "Cook output already exists",
        )
    if action == "capture":
        started = time.time_ns()
    if action in ("build", "capture") and os.name == "nt":
        # UE parses the text after '=' itself. Keep the project's spaces inside
        # the quoted value rather than quoting the whole switch. No shell.
        args = (
            subprocess.list2cmdline(args[:-1])
            + ' -ExecutePythonScript="'
            + Path(args[-1].split("=", 1)[1]).as_posix()
            + '"'
        )
    subprocess.run(args, cwd=project, check=True)
    _result(project, scene)
    if action == "capture":
        captures = project / "Saved/GrassRenders"
        for path in _renders(project).values():
            _require(path.stat().st_mtime_ns >= started, "Stale studio capture")
        summary["renders"] = str(captures)
    if action == "cook":
        cooked = project / "Saved/Cooked/Windows/MinamiGrass/Content/Minami"
        for stem in [
            "L_Minami",
            "SM_Susuki",
            "M_Susuki",
            "Maps/color",
            "Maps/normal",
            "Maps/spec",
            *("SM_" + name for name in SURFACES),
            *("M_" + name for name in SURFACES),
        ]:
            for suffix in (".umap" if stem == "L_Minami" else ".uasset", ".uexp"):
                path = _local(cooked / (stem + suffix))
                _require(
                    path.is_file() and path.stat().st_size,
                    f"Missing cooked {path.name}",
                )
        summary["cooked"] = str(cooked)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=("prepare", "check", "build", "open", "capture", "cook", "review"),
    )
    parser.add_argument("--engine", type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.action, args.engine), indent=2))

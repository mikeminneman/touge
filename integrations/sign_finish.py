"""Optional, unlettered Kojiri sign enamel. The standalone CLI never edits a stage."""

import argparse
import hashlib
import json
import mmap
import tomllib
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation

from touge import project
from touge.acr import _require
from touge.survey import route

if __package__:
    from . import fixtures as fx
else:
    import fixtures as fx

CONFIG = fx.ROOT / "routes/skyline.fixtures.toml"
# SHA-256 of the canonical K4/K5 survey records, independent of unrelated masts.
OBSERVATIONS = "b6609e99430b11f2d2baa44d026db4466a75c98f5213295e9667f6006b643fe1"
OWNERS = {"indigo": "K4", "oxide": "K5"}
SIZE = 128
# Approximate division between header and body. EPSG:6676, original FY2019 LAS Z.
DIVISION_M = 852.08
FILE = "render/touge_sign_finish.json"
CREDIT = "Virtual Shizuoka FY2019 LP and MMS Ground, Shizuoka Prefecture via AIGID, CC BY 4.0"
# Full outgoing and incoming DDS mip chains from the pinned encoder. Keep web
# review independent of both the game and the optional upstream Python source.
PINS = {
    "touge_fixture_indigo.dds": {
        "before": "0e17bb58db33a88340f3a8652d63d0df6219b0330b0b6f7568e3e9508a15aac2",
        "after": "4518a9592e4b781bfbb866717afa0085d182535570ea4717f9b8141a4084798f",
        "bytes": 11064,
    },
    "touge_fixture_oxide.dds": {
        "before": "069cee13395fc53d1b392f4b5a9512baa068b57a1af2dc843ba5f31a3b25be48",
        "after": "07cbd195fdefaa2436d70481947d17d10aa918408c57ab4b50e884e54daeed1a",
        "bytes": 11064,
    },
}


def _profiles(stage):
    summary = stage["validation"]["fixtures"]
    ref = stage["coordinates"]["origin"]
    raw = CONFIG.read_bytes()
    cfg = tomllib.loads(raw.decode("utf8"))
    guide = CONFIG.with_name(cfg["guide"] + ".geojson")
    _require(
        stage["id"] == "skyline"
        and ref["crs"] == "EPSG:6676"
        and summary["enabled"] is True
        and summary["collision"] is False
        and summary["emissive"] is False
        and summary["source_sha256"] == hashlib.sha256(raw).hexdigest()
        and summary["source"] == cfg["credit"] == CREDIT
        and cfg["guide"] == "skylines"
        and summary["strip_sha256"] == fx.strip_digest(stage["objects"])
        and project.sha(guide) == cfg["guide_sha256"]
        and project.sha(guide.with_suffix(".lanes.toml")) == cfg["lanes_sha256"],
        "Stale or unregistered Skyline fixture stage",
    )
    items = {f["id"]: f for f in cfg["fixture"] if f["id"] in OWNERS.values()}
    data = json.dumps(items, sort_keys=True, separators=(",", ":")).encode()
    _require(
        hashlib.sha256(data).hexdigest() == OBSERVATIONS
        and all(
            [i["id"] for i in summary["items"]].count(key) == 1
            and [i["id"] for i in cfg["fixture"]].count(key) == 1
            for key in OWNERS.values()
        ),
        "Review the changed sign survey first",
    )
    origin = [ref["easting"], ref["northing"]]
    line = route(guide)
    return {key: fx.register(item, origin, line)[1] for key, item in items.items()}


def _owners(stage, role):
    """Check every template, including non-fixtures and unplaced aliases."""
    owner = OWNERS[role]
    file = fx.PREFIX + role + ".dds"
    obj = stage["objects"]
    matches = {}
    for key, template in obj["templates"].items():
        spec = template.get("acr_strip")
        if not spec:
            continue
        path = spec["texture"]
        if PureWindowsPath(path).name.rstrip(" .").casefold() != file:
            continue
        _require(
            path == "render/" + file
            and key.startswith(f"{fx.PREFIX}{owner}_")
            and template["source"] == fx.SOURCE
            and template["decor"] is True
            and "acr_tape" not in template
            and not any(b["shapes"] for b in template["bodies"]),
            "Sign enamel is shared, redirected or attached to an unexpected object",
        )
        matches[key] = spec
    uses = [i for i in obj["instances"] if i["template"] in matches]
    count = 1 if role == "indigo" else 15
    _require(
        len(matches) == len(uses) == count
        and {i["template"] for i in uses} == set(matches)
        and all(i["template"] == i["id"] for i in uses)
        and stage["validation"]["fixtures"]["triangles"][role] == count * 4,
        "Missing or duplicated sign strips",
    )
    return [(matches[i["template"]], i["transform"]) for i in uses]


def _check_layout(stage, role, profile):
    """Compare the actual strip UV axes and corners with the surveyed plate."""
    face = []
    width = np.linalg.norm((profile[1] - profile[0])[[0, 2]])
    for spec, transform in _owners(stage, role):
        line = np.asarray(spec["line"], float)
        _require(
            line.shape == (2, 3)
            and transform.get("matrix") is None
            and transform["scale"] == [1, 1, 1]
            and spec["height_m"] > 0
            and abs(spec["repeat_m"] - (width if role == "indigo" else 1.0)) <= 1e-6,
            "Sign texture scale or wrapping changed",
        )
        # Upstream Band assigns V=0 on the line, V=1 on its local downward
        # extrusion. The triangular courses happen to rotate this upwards.
        corners = np.stack([line, line - spec["height_m"] * fx.UP])
        world = Rotation.from_quat(transform["rotation"]).apply(corners.reshape(-1, 3))
        face.append((world + transform["position"]).reshape(2, 2, 3))
    face.sort(key=lambda p: p[0, 0, 1])
    top = profile[:2].copy()
    top[:, 1] = profile[:, 1].max()
    normal = np.cross(fx.UP, (top[1] - top[0]) / width)
    if role == "indigo":
        delta = -np.ptp(profile[:, 1]) * fx.UP
        lines = top[None, :, :]
    else:
        tip = profile[-1]
        delta = np.ptp(profile[:, 1]) / 16 * fx.UP
        lines = tip + (top - tip) * np.arange(1, 16)[:, None, None] / 16
    expected = np.stack([lines, lines + delta], axis=1) + 0.046 * normal
    _require(
        np.allclose(face, expected, atol=3e-6, rtol=0),
        "Sign face moved or UV orientation changed",
    )


def propose(stage):
    """Return two original RGB arrays and a review receipt. Do not mutate the IR."""
    profiles = _profiles(stage)
    for role, owner in OWNERS.items():
        _check_layout(stage, role, profiles[owner])
    heights = profiles["K4"][:, 1]
    rows = round(SIZE * (heights.max() - DIVISION_M) / np.ptp(heights))
    _require(rows == 28, "Unexpected header registration")
    # The LAS RGB has a blue cast. Use chosen matte colours, never survey
    # pixels, letters, arrows or emblems. Each BC1 block stays within its band.
    blue = np.full((SIZE, SIZE, 3), (30, 47, 98), dtype="u1")
    blue[:rows] = (169, 175, 184)
    grain = np.random.default_rng(4978).integers(-3, 4, (SIZE, SIZE, 1))
    colours = {
        "indigo": (blue + grain).astype("u1"),
        # K5 has no continuous face UV. Uniform oxide avoids fifteen bands.
        "oxide": np.full_like(blue, (130, 46, 48)),
    }
    summary = stage["validation"]["fixtures"]
    return colours, {
        "schema": 1,
        "project": "skyline",
        "source": summary["source"],
        "source_sha256": summary["source_sha256"],
        "strip_sha256": summary["strip_sha256"],
        "observation": "Virtual Shizuoka FY2019 MMS Ground 08MF8048, point source 116",
        "header_las_m": DIVISION_M,
        "header_rows": int(rows),
        "interpretation": "Proposed matte colours. Header extent approximate. No legible messages.",
        "owners": dict(OWNERS),
        "rgb_sha256": {
            role: hashlib.sha256(a.tobytes()).hexdigest() for role, a in colours.items()
        },
    }


def export(prepared: Path, output: Path):
    """Check baseline DDS bytes and write a separate, fresh private comparison."""
    from acr_map_generator.export import dds

    stage_file = prepared / "stage.json"
    _require(
        not output.exists() and prepared.resolve() not in output.resolve().parents,
        "Choose a fresh comparison folder outside the prepared stage",
    )
    before = project.sha(stage_file)
    colours, receipt = propose(json.loads(stage_file.read_bytes()))
    receipt["stage_sha256"] = before
    receipt["dds"] = {}
    with TemporaryDirectory(dir=output.parent) as scratch:
        folder = Path(scratch) / "review"
        folder.mkdir()
        for role, rgb in colours.items():
            filename = fx.PREFIX + role + ".dds"
            baseline = Path(scratch) / filename
            dds.write_bc1_dds(baseline, fx.texture(role))
            original = prepared / "render" / filename
            candidate = folder / filename
            dds.write_bc1_dds(candidate, rgb)
            _require(
                project.sha(baseline) == project.sha(original)
                and original.stat().st_size == candidate.stat().st_size == 11064,
                "Changed source enamel or DDS size",
            )
            with Image.open(candidate) as decoded:
                pixels = np.asarray(decoded.convert("RGB"))
                _require(
                    pixels.shape == rgb.shape
                    and np.max(np.abs(pixels.astype(int) - rgb)) <= 12,
                    "DDS colour or orientation mismatch",
                )
                Image.fromarray(pixels).save(candidate.with_suffix(".png"))
            receipt["dds"][filename] = {
                "before": project.sha(baseline),
                "after": project.sha(candidate),
                "bytes": candidate.stat().st_size,
            }
        _require(
            project.sha(stage_file) == before
            and all(
                project.sha(prepared / "render" / k) == v["before"]
                for k, v in receipt["dds"].items()
            )
            and not output.exists(),
            "Control or destination changed during review",
        )
        (folder / "sign-finish.json").write_text(
            json.dumps(receipt, indent=2), encoding="utf8"
        )
        folder.rename(output)
    return receipt


def verify(prepared: Path, *, visuals=None):
    """Rebuild the receipt from registered geometry, collision and checked DDS bytes."""
    raw = (prepared / FILE).read_bytes()
    source = (prepared / "stage.json").read_bytes()
    stage = json.loads(source)
    _, expected = propose(stage)
    expected.update(
        stage_sha256=hashlib.sha256(source).hexdigest(),
        collision_sha256=project.sha(prepared / "collision.glb"),
        dds=PINS,
    )
    _require(json.loads(raw) == expected, "Stale sign finish registration")
    for file, pin in PINS.items():
        _require(
            project.sha(prepared / "render" / file) == pin["after"],
            "Changed sign enamel",
        )
        if visuals is not None:
            role = Path(file).stem.removeprefix(fx.PREFIX)
            count = stage["validation"]["fixtures"]["triangles"][role]
            path = "render/" + file
            _require(
                visuals["objects"].get("strip:" + path)
                == f"{count} triangles, {path} through a MIC",
                "Missing packaged sign material",
            )
    return {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "header_rows": expected["header_rows"],
        "owners": expected["owners"],
    }


def check_manifest(prepared, run, visuals):
    """Match an explicitly selected finish to its prepared job and bound report."""
    present = (prepared / FILE).is_file()
    _require(
        ("sign_finish" in run) == ("sign_finish_sha256" in run) == present,
        "Missing sign finish selection or receipt",
    )
    if not present:
        # Do not let a deleted selection and receipt hide an active finish.
        for filename, pins in PINS.items():
            path = prepared / "render" / filename
            _require(
                not path.exists() or project.sha(path) != pins["after"],
                "Unregistered sign finish",
            )
        return None
    info = verify(prepared, visuals=visuals)
    _require(
        run["sign_finish"] is True
        and run.get("fixtures") is True
        and run["sign_finish_sha256"] == info["sha256"],
        "Sign selection or receipt mismatch",
    )
    return info


def verify_package(prepared, report_file):
    """Check both complete BC1 chains inside the newly generated private package."""
    if __package__:
        from .visual_cost import _texture
    else:
        from visual_cost import _texture

    report = json.loads(report_file.read_bytes())
    _require(
        report["stage"] == "skyline"
        and report["options"]["package_root"].split("/")[-1].lower()
        == "tougeskylinepilot",
        "Wrong sign finish report",
    )
    info = verify(prepared, visuals=report["cell"]["visuals"])
    package = report_file.parent / "dist/zz_touge_s_tougeskylinepilot_P.ucas"
    with (
        package.open("rb") as f,
        mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as packed,
    ):
        for file, pin in PINS.items():
            texture = _texture(prepared / "render" / file, packed)
            _require(texture["sha256"] == pin["after"], "Sign mip chain mismatch")
    return info


def apply(prepared: Path):
    """Private prepare_stage hook only, after optional poles, coping and planting."""
    render = prepared / "render"
    record = prepared / FILE
    _require(
        not record.exists()
        and not (render / "touge_surface.glb").exists()
        and not (prepared.parent.parent / "paths.json").exists()
        and render.resolve() == prepared.resolve() / "render"
        and all((render / k).resolve() == render.resolve() / k for k in PINS),
        "Sign finish needs a fresh prepared stage",
    )
    with TemporaryDirectory(dir=prepared.parent) as work:
        review = Path(work) / "review"
        receipt = export(prepared, review)
        receipt["collision_sha256"] = project.sha(prepared / "collision.glb")
        _require(receipt["dds"] == PINS, "Unreviewed sign encoder or enamel")
        backups = []
        created = False
        try:
            for name in PINS:
                path = render / name
                _require(
                    project.sha(path) == PINS[name]["before"], "Sign baseline changed"
                )
                backup = Path(work) / name
                backup.write_bytes(path.read_bytes())
                (review / name).replace(path)
                backups.append((backup, path))
            with record.open("x", encoding="utf8") as stream:
                created = True
                json.dump(receipt, stream, indent=2)
            return verify(prepared)
        except BaseException:
            if created:
                record.unlink(missing_ok=True)
            for backup, path in backups:
                backup.replace(path)
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path)
    parser.add_argument("output_or_report", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        result = verify_package(args.prepared, args.output_or_report)
    else:
        result = export(args.prepared, args.output_or_report)
    print(json.dumps(result, indent=2))

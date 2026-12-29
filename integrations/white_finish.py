"""An optional, registered base colour for the existing white road lining."""

import hashlib
import json
import re
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from touge.acr import _require
from touge.project import sha

LAYER = "touge_white"
SECTION = "terrain:lining_paint"
SLOT = "MI_lining_paint"
TILE = "render/" + LAYER + ".dds"
REGISTER = "render/" + LAYER + ".json"
TINT = "#c0beb8"
PIXELS = "5a9dfed0715619efa8067258ed5e7fe80cdf626bb8e0f21c9f04825dd6c0fa42"
TEXTURE = "db358db13cf6a793f9c6bf5da5bc2f5437c37a2366778c4b8018d533744c66ee"
PINS = {
    "Visuals.NativeGround.cs": "d3107cf36cb1f4c80710c2b877a3bdeccd1f67056bde481d6f10b4b7d7281805",
    "Visuals.NativeGroundRelief.cs": "802f556287dcaf63263d4a823afb3693168a530c6cfefd0ea94fa17b0b392425",
    "DropIn.cs": "dd52760ad3eed217b7e46017db08efc7724dad1223c4d466986bf76a4be3a798",
}
OPTIONS = (
    "white_finish",
    "white_reference",
    "white_reference_sha256",
    "white_finish_sha256",
)


def _field(name, step=0):
    """Periodic binomial smoothing in integer arithmetic."""
    key = b"touge/white-paint/01/" + name.encode("ascii")
    bits = hashlib.shake_256(key).digest(128**2)
    a = np.frombuffer(bits, dtype="u1").astype(np.int64).reshape(128, 128) - 128
    span = 1
    while span <= step:
        for axis in (0, 1):
            a = (np.roll(a, span, axis) + a * 2 + np.roll(a, -span, axis) + 2) // 4
        span *= 2
    return a


def texture():
    """Original chalk, wear and aggregate fields at one repeat per two metres."""
    d = (
        _field("chalk", 8) * 11
        + _field("wear", 2) * 4
        + _field("grain", 1) * 2
        + _field("grit") // 4
        + 5
    ) // 10
    scuff = np.maximum(0, _field("scuff", 1) - 21) // 2
    offset = np.clip(d - scuff + 2, -32, 20)
    return (offset[..., None] + [191, 189, 183]).astype("u1")


def _read(path):
    return json.loads(path.read_bytes())


def _digest(value):
    raw = json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()
    return hashlib.sha256(raw).hexdigest()


def _local(parent, name):
    _require(
        isinstance(name, str) and not name.startswith(("//", "\\\\")),
        "Expected local white reference",
    )
    return (parent / name).resolve(strict=True)


def _inputs(stage):
    """Bind every prepared byte except this finish's own two outputs."""
    inventory = {
        p.relative_to(stage).as_posix(): sha(p)
        for p in stage.rglob("*")
        if p.is_file() and p not in {stage / TILE, stage / REGISTER}
    }
    _require(
        {"stage.json", "collision.glb", "render/touge_surface.glb"} <= inventory.keys(),
        "Incomplete white paint inputs",
    )
    return inventory


def _section(visuals):
    sections = visuals["sections"]
    materials = visuals["materials"]
    native = visuals["native_ground"]
    rows = [s for s in native["sections"] if s["name"] == SECTION]
    _require(
        len(sections) == len(materials)
        and sections.count(SECTION) == materials.count(SLOT) == len(rows) == 1
        and materials[sections.index(SECTION)] == SLOT,
        "Wrong white slot",
    )
    row = rows[0]
    n = row["triangles"]
    maps = native["relief"]["maps"].get(row["look"], {})
    approach = visuals.get("touge_approach_paint", {})
    prior = approach.get("output_paint", n)
    if "touge_south_dashes" in visuals or "touge_inscription" in visuals:
        from integrations import inscription_builder, south_dashes

        original = visuals.get(
            "touge_center_dashes", visuals.get("touge_fork_paint", {})
        )
        first = visuals.get("touge_south_dashes") or visuals["touge_inscription"]
        prior = approach.get(
            "output_paint", original.get("output_paint", first["input_paint"])
        )
        if "touge_south_dashes" in visuals:
            prior = south_dashes.paint(visuals, prior)
        prior = inscription_builder.paint(visuals, prior)
    _require(
        type(n) is int
        and n > 0
        and row["class"] == "lining_paint"
        and row["tile_m"] == 2
        and row["relief"] is True
        and maps.get("orm")
        and maps.get("normal")
        and row["uv"].startswith(
            f"box: {n} triangles on the plan plane, 0 on X, 0 on Y; "
        )
        and row["uv"].endswith("repeat 2 m")
        and prior == n,
        "White paint needs the original relief, plan projection and full paint count",
    )
    return row


def _report(report, *, painted):
    """Compare the complete report after resolving per-run file locations."""
    data = deepcopy(report)
    v = data["cell"]["visuals"]
    row = _section(v)
    _require(
        data["checks"].get("done") is True
        and data["checks"]["failures"] == 0
        and not data["checks"]["fail"]
        and data["options"]["additive"] is True,
        "Expected a verified additive package",
    )
    if painted:
        _require(
            row.pop("base_colour", None) == LAYER and LAYER in v,
            "Missing white material binding",
        )
        del v[LAYER]
    else:
        _require(
            "base_colour" not in row and LAYER not in v,
            "White control already recoloured",
        )
    opts = data["options"]
    native = v["native_ground"]
    _require(
        native["config"] == opts["visuals_native_ground"], "Native ground file mismatch"
    )
    for k in (
        "objects",
        "pacenote_map",
        "visuals",
        "visuals_native_ground",
        "scenery",
        "sky",
    ):
        path = opts[k]
        _require(
            isinstance(path, str)
            and Path(path).is_absolute()
            and path.endswith(".toml"),
            "Missing local configuration",
        )
        opts[k] = sha(_local(Path.cwd(), path))
    native["config"] = opts["visuals_native_ground"]
    notes = data["tables"]["pacenotes"]
    if "report" in notes:
        # Preserve the filename and the entire assessment after it.
        notes["report"] = Path(notes["report"]).name
    return _digest(data)


def _reference(stage, reference, *, audit):
    ref = Path(reference).resolve(strict=True)
    run = _read(ref)
    _require(
        ref.name == "paths.json" and not set(OPTIONS).intersection(run),
        "Expected an unmodified control manifest",
    )
    src = _local(ref.parent, run["prepared"])
    log = _local(ref.parent, run["report"])
    doc = _read(log)
    _require(
        src != stage.resolve()
        and not (src / TILE).exists()
        and not (src / REGISTER).exists()
        and _read(stage / "stage.json")["id"] == doc["stage"]
        and doc["options"]["package_root"].split("/")[-1] == run["id"]
        and _local(ref.parent, run["source"]).parent == log.parent,
        "Expected an independent matched paint control",
    )
    files = _inputs(stage)
    control = _inputs(src)
    _require(
        files == control,
        "White trial differs from control inputs: "
        + ", ".join(
            k
            for k in sorted(files.keys() | control.keys())
            if files.get(k) != control.get(k)
        )[:250],
    )
    if audit:
        from integrations import visual_cost

        cost = visual_cost.audit(ref)
        receipt = ref.with_suffix(".cost.json")
        _require(
            not receipt.exists() or _read(receipt) == cost,
            "Control cost receipt mismatch",
        )
    return {
        "schema": "touge/white/1",
        "reference_sha256": sha(ref),
        "report_sha256": sha(log),
        "stage_sha256": files["stage.json"],
        "collision_sha256": files["collision.glb"],
        "inputs_sha256": _digest(files),
        "proof_sha256": _report(doc, painted=False),
        "triangles": _section(doc["cell"]["visuals"])["triangles"],
        "texture_sha256": TEXTURE,
    }


def prepare(stage, reference):
    from acr_map_generator.export import dds

    _require(
        not (stage / TILE).exists() and not (stage / REGISTER).exists(),
        "Duplicate white paint finish",
    )
    info = _reference(stage, reference, audit=True)
    with TemporaryDirectory(dir=stage / "render") as tmp:
        file = Path(tmp) / Path(TILE).name
        pixels = texture()
        _require(
            hashlib.sha256(pixels).hexdigest() == PIXELS, "Unreviewed white pigment"
        )
        dds.write_bc1_dds(file, pixels)
        _require(sha(file) == TEXTURE, "Unexpected white BC1 payload")
        register = Path(tmp) / Path(REGISTER).name
        register.write_bytes(
            (json.dumps(info, indent=2, sort_keys=True) + "\n").encode()
        )
        file.replace(stage / TILE)
        register.replace(stage / REGISTER)
    return {**info, "sha256": sha(stage / REGISTER)}


def _receipt(info):
    return {k: info[k] for k in ("sha256", "texture_sha256", "triangles")}


def review(stage, visuals):
    """Small receipt included in local preview metadata."""
    if LAYER not in visuals:
        _require(
            not (stage / TILE).exists() and not (stage / REGISTER).exists(),
            "Unregistered white paint",
        )
        return None
    info = _read(stage / REGISTER)
    digest = sha(stage / REGISTER)
    row = _section(visuals)
    _require(
        sha(stage / TILE) == TEXTURE == info["texture_sha256"]
        and row.get("base_colour") == LAYER
        and row["triangles"] == info["triangles"]
        and visuals[LAYER] == _receipt({**info, "sha256": digest}),
        "Stale white finish",
    )
    return visuals[LAYER]


def verify(stage, report, reference):
    result = review(stage, report["cell"]["visuals"])
    info = _read(stage / REGISTER)
    _require(
        result
        and info == _reference(stage, reference, audit=False)
        and info["proof_sha256"] == _report(report, painted=True),
        "White finish changed another build result",
    )
    return result


def manifest(path, run, stage, report):
    """Cost audit also requires a complete, internally consistent registration."""
    current = review(stage, report["cell"]["visuals"])
    if current is None:
        _require(
            not set(OPTIONS).intersection(run), "White selection missing in report"
        )
        return None
    ref = _local(path.parent, run["white_reference"])
    original = _read(ref)
    _require(
        run.get("white_finish") is True
        and run["white_reference_sha256"] == sha(ref)
        and run["white_finish_sha256"] == current["sha256"],
        "White manifest registration mismatch",
    )
    for key in ("markers", "plant_plan", "minami_stand"):
        _require(
            (key in run) == (key in original)
            and (
                key not in run
                or sha(_local(path.parent, run[key]))
                == sha(_local(ref.parent, original[key]))
            ),
            "Different markers or planting plan",
        )
    ignore = {
        "prepared",
        "report",
        "source",
        "markers",
        "plant_plan",
        "minami_stand",
        *OPTIONS,
    }
    _require(
        {k: v for k, v in run.items() if k not in ignore}
        == {k: v for k, v in original.items() if k not in ignore},
        "Unexpected recipe change in white trial",
    )
    return verify(stage, report, ref)


def patch(path, info):
    """Patch two files in the disposable checked-out builder copy only."""
    path = path.resolve(strict=True)
    _require(
        path.parts[-4:] == ("touge-vista-src", "tools", "acr-ref", "Visuals.cs")
        and path.stat().st_nlink == 1,
        "Expected private white builder",
    )
    for name, digest in PINS.items():
        file = path.with_name(name)
        _require(
            file.resolve(strict=True) == file
            and file.stat().st_nlink == 1
            and hashlib.sha256(file.read_text(encoding="utf8").encode()).hexdigest()
            == digest,
            "Unknown or shared native material source",
        )
    native = path.with_name("Visuals.NativeGround.cs")
    a, b = adapt(
        path.read_text(encoding="utf8"), native.read_text(encoding="utf8"), info
    )
    native.write_text(b, encoding="utf8")
    path.write_text(a, encoding="utf8")


def adapt(code, native, info):
    for key in ("stage_sha256", "texture_sha256", "sha256"):
        _require(re.fullmatch("[0-9a-f]{64}", info[key]), "Invalid paint pin")
    n = info["triangles"]
    _require(
        type(n) is int and 0 < n < 2**31 and info["texture_sha256"] == TEXTURE,
        "Invalid white paint count or pigment",
    )
    call = "NativeGroundSections(opt, cfg, nativeParts!, linings, dr2, MatPath, bakeSections, r, openGame, landCover, cover, edgeStrips)"
    signature = "JsonObject r,\n        Func<CUE4Parse.FileProvider.DefaultFileProvider>? openGame"
    old = 'secs.Add((name, l.Section, matPath(relief.Mic("lining_" + l.Name, l.Texture, l.Section), "MaterialInstanceConstant")));'
    end = '["relief"] = relief.On(l.Texture) });'
    _require(
        code.count(call) == code.count("string TougeDigest(") == 1
        and "touge_white" not in code
        and 'const string layer = "touge_vista";' in code
        and all(native.count(x) == 1 for x in (signature, old, end)),
        "Missing or duplicate white paint hook",
    )
    code = code.replace(
        call, call.replace("r, openGame", "r, ir.Dir, TougeDigest, openGame")
    )
    native = native.replace(
        signature,
        signature.replace(
            "JsonObject r,", "JsonObject r, string irDir, Func<string, string> hash,"
        ),
    )
    custom = f'''if (l.Name == "paint")
            {{
                var file = Path.Combine(irDir, "render", "touge_white.dds");
                if (l.TileM != 2 || l.Section.Idx.Count != 3L * {n}
                    || looks["RoadLine"] != l || r.ContainsKey("touge_white")
                    || relief.Maps(l.Texture) is not {{ }} maps
                    || hash(Path.Combine(irDir, "stage.json")) != "{info["stage_sha256"]}"
                    || hash(Path.Combine(irDir, "render", "touge_white.json")) != "{info["sha256"]}"
                    || hash(file) != "{TEXTURE}")
                    throw new InvalidDataException("Unverified Touge white lining");
                NativeGround.BoxTangents(l.Section);
                var colour = dr2.TextureFromFile(file, "touge_white");
                var mic = dr2.Mic("lining_paint", colour, maps.Orm, maps.Normal);
                secs.Add((name, l.Section, matPath(mic, "MaterialInstanceConstant")));
                r["touge_white"] = new JsonObject {{
                    ["sha256"] = "{info["sha256"]}",
                    ["texture_sha256"] = "{TEXTURE}",
                    ["triangles"] = l.Section.Idx.Count / 3
                }};
            }}
            else {old}'''
    native = native.replace(old, custom).replace(
        end,
        end
        + '\n            if (l.Name == "paint") list[list.Count - 1]!["base_colour"] = "touge_white";',
    )
    return code, native

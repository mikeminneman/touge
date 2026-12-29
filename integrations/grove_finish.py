"""Optional terminal grove colour. Never modify the stage or its source texture."""

import hashlib
import io
import json
import mmap
import re
from copy import deepcopy
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from integrations import grove_builder, grove_chunks, white_finish
from touge.acr import _require
from touge.project import sha

LAYER = "touge_grove_finish"
SOURCE = "render/touge_grove.dds"
TILE = "render/" + LAYER + ".dds"
REGISTER = "render/" + LAYER + ".json"
OPTIONS = {
    "grove_finish",
    "grove_finish_reference",
    "grove_finish_reference_sha256",
    "grove_finish_sha256",
}
STAMPS = (
    "source_sha256",
    "texture_sha256",
    "stage_sha256",
    "glb_sha256",
    "reference_sha256",
    "sha256",
)
SNAPSHOTS = ("markers", "plant_plan", "minami_stand")


def _artist():
    try:
        return import_module("integrations.grove_colour")
    except ModuleNotFoundError as exc:
        raise ValueError("No approved grove colour producer") from exc


def _pins():
    producer = _artist()
    _require(
        re.fullmatch("[a-z][a-z0-9_-]{0,31}", producer.PROFILE)
        and producer.SOURCE_SHA256 != producer.TEXTURE_SHA256
        and all(
            re.fullmatch("[0-9a-f]{64}", k)
            for k in (producer.SOURCE_SHA256, producer.TEXTURE_SHA256)
        ),
        "Missing grove colour registration",
    )
    return {
        "profile": producer.PROFILE,
        "source_sha256": producer.SOURCE_SHA256,
        "texture_sha256": producer.TEXTURE_SHA256,
    }


def _read(path):
    return json.loads(path.read_bytes())


def _job(stage):
    """Keep colour sidecars outside the exact inventory used by earlier passes."""
    path = stage.absolute()
    root = path.parent.parent
    _require(
        path.parent.name == "ir"
        and path.resolve(strict=True) == path
        and (root / "render").resolve() == root / "render",
        "Expected private job/ir/stage layout",
    )
    return root


def _selected(stage, report, paths=None):
    declared = LAYER in report["cell"]["visuals"]
    keys = {k for k in paths or {} if k.startswith("grove_finish")}
    for name in (TILE, REGISTER):
        _require(
            not (stage / name).exists(), "Grove finish cannot enter the stage inventory"
        )
        file = stage.parent.parent / name
        present = stage.parent.name == "ir" and file.exists()
        _require(
            present == declared
            and (
                not present
                or (
                    file.is_file()
                    and file.stat().st_nlink == 1
                    and file.resolve() == file.absolute()
                )
            ),
            "Detached grove finish sidecar",
        )
    if paths is not None:
        _require(
            keys == (OPTIONS if declared else set())
            and (not declared or paths["grove_finish"] is True),
            "Grove finish options disagree with the report",
        )
    return declared


def _inventory(stage):
    return {
        p.relative_to(stage).as_posix(): sha(p) for p in stage.rglob("*") if p.is_file()
    }


def _snapshots(root, run):
    return {k: sha(white_finish._local(root, run[k])) for k in SNAPSHOTS if k in run}


def _control(stage, reference, *, audit=False):
    """Require all prepared bytes, including previously accepted white and sparse cuts."""
    ref = Path(reference).resolve(strict=True)
    run = _read(ref)
    _require(
        ref.name == "paths.json"
        and run.get("white_finish") is True
        and run.get("grove") is True
        and re.fullmatch("[A-Za-z][A-Za-z0-9]*", run["id"])
        and not any(k.startswith("grove_finish") for k in run),
        "Expected a completed unmodified grove and white control",
    )
    prior = white_finish._local(ref.parent, run["prepared"])
    log = white_finish._local(ref.parent, run["report"])
    source = white_finish._local(ref.parent, run["source"])
    report = _read(log)
    _require(
        prior != stage.resolve(strict=True)
        and ref.parent != _job(stage)
        and ref.parent == _job(prior)
        and prior.name == stage.name == run["id"]
        and source.parent == log.parent
        and not _selected(prior, report, run),
        "Invalid comparison job or repeated grove finish",
    )
    _require(grove_builder.verify(stage, report)["enabled"], "Missing grove layer")
    artist = _pins()
    inputs = _inventory(stage)
    _require(
        inputs == _inventory(prior) and inputs[SOURCE] == artist["source_sha256"],
        "Changed grove source or earlier prepared inputs",
    )
    packed = source / ("zz_touge_s_" + run["id"].lower() + "_P.ucas")
    if audit:
        from integrations import visual_cost

        for stem in (packed.stem, grove_chunks.REGISTRY):
            index = source / (stem + ".utoc")
            grove_chunks.index(index, index.with_suffix(".ucas").stat().st_size)
        cost = visual_cost.audit(ref)
        cached = ref.with_suffix(".cost.json")
        _require(
            (not cached.exists() or cost == _read(cached))
            and cost["textures"][SOURCE]["sha256"] == artist["source_sha256"],
            "Stale grove control package",
        )
        digest = cost["stage_ucas_sha256"]
    else:
        digest = sha(packed)
    proof = {
        **artist,
        "schema": "touge/grove-finish/1",
        "reference_sha256": sha(ref),
        "report_sha256": sha(log),
        "control_ucas_sha256": digest,
        "control_files_sha256": {
            file.name: sha(file)
            for file in (
                packed.with_suffix(".utoc"),
                source / (grove_chunks.REGISTRY + ".utoc"),
                source / (grove_chunks.REGISTRY + ".ucas"),
            )
        },
        "containers": grove_chunks.containers(source, packed.stem),
        "inventory_sha256": white_finish._digest(inputs),
        "snapshot_sha256": _snapshots(ref.parent, run),
        "stage_sha256": inputs["stage.json"],
        "collision_sha256": inputs["collision.glb"],
        "glb_sha256": inputs["render/touge_grove.glb"],
    }
    return proof, run, report, packed


def png(path):
    """The viewer decodes the top mip of the checked BC1 DDS in stored row order."""
    stream = io.BytesIO()
    with Image.open(path) as image:
        image.convert("RGB").save(stream, "PNG", compress_level=2)
    return stream.getvalue()


def _pair(source, tile, info):
    from integrations.visual_cost import _chain

    _require(
        tile.is_file()
        and tile.stat().st_nlink == 1
        and tile.resolve() == tile.absolute()
        and source.stat().st_size == tile.stat().st_size
        and source.read_bytes()[:128] == tile.read_bytes()[:128]
        and sha(tile) == info["texture_sha256"] != info["source_sha256"] == sha(source),
        "Unregistered grove colour, source or DDS header",
    )
    _, fields = _chain(tile)
    pixel = png(tile)
    _require(pixel != png(source), "Grove finish changed no visible colour")
    return {
        **info,
        "width": fields["width"],
        "mips": fields["mips"],
        "payload_bytes": fields["payload_bytes"],
        "png_sha256": hashlib.sha256(pixel).hexdigest(),
    }


def prepare(stage, survey, reference):
    """Run the pinned producer only after the complete old control passes."""
    root = _job(stage)
    info, _, _, _ = _control(stage, reference, audit=True)
    folder = root / "render"
    _require(not folder.exists(), "Grove finish needs a fresh job sidecar directory")
    with TemporaryDirectory(dir=root) as tmp:
        output = Path(tmp) / "render"
        output.mkdir()
        tile = output / Path(TILE).name
        _artist().finish(stage, survey, tile)
        _require(
            list(output.iterdir()) == [tile]
            and white_finish._digest(_inventory(stage)) == info["inventory_sha256"],
            "Grove producer changed the stage or wrote unexpected files",
        )
        row = _pair(stage / SOURCE, tile, info)
        ledger = output / Path(REGISTER).name
        ledger.write_bytes(_ledger(row))
        output.rename(folder)
    return {**row, "sha256": sha(root / REGISTER)}


def _ledger(row):
    return (json.dumps(row, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def receipt(info):
    return {k: info[k] for k in ("profile", *STAMPS)}


def adapt(text, info):
    """Change just the DDS read and its active receipt in the previously verified grove slot."""
    load = "dr2.TextureFromFile(groveTexture, groveName)"
    start = "var groveSource = new Glb(grovePath).Primitives(withUv: true).Single();"
    original = f'r["touge_grove_dds_sha256"] = "{info["source_sha256"]}";'
    stage_guard = (
        f'ApronHash(Path.Combine(ir.Dir, "stage.json")) != "{info["stage_sha256"]}"'
    )
    markers = [
        'const string groveName = "touge_grove";',
        f'ApronHash(grovePath) != "{info["glb_sha256"]}"',
        f'ApronHash(groveTexture) != "{info["source_sha256"]}"',
        start,
        "mats.Add(MatPath(dr2.Mic(groveName, " + load + ")));",
        original,
        f'r["touge_grove_stage_sha256"] = "{info["stage_sha256"]}";',
    ]
    _require(
        LAYER not in text
        and text.count(load) == 1
        and all(text.count(token) == 1 for token in markers)
        and text[text.index(markers[0]) : text.index(markers[1])].count(stage_guard)
        == 1
        and [text.index(token) for token in markers]
        == sorted(text.index(token) for token in markers)
        and all(re.fullmatch("[0-9a-f]{64}", info[k]) for k in STAMPS)
        and re.fullmatch("[a-z][a-z0-9_-]{0,31}", info["profile"])
        and info["source_sha256"] != info["texture_sha256"],
        "Missing or unregistered grove finish hook",
    )
    bind = f'''var finishDir = Path.GetFullPath(Path.Combine(ir.Dir, "..", "..", "render"));
            var finishedGrove = Path.Combine(finishDir, "{Path(TILE).name}");
            if (ApronHash(finishedGrove) != "{info["texture_sha256"]}" ||
                ApronHash(Path.Combine(finishDir, "{Path(REGISTER).name}")) != "{info["sha256"]}")
                throw new InvalidDataException("Unverified grove colour");
            '''
    token = json.dumps(receipt(info), sort_keys=True, separators=(",", ":"))
    log = f'''r["touge_grove_dds_sha256"] = "{info["texture_sha256"]}";
            r["{LAYER}"] = JsonNode.Parse("""{token}""");'''
    return (
        text.replace(start, bind + start)
        .replace(load, load.replace("groveTexture", "finishedGrove"))
        .replace(original, log)
    )


def patch(path, info):
    file = path.resolve(strict=True)
    _require(
        file.parts[-4:] == ("touge-vista-src", "tools", "acr-ref", "Visuals.cs")
        and file.stat().st_nlink == 1,
        "Expected private grove builder",
    )
    file.write_text(adapt(file.read_text(encoding="utf8"), info), encoding="utf8")


def _prior(report, info):
    """Return a separate view of the earlier pass. Never edit the actual package report."""
    base = deepcopy(report)
    visual = base["cell"]["visuals"]
    _require(
        visual.pop(LAYER, None) == receipt(info)
        and visual["touge_grove_dds_sha256"] == info["texture_sha256"],
        "Actual grove texture or receipt changed",
    )
    visual["touge_grove_dds_sha256"] = info["source_sha256"]
    return base


def _verify(stage, report, reference):
    root = _job(stage)
    info, control, old, packed = _control(stage, reference)
    expected = _pair(stage / SOURCE, root / TILE, info)
    _require(
        (root / REGISTER).read_bytes() == _ledger(expected), "Stale grove colour ledger"
    )
    row = {**expected, "sha256": sha(root / REGISTER)}
    prior = _prior(report, row)
    # The white comparator normalises only its own colour. Bind that exact
    # receipt here as well as the canonical report including all other fields.
    _require(
        white_finish._digest(old["cell"]["visuals"][white_finish.LAYER])
        == white_finish._digest(prior["cell"]["visuals"][white_finish.LAYER])
        and white_finish._report(old, painted=True)
        == white_finish._report(prior, painted=True),
        "Grove finish altered another report field",
    )
    return row, prior, control, packed


def verify(stage, report, reference):
    _require(
        _selected(stage, report) == bool(reference), "Unexpected grove finish selection"
    )
    if not reference:
        return report
    return _verify(stage, report, reference)[1]


def _same_run(run, root, control, info):
    _require(
        _snapshots(root, run) == info["snapshot_sha256"],
        "Different planting or markers under grove finish",
    )
    ignore = {"prepared", "source", "report", *SNAPSHOTS}
    prior = {k: v for k, v in run.items() if k not in OPTIONS}
    _require(
        white_finish._digest({k: v for k, v in prior.items() if k not in ignore})
        == white_finish._digest({k: v for k, v in control.items() if k not in ignore}),
        "Another grove trial option changed",
    )
    return prior


def manifest(path, run, stage, report):
    """Validate the whole finishing step before testing the preceding receipts."""
    if not _selected(stage, report, run):
        return None, run, report
    root = _job(stage)
    ref = white_finish._local(path.parent, run["grove_finish_reference"])
    info, prior, control, packed = _verify(stage, report, ref)
    dist = white_finish._local(root, run["source"])
    _require(
        path.parent.resolve() == root
        and dist != packed.parent
        and dist.parent == white_finish._local(root, run["report"]).parent
        and grove_chunks.containers(dist, packed.stem) == info["containers"]
        and run["grove_finish_sha256"] == info["sha256"]
        and run["grove_finish_reference_sha256"] == info["reference_sha256"],
        "Wrong grove finish manifest",
    )
    return (info, packed, dist), _same_run(run, root, control, info), prior


def check_packed(trial, stage, packed):
    from integrations.visual_cost import _chain

    info, reference, dist = trial
    source, a = _chain(stage / SOURCE)
    active, b = _chain(_job(stage) / TILE)
    _require(
        a["sha256"] == info["source_sha256"]
        and b["sha256"] == info["texture_sha256"]
        and a["payload_bytes"] == b["payload_bytes"] == info["payload_bytes"],
        "Grove texture changed while validating the package",
    )
    with (
        reference.open("rb") as f,
        mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as before,
    ):
        _require(
            hashlib.sha256(before).hexdigest() == info["control_ucas_sha256"],
            "Stale control UCAS",
        )
        index = reference.with_suffix(".utoc")
        placement = grove_chunks.compare(
            index, dist / index.name, before, packed, source=source, active=active
        )
    return {
        **receipt(info),
        "png_sha256": info["png_sha256"],
        **placement,
        "registry": grove_chunks.registry(reference.parent, dist),
        "raw_outside_identical": placement["order_changes"] == 0,
        "outside_identical": True,
    }, {**b, "packed_match": True}


def preview(stage, report, cost):
    """A reviewed preview always decodes the texture actually included in the package."""
    if not _selected(stage, report or {"cell": {"visuals": {}}}):
        return None, report
    root = _job(stage)
    info = {**_read(root / REGISTER), "sha256": sha(root / REGISTER)}
    prior = _prior(report, info)
    proof = (cost or {}).get("grove_finish", {})
    _require(
        proof.get("outside_identical") is True
        and all(proof.get(k) == v for k, v in receipt(info).items())
        and sha(stage / SOURCE) == info["source_sha256"]
        and sha(root / TILE) == info["texture_sha256"],
        "Preview requires a matched grove package audit",
    )
    texture = png(root / TILE)
    _require(
        hashlib.sha256(texture).hexdigest()
        == proof["png_sha256"]
        == info["png_sha256"],
        "Stale grove preview",
    )
    return texture, prior


def archive(data, cost, run=None):
    """Check the source pins, packed replacement and exact decoded PNG together."""
    proof = cost.get("grove_finish")
    hashes = data["hashes"]
    choices = {k for k in run or {} if k.startswith("grove_finish")}
    _require(
        (proof is not None)
        == ("grove_finish" in data)
        == (REGISTER in hashes)
        == (TILE in hashes)
        == (TILE in cost.get("textures", {}))
        and (run is None or choices == (OPTIONS if proof else set())),
        "Incomplete grove finish archive",
    )
    if proof is None:
        return None
    texture = cost["textures"][TILE]
    _require(
        data["grove_finish"] == proof
        and proof["outside_identical"] is True
        and hashes[REGISTER] == proof["sha256"]
        and hashes[SOURCE] == proof["source_sha256"] != proof["texture_sha256"]
        and hashes[TILE] == texture["sha256"] == proof["texture_sha256"]
        and hashes["stage.json"] == proof["stage_sha256"]
        and hashes["render/touge_grove.glb"] == proof["glb_sha256"]
        and texture["packed_match"] is True
        and SOURCE not in cost["textures"]
        and [
            (m.get("texture"), m.get("texture_sha256"))
            for m in data["meshes"]
            if m["name"] == "touge_grove"
        ]
        == [("touge_grove.png", proof["png_sha256"])]
        and (
            run is None
            or (
                run["grove_finish"] is True
                and run["grove_finish_reference"]
                and run.get("white_finish") is True
                and run.get("grove") is True
                and run["grove_finish_sha256"] == proof["sha256"]
                and run["grove_finish_reference_sha256"] == proof["reference_sha256"]
            )
        ),
        "Archived grove differs from the verified active texture",
    )
    return proof

"""Place a reviewed white inscription on the original road without changing collision."""

import hashlib
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh

from integrations import apron, flank_builder, fork_paint, vermilion
from touge import acr, pavement_text, project, survey
from touge.acr import _require

ROOT = Path(__file__).resolve().parents[1]
LAYER = "touge_inscription"
MANIFEST = LAYER + ".json"
REGISTER = "render/" + MANIFEST
WARNING = (
    "Estimated pavement lettering. Two airborne passes support placement. "
    "The hand-drawn strokes and their wear are not independent measurements. "
    "Preserve all plaza flags. No collision or instruction changes."
)


def _read(path):
    return json.loads(path.read_bytes())


def _notice(cfg, review, origin):
    _require(
        vermilion._digest(review) == cfg["evidence_sha256"]
        and review["station_m"] == cfg["station_m"]
        and review["frame"] == cfg["frame"],
        "Stale or different inscription evidence",
    )
    basis = np.array(review["axes"])
    centre = np.array(review["origin"]) - origin

    def place(uv):
        return (uv @ basis + centre) * [1, -1]

    # Disconnected strokes can touch the same road face. Cut their union once.
    return sh.union_all(
        [sh.transform(pavement_text.outline(g), place) for g in cfg["glyph"]]
    )


def _compute(stage_dir, placement, input_road, control, *, folder=None, record=None):
    stage = _read(stage_dir / "stage.json")
    name = stage["id"]
    _require(re.fullmatch("[a-z0-9_-]+", name), "Invalid inscription route")
    path = ROOT / "routes" / (name + ".inscription.toml")
    cfg = pavement_text.read(path)
    coord = stage["coordinates"]["origin"]
    _require(
        name == cfg["stage"]
        and stage["direction"] == "forwards"
        and coord["crs"] == "EPSG:6676"
        and {s["code"] for s in stage["surface_segments"]} == {acr.CODE}
        and type(input_road) is int
        and input_road > 0
        and "world" in placement
        and isinstance(control, dict),
        "Wrong road or control for inscription",
    )
    origin = np.array([coord["easting"], coord["northing"]])
    if folder is None:
        review = record["review"]
    else:
        with np.load(folder / "mesh.npz") as mesh:
            _require(
                np.array_equal(origin, mesh["origin"][:2]),
                "Different inscription origin",
            )
        review = pavement_text.evaluate(folder, cfg)[0]
    footprint = _notice(cfg, review, origin)
    render = stage_dir / "render"
    base = _read(render / "touge_surface.json")
    ap = _read(render / "touge_apron.json")
    source, layer = fork_paint._surface(stage_dir)
    _require(
        ap["stage_sha256"] == project.sha(stage_dir / "stage.json")
        and ap["collision_sha256"]
        == base["collision_sha256"]
        == project.sha(stage_dir / "collision.glb")
        and ap["surface_sha256"]
        == base["visual_sha256"]
        == project.sha(render / "touge_surface.glb")
        and ap["refined_sha256"] == project.sha(render / apron.SURFACE)
        and base["open_interior_edges"] == base["max_shared_gap_m"] == 0,
        "Different compact road for inscription",
    )
    v, f, p, prior = flank_builder._source(stage_dir)
    _require(
        len(f) == base["road_triangles"] and len(p) == base["paint_triangles"],
        "Unexpected inscription road inventory",
    )
    grid = (base["road"]["retained_rows"], stage["validation"]["columns"])
    patch, metrics = vermilion.split(v, f, p, grid, [footprint], placement)
    binary = flank_builder.encode(v, f, patch)
    digest = hashlib.sha256(binary).hexdigest()
    _require(
        digest == cfg["binary_sha256"]
        and metrics["positions_sha256"] == cfg["positions_sha256"],
        "Inscription split or carrier changed",
    )
    info = {
        "schema": 1,
        "stage": name,
        "frame": cfg["frame"],
        "stage_sha256": ap["stage_sha256"],
        "settings_sha256": project.sha(path),
        "collision_sha256": base["collision_sha256"],
        "collision_changed": False,
        "surface_sha256": project.sha(source),
        "layer": layer,
        "previous": prior.get("layer_name"),
        "previous_sha256": prior.get("sha256"),
        "input_road": input_road,
        "output_road": input_road + metrics["added_triangles"] - metrics["triangles"],
        "placement": placement,
        "control": control,
        "binary_sha256": digest,
        "warning": WARNING,
        "credit": cfg["source"],
        "confidence": cfg["confidence"],
        "review": review,
        **metrics,
    }
    return info, binary, (v, f, p, prior, patch)


def prepare(stage_dir, folder, *, input_road, placement, provenance=None):
    """Write two render records in the disposable stage."""
    stage_dir = Path(stage_dir)
    info, binary, _ = _compute(
        stage_dir,
        placement,
        input_road,
        {} if provenance is None else provenance,
        folder=Path(folder),
    )
    render = stage_dir / "render"
    with TemporaryDirectory(dir=render) as temp:
        patch = Path(temp) / (LAYER + ".bin")
        patch.write_bytes(binary)
        entry = Path(temp) / MANIFEST
        survey.write_json(entry, info)
        patch.replace(render / patch.name)
        entry.replace(render / MANIFEST)
    return {**info, "sha256": project.sha(render / MANIFEST)}


def _replay(stage_dir):
    stage_dir = Path(stage_dir)
    path = stage_dir / REGISTER
    state = _read(path)
    info, binary, objects = _compute(
        stage_dir,
        state["placement"],
        state["input_road"],
        state["control"],
        record=state,
    )
    _require(
        info == state and path.with_suffix(".bin").read_bytes() == binary,
        "Stale inscription records or changed transfer",
    )
    return {**info, "sha256": project.sha(path)}, objects


def check(stage_dir):
    return _replay(stage_dir)[0]


def read_surface(stage_dir, vertices, asphalt, paint, *, report=None):
    """Return new lettering separately so later cuts can check the unmodified paint."""
    info, (v, f, p, prior, patch) = _replay(stage_dir)
    if report is not None:
        from integrations import inscription_builder

        inscription_builder.verify_info(info, report)
    white = fork_paint.partition(f, p, prior["faces"])[1] if prior else p
    _require(np.array_equal(white, paint), "Original paint changed before inscription")
    return vermilion._preview(v, f, patch, vertices, asphalt)

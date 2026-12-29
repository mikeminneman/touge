"""Three visual finishes on a disposable, registered two-station trial only.

Call after scripts.toll_trial.prepare or scripts.building_trial.prepare and
before compiling the local copy. No changes to the IR or historical stages.
"""

import hashlib
import json
import os
import re
from copy import deepcopy
from pathlib import Path

from integrations import cutbank_edge, visual_cutbank, visual_lake
from scripts import toll_trial as gates
from touge.acr import _require
from touge.project import sha

ROOT = Path(__file__).resolve().parents[1]
PAIR = ROOT / ".work/acr/checks/d503362bd7bb4d938e1d43d5f5f99417"
TICKET = PAIR / "toll-trial.json"
GROUND = Path("acr/additive/native-ground-tougeskylinepilot.toml")
BORDERS = gates.SOURCE.with_name(cutbank_edge.SOURCE)
STRIPS = gates.SOURCE.with_name("Visuals.Strips.cs")
TILE = Path("render", visual_lake.TILE)
BUILDINGS = "fd012143e7fc3025f52e6dfddce54a1635f5f3f2b1bf17c09e7f9fe99744c9a8"
CIVIL = "1bfa9574c064f3319cbe8ab37e782e1b87b0653f173f94fe4d676b5826f07310"


def _digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def _json(path):
    return json.loads(path.read_bytes())


def _pinned(path, digest):
    _require(
        path.is_file() and path.resolve() == path and sha(path) == digest,
        f"Unexpected environment input {path.name}",
    )


def _reference():
    _pinned(TICKET, "6cdd76af64ff60691faecd6289e8184e0fce6f22ac73dee704f7b1dcd2b85bd9")
    meta = _json(TICKET)
    src = Path(meta["work"])
    control = Path(meta["control"])
    _pinned(control, gates.PARENT)
    report = Path(_json(control)["report"])
    _pinned(report, "8fe4c8d229c2616a09377ff7f438f129d27e74556ddd24cdf90213efd755bea9")
    original = _json(report)["cell"]["visuals"]["native_ground"]
    native = Path(original["config"])
    _pinned(native, visual_cutbank.PARENT)
    _pinned(src / GROUND, visual_cutbank.PARENT)
    _pinned(
        src / "acr/additive" / gates.REPORT,
        "13679b380f0030cf09b8ab0d05c330a42fba650d7b20517068a76242ee15ebbc",
    )
    paired = _json(src / "acr/additive" / gates.REPORT)["cell"]["visuals"]
    rock = paired["native_ground"]["sections"][1]
    _require(
        rock["class"] == "rock"
        and rock["triangles"] == 31800
        and rock["tile_m"] == 4
        and rock["look"] == original["sections"][1]["look"]
        and paired["road_edges"]["strips"][3]["triangles"] == 6291,
        "Unexpected rock in paired control",
    )
    return (
        meta,
        original,
        paired,
        visual_cutbank.stage_override(native.read_bytes(), original),
    )


# Only move shared cut points away from the road. Hash the open edges of
# the welded display terrain into 1.25 m cells in the UE horizontal plane.
# A whole mixed face that might approach one within a cell is protected.
# This deliberately includes margins of aprons, drains and display holes.
_LOCK = """
        var perimeter = new HashSet<(int, int)>();
        void Edge(int i, int j)
        {
            var key = Pair(i, j);
            if (!perimeter.Add(key)) perimeter.Remove(key);
        }
        for (int k = 0; k < indices.Count; k += 3)
        {
            int a = ids[indices[k]], b = ids[indices[k+1]], c = ids[indices[k+2]];
            Edge(a,b); Edge(b,c); Edge(c,a);
        }
        var reserve = new HashSet<(int,int)>();
        static int Cell(float cm) => (int)MathF.Floor(cm / 125f);
        foreach (var (i,j) in perimeter)
        {
            var a = positions[first[i]];
            var b = positions[first[j]];
            for (int x = Cell(Math.Min(a.X,b.X))-1; x <= Cell(Math.Max(a.X,b.X))+1; x++)
                for (int y = Cell(Math.Min(a.Y,b.Y))-1; y <= Cell(Math.Max(a.Y,b.Y))+1; y++)
                    reserve.Add((x,y));
        }
        bool Protected(int i, int j, int k)
        {
            var a = positions[first[i]];
            var b = positions[first[j]];
            var c = positions[first[k]];
            var lo = Vector3.Min(Vector3.Min(a,b),c);
            var hi = Vector3.Max(Vector3.Max(a,b),c);
            for (int x = Cell(lo.X); x <= Cell(hi.X); x++)
                for (int y = Cell(lo.Y); y <= Cell(hi.Y); y++)
                    if (reserve.Contains((x,y))) return true;
            return false;
        }
        int locked = 0;
"""
_HOLD = """
            if (Protected(a,b,c))
            {
                nodes[ab].Interior = nodes[ac].Interior = false;
                locked++;
            }"""
_CHECK = """
        int active = nodes.Values.Count(v => v.Interior && v.Count == 2);
        if (locked == 0 || active == 0)
            throw new InvalidDataException("Empty terrain perimeter or rock trial");
        Console.WriteLine($"Touge bank: {locked} protected faces, {active} eligible crossings");
"""


def _borders(text):
    code = cutbank_edge.adapt(text)
    _require(
        _digest(code)
        == "17ff142c6d4f89476dbe5045dbcd979b832ac12d48293a59855d3d2d8fac4665",
        "Unreviewed rock solver",
    )
    for anchor, addition in (
        ("static (int, int) Pair(int a, int b) => a < b ? (a, b) : (b, a);", _LOCK),
        ("Link(ac, ab);", _HOLD),
        (
            "// Simultaneous updates prevent changes with face order. Project the",
            _CHECK,
        ),
    ):
        _require(code.count(anchor) == 1, "Unknown rock solver hook")
        code = code.replace(
            anchor, addition + anchor if addition == _CHECK else anchor + addition
        )
    return code


def _stage(job, work, meta):
    job, work = Path(job).absolute(), Path(work).absolute()
    src = Path(meta["work"])
    old = Path(meta["control"]).parent
    base = Path(_json(old / "paths.json")["report"]).parents[2]
    for d, a, b in ((job, PAIR, old), (work, src, base)):
        _require(
            d.resolve(strict=True) == d
            and d.parent == a.parent
            and d not in (a, b)
            and re.fullmatch("[0-9a-f]{32}", d.name),
            "Expected a disposable two-gate sibling",
        )
    stage = job / "ir" / gates.STAGE
    expected = {**meta, "stage": str(stage), "work": str(work)}
    _require(_json(job / "toll-trial.json") == expected, "Mismatched two-gate trial")
    code = (work / gates.SOURCE).read_text(encoding="utf8")
    civil = job / "building-trial.json"
    if civil.exists():
        _require(
            _json(civil) == {**expected, "neighbours": BUILDINGS, "renderer": CIVIL}
            and _digest(code) == CIVIL,
            "Unreviewed civil precursor",
        )
    else:
        _require(_digest(code) == gates.RENDERER, "Unreviewed toll precursor")
    for name in ("stage.json", "collision.glb", "render/touge_extended_surface.glb"):
        _pinned(stage / name, sha(Path(meta["stage"]) / name))
    for name in gates.PLANS:
        _pinned(job / name, sha(PAIR / name))
    _pinned(
        work / "touge-markers.json",
        "0ca86aac77fec1d63d0adfb7db82dfdd7e6644a09c1bee87dcb891d7260fb4b5",
    )
    gates.toll.read(stage, gates.STATIONS)
    return stage


def _spec(job, meta, override):
    raw = gates._relocate(Path(meta["control"]).parent, job)
    marker = b'"NativeGround": {\r\n    "Enabled": true'
    _require(
        raw.count(marker) == 1 and json.loads(raw)["NativeGround"] == {"Enabled": True},
        "Expected baseline native ground",
    )
    key = json.dumps(override["class_rock"]).encode()
    return raw, raw.replace(marker, marker + b',\r\n    "class_rock": ' + key)


def _edits(job, work, meta, override):
    src = Path(meta["work"])
    spec, updated = _spec(job, meta, override)
    edits = {job / gates.SPEC: (spec, updated)}
    for file, adapt in ((BORDERS, _borders), (STRIPS, visual_lake.adapt)):
        raw = (src / file).read_bytes()
        new = adapt(raw.decode("utf8"))
        edits[work / file] = (raw, new.encode())
    return edits


def prepare(job, work):
    """Update three files in an unbuilt copy. Add only one lake DDS."""
    job, work = Path(job).absolute(), Path(work).absolute()
    meta, _, _, override = _reference()
    stage = _stage(job, work, meta)
    edits = _edits(job, work, meta, override)
    _require(
        not any(os.path.lexists(work / name) for name in ("acr", "bin"))
        and not os.path.lexists(job / TILE),
        "Expected unbuilt trial",
    )
    for path, (old, _) in edits.items():
        _require(
            path.resolve() == path
            and path.stat().st_nlink == 1
            and path.read_bytes() == old,
            "Unexpected or linked environment target",
        )
    visual_lake.write_tile(job / "render", prepared=stage)
    for path, (_, new) in edits.items():
        path.write_bytes(new)
    return {str(p): sha(p) for p in (*edits, job / TILE)}


def verify_inputs(job, work):
    """Replay the two source files, one settings override and the DDS."""
    job, work = Path(job).absolute(), Path(work).absolute()
    meta, original, _, override = _reference()
    stage = _stage(job, work, meta)
    for path, (_, new) in _edits(job, work, meta, override).items():
        _require(
            path.resolve() == path
            and path.stat().st_nlink == 1
            and path.read_bytes() == new,
            f"Changed environment target {path.name}",
        )
    _pinned(job / TILE, visual_lake.TEXTURE_SHA256)
    _require(
        visual_lake._sidecar(stage) == job / TILE and (job / TILE).stat().st_nlink == 1,
        "Unregistered Deep Blue tile",
    )
    return visual_cutbank.verify_generated((work / GROUND).read_bytes(), original)


def _ground(ng, parent, stone, work):
    # Exact paired -> protected trial deltas. At two almost equal axis
    # projections, a float cross product chose Y over X or plan. Mixed adds
    # one welded position before UVs, then drops one projected copy overall.
    # The rock pass adds two copies. No changes to triangle or slot counts.
    wanted = deepcopy(parent)
    _require(
        ng["config"] in (str(work / GROUND), str(Path("<work>") / GROUND)),
        "Wrong ground report",
    )
    wanted["config"] = ng["config"]
    mixed, rock, _ = wanted["sections"]
    del wanted["relief"]["maps"][rock["look"]]
    rock["look"] = stone
    wanted["relief"]["summary"] = "5 of 5 textures with the game's ORM and normal map"
    mixed["uv"] = (
        "box: 866317 triangles on the plan plane, 57493 on X, 57695 on Y; 559588 -> 665694 vertices, repeat 3 m"
    )
    rock["uv"] = (
        "box: 3465 triangles on the plan plane, 17145 on X, 11190 on Y; 24447 -> 32624 vertices, repeat 4 m"
    )
    wanted["mixed"]["m2"] += 42
    wanted["mixed"]["texture_m2"]["T_TrampledSoil_BC"] += 15
    wanted["mixed"]["texture_m2"]["T_Stones_On_Soil_B"] += 23
    _require(
        ng == wanted, "Ground registration, projection, relief or class counts changed"
    )
    return 1


def _review(job, work, visual):
    from integrations import toll_neighbours_native as neighbours

    job, work = Path(job).absolute(), Path(work).absolute()
    override = verify_inputs(job, work)
    stage = job / "ir" / gates.STAGE
    visual_lake.verify(visual, prepared=stage)
    _, _, parent, _ = _reference()
    ng = visual["native_ground"]
    delta = _ground(ng, parent["native_ground"], override["class_rock"][0], work)
    _require(
        visual["terrain"]
        == f"{1021308 + delta} vertices, 1329327 triangles in 7 sections",
        "Additional terrain edits",
    )
    # Validate every non-environment field against the actual paired report.
    # The building adapter owns its own four sections and export size.
    previous = deepcopy(visual)
    del previous["objects"][visual_lake.LAYER]
    previous["native_ground"] = deepcopy(parent["native_ground"])
    previous["native_ground"]["config"] = ng["config"]
    previous["terrain"] = parent["terrain"]
    previous["uv_wrap"]["vertices"] -= delta
    civil = (job / "building-trial.json").is_file()
    old_size = 337915020 if civil else 334763400
    _require(
        previous["export_bytes"] == f"1721 -> {old_size + 98 * delta}",
        "Changed visual export size",
    )
    previous["export_bytes"] = f"1721 -> {old_size}"
    check = deepcopy(previous)
    if civil:
        info = neighbours.read(stage, BUILDINGS)
        check = neighbours.restore_view(check, info)
        check["triangles_total"] -= info["delta"]
    gates.toll.verify(check, stage, gates.STATIONS)
    check["native_ground"]["config"] = parent["native_ground"]["config"]
    check["export_bytes"] = parent["export_bytes"]
    _require(
        check == parent,
        "Unexpected change to road, verge, paving, plants or other visuals",
    )
    return previous, {
        "lake": deepcopy(visual["objects"][visual_lake.LAYER]),
        "rock": override["class_rock"][0],
        "triangles": ng["triangles_by_class"],
        "box_vertex_delta": delta,
        "road_edges": True,
        "border_sha256": sha(work / BORDERS),
        "strip_sha256": sha(work / STRIPS),
    }


def verify(job, work, visual):
    """Validate the actual native report before any parent comparison."""
    return _review(job, work, visual)[1]


def restore_view(job, work, visual):
    """Return a separate verified view for building_trial._report."""
    return _review(job, work, visual)[0]

"""Private, visual-only V9 comparison for two civil edge treatments."""

from collections import Counter

from integrations import sky_civil_edge_clip as clip
from integrations import sky_civil_edge_grade as grade
from integrations import sky_civil_edge_packet as packet
from integrations import sky_civil_edge_source as src
from integrations import sky_civil_edge_survey as survey
from integrations import sky_civil_edge_wall as wall
from integrations import sky_verge, sky_verge_material
from touge import art_boundary
from touge.acr import _require
from touge.project import sha


def propose(index, mesh, runs, surfaces):
    changes = []
    groups = sky_verge.holds()
    for r in runs:
        if r["decision"] not in ("steel_height_diagnostic", "plinth_preview"):
            continue
        p = survey.trace(mesh, r)
        roots = sky_verge_material.roots(index, p[:, :2])
        _require(not r["protected"] and r["side"] == "left", "Protected roadside")
        if r["id"] == survey.CABLE:
            road = p[:, 2] - art_boundary.station(p, src.art_control.path()).rise
            parts, d = grade.rail(mesh, r, surfaces, road)
        elif r["id"] == survey.WALL:
            parts, d = wall.fit(mesh, r, surfaces, roots)
        else:
            raise ValueError("Unregistered trial")
        _require(parts is not None, "Rejected " + str(d))
        d["margins_m"] = survey.margins(parts, roots, groups)
        d["ranges"] = [(s, a, b) for s, a, b, _ in parts]
        changes.extend(parts)
        r["trial"] = d
    _require(sum("trial" in r for r in runs) == 2, "Incomplete civil comparison")
    return changes


def build():
    src.HOME.mkdir(exist_ok=True, parents=True)
    index = src.v9.registered()[0]
    stage, mesh, rails, walls, extra = src.recover()
    runs = survey.route(mesh, rails, walls, extra)
    surfaces = list(clip.surfaces(stage, mesh))
    totals = {
        name: survey.audit(mesh, rails, walls, v, name)
        for name, v in zip(("display", "collision"), surfaces, strict=True)
    }
    totals["decisions"] = survey.status(runs)
    totals["not_placed"] = dict(Counter(x["status"] for x in extra["not_placed"]))
    changes = propose(index, mesh, runs, surfaces)
    proposed = packet.changed(mesh, changes)
    archive = survey.raw_probe(mesh, proposed, runs, surfaces[0])
    # The steel trial has no upper-return support. Publish only the wall.
    changes = [part for part in changes if part[0] in (30, 32, 33)]
    proposed = packet.changed(mesh, changes)
    totals["changed_quads"] = dict(
        Counter(s for s, a, b, _ in changes for j in range(a, b))
    )
    common = {
        "version": 1,
        "control": index["id"],
        "mesh": index["mesh"],
        "frame": index["frame"],
        "cell": index["cell"],
        "origin": index["origin"],
        "vertexStride": src.gv.VERTEX.itemsize,
    }
    report = dict(
        **common,
        units="local east north up in metres, relative to origin",
        control_sha256=src.v9.FILES["index.json"],
        inputs={str(p): pin for p, pin in src.PINS.items()},
        laser=archive,
        plant_sectors=survey.SECTORS,
        summary=totals,
        registration=extra,
        runs=runs,
    )
    cells = packet.write(index, mesh, proposed, src.HOME)
    _require({row["key"] for row in cells} == {"-1_-10", "0_-10"}, "Unexpected cell")
    for row in cells:
        row["group"] = "plinth_hypothesis"
    dest = src.HOME / "survey.json"
    dest.write_bytes(src.gv.encode(report))
    bundle = dict(**common, survey_sha256=sha(dest), cells=cells)
    output = src.HOME / "index.json"
    output.write_bytes(src.gv.encode(bundle))
    print(totals)
    print("index", sha(output), "survey", sha(dest))
    return bundle


if __name__ == "__main__":
    build()

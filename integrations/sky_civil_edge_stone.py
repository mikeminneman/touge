"""Isolated optional V9 southern retaining face. Read the original control only."""

import json

import numpy as np
import shapely as sh

from integrations import sky_civil_edge_clip as clip
from integrations import sky_civil_edge_ground as cut
from integrations import sky_civil_edge_source as src
from integrations import sky_civil_edge_stone_fit as fit
from integrations import sky_civil_edge_stone_mesh as stone
from integrations import sky_civil_edge_stone_packet as packet
from integrations import sky_civil_edge_stone_sight as sight
from integrations import sky_civil_edge_stone_view as view
from integrations import sky_civil_edge_survey as survey
from integrations import sky_verge
from touge.acr import _require
from touge.project import sha

OUT = src.HOME / "stone"
EVIDENCE = "4ac565ce7549d9fa7147db9cb697ba2a264d541a1b1fb44ef6326b2f204c5c04"
SEED = 123


def alternative(mesh, r, p, g, index, collision, groups, rays, colors):
    samples, measurements = fit.profile(p, g)
    plants = cut.roots(index, p)
    track = fit.back_depth(samples, plants)
    untrimmed = (
        stone.generate(track, colors, SEED)[0]["xyz"].reshape(-1, 3, 3).astype(float)
    )
    initial = sight.contacts(untrimmed, rays, 0.25)
    old = np.vstack(
        [
            mesh[s]["xyz"][a:b][:, :4][:, src.QUAD[:2]].reshape(-1, 3, 3)
            for s, a, b in r["parts"]
        ]
    ).astype(float)
    # A low veneer follows the measured grade and leaves the crest to the bank.
    # Never drop an entire station, an upper return or a sightline from the check.
    shift, recess = 0.0, 0.0
    if r["id"] == survey.SOUTH[0]:
        _require(len(initial) > 0, "Unexpected brow clearance")
        shift, recess = 0.030, 0.200
        track[:, 1:3] -= track[:, 3:5] * shift
        track[:, 6] -= recess
        track[:, 7] = 0.015
    v, metadata = stone.generate(track, colors, SEED)
    stone.sealed(v)
    tri = v["xyz"].reshape(-1, 3, 3).astype(float)
    _require(not sight.contacts(tri, rays, 0.255), "Blocked protected ray")
    road = sight.road(tri)
    _require(road > 0.25, "Blocked driving envelope")
    display = clip.Surface(cut.control_triangles(p, index)[0])
    check = {
        k: fit.contact(track, layer)
        for k, layer in (("display", display), ("collision", collision))
    }
    _require(
        all(
            c["top_m"] > 0.005 and c["seat_m"] > 0.1 and c["min_visible_m"] > 0.035
            for c in check.values()
        ),
        "Contact failed",
    )
    margins = survey.margins([(30, 0, 0, tri)], plants, groups)
    _require(margins["v9_envelopes"] > 0.03, "Near root")
    return v, {
        "id": r["id"],
        "timed_m": r["timed_m"],
        "removed": r["parts"],
        "removed_faces": len(old) * 2,
        "mesh": metadata,
        "ground": check,
        "road_envelope_m": road,
        "measurements": measurements,
        "shift_roadward_m": shift,
        "below_brow_grade_m": recess,
        "final_station_EN_normal_base_top_back": track.tolist(),
        "local_envelopes": len(plants),
        "margins_m": margins,
        "old_buffer_hits": sight.contacts(old, rays, 0.25),
        "full_height_buffer_hits": initial,
        "final_buffer_hits": [],
    }


def build():
    doc, rows, mesh = cut.control()
    packet.gate(rows)
    for path, pin in src.PINS.items():
        _require(sha(path) == pin, "Unregistered civil input")
    _require(
        sha(cut.CUT / "evidence.json") == EVIDENCE
        and sha(survey.OVERRIDES) == survey.MANUAL,
        "Changed case",
    )
    _require(
        not set(survey.SOUTH) & json.loads(survey.OVERRIDES.read_bytes()).keys(),
        "Manual trace",
    )
    index = src.v9.registered()[0]
    _require(index["cell"] == 128 and src.gv.VERTEX.itemsize == 28, "Wrong grid")
    g = cut.extract(doc, rows, mesh)
    try:
        fit.profile(survey.trace(mesh, rows[survey.CABLE]), g)
    except ValueError as exc:
        _require(str(exc) == "Missing step", "Unrecognised control")
    else:
        raise ValueError("Unexpected step at the held wire")
    paths = [survey.trace(mesh, rows[uid]) for uid in survey.SOUTH]
    lines = sh.STRtree([sh.LineString(p[:, :2]) for p in paths])
    v, f = src.collision(json.loads((src.IR / "stage.json").read_bytes()))
    collision = clip.Surface(np.concatenate(list(clip.near(v, f, lines, 1.30))))
    rays = sight.registered()
    groups = sky_verge.holds()
    colors = stone.palette(index)
    vertices = []
    cases = []
    for uid, p in zip(survey.SOUTH, paths, strict=True):
        part, summary = alternative(
            mesh, rows[uid], p, g, index, collision, groups, rays, colors
        )
        vertices.append(part)
        cases.append(summary)
    v = np.concatenate(vertices)
    _require(
        sum(r["removed_faces"] for r in cases) == 1168, "Unexpected removed geometry"
    )
    cams = view.views(index, v)
    OUT.mkdir(exist_ok=True)
    cell, n = packet.write(index, rows, mesh, v, OUT)
    common = {
        "version": 1,
        "control": index["id"],
        "frame": index["frame"],
        "mesh": index["mesh"],
        "cell": 128,
        "origin": index["origin"],
        "vertexStride": 28,
    }
    summary = dict(
        **common,
        units="local east north up metres relative to origin",
        purpose="Optional stone facing hypothesis only",
        survey=cut.REGISTER,
        cut=EVIDENCE,
        overrides=survey.MANUAL,
        control_sha256=src.v9.FILES["index.json"],
        sectors=cut.SECTORS,
        unchanged_prefix_bytes=n,
        unchanged_slots=packet.KEEP,
        seed=SEED,
        texture=stone.TEXTURE,
        held=[survey.CABLE],
        new_faces=len(v) // 3,
        removed_faces=1168,
        rays=len(rays),
        pad_m=0.255,
        views=cams,
        size=list(view.SIZE),
        cases=cases,
        reference="https://www.youtube.com/watch?v=CvvTgq8tEio&t=2358s",
        uncertainty="Observed surface type only. No precise time match, verified endpoints, as-built dimensions or drive check.",
    )
    file = OUT / "survey.json"
    file.write_bytes(src.gv.encode(summary))
    target = OUT / "index.json"
    target.write_bytes(
        src.gv.encode(dict(**common, survey_sha256=sha(file), cells=[cell]))
    )
    print("index", sha(target), "survey", sha(file), "packet", cell["cell"]["file"])
    return summary


if __name__ == "__main__":
    build()

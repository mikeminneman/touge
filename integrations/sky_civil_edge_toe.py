"""Same-lattice optional cut at the long left plinth. No change to the original."""

import json
from collections import Counter

import numpy as np
import shapely as sh

from integrations import sky_civil_edge_check as check
from integrations import sky_civil_edge_clip as clip
from integrations import sky_civil_edge_ground as cut
from integrations import sky_civil_edge_source as src
from integrations import sky_civil_edge_survey as survey
from integrations import sky_civil_edge_toe_fit as fit
from integrations import sky_civil_edge_toe_packet as packet
from integrations import sky_verge
from touge.acr import _require
from touge.project import sha

OUT = src.HOME / "toe"


def describe(values):
    return {
        "n": len(values),
        "minimum": float(values.min()),
        "median": float(np.median(values)),
        "p90": float(np.quantile(values, 0.90)),
        "maximum": float(values.max()),
    }


def measure(xyz, faces, touched, p, g, held):
    surface = clip.Surface(xyz[faces])
    line = np.stack([p[:-1], p[1:]], axis=1)
    lip = surface.profile(line)
    base = surface.profile((line - [0, 0, 1.10]).astype("f4"))
    _require(
        lip.ok.all()
        and base.ok.all()
        and lip.lo.min() > 0.05
        and base.hi.max() < -0.05,
        "Open soil contact",
    )
    probe = g[held]
    sample = surface.profile(np.repeat(probe[:, None], 2, axis=1))
    side = cut.axes(p, probe)[1]
    # The outer search window also crosses the road. Require complete
    # support in the entire editable band before evaluating soil errors.
    _require(
        sample.ok[abs(side) <= 0.345].all() and not sample.parts[~sample.ok].any(),
        "Missing validation point",
    )
    strip = abs(side) < 0.16
    return {
        "exposure_m": describe(lip.lo),
        "max_exposure_m": float(lip.hi.max()),
        "min_seat_m": float(-base.hi.max()),
        "within_span_variation_m": describe(lip.hi - lip.lo),
        "toe_error_m": describe(abs(sample.lo[strip])),
        "full_error_m": describe(abs(sample.lo[sample.ok])),
        "outside_soil": int((~sample.ok).sum()),
        "slope_degrees": describe(fit.angles(xyz[faces[touched]])),
    }


def study(index, d, r, points, groups):
    p = points
    tri, slots = cut.control_triangles(p, index)
    roots = cut.roots(index, p)
    data, classes, names = survey.evidence.crop(p[:, :2])
    _require(names == ["08MF7077"], "Changed ground sheet")
    g = data[classes == 2]
    xyz, faces, border = cut.lattice(tri)
    active, fixed = fit.domains(p, xyz, faces, border, slots, roots, groups)
    new, held, dist = fit.fit(p, g, xyz, faces, active)
    changed, touched, drift = fit.acceptance(xyz, new, faces, active, fixed, groups)
    before = measure(xyz, faces, touched, p, g, held)
    after = measure(new, faces, touched, p, g, held)
    for name in ("toe_error_m", "full_error_m", "within_span_variation_m"):
        _require(
            all(after[name][q] < before[name][q] for q in ("median", "p90")),
            "Poor generalisation",
        )
    polys = sh.polygons(tri[touched, :, :2])
    line = sh.LineString(p[:, :2])
    overlap = line.intersection(sh.union_all(polys)).length
    pts = sh.points(roots[:, :2])
    gap = float(
        (sh.distance(pts, polys[sh.STRtree(polys).nearest(pts)]) - roots[:, 2]).min()
    )
    _require(gap > 0.035 and not changed[border].any(), "Exposed plant or border")
    OUT.mkdir(exist_ok=True)
    cells, records = packet.archive(OUT, index, d, xyz, new, faces, slots)
    measurements = {
        "affected_faces": dict(Counter(int(s) for s in slots[touched])),
        "changed_vertices": int(changed.sum()),
        "serialized_copies": records,
        "soil_cut_m": describe((xyz - new)[changed, 2]),
        "plant_envelopes": len(roots),
        "min_envelope_m": gap,
        "footprint_m": float(overlap),
        "length_m": line.length,
        "before": before,
        "after": after,
        "projected_pavement_delta_m": drift,
        "unchanged_border_vertices": int(border.sum()),
        "class2_sheet": names[0],
        "max_sixth_elliptical_radius": float(dist[changed].max()),
        "id": r["id"],
        "timed_m": r["timed_m"],
        "cuts_EN_oldU_newU": np.c_[xyz[changed], new[changed, 2]].tolist(),
    }
    return cells, measurements


def build():
    d = packet.registered()
    index = src.v9.registered()[0]
    _require(
        sha(survey.OVERRIDES) == survey.MANUAL and d["survey_sha256"] == cut.REGISTER,
        "Changed civil review",
    )
    source = json.loads(src.gv.checked(src.HOME / "survey.json", cut.REGISTER))
    (r,) = [a for a in source["runs"] if a["id"] == survey.WALL]
    _require(r["decision"] == "plinth_preview" and not r["protected"], "Protected wall")
    points = packet.lip(index, r, d)
    cells, summary = study(index, d, r, points, sky_verge.holds())
    report = OUT / "survey.json"
    common = {
        key: d[key]
        for key in (
            "version",
            "frame",
            "mesh",
            "control",
            "origin",
            "cell",
            "vertexStride",
        )
    }
    report.write_bytes(
        src.gv.encode(
            dict(
                **common,
                units="local ENU metres relative to origin",
                plinth=check.INDEX,
                laser=source["laser"]["08MF7077"],
                sectors=cut.SECTORS,
                measurements=summary,
                warning="Visual soil only. Collision remains at the previous height. No constructed gutter inferred.",
            )
        )
    )
    file = OUT / "index.json"
    file.write_bytes(
        src.gv.encode(dict(**common, survey_sha256=sha(report), cells=cells))
    )
    print(
        "index",
        sha(file),
        "survey",
        sha(report),
        [(c["key"], c["slots"]) for c in cells],
    )
    print({k: v for k, v in summary.items() if not k.startswith("cuts_")})
    return summary


if __name__ == "__main__":
    build()

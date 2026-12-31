"""Separate mutually exclusive material option from the raw close-plane study."""

import argparse
import json

import numpy as np

from integrations import sky_shoulder as base
from integrations import sky_shoulder_direct as direct
from touge.acr import _require
from touge.project import sha

HOME = direct.HOME
PARENT = "6de2e16175a618a2b813a2eb8948c87e123a1fbad41af3ee650c1380a8f53c58"


def compare(d, q, prior, new):
    n, tri = len(d["xyz"]), d["faces"]
    first = base.blend.supported(d)
    passed = direct.supported(q)
    rescued = ~first["ground"] & passed[:n]
    rescued_face = ~first["ground"][tri].all(1)
    expanded = new["touched"] & ~prior["touched"]
    extra = new["used"] & ~prior["used"]
    direct_faces = new["touched"] & rescued_face
    direct_nodes = np.zeros(n, bool)
    direct_nodes[tri[direct_faces]] = True
    direct_nodes &= ~first["ground"]
    _require(
        not (prior["touched"] & ~new["touched"]).any()
        and not (prior["used"] & ~new["used"]).any()
        and (new["fade"] + 1e-10 >= prior["fade"]).all(),
        "Lost prior shoulder coverage",
    )
    _require(
        not (new["touched"] & (d["reserve"] | d["protected"])).any()
        and not new["used"][d["held"]].any()
        and passed[:n][direct_nodes].all()
        and passed[n:][direct_faces].all(),
        "New support outside direct limits",
    )
    for key in first.keys() - {"ground"}:
        _require(np.array_equal(first[key], new["flags"][key]), "Changed fixed hold")
    _require(direct_faces.any() and extra.any(), "No measured extension")
    seam, length = new["seam"], new["length"]
    was = prior["used"][seam].any(1)
    now = new["used"][seam].any(1)
    selected = q[np.r_[direct_nodes, direct_faces]]
    return {
        "parent": PARENT,
        "laser": direct.LAS,
        "metric": "LAS class 2, nearest 32 within 0.85 m. Angle between upward normals in degrees.",
        "limits": "distance <0.42 m, count >=9, quadrants >=3, determinant >0.03, RMS <0.10 m, abs height <0.16 m, normal difference <15 deg, complete halo",
        "tested_points": len(q),
        "raw_fit_corners": int(passed[:n].sum()),
        "raw_fit_centres": int(passed[n:].sum()),
        "coarse_fail_direct_pass": int(rescued.sum()),
        "new_corners": int(extra.sum()),
        "new_faces": int(expanded.sum()),
        "new_join_m": float(length[~was & now].sum()),
        "new_faces_using_direct": int(direct_faces.sum()),
        "direct_only_corners_supporting_faces": int(direct_nodes.sum()),
        "direct_new_max_abs_dz_m": float(abs(selected[:, 6]).max()),
        "direct_new_max_normal_deg": float(selected[:, 8].max()),
        "direct_new_max_rms_m": float(selected[:, 7].max()),
        "direct_new_min_neighbours": int(selected[:, 1].min()),
        "retained_corners": int(prior["used"].sum()),
        "retained_changes": int(
            (prior["used"] & (new["codes"] != prior["codes"]).any(1)).sum()
        ),
        "coarse_precedence": "The first supported faces retain their original basis. Additional faces that failed that screen must pass the direct centroid and every previously failed corner.",
    }


def generate(d, q, index):
    _require(sha(base.HOME / "index.json") == PARENT, "Unexpected first option")
    prior = base.blend.solve(d)
    proposal = direct.candidate(d, q)
    result = base.blend.solve(proposal)
    delta = compare(d, q, prior, result)
    outputs = base.generate(proposal, index)
    report = json.loads(outputs["audit.json"])
    manifest = json.loads(outputs["index.json"])
    report["direct"] = delta
    outputs["audit.json"] = base.encode(report)
    manifest["audit_sha256"] = base.digest(outputs["audit.json"])
    outputs["index.json"] = base.encode(manifest)
    return outputs


def run(verify):
    d = base.data()
    q = direct.measure(d)
    outputs = generate(d, q, base.src.registered()[0])
    for name, raw in outputs.items():
        path = HOME / name
        if verify or path.exists():
            _require(path.read_bytes() == raw, "Direct shoulder replay changed")
        else:
            with path.open("xb") as dest:
                dest.write(raw)
        print(name, len(raw), base.digest(raw))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true")
    run(cli.parse_args().verify)

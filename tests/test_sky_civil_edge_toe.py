"""Freeze protected ground, shared copies and every original binding."""

import numpy as np
import pytest
import shapely as sh

from integrations import sky_civil_edge_source as src
from integrations import sky_civil_edge_toe_fit as fit
from integrations import sky_civil_edge_toe_packet as packet


def data():
    p = np.c_[np.arange(5.0), np.zeros((5, 2))]
    xyz = np.array([[2.0, 0.1, 0.5], [2.0, -0.15, 0.2], [2.5, 0.1, 0.5]])
    faces = np.array([[0, 1, 2]])
    groups = {k: sh.STRtree([]) for k in ("deck", "edge", "road", "paint")}
    return p, xyz, faces, groups


def test_root_guard_is_interior_sensitive():
    p, x, f, groups = data()
    border = np.zeros(3, bool)
    slots = np.array([13])
    a, _ = fit.domains(p, x, f, border, slots, np.array([[2.15, -0.04, 0.02]]), groups)
    assert not a.any()
    b, _ = fit.domains(p, x, f, border, slots, np.array([[2.0, 1.0, 0.05]]), groups)
    assert b.all()
    c, _ = fit.domains(
        p, x, f, border, np.array([8]), np.array([[2.0, 1.0, 0.05]]), groups
    )
    assert not c.any()


@pytest.mark.parametrize(
    "case", ["protected", "border", "xy", "raise", "depth", "deck", "edge"]
)
def test_illegal_cut_rejection(case):
    _, old, faces, groups = data()
    new = old.copy()
    new[0, 2] -= 0.2
    fixed = np.array([case == "protected"])
    allowed = np.full(3, case != "border")
    if case == "xy":
        new[1, 0] += 0.01
    elif case == "raise":
        new[0, 2] = 1
    elif case == "depth":
        new[0, 2] = 0.14
    elif case in ("deck", "edge"):
        groups[case] = sh.STRtree([sh.box(2.1, 0.0, 2.15, 0.04)])
    with pytest.raises(ValueError, match="Forbidden|Pavement"):
        fit.acceptance(old, new, faces, allowed, fixed, groups)


def test_untouched_copies_and_index_replay():
    _, old, f, _ = data()
    a = np.zeros(3, src.gv.VERTEX)
    a["xyz"] = old
    a["slot"] = 13
    a["uv"] = 0.5
    a["bgra"] = 123
    raw = a.tobytes() + f.astype("<u4").tobytes()
    row = {"parts": [[13, 3, 3, 0, 0, 0, 0, 0, 0]]}
    new = old.astype("f4")
    new[0, 2] = 0.4
    mask = {a["xyz"][0].tobytes(): 0}
    normal = np.tile([0, 0, 127], (3, 1))
    _, out, _, seen, records = packet.change(row, raw, mask, new, normal)
    assert seen == [0] and len(records) == 1
    assert out[28:] == raw[28:]
    assert out[15:28] == raw[15:28]
    row["parts"][0][0] = 7
    with pytest.raises(ValueError, match="Protected"):
        packet.change(row, raw, mask, new, normal)

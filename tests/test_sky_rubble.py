"""Synthetic acceptance and rejection of the local breakline comparison."""

import numpy as np
import pytest
import shapely as sh

from integrations import sky_civil_edge_source as src
from integrations import sky_rubble as trial
from integrations import sky_rubble_audit as audit
from integrations import sky_rubble_grade as grade
from integrations import sky_rubble_grid as grid
from integrations import sky_rubble_packet as packet


def strip():
    p = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [2.0, 0.0, 0.0]])
    points = np.array([[x, y, 0.25] for x in (0.0, 1.0, 2.0) for y in (-1.0, 1.0)])
    tri = points[[[0, 2, 3], [3, 1, 0], [2, 4, 5], [5, 3, 2]]]
    return p, tri


def test_split_preserves_border_and_root_centres():
    p, tri = strip()
    roots = np.array([[0.7, -0.5, 0.03]])
    q, children, owners, report, _ = grid.refine(
        p, tri, np.array([1, 1, 12, 12]), roots
    )
    assert report["new_faces"] > 4 and report["points_added"] > 0
    assert report["border_edges"] == 6
    assert report["frozen_parents"] == 1
    assert (owners == 0).sum() == 1
    assert np.array_equal(q[children[owners == 0]], tri[:1])


@pytest.mark.parametrize("case", ["new boundary", "reversed", "xy"])
def test_winding_and_seam_protection(case):
    _, tri = strip()
    old, faces, _ = grid.cut.lattice(tri)
    children = faces.copy()
    q = old.copy()
    if case == "new boundary":
        children = children[:-1]
    elif case == "reversed":
        children[0] = children[0, ::-1]
    else:
        q[0, 0] += 0.001
    with pytest.raises(ValueError, match="boundary|Reversed|Moved"):
        grid.certify(old, faces, q, children, np.arange(len(children)))


def test_nonmanifold_and_unsupported_lower_shelf():
    p, tri = strip()
    with pytest.raises(ValueError, match="Nonmanifold"):
        grid.perimeter(np.array([[0, 1, 2], [0, 1, 3], [0, 1, 4]]))
    with pytest.raises(ValueError, match="Unconfirmed"):
        grade.ground(p, tri.reshape(-1, 3))


def test_interior_deviation_is_detected():
    _, tri = strip()
    new = tri.copy()
    new[:, :, 2] += new[:, :, 0] * 0.1
    area = np.array([sh.box(0.2, -0.1, 1.2, 0.1)])
    assert audit.projection(tri, new, area) == pytest.approx((0.02, 0.12))
    with pytest.raises(ValueError, match="footprint"):
        audit.contacts(tri, new, np.array([[0.25, 0.0, 0.05]]), {})


def test_no_marker_overlap():
    _, tri = strip()
    new = tri.copy()
    new[2:, 1, 2] -= 0.017
    groups = {"paint": sh.STRtree([sh.box(1.1, -0.95, 1.85, 0.95)])}
    with pytest.raises(ValueError, match="Pavement"):
        audit.contacts(tri, new, np.array([[0.25, 0.0, 0.05]]), groups)


def test_protected_bytes_even_in_shared_cell():
    v = np.zeros(3, src.gv.VERTEX)
    v["slot"] = 3
    data = v.tobytes() + np.arange(3, dtype="<u4").tobytes()
    cell = {"parts": [[3, 3, 3]]}
    packet.verify(cell, data, cell, data, None, None, None, None, None)
    other = bytearray(data)
    other[17] = 8
    with pytest.raises(ValueError, match="Unrelated"):
        packet.verify(cell, data, cell, other, None, None, None, None, None)


def test_equal_counts_cannot_hide_a_different_view(monkeypatch):
    monkeypatch.setattr(trial.sight, "registered", lambda: np.zeros((2, 2, 3)))
    monkeypatch.setattr(trial.sight, "contacts", lambda cv, *_: cv)
    with pytest.raises(ValueError, match="horizon"):
        trial.visibility([1], [0])

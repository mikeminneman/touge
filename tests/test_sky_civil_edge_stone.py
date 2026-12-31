"""Stone case acceptance, visibility, registration and packet rejection."""

import numpy as np
import pytest

from integrations import sky_civil_edge_clip as clip
from integrations import sky_civil_edge_source as src
from integrations import sky_civil_edge_stone_fit as fit
from integrations import sky_civil_edge_stone_mesh as stone
from integrations import sky_civil_edge_stone_packet as packet
from integrations import sky_civil_edge_stone_sight as sight
from integrations import sky_civil_edge_stone_view as view
from integrations import sky_civil_edge_survey as survey


def profile():
    s = np.arange(6) * 0.5
    return np.stack([np.array([t, t, 0.0, 0.0, 1.0, 0.0, 1.0, 0.075]) for t in s])


def shell():
    colors = (np.array([0.1, 0.1]), np.array([[0.5, 0.6], [0.5, 0.5]]))
    return stone.generate(profile(), colors, 121)


def test_closed_and_deterministic():
    v, r = shell()
    assert r["stones"] > 5 and r["core_faces"] == 44
    assert np.all(v["slot"] == 30)
    assert np.array_equal(v, shell()[0])
    stone.sealed(v)
    with pytest.raises(ValueError, match="Open"):
        stone.sealed(v[3:])
    v[:3] = v[:3][::-1]
    with pytest.raises(ValueError, match="Open"):
        stone.sealed(v)


def test_both_surface_contacts():
    tri = np.array([[[-1.0, -1.0, 0.2], [8.0, -1.0, 0.2], [-1.0, 4.0, 0.2]]])
    m = fit.contact(profile(), clip.Surface(tri))
    assert m["top_m"] == pytest.approx(0.795, abs=1.0e-6)
    assert m["seat_m"] == pytest.approx(0.335, abs=1.0e-6)
    with pytest.raises(ValueError, match="Missing"):
        fit.contact(profile(), clip.Surface(tri + [10, 10, 0]))


def test_root_taper_and_rejection():
    q = profile()[:, :-1]
    assert fit.back_depth(q, np.array([[1.0, 0.14, 0.05]]))[
        :, 7
    ].min() == pytest.approx(0.059)
    with pytest.raises(ValueError, match="No room"):
        fit.back_depth(q, np.array([[1.0, 0.05, 0.05]]))


def test_raw_ground_without_step_is_held():
    a, b = np.meshgrid(np.arange(0.03, 2.5, 0.05), np.arange(-0.5, 0.51, 0.05))
    p = profile()[:, [1, 2, 5]]
    q = np.c_[a.ravel(), b.ravel(), np.zeros(a.size)]
    with pytest.raises(ValueError, match="Missing step"):
        fit.profile(p, q)
    q[:, 2] = (q[:, 1] > 0.01).astype(float)
    track, record = fit.profile(p, q)
    assert record["max_plan_residual_m"] < 0.1 and (track[:, 6] > 0.9).all()


def test_protected_ray_grazes_an_interior_not_vertices():
    q = np.array([[[0.0, 0, 0], [2, 0, 0], [0, 2, 0]]])
    rays = np.array(
        [
            [[0.5, 0.5, -1], [0.5, 0.5, 1]],
            [[-0.25, 1.0, 0.25], [-0.25, 1.0, 0.8]],
            [[1, 0.5, 1], [1, 0.5, 3]],
        ]
    )
    assert sight.contacts(q, rays, 0) == [0]
    assert sight.contacts(q, rays, 0.24999) == [0]
    assert sight.contacts(q, rays, 0.25) == [0, 1]


def test_clipped_near_plane():
    tri = np.array([[[0.0, 0, -1], [-1, 1, 2], [1, 0, 2]]])
    q, s = view.clip(tri, np.array([31]))
    assert len(q) == 3 and (s == 31).all()
    assert q[1:, :, 2].min() == pytest.approx(0.12)


def test_strip_gate_rejects_manual_and_vacancies():
    rows = {
        k: {
            "id": k,
            "decision": "road_cut_hold",
            "manual": False,
            "protected": False,
            "parts": [[s, a, b] for s, (a, b) in r.items()],
        }
        for k, r in zip(survey.SOUTH, packet.RANGES, strict=True)
    }
    packet.gate(rows)
    r = rows[survey.SOUTH[1]]
    r["manual"] = True
    with pytest.raises(ValueError, match="Reserved"):
        packet.gate(rows)
    r["manual"] = False
    r["parts"][0][1] -= 1
    with pytest.raises(ValueError, match="shared"):
        packet.gate(rows)


def test_cell_replacement_exact_ranges_and_seams():
    mesh = {
        s: np.zeros((end, 8), src.gv.VERTEX) for s, (_, end) in packet.RANGES[1].items()
    }
    v, _ = shell()
    v["xyz"] += [3220.0, -8400.0, 0.0]
    old = {
        "id": packet.KEY,
        "file": packet.PIN + ".bin",
        "parts": [[s, 1, 3, 0, 0, 0, 2, 2, 2] for s in packet.KEEP]
        + [[31, 1568, 2352], [34, 768, 1152]],
    }
    prefix = bytes([5]) * (40 * len(packet.KEEP))
    raw = prefix + packet.tail(mesh)
    part, data, n = packet.patch(old, raw, mesh, v)
    assert data[:n] == prefix and part["parts"][:-1] == old["parts"][:-2]
    with pytest.raises(ValueError, match="mismatch"):
        packet.patch(old, raw[:-1], mesh, v)
    v["xyz"][0, 0] = 0.0
    with pytest.raises(ValueError, match="Cross-cell"):
        packet.patch(old, raw, mesh, v)

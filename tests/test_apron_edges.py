"""Conservative apron boundary alignment without the game or real survey."""

import sys
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

from touge import terrain_ir

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import apron, apron_edges, render_builder
finally:
    sys.path.pop(0)


def ring():
    inner = np.array([[0, 0], [2, 0], [2, -2], [0, -2]], float)
    outer = inner * 4 + [-3, 3]
    x, z = np.vstack((inner, outer, (inner + outer) / 2)).T
    v = np.c_[x, 11 + 0.08 * x + 0.03 * z, z].astype("<f4")
    faces = []
    for a, b in [(0, 8), (8, 4)]:
        for i in range(4):
            j = (i + 1) % 4
            faces.extend([[b + i, b + j, a + i], [a + i, b + j, a + j]])
    prior = np.array(["supported"] * 7 + ["raised"] + [""] * 8)
    return v, np.array(faces, dtype="<u4"), prior, sh.box(-2, -2, 4, 4)


def test_shared_splits_retain_source_plane_rims_and_all_old_evidence():
    v, f, prior, region = ring()
    grid = v[[[0, 3], [1, 2]]]
    points, faces, error = apron_edges.split(v, f, 8, region, [0, 0], prior)
    np.testing.assert_array_equal(points[: len(v)], v)
    np.testing.assert_array_equal(faces[:8], f[:8])
    assert len(faces) - len(f) == 2 * (len(points) - len(v)) > 0
    assert error < 1e-5
    np.testing.assert_allclose(
        points[:, 1], 11 + 0.08 * points[:, 0] + 0.03 * points[:, 2], atol=1e-5
    )
    added = sh.points(points[len(v) :][:, [0, 2]] * [1, -1])
    assert sh.contains(region, added).all()
    np.testing.assert_allclose(sh.distance(added, region.boundary), 0.005, atol=1e-5)
    terrain_ir._check_tin(grid, points, faces, 4)
    with pytest.raises(ValueError, match="triangle count"):
        terrain_ir._check_tin(grid, points, faces[:-1], 4)
    detached = points.copy()
    detached[0, 1] += 0.03
    with pytest.raises(ValueError, match="attachment gap"):
        terrain_ir._check_tin(grid, detached, faces, 4)


def test_split_refuses_missing_neighbour_and_reviewed_face():
    v, f, prior, region = ring()
    with pytest.raises(ValueError, match="Unpaired"):
        apron_edges.split(v, f[:-1], 8, region, [0, 0], prior[:-1])
    prior[-1] = "steep"
    with pytest.raises(ValueError, match="reviewed face"):
        apron_edges.split(v, f, 8, region, [0, 0], prior)


def test_unrelated_contours_do_nothing():
    v, f, prior, _ = ring()
    points, faces, error = apron_edges.split(
        v, f, 8, sh.box(10, 10, 13, 15), [0, 0], prior
    )
    assert np.array_equal(points, v) and np.array_equal(faces, f) and error == 0


def pocket():
    # A notch between two existing paved sides and a single protruding flap.
    v = np.array(
        [[0, 0, 0], [2, 0, 0], [2, 0, 2], [0, 0, 2], [1, 0, 1], [-1, 0, 1]], float
    )
    f = np.array([[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4], [0, 3, 5]])
    prior = np.array(["supported", "shadow", "", "roof_estimate", ""])
    status = np.array(["supported", "shadow", "supported", "roof_estimate", "shadow"])
    return v, f, prior, status


def test_shortest_interface_fills_supported_notch_and_retains_uncertainty():
    v, f, prior, status = pocket()
    audit = apron_edges.choose(v, f, 0, prior, status, np.ones(5))
    assert status.tolist() == [
        "supported",
        "shadow",
        "supported",
        "roof_estimate",
        "verge",
    ]
    assert audit["preserved_paving"] == 3 and audit["new_paving"] == 1
    assert audit["withheld"] == {"shadow": 1}
    assert audit["interface_after_m"] < audit["interface_before_m"]
    assert audit["added_m2"]["supported"] == 1


@pytest.mark.parametrize(
    "reason", ["obstacle", "raised", "steep", "no_ground", "isolated", "ortho_reject"]
)
def test_notch_never_overrules_a_rejection(reason):
    v, f, prior, status = pocket()
    prior[2] = reason
    if reason != "isolated":
        status[2] = reason
    audit = apron_edges.choose(v, f, 0, prior, status, np.ones(5))
    assert status[2] == reason and audit["preserved_rejections"] == 1
    assert audit["new_paving"] == 0


def test_cannot_relabel_a_flagged_or_disputed_triangle():
    v, f, prior, status = pocket()
    status[1] = "supported"
    with pytest.raises(ValueError, match="Changed apron evidence"):
        apron_edges.choose(v, f, 0, prior, status, np.ones(5))

    prior[1] = "isolated"
    status[1] = "no_ground"
    with pytest.raises(ValueError, match="Changed apron evidence"):
        apron_edges.choose(v, f, 0, prior, status, np.ones(5))


def test_cli_rejects_alignment_without_aprons(monkeypatch, tmp_path):
    monkeypatch.setattr(
        sys, "argv", ["render_builder.py", str(tmp_path), "--apron-edges"]
    )
    with pytest.raises(SystemExit, match="2"):
        render_builder.main()
    with pytest.raises(ValueError, match="requires reviewed"):
        apron.prepare(tmp_path, tmp_path / "unconfigured", align_edges=True)
    with pytest.raises(ValueError, match="Missing reviewed"):
        apron.verify(tmp_path, {"stage": "unconfigured"}, align_edges=True)


def test_report_protects_topology_and_prior_status_counts():
    info = {
        "refinement": {
            "open_interior_edges": 0,
            "max_shared_gap_m": 0,
            "max_height_error_m": 0.0002,
            "added_vertices": 4,
            "added_triangles": 8,
        },
        "edge_alignment": {
            "max_projection_error_m": 0.0001,
            "added_triangles": 4,
            "areas": {
                "gate": {
                    "preserved_paving": 1,
                    "preserved_rejections": 1,
                    "new_paving": 1,
                }
            },
            "baseline": [
                {"id": "gate", "triangles": 1, "counts": {"shadow": 1, "no_ground": 1}}
            ],
        },
        "triangles": 2,
        "areas": [
            {
                "id": "gate",
                "triangles": 2,
                "counts": {"shadow": 1, "no_ground": 1, "supported": 1},
            }
        ],
    }
    apron_edges.verify(info)
    info["refinement"]["max_shared_gap_m"] = 0.03
    with pytest.raises(ValueError, match="geometry"):
        apron_edges.verify(info)
    info["refinement"]["max_shared_gap_m"] = 0
    del info["areas"][0]["counts"]["no_ground"]
    with pytest.raises(ValueError, match="warning"):
        apron_edges.verify(info)

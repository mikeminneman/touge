"""Guard the mobile vote, reviewed exceptions and shared-edge connectivity."""

from pathlib import Path

import numpy as np
import pytest
import shapely as sh

from integrations import apron_review
from integrations import landing_mobile as lm
from integrations import slip_road as slip
from touge import aprons


def test_mobile_reduces_low_cluster_across_batches():
    arrivals = np.array(
        [
            [0.01, 0.01, 1.2],
            [0.01, 0.02, 1.21],
            [0.01, 0.025, 1.0],
            [0.02, 0.01, 1.02],
            [0.06, 0.02, 1.1],
            [-0.01, 0.01, 1.0],
            [0.08, 0.08, 1.03],
        ]
    )
    a = lm._grid([arrivals[:2], arrivals[2:]], [0, 0, 0.08, 0.08])
    assert np.allclose(a, [[0.02, 0.02, 1.01]])
    assert np.allclose(a, lm._grid([arrivals[::-1]], [0, 0, 0.08, 0.08]))


@pytest.mark.parametrize(
    "z,dist,label", [(0, 0, 1), (0.118, 0, 2), (0.06, 0.3, 0), (0.2, 0.29, 0)]
)
def test_mobile_only_votes_when_near_all_four_probes(z, dist, label):
    xyz = np.array([[[0.0, 0.0, 0], [0.01, 0.0, 0], [0.0, 0.01, 0]]])
    cloud = np.array(
        [[0.02 + dist, 0.01, z], [0.02 + dist, 0.02, z], [0.03 + dist, 0.03, z]]
    )
    labels, reach, dz = lm.check(xyz, cloud)
    assert labels.tolist() == [label] and reach[0] >= dist and dz[0] == pytest.approx(z)


def test_single_outlier_cannot_flip_median():
    cloud = np.array([[0.01, 0.02, 0], [0.01, 0.01, 1.3], [0.01, 0.03, 0.005]])
    assert lm.check(np.zeros((1, 3, 3)), cloud)[0].tolist() == [1]


def test_mobile_audit_detects_stale_cache(tmp_path):
    a = np.array([[0.02, 0.02, 1.0], [0.06, 0.02, 1.0], [0.02, 0.06, 1.0]])
    key = apron_review._hash(a.astype("<f8"))
    root = tmp_path / "junctions"
    root.mkdir()
    file = root / ("mms-" + key + ".npy")
    np.save(file, a)
    assert np.array_equal(lm.surface(tmp_path, {"grid_sha256": key}, None, None), a)
    a[1, 2] += 0.01
    np.save(file, a)
    with pytest.raises(ValueError, match="grid"):
        lm.surface(tmp_path, {"grid_sha256": key}, None, None)


def recipe(*, grade=(0,), raised=(1,), amber=(2,)):
    status = np.array(
        [
            "steep",
            "raised",
            "ortho_reject",
            "supported",
            "supported",
            "steep",
            "supported",
        ]
    )
    codes = np.array([1, 1, 0, 1, 2, 0, 0], dtype="u1")
    low = np.ones(7, dtype=bool)
    rim = np.zeros(7, dtype=bool)
    rim[6] = True
    cfg = {
        "grade": list(grade),
        "raised": list(raised),
        "amber": list(amber),
        "candidates": 7,
        "surface_sha256": apron_review._hash(status.astype("S24")),
        "disagree": [4],
        "mobile_sha256": apron_review._hash(codes),
        "mobile_support": 3,
    }
    return cfg, status, low, rim, codes


def test_pin_declined_and_rim_triangles():
    assert slip._labels(*recipe()).tolist() == [
        "grade",
        "raised",
        "amber",
        "survey",
        "disagree",
        "hold",
        "rim",
    ]


@pytest.mark.parametrize(
    "args",
    [
        {"grade": [0, 0]},
        {"grade": [-1]},
        {"grade": [18]},
        {"raised": [2]},
        {"amber": [0]},
        {"grade": [5]},
    ],
)
def test_stale_or_unobserved_exception_is_rejected(args):
    with pytest.raises(ValueError):
        slip._labels(*recipe(**args))


@pytest.mark.parametrize("idx", [0, 1, 2, 3, 4])
def test_rejects_stale_surface_mobile_or_new_overlap(idx):
    cfg, status, low, rim, codes = recipe()
    if idx == 0:
        cfg["disagree"] = []
    if idx == 1:
        status[6] = "raised"
    if idx == 2:
        low[2] = False
    if idx == 3:
        rim[0] = True
    if idx == 4:
        codes[4] = 1
    with pytest.raises(ValueError):
        slip._labels(cfg, status, low, rim, codes)


def test_detached_face_cannot_expand_side_road():
    points = np.array(
        [[0, 0], [0, 1], [1, 0], [1, 1], [2, 0], [2, 1], [4, 0], [4, 1], [5, 0]], float
    )
    faces = np.array(
        [
            [0, 1, 2],
            [2, 1, 3],
            [2, 3, 4],
            [4, 3, 5],
            [6, 7, 8],
            [0, 1, 2],
            [0, 1, 2],
            [0, 1, 2],
        ]
    )
    cfg, *inputs = recipe()
    labels = np.array(
        ["grade", "raised", "amber", "detached", "disagree", "hold", "rim"], dtype="S12"
    )
    cfg["roles_sha256"] = apron_review._hash(labels)
    ix, groups, roles = slip._decide(
        cfg,
        *inputs,
        sh.polygons(points[faces[1:]]),
        np.arange(1, 8),
        faces,
        np.array([0]),
    )
    assert ix.tolist() == [1, 2, 3]
    assert groups["detached"]["faces"] == [4]
    assert roles.tolist() == labels.astype(str).tolist()


def test_two_envelopes_and_registered_landing():
    cfg = aprons.read(Path("routes/skyline.slip.toml"))
    assert cfg["landing_lf_sha256"] == slip._lf(Path("routes/skyline.landing.toml"))
    assert cfg["branch_lf_sha256"] == slip._lf(Path("routes/skyline.branch.toml"))
    assert all(sh.Polygon(s["boundary_uv"]).is_valid for s in cfg["section"])
    assert [s["name"] for s in cfg["section"]] == ["spur", "continuation"]
    assert sum(len(s["disagree"]) for s in cfg["section"]) == 5

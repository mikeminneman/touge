"""Synthetic tests. No survey, private build output, browser or packaging required."""

import sys
from pathlib import Path

import numpy as np
import pytest

from touge import paint_ir, project

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from scripts import gap_length_lab as lab
    from scripts import gap_length_mesh as geo
finally:
    sys.path.pop(0)


@pytest.fixture
def stripe():
    """A 20 cm stripe on a crowned, banked eastbound 2% grade."""
    widths = np.array([-2, -0.6, -0.1, 0, 0.1, 0.6, 2.0])
    s, off = np.meshgrid(np.arange(13), widths, indexing="ij")
    z = 0.02 * s - 0.01 * off + 0.005 * off**2
    v = np.column_stack((s.ravel(), z.ravel(), -off.ravel())).astype("<f4")
    a, w, ids = [], [], []
    for i in range(12):
        for j in range(6):
            x = i * 7 + j
            pair = [[x, x + 7, x + 8], [x, x + 8, x + 1]]
            if j in (2, 3):
                if 5 <= i < 7:
                    ids.extend((len(w), len(w) + 1))
                w.extend(pair)
            else:
                a.extend(pair)
    a, w = np.array(a), np.array(w)
    axis = np.arange(25) / 2
    fit = {"s": axis, "arc": axis, "xy": np.column_stack((axis, np.zeros_like(axis)))}
    pl = {"cx": 6.0, "cz": 0.0, "tx": 20.0, "tz": 30.0, "dy": 5.0, "theta_deg": 42}
    windows = [
        {
            "faces": ids,
            "limits_m": [4.1, 7.9, 4.0, 8.0],
            "caps_m": [5.0, 7.0],
            "flagged_samples": 6,
        }
    ]
    return geo.Surface(
        v,
        np.vstack([a, w[ids]]),
        np.delete(w, ids, axis=0),
        {"letters": np.empty((0, 3), int)},
        a,
        w,
        w[ids],
        s.shape,
        np.zeros(2),
        fit,
        pl,
        windows,
    )


def test_conforming_trial_preserves_coverage_and_warnings(stripe):
    original = stripe.points.copy()
    b, h, q, diagrams = stripe.trial(0, [(2, 3)])
    assert np.array_equal(stripe.points, original)
    assert b[0, 3] == pytest.approx(2.0)
    assert h[0, :2] == pytest.approx([4.202, 7.798], abs=1e-5)
    assert h[0, 3] == pytest.approx(3.596, abs=1e-5)
    assert h[0, 2] - b[0, 2] == pytest.approx(0.2 * 1.596, abs=1e-5)
    assert q["endpoints"] == 2 and not q["held"]
    assert q["flags"] == 6 and q["withheld_white_faces"][0] > 0
    assert q["open_edges"] == 0 and q["unchanged_footprint"]
    assert q["new_faces"] - q["old_faces"] == 2 * q["added_vertices"]
    assert q["paired_after"] - q["paired_before"] == 3 * q["added_vertices"]
    assert q["max_placed_mm"] < 0.2 and q["max_plane_mm"] < 0.1
    assert len(diagrams) == 2 and diagrams[0][1].shape[1:] == (3, 2)
    stats, rows = lab.tabulate(stripe, ["minami"], [{"gap": 1}], b, h, q)
    assert stats["red"]["changed"] == 1 and rows[0]["flags"] == 6
    assert stats["other"]["count"] == 0


def test_protected_road_parent_keeps_one_cap(stripe):
    target = stripe.cut(0, 0, 4.202)
    stripe.allowed.remove(target["asphalt_ids"][0])
    b, h, q, _ = stripe.trial(0)
    assert q["endpoints"] == 1 and q["held"][0]["reason"] == "Protected neighbour"
    assert h[0, 0] == b[0, 0] and h[0, 1] > b[0, 1]


def test_outside_support_and_stale_cap_fail(stripe):
    with pytest.raises(ValueError, match="outside margin"):
        stripe.cut(0, 0, 4.01)
    with pytest.raises(ValueError, match="outside margin"):
        stripe.cut(0, 1, 8.01)
    stripe.old[0, 0] += 0.1
    with pytest.raises(ValueError, match="Row snap"):
        stripe.trial(0)


def test_microscopic_sliver_rejected(stripe):
    with pytest.raises(ValueError, match="4 mm"):
        stripe.cut(0, 0, 4.999)


def test_never_touches_withheld_white(stripe):
    with pytest.raises(ValueError, match="Unregistered white interruption"):
        stripe.trial(0, [(4.4, 4.8)])
    with pytest.raises(ValueError, match="Unregistered white interruption"):
        stripe.trial(0, [(5.0, 7.0)])


@pytest.mark.parametrize("fault", ["missing", "reversed", "tjunction"])
def test_seam_failures_are_detected(stripe, fault):
    op = stripe.cut(0, 0, 4.202)
    road = np.delete(stripe.asphalt, op["asphalt_ids"], axis=0)
    white = np.delete(stripe.white, op["white_ids"], axis=0)
    new = np.vstack((road, white, op["white"], op["asphalt"]))
    paint_ir.verify_edges(new, stripe.shape)
    if fault == "missing":
        broken = new[:-1]
    elif fault == "reversed":
        new[-1] = new[-1, ::-1]
        broken = new
    else:
        # Drop the matching asphalt bisections while retaining the stripe split.
        broken = np.vstack((stripe.asphalt, white, op["white"], op["exposed"]))
    with pytest.raises(ValueError, match="seam"):
        paint_ir.verify_edges(broken, stripe.shape)


def test_footprint_change_rejected():
    vertices = np.array([[0.0, 0.0], [1, 0], [0, 1], [0.5, 0], [0.5, -0.001]])
    original = [[0, 1, 2]]
    geo._same_footprint(vertices, original, [[0, 3, 2], [3, 1, 2]])
    with pytest.raises(ValueError, match="footprint"):
        geo._same_footprint(vertices, original, [[0, 4, 2], [4, 1, 2]])


def test_local_contrast_cannot_authorise_a_pair():
    rgb, lp = np.full(250, 50.0), np.full(250, 2.5)
    for i in (40, 90, 140):
        rgb[i : i + 22] = 5
        if i < 140:
            lp[i : i + 22] = 1
    profile = {
        "lo": 0,
        "photo": rgb,
        "ratio": lp,
        "held_s": np.arange(250) / 5,
        "held_ratio": lp,
        "observed": np.ones(250, bool),
    }
    rows = lab.candidates(profile, (0, 49), {})
    assert [r["reason"] for r in rows] == ["Only 2 consecutive, need 3"] * 2 + [
        "No unique LP match"
    ]
    assert not any(r["gap"] for r in rows)


def test_archive_corner_order_and_digest_must_match(tmp_path):
    points = np.array([[0, 0, 0], [1, 0, 0], [1, 0, -1]], float)
    faces = np.array([[0, 1, 2]], int)
    enu = np.zeros((3, 8), dtype="<f4")
    enu[:, :3] = points[:, [0, 2, 1]] * [1, -1, 1]
    path = tmp_path / "road.bin"
    path.write_bytes(enu.tobytes() + faces.astype("<u4").tobytes())
    item = {
        "name": "road",
        "file": path.name,
        "vertices": 3,
        "indices": 3,
        "sha256": project.sha(path),
    }
    view = {"origin": [0.0, 0.0, 0.0], "meshes": [item]}
    lab._archive(tmp_path, view, points, faces, "road")
    with pytest.raises(ValueError, match="corners"):
        lab._archive(tmp_path, view, points, faces[:, ::-1], "road")
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="Stale"):
        lab._archive(tmp_path, view, points, faces, "road")


def test_publish_is_scoped(tmp_path):
    with pytest.raises(ValueError, match="dedicated"):
        lab.publish(tmp_path / "render", {}, [], ())


def test_demo_has_only_local_derived_outputs(stripe, tmp_path):
    """A miniature synthetic report catches missing files and bad archive links."""
    b, h, q, diagram = stripe.trial(0, [(2, 3)])
    context = [
        {"start": 2.0, "end": 3.0, "gap": None, "reason": "No <return>"},
        {"start": 4.0, "end": 8.0, "gap": 1, "reason": "Registered"},
    ]
    groups, rows = lab.tabulate(stripe, ["minami"], context, b, h, q)
    for name in ("other", "shakushi", "hakonepass"):
        groups[name] = groups["all"]
    stats = {
        "archive": 17,
        "credit": "Synthetic",
        "groups": 1,
        "checks": q,
        "context": context,
        "panels_m": [1.0, 9.0],
        "summary": groups,
        "focus": rows[0],
        "sections": 2,
        "triangles_projected": q["new_faces"],
        "physics": 100,
    }
    out = tmp_path / "gap-length"
    lab.publish(out, stats, rows, diagram)
    assert {item.name for item in out.iterdir()} == {
        "metrics.json",
        "gaps.csv",
        "index.html",
        "gap-105.png",
        "gap-105.svg",
    }
    text = (out / "index.html").read_text("utf8")
    assert "No &lt;return&gt;" in text and "vs=17&amp;m=" in text
    assert "set=south&amp;b=17&amp;gap=" in text
    assert (out / "gap-105.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert "<svg" in (out / "gap-105.svg").read_text("utf8")
    for item in out.iterdir():
        assert str(tmp_path).encode() not in item.read_bytes()

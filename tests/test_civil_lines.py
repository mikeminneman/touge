"""Civil study guard tests. No survey downloads, builder or drive required."""

import json
from pathlib import Path

import numpy as np
import pytest

from integrations import civil_amber as amber
from integrations import civil_lines as lines
from touge import paint_ir


def strip():
    s = np.arange(0, 160, 0.2)
    jitter = 0.11 * np.sin(s * 1.5)
    centre = 0.12 * np.sin(s * 0.045)
    right = 3.8 - 0.17 * np.sin(s * 0.41)
    left = 4.2 + 0.2 * np.cos(s * 0.39)
    span = (right + left) / 12
    y = centre[:, None] - right[:, None] + span[:, None] * np.arange(13)
    grid = np.stack((np.broadcast_to(s[:, None], y.shape), y), axis=2)
    coords = np.stack((-3.25 + jitter, jitter, 3.25 - jitter), axis=1)
    half = np.array([0.075, 0.10, 0.075])
    cuts = (coords + right[:, None])[:, :, None] + half[None, :, None] * [-1, 1]
    return grid, cuts.reshape(-1, 6) / span[:, None], s, span


def test_fairing_is_in_world_space_and_keeps_holds_and_nominal_widths():
    g, c, s, pitch = strip()
    broken = s > 100
    adjusted, report = lines.contours(g, c, s, 0.2, broken, ((0, 25), (140, 160)))
    keep = (s <= 25) | (s >= 140)
    assert np.array_equal(adjusted[keep], c[keep])
    assert np.all(adjusted[:, 0] >= 0) and np.all(adjusted[:, -1] <= 12)
    widths = np.diff(adjusted.reshape(-1, 3, 2), axis=2)[:, :, 0] * pitch[:, None]
    on = (s > 50) & (s < 120)
    assert np.allclose(widths[on][:, [0, 2]], 0.15, atol=0.0051)
    assert np.allclose(widths[on, 1], np.where(broken[on], 0.15, 0.20), atol=0.0051)
    for stats in report.values():
        assert stats["p95_after_mm"] < stats["p95_before_mm"] * 0.15
        assert stats["max_move_m"] <= 0.353
    # Shifting just the asphalt midpoint leaves the fitted stripe in place.
    centre = g[:, 0, 1] + adjusted[:, 2:4].mean(1) * pitch
    assert np.max(abs(centre[on] - 0.12 * np.sin(s[on] * 0.045))) < 0.01


def test_negative_repeated_station_and_invalid_normal():
    x = np.column_stack((np.arange(10.0), np.zeros(10)))
    n = np.tile([0.0, 1.0], (len(x), 1))
    with pytest.raises(ValueError, match="frame"):
        lines.fair(x, n * 2, 1.0, -1, 1)
    x[1] = x[0]
    with pytest.raises(ValueError, match="Repeated"):
        lines.fair(x, n, 1.0, -1, 1)


def test_unobserved_intervals_and_competing_colour_are_never_filled():
    s = np.arange(15.0)
    mask, spans = lines.intervals(s, [(1.2, 5.9), (9.2, 12.1)])
    assert spans == [[2, 5], [10, 12]]
    assert np.flatnonzero(mask).tolist() == [2, 3, 4, 10, 11]
    for invalid in [[(1, 1.8)], [(1, 6), (2, 7)], [(0, 1), (15, 18)]]:
        with pytest.raises(ValueError):
            lines.intervals(s, invalid)
    data = (
        np.zeros((3, 3)),
        np.array([[0, 2, 1]]),
        np.array([[0, 1, 2]]),
        np.array([2]),
        np.array([1]),
    )
    with pytest.raises(ValueError, match="Competing"):
        lines._pieces(data, mask, mask)


def test_material_recut_preserves_rim_and_rejects_an_open_or_shifted_face():
    grid, cuts, s, _ = strip()
    adjusted, _ = lines.contours(grid, cuts, s, 0.2, s > 55, ((0, 5), (151, 160)))
    # Keep end rows intact, as in the source mesh.
    adjusted[[0, -1]] = np.rint(adjusted[[0, -1]])
    ir = np.stack(
        (grid[:, :, 0], 0.02 * grid[:, :, 1] + 5, -grid[:, :, 1]), axis=2
    ).astype("f4")
    dataset = lines._replay(ir, adjusted, 5)
    pts, road, paint, rows, stripes = dataset
    # Every corner must be inside the labelled interval even after subdivision.
    local_x = pts[paint, 0] - rows[:, None] * 0.2
    assert local_x.min() >= -1e-5 and local_x.max() <= 0.20001
    assert set(stripes) == {0, 1, 2}
    holes = (s[:-1] >= 60) & (s[:-1] < 65)
    yellow = (s[:-1] >= 80) & (s[:-1] < 120)
    a, b, c = lines._pieces(dataset, holes, yellow)
    assert lines.verify_partition(
        [a, b, c], pts[: grid.shape[0] * 13].reshape(ir.shape)
    ) == (paint_ir.verify_edges(np.vstack((road, paint)), grid.shape[:2]))
    assert np.array_equal(lines._gap_mask(a, dataset, len(s)), holes)
    with pytest.raises(ValueError, match="Partial"):
        lines._gap_mask(a[:-1], dataset, len(s))
    for damage in ("gap", "move", "reversed"):
        bad = c.copy()
        if damage == "move":
            bad[1, 0, 2] += 0.02
        elif damage == "gap":
            bad = bad[1:]
        else:
            bad[1] = bad[1, ::-1]
        with pytest.raises(ValueError):
            lines.verify_partition([a, b, bad], pts[: len(s) * 13].reshape(ir.shape))


def test_aerial_colour_and_laser_presence_must_both_pass():
    s = np.arange(0, 10, 0.5)
    hits = np.repeat(s, 4)
    offset = np.tile([0, 0, 0.8, -0.8], len(s))
    rgb = np.full((len(s), 29, 3), 60.0, float)
    rgb[:, 14] += [70, 45, 15]
    intensity = np.where(offset == 0, 3.0, 1.0)
    args = (s, hits, offset, intensity, [(0, 10)])
    assert amber.evidence(rgb, *args)[0]["min_red_excess"] == 55
    with pytest.raises(ValueError, match="Uncertain"):
        amber.evidence(rgb[:, :, ::-1], *args)
    with pytest.raises(ValueError, match="Uncertain"):
        amber.evidence(rgb, s, hits, offset, np.ones_like(hits), [(0, 10)])
    rgb[3, 1] = 0
    with pytest.raises(ValueError, match="Missing"):
        amber.evidence(rgb, *args)


def test_missing_original_or_foreign_registration_fails(tmp_path):
    old = np.arange(27, dtype="f4").reshape(3, 3, 3)
    with pytest.raises(ValueError):
        lines._replacement(old, old + 0.01, old)
    path = tmp_path / "index.json"
    path.write_text(json.dumps({"project": "skyline", "frame": "other", "archive": 43}))
    with pytest.raises(ValueError, match="Separate"):
        lines.generate(tmp_path, tmp_path)
    with pytest.raises(ValueError, match="survey"):
        lines.generate(tmp_path, tmp_path.parent / "result")


def test_review_receipt_matches_archive_if_present():
    site = Path("site/generated/projects/skyline")
    report = site / "civil/index.json"
    if not report.is_file():
        pytest.skip("Needs a local Skyline road study")
    data = json.loads(report.read_bytes())
    assert data["archive_sha256"] == lines.sha(site / "history/b43/index.json")
    assert data["collision_changed"] is False
    assert data["lines"]["gaps"] == 233
    assert all(
        lines.sha(report.parent / m["file"]) == m["sha256"] for m in data["meshes"]
    )

"""Exercise outer-bank evidence checks independently of private stage inputs."""

import json
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def bank(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import verge_undergrowth

    return verge_undergrowth


def test_bounded_interval_and_side(bank):
    bank._interval(0, 120, 500, "left")
    bank._interval(140, 240, 500, "right")
    for start, end, side in [
        (-1, 100, "left"),
        (100, 95, "left"),
        (10, 300, "left"),
        (470, 505, "left"),
        (0, 100, "both"),
        (0, np.nan, "left"),
    ]:
        with pytest.raises(ValueError, match="interval"):
            bank._interval(start, end, 500, side)


def test_survey_overlap_needs_each_class_each_end_and_same_datum(bank, tmp_path):
    origin = np.array([43000, -82000, 950])
    rng = np.random.default_rng(86)
    centers = origin[:2] + [[0, 0], [35, 10], [70, 20]]
    points = np.vstack([rng.normal(size=(180, 3)) + [*p, origin[2]] for p in centers])
    classes = np.tile([1, 2], len(points) // 2)
    ref = tmp_path / "cloud.npz"
    site = tmp_path / "wider.npz"
    for path in [ref, site]:
        np.savez(path, p=points, cls=classes)
        path.with_suffix(".json").write_text(json.dumps({"sheet": {"points": 540}}))
    old, cls = bank._cloud(tmp_path, site, centers, origin)
    np.testing.assert_allclose(old, points - origin)
    np.testing.assert_array_equal(cls, classes)
    moved = points.copy()
    moved[-180::2, 2] += 0.001
    np.savez(site, p=moved, cls=classes)
    with pytest.raises(ValueError, match="does not match"):
        bank._cloud(tmp_path, site, centers, origin)
    np.savez(site, p=points[180:], cls=classes[180:])
    with pytest.raises(ValueError, match="Insufficient"):
        bank._cloud(tmp_path, site, centers, origin)
    site.with_suffix(".json").write_text(json.dumps({"other": {"points": 540}}))
    with pytest.raises(ValueError, match="inventory"):
        bank._cloud(tmp_path, site, centers, origin)


def test_large_canopy_edge_beats_nearest_center(bank):
    xy = np.array([[0, 0], [12, 0]], float)
    trees = np.array([[2, 0, 0, 6, 0.5], [4, 0, 0, 10, 3.2]])
    old = np.array([[13.1, 0, 0, 0.45]])
    np.testing.assert_allclose(
        bank._outside(xy, np.array([0.6, 0.5]), old, trees), [0.2, 0.15]
    )


def test_closed_hollow_channel_and_missing_terrain_are_excluded(bank, monkeypatch):
    ring = np.array(
        [
            [0.65, 0.40, 0, -0.40, -0.65, -0.40, 0, 0.40],
            [0.21, 0.21, 0.21, 0.21, 0.21, 0.21, 0.21, 0.21],
            [0.3, 0.2, 0, -0.2, 0.3, 0.2, 0, -0.2],
            [0.65, 0.40, np.nan, -0.40, -0.65, -0.40, 0, 0.40],
        ]
    )
    monkeypatch.setattr(
        bank.vc.verge_sites, "_surface", lambda *args: (ring.flatten(), None)
    )
    mask = bank._slope((None, None), np.zeros((4, 2)), np.zeros(4), np.ones(4))
    assert mask.tolist() == [True, False, False, False]


def test_replay_scatter_uses_forward_timed_axis_and_signed_edge(bank):
    s = np.linspace(-10, 80, 451)
    path = np.column_stack((s, s, s * 0, s * 0))
    grid = np.stack([path[:, 1:] + [0, -4, 0], path[:, 1:] + [0, 4, 0]], axis=1)
    first = bank._scatter(path, grid, 10, 50, "left", 17)
    other = bank._scatter(path, grid, 10, 50, "right", 17)
    np.testing.assert_array_equal(first[0], other[0] * [1, -1])
    assert (first[0][:, 1] >= 14.5).all()
    assert set(first[3]) == {0, 1, 2}
    assert bank.vc._thresholds(
        np.array([20]),
        np.array([270]),
        np.array([1]),
        np.array([True]),
        np.array([True]),
        {"left": [], "right": []},
        [[271, 300, "driveway"]],
    ).tolist() == [False]


def test_priority_rejects_invisible_placements_and_preserves_budget(bank):
    sites = np.zeros((4, 9))
    sites[:, 0] = [0, 1, 2, 8]
    weights = np.array([[4, 3, 1], [0, 0, 0], [3, 1, 0], [2, 0, 1]])
    costs = np.array([27, 27, 54, 97])
    assert bank._groups(sites, weights, costs, 81) == [0, 2]
    assert bank._groups(sites, weights, costs, 26) == []


def test_extra_and_combined_profiles_do_not_move_original_roots(bank):
    counts = [1, 0, 0]
    stats = {
        "counts": counts,
        "left": counts,
        "right": [0, 0, 0],
        "banks": counts,
        "by_km": [1, 0],
        "evidence": {"low": 1},
        "proposed": 3,
        "mixed": 1,
        "sightline_exclusions": 1,
        "min_road_m": 4,
        "min_cable_m": 2,
        "min_tall_cable_m": None,
        "min_bank_road_m": 4,
        "min_buried_m": None,
    }
    row = [0, 0, 0, 0.3, 0.3, 0, 3, 0, 0]
    lean = {
        "profile": "lean",
        "sites": [row],
        "stats": stats,
        "sources": [],
        "total": 1500,
    }
    mixed = {**lean, "profile": "mixed"}
    extra = [[8, 5, 1, 1.3, 1.45, 2, 42, 900, 0]]
    meta = {
        "first_timed_m": -250,
        "side": "left",
        "proposed": 30,
        "sightline_skips": 2,
        "min_road_m": 15,
        "min_cable_m": 12,
        "min_tall_cable_m": 12,
        "min_bank_road_m": 15,
        "min_buried_m": None,
    }
    result = bank._extend((lean, mixed), extra, meta)
    assert result["extra"]["profile"] == "lean"
    assert result["extra"]["sites"] == extra
    assert result["extra"]["stats"]["by_km"] == [0, 1]
    assert result["mixed"]["stats"]["counts"] == [1, 0, 1]
    assert result["lean"]["sites"] == [row, *extra] and lean["sites"] == [row]
    assert result["lean"]["stats"]["min_tall_cable_m"] == 12
    assert stats["min_tall_cable_m"] is None


@pytest.mark.parametrize(
    "spans,triangles,plants",
    [
        ([(0, 20, "left", "a")] * 2, None, None),
        ([(0, 30, "left", "a"), (25, 40, "right", "b")], None, None),
        ([(10 * i, 10 * i + 7, "left", "a") for i in range(5)], None, None),
        ([(0, 30, "left", "a")], 16001, None),
        ([(0, 30, "left", "a")], None, 401),
        ([(0, 30, "left", "a"), (50, 90, "right", "b")], 53, None),
        ([(0, 30, "left", "a"), (50, 90, "right", "b")], None, 1),
        ([(0, np.inf, "left", "a")], None, None),
        ([(0, 30, "middle", "a")], None, None),
    ],
)
def test_bank_limits_reject_invalid_requests(bank, spans, triangles, plants):
    with pytest.raises(ValueError):
        bank.bank_limits(spans, 400, triangles, plants)


def test_budget_is_shared_across_all_groups_and_directions(bank):
    rows, t, n = bank.bank_limits(
        [(80, 180, "left", "b"), (10, 30, "right", "a")], 200, 101, 5
    )
    assert rows[0][:3] == (10, 30, "right")
    assert sum(bank._shares(rows, t, 27)) <= t
    assert sum(bank._shares(rows, n, 1)) <= n
    points = np.zeros((6, 9))
    weights = np.ones((6, 12))
    cost = np.full(6, 27)
    assert len(bank._groups(points, weights, cost, 200, 2)) == 2
    assert len(bank._groups(points, weights, cost, 55, 5)) == 2


@pytest.fixture
def multi(bank, tmp_path, monkeypatch):
    survey = tmp_path / "survey"
    survey.mkdir()
    files = [survey / "cloud.npz", tmp_path / "a.npz", tmp_path / "b.npz"]
    for p in files:
        p.write_bytes(p.name.encode())
        p.with_suffix(".json").write_text("{}")
    (tmp_path / "index.json").write_text(json.dumps({"length": 400}))
    runs = [{"method": "uphill_bank", "side": k} for k in ("left", "right")]
    stats = {k: [0, 0, 0] for k in ("banks", "counts", "left", "right")}
    stats.update(
        by_km=[0],
        evidence={},
        mixed=0,
        proposed=0,
        sightline_exclusions=0,
        min_road_m=10,
        min_cable_m=10,
        min_tall_cable_m=None,
        min_bank_road_m=10,
        min_buried_m=None,
    )
    for level in ("lean", "mixed"):
        (tmp_path / (level + ".json")).write_text(
            json.dumps(
                {
                    "runs": runs,
                    "stats": stats,
                    "total": 500,
                    "profile": level,
                    "sources": [],
                    "sites": [],
                }
            )
        )
    pins = {k: bank.sha(tmp_path / (k + ".json")) for k in ("lean", "mixed")}

    def fake(
        prepared, folder, preview, pair, *, cloud, start, end, side, limits, routes
    ):
        row = [start, 10, 2, 1.2, 1.2, 2, 17, start + 3, int(side == "right")]
        meta = {
            "start_m": start,
            "end_m": end,
            "side": side,
            "first_timed_m": 0,
            "controls_sha256": bank.sha(files[0]),
            "cloud_sha256": bank.sha(cloud),
            "baseline_sha256": pins,
            "selected": 1,
            "lod0_triangles": 27,
            "proposed": 11,
            "supported": 3,
            "observed": 1,
            "sightline_skips": 0,
            "min_road_m": 14,
            "min_bank_road_m": 14,
            "min_cable_m": 20,
            "min_tall_cable_m": 20,
            "min_buried_m": None,
            "min_ground_returns": 10,
            "min_raised_returns": 12,
            "prior_margin_m": 0.9,
            "max_ground_delta_m": 0.1,
        }
        return {"extra": {"runs": runs, "sites": [row], "undergrowth": meta}}

    monkeypatch.setattr(bank, "generate", fake)
    return (
        (tmp_path, survey, tmp_path, tmp_path),
        [(100, 160, "left", files[1]), (0, 40, "right", files[2])],
        fake,
    )


def test_merged_bank_records_preserve_sides_and_cross_input_order(bank, multi):
    args, spans, _ = multi
    first = bank.generate_many(*args, spans=spans, triangles=54, plants=2)
    assert first == bank.generate_many(*args, spans=spans[::-1], triangles=54, plants=2)
    stats = first["extra"]["stats"]
    assert stats["counts"] == [0, 0, 2] and stats["by_km"] == [2]
    assert stats["left"] == stats["right"] == [0, 0, 1]
    assert first["lean"]["sites"] == first["mixed"]["sites"] == first["extra"]["sites"]
    assert first["extra"]["undergrowth"]["lod0_triangles"] == 54


@pytest.mark.parametrize(
    "fault,match",
    [
        ("hairpin", "footprints"),
        ("budget", "cost"),
        ("side", "outside"),
        ("controls", "Stale"),
        ("baseline", "Stale"),
        ("header", "changed"),
        ("cloud", "Stale"),
        ("pair", "changed"),
    ],
)
def test_cross_span_conflicts_and_changed_sources(
    bank, multi, monkeypatch, fault, match
):
    args, spans, fake = multi

    def tamper(*a, **kw):
        result = fake(*a, **kw)
        if kw["start"] == 100:
            extra = result["extra"]
            meta = extra["undergrowth"]
            if fault == "hairpin":
                extra["sites"][0][0] = 2.65
            if fault == "budget":
                meta["lod0_triangles"] = 25
            if fault == "side":
                extra["sites"][0][-1] = 1
            if fault in ("controls", "baseline", "cloud"):
                meta[fault + "_sha256"] = "changed"
            if fault == "header":
                kw["cloud"].with_suffix(".json").write_text("changed")
            if fault == "pair":
                (args[-1] / "mixed.json").write_text("{}")
        return result

    monkeypatch.setattr(bank, "generate", tamper)
    with pytest.raises(ValueError, match=match):
        bank.generate_many(*args, spans=spans)

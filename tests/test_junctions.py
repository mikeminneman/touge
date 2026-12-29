"""Join surveyed pieces and a toll approach on synthetic sloping ground."""

import json

import numpy as np
import pytest
import shapely as sh

from touge import junctions, link_survey, road, survey


def lane():
    return {
        "start": 50,
        "end": 90,
        "source": "Synthetic lane review",
        "anchors": [[50, 0, 2, 2.5], [70, 0.6, 1.5, 1.6], [90, 0, 2, 2.5]],
    }


def options(reach=20):
    return {"transition_m": reach, "roofs": [], "single_lane": []}


def test_lane_preserves_ordered_asymmetric_clearances_and_signed_offset():
    item = lane()
    path = junctions.anchors(item, np.linspace(50, 90, 81))
    np.testing.assert_allclose(
        path[::40], np.asarray(item["anchors"])[:, 1:], atol=1e-12
    )
    assert path[:, 0].max() == pytest.approx(0.6)
    np.testing.assert_allclose(path[:, 1:].min(axis=0), [1.5, 1.6])


@pytest.mark.parametrize(
    "row,col,bad",
    [
        (0, 0, 51),
        (1, 0, 50),
        (2, 0, 91),
        (1, 1, np.nan),
        (1, 1, -13),
        (1, 2, 1.34),
        (1, 3, -1),
        (1, 3, 7.01),
    ],
)
def test_unsafe_lane_geometry_fails(row, col, bad):
    item = lane()
    item["anchors"][row][col] = bad
    with pytest.raises(ValueError, match="anchor"):
        junctions.anchors(item, [60])


def test_no_lane_without_source():
    with pytest.raises(ValueError, match="source"):
        junctions.anchors(dict(lane(), source="  "), [60])


def ground(start, end):
    x, y = np.mgrid[start : end + 0.01 : 0.25, -2.4:2.41:0.2].reshape(2, -1)
    return np.c_[x, y, 800 + 0.03 * x + 0.02 * y - 0.005 * y * y]


def piece(root, start, end):
    folder = root / str(start)
    folder.mkdir()
    s = np.arange(start, end + 0.1, 0.5)
    xy = np.c_[s, np.zeros_like(s)]
    edges = np.tile([2.0, 2.5], (len(s), 1))
    p = ground(start, end)
    np.savez(
        folder / "road.npz",
        s=s,
        arc=s - start,
        xy=xy,
        edges=edges,
        line=edges - 0.16,
        ground=p,
        distance=p[:, 0] - start,
        missing=np.zeros(len(s), bool),
        flags=(s == 7),
        z=800 + 0.03 * s + 0.01 * (s == 7),
        bank=np.full_like(s, 0.02),
        crown=np.full_like(s, -0.005),
    )
    return folder


@pytest.mark.parametrize(
    "start,end", [(49, 90), (51, 90), (50, 89), (50, 91), (50, 50)]
)
def test_missing_or_overlapping_lane_rejected(tmp_path, start, end):
    pieces = [piece(tmp_path, 0, 50), piece(tmp_path, 90, 140)]
    with pytest.raises(ValueError, match="guide"):
        junctions.windows(pieces, [dict(lane(), start=start, end=end)], 140)


def test_guide_must_be_complete_at_both_ends(tmp_path):
    p = piece(tmp_path, 0, 50)
    with pytest.raises(ValueError, match="Incomplete"):
        junctions.windows([p], [lane()], 91)
    with pytest.raises(ValueError, match="guide"):
        junctions.windows([], [lane()], 90)


@pytest.mark.parametrize("reach", [11, 31])
def test_reject_unsafe_transition_extent(tmp_path, reach):
    line = sh.LineString([(0, 0), (140, 0)])
    pieces = [piece(tmp_path, 0, 50), piece(tmp_path, 90, 140)]
    with pytest.raises(ValueError, match="transition"):
        junctions.build(line, pieces, [lane()], options(reach), None)


@pytest.mark.parametrize("join", [100, 120])
def test_reject_overlapping_join_transitions(tmp_path, join):
    line = sh.LineString([(0, 0), (140, 0)])
    pieces = [
        piece(tmp_path, 0, 50),
        piece(tmp_path, 90, join),
        piece(tmp_path, join, 140),
    ]
    with pytest.raises(ValueError, match="transition"):
        junctions.build(line, pieces, [lane()], options(), None)


@pytest.mark.parametrize("key", ["roofs", "single_lane"])
@pytest.mark.parametrize("intervals", [[[48, 56]], [[60, 72], [71, 83]], [[72, 60]]])
def test_intervals_restricted_to_distinct_reviewed_lane_spans(tmp_path, key, intervals):
    line = sh.LineString([(0, 0), (140, 0)])
    pieces = [piece(tmp_path, 0, 50), piece(tmp_path, 90, 140)]
    opts = options()
    opts[key] = intervals
    with pytest.raises(ValueError, match=key):
        junctions.build(line, pieces, [lane()], opts, None)


def test_reject_unregistered_interior_row(tmp_path):
    line = sh.LineString([(0, 0), (140, 0)])
    pieces = [piece(tmp_path, 0, 50), piece(tmp_path, 90, 140)]
    np.savez(pieces[0] / "road.npz", s=[0, 0.25, 50])
    with pytest.raises(ValueError, match="frame"):
        junctions.build(line, pieces, [lane()], options(), None)


@pytest.mark.parametrize("bad", [np.nan, -1.0])
def test_reject_invalid_source_limits(tmp_path, bad):
    line = sh.LineString([(0, 0), (140, 0)])
    pieces = [piece(tmp_path, 0, 50), piece(tmp_path, 90, 140)]
    path = pieces[0] / "road.npz"
    with np.load(path) as data:
        values = dict(data)
    values["edges"][2, 1] = bad
    np.savez(path, **values)
    with pytest.raises(ValueError, match="lane limits"):
        junctions.build(line, pieces, [lane()], options(), None)


def test_survey_join_and_toll_link_preserve_measured_road_and_warn_under_roof(tmp_path):
    line = sh.LineString([(0, 0), (200, 0)])
    sources = [
        piece(tmp_path, 0, 50),
        piece(tmp_path, 90, 150),
        piece(tmp_path, 150, 200),
    ]
    opts = {"transition_m": 16, "roofs": [[64, 76]], "single_lane": [[56, 84]]}
    raw = tmp_path / "raw.npz"
    p = ground(0, 200)
    roof = (p[:, 0] >= 64) & (p[:, 0] <= 76)
    p[roof, 2] += 6
    np.savez(raw, p=p, cls=np.where(roof, 6, 2))
    model, details = junctions.build(line, sources, [lane()], opts, raw)
    assert [(t["start"], t["end"]) for t in details] == [(50, 90), (150, 150)]
    assert [t["missing"] for t in details] == [25, 0]
    np.testing.assert_array_equal(model["single_lane"], opts["single_lane"])
    s = model["s"]
    np.testing.assert_array_equal(s, np.arange(0, 200.5, 0.5))
    assert np.all(np.diff(model["arc"]) > 0)
    np.testing.assert_array_equal(model["missing"], (s >= 64) & (s <= 76))
    assert np.all(model["flags"][model["linked"]])
    assert model["flags"][s == 7].all()
    assert model["ground"][:, 2].max() < 807
    # The distinctive survey bump at 7 m must survive unmodified.
    with np.load(sources[0] / "road.npz") as before:
        for key in ("z", "bank", "crown", "edges", "xy", "line", "flags"):
            np.testing.assert_array_equal(
                model[key][s <= 34], before[key][before["s"] <= 34]
            )
    center = np.searchsorted(s, 70)
    assert model["xy"][center, 1] > 0.5
    assert 3.1 <= model["width"][center] < 3.3
    assert model["z"][center] == pytest.approx(802.11, abs=0.01)
    grid = road.mesh(model, spacing=0.2, across=0.85)
    metrics, _ = road.check(model, grid)
    assert metrics["min_normal_z"] > 0.99
    assert metrics["max_step_m"] < 0.02
    assert metrics["p95_abs_m"] < 0.01
    overlay = np.asarray(junctions.overlay(line, model))
    np.testing.assert_allclose(overlay[s == 7, 2:], [[7, -2, 7, 2.5]], atol=1e-4)


def canopy_fit(roofs, holes):
    x = np.arange(0, 80.5, 0.5)
    # Stationing belongs to the complete guide. The local fitted arc starts at zero.
    trace = {
        "xy": np.c_[x, np.zeros_like(x)],
        "s": 1000 + x,
        "width": np.full_like(x, 4.5),
        "poor": np.zeros(len(x), bool),
    }
    p = ground(0, 80)
    for start, end in holes:
        p = p[(p[:, 0] < start) | (p[:, 0] > end)]
    return road.fit(trace, p, roofs=roofs)


def test_only_supported_roof_gap_is_interpolated_and_flagged():
    fit = canopy_fit([(1020, 1032)], [(20, 32)])
    mask = (fit["s"] >= 1020) & (fit["s"] <= 1032)
    np.testing.assert_array_equal(fit["missing"], mask)
    np.testing.assert_array_equal(fit["flags"], mask)
    np.testing.assert_allclose(fit["z"], 800 + 0.03 * fit["arc"], atol=1e-8)
    np.testing.assert_allclose(fit["bank"], 0.02, atol=1e-8)
    np.testing.assert_allclose(fit["crown"], -0.005, atol=1e-8)


@pytest.mark.parametrize("roofs", [[], [(1050, 1062)]])
def test_unreviewed_gap_fails_even_with_approved_roof_elsewhere(roofs):
    with pytest.raises(ValueError, match="Unsupported road span"):
        canopy_fit(roofs, [(20, 32)])


@pytest.mark.parametrize("hole", [(16, 32), (20, 36)])
def test_canopy_needs_measured_support_on_both_sides(hole):
    with pytest.raises(ValueError, match="edge of a reviewed roof"):
        canopy_fit([(1020, 1032)], [hole])


@pytest.mark.parametrize(
    "roof", [(1001, 1009), (1072, 1077), (1020, 1039), (1020, 1020)]
)
def test_reject_unsupported_or_overlong_canopy(roof):
    with pytest.raises(ValueError, match="Roof interpolation"):
        canopy_fit([roof], [])


def test_crop_includes_shared_survey_join_and_only_decimates_preview(
    tmp_path, monkeypatch
):
    line = sh.LineString([(0, 0), (400, 0)])
    sources = [tmp_path / "north", tmp_path / "south"]
    tile = tmp_path / "ground.zip"
    tile.write_bytes(b"synthetic")

    def cloud(folder, x):
        p = np.c_[np.full(32, x), np.arange(32), np.ones(32)]
        np.savez(folder / "cloud.npz", p=p, cls=np.full(32, 2), rgb=np.zeros_like(p))
        survey.write_json(folder / "cloud.json", {folder.name: 32})

    for folder, start in zip(sources, [20, 200]):
        survey.write_json(
            folder / "generation.json", {"section": {"start": start, "length": 180}}
        )
        cloud(folder, start)
    crops = []

    def crop(batches, xy, radius, folder):
        crops.append(xy[:, 0])
        cloud(folder, 0)

    monkeypatch.setattr(survey, "route", lambda _: line)
    monkeypatch.setattr(survey, "tiles", lambda _: ["synthetic"])
    monkeypatch.setattr(survey, "fetch", lambda code, kind: tile)
    monkeypatch.setattr(link_survey.project, "batches", lambda paths: paths)
    monkeypatch.setattr(survey, "crop_batches", crop)
    folder = tmp_path / "linked"
    args = (
        tmp_path / "guide.geojson",
        {"review": [{"start": 0, "end": 20}, {"start": 380}]},
        sources,
        folder,
    )
    raw = link_survey.inputs(*args)
    assert link_survey.inputs(*args) == raw
    assert len(crops) == 1
    assert {0, 200, 400}.issubset(crops[0])
    with np.load(raw) as fit, np.load(folder / "cloud.npz") as preview:
        assert len(fit["p"]) == 32
        np.testing.assert_array_equal(preview["p"][:, 0], [20, 20, 200, 200, 0, 0])
    stats = json.loads((folder / "cloud.json").read_bytes())
    assert set(stats) == {"north", "south", "junctions"}
    tile.write_bytes(b"updated survey")
    link_survey.inputs(*args)
    assert len(crops) == 2

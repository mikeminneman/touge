"""Survey feature detection in a signed, sloping road frame."""

import json
import sqlite3
from contextlib import closing

import numpy as np
import pytest

from touge import road, roadside, scenery, survey, width


def section(*, mirrored=False, slope=2.5, rail=4.05, omit=False):
    sign = -1 if mirrored else 1
    x = np.arange(0.0, 34.1, 0.5)
    r = {
        "arc": x,
        "xy": np.column_stack((43000 + x, -84600 + 0 * x)),
        "z": 850 - 0.065 * x,
        "bank": 0.035 * sign + 0 * x,
        "crown": -0.001 + 0 * x,
        "line": np.full((len(x), 2), 3.1),
        "edges": np.full((len(x), 2), 3.55),
        "flags": x < 10,
    }
    # Surface outside the edge rises to an actual near-planar cut. A beam on
    # the opposite side has an intentional 7 m interruption.
    s, d = np.meshgrid(np.arange(0.04, 34, 0.10), np.arange(-6.98, 7.99, 0.05))
    s, d = s.ravel(), d.ravel()
    b = np.arange(0.05, 34, 0.10)
    b = b[(b < 13) | (b > 20)]
    if omit:
        b = b[:0]
    rise = slope * np.clip(d - 4.32, 0, 1.2)
    h = 850 - 0.065 * s + 0.035 * d - 0.001 * d**2 + rise
    top = 850 - 0.065 * b - 0.035 * rail - 0.001 * rail**2 + 0.68
    ground = np.column_stack((43000 + s, -84600 + sign * d, h))
    beam = np.column_stack(
        (43000 + b, -84600 - sign * rail + 0.015 * np.sin(b * 3), top)
    )
    points = np.vstack((ground, beam))
    classes = np.r_[np.full(len(ground), 2), np.full(len(beam), 1)]
    return r, points, classes, np.full(len(points), 460)


@pytest.mark.parametrize("mirrored", [False, True])
def test_banked_road_has_real_world_facing_lines(mirrored):
    r, p, classes, intensity = section(mirrored=mirrored)
    original = {k: v.copy() for k, v in r.items()}
    detections = roadside.detect(r, p, classes, intensity)
    assert len(detections) == 3
    assert len({f["id"] for f in detections}) == 3
    assert all(np.array_equal(r[k], v) for k, v in original.items())
    for f in detections:
        a = f["properties"]
        assert a["preview"] and not a["conflicts"]
        assert a["frame"] == width.frame_id(r)
        assert a["source"] and a["attribution"] and 0 < a["confidence"] < 1
        assert a["flagged_width_rows"] is not None
        xyz = np.array(f["geometry"]["coordinates"])
        x, y = survey.FWD.transform(*xyz[:, :2].T)
        assert np.allclose(x - 43000, a["stations_m"], atol=0.002)
        assert len(a["heights_m"]) == len(x)
        sign = -1 if mirrored else 1
        assert a["heading_deg"] == pytest.approx(90, abs=3)
        if a["category"] == "guardrail":
            assert a["side"] == ("left" if mirrored else "right")
            assert a["end_m"] < 15 or a["start_m"] > 18
            assert np.allclose(y + 84600, -sign * 4.05, atol=0.04)
            assert a["height_m"] == pytest.approx(0.68, abs=0.04)
            lateral = -4.05
        else:
            assert a["category"] == "retaining_wall"
            assert a["side"] == ("right" if mirrored else "left")
            assert np.allclose(y + 84600, sign * 4.32, atol=0.10)
            assert a["batter"] == pytest.approx(0.40, abs=0.05)
            assert a["height_m"] == pytest.approx(3, abs=0.4)
            lateral = 4.32
        expected = 850 - 0.065 * (x - 43000) + 0.035 * lateral - 0.001 * lateral**2
        assert np.allclose(xyz[:, 2], expected, atol=0.08)


def test_no_wall_on_flat_ground_or_gentle_bank():
    for slope in (0.0, 0.75):
        assert not roadside.detect(*section(slope=slope, omit=True))


def test_uncertainty_reasons_remain_visible():
    detections = roadside.detect(*section(slope=1.3, rail=3.71))
    assert len(detections) == 3
    for f in detections:
        props = f["properties"]
        reason = (
            "possible_graded_bank"
            if props["category"] == "retaining_wall"
            else "pavement_clearance"
        )
        assert reason in props["conflicts"]
        assert props["preview"] is False


def test_same_holdouts_never_change_the_detected_roadside():
    r, p, classes, intensity = section()
    before = roadside.detect(r, p, classes, intensity)
    p[road.holdout(p), 2] += 20
    assert roadside.detect(r, p, classes, intensity) == before


def test_interruption_minimum_size_and_single_scan():
    x = np.arange(0.0, 18.0, 0.5)
    sparse = np.full_like(x, np.nan)
    sparse[4:10] = 4
    sparse[23] = 4
    assert not list(roadside._runs(x, sparse))
    step = np.where(x < 10, 4.0, 5.25)
    spans = list(roadside._runs(x, step))
    assert [(x[i[0]], x[i[-1]]) for i in spans] == [(0, 9.5), (10, 17.5)]


def test_bad_frames_are_rejected():
    r, p, classes, intensity = section()
    with pytest.raises(ValueError, match="increasing"):
        roadside.detect(dict(r, arc=r["arc"][::-1]), p, classes, intensity)
    with pytest.raises(ValueError, match="positive"):
        roadside.detect(dict(r, edges=r["edges"] * -1), p, classes, intensity)
    with pytest.raises(ValueError, match="each|Each"):
        roadside.detect(r, p, classes[1:], intensity)


def test_generation_preserves_raw_observations_and_manual_decisions(tmp_path):
    r, p, classes, intensity = section()
    np.savez(tmp_path / "road.npz", **r)
    np.savez(tmp_path / "cloud.npz", p=p, cls=classes, intensity=intensity)
    initial = roadside.generate(tmp_path)
    source = tmp_path / "roadside.geojson"
    snapshot = source.read_bytes()
    item = initial["features"][0]
    key = item["id"]
    patch = {
        key: {"asset": "roadside/custom", "note": "reviewed in field", "height_m": 0.84}
    }
    edits = tmp_path / "route.overrides.json"
    survey.write_json(edits, patch)

    def resolve():
        return scenery.resolve(
            json.loads(source.read_bytes())["features"][0],
            json.loads(edits.read_bytes())[key],
        )

    first = resolve()
    assert first["properties"]["asset"] == "roadside/custom"
    assert first["properties"]["height_m"] == 0.84
    assert first["properties"]["override"]
    roadside.generate(tmp_path)
    assert source.read_bytes() == snapshot
    assert first == resolve()
    assert json.loads(edits.read_bytes()) == patch


def test_inventory_keeps_observed_and_adjusted_geometry_separate(tmp_path):
    observed = roadside.detect(*section())
    rail = observed[0]
    assert rail["properties"]["category"] == "guardrail"
    survey.write_json(
        tmp_path / "roadside.geojson",
        {"type": "FeatureCollection", "features": observed},
    )
    edits = tmp_path / "trial.overrides.json"
    key = rail["id"]
    replacement = {
        "type": "LineString",
        "coordinates": rail["geometry"]["coordinates"][:3],
    }
    survey.write_json(
        edits, {key: {"height_m": 0.86, "geometry": replacement, "preview": False}}
    )
    collection = scenery.generate(tmp_path, edits)
    p = next(f for f in collection["features"] if f["id"] == key)
    assert p["geometry"] == replacement
    assert p["properties"]["height_m"] == 0.86
    assert p["properties"]["preview"] is False
    assert "heights_m" not in p["properties"]
    assert "stations_m" not in p["properties"]
    with closing(sqlite3.connect(tmp_path / "scenery.sqlite")) as db:
        raw, height = db.execute(
            "SELECT geometry_wgs84,height_m FROM detections WHERE id=?", (key,)
        ).fetchone()
        assert len(json.loads(raw)["coordinates"]) > 3
        assert height == rail["properties"]["height_m"]
    broken = {
        "type": "LineString",
        "coordinates": [point[:2] for point in replacement["coordinates"]],
    }
    survey.write_json(edits, {key: {"geometry": broken}})
    with pytest.raises(ValueError, match="3D"):
        scenery.generate(tmp_path, edits)
    survey.write_json(edits, {key: {"skip": True}})
    assert key not in {f["id"] for f in scenery.generate(tmp_path, edits)["features"]}
    survey.write_json(edits, {"lp/roadside/stale": {}})
    assert scenery.generate(tmp_path, edits)["unmatched_overrides"] == [
        "lp/roadside/stale"
    ]


def sparse_section(stations, *, mirrored=False, omit=False, tall=False):
    """A few isolated cable-height returns amid otherwise well sampled ground."""
    r, p, cls, power = section(mirrored=mirrored, omit=omit)
    s = np.asarray(stations, dtype=float)
    sign = -1 if mirrored else 1
    z = 850 - 0.065 * s - 0.035 * 4.05 - 0.001 * 4.05**2
    q = np.column_stack((43000 + s, np.full_like(s, -84600 - sign * 4.05), z + 0.68))
    if tall:
        q = np.vstack((q, q + [0, 0, 0.6], q + [0, 0, 1.3]))
    return (
        r,
        np.vstack((p, q)),
        np.r_[cls, np.ones(len(q))],
        np.r_[power, np.full(len(q), 240)],
    )


def rails(*args):
    return sorted(
        (
            f
            for f in roadside.detect(*args)
            if f["properties"]["category"] == "guardrail"
        ),
        key=lambda f: f["properties"]["start_m"],
    )


@pytest.mark.parametrize("mirrored", [False, True])
def test_sparse_link_preserves_anchor_ids_and_seams(mirrored):
    original = rails(*section(mirrored=mirrored))
    samples = sparse_section([15.5, 17.5], mirrored=mirrored)
    front, link, back = rails(*samples)
    p = link["properties"]
    assert p["inferred"] and p["method"] == "raised_return_continuation"
    assert "/inferred/" in link["id"]
    assert p["anchor_ids"] == [f["id"] for f in original] == [front["id"], back["id"]]
    assert p["echo_stations_m"] == [15.5, 17.5]
    assert p["echo_rows"] == 2
    assert p["max_spacing_m"] >= 2.0
    assert p["unsupported_rows"] == len(p["stations_m"]) - 2
    assert p["support_fraction"] == pytest.approx(2 / len(p["stations_m"]), abs=0.001)
    assert np.allclose(np.diff(p["stations_m"]), 0.5)
    assert np.allclose(p["outward"], [0.0, 1.0 if mirrored else -1.0])
    assert np.allclose(p["margin_m"], 0.5, atol=0.02)
    for anchor, i, j in [(front, -1, 0), (back, 0, -1)]:
        assert p["confidence"] < anchor["properties"]["confidence"]
        assert (
            anchor["geometry"]["coordinates"][i] == link["geometry"]["coordinates"][j]
        )
        for key in ["margin_m", "stations_m", "heights_m", "outward"]:
            assert anchor["properties"][key][i] == p[key][j]
    samples[1][road.holdout(samples[1]), 2] += 100
    assert rails(*samples) == [front, link, back]


def test_inferred_span_flags_width_conflict_between_echoes_without_moving_it():
    r, p, cls, power = sparse_section([15.5, 17.5])
    r["edges"][r["arc"] == 16.5, 0] = 4.4
    _, link, _ = rails(r, p, cls, power)
    props = link["properties"]
    i = props["stations_m"].index(16.5)
    assert props["partial_preview"] and not props["preview"]
    assert props["conflicts"] == ["pavement_clearance"]
    assert props["minimum_margin_m"] == props["margin_m"][i] == -0.35
    _, y = survey.FWD.transform(*link["geometry"]["coordinates"][i][:2])
    assert y == pytest.approx(-84604.05, abs=0.001)
    assert r["edges"][r["arc"] == 16.5, 0].item() == 4.4


def test_sparse_opening_survives_between_two_unguarded_traces():
    observations = np.r_[np.arange(1, 13, 1.5), np.arange(21, 34, 1.5)]
    before, after = rails(*sparse_section(observations, omit=True))
    assert before["properties"]["end_m"] < 13
    assert after["properties"]["start_m"] >= 21
    for f in (before, after):
        p = f["properties"]
        assert p["anchor_ids"] == [] and p["echo_rows"] >= 6
        assert p["max_spacing_m"] <= 5.1


def test_single_strikes_tall_vegetation_and_missing_ground_are_not_links():
    assert len(rails(*sparse_section([15.5]))) == 2
    assert len(rails(*sparse_section([15.5, 15.5]))) == 2
    assert not rails(*sparse_section(np.arange(1, 34, 2), omit=True, tall=True))
    r, p, cls, power = sparse_section(np.arange(1, 34, 2), omit=True)
    keep = cls != 2
    assert not rails(r, p[keep], cls[keep], power[keep])


def test_anchor_suppression_and_link_edit_replay_independently(tmp_path):
    r, p, cls, intensity = sparse_section([15.5, 17.5])
    np.savez(tmp_path / "road.npz", **r)
    np.savez(tmp_path / "cloud.npz", p=p, cls=cls, intensity=intensity)
    original = roadside.generate(tmp_path)
    front, link, back = rails(r, p, cls, intensity)
    edits = tmp_path / "test.overrides.json"
    survey.write_json(
        edits,
        {front["id"]: {"skip": True}, link["id"]: {"preview": False}},
    )
    assert roadside.generate(tmp_path) == original
    selected = scenery.generate(tmp_path, edits)
    assert selected["unmatched_overrides"] == []
    found = {f["id"]: f["properties"] for f in selected["features"]}
    assert front["id"] not in found and back["id"] in found
    assert found[link["id"]]["override"] and not found[link["id"]]["preview"]
    assert found[link["id"]]["start_m"] == front["properties"]["end_m"]

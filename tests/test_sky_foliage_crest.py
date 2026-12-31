"""No data import or rendering required. All geometry tests use synthetic samples."""

import json

import numpy as np
import pytest

from integrations import sky_foliage_aspect as a
from integrations import sky_foliage_capture as capture
from integrations import sky_foliage_crest as c
from integrations import sky_foliage_packet as packet


def test_aim_stable_and_rejects_unregistered_projection():
    q = a.ASPECT
    origin = np.array(q["origin"])
    moving = np.linspace(450, 750, 601)
    axis = np.array(q["direction"])
    p = origin + moving[:, None] * axis / np.linalg.norm(axis)
    assert a.aim(origin, p) == a.aim(origin, p[::-1])
    basis = np.array([q["across"], q["rise"], axis])
    np.testing.assert_allclose(basis @ basis.T, np.eye(3), atol=0.00002)
    np.testing.assert_allclose(a.coordinates(p), 0, atol=0.01)
    for wrong in (
        p + 10000,
        p[:100],
        np.full_like(p, np.nan),
        np.vstack([p, origin - axis * 300]),
    ):
        with pytest.raises(ValueError):
            a.aim(origin, wrong)


def test_fine_shading_cannot_touch_summit_or_terrain_boundary():
    x = np.array([-900.0, -570.0, -280.0, -190.0, 10.0, 12.0, -210.0, -210.0])
    pts = np.c_[x, np.full_like(x, -2070.0), np.zeros_like(x)]
    rgb = np.full_like(pts, 0.3)
    normals = np.tile([0, 0, 1.0], (len(x), 1))
    dist = np.full_like(x, 600.0)
    dist[-2:] = [116.0, 1430.0]
    result = a.shade(rgb, pts, normals, dist, a.grade.SUN)
    assert np.flatnonzero(np.any(rgb != result, axis=1)).tolist() == [2, 3]
    np.testing.assert_allclose(
        result,
        a.shade(rgb[::-1], pts[::-1], normals[::-1], dist[::-1], a.grade.SUN)[::-1],
    )
    assert np.all(np.isfinite(a.coordinates(pts)))
    # Shifting the order and changing the camera depth inside the plateau
    # never changes the ENU projection.
    np.testing.assert_array_equal(a.coordinates(pts), a.coordinates(pts[::-1])[::-1])


def test_directional_metric_distinguishes_striations():
    rng = np.random.default_rng(3)
    points = rng.standard_normal((80, 80))
    stripes = points + np.sin(np.arange(80) * 2.0)[None, :] * 10
    assert a.texture(points)["ratio"] < 2 < a.texture(stripes)["ratio"]
    with pytest.raises(ValueError, match="Rank"):
        a.texture(np.ones((20, 20)))


def test_sheet_indices_no_neighbour_borrowing():
    origin = c.art_hills.origin("08MF8006")
    np.testing.assert_array_equal(origin, [42400, -84300])
    assert c.crest_sheets(origin[None, :]) == ["08MF8006"]
    assert c.crest_sheets(origin + np.array([[399.9, 0], [400.0, 0]])) == [
        "08MF8006",
        "08MF8007",
    ]
    assert c.crest_sheets(origin + np.array([[0.0, 300.0]])) == ["08MF7096"]
    with pytest.raises(ValueError, match="coordinates"):
        c.crest_sheets(np.array([[0, np.nan]]))
    sites = c.lattice(origin)
    ids = [0, 299, 300, 119999]
    np.testing.assert_array_equal(c.occupied_cells(sites[ids], origin), ids)
    for off in ([-0.01, 0.0], [0.0, -0.01], [400.0, 0.0], [0.0, 300.0]):
        with pytest.raises(ValueError, match="Outside"):
            c.occupied_cells(np.array([origin + off - c.g.ORIGIN[:2]]), origin)


def test_need_repeated_elevated_returns_and_matching_ground():
    n = 8
    ground = np.zeros(n)
    top = np.tile([8.0, 8.2, 8.4], (n, 1))
    z = np.array([0.69, 0.70, -0.70, 0, 0, 0, 0, 0])
    slope = np.zeros(n)
    slope[3] = 0.81
    top[4, 0] = 3.99
    top[5, 2] = 45.0
    top[6, 0] = 4.2
    valid = np.arange(n) != 7
    good, fit = c.choose_sites(ground, top, z, slope, valid)
    assert np.flatnonzero(good).tolist() == [0, 1, 2, 3, 6]
    assert np.flatnonzero(fit).tolist() == [0]


def register():
    origin = c.art_hills.origin(c.CODE)
    x, y = c.lattice(origin)[0]
    p = np.array([[x - 1, y - 1, 13], [x + 1, y - 1, 13], [x, y + 2, 13]])
    vista = (p, np.array([[0, 1, 2]]))
    data = {
        "origin": origin,
        "ground": np.array([13.0]) + c.g.ORIGIN[2],
        "valid": np.ones(1, bool),
        "upper": np.array([[20.0, 21.0, 22.0]]) + c.g.ORIGIN[2],
    }
    row = [
        "crest-1",
        "acrmg_decor_silverbirch11",
        x.item(),
        float(c.g.ORIGIN[2] + 12.89),
        -y.item(),
        0,
        0,
        0,
        1,
        0.72,
        0.72,
        0.72,
        2.14,
        6.75,
        "tree",
        "fuji-crest",
    ]
    return row, vista, data


def test_packet_after_rounding_and_contact():
    row, vista, data = register()
    assert packet.contact([row], vista, data)["packet_bytes"] == 36
    with pytest.raises(ValueError, match="repeated"):
        packet.contact([row, row], vista, data)
    for key, change in [(2, 0.01), (3, 0.003), (13, 0.5), (4, -0.01)]:
        bad = row.copy()
        bad[key] += change
        with pytest.raises(ValueError, match="Shifted|Contact"):
            packet.contact([bad], vista, data)
    with pytest.raises(ValueError, match="Unsupported"):
        packet.contact([row], vista, {**data, "valid": np.zeros(1, bool)})


def test_packet_en_and_immutable_output(tmp_path):
    row, _, _ = register()
    parts, blobs = packet.pack([row])
    point = packet.growth_view.INSTANCE.unpack(blobs[0])
    np.testing.assert_allclose(point[:3], [row[2], -row[4], 12.89], atol=1.0e-4)
    assert parts[0][1]["reach"] >= 1000
    assert json.loads(packet.encoded([row])) == row
    target = tmp_path / "crest.jsonl"
    target.write_bytes(b"saved")
    with pytest.raises(ValueError, match="exists"):
        packet.emit(tmp_path)
    assert target.read_bytes() == b"saved"


def test_crest_has_only_two_incremental_draws():
    orig = {"i": 6, "j": 0, "plants": [5, 200], "t": 23456, "add": 3, "calls": 20}
    rounded = {**orig, "j": 1}
    both = {**orig, "j": 2, "crest": 54, "t": 25076, "plants": [5, 254], "calls": 22}
    capture.crest_cost([orig, rounded, both])
    # The viewer omits the other optional addition counter in the last two poses.
    no_add = [{k: v for k, v in r.items() if k != "add"} for r in [orig, rounded, both]]
    capture.crest_cost(no_add)
    with pytest.raises(ValueError, match="cost"):
        capture.crest_cost([*no_add[:2], both])
    with pytest.raises(ValueError, match="control"):
        capture.crest_cost([orig, rounded])
    with pytest.raises(ValueError, match="Material"):
        capture.crest_cost([orig, {**rounded, "plants": [5, 201]}, both])
    for change in (
        {"crest": 52},
        {"t": 25079},
        {"calls": 23},
        {"add": 4},
        {"plants": [5, 250]},
    ):
        with pytest.raises(ValueError, match="cost"):
            capture.crest_cost([orig, rounded, {**both, **change}])

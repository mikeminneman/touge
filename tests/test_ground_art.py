import numpy as np
import pytest

from scripts import ground_survey as survey
from touge import ground_art as ga


def fitted():
    x = np.arange(11, dtype=float)
    return {
        "s": x + 4123,
        "arc": x,
        "xy": np.column_stack((x, 0 * x)),
        "z": x * 0 + 11,
        "edges": np.tile([2.2, 3.7], (len(x), 1)),
        "flags": x == 2,
        "missing": x == 3,
        "bank": x * 0,
        "crown": x * 0,
    }


def scan():
    xy = np.array([(x + 0.5, y + 0.5) for x in range(25, 38) for y in range(-38, -25)])
    p = np.column_stack((xy, 78 + xy[:, 0] * 0.3 + xy[:, 1] * 0.2))
    labels = np.full(len(p), 2)
    return p, labels


def test_block_seam_both_axes_and_crop():
    p, labels = scan()
    grid = ga.Grid.along(p[:, :2])
    ix = grid.index(p)
    assert len(set(ix)) == len(p)
    np.testing.assert_array_equal(grid.centres(ix), p[:, :2])
    assert (
        grid.index(np.array([[32.0, -32.0]]))[0]
        == grid.index(np.array([[32.1, -31.9]]))[0]
    )
    assert (
        grid.index(np.array([[32.0, -32.0]]))[0]
        != grid.index(np.array([[31.999, -32.001]]))[0]
    )
    field = ga.empty_field(grid.size)
    ga.observe(grid, field, p, labels, 1)
    mask = ga.sample(
        grid, field, np.array([[31.9, -32.1], [32, -32], [33, -34], [9000, 9000]])
    )
    assert mask["ok"].tolist() == [True, True, True, False]
    assert mask["u"][:3] == pytest.approx([0.3] * 3)
    assert mask["v"][:3] == pytest.approx([0.2] * 3)
    assert mask["owner"][-1] == 0


def test_repeated_tile_crop_cannot_multiply_cover():
    p, labels = scan()
    k = 84
    extra = p[k] + np.array([[0.25, 0, 0.4], [0, 0.1, 1.9], [0.3, 0.2, 8.4]])
    points = np.concatenate([p, extra])
    cls = np.append(labels, [1, 1, 1])
    grid = ga.Grid.along(p[:, :2])

    def replay(owners):
        field = ga.empty_field(grid.size)
        for i in owners:
            ga.observe(grid, field, points, cls, i)
        ga.observe(grid, field, p, labels, 3)
        return ga.sample(grid, field, p[[k]])

    a = replay([2, 1])
    assert np.array_equal(a, replay([1, 2]))
    assert [a[f][0] for f in ("owner", "hits", "ground", "low", "middle", "upper")] == [
        1,
        4,
        1,
        1,
        1,
        1,
    ]


def test_no_ground_or_collinear_means_unknown():
    p, _ = scan()
    grid = ga.Grid.along(p[:, :2])
    field = ga.empty_field(grid.size)
    ga.observe(grid, field, p, np.ones(len(p)), 1)
    assert not field["ok"].any()
    ga.observe(grid, field, p, np.where(p[:, 0] == 31.5, 2, 1), 2)
    assert not field["ok"].any()
    with pytest.raises(ValueError, match="frame"):
        ga.observe(grid, field, p + 10000, np.ones(len(p)), 3)
    with pytest.raises(ValueError, match="finite"):
        ga.observe(grid, field, p * np.nan, np.ones(len(p)), 4)


def test_right_left_asymmetry_and_guide_registration():
    r = fitted()
    axis, xy, _ = ga.stations(r, offsets=(1,))
    assert axis[[0, -1]].tolist() == [4123, 4133]
    assert xy[2, :, 0, 1] == pytest.approx([-3.2, 4.7])
    _, s, left, off = ga.project(r, xy[3, :, 0])
    assert s == pytest.approx([4126] * 2)
    assert left == pytest.approx([-3.2, 4.7])
    assert off == pytest.approx([1, 1])
    grid = ga.Grid.along(r["xy"])
    rows = ga.inspect(r, grid, ga.empty_field(grid.size), span=4)
    assert [i["fitted"] for i in rows] == [4, 4, 3]
    assert sum(i["left"]["unknown"] for i in rows) == 11 * 8
    assert rows[0]["interpolated"] == rows[0]["flagged"] == 1
    assert rows[-1]["to"] == 4133
    with pytest.raises(ValueError, match="guide intervals"):
        list(ga.windows(axis[1:], axis))


def test_hairpin_is_held_and_not_used_twice():
    r = fitted()
    x = np.arange(10.0)
    r["xy"] = np.column_stack((np.r_[x, 10, x[::-1]], np.r_[0 * x, 4, 0 * x + 8]))
    r["s"] = np.arange(len(r["xy"])) + 800
    r["edges"] = np.full((len(r["xy"]), 2), 2.2)
    grid = ga.Grid.along(r["xy"])
    _, _, _, _, ok, uncertain = ga.transect(r, grid, ga.empty_field(grid.size))
    assert uncertain[2, 1, 3] and not ok[2, 1, 3]
    assert not uncertain[2, 0].any()


@pytest.mark.parametrize("mutation", ["Z", "width", "bank", "axis", "origin", "side"])
def test_changed_road_rejected(mutation):
    r = fitted()
    a = r["arc"]
    mesh = {
        "station": a.copy(),
        "origin": np.array([0.0, 0.0, 10.0]),
        "vertices": np.array([[x, y, 1.0] for x in a for y in (-2.2, 0, 3.7)]),
    }
    assert survey.check_edges(r, mesh) < 1e-9
    if mutation == "Z":
        r["z"][4] += 0.01
    if mutation == "width":
        r["edges"][4, 0] += 0.01
    if mutation == "bank":
        r["bank"][4] += 0.01
    if mutation == "origin":
        mesh["origin"][1] += 0.01
    if mutation == "axis":
        mesh["station"][1] = 5
    if mutation == "side":
        r["edges"] = r["edges"][:, ::-1]
    with pytest.raises(ValueError):
        survey.check_edges(r, mesh)

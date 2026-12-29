import json
from collections import defaultdict

import numpy as np
import pytest
import trimesh

from integrations import toll_architecture, toll_lettering, toll_models
from integrations.route_signs import rect
from integrations.toll_geometry import Station


def _station(name="hakone"):
    gate = json.loads(toll_models.REGISTER.read_bytes())["gates"][name]
    # A distinct UV patch per material keeps this test independent of host fonts.
    tiles = defaultdict(lambda: rect(len(tiles) * 12, 2, 10, 10))
    g = Station(gate, tiles)
    toll_architecture.layout(g, name)
    return g


def test_each_word_is_one_unsheared_baseline_on_the_outer_run():
    g = _station()
    original = g.parts["roof"].copy()
    receipt = toll_lettering.apply(g)
    assert json.loads(json.dumps(receipt, allow_nan=False)) == receipt
    assert [r["word"] for r in receipt["runs"]] == ["HAKONE", "SKYLINE"] * 2
    assert [r["side"] for r in receipt["runs"]] == [-1, -1, 1, 1]
    for run in receipt["runs"]:
        side = run["side"]
        right, up, normal = axes = np.array([run["right"], run["up"], run["normal"]])
        np.testing.assert_allclose(axes @ axes.T, np.eye(3), atol=1e-12)
        np.testing.assert_allclose(np.cross(right, up), normal, atol=1e-12)
        assert side * normal[0] > 0.99 and up[2] > 0.95
        assert side * right[1] > 0.95
        assert run["margin_m"] > 0.24
        letters = run["letters"]
        assert "".join(row["letter"] for row in letters) == run["word"]
        bases = np.array([row["base_m"] for row in letters])
        widths = np.array([row["width_m"] for row in letters])
        np.testing.assert_allclose(
            np.diff(bases, axis=0),
            np.outer(widths[:-1] + receipt["gap_m"], right),
            atol=1e-12,
        )
        # A vertical projection is deliberately different on the two slopes.
        assert (right[2] > 0) == (run["word"] == "HAKONE")
        assert np.all(np.abs(bases[:, 1]) > g.roof["knee_m"])
    changed = 0
    for index, (points, uv) in enumerate(original):
        new_points, new_uv = g.parts["roof"][index]
        np.testing.assert_array_equal(new_points, points)
        if not np.array_equal(new_uv, uv):
            np.testing.assert_array_equal(new_uv, g.tiles["terra"])
            changed += 1
    assert changed == 8


def test_embedded_letters_are_closed_and_stay_on_their_original_boards():
    g = _station()
    n = len(g.parts["roof"])
    receipt = toll_lettering.apply(g)
    assert receipt["triangles_added"] < 5000
    p = np.vstack([x for x, _ in g.parts["roof"][n:]])
    side = np.sign(p[:, 0])
    edge = np.array([g.point(sign, y) for sign, y in zip(side, p[:, 1], strict=True)])
    # A real stand-off in front of the fascia and a slight embed at the back.
    offset = (p[:, 0] - edge[:, 0]) * side - 0.052
    assert -0.0031 < offset.min() < -0.003
    assert 0.035 < offset.max() < 0.0351
    assert np.all((p[:, 2] - edge[:, 2] > -0.49) & (p[:, 2] - edge[:, 2] < 0))
    assert np.all((abs(p[:, 1]) < 7.94) & (abs(p[:, 1]) > g.roof["knee_m"]))
    # Weld duplicate seam positions only for this topology check. Different
    # normals at the returns must survive regular mesh export.
    _, v, f = next(iter(g.meshes(g.base)))
    f = f[-receipt["triangles_added"] :]
    geom = trimesh.Trimesh(v[:, :3], f, process=True)
    assert geom.is_watertight and geom.is_winding_consistent
    solids = geom.split(only_watertight=False)
    assert len(solids) == 26 and all(s.volume > 0 for s in solids)
    assert sorted(s.euler_number for s in solids) == [0] * 4 + [2] * 22
    assert np.isfinite(v[f]).all()
    assert (v[f, 6:] >= 0).all() and (v[f, 6:] <= 1).all()


@pytest.mark.parametrize("failure", ["moved", "mirror", "duplicate", "minami", "twice"])
def test_rejects_unregistered_or_repeated_fascia_without_partial_changes(failure):
    g = _station("minami" if failure == "minami" else "hakone")
    roof = g.parts["roof"]
    if failure == "twice":
        toll_lettering.apply(g)
    elif failure != "minami":
        points, uv = next(
            (p, t) for p, t in roof if np.array_equal(t, g.tiles["YLINE"])
        )
        if failure == "moved":
            points[0, 2] += 0.002
        elif failure == "mirror":
            points[:] = points[[1, 0, 3, 2]]
        else:
            roof.append((points, uv))
    before = [(p.tobytes(), t.tobytes()) for p, t in roof]
    with pytest.raises(ValueError, match="Hakone"):
        toll_lettering.apply(g)
    assert before == [(p.tobytes(), t.tobytes()) for p, t in roof]

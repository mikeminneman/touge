import hashlib
import json

import numpy as np
import pytest
import shapely as sh

from integrations import civil_signs as signs
from integrations import civil_speed as speed


def test_review_inventory_and_ambiguity():
    raw = signs.REGISTER.read_text(encoding="utf8")
    assert hashlib.sha256(raw.encode()).hexdigest() == signs.SPEED_PIN
    review = json.loads(raw)
    accepted = review["estimated"]
    windows = [row["guide_m"] * row["direction"] for row in accepted]
    windows.extend(row[0] for row in review["held"])
    assert sorted(windows) == sorted(speed.WINDOWS)
    assert len(accepted) == 18
    for row in accepted:
        assert len(set(row["flights"])) >= 2
        assert min(row["returns"]) >= 100
        assert np.all(np.array(row["min_checks"]) >= [0.68, 0.15, 0.06])
        assert row["red_blue_contrast"] >= 15


def test_right_reading_triangular_face_on_one_continuous_uv():
    tip = np.array([0.3555, 0.0, 0.0])
    top = np.array([[0.0, 0.0, 0.65], [0.711, 0.0, 0.65]])
    vertices = np.zeros((120, 3))
    for i in range(1, 16):
        vertices[4 * i - 4 : 4 * i - 2] = tip + (top - tip) * i / 16
    face, indices = signs.plate((vertices, None), True)
    assert indices.size == 3
    assert np.allclose(face[:, 1], 0.0015)  # inside the 3 mm rim
    assert np.allclose(face[:, 3:6], [0.0, 1.0, 0.0])
    assert face[0, 6] > face[1, 6] and face[0, 0] < face[1, 0]
    assert face[2, 7] > face[0, 7] and face[2, 2] < face[0, 2]
    with pytest.raises(ValueError, match="course"):
        signs.plate((vertices[:-8], None), True)


def test_direction_board_unmirrored_from_approaching_vehicle():
    front = np.array([[0, 0, 1.19], [0.904, 0, 1.19], [0.904, 0, 0], [0, 0, 0.0]])
    face, _ = signs.plate((np.vstack([front, front]), None), False)
    right = np.cross(-face[0, 3:6], [0.0, 0.0, 1.0])
    assert np.array_equal(face[:, 6].argsort(), (face[:, :3] @ right).argsort())
    front[:, 2] *= 1.05
    with pytest.raises(ValueError, match="profile"):
        signs.plate((np.vstack([front, front]), None), False)


def test_numerals_follow_travel_direction_and_keep_both_counters():
    row = {
        "anchor": [5.0, 4.0],
        "axes": np.eye(2),
        "pose": [-1.5, 0, 1, 1, 0],
        "direction": 1,
    }
    fwd = signs.footprint(row, [5, 4, 0])
    rev = signs.footprint({**row, "axes": -np.eye(2), "direction": -1}, [5, 4, 0])
    assert fwd.bounds[2] < 0 < rev.bounds[0]
    assert all(len(part.interiors) == 1 for part in fwd.geoms)
    assert fwd.geoms[0].centroid.x < fwd.geoms[1].centroid.x
    assert rev.geoms[0].centroid.x > rev.geoms[1].centroid.x
    with pytest.raises(ValueError, match="registration"):
        signs.footprint({**row, "axes": np.diag([-1, 1])}, [5, 4, 0])
    with pytest.raises(ValueError, match="centre"):
        signs.footprint({**row, "pose": [-0.6, 0, 1, 1, 0]}, [5, 4, 0])


def test_numeral_clipping_uses_each_parent_and_refuses_missing_or_duplicate_faces():
    vertices = np.array([[-3, -3, 0], [3, -3, 0], [3, 3, 0.6], [-3, 3, 0.0]])
    tri = vertices[[[0, 1, 2], [0, 2, 3]]]
    mask = speed.stencil()
    faces = signs.drape(mask, tri)
    x, y, z = faces.reshape(-1, 3).T
    assert np.allclose(z, 0.1 * (np.minimum(x, y) + 3), atol=1e-6)
    cover = sh.union_all(sh.polygons(faces[:, :, :2]))
    assert cover.symmetric_difference(mask).area < 1e-5
    for broken in (tri[:1], np.vstack([tri, tri[:1]])):
        with pytest.raises(ValueError, match="surface"):
            signs.drape(mask, broken)


def test_no_repeat_no_colour_or_wrong_facing_means_no_number():
    sample = speed.response()
    xy = np.mgrid[-2.59:-0.51:0.11, -3.4:3.4:0.13].reshape(2, -1).T
    x, y = xy.T
    v = sample([-1.53, 0.08, 0.96, 1, 0], x, y)
    points = np.c_[xy, 5000 + 15000 * v, np.ones(len(v))]
    rgb = np.full((len(v), 3), 90)
    rgb[v > 0.26, 0] += 70
    with pytest.raises(ValueError, match="Single flight"):
        speed.measure(sample, points, xy, rgb)
    two = np.vstack([points, points + [0, 0, 0, 1]])
    assert speed.measure(sample, two, xy, rgb)["flights"] == [1, 2]
    with pytest.raises(ValueError, match="colour"):
        speed.measure(sample, two, xy, np.full_like(rgb, 90))
    two[len(v) :, 1] *= -1
    with pytest.raises(ValueError):
        speed.measure(sample, two, xy, rgb)


def test_stale_frame_rejected_before_output(tmp_path):
    (tmp_path / "index.json").write_bytes(b'{"archive": 42}')
    out = tmp_path.parent / "unused"
    with pytest.raises(ValueError, match="archive"):
        signs.generate(tmp_path, out)
    assert not out.exists()

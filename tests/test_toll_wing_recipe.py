"""Wing cuts on synthetic surfaces, independent of the private Skyline archive."""

import hashlib
import json

import numpy as np
import pytest
import shapely as sh

from integrations import toll_wing_recipe as wing


def _square():
    # Two sloping triangles with a common diagonal. X is east, Y elevation, Z south.
    src = np.array([[0, 940, 0], [2, 940.25, 0], [2, 940.50, 2], [0, 940.25, 2]])
    return src[[[0, 1, 2], [2, 3, 0]]]


@pytest.mark.parametrize("reverse", [True, False])
def test_wing_split_stays_on_parent_planes_and_preserves_both_seam_directions(reverse):
    prior = _square()
    if reverse:
        prior = prior[::-1, ::-1]
    original = prior.copy()
    uv = prior[:, :, [0, 2]]
    target = sh.box(0.25, 0.25, 1.75, 1.75)
    take, row, weights, paved = wing._split(uv, target)
    assert take.tolist() == [0, 1]
    after, stats = wing._geometry(prior, row, weights)
    assert stats["outer_edges"] == 4
    assert stats["stationary_vertices"] == 4
    assert stats["new_vertices"] == 4
    assert stats["max_plane_error_m"] < 1e-12
    plan = sh.polygons(after[:, :, [0, 2]])
    asphalt, grass = sh.union_all(plan[paved]), sh.union_all(plan[~paved])
    assert asphalt.equals(target)
    assert (asphalt & grass).area == 0
    assert (asphalt | grass).equals(sh.box(0, 0, 2, 2))
    assert sh.area(plan).sum() == 4
    assert np.array_equal(prior, original)


@pytest.mark.parametrize("mutation", ["flip", "gap", "missing", "duplicate", "open"])
def test_wing_rejects_changed_boundary_or_order(mutation):
    src = _square()
    row = np.array([0, 1])
    w = np.array([np.eye(3), np.eye(3)])
    if mutation == "flip":
        w[0] = w[0, ::-1]
    elif mutation == "gap":
        w[1, 0] = [0.99, 0.01, 0]
    elif mutation == "missing":
        row, w = row[:1], w[:1]
    elif mutation == "duplicate":
        row[1] = 0
    else:
        # Even a geometrically coincident new point on an outside edge
        # would leave a T-junction against the unchanged adjacent mesh.
        _, row, w, _ = wing._split(src[:, :, [0, 2]], sh.box(-1, -1, 1.5, 3))
    with pytest.raises(ValueError, match="perimeter|edge"):
        wing._geometry(src, row, w)


def test_tip_must_find_the_original_apron_edge_just_beyond_each_wall_end():
    lip = np.array([[[-9.49, -7.2], [9.50, -7.2], [0.0, -8.5]]])
    mask = wing._mask(lip)
    assert mask.covers(sh.box(-wing.TIP, -7.652, wing.TIP, -7.2))
    assert mask.bounds[1] == -wing.WALL
    for east in [9.0, 9.6]:
        lip[0, 1, 0] = east
        with pytest.raises(ValueError, match="lip|anchor"):
            wing._mask(lip)


def test_whole_face_must_stay_whole_and_change_finish():
    row = np.array([0])
    keep = np.array([True])
    w = np.eye(3)[None]
    assert list(wing._rows([2], [8], row, keep, w)) == [{"ground": 2, "surface": 8}]
    with pytest.raises(ValueError, match="whole-face"):
        list(wing._rows([2], [8], row, ~keep, w))
    w[0, 0] = [0.5, 0.5, 0]
    with pytest.raises(ValueError, match="whole-face"):
        list(wing._rows([2], [8], row, keep, w))


def test_source_registration_rejects_independent_parent_changes(tmp_path, monkeypatch):
    preview = tmp_path / "history" / "b43"
    stations = tmp_path / "toll-models"
    ir = tmp_path / "stage"
    for p in (preview, stations, ir):
        p.mkdir(parents=True)

    def write(path, record):
        raw = json.dumps(record).encode()
        path.write_bytes(raw)
        return hashlib.sha256(raw).hexdigest()

    inputs = {
        name: write(ir / name, name)
        for name in ("collision.glb", "stage.json", "surface.glb")
    }
    shared = {"frame": "test", "origin": [1, 2, 3]}
    archive = write(preview / "index.json", dict(shared, hashes=inputs))
    model = write(
        stations / "index.json",
        dict(shared, stations={"hakone": {}}, archive_sha256=archive),
    )
    review = write(tmp_path / "toll-paving.json", dict(shared, inputs=inputs))
    frame = write(stations / "toll_hakone_frame.bin", "frame")
    monkeypatch.setattr(wing, "ARCHIVE_SHA256", archive)
    monkeypatch.setattr(wing, "MODEL_SHA256", model)
    monkeypatch.setattr(wing, "FRAME_SHA256", frame)
    monkeypatch.setattr(wing.toll_paving, "REVIEW_SHA256", review)
    wing._register(ir, preview, stations)
    for path in sorted(tmp_path.rglob("*")):
        if path.is_file():
            raw = path.read_bytes()
            path.write_bytes(raw + b" ")
            with pytest.raises(ValueError, match="wing input|parent"):
                wing.generate(ir, preview, stations)
            path.write_bytes(raw)
    wing._register(ir, preview, stations)

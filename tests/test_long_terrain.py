"""Long stage sampling must leave the original pavement and every shared edge intact."""

import io
import zipfile

import laspy
import numpy as np
import pytest
import shapely as sh

from touge import acr, survey, terrain, terrain_ir


def test_service_area_adds_only_the_surveyed_extension():
    grid = np.array([[[-3, 0, 0], [3, 0, 0]], [[-3, 0, 100], [3, 0, 100]]])
    park = [[-90, 60], [90, 60], [90, 400], [-90, 400]]
    road, surface = terrain._region(grid, 80, (140, 0), park)
    assert surface.covers(sh.Polygon(park).buffer(40))
    assert not surface.covers(sh.Point(-400, -180))
    assert surface.covers(road)
    for bad in [
        park[:3],
        [[0, 0]] * 4,
        np.array(park) * np.nan,
        np.array(park) - [0, 60],
        np.array(park) + [0, 500],
    ]:
        with pytest.raises(ValueError, match="service park"):
            terrain._region(grid, 80, (140, 0), bad)


def _archive(path, height):
    point = laspy.create(point_format=3, file_version="1.2")
    point.x = [10.01, 10.27, 10.25, 10.77]
    point.y = [-1.75] * 4
    point.z = [18, height, 90, 19]
    point.classification = [2, 2, 5, 2]
    stream = io.BytesIO()
    point.write(stream)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(path.stem + ".las", stream.getvalue())


def test_cache_uses_real_class_two_samples_and_changes_with_archive(tmp_path):
    path = tmp_path / "tile.zip"
    cache = tmp_path / "cache"
    for height in [17.0, 17.03]:
        _archive(path, height)
        expected = [[10.27, -1.75, height], [10.77, -1.75, 19]]
        for _ in range(2):
            np.testing.assert_allclose(terrain._thin_sheet(path, cache), expected)
    assert len(list(cache.glob("*.npy"))) == 2
    with pytest.raises(ValueError, match="No class 2"):
        terrain._long_ground([path], cache, sh.box(1000, 1000, 1010, 1010))


def test_inventory_missing_is_different_from_sheet_not_available(tmp_path, monkeypatch):
    monkeypatch.setattr(survey, "RAW", tmp_path)
    codes = ["08MF7057", "08MF7058"]
    with pytest.raises(ValueError, match="index missing"):
        terrain._listed_ground(codes)
    survey.write_json(tmp_path / "index/2019_LP_Ground_08_MF_70.json", {codes[0]: {}})
    assert terrain._listed_ground(codes) == [codes[0]]


def test_full_plan_warns_when_selected_survey_cannot_cover_a_verge(
    tmp_path, monkeypatch
):
    # The road fits in one sheet but the requested extension crosses into a
    # neighbour that has no Ground entry. Keep the 1 m survey boundary inset.
    root = tmp_path
    raw = root / "data/raw"
    monkeypatch.setattr(survey, "RAW", raw)
    code = survey.sheet(0, 0)
    tile = raw / (code + ".zip")
    tile.parent.mkdir(parents=True)
    east, north = np.mgrid[0:260, -55:0].reshape(2, -1)
    points = laspy.create(point_format=3, file_version="1.2")
    points.x = east
    points.y = north
    points.z = np.full(len(east), 960)
    points.classification = np.full(len(east), 2, dtype=np.uint8)
    stream = io.BytesIO()
    points.write(stream)
    with zipfile.ZipFile(tile, "w") as archive:
        archive.writestr(code + ".las", stream.getvalue())
    for key in (code, survey.sheet(-1, 0)):
        entry = (
            {code: {"key": tile.name, "bytes": tile.stat().st_size}}
            if key == code
            else {}
        )
        survey.write_json(
            raw / "index" / f"2019_LP_Ground_08_{key[2:4]}_{key[4:6]}.json", entry
        )
    route = root / "routes/long.toml"
    route.parent.mkdir()
    route.write_text('[stage]\nterrain_profile="long"\nterrain_reach_m=18\n')
    line = np.c_[np.arange(201), np.zeros((201, 2))]
    grid = line[:, None] + np.linspace(-3, 3, 7)[None, :, None] * [0, 1, 0]
    rows = np.arange(201 * 7).reshape(201, 7)[:-1, :-1].ravel()
    f = np.vstack([rows[:, None] + v for v in [[0, 7, 1], [1, 7, 8]]])
    acr.export_stage(
        root, grid.reshape(-1, 3), f, line, np.full(201, 6), origin=[10, -28, 960]
    )
    cloud = root / "data/processed/long/cloud.npz"
    with pytest.warns(RuntimeWarning, match="clipped"):
        mesh, stats = terrain.from_survey(root, cloud)
    assert stats["tiles"] == [code]
    assert stats["omitted_tiles"] == [survey.sheet(-1, 0)]
    # The 0.65 m outline simplification may shorten the clipped margin.
    assert 9 - 0.65 <= stats["minimum_reach_m"] <= 9
    assert mesh["positions"][:, 0].min() >= -9
    assert terrain_ir.add_terrain(root, mesh)["open_interior_edges"] == 0


def test_long_lattice_keeps_an_exact_edge_at_each_turn_and_rejects_step():
    # Cross block boundaries in both axes. Include a cell very close to the rim.
    s = np.arange(-100, 100.1, 0.2)
    q = np.linspace(-3, 3, 13)
    x = s[:, None] + np.zeros_like(q)
    y = q + 90 * np.sin(s[:, None] / 90)
    grid = np.stack([x, 900 + x * 0.04 + y * 0.01, -y], axis=2).astype("<f4")
    east, north = np.mgrid[-150:150:0.5, -150:150:0.5].reshape(2, -1)
    ground = np.c_[east, north, 900 + 0.04 * east + 0.01 * north]
    box = sh.box(-145, -145, 145, 145)
    mesh, stats = terrain.terrain_mesh(
        grid, [0, 0], ground, box, reach=29, profile="long"
    )
    v, f, b = mesh["positions"], mesh["faces"], mesh["outer_count"]
    assert stats["nearest_ground_m"][2] < 0.36
    np.testing.assert_array_equal(
        v[: len(terrain.perimeter(grid))], terrain.perimeter(grid)
    )
    assert terrain_ir._check_tin(grid, v, f, b)[1] == len(terrain.perimeter(grid))
    v[11, 1] += 0.03
    with pytest.raises(ValueError, match="attachment gap"):
        terrain_ir._check_tin(grid, v, f, b)
    with pytest.raises(ValueError, match="Unsupported terrain"):
        terrain.terrain_mesh(
            grid, [0, 0], ground[east < 0], box, reach=29, profile="long"
        )
    with pytest.raises(ValueError, match="Unknown terrain profile"):
        terrain.terrain_mesh(grid, [0, 0], ground, box, profile="unknown")


def test_indexed_reach_uses_whole_segments_and_last_short_run():
    x = np.arange(8200.0)
    road = sh.Polygon(np.vstack((np.c_[x, x * 0], [[8199, 1], [0, 1]])))
    shell = sh.Polygon([[-10, -20], [4096, -9], [8208, -20], [8208, 20], [-10, 20]])
    assert terrain._minimum_reach(road, shell) == pytest.approx(
        road.distance(shell.exterior)
    )

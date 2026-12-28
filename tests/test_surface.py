"""Analytic road profiles and miniature survey archives. No live downloads."""

import io
import json
import zipfile

import laspy
import numpy as np
import pytest
import shapely as sh
from PIL import Image

from touge import cli, road, survey

# This eastbound test road crosses a real Zone VIII sheet boundary at E = 43,200.
E, N = 43150.0, -82345.0
GUIDE = sh.LineString([(E, N), (E + 100, N)])


def test_zone_viii_axis_order_origin_and_round_trip(tmp_path):
    np.testing.assert_allclose(survey.FWD.transform(138.5, 36), (0, 0), atol=1e-6)
    coords = np.array([[138.975, 35.233], [138.976, 35.234], [138.974, 35.236]])
    path = tmp_path / "sample.geojson"
    survey.write_json(
        path,
        {"type": "Feature", "geometry": sh.geometry.mapping(sh.LineString(coords))},
    )
    xy = sh.get_coordinates(survey.route(path))
    np.testing.assert_allclose(xy[0], (43234.449, -84988.217), rtol=0, atol=0.002)
    np.testing.assert_allclose(
        np.array(survey.INV.transform(*xy.T)).T, coords, rtol=0, atol=1e-8
    )
    # An L-shaped route must pass around the corner, not across the chord.
    bend = sh.LineString([(0, 0), (30, 0), (30, 20)])
    np.testing.assert_allclose(
        survey.stations(bend, [10, 30, 42]), [[10, 0], [30, 0], [30, 12]]
    )
    cross = sh.LineString([(138, 35), (139, 36), (138, 36), (139, 35)])
    survey.write_json(path, sh.geometry.mapping(cross))
    with pytest.raises(ValueError, match="non-self-intersecting"):
        survey.route(path)


def test_sheet_selection_tracks_actual_footprint():
    point = sh.Point(43000, -82300)
    assert survey.tiles(point)["08MF7047"].bounds == (42800, -82500, 43200, -82200)
    line = sh.LineString([(43190, -82490), (43210, -82490), (43210, -82510)])
    assert set(survey.tiles(line)) == {"08MF7047", "08MF7048", "08MF7058"}
    assert set(survey.tiles(line.buffer(12))) == {
        "08MF7047",
        "08MF7048",
        "08MF7057",
        "08MF7058",
    }
    with pytest.raises(ValueError, match="Zone VIII"):
        survey.sheet(1000, 0)


def test_crop_cache_depends_on_radius_and_input_archives(tmp_path, monkeypatch):
    # The extra eastern sheet falls inside the survey radius but outside the paint strip.
    line = sh.LineString([(43080, N), (43180, N)])
    section = {"start": 0, "length": 100, "radius": 35}
    calls = []

    def fetch(code, kind):
        path = tmp_path / f"{kind}_{code}.zip"
        if not path.exists():
            path.write_bytes(b"cached")
        return path

    def crop(paths, xy, radius, dest):
        calls.append((sorted(p.stem for p in paths), radius))
        dest.write_bytes(b"crop")

    monkeypatch.setattr(survey, "fetch", fetch)
    monkeypatch.setattr(survey, "crop", crop)
    cli.get_cloud(line, section, tmp_path, {})
    cli.get_cloud(line, section, tmp_path, {})
    assert calls == [(["Ground_08MF7047", "Ground_08MF7048"], 35)]
    (tmp_path / "Ground_08MF7047.zip").write_bytes(b"updated archive")
    cli.get_cloud(line, section, tmp_path, {})
    assert len(calls) == 2
    cli.get_cloud(line, {**section, "radius": 10}, tmp_path, {})
    assert calls[-1] == (["Ground_08MF7047"], 10)
    with pytest.raises(ValueError, match="complete section"):
        cli.get_cloud(line, {**section, "start": -5}, tmp_path, {})
    long_line = sh.LineString([(E, N), (E + 4000, N)])
    with pytest.raises(ValueError, match="eight tiles"):
        cli.get_cloud(long_line, {**section, "length": 4000}, tmp_path, {})


def test_corridor_crop_keeps_classification_color_and_header(tmp_path):
    las = laspy.create(point_format=3, file_version="1.2")
    las.header.scales = np.full(3, 0.001)
    # A point inside the bounding box but far from either leg, and one outside.
    las.x = E + np.array([0.1, 20.2, 4, 50])
    las.y = N + np.array([0.1, 10, 11, 45])
    las.z = np.array([901.125, 908.5, 899, 940])
    las.intensity = np.array([501, 802, 67, 1])
    las.classification = np.array([2, 1, 2, 1])
    las.red = np.array([256, 65535, 0, 0])
    las.green = np.array([0, 256, 0, 0])
    las.blue = np.array([32768, 0, 0, 0])
    buf = io.BytesIO()
    las.write(buf)
    archive = tmp_path / "08MF7047.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("08MF7047.las", buf.getvalue())
    xy = np.array([[E, N], [E + 20, N], [E + 20, N + 10]])
    dest = tmp_path / "cloud.npz"
    survey.crop([archive], xy, 1, dest)
    with np.load(dest) as cloud:
        np.testing.assert_allclose(cloud["p"], las.xyz[:2], rtol=0, atol=1e-6)
        np.testing.assert_array_equal(cloud["cls"], [2, 1])
        np.testing.assert_array_equal(cloud["intensity"], [501, 802])
        np.testing.assert_array_equal(cloud["rgb"], [[1, 0, 128], [255, 1, 0]])
    stats = json.loads(dest.with_suffix(".json").read_text(encoding="utf-8"))[
        "08MF7047"
    ]
    assert stats["points"] == 4 and stats["classes"] == {"1": 2, "2": 2}
    with pytest.raises(ValueError, match="No survey observations"):
        survey.crop([archive], xy + 500, 1, dest)


def _width(s):
    return 6.4 + 0.4 * np.sin(2 * np.pi * s / 100)


def _photos(folder, paint=True):
    """Two 10 cm orthophotos with a 50 cm guide error and a short loss of paint."""
    paths = []
    for i, code in enumerate(["08MF7047", "08MF7048"]):
        cols = 500 + i
        s = i * 50 + np.arange(cols) / 10
        rgb = np.full((141, cols, 3), 65, dtype=np.uint8)
        if paint:
            half = np.rint(5 * _width(s)).astype(int)
            rgb[65] = [245, 185, 25]
            rgb[65 + half, np.arange(cols)] = 240
            rgb[65 - half, np.arange(cols)] = 240
            rgb[:, (s >= 25) & (s <= 31)] = 45
        buf = io.BytesIO()
        Image.fromarray(rgb).save(buf, format="TIFF")
        paths.append(folder / (code + ".zip"))
        with zipfile.ZipFile(paths[-1], "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(code + ".tif", buf.getvalue())
            z.writestr(code + ".tfw", f"0.1\n0\n0\n-0.1\n{E + 50 * i}\n{N + 7}\n")
    return paths


def test_photo_boundaries_centerline_and_shadow(tmp_path):
    photos = _photos(tmp_path)
    xy = np.array([[E + 49.9, N + 0.5], [E + 50, N + 0.5], [E + 101, N]])
    sample = survey.orthophoto(photos, xy)
    np.testing.assert_array_equal(sample, [[245, 185, 25], [245, 185, 25], [0, 0, 0]])
    result = road.trace(GUIDE, 0, 100, photos)
    s = result["s"]
    assert result["poor"][s == 28].all()
    assert not result["poor"][(s > 40) & (s < 60)].any()
    np.testing.assert_allclose(result["xy"][:, 1] - N, 0.5, atol=0.10)
    np.testing.assert_allclose(result["width"], _width(s), atol=0.15)
    right, center, left = (result["paint"][:, :, 1] - N).T
    clear = (s < 24) | (s > 32)
    for actual, expected in zip(
        (right, center, left), (0.5 - _width(s) / 2, 0.5 + s * 0, 0.5 + _width(s) / 2)
    ):
        np.testing.assert_allclose(actual[clear], expected[clear], atol=0.11)
    with pytest.raises(ValueError, match="Ambiguous paint"):
        road.trace(GUIDE, 0, 100, _photos(tmp_path, paint=False))


def _height(s, y):
    # Parabolic crest, transition from negative to positive bank, symmetric crown.
    return (
        930 + 0.026 * s + 0.001 * s * (100 - s) + 0.001 * (s - 50) * y - 0.0035 * y**2
    )


@pytest.fixture(scope="module")
def survey_strip():
    rng = np.random.default_rng(104)
    s = np.arange(0.0, 100.1, 0.5)
    trace = {
        "xy": np.column_stack([E + s, N + 0.5 + s * 0]),
        "width": _width(s),
        "poor": s == 28,
    }
    x, y = rng.uniform(0.01, 99.99, 10000), rng.uniform(-2.75, 2.75, 10000)
    p = np.column_stack([E + x, N + 0.5 + y, _height(x, y)])
    return trace, p


def test_class_filter_and_exported_markings(tmp_path, survey_strip):
    _, p = survey_strip
    canopy = p + [0, 0, 15]
    np.savez(
        tmp_path / "cloud.npz", p=np.vstack([p, canopy]), cls=np.repeat([2, 1], len(p))
    )
    r = cli.solve(GUIDE, {"start": 0, "length": 100}, tmp_path, _photos(tmp_path))
    np.testing.assert_array_equal(r["ground"], p)
    marks = json.loads((tmp_path / "markings.geojson").read_text(encoding="utf-8"))[
        "features"
    ]
    assert {f["properties"]["role"] for f in marks} == {"right", "centre", "left"}
    assert len({f["id"] for f in marks}) == len(marks)
    assert all(0 <= f["properties"]["confidence"] <= 1 for f in marks)
    middle = [
        f["geometry"]["coordinates"]
        for f in marks
        if f["properties"]["role"] == "centre"
    ]
    assert middle[0][-1] == middle[1][0]
    np.testing.assert_allclose(
        survey.FWD.transform(*middle[0][0]), [E, N + 0.5], rtol=0, atol=0.002
    )


def test_robust_local_fit_rejects_high_returns():
    rng = np.random.default_rng(200)
    x, y = rng.uniform(-2.5, 2.5, (2, 600))
    z = 800 + 0.063 * x + np.tan(np.deg2rad(4)) * y - 0.005 * y**2
    z[::19] += 1.5
    coef, mad = road.robust_fit(x, y, z)
    np.testing.assert_allclose(
        coef, [800, 0.063, np.tan(np.deg2rad(4)), -0.005], atol=0.001
    )
    assert mad < 0.001


def test_short_gaps_carry_provenance_and_long_gaps_stop(survey_strip):
    trace, p = survey_strip
    gap = abs(p[:, 0] - E - 50)
    r = road.fit(trace, p[gap > 3.5])
    assert r["missing"][100] and np.isfinite(r["z"]).all()
    assert r["flags"][r["missing"] | trace["poor"]].all()
    with pytest.raises(ValueError, match="Unsupported road span"):
        road.fit(trace, p[gap > 7])
    with pytest.raises(ValueError, match="Insufficient classified ground"):
        road.fit(trace, p[:50])


def test_holdout_is_stable_and_cannot_change_fit(survey_strip):
    trace, p = survey_strip
    samples = np.vstack([p, p[:100]])
    r = road.fit(trace, samples)
    test = r["test"]
    assert 0.17 < test.mean() < 0.23
    np.testing.assert_array_equal(test[-100:], test[:100])
    samples[test, 2] += 2
    shifted = road.fit(trace, samples)
    for key in ("test", "z", "bank", "crown", "flags"):
        np.testing.assert_array_equal(shifted[key], r[key])
    m = road.mesh(r)
    for key, val in road.mesh(shifted).items():
        np.testing.assert_array_equal(val, m[key])
    metrics, raw = road.check(r, m)
    _, altered = road.check(shifted, m)
    np.testing.assert_allclose(altered - raw, 2.0, atol=1e-8)
    assert metrics["held_out"] == test.sum()
    assert metrics["p95_abs_m"] < 0.005
    assert 0.99 < metrics["coverage_fraction"] <= 1


def test_point_on_integer_endpoint_belongs_to_last_coverage_cell(survey_strip):
    trace, p = survey_strip
    # Six lateral bins per metre plus an extra row exactly at the end of the strip.
    s = np.repeat(np.r_[np.arange(0.5, 100), 100], 6)
    y = np.tile((np.arange(6) + 0.5) / 6 - 0.5, 101) * _width(s)
    extra = np.column_stack([E + s, N + 0.5 + y, _height(s, y)])
    r = road.fit(trace, np.vstack([p, extra]))
    assert r["distance"].max() == 100
    metrics, _ = road.check(r, road.mesh(r))
    assert metrics["coverage_fraction"] == 1


def test_continuous_grade_camber_width_and_crest(survey_strip):
    m = road.mesh(road.fit(*survey_strip), spacing=0.25, across=0.2)
    s = m["station"]
    grid = m["vertices"].reshape(len(s), -1, 3) + m["origin"]
    interior = (s >= 5) & (s <= 95)
    width = grid[:, -1, 1] - grid[:, 0, 1]
    crossfall = (grid[:, -1, 2] - grid[:, 0, 2]) / width
    np.testing.assert_allclose(width, _width(s), atol=0.0001)
    np.testing.assert_allclose(
        m["centerline"][:, 2] + m["origin"][2], _height(s, 0), atol=0.005
    )
    np.testing.assert_allclose(
        crossfall[interior], 0.001 * (s[interior] - 50), atol=0.0005
    )
    np.testing.assert_allclose(
        m["grade"][interior], 0.126 - 0.002 * s[interior], atol=0.001
    )
    np.testing.assert_allclose(m["crown"][interior], -0.0035, atol=0.0001)
    assert abs(s[np.argmax(m["centerline"][:, 2])] - 63) < 0.5
    assert abs(np.diff(crossfall)).max() < 0.001
    assert abs(np.diff(grid[:, :, 2], axis=0)).max() < 0.04
    assert abs(np.diff(m["grade"])).max() < 0.002


def test_mesh_topology_and_winding(survey_strip):
    r = road.fit(*survey_strip)
    m = road.mesh(r, 0.25, 0.25)
    v, f = m["vertices"], m["faces"]
    rows, cols = len(m["station"]), len(v) // len(m["station"])
    assert f.min() == 0 and f.max() == len(v) - 1
    assert len(f) == 2 * (rows - 1) * (cols - 1)
    a, b, c = v[f.T]
    assert np.all(np.cross(b - a, c - a)[:, 2] > 0)
    edges = np.vstack((f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]))
    unique, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    assert len(v) - len(unique) + len(f) == 1
    assert counts.max() == 2
    assert (counts == 1).sum() == 2 * (rows - 1) + 2 * (cols - 1)
    # Every open edge lies on the four sides, including where the grid crosses a tile.
    boundary = unique[counts == 1]
    i, j = np.divmod(boundary, cols)
    assert np.all(
        (i == 0).all(1)
        | (i == rows - 1).all(1)
        | (j == 0).all(1)
        | (j == cols - 1).all(1)
    )
    with pytest.raises(ValueError, match="normal"):
        road.check(r, {**m, "faces": f[:, ::-1]})
    with pytest.raises(ValueError, match="sampling"):
        road.mesh(r, spacing=0)


def test_curved_projection_and_signed_curvature():
    s = np.arange(0, 80.1, 0.5)
    radius = 60
    xy = np.column_stack(
        [radius * np.sin(s / radius), radius * (1 - np.cos(s / radius))]
    )
    n = np.column_stack([-np.sin(s / radius), np.cos(s / radius)])
    indices = [20, 98]
    idx, along, offset = road.project(xy, xy[indices] + n[indices] * [[2.5], [-1.75]])
    np.testing.assert_array_equal(idx, indices)
    np.testing.assert_allclose(along, 0, atol=1e-10)
    np.testing.assert_allclose(offset, [2.5, -1.75], atol=1e-10)
    m = road.mesh(
        {
            "arc": s,
            "xy": xy,
            "width": 6 + s * 0,
            "z": s * 0.03,
            "bank": s * 0,
            "crown": s * 0,
        }
    )
    np.testing.assert_allclose(m["curvature"][3:-3], 1 / radius, atol=0.00001)

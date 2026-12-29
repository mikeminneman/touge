import functools
import io
import json
import operator
import tomllib
import zipfile
from pathlib import Path

import laspy
import numpy as np
import pytest
import shapely as sh

from touge import corridor, project, road, survey, width


def read_config(path):
    return tomllib.loads(path.with_suffix(".toml").read_text(encoding="utf8"))


def test_skyline_projects_share_the_complete_guide_but_have_distinct_edits():
    route = Path("routes/skylines.geojson")
    original = json.loads(Path("routes/hakone.geojson").read_bytes())
    geometry = json.loads(route.read_bytes())["geometry"]
    assert geometry["coordinates"][:382] == original["geometry"]["coordinates"]
    assert survey.route(route).length == pytest.approx(14006.4, abs=0.01)
    for name in read_config(Path("routes/skylines.stages.toml"))["projects"]:
        path = route.with_name(name + ".geojson")
        config = read_config(path)
        plan = project.plan(path, config)
        assert plan["guide"] == route.name
        assert plan["project"] == name
        assert all(1 <= len(group) <= 8 for group in plan["survey_batches"])
        assert (
            sorted(functools.reduce(operator.iadd, plan["survey_batches"], []))
            == plan["requested_sheets"]
        )
        inputs = project.input_hashes(path, config)
        assert name + ".toml" in inputs and route.name in inputs
        assert "hakone.sections.json" not in inputs
        if name == "koji":
            assert "hakone.satellite.json" in inputs and "hakone.lake.geojson" in inputs


def test_guide_and_region_cannot_escape_or_borrow_overrides(tmp_path):
    path = tmp_path / "road.geojson"
    with pytest.raises(ValueError, match="guide"):
        project.guide_path(path, {"guide": "../road"})
    path.with_suffix(".toml").write_text('region = "../north"')
    with pytest.raises(ValueError, match="region"):
        project.region_path(path, ".lake.geojson")
    with pytest.raises(ValueError, match="regional"):
        project.region_path(path, ".overrides.json")


@pytest.mark.parametrize("bad", [-1, 4, 1.25, True])
def test_bounded_batch_setting(bad):
    with pytest.raises(ValueError, match="batches"):
        project.footprint(
            survey.route("routes/skylines.geojson"),
            {"start": 0, "length": 100, "radius": 35, "max_batches": bad},
        )


def test_split_archives_preserve_records_at_boundary(tmp_path):
    archives = []
    for k in range(3):
        f = tmp_path / f"tile{k}.zip"
        data = laspy.create(point_format=3, file_version="1.2")
        data.x = np.arange(4) + k * 4
        data.y = [0.0, 0, 0, 0]
        data.z = np.arange(4) * 0.05 + k * 0.2
        data.intensity = np.arange(4) + k * 400
        data.classification = np.full(4, 2)
        data.red = np.arange(4) * 256
        buf = io.BytesIO()
        data.write(buf)
        with zipfile.ZipFile(f, "w") as z:
            z.writestr(f.stem + ".las", buf.getvalue())
        archives.append(f)
    xy = np.c_[np.arange(12), np.zeros(12)]
    survey.crop(archives, xy, 2, tmp_path / "same.npz")
    survey.crop_batches([archives[:1], archives[1:]], xy, 2, tmp_path)
    with np.load(tmp_path / "same.npz") as a, np.load(tmp_path / "cloud.npz") as b:
        assert set(a.files) == set(b.files)
        for field in a.files:
            np.testing.assert_array_equal(a[field], b[field])
    assert (tmp_path / "cloud.json").read_bytes() == (
        tmp_path / "same.json"
    ).read_bytes()
    with pytest.raises(ValueError, match="Repeated"):
        survey.crop_batches([archives[:2], archives[1:]], xy, 2, tmp_path)


def test_map_uses_local_stripe_stations_and_keeps_warnings():
    fit = {
        "s": np.array([100, 100.5, 101]),
        "arc": np.array([0, 0.45, 1.01]),
        "z": [700, 701, 702],
        "width": [7, 8, 9],
        "flags": [False, True, False],
    }
    grid = {"station": [0, 0.45, 1.01], "grade": [-0.04, 0.02, 0.04]}
    section = {"start": 100, "length": 1}
    assert corridor.samples(fit, grid, section)[1] == [100.5, 0.45, 701, 8, 2, 1]
    for key in ("s", "arc"):
        wrong = {**fit, key: fit[key][::-1]}
        with pytest.raises(ValueError, match="frame"):
            corridor.samples(wrong, grid, section)


def test_corridor_rejects_a_stale_export(tmp_path):
    source = tmp_path / "road.geojson"
    source.write_text("{}")
    source.with_suffix(".toml").write_text("[section]")
    (tmp_path / "stage.json").write_text("{}")
    (tmp_path / "collision.glb").write_bytes(b"replaced")
    survey.write_json(
        tmp_path / "generation.json",
        {
            "project": "road",
            "inputs_sha256": project.input_hashes(source, {}),
            "export_sha256": {"collision.glb": "old"},
        },
    )
    with pytest.raises(ValueError, match="Regenerate"):
        corridor.publish_section(source, source, tmp_path, tmp_path, tmp_path)


def test_late_notes_do_not_invalidate_geometry_but_edits_do(tmp_path):
    source = tmp_path / "road.geojson"
    source.write_text("{}")
    receipt = project.input_hashes(source, {})
    source.with_suffix(".sections.json").write_text("new observations")
    assert corridor.same_build_inputs(source, {}, receipt)
    source.with_suffix(".overrides.json").write_text("moved rail")
    assert not corridor.same_build_inputs(source, {}, receipt)


def test_matching_station_or_endpoints_do_not_guarantee_a_join():
    a = np.column_stack((np.arange(5), np.zeros((5, 2))))
    b = a.copy()
    assert corridor.compare_ends(a, b)["same_row"]
    b[1, 2] += 0.03
    assert not corridor.compare_ends(a, b)["same_row"]
    b[2, 2] -= 0.03
    b[-1, 0] += 0.5
    sections = [
        {"id": "north", "start": 0, "end": 55},
        {"id": "south", "start": 55, "end": 85},
        {"id": "exit", "start": 90, "end": 150},
    ]
    (pair,) = corridor.boundaries(sections, {"north": [a, a], "south": [b, b]})
    assert pair["station_m"] == 55 and not pair["same_row"]
    assert pair["delta_z_m"] == [0, -0.03, 0]
    assert pair["xy_distance_m"] == [0, 0, 0.5]
    assert not corridor.compare_ends(a, a[::2])["same_row"]


def test_lidar_gap_probe_counts_only_ground_and_preserves_side(tmp_path):
    line = sh.LineString([(0, 0), (3.4, 0)])
    points = [[0.5, 1.8, 4], [0.5, 0, 4], [1.5, 0, 10], [3.2, -1.8, 3]]
    path = tmp_path / "cloud.npz"
    np.savez(path, p=points, cls=[2, 2, 6, 2])
    (one,) = corridor.support(line, [{"start": 0}], path)
    # The last two probe centres are only 70 cm apart. Their 75 cm discs overlap.
    assert one["counts"] == [[1, 1, 0], [0, 0, 0], [0, 0, 1], [0, 0, 1]]
    with pytest.raises(ValueError, match="bounds"):
        corridor.support(line, [{"start": 1, "end": 4}], path)


def test_registration_is_tied_to_the_specific_guide(tmp_path):
    source = tmp_path / "road.geojson"
    source.write_text("original")
    section = {"centre_priors": [{}], "guide_sha256": project.sha(source)}
    assert project.guide_path(source, {"section": section}) == source
    source.write_text("new guide")
    with pytest.raises(ValueError, match="review"):
        project.guide_path(source, {"section": section})
    with pytest.raises(ValueError, match="boolean"):
        project.guide_path(source, {"section": {"sparse_photo_prior": 1}})


def test_registration_only_moves_the_horizontal_search_locally():
    s = np.arange(100, 200.5, 0.5)
    base = np.c_[s, np.zeros_like(s)]
    prior = {"anchors": [[130, 0], [150, -3], [170, 0]], "source": "survey"}
    result, reviewed = road.guide_prior(base, s, [prior])
    np.testing.assert_array_equal(result[:, 0], s)
    assert -3 < result[100, 1] < -2.5 and reviewed[100]
    np.testing.assert_array_equal(result[~reviewed], base[~reviewed])
    assert not reviewed[(s < 116) | (s > 184)].any()
    with pytest.raises(ValueError, match="ordering"):
        road.guide_prior(base, s, [prior, prior])
    for bad in ([[130, 0], [150, 9], [170, 0]], [[130, 0], [150, 1], [170, 1]]):
        with pytest.raises(ValueError):
            road.guide_prior(base, s, [{**prior, "anchors": bad}])
    with pytest.raises(ValueError, match="sourced"):
        road.guide_prior(base, s, [{**prior, "source": ""}])


def test_sparse_photo_prior_respects_full_support_and_paint_gaps():
    power = np.ones((200, len(width.OFFSETS)))
    power[:, width.OFFSETS == 0.8] = 20
    power[60:140] = np.nan
    original, quality = width.center_shift({"power": power})
    shifted, same = width.center_shift({"power": power}, photo_prior=True)
    np.testing.assert_array_equal(quality, same)
    assert shifted[0] == pytest.approx(0.8) == original[0]
    assert shifted[100] == 0 and quality[100] == 0
    assert np.max(abs(np.diff(shifted, n=2))) < np.max(abs(np.diff(original, n=2)))

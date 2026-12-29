"""Synthetic, local LAS and guide checks for the visual median fit."""

import io
import json
import sys
import zipfile
from pathlib import Path

import laspy
import numpy as np
import pytest

from touge import aprons, project, survey

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from scripts import review_median as median
finally:
    sys.path.pop(0)


def plane(s, v):
    return np.column_stack([43100 + s, -82550 + v])


def samples(shift=0.0):
    s, v = np.meshgrid(np.arange(3, 14, 0.25), np.arange(-2.0, 2.01, 0.125))
    batches = []
    for k, delta in [(11, 0.0), (12, shift)]:
        pos = s.ravel()
        off = v.ravel() + delta + 0.25
        z = 958 + pos * 0.02 + (off - 0.25) * 0.01 + 0.16 * (abs(v.ravel()) <= 0.375)
        batches.append(np.column_stack([pos, off, z, np.full(len(pos), k)]))
    return np.vstack(batches)


@pytest.fixture
def study(tmp_path):
    routes = tmp_path / "routes"
    routes.mkdir()
    geo = routes / "review.geojson"
    raw = plane(np.array([0.0, 32.0]), np.zeros(2))
    lon, lat = survey.INV.transform(*raw.T)
    geo.write_text(
        json.dumps(
            {"type": "LineString", "coordinates": np.column_stack([lon, lat]).tolist()}
        )
    )
    lanes = routes / "review.lanes.toml"
    lanes.write_text('[[lane]]\nid="test-toll"\nstart=2\nend=26\n')
    s, v, z, strip = samples().T
    las = laspy.LasData(laspy.LasHeader(point_format=3, version="1.2"))
    las.header.scales = np.full(3, 0.001)
    las.x, las.y = plane(s, v).T
    las.z = z
    las.classification = np.full(len(strip), 2)
    las.point_source_id = strip.astype(np.uint16)
    stream = io.BytesIO()
    las.write(stream)
    area = median._extent(plane, np.array([[3.0, 0.25], [20.0, 0.25]]))
    (code,) = survey.tiles(area)
    data = tmp_path / "data"
    file = (
        data / "raw/2019/LP/Ground" / code[:2] / code[2:4] / code[4:6] / (code + ".zip")
    )
    file.parent.mkdir(parents=True)
    with zipfile.ZipFile(file, "w") as archive:
        archive.writestr(code + ".las", stream.getvalue())
    recipe = routes / "test.departure.toml"
    recipe.write_text(f"""schema="touge.departure.v1"
guide="review"
lane="test-toll"
guide_sha256="{project.sha(geo)}"
lanes_sha256="{project.sha(lanes)}"
source="Synthetic grade and crossfall"
search=[[3,0.25],[20,0.25]]
width_m=0.52
step_m=0.5
runs=[[5,7],[10,12]]
protected_gaps=[[7,10]]
counts=[5,5]
[ground]
{code}="{project.sha(file)}"
""")
    return recipe, routes, data, file


def test_registered_las_and_explicit_gap(study):
    recipe, routes, data, file = study
    report = median.review(recipe, routes, data)
    assert report["count"] == 10 and report["protected_gaps"] == [[7, 10]]
    assert report["flagged_stations"] == []
    assert report["trial"] and report["epsg"] == 6676
    assert report["sha256"][file.stem] == project.sha(file)
    assert report["sha256"]["scripts/review_median.py"] == project.sha(
        Path(median.__file__)
    )
    for run in report["runs"]:
        assert run["count"] == len(run["anchors"]) == 5
        for row in run["anchors"]:
            s = row["s"]
            assert s <= 7 or s >= 10
            assert row["strips"] == [11, 12]
            np.testing.assert_allclose(
                [row["right_xy"], row["center_xy"], row["left_xy"]],
                plane(np.full(3, s), np.array([-0.01, 0.25, 0.51])),
                rtol=0,
                atol=0.002,
            )
            assert row["rise_m"] == pytest.approx(0.16, abs=0.002)
            assert row["crest_z"] == pytest.approx(958 + 0.02 * s + 0.16, abs=0.002)
    assert json.loads(json.dumps(report, allow_nan=False)) == report


@pytest.mark.parametrize("name", ["guide", "lanes", "sheet"])
def test_rejects_changed_registration(study, name):
    recipe, routes, data, file = study
    source = {
        "guide": routes / "review.geojson",
        "lanes": routes / "review.lanes.toml",
        "sheet": file,
    }[name]
    source.write_bytes(source.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="stale LP|Stale guide"):
        median.review(recipe, routes, data)


@pytest.mark.parametrize(
    "change",
    [
        {"counts": [4, 5]},
        {"protected_gaps": []},
        {"runs": [[10, 12], [5, 7]]},
        {"search": [[3, 0.25], [4, 0.25]]},
        {"step_m": 0.0},
        {"guide": "../external"},
        {"runs": [[5, 12]], "counts": [15]},
    ],
)
def test_never_bridges_a_gap(study, change):
    cfg = aprons.read(study[0])
    with pytest.raises(ValueError):
        median._settings({**cfg, **change})


def test_no_coverage_and_no_height_synthesis():
    raw = samples()
    search = np.array([[3.0, 0.25], [20.0, 0.25]])
    for pts in (raw[raw[:, 3] == 11], raw[raw[:, 1] < 0.8], raw[:0]):
        with pytest.raises(ValueError, match="Insufficient strip"):
            median._station(pts, search, 6, 0.52, plane)
    raw[:, 2] = 100.0
    with pytest.raises(ValueError, match="Insufficient strip"):
        median._station(raw, search, 6, 0.52, plane)


def test_interstrip_disagreement_and_width():
    search = np.array([[3.0, 0.25], [20.0, 0.25]])
    with pytest.raises(ValueError, match="Uncertain"):
        median._station(samples(0.22), search, 6, 0.52, plane)
    with pytest.raises(ValueError, match="narrow"):
        median._station(samples(), search, 6, 0.96, plane)
    row = median._station(samples(0.12), search, 6, 0.86, plane)
    assert row["outside_strips"] and row["min_strip_margin_m"] < 0


def test_overlapping_runs_rejected():
    def repeated(s, v):
        return plane(np.where(s > 8, s - 5, s), v)

    grids = [np.array([5.0, 6.0, 7.0]), np.array([10.0, 11.0, 12.0])]
    with pytest.raises(ValueError, match="overlapping"):
        median._runs(
            samples(), repeated, np.array([[3.0, 0.25], [20.0, 0.25]]), grids, 0.52
        )


def test_no_existing_output_or_survey_write(study, tmp_path, monkeypatch):
    recipe, routes, data, _ = study
    existing = tmp_path / "prior.json"
    existing.write_text("retain")
    argv = [
        "review_median.py",
        str(recipe),
        "--data",
        str(data),
        "--routes",
        str(routes),
        "--output",
    ]
    for target in (existing, data / "raw/unsafe.json", routes / "unsafe.json"):
        monkeypatch.setattr(sys, "argv", argv + [str(target)])
        with pytest.raises(ValueError):
            median.main()
    assert existing.read_text() == "retain"
    output = tmp_path / "local/anchors.json"
    monkeypatch.setattr(sys, "argv", argv + [str(output)])
    median.main()
    assert json.loads(output.read_bytes())["count"] == 10

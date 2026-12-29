"""Control scenes for the read-only rail and bank audit."""

import json
import sys

import numpy as np
import pytest

from touge import project, road, survey, width
from touge import rail_evidence as rails


def samples():
    # Each metre has a pair of raised echoes plus nearby terrain on both sides.
    rows = []
    for i in range(12):
        for ds, offset, height, cls in [
            (0.1, 0, 0.74, 1),
            (0.5, 0.03, 0.78, 1),
            (0.2, -0.03, 0.01, 2),
            (0.8, 0, 0.0, 2),
            (0.4, 0.45, -0.12, 2),
            (0.6, 0.5, -0.20, 2),
        ]:
            s = i + ds
            y = 4.5 + 0.02 * (s - 6) + offset
            rows.append([s, y, height, cls, y - 3.5])
    points = np.array(rows)
    return points[np.argsort(points[:, 0])]


def test_sparse_linear_beam_requires_independent_metres_and_underlying_ground():
    p = samples()
    (hit,) = rails.scan(p, 0, 12)
    assert hit["evidence"] == "isolated_band"
    assert hit["odd_bins"] == 6 and hit["occupied_bins"] == 12
    assert hit["offset_m"] == pytest.approx(4.5, abs=0.1)
    # Training data and fit stay unchanged. Repeating the same points cannot
    # provide support in a fresh metre of the search window.
    training = p[(p[:, 0].astype(int) % 2) == 0]
    np.testing.assert_array_equal(rails._beam(training, 0), rails._beam(p, 0))
    (weak,) = rails.scan(np.repeat(training, 25, axis=0), 0, 12)
    assert weak["evidence"] == "inconclusive" and weak["odd_bins"] == 0
    assert not list(rails.scan(np.repeat(p[:6], 100, axis=0), 0, 12))


@pytest.mark.parametrize("case", ["cut", "hedge", "lost_ground", "broad", "steep_drop"])
def test_southern_rivals_are_not_promoted_to_isolated_beams(case):
    p = samples()
    if case == "cut":
        p[p[:, 1] > 4.75, 2] = 1.2
    if case == "lost_ground":
        p = p[p[:, 3] != 2]
    if case == "steep_drop":
        p[(p[:, 3] == 2) & (p[:, 1] < 4.75), 2] = -0.8
    if case in ("hedge", "broad"):
        extra = p[p[:, 3] != 2].copy()
        if case == "hedge":
            extra[:, 2] = 1.7
        else:
            extra[:, 1] += 0.38
        p = np.vstack((p, extra))
        p = p[np.argsort(p[:, 0])]
    (r,) = rails.scan(p, 0, 12)
    if case == "cut":
        assert r["evidence"] == "bank_or_wall" and r["raised_ground_bins"] == 12
    elif case in ("hedge", "broad"):
        assert r["evidence"] == "clutter"
    else:
        assert r["evidence"] == "inconclusive"


def fixture():
    s = np.arange(0, 13, 0.5)
    xy = np.c_[42000 + s, np.full_like(s, -84123)]
    tangent, normal = road.frame(xy)
    return {
        "arc": s,
        "s": s,
        "xy": xy,
        "normal": normal,
        "tangent": tangent,
        "edges": np.full((len(s), 2), 3.5),
        "bank": np.full_like(s, 0.06),
        "crown": np.full_like(s, -0.003),
        "grade": np.full_like(s, 0.07),
        "z": 800 + 0.07 * s,
        "frame": width.frame_id({"xy": xy}),
    }


def make_cloud(path, sign):
    s, y, h, cls, _ = samples().T
    height = (
        800
        + 0.07 * s
        + sign * 0.06 * y
        - 0.003 * (y**2 - np.maximum(y - 3.5, 0) ** 2)
        + h
    )
    np.savez(
        path,
        p=np.c_[42000 + s, -84123 + sign * y, height],
        cls=cls.astype("u1"),
        intensity=np.ones(len(s)),
    )


@pytest.mark.parametrize("sign", [-1, 1])
def test_signed_projection_removes_grade_and_continues_edge_tangent(tmp_path, sign):
    path = tmp_path / "cloud.npz"
    make_cloud(path, sign)
    actual = rails._project(fixture(), path, 0, 12)
    expected = samples()
    expected[:, 1] *= sign
    np.testing.assert_allclose(actual, expected, atol=1e-9)


def test_stale_or_reversed_scaffolding_rejected():
    fit = fixture()
    props = {
        "frame": fit["frame"],
        "side": "left",
        "stations_m": [0, 3, 6],
        "margin_m": [1, 1, 1],
    }
    for bad in (
        {"frame": "old"},
        {"side": "east"},
        {"stations_m": [0, 3, 2]},
        {"margin_m": [1, 1, np.nan]},
    ):
        with pytest.raises(ValueError, match="Stale"):
            rails._trace(fit, {"properties": props | bad})
    with pytest.raises(ValueError, match="window"):
        rails._beam(samples(), 1)


def test_audit_is_read_only_and_checks_the_optional_placement_digest(tmp_path):
    folder = tmp_path / "data" / "synthetic"
    folder.mkdir(parents=True)
    out = tmp_path / "site/generated/projects/synthetic/rails"
    out.mkdir(parents=True)
    (tmp_path / "site/pass.html").touch()
    fit = fixture()
    np.savez(folder / "road.npz", **fit)
    make_cloud(folder / "cloud.npz", 1)
    props = {
        "frame": fit["frame"],
        "category": "guardrail",
        "side": "left",
        "stations_m": [0, 12],
        "margin_m": [0.88, 1.12],
        "method": "raised_return_trace",
    }
    survey.write_json(
        folder / "scenery.geojson", {"features": [{"id": "one", "properties": props}]}
    )
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    prepared = tmp_path / "prepared"
    validation = {
        "roadside": {"scenery_sha256": project.sha(folder / "scenery.geojson")}
    }
    survey.write_json(
        prepared / "stage.json", {"id": "synthetic", "validation": validation}
    )
    survey.write_json(
        prepared / "roadside-review.json",
        [{"id": "one", "category": "guardrail", "status": "placed"}],
    )
    report, plots = rails.measure(folder, [folder])
    rails._placements(folder, prepared, report)
    rails.write(report, plots, out)
    assert before == {p.name: p.read_bytes() for p in folder.iterdir()}
    result = json.loads((out / "review.json").read_bytes())
    assert result["search"][1]["isolated"][0]["overlaps_trace"]
    assert result["examples"][0]["placement"] == "placed"
    assert (out / result["examples"][0]["image"]).read_bytes().startswith(b"\x89PNG")
    page = (out / "index.html").read_text(encoding="utf8")
    assert "pass.html?project=synthetic" in page and "CC BY 4.0" in page
    validation["roadside"]["scenery_sha256"] = "stale"
    survey.write_json(
        prepared / "stage.json", {"id": "synthetic", "validation": validation}
    )
    with pytest.raises(ValueError, match="Stale"):
        rails._placements(folder, prepared, report)


def test_one_section_can_share_a_guide_without_loading_other_sections(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "routes").mkdir()
    (tmp_path / "routes/short.toml").write_text('guide="long"\n[section]\nstart=0\n')
    folder = tmp_path / "data/processed/short"
    folder.mkdir(parents=True)
    np.savez(folder / "road.npz", **fixture())
    make_cloud(folder / "cloud.npz", -1)
    survey.write_json(folder / "scenery.geojson", {"features": []})
    monkeypatch.setattr(
        sys, "argv", ["rail_evidence", "--project", "short", "--out", "result"]
    )
    rails.main()
    result = json.loads((tmp_path / "result/review.json").read_bytes())
    assert result["traces"] == []
    assert len(result["examples"]) == 1
    assert result["examples"][0]["side"] == "right"
    assert result["examples"][0]["overlaps_trace"] is False

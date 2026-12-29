"""Review limits for manual outlines matched to repeat airborne measurements."""

from itertools import pairwise
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

from touge import pavement_text as marks

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "routes" / "skyline.inscription.toml"


def item():
    return marks.read(REGISTER)["glyph"][-1]


def test_envelopes_face_the_driver_and_preserve_openings():
    cfg = marks.read(REGISTER)
    assert cfg["label"] == "料金所有リ" and cfg["confidence"] == "estimated"
    shapes = [marks.outline(glyph) for glyph in cfg["glyph"]]
    assert all(a.bounds[0] > b.bounds[2] for a, b in pairwise(shapes))
    assert len(sh.get_parts(shapes[-1])) == 2
    assert sum(len(p.interiors) for p in sh.get_parts(shapes[3])) >= 2
    merged = sh.union_all(shapes)
    assert len(sh.get_parts(merged)) == 12 and merged.area == pytest.approx(
        4.528206, abs=1e-5
    )
    assert min(s.distance(t) for j, s in enumerate(shapes) for t in shapes[:j]) > 0.6


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('sheet = "08NF0105"', 'sheet = "../bad"'),
        ("[91, 92]", "[91, 91]"),
        ('confidence = "estimated"', 'confidence = "measured"'),
        ('label = "料金所有リ"', 'label = "リ"'),
        ("window = [-8, -5]", "window = [-8, 2]"),
    ],
)
def test_registration_rejects_stale_review_or_overlap(tmp_path, old, new):
    tmp = tmp_path / "review.toml"
    text = REGISTER.read_text("utf8")
    assert old in text
    tmp.write_text(text.replace(old, new, 1), encoding="utf8")
    with pytest.raises(ValueError):
        marks.read(tmp)


def test_stroke_failures():
    for stroke in ([[100, 0], [101, 1]], [[0, 0], [0, 0]], [[0, 0]]):
        with pytest.raises(ValueError, match="stroke"):
            marks.outline({**item(), "strokes": [stroke]})


def synthetic():
    glyph = item()
    # Centred on the review pose. Two disjoint regular sampling lattices.
    sample = marks._response(glyph)
    points = []
    for k in [1, 2]:
        u, v = np.mgrid[-8:-5:0.09, 1.55:3.45:0.09].reshape(2, -1) + k * 0.017
        i = 6500 + 13800 * sample(glyph["pose"][:5], u, v)
        points.append(np.column_stack([u, v, i, np.full(len(i), k)]))
    return glyph, [1, 2], [1.55, 3.45], np.vstack(points)


def test_two_pass_fit_and_displacement_controls():
    args = synthetic()
    result = marks.measure(*args)
    for good, wrong in result["checks"]:
        assert good > 0.95 and good - wrong > 0.25
    glyph, passes, across, rows = args
    with pytest.raises(ValueError, match="flightline"):
        marks.measure(glyph, passes, across, rows[rows[:, 3] == 1])
    bad = rows.copy()
    bad[bad[:, 3] == 1, 2] = 9000
    with pytest.raises(ValueError, match="bright"):
        marks.measure(glyph, passes, across, bad)
    bad = rows.copy()
    bad[bad[:, 3] == 2, 1] += 0.16
    with pytest.raises(ValueError, match="disagree|fit hit"):
        marks.measure(glyph, passes, across, bad)
    altered = {**glyph, "pose": list(glyph["pose"])}
    altered["pose"][1] += 0.09
    with pytest.raises(ValueError, match="Unreviewed"):
        marks.measure(altered, passes, across, rows)


def test_image_contrast_is_required_even_with_lidar():
    glyph, _, _, p = synthetic()
    xy = p[:, :2]
    good = sh.contains_xy(marks.outline(glyph), *xy.T)
    assert marks._photo(glyph, xy, np.where(good, 185, 110)) == 75
    with pytest.raises(ValueError, match="contrast"):
        marks._photo(glyph, xy, np.where(good, 100, 110))


@pytest.mark.skipif(
    not (ROOT / "data/processed/skyline/road.npz").is_file(),
    reason="Local licensed survey required",
)
def test_live_notice():
    cfg = marks.read(REGISTER)
    proof, samples, photo, tone = marks.evaluate(ROOT / "data/processed/skyline", cfg)
    assert proof["flagged"] == proof["rows"] == 36
    assert [r["tone_delta"] for r in proof["measurements"]] == [85, 57, 60, 67, 64.5]
    assert sum(sum(r["count"]) for r in proof["measurements"]) == 2084
    review = marks._review(cfg, proof, samples, photo, tone)
    assert len(review["outlines"]) == len(review["windows"]) == 5

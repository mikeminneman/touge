"""Direction, sample coverage and visibility checks for the bamboo cards."""

from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def cards(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import brush_cards

    return brush_cards


def test_crossing_blades_use_interpolated_depth_and_ignore_draw_order(cards):
    # Red starts to the south and crosses green at x=0, in front of a north-facing eye.
    points = np.array(
        [[-1.0, -1.0, 0], [1, 1, 0], [0, 0, 1.5], [-1, 0, 0], [1, 0, 0], [0, 0, 1.5]]
    )
    color = np.repeat([[1.0, 0, 0], [0, 1, 0]], 3, axis=0)
    faces = np.arange(6).reshape(2, 3)
    image = cards.render((points, color, faces), 0, 64)
    assert image[-2, 20, 0] > 0 and image[-2, 20, 1] == 0
    assert image[-2, 44, 0] == 0 and image[-2, 44, 1] > 0
    opposite = cards.render((points, color, faces[::-1, ::-1]), 0, 64)
    np.testing.assert_array_equal(image, opposite)


def test_en_orientation_and_premultiplied_subpixel_coverage(cards):
    points = np.array([[0, 0.2, 0], [0, 1, 0], [0, 0.4, 1.3]])
    color = np.ones((3, 3))
    faces = np.arange(3).reshape(1, 3)
    image = cards.render((points, color, faces), 90, 64)
    assert image[-1, :32, 3].any() and not image[:, 32:, 3].any()
    assert ((image[:, :, 3] > 0) & (image[:, :, 3] < 255)).any()
    assert np.all(image[:, :, :3] <= image[:, :, 3:])
    with pytest.raises(ValueError, match="outside"):
        cards.render((points * 2, color, faces), 90, 64)


def test_stand_keeps_root_gutters_and_unique_views(cards):
    model = cards.stand(0)
    views = [cards.render(model, a, 64, 2) for a in cards.HEADINGS]
    assert len({v.tobytes() for v in views}) == 4
    for view in views:
        mask = view[:, :, 3]
        assert 0.30 < mask.mean() / 255 < 0.34
        assert mask[-1].any() and not mask[:2].any()
        assert not mask[:, :2].any() and not mask[:, -2:].any()

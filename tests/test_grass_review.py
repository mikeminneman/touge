"""Local ENU registration and the preview's private file boundary."""

from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def review(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import grass_review

    return grass_review


def test_only_z_origin_changes(review):
    original = [[17.2, -81.4, 945.55, 0, 0.6, 0, 0.8, 1, 0.95, 0.62]]
    transformed = review.local(original, [47200, 100, 900])
    assert transformed == [[17.2, -81.4, 45.55, 0, 0.6, 0, 0.8, 1, 0.95, 0.62]]
    assert original[0][2] == 945.55


def test_corrupt_rotation_and_scale_fail(review):
    for i, value in ((4, 1.0), (6, 0.5), (8, 0), (1, np.nan)):
        source = [[1, 2, 3, 0, 0, 0, 1, 1, 1, 1]]
        source[0][i] = value
        with pytest.raises(ValueError, match="transform"):
            review.local(source, [0, 0, 0])


def test_refuse_unregistered_field_without_write(review, tmp_path):
    (tmp_path / "field.json").write_text("{}", encoding="utf8")
    target = tmp_path / "generated"
    with pytest.raises(ValueError, match="Changed grass input"):
        review.prepare(tmp_path, target)
    assert not target.exists()

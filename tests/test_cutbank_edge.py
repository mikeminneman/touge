import hashlib

import numpy as np
import pytest

from integrations import cutbank_edge
from touge.cutbank import measure, relax, rock_samples


def sample_bank():
    return (
        np.array([[0.0, 0, 0], [0.0, 1, 0], [1.0, 0, 0], [-1.0, 0, 0]]),
        np.array([[0, 1, 2], [1, 0, 3]]),
        np.array([45.0, 59, 57, 58]),
    )


def test_one_shared_cut_in_both_windings_with_the_same_original_plane():
    v, f, d = sample_bank()
    original = [a.copy() for a in (v, f, d)]
    result = relax(v, f, d)
    assert result["movable"].sum() == 1
    i = result["movable"]
    assert np.array_equal(result["edges"][i], [[0, 1]])
    assert (result["t"] != result["t0"]).sum() == 1
    assert np.all((result["t"] > 0) & (result["t"] < 1))
    for t in (f[::-1], f[:, ::-1], np.roll(f, 1, axis=1)):
        other = relax(v, t, d)
        assert np.array_equal(other["edges"], result["edges"])
        assert np.allclose(other["t"], result["t"])
    # Same location measured from either side of edge (0,1).
    u = np.linspace(0.001, 0.999, 99)
    bary = np.c_[1 - u, u, np.zeros(len(u))]
    for flip in (0, 1):
        found = rock_samples(
            f, d, result, np.full(len(u), flip), bary[:, [flip, 1 - flip, 2]]
        )
        assert np.array_equal(found, u > result["t"][i][0])
    check = measure(v, f, d, result, np.ones(len(v), bool))
    assert check["max_m"] <= 0.25 and check["t"]["cuts"] == check["t0"]["cuts"] == 2
    for source, before in zip((v, f, d), original, strict=True):
        assert np.array_equal(source, before)


def test_ties_open_nonmanifold_grass_and_unrelated_faces_are_locked():
    v, f, d = sample_bank()
    for r in (
        relax(v, f, d, cap=0),
        relax(v, f[:1], d),
        relax(v, f, [35, 59, 57, 58]),
        relax(v, f, [45, 55, 57, 58]),
        relax(v, f, [40] * 4),
        relax(v, f[[0, 1, 0]], d),
    ):
        assert np.array_equal(r["t"], r["t0"])
    for cap in (-0.1, 0.251):
        with pytest.raises(ValueError):
            relax(v, f, d, cap=cap)
    for bad in [np.nan, np.inf]:
        with pytest.raises(ValueError):
            relax(v, f, [bad, 59, 57, 58])
    with pytest.raises(ValueError):
        rock_samples(f, d, relax(v, f, d), [-1], [[1, 0, 0]])


def test_barycentric_classification_matches_linear_threshold_before_smoothing():
    v, f, d = sample_bank()
    rng = np.random.default_rng(918)
    w = rng.dirichlet([1, 1, 1], size=300)
    ids = np.arange(300) % 2
    for levels in (d, 110 - d, np.array([55, 45, 60, 59]), np.array([60, 65, 59, 58])):
        result = relax(v, f, levels, passes=0)
        assert np.array_equal(
            rock_samples(f, levels, result, ids, w),
            (levels[f[ids]] * w).sum(axis=1) >= 55,
        )


def test_cutbank_builder_is_pinned_and_does_not_append_twice(monkeypatch):
    text = cutbank_edge.START + "\n" + cutbank_edge.CUT
    with pytest.raises(ValueError):
        cutbank_edge.adapt(text)
    monkeypatch.setattr(
        cutbank_edge, "SOURCE_SHA256", hashlib.sha256(text.encode()).hexdigest()
    )
    out = cutbank_edge.adapt(text)
    assert "if (k == 1)" in out and "f = smooth;" in out and "24.9f" in out
    assert "positions[" in out and "steps[1].Name" in out
    for other in (out, text + cutbank_edge.START, text.replace("Limit(k)", "Limit(0)")):
        with pytest.raises(ValueError):
            cutbank_edge.adapt(other)

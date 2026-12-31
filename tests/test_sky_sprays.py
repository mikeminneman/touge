"""Independent shrub registration and visibility checks."""

import json
import zlib

import numpy as np
import pytest

from integrations import sky_sprays as study
from integrations import sky_sprays_proof as proof
from integrations import sky_sprays_road as road


def test_cluster_requires_two_matching_neighbours_on_main():
    xy = np.array([[0, 0], [2.65, 0], [-1, 0], [0, 0.2], [0, 0.3], [0, 0.4]])
    size = np.array([2.0, 1.5, 2.0, 1.49, 2.1, 2.0])
    model = np.array([24, 24, 24, 24, 25, 24])
    main = np.array([True] * 5 + [False])
    assert study.repeated(xy, size, model, main).tolist() == [
        True,
        False,
        False,
        False,
        False,
        False,
    ]
    size[1] = 1.49
    assert not study.repeated(xy, size, model, main)[0]
    size[1] = 0
    with pytest.raises(ValueError, match="Invalid shrub"):
        study.repeated(xy, size, model, main)


def test_zones_preserve_old_studies_and_selection_is_spatial():
    t = np.array([699.9, 700, 3999.99, 4000, 6999, 7000, 13049.9, 13050])
    assert np.flatnonzero(study.zones(t)).tolist() == [1, 2, 5, 6]
    y = np.arange(8) - 4
    models = np.full(8, 24, np.int32)
    seeds = np.arange(8, dtype=np.uint32)
    args = (t, y, models, seeds)
    order = [4, 0, 2, 1, 6, 5, 7, 3]
    assert np.array_equal(
        study.groups(*args)[order], study.groups(*(x[order] for x in args))
    )
    assert (
        study.groups(t[:1], y[:1], models[:1], seeds[:1])[0]
        != study.groups(t[:1], y[:1], models[:1], seeds[1:2])[0]
    )


def test_envelopes_translate_labels_without_moving_cameras(monkeypatch):
    t = np.array([700.0, 3400, 3401, 3999, 6950, 7250, 9400, 11000, 13049])
    active = study.zones(t)
    drive = np.arange(18.0).reshape(3, 6)
    drive[:, 4] = [-30, 3500, 13700]
    before = drive.copy()
    seen = []

    def raised(shifted, roots, origin):
        assert origin == 906
        assert not np.shares_memory(shifted, drive)
        assert np.array_equal(shifted[:, [0, 1, 2, 3, 5]], drive[:, [0, 1, 2, 3, 5]])
        offset = shifted[0, 4] - before[0, 4]
        assert np.all(shifted[:, 4] - before[:, 4] == offset)
        assert np.all(np.abs(roots + offset - 5500) <= 1450)
        seen.extend(roots)
        return roots > 9000

    monkeypatch.setattr(study.ridge, "raised", raised)
    result = study.envelopes(t, t, active, drive, 906)
    assert np.array_equal(seen, t[active]) and np.array_equal(drive, before)
    assert np.array_equal(result, active & (t > 9000))
    with pytest.raises(ValueError, match="Unseen road"):
        study.envelopes(t, t + 20000, active, drive, 906)
    with pytest.raises(ValueError, match="Short swept"):
        study.envelopes(t, t, active, drive[:2], 906)


def test_packet_runs_are_canonical_and_cannot_overlap_holds():
    names = [
        ("q", 5, "proposal"),
        ("a", 5, "proposal"),
        ("a", 3, "proposal"),
        ("a", 2, "proposal"),
        ("a", 4, "proposal"),
    ]
    chosen = np.array([True] * 4 + [False])
    rows = study.compress(names, chosen)
    assert rows == {"a": [2, 2, 5, 1], "q": [5, 1]}
    unpacked = study.expand(rows)
    assert study.stable_digest(unpacked) == study.stable_digest(
        dict(reversed(list(unpacked.items())))
    )
    assert np.array_equal(study.ridge.resolve(unpacked, names, ~chosen), chosen)
    for altered in ({"a": [2, 4]}, {"a": [2, 5]}, {"b": [2, 1]}):
        with pytest.raises(ValueError, match="row"):
            study.ridge.resolve(study.expand(altered), names, ~chosen)
    for bad in (
        [],
        [1],
        [True, 1],
        [1, 1.0],
        [1, -1],
        [-1, 1],
        [1, 0],
        [1, 1000000],
        [1, 2, 2, 3],
        [1, 2, 3, 1],
        [8, 1, 1, 3],
    ):
        with pytest.raises(ValueError, match="run"):
            study.expand({"p": bad})


def test_private_receipts_are_immutable(tmp_path):
    dest = tmp_path / "one" / "test.bin"
    study.save(dest, b"baseline")
    study.save(dest, b"baseline")
    with pytest.raises(ValueError, match="earlier"):
        study.save(dest, b"trial")
    assert dest.read_bytes() == b"baseline"


def test_profile_and_behind_eye_rejection():
    opaque = np.zeros((100, 100), bool)
    opaque[:, 40:60] = True
    opaque[:50, 45:55] = False
    assert np.allclose(proof.widths(opaque)[:4], [0.4, 0.4, 0.2, 0.5])
    with pytest.raises(ValueError, match="profile"):
        proof.widths(~np.ones((10, 10), bool))
    axis = np.r_[np.zeros(3), np.eye(3).flatten(), [1, 0.6]]
    assert proof.scoped(np.array([[1, 0, 0], [5, 1, 1]]), axis)
    assert not proof.scoped(np.array([[-1, 0, 0], [0, 1, 1]]), axis)
    with pytest.raises(ValueError, match="Clip"):
        proof.scoped(np.array([[-1, 0, 0], [5, 1, 1]]), axis)


@pytest.mark.skipif(
    not (study.HOME / "receipt.json").exists(), reason="Private Sprays study"
)
def test_local_packet_reproduced_and_guarded():
    data = study.prior.registration()
    roots, names, held, _, _, central = data
    selected, summary = study.choose(data, cached=True)
    receipt = json.loads(study.kit.checked(study.HOME / "receipt.json", road.SUMMARY))
    assert summary == receipt["selection"]
    assert not np.any(selected & (held | central | study.frozen(names)))
    assert int((central | selected).sum()) == 14692
    assert all(names[i][2] == "proposal" for i in np.flatnonzero(selected))
    assert study.count(selected, roots) == [4383, 3444]
    packed, packet, doc = study.publish_data(data, selected)
    assert packet == receipt["packet"] and study.kit.sha(packed) == packet["file"][:-4]
    assert doc["classes"] == [4383, 3444]
    assert study.kit.sha(zlib.decompress(packed)) == road.RANGES
    assert "if(chosen.Count!=14692)" in road.instrument("reader")

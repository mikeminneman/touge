import hashlib

import numpy as np
import pytest

from integrations import sky_tufts_bench as bench


def test_surface_contact_on_both_sides_of_shared_edge_and_reject_holes():
    plates = np.array(
        [
            [[0.0, 0.0, 0.0], [1.0, 0.0, 1.0], [1.0, 1.0, 1.0]],
            [[0.0, 0.0, 0.0], [1.0, 1.0, 1.0], [0.0, 1.0, 0.0]],
        ]
    )
    sample = bench.sampler(plates)
    assert np.allclose(sample([[0.5, 0.5], [0.4, 0.3], [0.4, 0.7]]), [0.5, 0.4, 0.4])
    with pytest.raises(ValueError, match="Unsupported"):
        sample([[1.01, 0.5]])
    plates[1, :, 2] += 0.03
    with pytest.raises(ValueError, match="ambiguous"):
        bench.sampler(plates)([[0.5, 0.5]])


def test_buried_contacts_exposed_feet_and_buried_tip_are_distinct():
    rows = np.zeros(3, dtype=bench.wind.INSTANCE)
    rows["q"][:, 3] = 32767
    rows["size"][:] = 1
    rows["xyz"][:, 2] = [0.0, 0.12, -0.3]
    points = np.array([[0.0, 0.0, -0.04], [0.1, 0.1, 0.15]])
    data = bench.contacts(
        lambda xy: np.zeros(len(xy)), points, rows, np.array([5, 8, 13])
    )
    assert data["base_flags"] == [8] and data["no_tip"] == [13]
    assert data["below_m"] == pytest.approx(-0.08)


def test_deny_extra_shifts_stale_seed_horizontal_move_and_unknown_output():
    doc = {
        "version": 1,
        "frame": "local",
        "mesh": "registered",
        "control": "id",
        "stride": 36,
        "layer": "proposal",
        "cell": [25, -66],
        "file": "test.bin",
        "count": 10505,
    }
    meta = {"id": "id", "frame": "local", "mesh": "registered"}
    record = {"xy": [25, -66], "file": "test.bin", "n": 10505}
    rows = np.zeros(10505, dtype=bench.wind.INSTANCE)
    rows["model"] = 26
    rows["seed"] = np.arange(10505)
    raw = rows.tobytes()
    doc["raw_sha256"] = hashlib.sha256(raw).hexdigest()
    doc["rows"] = [
        {"row": i, "seed": i, "x": 0.0, "y": 0.0, "model": 26, "old": 0.0, "z": -0.125}
        for i in bench.ROWS
    ]
    rows["xyz"][bench.ROWS, 2] = -0.125
    doc["patched_sha256"] = hashlib.sha256(rows.tobytes()).hexdigest()
    _, changed = bench.attributes(meta, record, raw, doc)
    assert np.all(changed["xyz"][:, 2] == -0.125)
    with pytest.raises(ValueError, match="rows"):
        bench.attributes(meta, record, raw, doc, terrace=True)
    for edit in [
        {"row": 9414},
        {"seed": 9525},
        {"x": 0.1},
        {"z": 0.05},
        {"z": -0.15},
    ]:
        bad = {**doc, "rows": [{**doc["rows"][0], **edit}, *doc["rows"][1:]]}
        with pytest.raises(ValueError):
            bench.attributes(meta, record, raw, bad)


def test_extended_proof_has_separate_pins_and_leaves_stationary_rows():
    assert bench.TERRACE != bench.INDEX
    assert len(bench.EXTENDED) == 39 and len(bench.ROWS) == 30
    assert set(bench.EXTENDED) - set(bench.ROWS) == {*range(9314, 9321), 9322, 9440}
    assert set(bench.EXTENDED).isdisjoint({9321, 9414, 9478, 9525})

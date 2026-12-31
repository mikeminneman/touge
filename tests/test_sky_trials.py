"""Exercise a small synthetic two-material cell with a wall at the join."""

import copy
import hashlib
import struct
import zlib

import pytest

from scripts import sky_trials as trial


def example():
    def part(slot, x):
        return struct.pack("<3f3bBff4BI", x, 0, 0, 1, 0, 0, slot, 0, 1, 0, 0, 0, 0, 0)

    base = b"".join(part(slot, 0) for slot in (2, 30, 32, 33))
    new = b"".join(part(slot, float(slot != 2)) for slot in (2, 30, 32, 33))
    doc = {
        "id": "0_-10",
        "box": [0, 0, 0, 2, 2, 2],
        "parts": [[slot, 1, 1, 0, 0, 0, 0, 0, 0] for slot in (2, 30, 32, 33)],
    }
    update = copy.deepcopy(doc)
    for part in update["parts"][1:]:
        part[3] = part[6] = 1
    return doc, update, base, new


def test_registration_checks_indices_payload_bounds_and_completeness():
    trial.verify_plinth(*example())
    for index in [0, 31, 32 + 15, 32 + 17, 32 + 24, 32 + 28]:
        doc, update, base, new = example()
        data = bytearray(new)
        data[index] ^= 1
        with pytest.raises(ValueError):
            trial.verify_plinth(doc, update, base, bytes(data))
    for index in (0, 1, 2, 3, 4):
        doc, update, base, new = example()
        update["parts"][1][index] += 1
        with pytest.raises(ValueError):
            trial.verify_plinth(doc, update, base, new)


def test_change_cannot_move_to_another_cell_or_leave_a_partial_tail():
    doc, update, base, new = example()
    with pytest.raises(ValueError):
        trial.verify_plinth(doc, {**update, "id": "-1_-10"}, base, new)
    with pytest.raises(ValueError):
        trial.verify_plinth(doc, update, base, new + b" ")


def test_decode_checks_pinned_file_and_lengths(tmp_path):
    packet = zlib.compress(b"test")
    name = hashlib.sha256(packet).hexdigest() + ".bin"
    (tmp_path / name).write_bytes(packet)
    row = {"file": name, "compressed": True, "bytes": len(packet), "size": 4}
    assert trial.unpacked(tmp_path, row) == b"test"
    for delta in ({"file": "../file.bin"}, {"size": 2}, {"bytes": 4}):
        with pytest.raises(ValueError):
            trial.unpacked(tmp_path, {**row, **delta})


def test_crest_partitions_rounded_positions_and_preserves_the_control():
    # E just below 128 rounds to 128, S just above 128 rounds to 128.
    kinds = ["04"] + ["11"] * 46 + ["12"] * 6 + ["14"]
    trees = [
        [
            f"crest-{n}",
            f"acrmg_decor_silverbirch{k}",
            127.999999,
            914,
            128.000001,
            0,
            0,
            0,
            1,
            1,
            1,
            1,
            4.5,
            10,
            "tree",
            "fuji-crest",
        ]
        for n, k in enumerate(kinds)
    ]
    snapshot = copy.deepcopy(trees)
    raw = trial.crest_cells(trees)
    assert list(raw) == [(1, -1)]
    assert len(raw[(1, -1)]) == 54
    assert all(len(p) == 36 for p in raw[(1, -1)])
    assert snapshot == trees
    for index, value in [
        (0, "crest-1"),
        (1, trees[1][1]),
        (14, "shrub"),
        (15, "other"),
    ]:
        bad = copy.deepcopy(trees)
        bad[0][index] = value
        with pytest.raises(ValueError):
            trial.crest_cells(bad)
    with pytest.raises(ValueError):
        trial.crest_cells(trees[1:])


def test_plinth_controls_remain_fixed_when_inspecting_the_toe():
    base, _, raw, _ = example()
    # One soil vertex and two wall vertices. Let the soil height recede.
    base["parts"][0][0] = 1
    trial_doc = copy.deepcopy(base)
    trial_doc["parts"][0][5] = trial_doc["parts"][0][8] = -0.25
    data = bytearray(raw)
    struct.pack_into("<f", data, 8, -0.25)
    trial.verify_toe(base, trial_doc, raw, data, {1})
    for offset in (0, 4, 15, 17, 28, 40):
        bad = bytearray(data)
        bad[offset] ^= 1
        with pytest.raises(ValueError):
            trial.verify_toe(base, trial_doc, raw, bad, {1})
    with pytest.raises(ValueError):
        trial.verify_toe(base, trial_doc, raw, data, {1, 12})
    with pytest.raises(ValueError):
        trial.verify_toe(trial_doc, base, data, raw, {1})


def test_stone_transaction_requires_both_disputed_streams_and_equal_road():
    fixed = [[slot, 1, 3] for slot in (1, 2, 3, 5, 6, 11, 12, 13)]
    common = bytes(40 * len(fixed))
    before = common + bytes(28 * (1568 + 768) + 4 * 3504)
    after = common + bytes(28 * 19866) + struct.pack("<19866I", *range(19866))
    base = {
        "id": "25_-66",
        "box": [0] * 6,
        "parts": [*fixed, [31, 1568, 2352], [34, 768, 1152]],
    }
    changed = {**base, "parts": [*fixed, [30, 19866, 19866, *([0] * 6)]]}
    trial.verify_stone(before, after, base, changed)
    for offset in (0, 28, 100, len(common), len(after) - 1):
        bad = bytearray(after)
        bad[offset] ^= 1
        with pytest.raises(ValueError):
            trial.verify_stone(before, bad, base, changed)
    with pytest.raises(ValueError):
        trial.verify_stone(
            before, after, {**base, "parts": base["parts"][:-1]}, changed
        )


@pytest.mark.parametrize("terrace", [False, True])
def test_bench_accepts_only_named_vertical_changes_in_registered_order(terrace):
    accepted = (
        sorted((*trial.BENCH_ROWS, *trial.TERRACE_EXTRA))
        if terrace
        else trial.BENCH_ROWS
    )
    raw = bytearray(10505 * 36)
    rows = []
    for i in accepted:
        struct.pack_into("<fff", raw, i * 36, 3319, -8411, 3)
        struct.pack_into("<BxI", raw, i * 36 + 30, 26, i * 17)
        rows.append(
            {
                "row": i,
                "x": 3319,
                "y": -8411,
                "old": 3,
                "model": 26,
                "seed": i * 17,
                "z": 2.75,
            }
        )
    updated = raw.copy()
    for i in accepted:
        struct.pack_into("<f", updated, i * 36 + 8, 2.75)
    doc = {
        "version": 1,
        "layer": "proposal",
        "cell": [25, -66],
        "file": trial.BENCH_PLANTS,
        "stride": 36,
        "count": 10505,
        "rows": rows,
        "raw_sha256": hashlib.sha256(raw).hexdigest(),
        "patched_sha256": hashlib.sha256(updated).hexdigest(),
    }

    def verify(moves):
        trial.verify_bench_roots(moves, raw, terrace=terrace)

    verify(doc)
    with pytest.raises(ValueError):
        trial.verify_bench_roots(doc, raw, terrace=not terrace)
    for key, value in (
        ("row", 7335),
        ("seed", 0),
        ("model", 28),
        ("old", 4),
        ("z", 1.5),
        ("x", 3318),
        ("y", 0),
    ):
        bad = copy.deepcopy(doc)
        bad["rows"][0][key] = value
        with pytest.raises(ValueError):
            verify(bad)
    with pytest.raises(ValueError):
        verify({**doc, "rows": rows[1:]})
    with pytest.raises(ValueError):
        verify({**doc, "patched_sha256": doc["raw_sha256"]})
    assert hashlib.sha256(raw).hexdigest() == doc["raw_sha256"]


def test_rubble_draw_reader_checks_material_bounds_and_complete_indices():
    vertex = struct.pack("<3f3bBff4B", 2, 3, 4, 1, 0, 0, 30, 0, 1, 0, 0, 0, 0)
    raw = vertex + struct.pack("<3I", 0, 0, 0)
    cell = {"parts": [[30, 1, 3, 2, 3, 4, 2, 3, 4]]}
    assert [k for k, *_ in trial._draws(raw, cell)] == [30]
    for changed in (
        raw + b"!",
        raw[:-4] + struct.pack("<I", 1),
        raw[:15] + bytes([1]) + raw[16:],
    ):
        with pytest.raises(ValueError):
            list(trial._draws(changed, cell))
    cell["parts"][0][-1] = 7
    with pytest.raises(ValueError):
        list(trial._draws(raw, cell))


def test_start_mats_require_both_disjoint_sweep_proofs_and_keep_legacy_hold():
    rows = [
        [
            f"hollow-{n}",
            "touge_mat_skirt",
            -180,
            925,
            216,
            0,
            0,
            0,
            1,
            0.15,
            0.5,
            0.16,
            0.14,
            0.12,
            "grass",
            "mow",
        ]
        for n in range(33)
    ]
    proofs = [
        {
            "id": r[0],
            "status": "separate preview only",
            "ordinary_guard": False,
            "approach_sweep_margin_m": [0.1, 0.01],
            "bound_top_m": 0.13,
        }
        for r in rows
    ]
    cells = trial.hollow_cells(rows, proofs)
    assert list(cells) == [(-2, -2)]
    assert all(raw[30:32] == bytes((26, 0)) for raw in cells[(-2, -2)])
    for override in (
        {"status": "approved"},
        {"id": "hollow-999"},
        {"ordinary_guard": True},
        {"bound_top_m": 0.1401},
        {"approach_sweep_margin_m": [0.05]},
        {"approach_sweep_margin_m": [0.03, 0.0]},
        {"approach_sweep_margin_m": [-0.01, 0.1]},
    ):
        bad = copy.deepcopy(proofs)
        bad[3].update(override)
        with pytest.raises(ValueError):
            trial.hollow_cells(rows, bad)
    with pytest.raises(ValueError):
        trial.hollow_cells(rows[1:], proofs)

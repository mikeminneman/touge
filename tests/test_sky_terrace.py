"""Conservative admission tests for the combined Terrace preview."""

from copy import deepcopy

import numpy as np
import pytest

from integrations import sky_bench_mats as mats
from integrations import sky_civil_edge_source as src
from integrations import sky_terrace as terrace
from integrations import sky_terrace_fit as fit
from integrations import sky_terrace_packet as packet
from integrations import sky_terrace_ridges as ridges


def fixture():
    r = (2.0, -4.0, 1.0, 0, 0, 0, 32767, 1.0, 1.0, 1.0, 0.7, 0.1, 26, 28, 411)
    raw = mats.INSTANCE.pack(*r) * 10505

    def rows(ids):
        return [
            {
                "row": i,
                "x": 2.0,
                "y": -4.0,
                "old": 1.0,
                "z": 0.875,
                "model": 26,
                "seed": 411,
            }
            for i in ids
        ]

    prior = {"raw_sha256": mats.digest(raw), "rows": rows(mats.ROWS)}
    prior["patched_sha256"] = mats.digest(mats.patch(raw, prior["rows"]))
    return raw, prior, rows(packet.ROWS)


def test_previous_overlay_fixed_and_exclusive():
    raw, old, rows = fixture()
    copy = deepcopy(old)
    result = packet.pair(raw, old, rows)
    assert old == copy
    assert len(result["rows"]) == 39
    assert [r for r in result["rows"] if r["row"] in mats.ROWS] == old["rows"]
    removed = [r for r in result["rows"] if r["row"] in (9321, 9482, 9525)]
    assert removed == []
    check = bytearray(mats.patch(raw, old["rows"]))
    for row in packet.ROWS:
        check[row * 36 + 8 : row * 36 + 12] = np.float32(0.875).tobytes()
    assert result["patched_sha256"] == mats.digest(check)


@pytest.mark.parametrize(
    "tamper",
    [
        "stale",
        "raw",
        "alias",
        "change",
        "large",
        "badrow",
        "missing",
        "seed",
        "x",
        "old",
        "model",
    ],
)
def test_reject_stale_parent_or_western_overlay(tamper):
    raw, old, moves = fixture()
    if tamper == "stale":
        old["rows"][0]["z"] = 0.75
    elif tamper == "raw":
        raw = bytes([0, 1]) + raw[2:]
    elif tamper == "alias":
        moves[0]["row"] = mats.ROWS[0]
    elif tamper == "change":
        moves[0]["z"] = 1.25
    elif tamper == "large":
        moves[0]["z"] = 0.125
    elif tamper == "badrow":
        moves[0]["row"] = 9321
    elif tamper == "missing":
        moves.pop()
    else:
        moves[0][tamper] += 1
    with pytest.raises(ValueError):
        packet.pair(raw, old, moves)


def test_reject_moved_or_split_marker_triangle():
    tri = np.array([[[0.0, 0.0, 1.0], [0.0, 1.0, 1.0], [1.0, 0.0, 1.0]]])
    terrace.marker_lock([0], tri, tri, np.array([0]))
    changed = tri.copy()
    changed[0, 1, 2] += 0.00001
    with pytest.raises(ValueError, match="Delineator"):
        terrace.marker_lock([0], tri, changed, np.array([0]))
    with pytest.raises(ValueError, match="Delineator"):
        terrace.marker_lock([0], tri, tri.repeat(2, axis=0), np.array([0, 0]))


def test_stale_grid_rejected_before_parent_indices():
    with pytest.raises(ValueError, match="Stale terrace"):
        fit.protected(np.zeros((3, 3, 3)), np.ones(3), {})


def test_eastern_comparison_rejects_changed_order():
    before = np.arange(18).reshape(2, 3, 3)
    with pytest.raises(ValueError, match="Changed eastern bench"):
        ridges.analyse(None, None, before, before[::-1], None)


def test_missing_survey():
    p = np.array([[0.0, 0.0, 0.0], [10.0, 0.0, 0.0], [18.0, 0.0, 0.0]])
    with pytest.raises(ValueError, match="shelf"):
        fit.reference(p, np.array([[2.0, -0.27, 0.2, 90]]), 10.0)


@pytest.mark.parametrize("slot", [1, 12, 13, 30, 3])
def test_retained_uv_and_object_bytes(slot):
    q = np.zeros(3, src.gv.VERTEX)
    q["slot"] = slot
    data = q.tobytes() + np.arange(3, dtype="<u4").tobytes()
    meta = {"id": "25_-66", "box": [], "parts": [[slot, 3, 3]]}
    f = np.array([[0, 1, 2]])
    unchanged = (
        np.zeros((1, 3, 3)),
        np.array([slot]),
        np.zeros((3, 3)),
        f,
        np.array([0]),
        np.array([False]),
    )
    packet.verify(meta, data, meta, data, *unchanged)
    altered = bytearray(data)
    altered[17] = 11
    with pytest.raises(ValueError, match="protected|masonry"):
        packet.verify(meta, data, meta, altered, *unchanged)

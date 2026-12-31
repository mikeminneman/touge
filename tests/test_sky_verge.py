"""Synthetic evidence, slot, buffer and sampling failures for the private verge option."""

import copy
import hashlib
import zlib

import numpy as np
import pytest
import shapely as sh

from integrations import sky_verge as verge
from integrations import sky_verge_camera as cam
from integrations import sky_verge_check as check
from integrations import sky_verge_survey as src


def test_raster_respects_padded_edges_and_a_gap():
    cells = np.ones((20, 32), bool)
    keep = cells.copy()
    keep[:, 15] = False
    keep[:3, :3] = False
    keep[0, 0] = True
    q = verge.strength(keep.ravel(), cells, np.ones(cells.sum())).reshape(cells.shape)
    assert q[0, 0] == 0 and q[:, 15].sum() == 0
    assert 0 < q[10, 14] < q[10, 10] <= 127


def test_atlas_excludes_padding_and_rejects_bad_origin_of_subtile():
    maps = {
        "nagao": np.array([[15, 69, 91], [195, 254, 32]], "u1"),
        "hakone": np.array([[12, 13]], "u1"),
    }
    a, offs = verge.atlas(maps)
    assert a.shape == (3, 4)
    assert a[2].tolist() == [12, 13, 0, 0]
    meta = {"origin": [-1, -4], "axis": [[1.0, 0.0], [0.0, 1.0]], "codes": ["x"]}
    # Synthetic points, no private stage package.
    records = {
        name: (
            {
                **meta,
                "origin": np.asarray(meta["origin"]),
                "axis": np.asarray(meta["axis"]),
                "valid": m > 0,
                "codes": np.array(["x"]),
            },
            m,
        )
        for name, m in maps.items()
    }
    doc = verge.manifest(a, offs, records)
    tiles = check.unpack(doc, a.tobytes())
    assert all(np.array_equal(tiles[name], m) for name, m in maps.items())
    broken = copy.deepcopy(doc)
    broken["stations"]["hakone"]["offset_px"] = [0, 1]
    with pytest.raises(ValueError, match="Overlapping"):
        check.unpack(broken, a.tobytes())
    with pytest.raises(ValueError, match="R8"):
        check.unpack(doc, a[::-1].tobytes())
    bad = a.copy()
    bad[0, -1] = 47
    broken = copy.deepcopy(doc)
    broken["sha256"] = hashlib.sha256(bad.tobytes()).hexdigest()
    with pytest.raises(ValueError, match="padding"):
        check.unpack(broken, bad.tobytes())
    broken = copy.deepcopy(doc)
    broken["nagao_warning"] = ""
    with pytest.raises(ValueError, match="warning"):
        check.unpack(broken, a.tobytes())


def test_flat_ground_and_colour_alone_do_not_authorise_tips():
    v = np.zeros((5, 8))
    v[:, -1] = [1, 12, 13, 1, 1]
    lp = np.tile([0.17, 19, 4, 1.0, 0.0, 0.0, 0.0, 0.025, 6, 8], (5, 1))
    lp[0, -2:] = 0
    lp[3, 6] = 0.18
    lp[4, 2] = 2
    data = {"lp": lp, "plane": v, "rgb": np.tile([120, 108, 69], (5, 1))}
    ok, green, neutral = verge.evidence(data)
    assert ok.tolist() == [True, True, False, False, False]
    assert not green[0] and neutral[0]
    assert green[1]


@pytest.mark.parametrize(
    "key,value", [("near", 4.12), ("sight", 0.12), ("timed", 27.2), ("timed", 54.99)]
)
def test_no_inward_bleed_at_hollow_or_timing_boundary(key, value):
    d = {
        k: np.array([float(v), float(v)])
        for k, v in (("timed", 11), ("near", 6), ("sight", 0.7))
    }
    d[key][1] = value
    assert verge.warning_clear(d).tolist() == [True, False]


def test_clipped_stall_and_event_reserve_override_turnout():
    index = {
        "turnout": sh.STRtree([sh.box(-1, -1, 6, 1)]),
        "event": sh.STRtree([sh.Point(0, 0)]),
        "apron": sh.STRtree([sh.box(3.4, -1, 4.5, 1)]),
    }
    p = np.array([[2.05, 0.0], [2.15, 0.0], [3.35, 0.0], [3.7, 0.0], [5.1, 0.0]])
    uv = p.copy()
    uv[-1] = [25.0, 4.3]
    blocked, held = verge.restrictions("hakone", {"xy": p, "uv": uv}, index)
    assert blocked.tolist() == [True, False, True, True, True]
    assert held.all()


def test_displayed_height_and_material_never_interpolate_over_a_seam():
    plane = np.array(
        [[[0.0, 0.0, 1.0, 2.0], [1.0, 0.0, 3.0, 2.0], [0.0, 1.0, 4.0, 2.0]]]
    )
    p = np.array([[0.3, 0.2], [0.4, 0.6], [0.8, 0.9]])
    out = src.interpolate(p, plane)
    assert out[0].tolist() == pytest.approx([2.0, 3.0, 2.2, 2.0])
    assert np.isnan(out[1:]).all()
    overlap = src.interpolate(p, np.concatenate((plane, plane)))
    assert np.isnan(overlap).all()


def test_colour_lookup_resolves_neighbouring_pages(monkeypatch):
    a, b = np.zeros((2, 2, 3), "u1"), np.zeros((2, 2, 3), "u1")
    a[:, -1, 0] = 180
    b[:, 0, 0] = 60
    doc = {
        "n": 2,
        "cell": 1,
        "cells": [{"xy": [-1, 0], "arr": a}, {"xy": [0, 0], "arr": b}],
    }
    monkeypatch.setattr(src, "packet", lambda r: r["arr"].tobytes())
    result = src.field_values(
        doc, np.array([[-0.25, 0.5], [0, 0.5], [0.25, 0.5], [0.5, 2.0]])
    )
    assert (result[:, 0] * 255).tolist() == pytest.approx([180.0, 120.0, 60.0, 0.0])


def test_capture_resolves_front_face_and_negative_depth():
    triangle = np.array([[0.0, 0.0, 1.0], [0.0, 2.0, 1.0], [2.0, 0.0, 1.0]])
    z, slot = cam.screen_hits(
        np.array([triangle * 3, triangle, -triangle]),
        np.array([1, 2, 3]),
        np.array([[0.5, 0.5], [1.5, 1.5]]),
    )
    assert z.tolist() == [1.0, 0.0] and slot.tolist() == [2, -1]


def test_texture_never_wraps_or_draws_on_nonterrain():
    d = {"origin": np.array([3.0, -14.0]), "valid": np.ones((2, 2), bool)}
    view = {
        "world": np.array(
            [
                [3.05, -13.85, 0],
                [3.15, -13.95, 0],
                [3.15, -13.95, 0],
                [2.99, -14, 0],
                [3.21, -14, 0],
                [3.05, -13.89, 0],
            ]
        ),
        "slot": np.array([1, 12, 2, 1, 1, 1]),
        "size": [3, 2],
        "depth": np.array([2, 2, 2, 2, 2, 64]),
    }
    assert cam.gather(view, d)[0].tolist() == [2, 1, -1, -1, -1, -1]


def test_packet_integrity_and_no_overwrite(tmp_path):
    blob = b"unchanged"
    packet = zlib.compress(blob)
    filename = hashlib.sha256(packet).hexdigest() + ".bin"
    item = {
        "file": filename,
        "compressed": True,
        "size": len(blob),
        "bytes": len(packet),
    }
    (tmp_path / filename).write_bytes(packet)
    assert src.packet(item, tmp_path) == blob
    (tmp_path / filename).write_bytes(packet[::-1])
    with pytest.raises(ValueError, match="Changed"):
        src.packet(item, tmp_path)
    (tmp_path / "verge.json").write_bytes(blob)
    with pytest.raises(ValueError, match="Refusing"):
        verge.write(tmp_path)
    assert (tmp_path / "verge.json").read_bytes() == blob

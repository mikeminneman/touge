"""Nagao shape protections with synthetic rows and the original procedural models."""

import json
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def lab(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import growth_hedges
    from integrations import sky_bamboo_sector as s

    data = {
        f"{name}/grass-{lod}.json": json.dumps(growth_hedges.model(name, lod)).encode()
        for name in s.kit.PLANTS
        for lod in range(3)
    }
    data.update({"color.dds": b"colour", "normal.dds": b"normal"})
    monkeypatch.setattr(s.kit, "source", lambda: data.copy())
    return s


@pytest.mark.parametrize("name", ["Bamboo", "Coppice"])
def test_pair(lab, name):
    orig = lab.kit.baseline(lab.kit.source(), name)
    shape = lab.shape(name, orig)
    assert lab.shape(name, orig) == shape
    assert np.array_equal(lab.supports(orig), lab.supports(shape))
    assert len(lab.supports(shape)) == 120
    assert [len(m["indices"]) for m in shape] == [432, 168, 48]
    # Reuse the same shoots across the three distances, including their knee.
    dense = lab.kit.arrays(shape[0])[0].reshape(24, 4, 2, 3)
    mid = lab.kit.arrays(shape[1])[0].reshape(14, 3, 2, 3)
    far = lab.kit.arrays(shape[2])[0].reshape(4, 3, 2, 3)
    assert np.array_equal(mid, dense[:14, [0, 1, 3]])
    assert np.array_equal(far, mid[list(lab.kit.FAR[name])])
    assert np.ptp(mid[:, 2, :, 2].mean(1)) > 0.75


def test_all_textures_unchanged(lab):
    source = lab.kit.source()
    art = lab.variant()
    files = lab.bundle(art)
    assert files.keys() == source.keys() | {"hashes.json"}
    assert json.loads(files["hashes.json"]) == {
        k: lab.kit.sha(files[k]) for k in source
    }
    assert {k for k in source if files[k] == source[k]} == {"color.dds", "normal.dds"}
    art["Bamboo"][2]["pos"][0][1] += 0.01
    with pytest.raises(ValueError, match="buried"):
        lab.bundle(art)


@pytest.mark.parametrize("excess", [[1.01, 0, 1], [0, 0, 2.1], [0, 0, -0.19]])
def test_wider_or_shifted_fails_even_within_packet(lab, excess):
    old = np.array([[1, 0, 0], [0, 0, 2], [0, 0, -0.15]])
    new = np.vstack([old, excess])
    rows = np.zeros(1, dtype=lab.guard.DTYPE)
    rows["height"] = 3
    rows["radius"] = 2
    with pytest.raises(ValueError, match="volume"):
        lab.audit(new, old, rows, np.eye(3)[None])


def test_missing_or_shifted_packet(lab, monkeypatch):
    records = []
    for i in range(721):
        form = "bamboo" if i < 335 else "coppice" if i < 511 else None
        model = "touge_hedge_" + form if form else "touge_mat_skirt"
        records.append(
            [
                f"sector-a-{i}",
                model,
                i,
                1022,
                0,
                0,
                0,
                0,
                1,
                1,
                1,
                1,
                2,
                3,
                "shrub" if form else "grass",
                "hedge" if form else "mow",
            ]
        )
    lines = b"\n".join(json.dumps(row).encode() for row in records)
    packed = b"".join(lab.encode_patch(p) for p in reversed(records))
    monkeypatch.setattr(lab.kit, "checked", lambda path, pin: lines)

    def get(meta):
        assert meta["file"] == lab.PACK
        return packed

    monkeypatch.setattr(lab.guard, "packet", get)
    assert lab.inputs()[0] == records[::-1]
    packed = packed[:-36] + packed[:36]
    with pytest.raises(ValueError, match="sector rows"):
        lab.inputs()


def test_rectified_crop_and_lod(lab):
    from integrations import sky_bamboo_sector_proof as p

    axis = np.array([0.0, 0, 0, 0, 1, 0, 1, 0, 0, 0, 0, 1, 1, 552 / 982])
    rows = np.zeros(5, dtype=lab.guard.DTYPE)
    rows["xyz"][:, 1] = [7, 17, 40, -7, 66]
    rows["radius"] = 1
    rows["height"] = 2
    rows["scale"] = 1
    ok, lod = p.selection(rows, axis, (400, 235, 540, 290))
    assert lod.tolist() == [0, 1, 2]
    assert np.array_equal(p.project(ok["xyz"], axis)[:, :2], [[491, 276]] * 3)

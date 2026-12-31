"""Preview-only tests, including an optional run on the original private kit."""

import json
import struct
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def botany(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import growth_botany

    return growth_botany


@pytest.fixture
def sample():
    # A synthetic green/cream endpoint pair and deliberately mixed alpha codes.
    buf = bytearray(128)
    buf[:4] = b"DDS "
    struct.pack_into("<I", buf, 4, 124)
    struct.pack_into("<II", buf, 12, 1024, 1024)
    struct.pack_into("<I", buf, 28, 11)
    buf[84:88] = b"DXT5"
    block = struct.pack(
        "<QHHI",
        0x05123456789ACEFF,
        (24 << 11) | (42 << 5) | 16,
        (8 << 11) | (22 << 5) | 5,
        0xABCDEF01,
    )
    return bytes(buf) + block * ((1398256 - 128) // 16)


@pytest.mark.parametrize("slot", ("textures.color", "hedges.maps.color"))
def test_deterministic_complete_chain_and_exclusions(botany, monkeypatch, sample, slot):
    monkeypatch.setitem(botany.SOURCES, slot, botany.digest(sample))
    result = botany.grade(sample, slot)
    assert result == botany.grade(sample, slot)
    assert result[:128] == sample[:128]
    counts = botany.verify(sample, result, slot)
    assert len(counts) == 11 and counts[1024] > 0
    for (n, a), (_, b) in zip(
        botany.levels(sample), botany.levels(result), strict=True
    ):
        assert np.array_equal(a[:, :, :8], b[:, :, :8])
        assert np.array_equal(a[:, :, 12:], b[:, :, 12:])
        half = len(a) // 2
        if n <= 16:
            assert np.array_equal(a, b)
        elif slot == "textures.color":
            assert np.array_equal(a[:half], b[:half])
            assert np.array_equal(a[:, half:], b[:, half:])
            assert np.array_equal(a[3 * len(a) // 4 :], b[3 * len(a) // 4 :])
        else:
            assert np.array_equal(a[half:], b[half:])


@pytest.mark.parametrize(
    "offset,reason",
    [
        (4, "header"),
        (130, "alpha"),
        (-16, "alpha"),
        (-1, "selectors"),
        (136, "Outside"),
        (-8, "Outside"),
    ],
)
def test_tamper_rejected(botany, sample, offset, reason):
    damaged = bytearray(sample)
    damaged[offset] ^= 1
    with pytest.raises(ValueError, match=reason):
        botany.verify(sample, damaged, "textures.color")


def test_source_guard(botany, sample):
    with pytest.raises(ValueError, match="Unrecognised"):
        botany.grade(sample, "textures.color")
    with pytest.raises(ValueError, match="Unrecognised"):
        botany.grade(sample, "normals")
    for bad in (
        sample[:-16],
        sample + b"!",
        sample[:84] + b"DXT1" + sample[88:],
        sample[:28] + bytes(4) + sample[32:],
    ):
        with pytest.raises(ValueError, match="BC3"):
            list(botany.levels(bad))


def test_local_pinned_artwork(botany, monkeypatch, tmp_path):
    if not botany.V7.exists() or any(
        not (botany.PUBLIC / (name + ".dds")).exists()
        for name in botany.SOURCES.values()
    ):
        pytest.skip("Local-only V7 artwork unavailable")
    monkeypatch.setattr(botany, "PREVIEW", tmp_path)
    botany.main()
    report = json.loads((tmp_path / "botany.json").read_bytes())["slots"]
    heads = report["textures.color"]["samples"]
    assert (
        heads["higher"]["trial"]["median_rgb"][2]
        > heads["higher"]["v7"]["median_rgb"][2]
    )
    assert (
        heads["lower"]["trial"]["median_rgb"][1] < heads["lower"]["v7"]["median_rgb"][1]
    )
    bamboo = report["hedges.maps.color"]["samples"]
    for part in bamboo.values():
        assert abs(part["trial"]["median_luma"] - part["v7"]["median_luma"]) < 1
    assert bamboo["base"]["trial"]["median_green_excess"] < 10
    assert bamboo["crown"]["trial"]["median_green_excess"] > 22
    assert len(list(tmp_path.glob("*.dds"))) == 2
    for row in report.values():
        assert (
            botany.digest((tmp_path / row["trial"]).read_bytes()) + ".dds"
            == row["trial"]
        )


def test_local_flowering_uvs(botany):
    src = botany.ROOT / ".work/reviews/brush/sward/v1/assets"
    if not (src / "Early/grass-0.json").exists():
        pytest.skip("Local sward meshes unavailable")
    for variant in (
        "Cover",
        "Crest",
        "Cut",
        "Early",
        "Field",
        "Fringe",
        "High",
        "Silver",
    ):
        for lod in range(3):
            data = json.loads((src / variant / f"grass-{lod}.json").read_bytes())
            u, v = np.array(data["uv"]).reshape(-1, 2).T
            assert bool(np.any((u < 0.5) & (v > 0.5))) == (
                variant.lower() in botany.FLOWERING
            )

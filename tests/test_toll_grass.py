"""Synthetic checks for the two-parent toll and grass comparison."""

import struct

import pytest

from integrations import toll_grass as trial


def test_limits_output_to_fresh_named_review(monkeypatch, tmp_path):
    monkeypatch.setattr(trial.grass, "WORK", tmp_path)
    monkeypatch.setattr(trial, "ROOT", tmp_path / "sub")
    assert trial._fresh("one") == tmp_path / "sub/one"
    for label in ("one", "../bad", "", r"C:\live", "two/paks"):
        with pytest.raises(ValueError):
            trial._fresh(label)


def test_only_the_expected_five_grass_assets_are_admitted():
    toll = {str(i): (str(i), "hash", "data", 7) for i in range(239)}
    toll.update({k: (k, "hash", "data", 7) for k in ("-", trial.pilot.CELL)})
    plants = {k: (k, "grass", "data", 4) for k in trial.grass.ADDITIONS}
    both = {
        **toll,
        **plants,
        **{k: (k, "new", "data", 9) for k in ("-", trial.pilot.CELL)},
    }
    trial._compare(toll, plants, both)
    for key in ("0", "-", next(iter(plants)), "extra"):
        with pytest.raises(ValueError):
            trial._compare(toll, plants, {**both, key: ("other", "hash", "data", 7)})


def test_original_vegetation_preserved_byte_for_byte():
    before = (
        struct.pack("<18i", 17, *range(1794, 1811)) + b"all prior exports" + b"tail"
    )
    after = (
        struct.pack("<19i", 18, *range(1794, 1811), 1867)
        + b"all prior exports"
        + b"hism"
        + b"tail"
    )
    trial._append(before, after, 0, 0, len(before), len(after), 4)
    for pos in (0, 4, 68, 72, 76, -1):
        drift = bytearray(after)
        drift[pos] ^= 1
        with pytest.raises(ValueError):
            trial._append(before, drift, 0, 0, len(before), len(after), 4)


def test_no_rebinding_old_exports():
    old = [(i, 1, b"old") for i in range(1866)]
    new = (
        old[:1753]
        + [(1753, 5, b"old")]
        + [(i + 4, 1, b"old") for i in range(1754, 1866)]
        + [(1870, 1, b"new")]
    )
    trial._exports(old, new)
    for pos in (882, 1753, 1793):
        wrong = list(new)
        wrong[pos] = (*wrong[pos][:2], b"bad")
        with pytest.raises(ValueError):
            trial._exports(old, wrong)


def test_material_restore_is_scoped_to_two_header_bytes(tmp_path):
    key = "a" * 24
    path = next(iter(trial.grass.MATERIALS)) + ".uasset"
    archive = tmp_path / "archive"
    archive.write_bytes(bytes(25))
    folder = tmp_path / "work"
    (folder / "chunks").mkdir(parents=True)
    converted = folder / "chunks" / key
    before = {path: (key, "old")}
    temporary = {path: (key, "different"), **dict.fromkeys(trial.grass.ADDITIONS)}
    for pos in (19, 20, 21, 22):
        converted.write_bytes(bytes(pos) + b"1" + bytes(24 - pos))
        if pos in {20, 21}:
            trial._restore(before, temporary, folder, lambda _: archive)
            assert converted.read_bytes() == archive.read_bytes()
        else:
            with pytest.raises(ValueError):
                trial._restore(before, temporary, folder, lambda _: archive)


def test_resolve_package_and_public_export():
    label = b"/Game/Example"
    names = (
        struct.pack("<IIQQ", 1, len(label), 0, 0)
        + struct.pack(">H", len(label))
        + label
    )
    header = struct.pack("<QQQ", 123, 56, 2 << 62) + names
    offsets = [0] * 13
    offsets[6:9] = [0, 8, 24]
    offsets[12] = 24
    assert trial._bindings(header, offsets) == [56, ("/Game/Example", 123)]
    with pytest.raises(ValueError):
        trial._bindings(header[:-1], offsets)

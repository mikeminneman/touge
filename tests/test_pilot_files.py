"""Exercise pilot file operations exclusively on pytest's temporary fixtures."""

import hashlib
import json
import types
from pathlib import Path

import pytest


@pytest.fixture
def mock_build(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import pilot_files as pf

    mods = tmp_path / "acr/Content/Paks/~mods"
    mods.mkdir(parents=True)
    (mods.parent / "global.utoc").write_bytes(b"game")
    (mods.parent / "pakchunk0-Windows.pak").write_bytes(b"game")
    (mods / "readme.txt").write_bytes(b"untouched")
    source = tmp_path / "dist"
    source.mkdir()
    for name in pf.FILES:
        (source / name).write_bytes(name.encode())
    return pf, mods, source


def snapshot(path):
    return {p.name: p.read_bytes() for p in path.iterdir()}


@pytest.fixture
def skyline_build(mock_build):
    pf, mods, src = mock_build
    long = src.parent / "skyline"
    long.mkdir()
    for stem in ("zz_touge_s_tougeskylinepilot_P", "zz_touge_registry_P"):
        for ext in (".pak", ".ucas", ".utoc"):
            (long / (stem + ext)).write_bytes(("skyline " + stem + ext).encode())
    return pf, mods, src, long


def test_stage_specific_files_share_one_receipt(skyline_build):
    pf, mods, src, long = skyline_build
    old = snapshot(mods)
    first = pf.pilot("install", mods, source=src)
    assert pf.pilot("install", mods, source=src, stage="pilot") == first
    plan = pf.pilot("install", mods, source=long, stage="skyline")
    assert plan["receipt_sha256"] != first["receipt_sha256"]
    assert snapshot(mods) == old
    hashes = {k: hashlib.sha256(v).hexdigest() for k, v in snapshot(long).items()}
    assert plan["files"] == hashes
    pf.pilot(
        "install",
        mods,
        source=long,
        stage="skyline",
        apply=True,
        expect=plan["receipt_sha256"],
    )
    installed = snapshot(mods)
    assert installed.keys() == old.keys() | hashes.keys() | {".touge-hakone.json"}
    assert json.loads(installed[".touge-hakone.json"])["files"] == hashes
    with pytest.raises(ValueError, match="Conflicting"):
        pf.pilot("remove", mods, apply=True)
    with pytest.raises(ValueError, match="Conflicting"):
        pf.pilot("install", mods, source=src, apply=True)
    with pytest.raises(ValueError, match="differs"):
        pf.pilot(
            "remove", mods, stage="skyline", apply=True, expect=first["receipt_sha256"]
        )
    assert snapshot(mods) == installed
    pf.pilot("remove", mods, stage="skyline", apply=True, expect=plan["receipt_sha256"])
    assert snapshot(mods) == old


def test_no_cross_stage_removal_or_mixed_packages(skyline_build):
    pf, mods, src, long = skyline_build
    with pytest.raises(ValueError, match="Choose pilot or skyline"):
        pf.pilot("install", mods, source=src, stage="../other", apply=True)
    with pytest.raises(ValueError, match="six"):
        pf.pilot("install", mods, source=long, apply=True)
    with pytest.raises(ValueError, match="six"):
        pf.pilot("install", mods, source=src, stage="skyline", apply=True)
    pf.pilot("install", mods, source=src, apply=True)
    before = snapshot(mods)
    with pytest.raises(ValueError, match="Conflicting"):
        pf.pilot("remove", mods, stage="skyline", apply=True)
    with pytest.raises(ValueError, match="Conflicting"):
        pf.pilot("install", mods, source=long, stage="skyline", apply=True)
    assert snapshot(mods) == before


def test_changed_skyline_package_prevents_removal(skyline_build):
    pf, mods, _, long = skyline_build
    pf.pilot("install", mods, source=long, stage="skyline", apply=True)
    (mods / "zz_touge_s_tougeskylinepilot_P.ucas").write_bytes(b"changed")
    before = snapshot(mods)
    with pytest.raises(ValueError, match="changed"):
        pf.pilot("remove", mods, stage="skyline", apply=True)
    assert snapshot(mods) == before


def test_preview_roundtrip_and_receipt(mock_build):
    pf, mods, src = mock_build
    old, originals = snapshot(mods), snapshot(src)
    plan = pf.pilot("install", mods, source=src)
    assert not plan["applied"] and snapshot(mods) == old
    assert len(plan["files"]) == 6
    digest = plan["receipt_sha256"]
    pf.pilot("install", mods, source=src, apply=True, expect=digest)
    assert pf._digest(mods / pf.RECEIPT) == digest
    for name in pf.FILES:
        assert (mods / name).read_bytes() == originals[name]
        assert not (mods / name).samefile(src / name)
    installed = snapshot(mods)
    assert pf.pilot("remove", mods)["receipt_sha256"] == digest
    assert snapshot(mods) == installed
    pf.pilot("remove", mods, apply=True, expect=digest)
    assert snapshot(mods) == old and snapshot(src) == originals
    assert (mods.parent / "global.utoc").read_bytes() == b"game"


@pytest.mark.parametrize(
    "conflict",
    [
        "other.pak",
        "a_registry_P.ucas",
        "other.utoc",
        "registry.json",
        "ZZ_TOUGE_registry_p.PAK",
    ],
)
@pytest.mark.parametrize("root", [False, True])
def test_refuses_registry_and_mod_conflicts(mock_build, conflict, root):
    pf, mods, src = mock_build
    path = (mods.parent if root else mods) / conflict
    path.write_bytes(b"existing")
    before = snapshot(mods)
    with pytest.raises(ValueError, match="Conflicting"):
        pf.pilot("install", mods, source=src, apply=True)
    assert snapshot(mods) == before
    assert path.read_bytes() == b"existing"


@pytest.mark.parametrize("receipt", [False, True])
def test_refuses_altered_installation_without_partial_removal(mock_build, receipt):
    pf, mods, src = mock_build
    pf.pilot("install", mods, source=src, apply=True)
    (mods / (pf.RECEIPT if receipt else pf.FILES[0])).write_bytes(b"changed")
    before = snapshot(mods)
    with pytest.raises(ValueError, match="changed"):
        pf.pilot("remove", mods, apply=True)
    assert snapshot(mods) == before


def test_wrong_digest_or_extra_file_block_install(mock_build):
    pf, mods, src = mock_build
    old = snapshot(mods)
    plan = pf.pilot("install", mods, source=src)
    (src / pf.FILES[0]).write_bytes(b"replacement")
    with pytest.raises(ValueError, match="differs"):
        pf.pilot("install", mods, source=src, expect=plan["receipt_sha256"], apply=True)
    (src / "unrelated.pak").write_bytes(b"wrong")
    with pytest.raises(ValueError, match="six"):
        pf.pilot("install", mods, source=src, apply=True)
    assert snapshot(mods) == old


def test_destination_and_hardlink_guards(mock_build):
    pf, mods, src = mock_build
    for bad in (mods.parent, mods / ".." / mods.name, Path("acr/Content/Paks/~mods")):
        with pytest.raises(ValueError):
            pf.pilot("install", bad, source=src, apply=True)
    alias = src.parent / "alias"
    alias.hardlink_to(src / pf.FILES[0])
    pf.pilot("install", mods, source=src, apply=True)
    assert not (mods / pf.FILES[0]).samefile(alias)
    (src.parent / "installed-alias").hardlink_to(mods / pf.FILES[0])
    with pytest.raises(ValueError, match="regular file"):
        pf.pilot("remove", mods, apply=True)


def test_unmodified_game_without_mods_folder(mock_build):
    pf, mods, src = mock_build
    (mods / "readme.txt").unlink()
    mods.rmdir()
    plan = pf.pilot("install", mods, source=src)
    assert not mods.exists() and plan["created_mods"]
    pf.pilot("install", mods, source=src, apply=True, expect=plan["receipt_sha256"])
    assert mods.exists()
    pf.pilot("remove", mods, apply=True, expect=plan["receipt_sha256"])
    assert not mods.exists()


def test_injected_link_ancestor_is_rejected(mock_build, monkeypatch):
    pf, mods, src = mock_build
    original = pf.Path.lstat

    def linked(path):
        if path == mods.parent:
            return types.SimpleNamespace(
                st_file_attributes=pf.stat.FILE_ATTRIBUTE_REPARSE_POINT,
                st_mode=original(path).st_mode,
            )
        return original(path)

    monkeypatch.setattr(pf.Path, "lstat", linked)
    with pytest.raises(ValueError, match="reparse"):
        pf.pilot("install", mods, source=src, apply=True)


def test_failure_during_publish_rolls_back(mock_build, monkeypatch):
    pf, mods, src = mock_build
    old = snapshot(mods)
    publish = pf._publish

    def fail(a, b):
        if b.name == pf.FILES[2]:
            raise OSError("failed install")
        publish(a, b)

    monkeypatch.setattr(pf, "_publish", fail)
    with pytest.raises(OSError, match="failed install"):
        pf.pilot("install", mods, source=src, apply=True)
    assert snapshot(mods) == old


def test_failure_during_removal_restores_removed_packages(mock_build, monkeypatch):
    pf, mods, src = mock_build
    pf.pilot("install", mods, source=src, apply=True)
    old = snapshot(mods)
    unlink = Path.unlink

    def fail(path, *args, **kwargs):
        if path == mods / pf.FILES[1]:
            raise OSError("failed removal")
        unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fail)
    with pytest.raises(OSError, match="failed removal"):
        pf.pilot("remove", mods, apply=True)
    assert snapshot(mods) == old


def test_exclusive_publish_does_not_replace_a_late_arrival(mock_build, monkeypatch):
    pf, mods, src = mock_build
    publish = pf._publish

    def arrival(a, b):
        if b.name == pf.FILES[1]:
            b.write_bytes(b"different")
        publish(a, b)

    monkeypatch.setattr(pf, "_publish", arrival)
    with pytest.raises(FileExistsError):
        pf.pilot("install", mods, source=src, apply=True)
    assert snapshot(mods) == {"readme.txt": b"untouched", pf.FILES[1]: b"different"}


def test_changed_destination_during_rollback_is_preserved(mock_build, monkeypatch):
    pf, mods, src = mock_build
    publish = pf._publish

    def fail(a, b):
        if b.name == pf.FILES[2]:
            (mods / pf.FILES[0]).write_bytes(b"external change")
            raise OSError("interrupted")
        publish(a, b)

    monkeypatch.setattr(pf, "_publish", fail)
    with pytest.raises(RuntimeError, match="Rollback incomplete"):
        pf.pilot("install", mods, source=src, apply=True)
    assert (mods / pf.FILES[0]).read_bytes() == b"external change"
    assert not (mods / pf.FILES[1]).exists()
    assert (mods / pf.STAGING).is_dir()

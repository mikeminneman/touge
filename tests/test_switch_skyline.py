"""Switch only temporary test packages and exercise the failure rollback."""

import json
import shutil

import pytest

from scripts import switch_skyline as sw


@pytest.fixture
def setup(tmp_path, monkeypatch):
    mods = tmp_path / "acr/Content/Paks/~mods"
    mods.parent.mkdir(parents=True)
    (mods.parent / "global.utoc").write_bytes(b"game")
    backup = tmp_path / "backup"
    release = tmp_path / "release"
    for root in (backup, release):
        (root / "dist").mkdir(parents=True)
        for f in sw.STAGES["skyline"]:
            (root / "dist" / f).write_bytes((root.name + f).encode())
    old = sw.pilot("install", mods, stage="skyline", source=backup / "dist")
    sw.pilot(
        "install",
        mods,
        stage="skyline",
        source=backup / "dist",
        apply=True,
        expect=old["receipt_sha256"],
    )
    shutil.copyfile(mods / sw.RECEIPT, backup / sw.RECEIPT)
    summary = release / "summary.json"
    summary.write_text(
        json.dumps(
            {"files": {p.name: sw._digest(p) for p in (release / "dist").iterdir()}}
        )
    )
    monkeypatch.setattr(sw, "closed", lambda: None)
    return mods, backup, old["receipt_sha256"], release, sw._digest(summary)


def test_receipt_and_prior_files_restored(setup):
    mods, _, old, _, _ = setup
    assert sw.switch(*setup)["dry_run"]
    assert sw._digest(mods / sw.RECEIPT) == old
    res = sw.switch(*setup, apply=True)
    assert res["action"] == "install" and res["applied"] and res["verified"]
    assert res["receipt_sha256"] != old
    assert sw.switch(*setup, apply=True, rollback=True)["receipt_sha256"] == old


@pytest.mark.parametrize("source", [1, 3])
def test_changed_distribution_aborts_before_removal(setup, source):
    next((setup[source] / "dist").iterdir()).write_bytes(b"drift")
    with pytest.raises(ValueError, match="distribution"):
        sw.switch(*setup, apply=True)
    assert sw._digest(setup[0] / sw.RECEIPT) == setup[2]


def test_restore_failed_after_copy(setup, monkeypatch):
    orig = sw._install

    def interrupted(mods, package):
        result = orig(mods, package)
        if package[0].parent == setup[3]:
            raise RuntimeError("injected")
        return result

    monkeypatch.setattr(sw, "_install", interrupted)
    with pytest.raises(RuntimeError, match="injected"):
        sw.switch(*setup, apply=True)
    assert sw._digest(setup[0] / sw.RECEIPT) == setup[2]


def test_stop_if_running(monkeypatch):
    monkeypatch.setattr(
        sw.subprocess, "check_output", lambda *a, **kw: '"acr-Win64-Shipping.exe","123"'
    )
    with pytest.raises(ValueError, match="Close"):
        sw.closed()

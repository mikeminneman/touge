"""Regression gates for the private station comparison. No game data."""

from types import SimpleNamespace

import pytest

from scripts import toll_trial as trial


def _fixture(add):
    old = trial._assets(
        {"plaza_" + name for name in ("sand", "glazing", "mist", "roof")}
    )
    new = trial._assets({"toll_stations"})
    paths = {p: p[-1] for p in (new if add else old)}
    paths[(trial.CELL,)] = b"cell"
    return SimpleNamespace(
        paths=paths, ranges={trial.HEADER: None, **{k: None for k in paths.values()}}
    )


def test_inventory_permits_only_the_approved_exchange():
    a, b = _fixture(False), _fixture(True)
    assert trial._inventory(a, b) == {(trial.CELL,)}


@pytest.mark.parametrize(
    "change", ["duplicate", "extra", "retain", "rebind", "missing", "unlisted"]
)
def test_unreviewed_change_rejected(change):
    a, b = _fixture(False), _fixture(True)
    if change == "duplicate":
        b.paths[(b"other",)] = b"cell"
    elif change == "extra":
        b.paths[(b"unexpected",)] = b"extra"
        b.ranges[b"extra"] = None
    elif change == "retain":
        p = next(iter(a.paths))
        b.paths[p] = a.paths[p]
        b.ranges[a.paths[p]] = None
    elif change == "rebind":
        b.paths[(trial.CELL,)] = b"changed"
        b.ranges[b"changed"] = b.ranges.pop(b"cell")
    elif change == "missing":
        b.paths.pop(next(iter(b.paths)))
    else:
        b.ranges[b"extra"] = None
    with pytest.raises(ValueError, match="inventory"):
        trial._inventory(a, b)


def test_totals_reconcile_paving_verge_and_cap(monkeypatch):
    monkeypatch.setattr(trial, "_gutter_totals", lambda numbers: numbers)
    a = [1326644, 1264503, 443569, 2953354]
    b = [1329327, 1252215, 438949, 2971645]
    assert trial._totals(a, b)["apron"] == 14971
    for slot in range(4):
        wrong = list(b)
        wrong[slot] += 1
        with pytest.raises(ValueError, match="triangle"):
            trial._totals(a, wrong)


def test_only_listed_sidecars_can_be_excluded(tmp_path):
    parent = trial._tree(tmp_path)
    for name in trial.SIDECARS:
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(b"sidecar")
    assert trial._tree(tmp_path, exclude=trial.SIDECARS) == parent
    (tmp_path / trial.STAGE / "render/unreviewed").write_bytes(b"unexpected")
    assert trial._tree(tmp_path, exclude=trial.SIDECARS) != parent

"""Switch one registered Skyline trial to another, with an independent rollback.

Both dist folders must already exist outside the game. The backup must contain
the prior .touge-hakone.json. The candidate must have a pinned verification
summary. Dry run by default. A mounted game view is never a deployment source.
"""

import argparse
import json
import subprocess
from pathlib import Path

from scripts.pilot_files import RECEIPT, STAGES, _digest, _directory, pilot
from touge.acr import _require


def closed():
    rows = (
        subprocess.check_output(
            ["tasklist.exe", "/fo", "CSV", "/nh"], text=True, errors="replace"
        )
        .casefold()
        .splitlines()
    )
    _require(
        rows
        and not any(
            row.startswith(('"acr.exe"', '"acr-win', '"assettocorsarally'))
            for row in rows
        ),
        "Close ACR before switching Skyline",
    )


def _files(root, receipt, pin, mods):
    folder = root / "dist"
    _directory(folder)
    _require(
        not folder.is_relative_to(mods.parent) and _digest(root / receipt) == pin,
        "Unexpected deployment source or receipt",
    )
    hashes = json.loads((root / receipt).read_bytes())["files"]
    _require(
        {p.name for p in folder.iterdir()} == set(hashes) == set(STAGES["skyline"])
        and all(_digest(folder / name) == digest for name, digest in hashes.items()),
        "Unregistered distribution",
    )
    return folder, hashes


def _install(mods, package):
    folder, files = package
    plan = pilot("install", mods, stage="skyline", source=folder)
    _require(plan["files"] == files, "Unexpected install plan")
    digest = plan["receipt_sha256"]
    pilot("install", mods, stage="skyline", source=folder, expect=digest, apply=True)
    checked = pilot("remove", mods, stage="skyline", expect=digest)
    _require(checked["files"] == files, "Installed files changed")
    return {**checked,"action":"install","applied":True,"verified":True}


def switch(
    mods, backup, prior_sha, release, release_sha, *, rollback=False, apply=False
):
    old = _files(backup, RECEIPT, prior_sha, mods)
    new = _files(release, "summary.json", release_sha, mods)
    before, after = (new, old) if rollback else (old, new)
    live = pilot(
        "remove", mods, stage="skyline", expect=None if rollback else prior_sha
    )
    _require(
        before[1] != after[1] and live["files"] == before[1],
        "Unexpected live Skyline stage",
    )
    if not apply:
        return {"dry_run": True, "source": str(after[0]), "files": after[1]}
    closed()
    pilot("remove", mods, stage="skyline", expect=live["receipt_sha256"], apply=True)
    try:
        result = _install(mods, after)
        if rollback:
            _require(result["receipt_sha256"] == prior_sha, "Rollback receipt differs")
        return result
    except BaseException:
        if (mods / RECEIPT).is_file():
            partial = pilot("remove", mods, stage="skyline")
            _require(
                partial["files"] == after[1], "Unexpected live files during rollback"
            )
            pilot(
                "remove",
                mods,
                stage="skyline",
                expect=partial["receipt_sha256"],
                apply=True,
            )
        _install(mods, before)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mods", type=Path)
    parser.add_argument("backup", type=Path)
    parser.add_argument("prior_sha")
    parser.add_argument("release", type=Path)
    parser.add_argument("release_sha")
    parser.add_argument("--rollback", action="store_true")
    parser.add_argument("--apply", action="store_true")
    options = vars(parser.parse_args())
    for key in ("mods", "backup", "release"):
        options[key] = options[key].absolute()
    print(json.dumps(switch(**options), indent=2))

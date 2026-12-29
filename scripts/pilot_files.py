"""Preview installation or removal of an offline Touge stage. Close ACR first.

Only the six local packages and their receipt are managed. No registry merging,
game launch or network access. Use --apply to write the reviewed plan.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
from pathlib import Path

STAGES = {
    key: tuple(
        base + ext
        for base in (stage, "zz_touge_registry_P")
        for ext in (".pak", ".ucas", ".utoc")
    )
    for key, stage in (
        ("pilot", "zz_touge_s_tougehakonepilot_P"),
        ("skyline", "zz_touge_s_tougeskylinepilot_P"),
    )
}
FILES = STAGES["pilot"]
# Both stages own the same registry. One shared receipt binds exact filenames
# and hashes, preserving compatibility with the original pilot installation.
RECEIPT = ".touge-hakone.json"
STAGING = ".touge-hakone.pending"
VANILLA = re.compile(r"(global|pakchunk[0-9]+(optional)?-windows)\.(pak|ucas|utoc|sig)")


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def _stat(path):
    info = path.lstat()
    _check(
        not stat.S_ISLNK(info.st_mode)
        and not getattr(info, "st_file_attributes", 0)
        & stat.FILE_ATTRIBUTE_REPARSE_POINT,
        f"Links and reparse points are unsupported: {path}",
    )
    return info


def _directory(path):
    _check(
        path.is_absolute() and not path.drive.startswith("\\\\"),
        "Use an absolute local path",
    )
    for node in [*reversed(path.parents), path]:
        _check(
            node.name != ".."
            and ":" not in node.name
            and not node.name.endswith((" ", ".")),
            f"Unsafe path: {node}",
        )
        _check(stat.S_ISDIR(_stat(node).st_mode), f"Expected directory: {node}")


def _digest(path, *, links=1):
    info = _stat(path)
    _check(
        stat.S_ISREG(info.st_mode)
        and (links is None or info.st_nlink == links)
        and info.st_size > 0,
        f"Expected a nonempty regular file with {links} link(s): {path}",
    )
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _inventory(mods, removing, staging=None, *, files=FILES):
    _directory(mods.parent)
    _check(
        tuple(part.casefold() for part in mods.parts[-4:])
        == ("acr", "content", "paks", "~mods"),
        "Use the game's acr/Content/Paks/~mods directory",
    )
    paks = mods.parent
    _check(stat.S_ISREG(_stat(paks / "global.utoc").st_mode), "Missing global.utoc")
    # A clean Steam installation can have no mod directory. A dry run
    # must leave it that way. Never follow an existing directory link.
    exists = os.path.lexists(mods)
    if exists or removing or staging is not None:
        _directory(mods)
    for folder in (paks, mods) if exists else (paks,):
        for p in folder.iterdir():
            if p in (mods, staging) or (
                removing and folder == mods and p.name in (*files, RECEIPT)
            ):
                continue
            name = p.name.casefold()
            if (
                folder == paks
                and VANILLA.fullmatch(name)
                and stat.S_ISREG(_stat(p).st_mode)
            ):
                continue
            conflict = (
                not stat.S_ISREG(_stat(p).st_mode)
                or p.suffix.casefold() in (".pak", ".ucas", ".utoc", ".sig")
                or name.startswith(("zz_touge", ".touge-hakone"))
                or "registry" in name
            )
            _check(not conflict, f"Conflicting package, registry or directory: {p}")
    return exists


def _publish(backup, target):
    # Hard-link the verified private copy. Unlike rename on POSIX, this cannot
    # replace a destination that appeared after preflight.
    os.link(backup, target)


def _apply(mods, source, expected, receipt, *, files=FILES):
    staging = mods / STAGING
    staging.mkdir()
    removing = source is None
    done = []
    created = {}
    retain = False
    try:
        for name in (*files, RECEIPT):
            _directory(staging)
            copy = staging / (name + ".tmp")
            with copy.open("xb") as out:
                created[copy] = _stat(copy)
                if name == RECEIPT:
                    out.write(receipt)
                else:
                    with ((source or mods) / name).open("rb") as src:
                        shutil.copyfileobj(src, out)
            _check(_digest(copy) == expected[name], f"Changed package: {name}")
        _inventory(mods, removing, staging, files=files)
        try:
            # Install the registry last and remove it first. Keep the receipt
            # until every package has been removed successfully.
            for name in [*(reversed(files) if removing else files), RECEIPT]:
                path, copy = mods / name, staging / (name + ".tmp")
                _directory(staging)
                if removing:
                    _check(_digest(path) == expected[name], f"Changed file: {name}")
                    path.unlink()
                else:
                    _publish(copy, path)
                done.append(name)
                if not removing:
                    _check(
                        _digest(path, links=2) == expected[name],
                        f"Changed file: {name}",
                    )
        except BaseException:
            failed = []
            for name in reversed(done):
                path, copy = mods / name, staging / (name + ".tmp")
                try:
                    _directory(staging)
                    if removing:
                        _check(
                            _digest(copy) == expected[name], f"Changed backup: {name}"
                        )
                        _publish(copy, path)
                    else:
                        _check(
                            path.samefile(copy)
                            and _digest(path, links=2) == expected[name],
                            f"Changed file: {name}",
                        )
                        path.unlink()
                except (OSError, ValueError):
                    failed.append(name)
            if failed:
                retain = True
                raise RuntimeError(
                    f"Rollback incomplete for {failed}. Inspect {staging}"
                )
            raise
    finally:
        if not retain:
            _directory(staging)
            for copy, original in created.items():
                _check(
                    os.path.samestat(original, _stat(copy)),
                    f"Staging file changed: {copy}",
                )
                copy.unlink()
            staging.rmdir()


def pilot(action, mods, *, source=None, apply=False, expect=None, stage="pilot"):
    _check(action in ("install", "remove"), "Choose install or remove")
    _check(isinstance(stage, str) and stage in STAGES, "Choose pilot or skyline")
    files = STAGES[stage]
    removing = action == "remove"
    _check((source is None) == removing, "Supply --source only for install")
    exists = _inventory(mods, removing, files=files)
    if source is not None:
        _directory(source)
        _check(not source.is_relative_to(mods.parent), "Choose a source outside Paks")
        _check(
            {p.name for p in source.iterdir()} == set(files),
            f"Expected exactly the six files for {stage}",
        )
    # The builder hard-links its verified outputs into the check tree.
    # Source files are read only. Installed files must have a single link.
    hashes = {
        name: _digest((source or mods) / name, links=1 if removing else None)
        for name in files
    }
    created = not exists
    if removing:
        receipt_path = mods / RECEIPT
        _digest(receipt_path)
        try:
            created = json.loads(receipt_path.read_bytes())["created_mods"]
            _check(type(created) is bool, "Receipt changed")
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Receipt changed. Refusing removal.") from exc
    record = {"version": 1, "mods": os.path.normcase(str(mods)), "files": hashes}
    record["created_mods"] = created
    receipt = (json.dumps(record, sort_keys=True, indent=2) + "\n").encode()
    checksum = hashlib.sha256(receipt).hexdigest()
    if removing:
        _check(
            _digest(mods / RECEIPT) == checksum,
            "Receipt or installed files changed. Refusing removal.",
        )
    _check(
        expect is None or expect == checksum,
        "Plan differs from the reviewed receipt SHA-256",
    )
    if apply:
        if not exists:
            mods.mkdir()
        try:
            _apply(mods, source, {**hashes, RECEIPT: checksum}, receipt, files=files)
        finally:
            if created and mods.is_dir() and not any(mods.iterdir()):
                _directory(mods)
                mods.rmdir()
    return {"action": action, "applied": apply, "receipt_sha256": checksum, **record}


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("action", choices=["install", "remove"])
    p.add_argument("--stage", choices=STAGES, default="pilot", help="Default is pilot")
    p.add_argument(
        "--mods",
        required=True,
        type=Path,
        help="Absolute path to acr/Content/Paks/~mods",
    )
    p.add_argument(
        "--source",
        type=Path,
        help="Install only. Absolute path to a verified private dist directory",
    )
    p.add_argument(
        "--expect", help="Require the receipt SHA-256 printed in a previous check"
    )
    p.add_argument(
        "--apply",
        action="store_true",
        help="Make changes. Default is a read-only preview.",
    )
    args = p.parse_args()
    try:
        result = pilot(**vars(args))
    except (ValueError, OSError, RuntimeError) as exc:
        p.error(str(exc))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

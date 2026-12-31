"""Check every copied record independently against the local viewer's V9 source.
The only two optional outputs live in the existing private growth directory.
"""

import argparse
import json
import zlib
from hashlib import sha256
from pathlib import Path

from integrations.sky_return import OUT, REGISTER
from scripts.ground_survey import require

TARGET = Path("site/generated/projects/skyline/growth")


def verify_rows(meta, info, raw, source):
    require(
        info["control"] == meta["id"]
        and info["mesh"] == meta["mesh"]
        and info["frame"] == meta["frame"],
        "Different viewer control",
    )
    require(
        tuple(meta["proposal"]["ranges"][13]) == (800, 1100), "Different source fade"
    )
    eligible = {r["file"]: r for r in meta["proposal"]["cells"] if r["trees"]}
    pieces = []
    for group in info["cells"]:
        key = group["file"]
        require(
            Path(key).name == key and key in eligible,
            "Missing or duplicate source file",
        )
        rec = eligible.pop(key)
        require(
            group["n"] == rec["n"] and group["xy"] == rec["xy"], "Different source cell"
        )
        rows = group["rows"]
        require(
            len(rows) > 0
            and sorted(set(rows)) == rows
            and rows[0] >= 0
            and rows[-1] < rec["n"],
            "Duplicate or invalid row",
        )
        packet = (source / key).read_bytes()
        require(
            sha256(packet).hexdigest() + ".bin" == key and len(packet) == rec["bytes"],
            "Altered source packet",
        )
        full = zlib.decompress(packet) if rec["compressed"] else packet
        require(len(full) == rec["n"] * 36 == rec["size"], "Invalid record count")
        for index in rows:
            row = full[36 * index : 36 * (index + 1)]
            require(row[31] == 13 * 4 + 2, "Changed kind or distance")
            pieces.append(row)
    require(
        len(pieces) == info["count"] and raw == b"".join(pieces),
        "Different tree payload",
    )


def sidecars():
    receipt = (OUT / "return.json").read_bytes()
    require(sha256(receipt).hexdigest() == REGISTER, "Unregistered return receipt")
    info = json.loads(receipt)
    require(
        TARGET.is_dir() and TARGET.resolve() == Path.cwd().resolve() / TARGET,
        "Local growth folder required",
    )
    meta = json.loads((TARGET / "index.json").read_bytes())
    record = info["packet"]
    buf = (OUT / record["file"]).read_bytes()
    require(
        record["file"] == sha256(buf).hexdigest() + ".bin"
        and len(buf) == record["bytes"],
        "Incorrect compact packet",
    )
    verify_rows(meta, info, zlib.decompress(buf), TARGET)
    files = [(TARGET / record["file"], buf), (TARGET / "lab-return.json", receipt)]
    check_targets(TARGET, files)
    return files


def check_targets(folder, files):
    """Read-only preflight, including any already published local files."""
    for path, blob in files:
        require(
            path.resolve().parent == folder.resolve() and not path.is_symlink(),
            "Unexpected target",
        )
        require(
            not path.exists() or path.read_bytes() == blob, "Existing preview differs"
        )


def write_checked(folder, files):
    # Validate both outputs before creating the first one. Publish the manifest last.
    check_targets(folder, files)
    for path, blob in files:
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(blob)
        require(path.read_bytes() == blob, "Unexpected written bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write",
        action="store_true",
        help="Add the two return files to the local review",
    )
    files = sidecars()
    if parser.parse_args().write:
        write_checked(TARGET, files)
    for path, blob in files:
        print(path.name, len(blob), sha256(blob).hexdigest())

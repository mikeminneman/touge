"""Prepare one high-detail Skyline drive from a verified local rally release."""

import argparse
import hashlib
import json
import re
from pathlib import Path

from integrations import detail_bay as bay
from integrations import detail_native as native
from integrations import detail_roadside as roadside
from integrations import detail_texture as texture
from integrations import detail_vista as vista
from touge.acr import _require
from touge.project import sha

ROOT = Path(".work/skyline/detail-review")
ATLAS = "14901a645febf3e1ad00a5011bf7880f53cf939a51c19dacddce0a5d294ccef6"
VISUALS = "6eca761091cedaaf1a2e997f371670c8fd3dfdbd7441fbdd7d38edbba4df85e2"
VISTA = "51a52a576db606b40c0398a56d34f43cfba9e5c6e419dc2ce539936e8076589f"
# All offsets refer to the unmodified 4.196 export. Shift only after composing.
WINDOWS = {
    1: (340, 80663495),
    7: (180850697, 185906580),
    12: (226799808, 255240734),
    38: (314321573, 337914884),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def compose(raw, parts):
    """Keep all unlisted sections, the section count and bindings byte exact."""
    _require(
        digest(raw) == native.MESH_SHA and set(parts) == set(WINDOWS),
        "Unexpected source or sections",
    )
    out = bytearray()
    end = 0
    for slot, (a, b) in WINDOWS.items():
        part = parts[slot]
        _require(
            0 <= end < a < b < len(raw)
            and raw[a : a + 3] == part[:3] == bay.SECTION
            and raw[b - 2 : b] == part[-2:] == b"\1\1",
            "Unexpected section flags",
        )
        out.extend(raw[end:a])
        out.extend(part)
        end = b
    out.extend(raw[end:])
    return out


def save(path, blob):
    with path.open("xb") as file:
        file.write(blob)
    pin = digest(blob)
    _require(sha(path) == pin, "Detail output changed")
    return {"file": path.name, "sha256": pin}


def prepare(label, vista_folder):
    _require(
        re.fullmatch(r"[a-z0-9][a-z0-9-]{0,30}", label), "Expected private review label"
    )
    dest = ROOT / label
    dest.mkdir(parents=True, exist_ok=False)
    raw = memoryview(native.read_mesh())
    v = (vista_folder / "section.bin").read_bytes()
    dds = (vista_folder / "touge_vista.dds").read_bytes()
    _require(
        digest(v) == VISTA
        and digest(dds) == ATLAS
        and digest(raw[slice(*WINDOWS[38])]) == vista.SECTION,
        "Changed vista inputs",
    )
    atlas = texture.assemble(native.read_texture(texture.STEM), dds)
    parts, ground = roadside.bake(raw, verge=True)
    _require(set(parts) in ({1, 12}, {1, 5, 12}), "Unexpected roadside regions")
    if 5 in parts:
        _require(parts.pop(5) == raw[151514749:155124530], "Changed solid stone")
    parts[1], parts[7], parking = bay.bake(parts[1], raw[slice(*WINDOWS[7])])
    parts[38] = v
    mesh = compose(raw, parts)
    _require(digest(mesh) == VISUALS, "Changed detail assembly")
    ticket = {
        "parent": native.MESH_SHA,
        "mesh": save(dest / "visuals.bin", mesh),
        "textures": {texture.STEM: save(dest / "atlas.bin", atlas)},
        "sections": {
            str(i): {"bytes": len(p), "sha256": digest(p)} for i, p in parts.items()
        },
        "roadside": ground,
        "parking": parking,
        "vista": {
            "section": VISTA,
            "dds": ATLAS,
            "detail_faces": 7268,
            "charts": 8,
            "mips": 13,
        },
    }
    path = dest / "ticket.json"
    save(
        path,
        (json.dumps(ticket, indent=2, sort_keys=True, allow_nan=False) + "\n").encode(),
    )
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label")
    parser.add_argument(
        "--vista", type=Path, help="Use a previously generated, checked vista."
    )
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    if not args.vista:
        vista.build(args.label)
        args.vista = vista.ROOT / args.label
    ticket = prepare(args.label, args.vista)
    pin = sha(ticket)
    print(ticket, pin, flush=True)
    if not args.prepare_only:
        native.build(args.label, ticket, pin)
        summary = native.ROOT / args.label / "summary.json"
        print(summary, sha(summary))


if __name__ == "__main__":
    main()

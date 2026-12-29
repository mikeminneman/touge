"""Count the registered inline BC1 post material outside the prepared DDS list."""

import hashlib
import mmap
import struct
from pathlib import Path

from touge.acr import _require

# Content signatures of the pinned builder's plain post and the Touge finish.
# The 4x4 header alone is ambiguous because other solid materials share it.
PLAIN = (4, 4, 1, "b7eb5c1232819173c90c95e300987444e373c52447eecc2b84031aad46b5d960")
FINISHED = (
    64,
    256,
    5,
    "8b84ced0034d9118e38addc33d1234c73a52af32958e8a4c2c4a3761a03371bb",
)


def _read_chain(data, offset, width, height, levels):
    buf = bytearray()
    for i in range(levels):
        w, h = max(width >> i, 1), max(height >> i, 1)
        size = ((w + 3) // 4) * ((h + 3) // 4) * 8
        if offset + 16 + size > len(data) or struct.unpack_from("<I", data, offset) != (
            i,
        ):
            return None
        offset += 4
        buf.extend(data[offset : offset + size])
        offset += size
        if struct.unpack_from("<3I", data, offset) != (w, h, 1):
            return None
        offset += 12
    return buf


def _measure(data, control):
    w, h, n, digest = control
    header = struct.pack("<4I8s2I", w, h, 1, 8, b"PF_DXT1", 0, n)
    start = data.find(header)
    result = None
    while start >= 0:
        raw = _read_chain(data, start + len(header), w, h, n)
        if raw and hashlib.sha256(raw).hexdigest() == digest:
            _require(result is None, "Ambiguous packed marker material")
            result = {
                "width": w,
                "height": h,
                "sha256": digest,
                "mips": n,
                "payload_bytes": len(raw),
            }
        start = data.find(header, start + 1)
    _require(result is not None, "Missing or unrecognized packed marker material")
    return result


def measure(dist, stage_id, *, finished):
    """Use only with the registered stage name, post plan and verified report."""
    path = Path(dist) / f"zz_touge_s_{stage_id.lower()}_P.ucas"
    with (
        path.open("rb") as stream,
        mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data,
    ):
        return _measure(data, FINISHED if finished else PLAIN)

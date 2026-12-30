"""Lossless transport for dashboard buffers.

No vertex quantisation or reindexing. Within each fixed-stride block, store
successive byte differences per column, modulo 256, followed by deflate.
Choose plain deflate instead whenever it is smaller.
"""

import hashlib
import zlib

import numpy as np


def digest(buf):
    return hashlib.sha256(buf).hexdigest()


def spans(size, layout):
    if not (0 < size <= 128 * 1024 * 1024 and 1 <= len(layout) <= 8):
        raise ValueError("Invalid payload size")
    start = 0
    for count, stride in layout:
        if not (
            type(count) is int
            and type(stride) is int
            and count > 0
            and 1 <= stride <= 64
        ):
            raise ValueError("Invalid transport layout")
        stop = start + count * stride
        if stop > size:
            raise ValueError("Transport overrun")
        yield slice(start, stop), stride
        start = stop
    if start != size:
        raise ValueError("Incomplete transport layout")


def delta(data, layout, reverse=False):
    raw = np.frombuffer(data, dtype=np.uint8)
    result = np.empty_like(raw)
    for span, stride in spans(len(data), layout):
        if reverse:
            values = raw[span].reshape(stride, -1)
            result[span].reshape(-1, stride)[:] = np.cumsum(
                values, axis=1, dtype=np.uint8
            ).T
        else:
            values = raw[span].reshape(-1, stride).T
            out = result[span].reshape(stride, -1)
            out[:, 0] = values[:, 0]
            out[:, 1:] = values[:, 1:] - values[:, :-1]
    return result.tobytes()


def encode(data, layout):
    plain = zlib.compress(data, 5)
    packed = zlib.compress(delta(data, layout), 5)
    method = "delta" if len(packed) < len(plain) else "plain"
    payload = packed if method == "delta" else plain
    meta = {
        "source": digest(data),
        "sha256": digest(payload),
        "raw": len(data),
        "bytes": len(payload),
        "deflate": len(plain),
        "method": method,
        "layout": layout,
    }
    if decode(payload, meta) != data:
        raise ValueError("Dashboard stream did not round trip")
    return payload, meta


def decode(blob, meta):
    if meta["bytes"] != len(blob) or meta["sha256"] != digest(blob):
        raise ValueError("Changed compressed payload")
    size = meta["raw"]
    list(spans(size, meta["layout"]))
    session = zlib.decompressobj()
    raw = session.decompress(blob, max_length=size + 1)
    if (
        len(raw) != size
        or not session.eof
        or session.unused_data
        or session.unconsumed_tail
        or meta["method"] not in ("delta", "plain")
    ):
        raise ValueError("Broken deflate data")
    if meta["method"] == "delta":
        raw = delta(raw, meta["layout"], True)
    if meta["source"] != digest(raw):
        raise ValueError("Changed decoded buffer")
    return raw

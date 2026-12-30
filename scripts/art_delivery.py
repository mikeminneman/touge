"""Pack a signed, optional dashboard transport for the ground comparison."""

import json
import os
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.ground_survey import name, require
from touge import art_stream as stream
from touge.project import sha


def pack(project, config):
    root = Path("site/generated/projects") / name(project)
    directory = root / "art-pass" / config["ground"]
    index = directory / "index.json"
    require(sha(index) == config["index"], "Unknown ground comparison")
    model = json.loads(index.read_text(encoding="utf-8"))
    require(
        (model["project"], model["id"], model["frame"])
        == (project, config["ground"], config["frame"]),
        "Unexpected ground registration",
    )
    target = root / "art-stream" / config["ground"]
    target.mkdir(parents=True, exist_ok=True)
    files = {}
    masks = {}

    def record(path, entry, layout):
        require(
            path.parent == directory
            and path.suffix == ".bin"
            and path.name == entry["file"]
            and path.name not in files,
            "Invalid stream name",
        )
        raw = path.read_bytes()
        require(
            stream.digest(raw) == entry["sha256"] and len(raw) == entry["bytes"],
            "Wrong source bytes",
        )
        data, meta = stream.encode(raw, layout)
        files[path.name] = meta
        if entry.get("key") in ("mixed", "rock"):
            count = entry["vertices"]
            field = b"".join(raw[i : 20 * count : 20] for i in range(16, 20))
            _, stats = stream.encode(field, [[len(field), 1]])
            masks[entry["key"]] = {
                "raw": len(field),
                "packed": stats["bytes"],
                "source": stream.digest(field),
            }
        (temp / path.name).write_bytes(data)

    with TemporaryDirectory(dir=target) as scratch:
        temp = Path(scratch)
        for entry in model["terrain"]:
            record(
                directory / entry["file"],
                entry,
                [[entry["vertices"], 20], [entry["faces"], 12]],
            )
        for key, stride in [("drive", 48), ("sward", 20)]:
            m = model[key]
            record(directory / m["file"], m, [[m["count"], stride]])
        summary = {
            key: sum(m[key] for m in files.values())
            for key in ("raw", "bytes", "deflate")
        }
        manifest = {
            "version": 1,
            "id": model["id"],
            "frame": model["frame"],
            "source": config["index"],
            "files": files,
            "summary": summary,
            "masks": masks,
        }
        new = temp / "index.json"
        new.write_bytes(
            json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode() + b"\n"
        )
        for src in sorted(temp.glob("*.bin")) + [new]:
            dst = target / src.name
            if dst.exists():
                require(sha(src) == sha(dst), "Registered dashboard data changed")
            else:
                os.replace(src, dst)
        print("Verified dashboard stream", sha(target / "index.json"), summary, masks)


if __name__ == "__main__":
    cfg = tomllib.loads(
        Path("routes/skyline.art-bank.toml").read_text(encoding="utf-8")
    )
    pack(cfg["project"], cfg)

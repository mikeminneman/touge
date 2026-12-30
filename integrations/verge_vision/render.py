"""Run a limited Minami low-cover trial, off screen, outside original studios."""

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

from .studio import PRIVATE, digest, read, require, safe, write

SOURCE = PRIVATE.parent / "sward/v1/Minami/studio"


def selection(ids, fraction):
    require(0 < fraction <= 1, "Low cover fraction must be in (0,1]")
    require(len(ids) > 0 and len(set(ids)) == len(ids), "Need unique eligible patches")

    def rank(i):
        return hashlib.sha256(f"minami-v1/{i}".encode()).digest()

    return sorted(sorted(ids, key=rank)[: max(1, round(len(ids) * fraction))])


def check_machine():
    import psutil

    require(
        not any(
            (p.info["name"] or "").lower()
            in {"acr.exe", "unrealeditor.exe", "unrealeditor-cmd.exe"}
            for p in psutil.process_iter(["name"])
        ),
        "Wait for the drive or studio capture to finish",
    )
    require(psutil.virtual_memory().available > 5 * 1024**3, "Low memory")
    import ctypes

    status = (ctypes.c_ulonglong * 8)()
    status[0] = 64
    require(
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
        and status[4] > 7 * 1024**3,
        "Insufficient commit available",
    )


def render(trial, run, fraction):
    work = PRIVATE / safe(trial)
    studio = work / "studio"
    require(
        work.resolve() == work and not (work / safe(run)).exists(), "Reserved output"
    )
    binary = (
        Path(os.environ["USERPROFILE"])
        / "Epic Games/UE_5.6/Engine/Binaries/Win64/UnrealEditor.exe"
    )
    require(binary.is_file(), "Missing UE 5.6 editor")
    check_machine()
    if not studio.exists():
        work.mkdir(parents=True, exist_ok=True)
        for part in ("Config", "Content", "Scripts", "Study"):
            shutil.copytree(SOURCE / part, studio / part)
        for name in ("MinamiGrass.uproject", "study.json"):
            shutil.copyfile(SOURCE / name, studio / name)
    files = read(SOURCE / "study.json")
    require(
        all(digest(studio / name) == sha for name, sha in files.items()),
        "Original studio inputs changed",
    )
    level = Path("Content/Minami/L_Mature.umap")
    require(digest(studio / level) == digest(SOURCE / level), "Mature map changed")
    ids = read(studio / "Study/groups.json")["Cover"]
    selected = selection(ids, fraction)
    request = studio / "request.json"
    write(request, {"run": run, "fraction": fraction, "subset": selected})
    script = Path(__file__).with_name("density_editor.py")
    args = [
        str(binary),
        str(studio / "MinamiGrass.uproject"),
        "/Game/Minami/L_Mature",
        "-NoTextureStreaming",
        "-NoP4",
        "-NoSplash",
        "-unattended",
        "-nosound",
        "-stdout",
        "-FullStdOutLogOutput",
        "-CoreLimit=4",
        "-RenderOffscreen",
    ]
    cmd = (
        subprocess.list2cmdline(args)
        + ' -ExecutePythonScript="'
        + script.as_posix()
        + '"'
    )
    with (work / (run + ".log")).open("w") as stream:
        subprocess.run(
            cmd,
            cwd=studio,
            stdout=stream,
            stderr=subprocess.STDOUT,
            check=True,
            timeout=480,
        )
    result = work / run
    receipt = read(result / "receipt.json")
    require(
        receipt["request"] == digest(request) and receipt["roots"] == len(selected),
        "Missing render verification",
    )
    shutil.copyfile(request, result / "request.json")
    print(run, len(selected), "low patches verified in UE")
    return result


if __name__ == "__main__":
    render(sys.argv[1], sys.argv[2], float(sys.argv[3]))

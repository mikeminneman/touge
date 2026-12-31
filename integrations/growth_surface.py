"""Stream exact vertical queries to one indexed copy of the display TIN.

Local ENU metres throughout. The helper accepts original faces, not a
rasterization. Uncovered and ambiguous samples return NaN and must be held.
"""

import os
import shutil
import struct
import subprocess
from contextlib import contextmanager
from pathlib import Path

import numpy as np

from integrations import art_control

HOME = Path(".work/skyline/growth")
GROUND = ("mixed", "grass", "dirt", "rock", "rock_verge")
DOTNET = Path(".work/acr/dotnet/dotnet.exe")


def compile_sampler(directory):
    directory.mkdir(parents=True, exist_ok=True)
    exe = str(DOTNET.resolve()) if DOTNET.is_file() else "dotnet"
    project = directory / "GrowthSurface.csproj"
    project.write_text("""<Project Sdk="Microsoft.NET.Sdk">
<PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net10.0</TargetFramework>
<EnableDefaultCompileItems>false</EnableDefaultCompileItems><NuGetAudit>false</NuGetAudit>
</PropertyGroup><ItemGroup><Compile Include="GrowthSurface.cs"/></ItemGroup></Project>
""")
    shutil.copyfile(
        Path(__file__).with_name("GrowthSurface.cs"), directory / "GrowthSurface.cs"
    )
    env = dict(os.environ, DOTNET_PROCESSOR_COUNT="2", DOTNET_CLI_TELEMETRY_OPTOUT="1")
    subprocess.run(
        [
            exe,
            "build",
            str(project),
            "-c",
            "Release",
            "--nologo",
            "-v:q",
            "--disable-build-servers",
        ],
        check=True,
        env=env,
    )
    return [exe, str(directory / "bin/Release/net10.0/GrowthSurface.dll")]


@contextmanager
def open_surface(meshes=None, directory=HOME / "sampler"):
    """Yield a batched point query. Full mode returns Z, dz/dE, dz/dN, kind."""
    command = compile_sampler(directory)
    if meshes is None:
        # Verified 4.196 surface. Detailed only reassigns 334 layby faces
        # to pavement here, which are excluded independently by growth_limits.
        meshes = art_control.load(GROUND)
    with subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=1 << 20
    ) as proc:

        def send(data):
            proc.stdin.write(data)

        def query(xy, full=False):
            xy = np.require(xy, dtype="<f8", requirements=["C"])
            if xy.ndim != 2 or xy.shape[1] != 2 or not np.isfinite(xy).all():
                raise ValueError("Expected finite local EN points")
            result = np.empty((len(xy), 4) if full else len(xy), dtype="<f8")
            for start in range(0, len(xy), 500_000):
                sub = slice(start, start + 500_000)
                send(struct.pack("<i", len(xy[sub]) * (1 if full else -1)))
                send(xy[sub])
                proc.stdin.flush()
                if proc.stdout.readinto(result[sub]) != result[sub].nbytes:
                    raise RuntimeError("Truncated surface results")
            return result

        try:
            for name, (v, f) in meshes.items():
                send(struct.pack("<ii", GROUND.index(name) + 1, len(f)))
                for lo in range(0, len(f), 50_000):
                    send(np.ascontiguousarray(v[f[lo : lo + 50_000]], dtype="<f8"))
            send(struct.pack("<i", 0))
            meshes = v = f = None
            yield query
            send(struct.pack("<i", 0))
            proc.stdin.flush()
            if proc.wait(timeout=20):
                raise RuntimeError("Surface process failed")
        finally:
            if proc.poll() is None:
                proc.terminate()

#requires -Version 7.0
<#
Checks the Stage IR against the pinned upstream builder. -Package also runs
the additive build into a private local folder. Never installs or launches ACR.
#>
param(
    [string]$Ir = "build/hakone/stage",
    [string]$Upstream = ".work/acr/ACRMapGenerator",
    [ValidatePattern("^[A-Za-z][A-Za-z0-9]*$")][string]$Id = "TougeHakonePilot",
    [ValidatePattern("^[A-Za-z][A-Za-z0-9]*$")][string]$LocationRow = "TougeHakone",
    [switch]$Package,
    [string]$Game = $env:ACR_GAME_DIR,
    [string]$Usmap = $env:ACR_USMAP,
    [ValidateRange(1, 15000)][int]$MaxLengthM = 9000,
    [string]$Retoc = $env:RETOC
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$scratch = Join-Path $root ".work/acr"
$source = (Resolve-Path -LiteralPath $Ir).Path
$tree = (Resolve-Path -LiteralPath $Upstream).Path
$builder = Join-Path $tree "builder"
$revision = git -C $tree rev-parse HEAD
if ($revision -ne "a956e4851bda3d8bf821878a00b4a785a4122e81") {
    throw "Unexpected ACRMapGenerator revision. See docs/ACR.md for the pinned commit."
}
$python = Join-Path $root ".venv/Scripts/python.exe"
$localSdk = Join-Path $scratch "dotnet"
$job = Join-Path $scratch ("checks/" + [guid]::NewGuid().ToString("N"))
$stages = Join-Path $job "ir"
$prepared = Join-Path $stages $Id
$specDir = Join-Path $job "spec"
$fit = Join-Path $job "fit.json"
$backup = @{}
foreach ($key in @("PATH", "PYTHONPATH", "ACR_USMAP", "ACRXS_WORK", "DOTNET_ROOT",
                  "DOTNET_CLI_HOME", "NUGET_PACKAGES", "DOTNET_CLI_TELEMETRY_OPTOUT",
                  "DOTNET_GENERATE_ASPNET_CERTIFICATE", "ACRXS_TOOLS_READY")) {
    $backup[$key] = [Environment]::GetEnvironmentVariable($key, "Process")
}
try {
    $env:DOTNET_CLI_HOME = Join-Path $scratch "dotnet-home"
    $env:NUGET_PACKAGES = Join-Path $scratch "nuget"
    $env:DOTNET_CLI_TELEMETRY_OPTOUT = "1"
    $env:DOTNET_GENERATE_ASPNET_CERTIFICATE = "false"
    if (Test-Path -LiteralPath (Join-Path $localSdk "dotnet.exe")) {
        $env:DOTNET_ROOT = $localSdk
        $env:PATH = "$localSdk;$env:PATH"
    }
    $env:ACR_USMAP = $null
    $env:PYTHONPATH = "$(Join-Path $root src);$(Join-Path $tree src)"
    & $python (Join-Path $root "integrations/prepare_stage.py") $source $prepared
    if ($LASTEXITCODE) { throw "IR preparation failed" }
    & (Join-Path $builder "scripts/gen-ir-spec.ps1") -Ir $prepared -Id $Id -ContentRoot Touge `
        -LocationRow $LocationRow -ServicePark MonteCarloServicePark -OutDir $specDir -SkyTimeZone 9 -NoPlates -ReplayCameras `
        -VisualStyle tarmac_alsace_dark -EdgePosts -NativeGround on
    $spec = Join-Path $specDir ($Id.ToLowerInvariant() + ".json")
    if (-not (Test-Path -LiteralPath $spec)) { throw "Missing stage spec" }
    & $python -m touge.preview $prepared $spec
    if ($LASTEXITCODE) { throw "Missing survey preview or service park specification" }
    $project = Join-Path $builder "tools/acr-ref"
    dotnet build (Join-Path $project "AcrRef.csproj") -c Release -p:PublishSingleFile=false --nologo -v q
    if ($LASTEXITCODE) { throw "acr-ref build failed" }
    $ref = Join-Path $project "bin/Release/net10.0/win-x64/acr-ref.dll"
    dotnet $ref uv-fit (Join-Path $prepared "collision.glb")
    if ($LASTEXITCODE) { throw "Collision GLB could not be read" }
    dotnet $ref stage-fit --ir-root $stages --out $fit --max-length $MaxLengthM
    if ($LASTEXITCODE) { throw "stage-fit failed" }
    # Upstream exits 0 even if an individual stage failed. Inspect its report.
    $report = Get-Content -Raw -LiteralPath $fit | ConvertFrom-Json
    if ($report.stages.Count -ne 1 -or $report.stages[0].status -ne "ok") {
        throw "Check stage-fit findings in $fit"
    }
    Write-Host "Stage spec and fit report in $job"
    if (-not $Package) { return }
    if (-not ($Game -and $Usmap -and $Retoc)) {
        throw "Packaging requires -Game, -Usmap and -Retoc. See docs/ACR.md."
    }
    $Game = (Resolve-Path -LiteralPath $Game).Path
    $env:ACR_USMAP = (Resolve-Path -LiteralPath $Usmap).Path
    $Retoc = (Resolve-Path -LiteralPath $Retoc).Path
    if (-not (Test-Path -LiteralPath (Join-Path $Game "acr/Content/Paks/global.utoc"))) {
        throw "Missing Assetto Corsa Rally game data"
    }
    # The builder makes hard links. Its area must be local to the game's volume,
    # outside the synced source tree and separate for each packaging attempt.
    $env:ACRXS_WORK = Join-Path $env:LOCALAPPDATA ("Touge/builds/" + [guid]::NewGuid().ToString("N"))
    if ([IO.Path]::GetPathRoot($Game) -ne [IO.Path]::GetPathRoot($env:ACRXS_WORK)) {
        throw "This build wrapper requires the game on the LocalAppData volume"
    }
    Write-Host "Private builder output in $env:ACRXS_WORK"
    $env:ACRXS_TOOLS_READY = $null
    New-Item -ItemType Directory -Path $env:ACRXS_WORK -Force | Out-Null
    Push-Location -LiteralPath $env:ACRXS_WORK
    try {
        $additive = Join-Path $builder "tools/acr-additive"
        dotnet build (Join-Path $additive "AcrAdditive.csproj") -c Release -p:PublishSingleFile=false --nologo -v q
        if ($LASTEXITCODE) { throw "acr-additive build failed" }
        $checker = Join-Path $additive "bin/Release/net10.0/win-x64/acr-additive.dll"
        dotnet $checker usmap-check --usmap $env:ACR_USMAP --game $Game
        if ($LASTEXITCODE) { throw "Local game mapping validation failed. Stopping before extraction." }
        & (Join-Path $builder "mods/stage/build.ps1") -Game $Game -Retoc $Retoc -ExtractOnly
        if ($LASTEXITCODE) { throw "Extraction failed" }
        $customVista = Test-Path -LiteralPath (Join-Path $prepared "render/touge_vista.dds")
        if ($customVista) {
            & $python (Join-Path $root "integrations/horizon_builder.py") $builder $env:ACRXS_WORK
            if ($LASTEXITCODE) { throw "Private vista builder failed" }
        }
        & (Join-Path $builder "mods/additive/build.ps1") -Stages $spec -Game $Game -Retoc $Retoc `
            -Prefix zz_touge -Verify -SkipToolBuild:$customVista
        if ($LASTEXITCODE) { throw "Package verification failed" }
        $reportFile = Join-Path $env:ACRXS_WORK ("acr/additive/stage-" + $Id.ToLowerInvariant() + ".report.json")
        & $python -m touge.preview $prepared $spec --report $reportFile
        if ($LASTEXITCODE) { throw "Failed package preview or service park validation" }
        & $python -m touge.asphalt $reportFile
        if ($LASTEXITCODE) { throw "Failed asphalt validation" }
        & $python -m touge.paint_ir $reportFile
        if ($LASTEXITCODE) { throw "Missing line paint or edge posts" }
        & $python (Join-Path $root "integrations/trees.py") $prepared $reportFile
        if ($LASTEXITCODE) { throw "Tree placement verification failed" }
        foreach ($adapter in @("roadside", "horizon", "plaza")) {
            & $python (Join-Path $root "integrations/$adapter.py") $prepared $reportFile
            if ($LASTEXITCODE) { throw "$adapter verification failed" }
        }
        Write-Host "Local packages in $env:ACRXS_WORK\acr\additive\dist"
    }
    finally {
        Pop-Location
    }
}
finally {
    foreach ($key in $backup.Keys) {
        [Environment]::SetEnvironmentVariable($key, $backup[$key], "Process")
    }
}

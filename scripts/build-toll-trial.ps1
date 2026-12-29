#requires -Version 7.0
# Rehearse the reviewed two-station option against an archived Skyline control.
# Use a fresh PowerShell process. Never install, switch the registry or launch ACR.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Control,
    [string]$Game = $env:ACR_GAME_DIR,
    [string]$Usmap = $env:ACR_USMAP,
    [string]$Retoc = ".work/acr/bin/retoc.exe",
    [switch]$Buildings,
    [switch]$Environment
)
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$root = (Get-Location).Path
$controlPath = (Resolve-Path -LiteralPath $Control).Path
$prev = Split-Path -Parent $controlPath
if ((Split-Path -Parent $prev) -ne (Resolve-Path .work/acr/checks).Path) {throw "Use a local archived check"}
$job = Join-Path (Split-Path -Parent $prev) ([guid]::NewGuid().ToString("N"))
$work = Join-Path "$env:LOCALAPPDATA/Touge/builds" ([guid]::NewGuid().ToString("N"))
$env:ACRXS_WORK = $work
$Game = (Resolve-Path -LiteralPath $Game).Path
$env:ACR_USMAP = (Resolve-Path -LiteralPath $Usmap).Path
$Retoc = (Resolve-Path -LiteralPath $Retoc).Path
if ((Get-FileHash -LiteralPath $Retoc).Hash -ne "6E9B61E1B92C0FC1B5F3FB4401673462E6525B287371AED325DE6D73750E9425") {throw "Unexpected packer"}
$tree=(Resolve-Path .work/acr/ACRMapGenerator).Path
$builder=Join-Path $tree 'builder'
$env:DOTNET_ROOT=(Resolve-Path .work/acr/dotnet).Path
$env:PATH="$env:DOTNET_ROOT;$env:PATH"
$env:DOTNET_CLI_HOME=(Resolve-Path .work/acr/dotnet-home).Path
$env:NUGET_PACKAGES=(Resolve-Path .work/acr/nuget).Path
$env:DOTNET_CLI_TELEMETRY_OPTOUT="1"
$env:DOTNET_GCHeapHardLimit='1B0000000'
$env:DOTNET_GCConserveMemory='6'
$env:DOTNET_GCServer='0'
$env:DOTNET_DbgEnableMiniDump='0'
$env:OPENBLAS_NUM_THREADS='1'
$env:PYTHONPATH="$root;$root/src;$tree/src"
$python=(Resolve-Path .venv/Scripts/python.exe).Path
$spec=Join-Path $job 'spec/tougeskylinepilot.json'
$prepared=Join-Path $job 'ir/TougeSkylinePilot'
$env:ACR_GAME_DIR=Join-Path $work 'acr/additive/vanilla'
if((git -C $tree rev-parse HEAD) -ne 'a956e4851bda3d8bf821878a00b4a785a4122e81' -or (git -C $tree status --porcelain -- builder)) {throw 'Unexpected builder'}
$trial = if ($Environment) {'scenery'} elseif ($Buildings) {'building'} else {'toll'}
Write-Output "Private trial $job/$trial-trial.json"
& $python -m "scripts.${trial}_trial" --prepare $controlPath $job $work
if($LASTEXITCODE){throw 'Private preparation failed'}
$source = (Get-Item -LiteralPath (Get-Content -LiteralPath $controlPath -Raw | ConvertFrom-Json).report).Directory.Parent.Parent.FullName

& $python -m touge.preview $prepared $spec
if($LASTEXITCODE){throw 'Missing menu'}
Set-Location -LiteralPath $work
foreach ($tool in 'acr-additive','acr-ref') {
 $folder=Join-Path $work "bin/$tool"
 New-Item -ItemType Directory -Path $folder |Out-Null
 if ((Get-FileHash -LiteralPath "$source/bin/$tool/oodle-data-shared.dll").Hash -ne "CBA19529D0A3B5EC9C630E95652AF01E123AE29A34A8A5F7507F5BCF23D9E82B") {throw "Missing local library"}
 Copy-Item -LiteralPath "$source/bin/$tool/oodle-data-shared.dll" -Destination $folder
 $project=if ($tool -eq 'acr-ref') { "$work/touge-vista-src/tools/acr-ref/AcrRef.csproj" } else {"$builder/tools/acr-additive/AcrAdditive.csproj"}
 & dotnet publish $project -c Release --nologo -v q -o $folder -p:NuGetAudit=false --source "$env:NUGET_PACKAGES" |Tee-Object -FilePath "$work/$tool.log" | Select-Object -Last 1
 if($LASTEXITCODE){throw "publish failed $tool"}
}
$ref="$work/bin/acr-ref/acr-ref.exe"
& $ref uv-fit "$prepared/collision.glb" *> "$job/uv-fit.log"
if($LASTEXITCODE){throw 'UV fit'}
& $ref stage-fit --ir-root "$job/ir" --out "$job/fit.json" --max-length 15000 --margin 600
if($LASTEXITCODE -or (Get-Content "$job/fit.json" -Raw|ConvertFrom-Json).stages[0].status -ne 'ok'){throw 'Stage fit'}
& "$work/bin/acr-additive/acr-additive.exe" usmap-check --usmap $env:ACR_USMAP --game $Game
if($LASTEXITCODE){throw 'mapping check'}
$env:ACRXS_TOOLS_READY="1"
Write-Output 'Extracting isolated inputs'
& "$builder/mods/stage/build.ps1" -Game $Game -Retoc $Retoc -ExtractOnly *> "$work/extract.log"
if($LASTEXITCODE){throw 'clean game view'}
Write-Output 'Starting native package'
& "$builder/mods/additive/build.ps1" -Stages $spec -Game $Game -Retoc $Retoc -Prefix zz_touge -Verify -SkipToolBuild 2>&1 | Tee-Object -FilePath "$work/package.log" | Out-Null
if($LASTEXITCODE){throw 'Package verification failed'}
Write-Output 'Native package complete'
Get-Content "$work/package.log" -Tail 5
foreach ($item in Get-ChildItem -LiteralPath "$work/acr/additive/dist" -Filter "*.utoc") {
    & $Retoc verify $item.FullName
    if ($LASTEXITCODE) {throw "Container verification failed"}
}
Set-Location -LiteralPath $root
& $python -m "scripts.${trial}_trial" --verify "$job/$trial-trial.json" | Tee-Object -FilePath "$job/$trial-comparison.json"
if ($LASTEXITCODE) {throw "Toll comparison failed"}
Write-Output "Private comparison $job/$trial-comparison.json"

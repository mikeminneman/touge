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
    [string]$Retoc = $env:RETOC,
    [switch]$SlimMarkers,
    [switch]$MarkerFinish,
    [switch]$CompactSurface,
    [switch]$Aprons,
    [switch]$Foothills,
    [switch]$Fixtures,
    [switch]$SignFinish,
    [ValidateSet("measured","survey")][string]$PathFence,
    [switch]$UtilitySpans,
    [string]$UtilityCameraControl,
    [string]$ParkControl,
    [switch]$ApronEdges,
    [switch]$ApronReview,
    [switch]$BranchApron,
    [switch]$SlipRoad,
    [switch]$ForkPaint,
    [switch]$CenterDashes,
    [switch]$IslandFinish,
    [switch]$ApproachPaint,
    [switch]$TurnPaint,
    [switch]$TaperedMedian,
    [ValidateSet('section', 'both')][string]$GutterExtension,
    [string]$SouthDashesReference,
    [string]$InscriptionReference,
    [string]$VermilionReference,
    [string]$WhiteReference,
    [string]$FlankReference,
    [string]$CopingControl,
    [string]$ChordControl,
    [ValidateSet("core", "extended")][string]$FlankTrial = "extended",
    [switch]$Island,
    [switch]$Grove,
    [switch]$CanopyShade,
    [switch]$GroveDetail,
    [ValidateSet("0.73","0.93")][string]$LeafStrength = "0.93",
    [switch]$TerrainGuard,
    [switch]$Gutters,
    [string]$PlantPlan,
    [string]$MinamiStand,
    [switch]$Review,
    [ValidateRange(1,9999)][int]$ArchiveNumber,
    [switch]$CompareInstalled,
    [ValidateRange(400, 800)][int]$WorldMarginM = 400,
    [ValidateSet("off", "lean", "balanced", "refined")][string]$Relief = "off",
    [ValidateSet("source", "lean", "balanced")][string]$Ridge = "source",
    [ValidateSet("source", "lean", "balanced", "weathered", "compact")][string]$Walls = "source",
    [string]$GroveFinishReference,
    [switch]$GradedCoping
)
$ErrorActionPreference = "Stop"
if ($Review -and -not $Package) { throw "Use -Review with -Package for a verified stage" }
$servicePark = 'MonteCarloServicePark'
if ($ParkControl) {
    if (-not ($Package -and $Gutters -and $SlimMarkers -and $CompactSurface -and $Aprons) -or $Id -cne 'TougeSkylinePilot') {
        throw "-ParkControl requires the Skyline package with gutters, slim markers, compact display and aprons"
    }
    $ParkControl = (Resolve-Path -LiteralPath $ParkControl).Path
    $parkHash = (Get-FileHash -LiteralPath $ParkControl -Algorithm SHA256).Hash.ToLowerInvariant()
    $servicePark = 'WalesServicePark'
}
if ($MarkerFinish -and -not $SlimMarkers) { throw "-MarkerFinish requires -SlimMarkers" }
if ($PathFence) {
    if (-not ($CompactSurface -and $Package)) {
        throw "-PathFence needs -CompactSurface and -Package for display and replay checks"
    }
    $PathFence = $PathFence.ToLowerInvariant()
}
if ($UtilityCameraControl) {
    if (-not ($UtilitySpans -and $SlimMarkers -and $CompactSurface -and $Package)) {
        throw "-UtilityCameraControl requires -Package, -UtilitySpans, -SlimMarkers and -CompactSurface for final camera checks"
    }
    $UtilityCameraControl = (Resolve-Path -LiteralPath $UtilityCameraControl).Path
    $cameraControlHash = (Get-FileHash -LiteralPath $UtilityCameraControl -Algorithm SHA256).Hash.ToLowerInvariant()
}
if ($ArchiveNumber -and -not $Review) { throw "-ArchiveNumber needs -Review" }
if ($CompareInstalled -and (-not $ArchiveNumber -or $Id -ne "TougeSkylinePilot")) {
    throw "Use -CompareInstalled with a numbered Skyline archive"
}
if ($ApronEdges -and -not $Aprons) { throw "-ApronEdges requires -Aprons" }
if ($SlipRoad -and -not $BranchApron) {
    throw "-SlipRoad requires -BranchApron"
}
if ($BranchApron -and -not $ApronReview) {
    throw "-BranchApron requires -ApronReview"
}
if ($ApronReview -and -not ($ApronEdges -and $Island -and $CompactSurface)) {
    throw "-ApronReview requires -ApronEdges, -Island and -CompactSurface"
}
if ($ForkPaint -and -not ($Aprons -and $CompactSurface)) {
    throw "-ForkPaint requires -Aprons and -CompactSurface"
}
if ($IslandFinish -and -not ($Package -and $BranchApron -and $Gutters)) {
    throw "-IslandFinish requires -Package, -BranchApron and -Gutters"
}
if ($ApproachPaint -and -not ($BranchApron -and $Gutters)) {
    throw "-ApproachPaint requires -BranchApron and -Gutters"
}
if ($TurnPaint -and (-not ($Package -and $ApproachPaint -and $SlipRoad) -or $Id -cne 'TougeSkylinePilot')) {
    throw "-TurnPaint requires the Skyline package with -ApproachPaint and -SlipRoad"
}
if ($PSBoundParameters.ContainsKey('GutterExtension') -and (-not $TaperedMedian -or $GutterExtension -cnotin @('section', 'both'))) {
    throw "-GutterExtension requires -TaperedMedian and one of section or both"
}
if ($TaperedMedian -and -not ($TurnPaint -and $IslandFinish)) {
    throw "-TaperedMedian requires -TurnPaint and -IslandFinish"
}
if ($CenterDashes -and -not ($Aprons -and $CompactSurface)) {
    throw "-CenterDashes requires -Aprons and -CompactSurface"
}
if ($GradedCoping -and -not $CopingControl) { throw "-GradedCoping requires -CopingControl" }
if ($CopingControl) {
    if (-not ($Package -and $Gutters -and $Aprons -and $SlimMarkers -and $CompactSurface)) {
        throw "-CopingControl needs a registered, compact build with gutters, paving and slim markers"
    }
    $CopingControl = (Resolve-Path -LiteralPath $CopingControl).Path
    $copingHash = (Get-FileHash -LiteralPath $CopingControl -Algorithm SHA256).Hash.ToLowerInvariant()
}
if ($ChordControl) {
    if (-not ($Package -and $Gutters -and $Aprons -and $SlimMarkers -and $CompactSurface)) {
        throw "-ChordControl needs a registered, compact build with gutters, paving and slim markers"
    }
    $ChordControl = (Resolve-Path -LiteralPath $ChordControl).Path
    $chordHash = (Get-FileHash -LiteralPath $ChordControl -Algorithm SHA256).Hash.ToLowerInvariant()
}
if ($PSBoundParameters.ContainsKey("FlankTrial") -and -not $FlankReference) {
    throw "-FlankTrial needs a matching -FlankReference"
}
# Every post-approach edit compares against the same registered, untreated job.
if ($SouthDashesReference -and -not $CenterDashes) { throw "-SouthDashesReference needs -CenterDashes" }
$roadCuts = [ordered]@{
    south_dashes = $SouthDashesReference
    inscription = $InscriptionReference
    vermilion = $VermilionReference
}
$cutNames = @($roadCuts.Keys | Where-Object { $roadCuts[$_] })
if ($cutNames.Count) {
    if (-not ($Package -and $Gutters)) { throw "Road marking references need -Package and -Gutters" }
    $cutPaths = @($cutNames | ForEach-Object {
        (Resolve-Path -LiteralPath $roadCuts[$_]).Path
    } | Select-Object -Unique)
    if ($cutPaths.Count -ne 1) { throw "Road markings need the same untreated package" }
    $cutControl = $cutPaths[0]
    $cutHash = (Get-FileHash -LiteralPath $cutControl -Algorithm SHA256).Hash.ToLowerInvariant()
}
if ($WhiteReference) {
    if (-not ($Package -and $CompactSurface)) { throw "-WhiteReference needs -Package and -CompactSurface" }
    $WhiteReference = (Resolve-Path -LiteralPath $WhiteReference).Path
    $whiteHash = (Get-FileHash -LiteralPath $WhiteReference -Algorithm SHA256).Hash.ToLowerInvariant()
}
if ($GroveFinishReference) {
    if (-not ($Package -and $Grove -and $WhiteReference)) {
        throw "-GroveFinishReference requires -Package, -Grove and -WhiteReference"
    }
    $GroveFinishReference = (Resolve-Path -LiteralPath $GroveFinishReference).Path
    $groveControlHash = (Get-FileHash -LiteralPath $GroveFinishReference -Algorithm SHA256).Hash.ToLowerInvariant()
}
if ($FlankReference) {
    if (-not ($Package -and $Aprons -and $CompactSurface)) {
        throw "-FlankReference requires -Package, -Aprons and -CompactSurface"
    }
    $FlankReference = (Resolve-Path -LiteralPath $FlankReference).Path
    $flankHash = (Get-FileHash -LiteralPath $FlankReference -Algorithm SHA256).Hash.ToLowerInvariant()
}
if ($Gutters -and -not ($SlimMarkers -and $CompactSurface -and $Aprons)) {
    throw "-Gutters requires -SlimMarkers, -CompactSurface and -Aprons"
}
if ($Island -and -not ($Fixtures -and $Aprons)) { throw "-Island requires -Fixtures and -Aprons" }
if ($SignFinish -and (-not $Fixtures -or $Id -cne "TougeSkylinePilot")) {
    throw "-SignFinish requires -Fixtures and the registered Skyline stage"
}
if ($GroveDetail -and -not $Grove) { throw "-GroveDetail requires -Grove" }
if ($PSBoundParameters.ContainsKey("LeafStrength") -and -not $GroveDetail) {
    throw "-LeafStrength requires -GroveDetail"
}
if ($TerrainGuard -and -not $CompactSurface) {
    throw "-TerrainGuard requires -CompactSurface"
}
if ($CanopyShade -and (-not $Grove -or $Relief -eq "off")) {
    throw "-CanopyShade requires -Grove and a registered -Relief profile"
}
if ($Grove -and -not ($Aprons -and $Foothills -and $Ridge -eq "balanced")) {
    throw "-Grove requires -Aprons, -Foothills and -Ridge balanced"
}
if ($PSBoundParameters.ContainsKey('MinamiStand')) {
    if (-not ($MinamiStand -and $PlantPlan -and $Package -and $FlankReference) -or
        $Id -cne 'TougeSkylinePilot' -or $FlankTrial -cne 'extended' -or $GutterExtension -cne 'both') {
        throw "-MinamiStand needs the planted Skyline package with -PlantPlan, -FlankReference, -FlankTrial extended and -GutterExtension both"
    }
    $MinamiStand = (Resolve-Path -LiteralPath $MinamiStand).Path
    $minamiHash = (Get-FileHash -LiteralPath $MinamiStand -Algorithm SHA256).Hash.ToLowerInvariant()
}
if ($PlantPlan) {
    if (-not ($Package -and $CompactSurface -and $Aprons)) {
        throw "The planting plan needs the matching packaged surface and apron"
    }
    $PlantPlan = (Resolve-Path -LiteralPath $PlantPlan).Path
    $plantHash = (Get-FileHash -LiteralPath $PlantPlan -Algorithm SHA256).Hash.ToLowerInvariant()
}
$root = Split-Path -Parent $PSScriptRoot
$scratch = Join-Path $root ".work/acr"
$source = (Resolve-Path -LiteralPath $Ir).Path
if ($ArchiveNumber) {
    $projectName = (Get-Content -LiteralPath (Join-Path $source 'stage.json') -Raw | ConvertFrom-Json).id
    if ($projectName -notmatch '^[a-zA-Z0-9_-]+$') { throw "Invalid project ID" }
    $projectSite = Join-Path $root "site/generated/projects/$projectName"
    if (Test-Path -LiteralPath (Join-Path $projectSite "history/b$ArchiveNumber")) {
        throw "Archive already exists. Use a fresh number."
    }
}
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
if ($PlantPlan) {
    New-Item -ItemType Directory -Path $job -ErrorAction Stop | Out-Null
    $snapshot = Join-Path $job "plant-plan.json"
    Copy-Item -LiteralPath $PlantPlan -Destination $snapshot
    $PlantPlan = $snapshot
    if ((Get-FileHash -LiteralPath $snapshot -Algorithm SHA256).Hash.ToLowerInvariant() -ne $plantHash) {
        throw "Planting plan changed during snapshot"
    }
    if ($MinamiStand) {
        $companion = Join-Path $job "minami-stand.json"
        Copy-Item -LiteralPath $MinamiStand -Destination $companion
        $MinamiStand = $companion
        if ((Get-FileHash -LiteralPath $MinamiStand -Algorithm SHA256).Hash.ToLowerInvariant() -ne $minamiHash) {
            throw "Minami companion changed during snapshot"
        }
    }
}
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
    $prepareOptions = @()
    if ($Foothills) { $prepareOptions += '--foothills' }
    if ($Fixtures) { $prepareOptions += '--fixtures' }
    if ($SignFinish) { $prepareOptions += '--sign-finish' }
    if ($PathFence) { $prepareOptions += @('--path-fence', $PathFence) }
    if ($UtilitySpans) { $prepareOptions += '--utility-spans' }
    if ($UtilityCameraControl) { $prepareOptions += @('--utility-camera-control', $UtilityCameraControl) }
    if ($Island) { $prepareOptions += '--island' }
    if ($Grove) { $prepareOptions += '--grove' }
    if ($GroveDetail) { $prepareOptions += @('--grove-detail','--leaf-strength',$LeafStrength) }
    if ($CanopyShade) { $prepareOptions += '--canopy-shade' }
    if ($PlantPlan) { $prepareOptions += @('--plant-plan', $PlantPlan) }
    if ($MinamiStand) { $prepareOptions += @('--minami-stand', $MinamiStand) }
    if ($ChordControl) { $prepareOptions += @('--chord-control', $ChordControl) }
    if ($CopingControl) { $prepareOptions += @('--coping-control', $CopingControl) }
    if ($GradedCoping) { $prepareOptions += '--graded-coping' }
    & $python (Join-Path $root "integrations/prepare_stage.py") $source $prepared `
        --ridge $Ridge.ToLowerInvariant() --walls $Walls.ToLowerInvariant() --relief $Relief.ToLowerInvariant() @prepareOptions
    if ($LASTEXITCODE) { throw "IR preparation failed" }
    if ($SignFinish) {
        $signFile = Join-Path $prepared "render/touge_sign_finish.json"
        $signHash = (Get-FileHash -LiteralPath $signFile -Algorithm SHA256).Hash.ToLowerInvariant()
    }
    & (Join-Path $builder "scripts/gen-ir-spec.ps1") -Ir $prepared -Id $Id -ContentRoot Touge `
        -LocationRow $LocationRow -ServicePark $servicePark -OutDir $specDir -SkyTimeZone 9 -NoPlates -ReplayCameras `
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
    dotnet $ref stage-fit --ir-root $stages --out $fit --max-length $MaxLengthM --margin $WorldMarginM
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
        $renderOptions = @()
        if ($SlimMarkers) { $renderOptions += '--slim' }
        if ($MarkerFinish) { $renderOptions += '--marker-finish' }
        foreach ($key in $cutNames) {
            $renderOptions += @("--$($key.Replace('_','-'))-reference", $cutControl)
        }
        if ($WhiteReference) { $renderOptions += @('--white-reference', $WhiteReference) }
        if ($GroveFinishReference) { $renderOptions += @('--grove-finish-reference', $GroveFinishReference) }
        if ($CompactSurface) { $renderOptions += '--compact' }
        if ($TerrainGuard) { $renderOptions += '--terrain-guard' }
        if ($Aprons) { $renderOptions += '--aprons' }
        if ($ApronEdges) { $renderOptions += '--apron-edges' }
        if ($ApronReview) { $renderOptions += '--apron-review' }
        if ($BranchApron) { $renderOptions += '--branch-apron' }
        if ($SlipRoad) { $renderOptions += '--slip-road' }
        if ($ForkPaint) { $renderOptions += '--fork-paint' }
        if ($CenterDashes) { $renderOptions += '--center-dashes' }
        if ($IslandFinish) { $renderOptions += '--island-finish' }
        if ($ApproachPaint) { $renderOptions += '--approach-paint' }
        if ($TurnPaint) { $renderOptions += '--turn-paint' }
        if ($TaperedMedian) { $renderOptions += '--tapered-median' }
        if ($GutterExtension) { $renderOptions += @('--gutter-extension', $GutterExtension) }
        if ($FlankReference) {
            $renderOptions += @('--flank-reference', $FlankReference, '--flank-trial', $FlankTrial.ToLowerInvariant())
        }
        if ($Gutters) { $renderOptions += '--gutters' }
        if ($ParkControl) { $renderOptions += @('--park-control', $ParkControl) }
        if ($Grove) { $renderOptions += '--grove' }
        if ($WorldMarginM -ne 400) { $renderOptions += @('--margin', "$WorldMarginM") }
        if ($renderOptions.Count -and -not $customVista) {
            throw "Stage rendering options require the custom vista builder"
        }
        if ($customVista) {
            if ($renderOptions.Count) {
                $projectId = (Get-Content (Join-Path $prepared "stage.json") -Raw | ConvertFrom-Json).id
                if ($projectId -notmatch '^[a-zA-Z0-9_-]+$') { throw "Invalid project ID" }
                & $python (Join-Path $root "integrations/render_builder.py") $prepared --builder $builder `
                    --work $env:ACRXS_WORK --survey (Join-Path $root "data/processed/$projectId") @renderOptions
            }
            else {
                & $python (Join-Path $root "integrations/horizon_builder.py") $builder $env:ACRXS_WORK
            }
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
        $adapters = @("roadside", "horizon", "plaza", "landmarks")
        if ($Fixtures) { $adapters += "fixtures" }
        if ($PathFence) { $adapters += "path_fence" }
        if ($UtilitySpans) { $adapters += "utility_spans" }
        if ($Island) { $adapters += "island" }
        foreach ($adapter in $adapters) {
            & $python (Join-Path $root "integrations/$adapter.py") $prepared $reportFile
            if ($LASTEXITCODE) { throw "$adapter verification failed" }
        }
        if ($renderOptions.Count) {
            & $python (Join-Path $root "integrations/render_builder.py") $prepared --report $reportFile @renderOptions
            if ($LASTEXITCODE) { throw "Visual geometry or marker verification failed" }
        }
        if ($CopingControl) {
            & $python (Join-Path $root "integrations/coping_control.py") $prepared `
                (Join-Path $env:ACRXS_WORK 'touge-markers.json') (Join-Path $root "data/processed/$projectId")
            if ($LASTEXITCODE) { throw "Final coping registration failed" }
            if ((Get-FileHash -LiteralPath $CopingControl -Algorithm SHA256).Hash.ToLowerInvariant() -ne $copingHash) {
                throw "Coping control changed during packaging"
            }
        }
        $manifest = Join-Path $job 'paths.json'
        $run = [ordered]@{
            prepared=$prepared; report=$reportFile; source=(Join-Path $env:ACRXS_WORK 'acr/additive/dist')
            upstream=$revision; id=$Id; location=$LocationRow; maximum_m=$MaxLengthM
            margin_m=$WorldMarginM; ridge=$Ridge; walls=$Walls; relief=$Relief
            foothills=[bool]$Foothills
            fixtures=[bool]$Fixtures
            island=[bool]$Island; grove=[bool]$Grove; gutters=[bool]$Gutters
            canopy_shade=[bool]$CanopyShade
            grove_detail=[bool]$GroveDetail
            leaf_strength=$(if ($GroveDetail) { $LeafStrength } else { $null })
            terrain_guard=[bool]$TerrainGuard
            apron_edges=[bool]$ApronEdges
            apron_review=[bool]$ApronReview; fork_paint=[bool]$ForkPaint
            branch_apron=[bool]$BranchApron
            slip_road=[bool]$SlipRoad
            center_dashes=[bool]$CenterDashes
            compact=[bool]$CompactSurface; slim_markers=[bool]$SlimMarkers; aprons=[bool]$Aprons
        }
        if ($IslandFinish) {
            $finishFile = Join-Path $prepared "render/touge_island_finish.json"
            $run['island_finish'] = $true
            $run['island_finish_sha256'] = (Get-FileHash -LiteralPath $finishFile -Algorithm SHA256).Hash.ToLowerInvariant()
        }
        if ($TaperedMedian) {
            $medianFile = Join-Path $prepared "render/touge_tapered_median.json"
            $run['tapered_median'] = $true
            $run['tapered_median_sha256'] = (Get-FileHash -LiteralPath $medianFile -Algorithm SHA256).Hash.ToLowerInvariant()
        }
        if ($GutterExtension) {
            $extraFile = Join-Path $prepared "render/touge_gutter_extension.json"
            $run['gutter_extension'] = $GutterExtension
            $run['gutter_extension_sha256'] = (Get-FileHash -LiteralPath $extraFile -Algorithm SHA256).Hash.ToLowerInvariant()
        }
        if ($ApproachPaint) {
            $paintFile = Join-Path $prepared "render/touge_approach_paint.json"
            $run['approach_paint'] = $true
            $run['approach_sha256'] = (Get-FileHash -LiteralPath $paintFile -Algorithm SHA256).Hash.ToLowerInvariant()
            if ($TurnPaint) {
                $paint = Get-Content -LiteralPath $paintFile -Raw | ConvertFrom-Json
                if ($paint.turn_review.settings_sha256 -cnotmatch '^[0-9a-f]{64}$' -or
                    $paint.triangle_review.settings_sha256 -cnotmatch '^[0-9a-f]{64}$') {
                    throw "Missing registered branch and triangle paint"
                }
                $run['turn_paint'] = $true
                $run['turn_sha256'] = $paint.turn_review.settings_sha256
                $run['turn_rim_sha256'] = $paint.triangle_review.settings_sha256
            }
        }
        if ($SlimMarkers) { $run['markers']=Join-Path $env:ACRXS_WORK 'touge-markers.json' }
        if ($ParkControl) {
            if ((Get-FileHash -LiteralPath $ParkControl -Algorithm SHA256).Hash.ToLowerInvariant() -ne $parkHash) {
                throw "Park control changed during the build"
            }
            $run['park_control']=$ParkControl
            $run['park_control_sha256']=$parkHash
        }
        if ($MarkerFinish) {
            $markerHash=(Get-Content -LiteralPath $reportFile -Raw | ConvertFrom-Json).cell.visuals.touge_marker_finish.sha256
            if ($markerHash -cnotmatch '^[0-9a-f]{64}$') { throw "Missing marker finish digest" }
            $run['marker_finish']=$true
            $run['marker_finish_sha256']=$markerHash
        }
        if ($SignFinish) {
            & $python (Join-Path $root "integrations/sign_finish.py") $prepared $reportFile --verify
            if ($LASTEXITCODE) { throw "Final sign finish registration failed" }
            if ((Get-FileHash -LiteralPath $signFile -Algorithm SHA256).Hash.ToLowerInvariant() -ne $signHash) {
                throw "Sign finish changed during packaging"
            }
            $run['sign_finish']=$true
            $run['sign_finish_sha256']=$signHash
        }
        if ($PathFence) {
            $fence = (Get-Content -Raw -LiteralPath (Join-Path $prepared 'stage.json') | ConvertFrom-Json).validation.path_fence
            if (-not $fence.enabled -or $fence.mode -cne $PathFence -or $fence.strip_sha256 -cnotmatch '^[0-9a-f]{64}$') {
                throw "Missing or invalid path fence inventory"
            }
            $run['path_fence']=$PathFence
            $run['path_fence_sha256']=$fence.strip_sha256
        }
        if ($UtilitySpans) {
            $utility = (Get-Content -Raw -LiteralPath (Join-Path $prepared 'stage.json') | ConvertFrom-Json).validation.utility
            if (-not $utility.enabled -or $utility.strip_sha256 -cnotmatch '^[0-9a-f]{64}$') {
                throw "Missing or invalid utility span inventory"
            }
            $run['utility_spans']=$true
            $run['utility_sha256']=$utility.strip_sha256
            if ($UtilityCameraControl) {
                if ((Get-FileHash -LiteralPath $UtilityCameraControl -Algorithm SHA256).Hash.ToLowerInvariant() -ne $cameraControlHash) {
                    throw "Utility camera control changed during packaging"
                }
                $run['utility_camera_control']=$UtilityCameraControl
                $run['utility_camera_control_sha256']=$cameraControlHash
                $run['utility_camera_sha256']=$utility.camera.plan_sha256
            }
        }
        if ($ChordControl) {
            if (-not $CopingControl) {
                & $python (Join-Path $root "integrations/chord_control.py") $prepared (Join-Path $env:ACRXS_WORK 'touge-markers.json') (Join-Path $root "data/processed/$projectId")
                if ($LASTEXITCODE) { throw "Final cable registration failed" }
            }
            if ((Get-FileHash -LiteralPath $ChordControl -Algorithm SHA256).Hash.ToLowerInvariant() -ne $chordHash) {
                throw "Cable control changed during packaging"
            }
            $run['chords']=$true
            $run['chord_control']=$ChordControl
            $run['chord_control_sha256']=$chordHash
        }
        if ($CopingControl) {
            $run['coping']=$true
            $run['coping_control']=$CopingControl
            $run['coping_control_sha256']=$copingHash
            if ($GradedCoping) { $run['graded_coping']=$true }
        }
        if ($FlankReference) {
            if ((Get-FileHash -LiteralPath $FlankReference -Algorithm SHA256).Hash.ToLowerInvariant() -ne $flankHash) {
                throw "Flank reference changed during packaging"
            }
            $flankFile = Join-Path $prepared "render/touge_flank.json"
            $run['flank_trial'] = $FlankTrial.ToLowerInvariant()
            $run['flank_reference'] = $FlankReference
            $run['flank_reference_sha256'] = $flankHash
            $run['flank_sha256'] = (Get-FileHash -LiteralPath $flankFile -Algorithm SHA256).Hash.ToLowerInvariant()
        }
        if ($PlantPlan) {
            if ((Get-FileHash -LiteralPath $PlantPlan -Algorithm SHA256).Hash.ToLowerInvariant() -ne $plantHash) {
                throw "Planting plan changed during packaging"
            }
            $run['plant_plan']=$PlantPlan
            $run['plant_sha256']=$plantHash
        }
        if ($MinamiStand) {
            if ((Get-FileHash -LiteralPath $MinamiStand -Algorithm SHA256).Hash.ToLowerInvariant() -ne $minamiHash) {
                throw "Minami companion changed during packaging"
            }
            $run['minami_stand']=$MinamiStand
            $run['minami_sha256']=$minamiHash
        }
        if ($cutNames.Count) {
            if ((Get-FileHash -LiteralPath $cutControl -Algorithm SHA256).Hash.ToLowerInvariant() -ne $cutHash) {
                throw "Road marking control changed during packaging"
            }
            foreach ($key in $cutNames) {
                $register = Join-Path $prepared "render/touge_$key.json"
                $run[$key] = $true
                $run["${key}_reference"] = $cutControl
                $run["${key}_reference_sha256"] = $cutHash
                $run["${key}_sha256"] = (Get-FileHash -LiteralPath $register -Algorithm SHA256).Hash.ToLowerInvariant()
            }
        }
        if ($WhiteReference) {
            if ((Get-FileHash -LiteralPath $WhiteReference -Algorithm SHA256).Hash.ToLowerInvariant() -ne $whiteHash) {
                throw "White control changed during packaging"
            }
            $whiteFile = Join-Path $prepared "render/touge_white.json"
            $run['white_finish'] = $true
            $run['white_reference'] = $WhiteReference
            $run['white_reference_sha256'] = $whiteHash
            $run['white_finish_sha256'] = (Get-FileHash -LiteralPath $whiteFile -Algorithm SHA256).Hash.ToLowerInvariant()
        }
        if ($GroveFinishReference) {
            if ((Get-FileHash -LiteralPath $GroveFinishReference -Algorithm SHA256).Hash.ToLowerInvariant() -ne $groveControlHash) {
                throw "Grove finish control changed during packaging"
            }
            $groveFile = Join-Path $job "render/touge_grove_finish.json"
            $run['grove_finish'] = $true
            $run['grove_finish_reference'] = $GroveFinishReference
            $run['grove_finish_reference_sha256'] = $groveControlHash
            $run['grove_finish_sha256'] = (Get-FileHash -LiteralPath $groveFile -Algorithm SHA256).Hash.ToLowerInvariant()
        }
        $run | ConvertTo-Json | Set-Content -LiteralPath $manifest -Encoding utf8
        if ($GroveFinishReference) {
            & $python (Join-Path $root "scripts/compare_stages.py") $WhiteReference $GroveFinishReference --white-only
            if ($LASTEXITCODE) { throw "Grove control did not match the white trial" }
            & $python (Join-Path $root "scripts/compare_stages.py") $GroveFinishReference $manifest --grove-only
            if ($LASTEXITCODE) { throw "Grove package did not match the control" }
        }
        elseif ($WhiteReference) {
            & $python (Join-Path $root "scripts/compare_stages.py") $WhiteReference $manifest --white-only
            if ($LASTEXITCODE) { throw "White paint package did not match the control" }
        }
        elseif ($cutNames.Count) {
            $comparison = @($cutNames | ForEach-Object { "--$($_.Replace('_','-'))-only" })
            & $python (Join-Path $root "scripts/compare_stages.py") $cutControl $manifest @comparison
            if ($LASTEXITCODE) { throw "Road markings did not match the control" }
        }
        Write-Host "Private build manifest in $manifest"
        if ($Review) {
            Push-Location -LiteralPath $root
            try {
                & $python (Join-Path $root "integrations/skyline_preview.py") --manifest $manifest
                if ($LASTEXITCODE) { throw "Private build review failed" }
                if ($ArchiveNumber) {
                    & $python "integrations/archive_view.py" $manifest (Join-Path $projectSite 'stage') $ArchiveNumber
                    if ($LASTEXITCODE) { throw "Archive verification failed" }
                    if ($projectName -eq 'skyline') {
                        $historyOptions = @()
                        if ($CompareInstalled) { $historyOptions += @('--mods', (Join-Path $Game 'acr/Content/Paks/~mods')) }
                        & $python "scripts/skyline_history.py" @historyOptions
                        if ($LASTEXITCODE) { throw "Archive saved. Check the build catalog and local game receipt." }
                    }
                }
            }
            finally { Pop-Location }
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

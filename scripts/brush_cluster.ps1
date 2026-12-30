#requires -Version 7.6
<#
Run the pinned ACR reader and cluster self-test on the original Minami bamboo pilot.
Read-only. No game data, package writer, renderer or custom HISM implementation.
pwsh -NoProfile -File scripts/brush_cluster.ps1 -InputFile .work/reviews/brush/pilot2/instances.json
#>
param([Parameter(Mandatory)][string]$InputFile, [switch]$Thicket)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$work = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../.work'))
$pilotHash = '1dd48fe5421a164cc033a91e8ae7ce8def0103bd4e4cb268e0d359d039cdc2e3'
if ($Thicket) { $pilotHash = '0ed231c08ec8591c1f14f6e65770ba5b48e4372b98dc0cfb71176a12d8a84579' }
$builderHash = '32337870f1deadd2159022a61012c28f0ec29eceaea99f536f7641efbb678e00'

function Get-BrushFile([string]$Path, [string]$Digest) {
    $file = Get-Item -LiteralPath $Path -Force
    if ($file -isnot [IO.FileInfo] -or
        -not $file.FullName.StartsWith($work + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Expected a local file under the project .work directory'
    }
    for ($item = $file.Directory; $null -ne $item; $item = $item.Parent) {
        if ($item.LinkTarget) { throw 'Unexpected directory link in brush path' }
        if ($item.FullName -eq $work) { break }
    }
    if ($file.LinkTarget -or (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash -ne $Digest) {
        throw "Unregistered brush input or builder: $($file.Name)"
    }
    return $file.FullName
}

# The exact receipt binds the original full plant plan, frame, two GLB hashes,
# prototype envelope and all 64 poses. Never accept an edited receipt on trust.
$path = Get-BrushFile $InputFile $pilotHash
$data = Get-Content -Raw -LiteralPath $path | ConvertFrom-Json -AsHashtable
$builder = 'acr/ACRMapGenerator/builder/tools/acr-ref/bin/Release/net10.0/win-x64/acr-ref.dll'
$dll = Get-BrushFile (Join-Path $work $builder) $builderHash
$assembly = [Reflection.Assembly]::LoadFrom($dll)
$version = [Reflection.CustomAttributeExtensions]::GetCustomAttribute(
    $assembly, [Reflection.AssemblyInformationalVersionAttribute]).InformationalVersion
if ($version -ne '0.1.0-beta.1+a956e4851bda3d8bf821878a00b4a785a4122e81') { throw 'Unexpected builder version' }
$gameType = $assembly.GetType('AcrRef.GameMeshInstances', $true)
$mesh = [Activator]::CreateInstance($gameType.GetNestedType('MeshInfo'))

# Read the same two primitives as the upstream GLB importer. Verify the union
# of both detail levels against the registered ENU bounds to float32 precision.
$lower = [double[]]::new(3)
$upper = [double[]]::new(3)
[Array]::Fill[double]($lower, [double]::PositiveInfinity)
[Array]::Fill[double]($upper, [double]::NegativeInfinity)
$models = foreach ($key in 'mesh', 'reduced') {
    $hash = $data[$key + '_sha256']
    $file = Get-BrushFile (Join-Path ([IO.Path]::GetDirectoryName($path)) $data[$key]) $hash
    $reader = [Activator]::CreateInstance($assembly.GetType('AcrRef.Glb'), [object[]]@([string]$file))
    $primitives = @($reader.Primitives($true))
    $p = $primitives[0]
    $vertices = [int]($p.Positions.Length / 3)
    $triangles = [int]($p.Indices.Length / 3)
    if ($primitives.Count -ne 1 -or $p.Mesh -ne 'bamboo' -or $p.Material -ne 'bamboo' -or
        $p.Color.Length -ne 4 * $vertices -or $p.Indices -ge $vertices) { throw "Invalid $key primitive" }
    if ($key -eq 'mesh' -and ($vertices -ne $data.vertices -or $triangles -ne $data.triangles)) {
        throw 'Unexpected LOD0 counts'
    }
    for ($i = 0; $i -lt $p.Positions.Length; $i += 3) {
        $enu = $p.Positions[$i], (-$p.Positions[$i+2]), $p.Positions[$i+1]
        foreach ($axis in 0..2) {
            $lower[$axis] = [Math]::Min($lower[$axis], [double]$enu[$axis])
            $upper[$axis] = [Math]::Max($upper[$axis], [double]$enu[$axis])
        }
    }
    [ordered]@{file = $data[$key]; sha256 = $hash; vertices = $vertices; triangles = $triangles}
}

# Change both prototype and poses from ENU metres to east/south/up cm. Up is
# relative to the pilot origin. This local test needs no game coordinates.
$mesh.Path = $data.mesh
$mesh.Lod0Vertices = $data.vertices
$mesh.Lod0Triangles = $data.triangles
$mesh.LodCount = $models.Count
foreach ($axis in 0..2) {
    $lo, $hi = $data.bounds[$axis], $data.bounds[$axis + 3]
    if ([Math]::Abs($lower[$axis] - $lo) -gt 2e-6 -or [Math]::Abs($upper[$axis] - $hi) -gt 2e-6) {
        throw 'Plant extents have changed'
    }
    $mesh.Origin[$axis] = ($hi + $lo) * 50
    $mesh.Extent[$axis] = ($hi - $lo) * 50
    $mesh.Radius += $mesh.Extent[$axis] * $mesh.Extent[$axis]
}
$mesh.Origin[1] *= -1
$mesh.Radius = [Math]::Sqrt($mesh.Radius)
$matrices = [Collections.Generic.List[double[]]]::new()
foreach ($pose in $data.positions) {
    $east, $north, $up, $yaw, $scale = [double[]]$pose
    $c = [Math]::Cos($yaw) * $scale
    $s = [Math]::Sin($yaw) * $scale
    $m = [double[]]($c, (-$s), 0, 0, $s, $c, 0, 0, 0, 0, $scale, 0,
                    ($east * 100), (-$north * 100), ($up * 100), 1)
    if ($gameType.GetMethod('Det').Invoke($null, (,$m)) -le 0) { throw 'Mirrored or singular placement' }
    $matrices.Add($m)
}

# Exercise the upstream control, then pass the real poses to Tree.Build. Use
# exactly the leaf capacity and branching factor from GameMeshInstances.Write.
$n = $matrices.Count
$perLeaf = [Math]::Clamp([int][Math]::Floor(16384.0 / $mesh.Lod0Vertices), 1, 1024)
$control = $gameType.GetMethod('SelfTestTree').Invoke($null, @($n, $perLeaf, 20261229))
if ($control.Item1) { throw $control.Item1 }
$build = $gameType.GetNestedType('Tree').GetMethod('Build')
$tree = $build.Invoke($null, @($matrices, $mesh, $perLeaf, 16))
$leaves = @($tree.Nodes | Where-Object FirstChild -lt 0)
$largest = ($leaves | ForEach-Object { $_.LastInstance - $_.FirstInstance + 1 } | Measure-Object -Maximum).Maximum
if ($largest -gt $perLeaf) { throw 'Oversized leaf' }
foreach ($node in $tree.Nodes) {
    if ($node.LastChild - $node.FirstChild + 1 -gt 16) { throw 'Oversized branch' }
}
if ($tree.Order.Count -ne $n -or (Compare-Object (0..($n-1)) $tree.Order)) { throw 'Invalid instance order' }

# Reuse the pinned self-test's in-memory validation. TreeProblem checks all
# corners against leaf bounds and exact coverage in the reordered arrays.
$parsed = [Activator]::CreateInstance($gameType.GetNestedType('Parsed', 'NonPublic'))
$parsed.Built = $parsed.ToRender = $n
$parsed.Sorted = $parsed.Reorder = [int[]](0..($n-1))
foreach ($i in $tree.Order) { $parsed.Matrices.Add($matrices[$i]) }
$parsed.Nodes = $tree.Nodes
$top = $tree.Nodes[0]
$parsed.BuiltBounds = [double[]]($top.Min.X, $top.Min.Y, $top.Min.Z, $top.Max.X, $top.Max.Y, $top.Max.Z)
$test = $gameType.GetMethod('TreeProblem', [Reflection.BindingFlags]'Static,NonPublic')
$issue = $test.Invoke($null, @($parsed, $mesh))
if ($issue) { throw $issue }

[ordered]@{
    check = 'CPU reader and cluster checks only. No cooking, game placement, serialization or GPU measurement.'
    version = $version
    assembly_sha256 = $builderHash
    input_sha256 = $pilotHash
    checked_models = $models
    instances = $n
    all_visible_lod0_triangles = $n * $mesh.Lod0Triangles
    all_visible_reduced_triangles = $n * $models[1].triangles
    max_instances_per_leaf = $perLeaf
    largest_leaf = [int]$largest
    leaves = $leaves.Count
    nodes = $tree.Nodes.Count
    root_east_south_up_cm = $parsed.BuiltBounds
    matrix_bytes = 128 * $n
    node_bytes = 64 * $tree.Nodes.Count
    sorted_and_reorder_bytes = 8 * $n
    passed = $true
} | ConvertTo-Json -Depth 3

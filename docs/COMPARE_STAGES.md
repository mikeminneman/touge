# Compare two private Touge builds

Use [compare_stages.py](../scripts/compare_stages.py) after a private package
build to check what actually changed. It reads existing additive build receipts,
prepared meshes and local containers. It does not invoke a builder, visit the
installation, copy assets or write files. The original
[repeatability check](../scripts/check_repeatability.py) covers a separate
question, whether two fresh source exports agree.

## Run locally

Use the two `paths.json` locations printed by the private builder. This example
assigns them to PowerShell variables.

```powershell
$before = ".work/acr/checks/CONTROL/paths.json"
$after = ".work/acr/checks/TRIAL/paths.json"
uv run --frozen python scripts/compare_stages.py $before $after
uv run --frozen python scripts/compare_stages.py $before $after --material-only --json
```

The first build is the control. The second is the candidate. Optional
`--max-mib 700` sets a six-file budget in MiB. There is no default package
size cap. The default merged visual budget is 3,000,000 triangles. Set a
different limit with `--max-triangles`. Only the candidate affects budget
exit status.

| Exit | Meaning |
|---|---|
| 0 | Both inputs validated and the selected checks passed. |
| 1 | Candidate over budget or unexpected changes with `--material-only`. |
| 2 | Invalid arguments, missing files, stale registration or failed validation. |

Markdown shows changes, measurements, effective options and SHA-256 prefixes.
JSON includes full digests and ordered before/after pairs. Omitted optional
settings are inferred from the prepared layers where possible. A missing
value means unknown. No raw paths, author names, call text or asset references
are printed. Keep manifests, reports and packages in their existing private
locations.

## What a match means

- The tool reruns [visual_cost](../integrations/visual_cost.py) against the
  six files and checks complete BC1 mip chains in the stage container. It
  compares any saved `paths.cost.json` to the fresh audit. Without that file
  the summary explicitly reports the missing historical cost receipt.
- Stage ID, package root, sibling report, success checks, uncropped collision
  and physical triangle counts must agree. The tool reads the actual pavement,
  paint and ground arrays and checks their registered position hashes. It
  verifies registered compact, paving, drain, paint and forest layers when
  present, plus marker anchors and native planting plans.
- A matching local history index supplies the archive number and original
  source mesh and road digests. The key is the report hash. The tool checks
  linked stage, render, marker and cost identities. These archived source
  digests describe the historical inputs. The current survey directory need
  not match an older build. Unindexed builds retain their measured grid and
  collision hashes but lack independent history evidence.
- A material-only trial should retain the driving mesh, placements and
  transforms, route, timing gates, pace calls and their mapped rows. It also
  guards display geometry and assignments such as centre dashes. A changed
  enclosing file digest alone can result from another layer's new reference.
  Marker comparisons use the placements after checking their stage binding.
  Container digests can vary across independent package runs.
- The portable comparison covers Touge's additive three-surface builds with
  the custom vista. It does not reproduce the import from scratch, attest
  every packed vertex, establish driver safety or measure runtime performance.
  Merged and instanced triangle counts are separate. Texture payload bytes
  describe packaged mip blocks, without a runtime memory estimate. When
  a validated post plan places edge markers, the comparison includes the
  [embedded post texture](DELINEATORS.md) in addition to the prepared DDS
  layers. Marker shape changes disqualify a material-only comparison.

The local Skyline B16 to B17 comparison identified a paint reassignment and
41,543 fewer package bytes. B17 to B18 changed five roadside maps and the
vista texture. The material-only check passed with the same 4,746,359
collision triangles, 8,324 object placements, 502 markers, 98 corner calls
and four timing gates. Both packages totalled 733,490,539 bytes.

B19 changed the compact terrain, render layer indices, distant forest
mesh file and forest texture. The visual count rose by 41,419 to 2,953,174.
The package grew by 7,233,535 bytes. The driving mesh, placements, calls
and timing still matched B18. Reindexed faces can change the mask hash
even when their counts and geographic locations stay the same.

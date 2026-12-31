# Do the three groundcover models fit the native mesh conventions?

**Geometry and texture metadata fit. Handedness and placement need work.** The private CPU study exercised all nine original Skirt, Leaf and Straw inputs. It found a reversed texture direction on 114 of 246 triangles under the writer's fixed positive tangent sign. A temporary signed copy corrects all 114 under the tested mathematical convention. The existing writer still rejects the full selection and its mat cull category.

The [readiness inventory](SKY_READINESS.md) explains why this matters. The strict proposal uses these three shapes for 715,672 roots. The calculation below counts authored mesh triangles once per detail level. It says nothing about how many are visible in a frame.

## Reproduce offline

Run from the checkout. The private replay requires the original Touge mat kit, registered V7 planting ticket and its eleven original layers declaring mat distances, and the .NET 10 SDK in the local tools tree. The public numeric tests use synthetic inputs and the repository's own source.

```powershell
uv run --frozen pytest -q tests/test_sky_matfit.py
uv run --frozen python -m integrations.sky_matfit
$env:TOUGE_MATFIT_REPLAY = "1"
uv run --frozen pytest -q tests/test_sky_matfit.py
Remove-Item Env:TOUGE_MATFIT_REPLAY
```

Only the diagnostic directory under `.work/skyline/lab/matfit/` receives outputs. The result is a content-addressed JSON receipt. A temporary console uses only the .NET framework. NuGet package sources are cleared. It receives original JSON and texture metadata through standard input. Its temporary arithmetic arrays, source and compiled console are discarded. No editor, game files, saved stage, packages, renderer or GPU take part. All existing writer and kit bytes stay unchanged.

The probe verifies normalized source hashes before extracting the original model constructor, union bounds, detail thresholds, signed-byte vector packing and texture metadata guard. It excludes the package and game-dependent methods. Python independently checks geometry, derivatives, mip lengths and culling. The matched private report has SHA-256 `d0fb4811d73c61ff408a9f4f3f63a7153219192646faa17ea1a1ba61a8b93213`.

## Geometry

Each shape uses one full-precision UV channel. Local model coordinates are east, south and up in centimetres. Reported origins and extents are east, up and south in metres. There is no geographic height change. The union bounds agree with preview values within one micrometre. Detail thresholds remain 1, 0.105 and 0.043. Input positions, indices and UVs round-trip at their authored precision. No triangle spans atlas quadrants.

| Per shape | Vertices | Triangles | Facing opposite V with the fixed sign | Sign bytes changed in the copy |
|---|---:|---:|---:|---:|
| Near | 72 | 46 | 22 | 34 |
| Middle | 42 | 26 | 12 | 20 |
| Far | 20 | 10 | 4 | 8 |
| All three shapes together | 402 | 246 | 114 | 186 |

The maximum angular difference between independently computed and packed normal or tangent vectors is 0.322° rounded up. The largest absolute dot product between normalized packed tangent and normal is below 0.0084. Small vector quantization errors cannot explain a reversed direction.

## Why the sign works

For one face let `e,f` be triangle edges and `a,b` the corresponding UV differences. Write `D = a.x b.y − a.y b.x`. The two position derivatives are

```text
U = (e b.y − f a.y) / D
V = (f a.x − e b.x) / D
U × V = (e × f) / D
```

This constructor uses the opposite geometric normal, proportional to `−(e × f)`. Thus `(N × U) · V = N · (U × V)` has sign `−sign(D)` for the single face. Projecting U off the normal does not change that cross product. With a reconstructed bitangent `B = s (N × T)`, the face therefore needs `s = −sign(D)`. A different normal or UV convention requires its own derivation.

The diagnostic C# routine checks that all incident faces require the same sign at each vertex. A conflict would require a seam split and stops the diagnostic. On a detached eight-byte basis per vertex the experiment updates only byte 7, normal W, from +127 to −127 where needed. The independent Python check compares all other bytes and requires one sign per triangle. None of the nine inputs needs a split.

### The interiors matter

Vertex agreement alone does not prove that the interior is consistent after smoothing and quantization. For nonnegative barycentric weights `w` summing to one, use the actual signed-byte values divided by 127. Let `N(w) = Σ wᵢ Nᵢ` and likewise for T. For each triangle the probe checks all nine coefficients

```text
s (Nᵢ × Tⱼ) · normalize(V)
```

Their weighted sum with weights `wᵢ wⱼ` gives the signed V projection anywhere on the triangle. Every coefficient is positive, with a minimum of 0.30254. The U check uses all 27 coefficients

```text
(Nᵢ × Tⱼ) · (Nₖ × normalize(U))
```

Their weighted sum with weights `wᵢ wⱼ wₖ` equals the projected tangent's U component multiplied by the squared normal length. The minimum is 0.49437. Both bounds cover the complete continuous face, including edges. A failed coefficient test would mean the certificate is inconclusive. The check covers positive normalization and reorthogonalizing T against N. It does not model arbitrary runtime instance reflections, double-sided material flips or the engine shader.

## Material and placement limits

The three 1024² maps each contain 11 complete mip levels. Colour uses legacy DXT5 with the Touge sRGB convention. Normal uses linear BC3 and specular data uses linear BC1. All 33 levels decode on the CPU. The console applies the original texture metadata predicate to that independent result. The native DDS parser, material parent, actual texture binding and lighting remain untested.

For scale, 61.21% of top-level colour pixels have alpha at least 26/255. On this mask, the 95th percentile of `abs(2G/255 − 1)` in the normal map is 0.427. The atlas contains substantial directional detail, so a reversed bitangent could affect lighting. That is a risk estimate under the stated channel convention.

The unmodified writer excludes `mat_kit_sha256` from its ticket schema and has no registered mat model names. Its metadata reader rejects the `mat` key independently on all eleven layers. The existing preview reader expands that key in memory. It retains 384 m cells, 635,617 mat roots at 70–105 m and 80,055 at 45–70 m. Two more layers contain 8,287 Cover instances and carry an unused mat key. No replacement ticket is emitted.

Any future integration needs an explicit, separately registered model and cull path, a check of the native texture and tangent conventions, and fresh package, placement and drive tests. This study changes none of those gates.

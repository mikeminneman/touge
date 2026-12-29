# Verify the Nagao return trees against Fuji

[View the four-tree trial](http://127.0.0.1:8711/generated/crown/v3/index.html?take=edge&extra=four&split=0) · [Fuji in motion](http://127.0.0.1:8711/fuji-drive.html?view=N6200) · [Survey credits](../DATA_SOURCES.md)

Build both plans from one fresh unplanted Skyline control. The parent is the lean Green Banks proposal with nine added bench trees. Run the existing `integrations/visual_fringe.py` once per register, always on the parent. Use `routes/skyline.fringe.toml --cap 11` for the original 20 and `routes/skyline.fringe15.toml --cap 15` for 24. The last four positions use upper returns at local maxima on FY2019 LP Ground sheets 08MF7046 and 08MF7047. They represent possible crowns. Trunks and species are inferred. The source is Virtual Shizuoka, Shizuoka Prefecture via AIGID, CC BY 4.0, processed by Touge. The geometry uses local east, north and up in metres from the original EPSG:6676 survey origin. Sightlines use the independent GSI Kengamine reference at 3,776 m and the highest sampled relief vertex.

## Reproduce the comparison

Use the manifest, archived bN folder, matching stage preview, survey directory, Green Banks parent directory containing lean.json and upper/, both finished plan paths and a new ignored output directory. The preview must be the one that registered the plans. It can be the archive if that was used throughout.

```powershell
.work/tools/uv.exe run --frozen python scripts/fuji_plan.py $manifest $archive $preview $survey $green $standard $extended $output
```

This checks the plan digests and membership, the two registers, the ordered stem coordinates, vegetation sites, report, guide and preview. It writes two local comparisons. Both use the same low plants and the actual nine-tree parent. The earlier state in historical Trackside v3/v4 is unchanged. The standard scanner still expects exactly 20 trees. Only the second invocation passes `--fringe15-proof` with the verified plan and stage identities, original 20 tree envelopes and four additions. A mismatched file or missing pin stops the run.

A successful run writes `comparison.json` beside the two scan folders. The three CSV files must agree byte for byte between 20 and 24 trees. A rejected run leaves the inputs and available diagnostics for inspection. Use a new output directory for a retry. The B23 replay produced 7,934 candidate rows per eye and no changes. Those row counts come from screening both directions every metre. The centre and two low eyes use 80° and 65° horizontal fields of view with a fixed angular grid over the high terrain. Counts measure sampled geometric visibility. They do not measure image quality, atmospheric visibility, occlusion by individual leaves or game performance.

```powershell
.work/tools/uv.exe run --frozen pytest -q tests/test_fuji_plan.py tests/test_fuji_windows.py tests/test_visual_fringe15.py
node --test site/fuji-scan.test.mjs
```

## Decision

The four trees break up the lower forest edge on the 404 m reverse view. The two-tree variant leaves more of the bare left slope visible. Four use 5,120 additional nominal full-detail reference triangles and an estimated 544 bytes of instance records, with no extra merged faces or textures. The local browser uses original proxies. The return view still needs a drive check. To roll back, use the 11-tree register on a freshly checked parent and retain the earlier package recipe.

# Rapid turns in the Skyline preview

At 13,550 timed metres, looking sharply left exposed a narrow gap in the distant ground while the browser fetched terrain behind the driver. The optional cache prepares every direction in the current 50 m guide band. After settling, the first frame of the 90° turn was complete. It costs more on entry, especially after jumping to a new location. Choose it for looking around or continuous driving. The ordinary [V4 study](SKY_HORIZON_V4.md) remains useful for moving directly between distant viewpoints.

Both options draw the same registered [V9 terrain](SKY_HORIZON.md). This is a local browser study. The cache changes no terrain, model, texture, placement, collision or game package.

## Hardware comparison

The private `cache1` capture used Chrome with hardware WebGL through ANGLE D3D11. Both runs used 982 × 552 pixels and the same 15 poses in the same order. The cache ran first. All 15 settled RGB images, draw call counts, triangle counts and plant counts matched pairwise. The first pose jumps to 13,550 m at yaw −31°, then turns to −121° and +59° with pitch −7°, horizontal FOV 94°, eye height 1.4 m and lateral offset −1.45 m. The caller waited for all pending work before each change of yaw.

| Measured event | V4, ordinary | V4, cached |
| --- | ---: | ---: |
| First jump, time to settled sample | 933 ms | 2,647 ms |
| First jump, reported transfer | 8.65 MB | 29.83 MB |
| First jump, settled viewer payload | 74.59 MB | 94.67 MB |
| Turn to −121°, missing visible distant packets on first frame | 97 | 0 |
| Turn, additional transfer | 20.01 MB | 0 MB |
| Turn, first-frame RGB pixels differing by more than 20 from settled | 1,048 | 0 |
| Turn, settled viewer payload | 107.05 MB | 94.67 MB |
| Second turn to +59°, first-frame pixels differing from settled | 0 | 0 |

On the first turn the ordinary load submitted 691,742 triangles initially and 1,208,117 after settlement. The cache submitted the full count and 379 draws on the first frame. The ordinary difference was confined to x = 169–438 and y = 129–164 for the threshold above, measured from the upper left using the largest absolute 8-bit RGB channel difference. The caller first observed zero urgent packets at 983.5 ms for ordinary V4 and at 92.4 ms for the cache. That callback includes capture and scheduling delays. The cached frame already had zero urgent packets before the callback.

The earlier `curtains1` sequence retained four packets from startup at 105 m. Its ordinary turn needed 93 requests, 18.02 MB and about 792 ms, with 1,010 pixels above the same threshold. A local replay with and without the 105 m start reproduced the request counts of 93 and 97. The earlier recording differs in appearance from the current one. Only paired images from the same recording establish equality.

**Cold turns remain a risk.** The very first jumps were equally incomplete in both options. Each first frame differed from its settled image in 310,807 pixels above the same threshold, including ordinary near scenery still arriving. Turning before the surrounding packets finish can still expose gaps. On this deliberately discontinuous sweep, the whole viewer reported 251.94 MB transferred with the cache and 192.61 MB without it. Peak settled payload across the 15 poses was 120.21 MB versus 119.23 MB. The ordinary run followed the cached run in one session. Counters include other scene work and some startup costs, so this is an illustration of the cost of jumping, not a controlled network benchmark.

## What stays exact

- `site/sky-horizon-cache.mjs` imports V4 registration and the earlier selection, decoding, 8 m centroid grouping and masking routines. It checks the same SHA-256 digest for `lab-horizon-v4.json` and the same packet signatures. There is no new geometry file.
- The original guide conversion chooses the nearest 50 m band. Distances use the same cached near-stream origin in local east, north and up metres. The near pass owns through 1,220 m. Selected ready near buffers are borrowed through 1,260 m. The cache retains original order, box clipping and material slots. A borrowed buffer is never deleted by this loader.
- Each packet has one or more periods of use. Periods separated by at most 20 empty bands share a set of vertices. The cache takes the union of required face groups for that period, copies complete 28-byte vertex records and remaps the indices in first-use order. Coincident vertices remain distinct. The local 16-bit indices reserve 65,535 for primitive restart. A packet that would exceed this limit fails closed.
- Only the active V4 mask contributes indices to a draw. The CPU retains three 16-bit indices and a one-byte group label per folded triangle. The GPU holds the vertex records and current 16-bit index buffer. During a short gap the index buffer is empty. The extra vertices cannot fill an opening or hide an existing V4 miss.
- Up to three requests run concurrently. Current visible packets have priority, then the rest of the active band, then the adjacent bands in either direction. The 1,200 m warm-up threshold anticipates near ownership changes. The previous and next bands never expand the active mask. `horizonVisiblePending` counts missing visible packet boxes. A settled check must wait for `pending` to reach zero as well.

Across all 263 signed source packets, the private CPU audit checked all 10,332 band references. There were 623 separate retention periods and 4,987 distinct period and mask combinations. This count is higher than the earlier 4,893 packet and mask combinations because a packet can be folded separately for different periods. The audit compared all 2,526,987 retained vertex records and 66,864,330 corner references across those combinations with the original selection. It found no byte, corner-order, part-bound or material differences. The largest period used 24,022 vertices. A mock GL replay independently hashed the actual expanded submitted vertices by draw for all 15 camera pairs.

## Continuous 72 km/h estimate

The CPU route run sampled 20,395 poses per direction from 0 to 13,596 m at 30 Hz, including 273 guide bands. Horizontal FOV was 81°, pitch −4°, height 1.4 m. The forward view used yaw 0° and lateral −1.45 m. The reverse view used 180° and +1.45 m. The near origin refreshed after 12 m of horizontal displacement. The following numbers cover the distant loader only, in decimal MB.

| Payload or activity | Forward | Reverse |
| --- | ---: | ---: |
| Peak minimum active payload | 15.71 MB | 15.71 MB |
| Peak folded active payload | 21.32 MB | 21.56 MB |
| Peak cached payload including adjacent and retained bands | 22.80 MB | 23.24 MB |
| Peak ordinary V4 payload | 31.34 MB | 33.70 MB |
| Mean cached payload | 12.05 MB | 12.06 MB |
| Mean ordinary V4 payload | 6.59 MB | 6.78 MB |
| Cached packet requests and transfer | 623 / 124.40 MB | 623 / 124.40 MB |
| Ordinary V4 packet requests and transfer | 610 / 131.30 MB | 604 / 132.77 MB |
| All directions with original uncompressed working buffers, requests and transfer | 1,108 / 242.66 MB | 1,110 / 242.83 MB |

Minimum means only referenced vertex records, 16-bit active indices and the signed sidecar, with no allowance for fast changes. Folded active includes the working references and labels for active packets. Cached adds retained and prefetched buffers. These byte counts include the sidecar once and the cache's compact union masks where used. They exclude JavaScript object overhead, transient decode and upload memory, driver allocation, borrowed buffers and the rest of the scene. Transfer counts use registered compressed packet sizes and the sidecar once.

After a settled start each newly used packet had at least 2.40 s between its initial request opportunity and first use. A separate queue model with three fixed equal lanes sharing 5 MB/s and 20 ms additional time per request predicted a minimum 0.86 s remaining. This model ignores competition from the near stream, scheduling and actual GPU work. A second pass through the real loader with local signed packets and a mock GL sink reproduced both request counts and both peak byte totals. This pass allowed each prefetch to settle before advancing. It cannot show continuous real-time performance.

Band changes require new index uploads even with a fully warm cache. The mock run's 95th percentile CPU time for that step was 6.67 ms forward and 5.56 ms reverse. The largest upload was 2.32 MB at 13,418 m forward. Further hardware checks should include 2,278.67 m forward and 12,816 m reverse, jumps into a bend and a turn made before prefetch completes. Existing V4 coverage uncertainties remain.

## Repeat locally

Run the focused Node tests with no game or GPU. The packet check needs the signed V9 preview and V4 sidecar.

```powershell
node --test site/sky-horizon.test.mjs site/sky-horizon-v4.test.mjs site/sky-horizon-cache.test.mjs
node integrations/sky_horizon_v4_cost.mjs --check-packets
```

In a local preview with the signed terrain available, compare [ordinary V4](http://127.0.0.1:8711/growth.html?mode=after&ref=v9&fields=1&woods=1&paving=1&width=982&m=13550&yaw=-31&pitch=-7&fov=94&horizon4=1) and [cached V4](http://127.0.0.1:8711/growth.html?mode=after&ref=v9&fields=1&woods=1&paving=1&width=982&m=13550&yaw=-31&pitch=-7&fov=94&horizonCache=1). Wait for all requests to settle, change yaw to −121° without reloading, capture the first draw and the settled frame, then change yaw to +59°. Also try turning immediately after a jump. Keep lighting and phase fixed across comparisons.

The private evidence directory is `.work/skyline/lab/`. The capture runner `cachecheck.cjs` wrote the `cache1` sequence, with 5 for cached and 4 for ordinary. Its PNG and report set has registration signature `57dd9da9ed19c94314a98a5011d8ab99c860c04b0599e1d92025231b3f0868f0` using the sorted filename and content digest method in `integrations.sky_transition.signature`. The route and packet receipts are in `horizon/cache/{fold-proof,simulation,full-route,startup-compare}.json`. Keep the local captures and derived buffers private.

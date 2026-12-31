# Floating streaks above the verge

**Reject accidental bark on the vegetation cards in the local preview.** The fallback trunk triangles have V = −1 at all three vertices. A masked leaf can also produce a negative **interpolated** V when a multisampled pixel straddles its top edge. The old fragment shader interpreted either case as opaque brown wood. The trial carries the authored bark flag from the vertex and discards negative V on textured non-bark fragments before the colour and depth tests. Extra solid blades bypass this check. Keep the original control available.

## Camera match

Use timed metres, driver offset −1.45 m, eye 1.40 m above the drive, horizontal FOV 81°, 1002 × 564 pixels. Pixel indices start at the upper left. Packet rows are zero-based.

* At 8,968 m, yaw +32°, pitch −8°, the line at x 591–635, y 180 matches packet `efb5833…` row 3817. Source 9, Highgrass, has kind 0 and uses shape 8, bin 26. Its top projects to x 590.90–635.48, y 180.75–180.86. At the pixel centre (613.5, 180.5) the estimated V is −0.00157 despite an authored top of +0.004. The original atlas has zero alpha across its first 12 rows for U below 0.5.
* At 8,971 m, yaw +44°, pitch −10°, all 27 isolated runs in the same inspection window also intersect highgrass tops in bins 25 and 26. Across both views, 575 of the 577 pixels in these runs were tagged. All 54 runs disappeared in dry and wet comparisons.

## Matched route checks

Private captures under `.work/skyline/lab/` include `cardedge1` for the above cases and `cardedge2r` and `cardedge2l` for 20 views at 982 × 552, FOV 94°, yaw ±31°, pitch −7°. In the latter pairs, 0 and 3 agree exactly. All 101,340 pixels changing by more than two levels in any RGB channel between 0 and 1 fall inside the 0-to-2 diagnostic mask. Counts of plants, triangles and draw calls match, including the fallback tree pairs 4 and 5. The 6,450 m left cable rectangle x 607–632, y 221–231 and 6,200 m right fallback trunk sample x 546–550, y 265–274 are unchanged.

Count horizontal runs of at least four pixels with display luma more than nine levels below both vertical neighbours. Both neighbours must exceed 161/255 and agree within seven levels. The two close checks use x 300–770, y 158–211. The wider check uses the full frame and requires at least 75% diagnostic overlap. All 59 tagged runs clear. Five short untagged runs become isolated against the clearer sky.

## Silvergrass atlas check

All 1,458 indexed triangles in the eight V9 silvergrass models fit one quadrant **per triangle** at all three detail levels. The closest vertex is about two texels inside the tile on the 1,024-square atlas. At 9,750 m right, packet `fca01ab…` rows 1802 and 1796, Cover bin 1, have top V = 0.50195. Run midpoints (823.5, 243.5) and (853, 243.5) give estimated V = 0.49576 and 0.49208. The second guard rejects coordinates outside the originating quadrant on either axis. Apply only to textured silvergrass models 0–7. Extra solid blades use these attributes for colour and height.

The 20 private `quad1r` and `quad1l` views use the same wide cameras, wind 0.25 and phase 7. Mode 0 reproduces the bark fix and matches repeat 3 exactly. Mode 1 adds the quadrant test, 2 marks affected fragments, and 4 and 5 compare the two treatments in low sun. Plant, triangle and draw counts agree. All 13,299 normal and 11,925 low-sun pixel changes exceeding two RGB levels fall inside the diagnostic mask. The cable sample stays identical.

| Previous short runs, inclusive x | Remaining length under both suns |
|---|---|
| 9,750 m right, y 243, x 817–829 and 850–855 | 13 → 4 and 6 → 0 |
| 10,450 m left, y 216, x 819–823 and 827–831 | 5 → 0 and 5 → 5 |
| 6,450 m left, y 232, x 742–745 | 4 → 4 |

The test clears 20 of those 33 pixels. The remaining 13 did not trigger the guard. At 12,150 m right, x 425–429, y 222, clearing two neighbouring pixels makes the detector flag a line whose own pixels are identical. Keep the guard narrow and review remaining marks separately.

The masks test recorded images. They cannot certify every shadow sample, motion or in-game performance. The estimates use projected V9 triangles and pixel centres. The browser overlay supplies the independent fragment check.

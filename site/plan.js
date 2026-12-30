// Stable task IDs connect the plan, recorded progress, and browser-only overrides.
export const milestones = [
  {
    id: 1,
    title: "LiDAR survey",
    goal: "Inspect a 500–1,000 m stretch of Hakone Skyline in 3D and check how well the survey covers the pavement.",
    demo: "A 3D point cloud, a coverage map, an elevation profile and road cross-sections.",
    epics: [
      {
        name: "Route research",
        stories: [
          ["Trace both skyline roads", [
            ["1.1", "Inspect existing stage generators and their data sources"],
            ["1.2", "Trace the passes and export GeoJSON and GPX"],
          ]],
          ["Identify the surveys we can use", [
            ["1.3", "Map the survey tiles along the route"],
            ["1.4", "Check for vehicle-mounted LiDAR on both roads"],
            ["1.5", "Record licenses and horizontal and vertical datums"],
          ]],
        ],
      },
      {
        name: "Survey quality",
        stories: [
          ["Measure a representative section", [
            ["1.6", "Cache 500–1,000 m of winding road"],
            ["1.7", "Measure point density and gaps in road coverage"],
          ]],
          ["Inspect the shape of the road", [
            ["1.8", "Display the measured point cloud in 3D"],
            ["1.9", "Plot elevation and cross-sections"],
            ["1.10", "Compare the airborne and vehicle surveys at Kojiri"],
          ]],
        ],
      },
    ],
  },
  {
    id: 2,
    title: "Road mesh",
    goal: "Build a continuous driving surface from survey heights, estimated pavement edges and measured banking through each corner.",
    demo: "Compare paint, laser returns and pavement boundaries. Inspect the 3D mesh and correct individual edges.",
    epics: [
      {
        name: "Pavement reconstruction",
        stories: [
          ["Separate pavement from roadside points", [
            ["2.1", "Filter vegetation, outliers and non-road returns"],
            ["2.2", "Refine the centerline and detect pavement edges"],
            ["2.3", "Fit road width, grade, crown and camber"],
          ]],
          ["Build a continuous surface", [
            ["2.4", "Generate a road mesh with a local origin"],
            ["2.5", "Show geometry, normals and sampling diagnostics"],
          ]],
        ],
      },
      {
        name: "Surface validation",
        stories: [
          ["Compare the mesh to known geometry", [
            ["2.6", "Test mesh topology and synthetic road profiles"],
            ["2.7", "Measure held-out error and flag uncertain sections"],
            ["2.8", "Verify every shared collision edge and check for tile steps"],
          ]],
          ["Check the width on both sides", [
            ["2.9", "Compare the photo centreline to reflected laser intensity"],
            ["2.10", "Separate painted lines, shoulders, gutters and barriers"],
            ["2.11", "Check bend landmarks in driving videos"],
            ["2.12", "Audit weak markings and width extremes by section"],
            ["2.13", "Compare line spacing against the vehicle survey at Kojiri"],
            ["2.14", "Review evidence and save edge corrections through regeneration"],
            ["2.15", "Check where independent measurements can test the 20 cm target"],
          ]],
        ],
      },
    ],
  },
  {
    id: 3,
    title: "First drive",
    goal: "Load the short section in Assetto Corsa Rally and finish a timed run in offline Free Practice.",
    demo: "A stage preview, draft pace notes and the observed split times from the first drive.",
    epics: [
      {
        name: "Game export",
        stories: [
          ["Prepare a stage for the ACR builder", [
            ["3.1", "Export Stage IR geometry and surface materials"],
            ["3.2", "Validate the export against the builder schema"],
            ["3.3", "Set timing gates, start positions and respawns"],
          ]],
        ],
      },
      {
        name: "Playable prototype",
        stories: [
          ["Drive the test section offline", [
            ["3.4", "Build a local stage package"],
            ["3.5", "Check isolated installation and removal"],
            ["3.6", "Finish a run and verify collision and timing in game"],
            ["3.7", "Confirm Hakone Skyline loads and the car spawns on the pavement"],
            ["3.8", "Check both opening calls and the finish cue by ear"],
          ]],
        ],
      },
    ],
  },
  {
    id: 4,
    title: "Full stage",
    goal: "Join Hakone and Ashinoko Skylines into a continuous stage from Nagao Pass through Shakushi to Hakone Pass.",
    demo: "A full-route drive with pace notes, collision barriers and a scenery inspection map.",
    epics: [
      {
        name: "End-to-end stage",
        stories: [
          ["Practice the southbound Skyline roads", [
            ["4.31", "Map both Skylines through Shakushi to Hakone Pass and check the itinerary"],
            ["4.32", "Extend the pilot along Hakone Skyline and verify the exported grid"],
            ["4.33", "Survey the Ashinoko bends south of Kojiri and check for missing ground"],
            ["4.34", "Compare the two roads on the local map and ride the expanded pavement"],
            ["4.35", "Check private placement and package a longer practice stage"],
            ["4.36", "Resolve the toll lanes and Kojiri connectors before linking stages"],
            ["4.37", "Drive the longer stage and check terrain, timing and recovery"],
            ["4.38", "Trace roadside gutters, label each side and review the evidence in 3D"],
            ["4.39", "Compare gutter floors to prepared terrain and verify covers before changing wheel contact"],
            ["4.40", "Review the southern approach to Hakone Pass where the road grid folds"],
            ["4.41", "Map the Turnpike in both directions and verify Kanagawa survey coverage"],
            ["4.42", "Inspect post clearance, service area earthworks and the 5.26 M triangle cost on the longer build"],
            ["4.43", "Resolve the survey disagreement near 7,495 m and check the missing ground near 12,495 m"],
            ["4.44", "Identify open gutters, covers and flush inlets from registered roadside evidence"],
            ["4.45", "Check all five map gaps against Ortho and airborne ground returns"],
            ["4.46", "Extend ordinary approaches and verify the turns at both ends"],
            ["4.47", "Trace each toll lane and review the two blind spots under the roofs"],
            ["4.48", "Check the Kojiri split against mobile LiDAR and fit the southbound merge"],
            ["4.49", "Refit common rows at 7.9 and 10.3 km before connecting grids"],
          ]],
          ["Check the full route before driving", [
            ["4.50", "Generate booths and islands beside the through lanes and check vehicle clearance"],
            ["4.51", "Verify one continuous package and trace the full drive in the viewer"],
            ["4.52", "Keep narrow roadside markers clear of pavement, gutters and toll islands"],
            ["4.53", "Measure visual cost and compare a lighter stage against the same road"],
            ["4.54", "Review ground coverage and camera framing around the service area"],
            ["4.55", "Compare the artist’s ridge and wall materials on both Skylines"],
            ["4.56", "Inspect the gutter traces against reserved laser returns and aerial photos"],
            ["4.57", "Pave the adjoining toll lanes and the Kojiri fork without widening the racing line"],
            ["4.58", "Check surfaces below the game’s driving line and replay cameras"],
            ["4.59", "Investigate missing rails on the southern Skyline with independent roadside evidence"],
          ]],
          ["Match the view from the car", [
            ["4.60", "Check the full route in Free Practice from the menu to the stationary start"],
            ["4.61", "Trace the bright hillside at the start back to the survey and regional terrain"],
            ["4.62", "Place five measured building roofs around the two tolls and check the inferred walls"],
            ["4.63", "Separate steep walls from inferred rails and review two exposed southern spans"],
            ["4.64", "Compare local game captures and record observations at drive checkpoints"],
            ["4.65", "Check the toll paving edges for thin grass slivers and repair material boundaries"],
            ["4.66", "Verify bushes and understory against the new building footprints"],
            ["4.67", "Archive a local preview and compare the same view across builds"],
            ["4.68", "Measure the Kojiri signs and tall fixtures beside the northern toll"],
            ["4.69", "Trace buried cables and separate supported rail continuations from real openings"],
            ["4.70", "Check if an alternate service park position reduces the earthworks visible from the road"],
          ]],
          ["Rebuild the details a driver sees", [
            ["4.71", "Compare the right-hand ridge with the original ground and treetop returns"],
            ["4.72", "Fit a distant forest to the measured crest and check the view from both directions"],
            ["4.73", "Replace the short Kojiri divider with the surveyed grass island and kerb"],
            ["4.74", "Check if the six best-supported gutter runs can take a flush lining"],
            ["4.75", "Recheck planting around the new signs, masts and forecourts"],
            ["4.76", "Compare wall blocks, cable colour and glare against the last drive"],
            ["4.77", "Report which cable runs still intersect the bank and show the evidence"],
            ["4.78", "Compare a verified candidate with the first stationary view in Free Practice"],
            ["4.79", "Remove the vertical streak along the front edge of the Nagao forest"],
            ["4.80", "Correct two uninterrupted edge stripes across the Kojiri crossing"],
            ["4.81", "Review the exposed grass around the Kojiri kerb against vehicle scans"],
            ["4.82", "Check both new planting areas against the final paving and fixtures"],
            ["4.83", "Find where the surveyed centre line breaks into dashes"],
            ["4.84", "Compare roadside posts and reflectors with mobile survey evidence"],
            ["4.85", "Register local game captures so each view is tied to its own verified build"],
            ["4.86", "Find Lake Ashi sightlines from the driving lane and check the 3D views"],
            ["4.87", "Measure display errors between terrain vertices near the road edge"],
            ["4.88", "Check the channel and steep face below the bank at 5,597 m"],
            ["4.89", "Match the pale strip below the forest to the adjoining hillside"],
            ["4.90", "Check the shape of the Nagao forest and the colour of roadside grass in Free Practice"],
            ["4.91", "Check freestanding marker clearance against the generated roadside structures"],
            ["4.92", "Compare the start markings with the survey before changing their paint or width"],
            ["4.93", "Trace the remaining grass at the Kojiri kerb and where the side road goes"],
            ["4.94", "Test a white centre stripe with narrow warm flanks near the start"],
            ["4.95", "Compare any two Free Practice captures and show distance from the timing line"],
            ["4.96", "Inspect the two surveys for every proposed Shakushi paint gap"],
            ["4.97", "Refit the shoulder surface without introducing new steps beside the road"],
            ["4.98", "Package and verify the five weathered roadside materials"],
            ["4.99", "Extend the Kojiri branch to the limit of reliable ground coverage"],
            ["4.100", "Check repaired shoulders against both the wheel surface and previous display"],
            ["4.101", "Recheck plant roots and guardrail clearance after the shoulder changes"],
            ["4.102", "Check the warm paint near the start and the new Kojiri turn in Free Practice"],
            ["4.103", "Compare two private builds for changed meshes, tyres, markers and notes"],
            ["4.104", "Fit Nagao power lines and poles to the two airborne surveys"],
            ["4.105", "Check the painted arrows and toll markings against the survey and final asphalt"],
            ["4.106", "Turn the sequence of dependent ACR builds into a reusable recipe"],
            ["4.107", "Check the narrow shoulder and sudden drop on the right near 9,948 m"],
            ["4.108", "Trace the second approach to the Kojiri turn near 4,960 m"],
            ["4.109", "Check power poles across the entire replay camera shot"],
            ["4.110", "Fit sign colours to the Kojiri survey and keep unconfirmed lettering blank"],
            ["4.111", "Identify the low fence or rail beside the Kojiri path"],
            ["4.112", "Keep drive notes and review status separate for each archived build"],
            ["4.113", "Trace the thin grass strips at the Kojiri island and along the paint"],
            ["4.114", "Test narrower roadside markers without changing their anchor points"],
            ["4.115", "Compare service park positions against the survey, approach and replay views"],
            ["4.116", "Test a joined turf mesh around the Kojiri island without moving the kerb"],
            ["4.117", "Map the other sudden shoulder drops and compare them against measured ground"],
            ["4.118", "Trace the white line, stop marking and arrow on the second Kojiri approach"],
            ["4.119", "Count the embedded reflector texture and compare marker shape in package reviews"],
            ["4.120", "Compare the two measured kerb edges on the right of Kojiri with the generic raised strip"],
            ["4.121", "Keep the real triangular grass verge and trace its white border from vehicle scans"],
            ["4.122", "Verify the full build recipe from the access controls through painted flanks and planting"],
            ["4.123", "Check the inferred cable near 6,186 m where it appears to run underground"],
            ["4.124", "Test less uniform white road paint without losing contrast in motion"],
            ["4.125", "Verify a planted comparison with the extra four canopy peaks below Nagao"],
            ["4.126", "Restore the southbound red bands where both laser and aerial data show them"],
            ["4.127", "Read the warning before Hakone Pass and check each character against survey returns"],
            ["4.128", "Find missing drainage channels south of Kojiri and recheck each airborne pass"],
            ["4.129", "Test a darker, textured road bank without covering real openings"],
            ["4.130", "Trace centre stripe gaps beyond Shakushi and check them against the red bands"],
            ["4.131", "Check whether real terrain hides the southern plantation from the Fuji sightlines"],
            ["4.132", "Repeat a complete layout for paint trials without copying the whole recipe"],
            ["4.133", "Recheck Kojiri, the south toll and the shoulder drops in the combined build"],
            ["4.134", "Check the uneven turf boundary around the Kojiri median from the driving lane"],
            ["4.135", "Compare the two additional drain runs on matching stages and recheck all planted footprints"],
            ["4.136", "Check the cost and visibility of the proposed hillside trees in the packaged route"],
            ["4.137", "Investigate the three notches where asphalt opens into the south toll apron"],
            ["4.138", "Check two apparent centre-line breaks that lack the full sequence of survey evidence"],
            ["4.139", "Measure how much the visible white strokes extend into real gaps and test shorter ends"],
            ["4.140", "Inspect the retaining wall joint near 4,053 m and check why the cap stayed in place"],
            ["4.141", "Compare a muted forest texture with the original from the same in-game start view"],
            ["4.142", "Check the grass showing through the left island at the Hakone exit"],
            ["4.143", "Identify the pavement breaks beside both toll stations and distinguish shadows from real grass"],
            ["4.144", "Map the repeatable build steps to their local comparisons, costs and driving checks"],
            ["4.145", "Keep shared paint textures in archived browser comparisons"],
            ["4.146", "Find evidence for the bare right slope at 12,856 m and keep the Fuji view open"],
            ["4.147", "Check the native mesh and texture alignment after splitting the southern dash ends"],
            ["4.148", "Locate the raised divider at Hakone from separate laser flights and compare it with the driving lane"],
            ["4.149", "Test a divider that follows the surveyed crest without doubling the height or closing the exit"],
            ["4.150", "Recheck the right edge of the Minami apron against the visible pavement and the two laser passes"],
            ["4.151", "Inspect the line of raised returns near 765 m before placing any object at the toll exit"],
            ["4.152", "Check the dark near slope between the lake and the road around 12,202 m against local relief"],
            ["4.153", "Check the strip of possible forest above Lake Ashi for root contact and clear water views"],
            ["4.154", "Test the quieter Nagao forest colour with the same geometry, materials and file budget"],
            ["4.155", "Compare the growth in file size with a full-detail count of the added tree models"],
            ["4.156", "Fit the missing apron around the old divider without crossing the two different road edges"],
            ["4.157", "Check the left island cap in a paired native export and drive"],
            ["4.158", "Test the hatch offset against nearby markings before changing the source registration"],
            ["4.159", "Check the remaining grass strip and marker locations beside the measured north divider"],
            ["4.160", "Verify booth paint, the protected gap and the angled edge in an independent drive reference"],
            ["4.161", "Connect six morning drive checks to the installed files, survey profile and saved notes"],
            ["4.162", "Match paint and ridge photos to the original reference packages before comparing them"],
            ["4.163", "Convert guide metres to distance from the actual timing gate and retain existing notes"],
            ["4.164", "Register original screenshots with the checked installation and prevent accidental reuse"],
            ["4.165", "Check the low ground and possible vegetation on the left just past the Nagao start"],
            ["4.166", "Find an independent view of the opening around 21 m beyond the start before placing a drain or more trees"],
            ["4.167", "Slide between the two verified forest colours while travelling through the 3D route"],
            ["4.168", "Find a screenshot location in 3D by its distance from the actual start gate"],
            ["4.169", "Distinguish a hole, a height step and a steep closed bank at both road edges"],
            ["4.170", "Test a small group of mid-height plants on the Nagao shelf while keeping the low ground clear"],
            ["4.171", "Check the stretched lower forest edge behind the right cables on a moving pass"],
            ["4.172", "Check the right bank at 9.698 km timed in ACR for a visible gap or a material seam"],
            ["4.173", "Check whether a new group of shrubs would fit the measured bank without disturbing the hollow"],
            ["4.174", "Keep the original vegetation mesh when Windows prevents a stage rollback"],
            ["4.175", "Index a complete drive with original screenshots, timed distances and the finish display"],
            ["4.176", "Check how the through route reads at Kojiri and why a paved branch prompts recovery"],
            ["4.177", "Inspect the grey hillside near the lake and pale terrain triangles beyond the finish"],
            ["4.178", "Combine both toll stations, continuous paving and the shaped Hakone exit kerb in one private build"],
            ["4.179", "Compare the packaged toll stations with Build 43 for clearance, seams, collision and duplicate signs"],
            ["4.180", "Drive both toll approaches and check the Hakone supports and exit kerb from the cockpit"],
          ]],
          ["Make the Nagao approach read as a continuous landscape", [
            ["4.181", "Review the nine grass drive photos and identify the abrupt edge and original station"],
            ["4.182", "Verify the new toll models and paving together with both driven grass fields offline"],
            ["4.183", "Replace broad parking and plaza holds with local checks in a 650 m hillside study"],
            ["4.184", "Compare the OverTake gallery with the drive and separate lighting from geometry"],
            ["4.185", "Compare WorldDEM and the current distant ridges from the same five cameras"],
            ["4.186", "Check foliage, wall shadows and visible gaps in matched daylight and low sun drives"],
          ]],
          ["Drive both rebuilt toll stations with the new grass", [
            ["4.187", "Join the revised Nagao and Minami fields to the 650 m hillside study and verify ground contact"],
            ["4.188", "Package all eight plant variants with both stations, paving and the shaped exit kerb"],
            ["4.189", "Read back every grass placement, station mesh and original collision body independently"],
            ["4.190", "Back up the previous pilot, install the six files and verify the live copy"],
          ]],
          ["Finish the toll buildings and prepare the rally controls", [
            ["4.191", "Replace five buildings and the Hakone lettering and compare all 39 packed sections"],
            ["4.192", "Recheck the eight grass variants, all 21,782 placements and collision alongside the new buildings"],
            ["4.193", "Check the dark cut banks and Deep Blue lake against the building and gate package"],
            ["4.194", "Survey the start, flying finish, stop and Lake View parking area for people and equipment"],
            ["4.195", "Seat the crews, control signs and parked car using installed ACR references"],
            ["4.196", "Verify all references and unchanged geometry before switching the six mod files"],
            ["4.197", "Check the lettering, lighting, crew poses, parked car and timing controls in a drive"],
            ["4.198", "Check crew, car and equipment clearance using the correct brush and tree radii"],
            ["4.199", "Fit the eight detailed distant slopes into the native vista material"],
            ["4.200", "Blend the roadsides, shade the lower banks and pave the Lake View bay"],
            ["4.201", "Verify and install the Detailed release with a six-file rollback"],
            ["4.202", "Drive Detailed to check hillside clarity, shadows, parking and frame times"],
          ]],
          ["Join every road section", [
            ["4.1", "Process survey coverage for the full route"],
            ["4.2", "Resolve tile seams, bridges and overlapping roads"],
            ["4.3", "Add timing, guardrails, collision and pace notes"],
          ]],
          ["Finish and drive both skylines", [
            ["4.4", "Place markings, walls, signs, vegetation and distant terrain"],
            ["4.5", "Drive the full stage and measure game performance"],
            ["4.10", "Move the service park camera above the visible terrain"],
            ["4.11", "Extend ground beyond the pilot verges to close the horizon"],
            ["4.12", "Replace the Wales preview with a Hakone image"],
            ["4.13", "Revisit the asphalt appearance and add the measured road lines"],
            ["4.14", "Place roadside markers and distinguish inferred positions"],
            ["4.15", "Place survey trees in both directions and explain exclusions"],
            ["4.16", "Inspect the revised visuals and camera in Free Practice"],
          ]],
        ],
      },
      {
        name: "Scenery evidence",
        stories: [
          ["Review placements against source imagery", [
            ["4.6", "Check reuse rights and record source permissions"],
            ["4.7", "Store scenery observations and manual corrections"],
            ["4.8", "Review placements on a diagnostic map"],
            ["4.17", "Import credited reference photos and separate the two skylines"],
            ["4.18", "Fit and preview roadside cables and retaining faces"],
            ["4.19", "Build a regional terrain mesh and locate Lake Ashi"],
            ["4.20", "Check rail gaps, the right horizon and lake visibility on a drive"],
            ["4.21", "Compare the Drive 03 screenshots with rail placement"],
            ["4.22", "Find supported rail continuations and flag shifted runs"],
            ["4.23", "Replace the Wales background material with registered Sentinel colour"],
            ["4.24", "Drive the satellite build and inspect the seven remaining gaps"],
            ["4.25", "Compare two drives with downhill and uphill footage"],
            ["4.26", "Preview prepared terrain and roadside geometry without launching ACR"],
            ["4.27", "Check cable clearance, buried terminals and bends between posts"],
            ["4.28", "Repair the buried terminal and test taut cable spans against the pavement"],
            ["4.29", "Calibrate mountain colour and distance haze against in-game lighting"],
            ["4.30", "Review verge planting, slim reflectors and the amber centre stripe in game"],
            ["4.9", "Support georeferenced 360° video observations"],
          ]],
        ],
      },
      {
        name: "Japanese grass library and Unreal studio",
        stories: [
          ["Build a reusable silvergrass patch", [
            ["4.VG.012", "Map ACR grass shader inputs, compatible variants and native field costs"],
            ["4.VG.013", "Author original susuki leaves, seed heads and three mesh detail levels"],
            ["4.VG.014", "Check alpha coverage, compressed colour, normal and specular maps across mip levels"],
          ]],
          ["Work on the hillside in Unreal", [
            ["4.VG.015", "Generate a UE 5.6.1 project with the Minami surface, road, plants and inspection cameras"],
            ["4.VG.016", "Open the editor, check masked leaves at each distance and run a Windows test cook"],
          ]],
        ],
      },
      {
        name: "Continuous grass at Minami",
        stories: [
          ["Cover the ground from timed 11.2 to 11.4 km", [
            ["4.VG.017", "Generate a repeatable field across suitable banks and recovery ground with a short edge"],
            ["4.VG.018", "Measure coverage, root contact and gaps and protect pavement, exposed faces and views"],
            ["4.VG.019", "Compare the original drive and the field from the lane and inside the grass"],
            ["4.VG.026", "Compare a low verge at 11.212–11.245 and 11.280–11.310 km after the first drive, preserving sightlines and root contact"],
            ["4.VG.032", "Separate leaf and plume heights at Minami while preserving all original roots and protected views"],
            ["4.VG.033", "Render the two Minami fields in Unreal at matched driver and off-road cameras"],
          ]],
          ["Account for bare ground in both 200 m pilots", [
            ["4.VG.034", "Classify every sampled gap to 32 m past each road edge, separating exclusions from unresolved ground"],
            ["4.VG.035", "Fit a low leaf layer where tall grass fails, checking root depth, road furniture, Fuji and lake rays"],
            ["4.VG.036", "Produce original multi-height native mesh, texture and placement inputs for the lead without changing either live trial"],
            ["4.VG.037", "Compare Nagao and Minami coverage in Unreal against the originals and record unresolved areas from the Nagao drive"],
            ["4.VG.038", "Recheck the 461 fit and spacing gaps against real ground materials and document the final treatment of each cluster"],
            ["4.VG.039", "Verify variant mesh bounds and native bindings with the lead, then measure Minami in motion before wider use"],
          ]],
          ["Keep field detail affordable", [
            ["4.VG.020", "Measure detail transitions, visible geometry and preview cost on matched passes"],
          ]],
        ],
      },
      {
        name: "Grass in Assetto Corsa Rally",
        stories: [
          ["Package one isolated field", [
            ["4.VG.021", "Bind original maps to a masked ACR material and read back the cooked mesh and its LODs"],
            ["4.VG.022", "Add a culled grass HISM to a disposable Build 43 cell and verify every placement"],
            ["4.VG.023", "Have the lead independently compare packages, original instances, collision and rollback"],
          ]],
          ["Validate before wider planting", [
            ["4.VG.024", "Run a paired Minami drive for cutouts, wind, vehicle response, off-road views and frame times"],
            ["4.VG.025", "Review Minami results with the lead before selecting a wider rollout"],
          ]],
        ],
      },
      {
        name: "Nagao grass from the start gate",
        stories: [
          ["Inspect the opening 200 metres", [
            ["4.VG.027", "Fit grass to surveyed Nagao banks and keep the hollow, lane and protected views open"],
            ["4.VG.028", "Compare the start and first bend in the browser and Unreal studio"],
          ]],
          ["Test both grass pilots in one drive", [
            ["4.VG.029", "Verify both fields, the original placements, collision and a separate Build 43 rollback"],
            ["4.VG.030", "Install the verified six-file grass trial and launch ACR"],
            ["4.VG.031", "Drive Nagao past 55, 98 and 120 m and check the cutouts, roots, draw distance and frame timing"],
          ]],
        ],
      },
      {
        name: "Visual quality and performance",
        stories: [
          ["Repeatable route art pass", [
            ["4.VQ.033", "[Visual] Inspect both sides of the entire stage against the rally release and map review priorities"],
            ["4.VQ.034", "[Visual] Separate the mown lip, straw, cut stems and leafy bank without adding a single root"],
            ["4.VQ.035", "[Visual] Compare more precise rock boundaries against the actual road edge and protect every event site"],
            ["4.VQ.036", "[Visual] Replay the process on independent road inputs and measure motion, memory and scaling"],
            ["4.VQ.037", "[Visual] Find low-detail slopes from the driving corridor and carry regional colour across the survey boundary"],
            ["4.VQ.038", "[Visual] Rank visible woodland by survey support and share a fixed texture budget across separate slopes"],
            ["4.VQ.039", "[Visual] Match the outer terrain to its regional colours and check every split edge"],
            ["4.VQ.040", "[Visual] Test a low bamboo finish inside the historical stand without changing the lake view"],
            ["4.VQ.041", "[Visual] Inspect survey profiles on other passes and leave unsupported terrain unpainted"],
            ["4.VQ.042", "[Visual] Inspect both 12 m banks in 3D on independent sections and preserve all road contacts"],
            ["4.VQ.043", "[Visual] Check the cost of camera motion, texture detail and compressed delivery against the matched control"],
            ["4.VQ.044", "[Visual] Test survey-based shading at the foot of three cuts without moving the contact edge"],
            ["4.VQ.045", "[Visual] Check material support and shadow behaviour before a separate native terrain trial"],
          ]],
          ["Driver-view comparisons", [
            ["4.VQ.001", "[Visual] Freeze Pilot 04, match the twin summit and reserve the runoff for review"],
            ["4.VQ.005", "[Visual] Compare matched hood captures and frame times in ACR with 4.24 and 4.29"],
            ["4.VQ.010", "[Visual] Establish full Skyline costs and check Fuji sightlines from both directions"],
            ["4.VQ.011", "[Visual] Compare a registered Fuji skyline at exposed turns and hidden approaches"],
            ["4.VQ.018", "[Visual] Find sustained views of Fuji in each direction and test what planting screens"],
          ]],
          ["Material quality", [
            ["4.VQ.002", "[Visual] Compare two texture budgets against the original ridge for 4.29"],
            ["4.VQ.012", "[Visual] Compare muted regional relief, masonry and rail finishes over both Skylines"],
            ["4.VQ.015", "[Visual] Trace the dark hillside boundary at Shakushi and test a local transition against Fuji"],
            ["4.VQ.020", "[Visual] Compare the Nagao ridge, verge and service park edges at the Build 24 geometry and texture budget"],
            ["4.VQ.006", "[Visual] Keep wall joints readable and soften repeating grain at the grid and wall exit"],
          ]],
          ["Scene detail", [
            ["4.VQ.003", "[Visual] Test slimmer markers at unchanged anchors and check cable visibility for 4.28–30"],
            ["4.VQ.007", "[Visual] Check the bare verge and dark right slope at 411 m before testing low scrub"],
            ["4.VQ.008", "[Visual] Compare grass and broken scrub at cable height with seven open stretches protected"],
            ["4.VQ.013", "[Visual] Extend evidence-based vegetation across the corridor and protect turnout views"],
            ["4.VQ.016", "[Visual] Check coping jumps and wall toe exposure against both survey and display ground"],
            ["4.VQ.017", "[Visual] Break up the Nagao tree line and pale repeating grass seen in Build 15"],
            ["4.VQ.019", "[Visual] Test measured crowns below Kojiri at 4,974 m while keeping the footpath and lake opening clear"],
            ["4.VQ.021", "[Visual] Check missing scrub in the forward view over the Kojiri branch at 5,020–5,100 m"],
            ["4.VQ.022", "[Visual] Test sixteen Minami trees against the airborne canopy and every protected Fuji viewpoint"],
          ]],
          ["Performance", [
            ["4.VQ.004", "[Visual] Measure packages and three moving passes per version, including the runoff"],
            ["4.VQ.009", "[Visual] Check verge cost, clearance and stability over three passes and the reserved runoff"],
            ["4.VQ.014", "[Visual] Verify full-route asset, clearance and motion costs before engineering handoff"],
          ]],
        ],
      },
    ],
  },
  {
    id: 5,
    title: "Route generator",
    goal: "Generate a second Japanese mountain road from a new configuration and verify that repeated builds agree.",
    demo: "Two generated routes, a reverse run and a comparison of build time, memory and output size.",
    epics: [
      {
        name: "Reusable pipeline",
        stories: [
          ["Run and measure repeatable builds", [
            ["5.1", "Expose provider selection and the pipeline in the CLI"],
            ["5.2", "Test deterministic regeneration"],
            ["5.3", "Record runtime, peak memory, triangles and file sizes"],
          ]],
          ["Record decisions during generation", [
            ["5.6", "Scaffold a road from a guide and preview its survey requests"],
            ["5.7", "Keep section notes and generation steps with each project"],
            ["5.8", "Hand an uncertain step to a reviewer or skill and validate the result"],
          ]],
          ["Change routes without changing code", [
            ["5.4", "Generate a second mountain road from configuration"],
            ["5.5", "Support a reverse stage through configuration"],
          ]],
        ],
      },
    ],
  },
];

export const tasks = milestones.flatMap(({ id: milestone, epics }) =>
  epics.flatMap(({ name: epic, stories }) =>
    stories.flatMap(([story, items]) =>
      items.map(([id, title]) => ({ id, title, milestone, epic, story }))
    )
  )
);

export const statuses = { todo: "To do", active: "In progress", blocked: "Blocked", done: "Done" };

export function taskSummary(items, status) {
  const count = (name) => items.filter(({ id }) => status[id] === name).length;
  const total = items.length;
  const done = count("done");
  const state = total && done === total ? "done"
    : count("active") ? "active"
    : count("blocked") ? "blocked"
    : done ? "active" : "todo";
  return { total, done, state, percent: total ? Math.round(100 * done / total) : 0 };
}

// An incoming change to the project's recorded status supersedes an old local edit.
export function effectiveStatus(recorded, edits) {
  return Object.fromEntries(tasks.map(({ id }) => {
    const base = Object.hasOwn(statuses, recorded[id]) ? recorded[id] : "todo";
    const edit = edits[id];
    const valid = edit?.base === base && Object.hasOwn(statuses, edit.status);
    return [id, valid ? edit.status : base];
  }));
}

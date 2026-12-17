## Make a loss of supply coverage visible on a linked change

Rechecked the KACTL [circle intersection source](https://github.com/kth-competitive-programming/kactl/blob/a699a7a26a2e61d0fdac07fc3f062c7661420009/content/geometry/CirclePolygonIntersection.h) by chilli and Takanori MAEHARA. Its SHA256 `62fe2b919962f66e62fd82c0053542d8ea0bfcb3bd38125d407d5747db267d06` still matches the [CC0 attribution and port record](../src/bsa/plant/circular_area.json). Reused [BSA's integral](../src/bsa/plant/circular_area.py) and the independent dense clipping check. No new library or data copied.

On a prior M-801 review, adding occupants and outlets reduced the assigned area within T50. The floor still met the brief. The earlier handoff only reported the lowest fraction across the floor. [Room comparisons](../src/bsa/plant/outlet_plan.py) now compare equal room areas across changes in the number and marks of supplies. The [routed issue](../src/bsa/plant/routed_issue.py) links the two designs through the prior receipt. [Performance reports](../src/bsa/plant/routed_report.py) and [delivery results](../src/bsa/plant/routed_delivery.py) identify reductions in clean, loaded and reset coverage separately. The [independent reader](../benchmarks/independent-hvac/check_outlet_plan.py) reconstructs the ratios from the two sets of cells checked against reopened geometry. It checks the table, criteria and receipts. On an older pair without that table it reports the difference with `printed=false`. See [operator notes](workflow/ROUTED_AIR.md#check-assigned-area-and-wall-setback) and [fault tests](../tests/test_outlet_plan.py).

Repeated the change from one to four occupants in room B of the [SUM4Re dwelling](https://doi.org/10.5281/zenodo.23808860) by Balado Frías, CC BY 4.0. Used the same original IFC, brief, weather and linked order as the intake coil study. The prior manifest was `9ba2f4150a45331d8001dfe8562a73a4b1088b81b40e4d7746ed62fb2d4874f0`. Ran `bsa_deliver_hvac` in a disposable checkout of `8324d139` with the change files, existing Python and licensed hosts. The design, plan and 12 EnergyPlus inputs matched the earlier linked change. The recomputed 15,452,640 hourly values matched the independent replay `7dfcce1f09ba8d810382c28c34dbc7bc767d42dcb53439fae3d742c16806c070` after checking the engine, station, model and SQL hashes.

B had one local supply at 160.0 m³/h and now has two at 111.4 m³/h each. With the loaded filter at the original speed, coverage fell from 96.1% to 85.6% against a study minimum of 82%. The gap increased from 0.427 to 1.567 m². The drop of 10.47 percentage points uses unrounded ratios. Normal and reset coverage fell from 98.0% to 89.1%. These are isothermal plan projections. No field or occupant comfort result is implied.

Revit reopened 103 editable elements. All 196 ports were paired, 22 terminal paths were traced, 56 displayed airflows matched, five gravity paths passed and 16 protected terminals were unchanged. No open ports, assigned zero terminal flows, continuity faults, display errors, straight overlaps or Revit warnings. AutoCAD reopened 20 DWGs. Reviewed both sets of plots including their 14 changed sheets. All 20 revised renderings matched the previously inspected change at sheet resolution. AutoCAD PDF metadata triggered duplicate PageMode notices. Text and rendering checks passed.

Checked page 13 of the 43-page performance report against the M-801 gaps and the returned B room warning. The [independent linked review](../benchmarks/independent-hvac/check_routed_package.py) gave SHA256 `9c3bd1f6d74c2ab84ebed29e5fb7a558cd6d8df2119821f2186a4ffaea59e8e7` with `printed=true` for the final manifest `83e1c53baebd463b6dd8336a4b9fb5379c66789c83d77469bbdfbfb5c4162d8d`. The 125-suite isolation run passed 2,465 tests with three live tests excluded. Revit and AutoCAD ran through the separate delivery above. The 22 source holds, review status and field limitations remain. This was a development change on an existing case.

## Start the room condenser search at a sufficient net rating

Reviewed the [EnergyPlus 25.2 VRF capacity correction](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/HVACVariableRefrigerantFlow.cc#L12301-L12313), blob `aca2aa977becab57902c3693c866d06e998290ce`. The local split study has no validated VRF piping curve. BSA uses declared net paired capacities across the permitted runs. Retained the pinned energy engine and existing product, water, refrigerant, exposure and native checks. No extra third-party source or data were copied.

[Room plant selection](../src/bsa/plant/room_plant.py) uses the [first approved pair](../src/bsa/plant/routed_capacity.py) covering both peak duties before testing cabinet connections. The [independent checker](../benchmarks/independent-hvac/check_routed_capacity.py) compares the starting model, rating basis and source with the room calculation and permitted order. It rejects skipping a suitable option on a fresh design. Protected rooms may retain a larger approved pair subject to the normal change checks. See [equipment inputs](workflow/ROUTED_AIR.md#replace-a-limiting-outdoor-unit-after-annual-simulation), [pair faults](../tests/test_routed_capacity.py) and [relocation regression](../tests/test_room_siting.py).

In a separate checkout of `ef1759c7` with this patch, ran `bsa_deliver_hvac` on the same [SUM4Re dwelling](https://doi.org/10.5281/zenodo.23808860) by Balado Frías, CC BY 4.0. Used the existing Python runtime and licensed hosts. Restored EnergyPlus from the pinned archive in the disposable checkout. The development brief `de1739ce002a30adb5dc0c5a117e2619d496ecd6662424c598a3de17c1f6cd7a` restricted the original assumed A unit to 2,000 W heating. The room required 2,008.41 W including reserve. The first permitted replacement supplied 2,700 W and preserved the planned connections. Under the exposed boundary the occupied supply missed target for 2.5 minutes, with zero unmet zone hours. The exercise specified zero allowance. The next 2,800 W option cleared that simulated miss. The final design data and pipe geometry matched the previously feasible case. No measured comfort improvement follows from this result.

The reopened Revit file contained 95 editable elements, 180 ports in 90 physical pairs, 20 terminal paths, 50 displayed airflow values and five condensate routes. No open ports, assigned zero terminal flows, connectivity faults, corrections or Revit warnings were found. AutoCAD reopened all 20 DWGs with editable entities. Rendered sheets matched the prior feasible issue. Checked the issued ODU01 ratings on M-503 against both trials on page 40 of the 41-page performance report.

The [read-only review](../benchmarks/independent-hvac/check_routed_package.py) returned SHA256 `5e9759f8555b59389b5ffddc9ba43089e7931a1bafaa99f488f818dc1cf7e75a`. Verified the receipt, weather, IDF and original SQL hashes against the handoff. All 14 [annual replays](../benchmarks/independent-hvac/replay_room_series.py) reproduced all 8,760 hourly records across 143 or 147 series per run, replay record SHA256 `b2cd28533055d3ab983bb05b66fa29c1d862941992318afa4703bee5bce60acd`. The regression selection passed 2,455 tests in isolation and three separate Revit tests. The development package still has 22 source holds including missing outdoor paths in C through F and missing equipment and wet-coil drain routes in C, E and F. The field checks and full drawing review remain open. This case receives no blind comparison credit.

## Check the selected outdoor coil at peak load and during occupied hours

Reviewed [EnergyPlus 25.2 OutdoorAirUnit.cc](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/OutdoorAirUnit.cc#L2243-L2255), blob `6dc80d81ad8b7d5af21ad4dc705a8dead7d4c6d1`. It accounts for fan temperature rise in component demand. BSA keeps the existing project convention of including loaded fan heat in peak sensible cooling and taking no fan credit for peak heating. The engine stays pinned through Setup. No third-party code or equipment data were added.

The [outdoor path calculation](../src/bsa/plant/room_outdoor.py) now checks all four reserved duties against [one interchangeable coil](../src/bsa/plant/routed_intake.py) at a time. [Annual control selection](../src/bsa/plant/routed_annual.py) keeps the original simulations for comparison, excludes inadequate coils and checks the actual locked controls in protected rooms. The [report](../src/bsa/plant/routed_report.py) lists the selected capacities. The independent [path check](../benchmarks/independent-hvac/check_room_outdoor.py) uses the brief, recomputed loads and loaded fan input. The [annual check](../benchmarks/independent-hvac/check_routed_annual.py) also verifies the eligible trials. See the [selection rules](workflow/ROUTED_AIR.md#re-select-the-ventilation-coil-after-annual-review), [duty faults](../tests/test_room_outdoor.py) and [control faults](../tests/test_routed_intake.py).

The independent reader rejected the earlier development handoff `74ee3ab82fbae44b32b8e0c3914415a216a5c1d23f233801286342327a6bf75a`. It reported 750 W of total cooling on page 22 for AI01, while the HX2 selection has an assumed 1,200 W. The historical files remain unchanged.

Reused the [SUM4Re dwelling](https://doi.org/10.5281/zenodo.23808860) by Balado Frías, CC BY 4.0, with Affoltern weather. In a controlled fault case the two study coils shared the HX2 cooling ratings. Base heating was limited to 800 W against the assumed 1,100 W HX2. These are development inputs. No supplier or site result is implied. Used `bsa_deliver_hvac` with brief SHA256 `c5c8a051a5d1a4b5004ff3f5ab4ceea941e79c48c822e450582d7124f0bede40`, then a linked occupancy change from one to four people in B, order SHA256 `3f56545fc92838deffbbff820fb81e4f761e234a01f048a85224ab4989ed7ea9`. Replaying the old peak check at `133ec174` stopped at 927.33 W despite the approved alternative.

Native verification of both handoffs through [check_routed_package](../benchmarks/independent-hvac/check_routed_package.py) produced SHA256 `3a12fc697a33b03eea3bae7e30d007f1a41319a41d2958548a205a1fb30dd373`. Revit reopened 95 and 103 elements, 90 and 98 physical pairs, 20 and 22 terminal paths, 50 and 56 displayed airflow cells and five condensate routes per issue. There were no open ports, assigned zero terminal flows, connectivity faults, corrections or warnings. AutoCAD reopened 20 sheets each. Reviewed the M-101 plan, M-901 controls, M-504 paired services, the retained D section and openings, and the coil and capacity tables in the 41- and 42-page PDFs. AI02 changed from Base at 29.8 m³/h to HX2 at 83.8 m³/h. Design heating with reserve was 329.77 and 927.33 W respectively. The actual revised room network in the reopened model had two 125 mm branches at 111.4 m³/h each on both supply and return. The two refrigerant lines and the gravity drain serving D kept their endpoint coordinates when matched to the connected equipment.

At four occupants, occupied supply temperature shortfall in B fell from 11.5 h to zero on both boundaries with the replacement. The simulated changes in B electricity between those coil trials were below 0.01 kWh. The occupancy order itself raised modelled HVAC consumption by 549.31 and 505.76 kWh respectively. All five protected rooms retained their comfort and unmet hours. The revised design used 44.0 m of copper against 45.8 m, with estimated receiver level increasing from 48.89 to 49.11 dBA. Wind alignment stayed at 286 h. Both values remain project sensitivities. Airflow, noise and plume return lack field confirmation.

Both handoffs used identical BSA Python sources in the development workspace. The [independent replay](../benchmarks/independent-hvac/replay_room_series.py) reproduced all 16 initial and 12 revised EnergyPlus runs at 8,760 hours each. Isolated regression on `133ec174` with these changes passed 2,453 tests across 125 suites and then the three dedicated Revit tests. The native package runs used the local installation. The isolated tests excluded unrelated workspace changes.

## Check the origin before moving a neighbour's equipment

Rechecked [RevitAirflowDesigner route enumeration](https://github.com/RevitAirflowDesigner/RevitAirflowDesigner/blob/b0505195723ea8583849375b0f8cfe829a2d6c05/python/RevitAirflowDesigner.py#L102-L173) against the [existing MIT port and source hashes](../src/bsa/plant/route_options.json). It combines paths and accumulates airflow. This decision requires a geometric test of the proposed pipes and sleeves. Kept the port unchanged. [Service passage selection](../src/bsa/plant/service_passage.py) now retries the origin without adjacent MEP equipment before searching neighbouring layouts. Survey walls, room restrictions, hood reservations and local services stay in the test. No diagnostic placement can be issued. [Layout failure messages](../src/bsa/plant/room_layout.py) now identify the plant conflict even if other candidates failed fan selection. See the [search conditions](workflow/ROUTED_AIR.md#run-room-services-across-a-partition) and [tests](../tests/test_service_passage.py).

Compared the same blocked SUM4Re layout with and without the change in a disposable checkout. For this development test C inherited D's trial product, outlets and permitted transit through B. The two local conflicts were CU03 against S03A or R03A. The old search tried 48 neighbour positions in 159.09 s. The revised search took 9.58 s with zero neighbour moves. These are single observations of layout time. Both runs held the design. The separate E test held on its unresolved slab edge. On the previously feasible D route the third neighbouring position still worked and the initial network matched the prior design (SHA256 `0d6c8cbc0b3648cba7f56b567d3598d18aba14d99c092ba3635e9a6a3acbde47`) after whole-floor review.

The same blocked case via `bsa_deliver_hvac` with brief SHA256 `36d5107723a8ec6e1a189297f046605e512b17ec0404c1f85b0a07670f5cf0b7` stopped at room layout, identified both terminal clashes and created no RVT or handoff. The positive development issues still carry 22 source holds. C to F need outdoor air paths. C, E and F need plant and wet-coil drainage. This is development evidence only. No blind comparison or engineering approval.

## Separate control trials from the impact of a load order and check restoration

Rechecked Dion Moult's [IfcDiff](https://github.com/IfcOpenShell/IfcOpenShell/blob/v0.8.0/src/ifcdiff/ifcdiff.py) at `v0.8.0`, SHA256 `4d088cb534a3a7c3471f8cce9d4b49f30d2587aa4b14cf21854857ee33cbb7a4`, LGPL-3.0-or-later. It compares IFC populations by GlobalId. The same IFC is reused here. Revit can regenerate every ID. No code from IfcDiff was copied. Kept the existing [port reader](../benchmarks/independent-hvac/ports.py), [annual verifier](../benchmarks/independent-hvac/check_routed_annual.py), [control selection](../src/bsa/plant/routed_annual.py), thermal comfort and EnergyPlus integrations. Added [BSA source](../src/bsa/plant/routed_impact.py) to compare the preceding sealed results with the final combined simulation, before starting the author. A new thermal issue in a protected room or a new outdoor-air, plant or condensate gap holds the issue and retains the findings. The existing replay checks the calculation again against the reopened issue. See the [commands and scope](workflow/ROUTED_AIR.md#compare-annual-impacts-and-verify-a-reversal).

The four-person report showed a +1.11 kWh effect of switching controls within that design. A reader could mistake this for the change from the preceding one-person load. [Separate headings](../src/bsa/plant/routed_seasons.py) now identify the reference trial. The [independent reader](../benchmarks/independent-hvac/check_change_effect.py) rederives each signed difference and checks the printed load comparison against both issues. A [strict reversal check](../benchmarks/independent-hvac/check_routed_restore.py) compares native service marks, geometry, ports, physical neighbours, access, visible schedules, plots and annual evidence across three linked packages. The first implementation kept adding half turns to the angle on repeated changes. Normalising the retained cabinet angle recovered the original node records.

Reused the same six-cell [SUM4Re dwelling](https://doi.org/10.5281/zenodo.23808860) by Balado Frías, CC BY 4.0. The `bsa_deliver_hvac` order `226ed7772ddf76a75c67e7bf8194478f9eb61a6f2c21f03f5e09eb080f5158b1` referred to the four-person receipt and restored the earlier load in B. The operator supplied no geometry or per-project author. The load change affected the six circuits of B. The other 16 terminals remained protected. The report shows the effect of the return to one person. Against the more exposed boundary, electricity changed by −505.759 kWh and coincident hourly peak by −0.305 kW. Compliant hours at assumed 0.10 and 0.20 m/s changed by −19 and −79 respectively in the revised room. The five protected rooms had unchanged comfort and unmet hours on both boundaries. Changes in demand preclude an efficiency claim from those differences.

The restored issue passed the independent comparison. Revit reopened 95 components with 180 ports in 90 physical pairs, all 20 terminal paths, zero open or assigned zero-flow terminal ports and no warnings. The reviewer recovered 10 access zones, 50 displayed airflow values and 15 pipe rows. All 20 AutoCAD sheets reproduced the original rendered pages. Rechecked the plan, fan and supply schedules visually, and pages 14, 33 and 39 of the 42-page report. Both annual cases reproduced the original inputs and hourly electricity. All 12 restored EnergyPlus runs replayed at 8,760 hours and 147 columns per run.

Ran 2,446 tests in 125 suites in an isolated checkout of `f9d365dc` with this patch, then all three dedicated Revit tests. See the [impact faults](../tests/test_routed_impact.py) and [restoration checks](../tests/test_routed_restore.py). Study assumptions, 22 source holds and existing service gaps remain. C, E and F still need a plant and wet-coil drainage solution. C through F still lack separate outdoor paths. No field verification, blind-test credit or engineering sign-off.

| Record | SHA256 |
|---|---|
| Restored manifest | `abadda29fd785ee7eb322ad8ff605071d304f97dcd439e66dce364bf5d8b3121` |
| Independent three-issue review | `c5149ff62955f094fbe98177efc24732faec60f67760fbeda1ed2e0c13aceac9` |
| Restored series replay | `dbd89101582b1dbdfc3fc37bd21053900103beb52b8e7c9acc040cb69513eb8d` |

## Revise a room while keeping a neighbour's through pipes in service

Integrated the three-port branch of Francisco Rosa's [FreeCAD-HVAC NetworkParser](https://github.com/Francisco-Rosa/FreeCAD-HVAC/blob/51a213484826f16f23e8d85aee73cfbc5b854705/freecad/HVAC/core/NetworkParser.py) into a [replaceable Python module](../benchmarks/independent-hvac/hvac_junction.py) under [LGPL-2.1-or-later](../benchmarks/independent-hvac/hvac_junction.LICENSE). The [record](../benchmarks/independent-hvac/hvac_junction.json) pins both source and licence hashes and describes the adaptation. The input consists of the actual port normals. The remaining port of a right-angle tee must be on the cabinet run. The [independent reader](../benchmarks/independent-hvac/check_retained_services.py) checks the referenced spools, directions, reciprocal connections and branch mass balance. The upstream addon and FreeCAD are unnecessary for these checks. This geometry classification does not certify fitting pressure coefficients.

Reused the licensed [RevitAirflowDesigner code](../src/bsa/plant/route_options.json) to accumulate terminal flows on a [shorter tree](../src/bsa/plant/room_trees.py) with no duplicated end points. Added protected [pipe and access reservations](../src/bsa/plant/service_passage.py), [selection on the changed brief](../src/bsa/plant/room_reselection.py) and [whole-floor locked lengths](../src/bsa/plant/routed_piping.py). Extended [leader placement](../src/bsa/plant/bank_annotation.py) around the existing [textalloc sampler](../src/bsa/_cad/textalloc/upstream.json). Only a congested side schedule triggers the full-height drawing frame and the last attempt can use a single turn. The [load order instructions](workflow/ROUTED_AIR.md#keep-existing-services-through-a-revised-room) cover the supported search, audit and rollback.

Repeated the previous [SUM4Re dwelling](https://doi.org/10.5281/zenodo.23808860) by Balado Frías, CC BY 4.0, on the sealed first delivery `74ee3ab82fbae44b32b8e0c3914415a216a5c1d23f233801286342327a6bf75a`. Used `bsa_deliver_hvac` with the same IFC, weather, previous manifest, and order `2e8256eacbb564c14ca1537814b0fd817311c0fe34ea55bc6cfc16ae311073c8` to increase B from one to four people. No per-project host program or correction in the RVT. In earlier development attempts R02A and then HI02 conflicted with CU04. In the revised search the U02 centre held within 0.01 mm. The cabinet reversed orientation and the local connection faces changed. The B intake went from Base to HX2. The neighbouring pipes LU04 and GU04 each stayed at 6.5 m. CU04 retained 5.2 m horizontal run and 65 mm fall. ABU04 and ODU04 stayed fixed.

The Revit handoff had 196 ports, 98 physical pairs, 22 traced terminals and 56 verified schedule cells. No assigned zero-flow terminals, open ports, schedule faults or warnings. The independent check verified both tees and the 16 protected terminals outside the six revised circuits. AutoCAD reopened 20 drawings with 3,983 editable entities counted by the capture. Compared all 20 plots to the previous issue. Visually reviewed the 14 changed plots including the longer R02A leader in the 1:40 M-101 plan, M-202 branches and M-601/602, M-701/702 and M-901 schedules. Page 14 of 41 lists the five protected components. Confirm the revised installation and actual airflow separately.

| Coordination cell B | Previous | Revised |
|---|---:|---:|
| Assumed sensible load, W | 536.5 | 746.5 |
| Local supply and return each, m³/h | 160 | 222.8 |
| Outdoor air and extract each, m³/h | 29.8 | 83.8 |
| Supply terminals | 1 | 2 |
| Supply branch diameter, mm | 160 | 125 |
| Straight local ducts, m | 0.40 | 1.20 |
| Larger design path loss, Pa | 21.92 | 16.46 |
| Loaded fan electrical input at design flow, W | 3.71 | 4.79 |
| Comfort hours at assumed 0.1 / 0.2 m/s out of 3,285, exposed case | 3,126 / 2,780 | 3,145 / 2,859 |
| Whole-floor study electricity, exposed case, kWh | 3,902.334 | 4,408.093 |
| Whole-floor coincident hourly peak, exposed case, kW | 2.606 | 2.911 |

The [independent annual comparison](../benchmarks/independent-hvac/check_change_effect.py) measures differences between sealed issues. The operating trial column on page 38 of this particular report compares control choices within the revised case. The five protected rooms had unchanged compliant and unmet hours for both envelope assumptions. The revised worst radial coverage before speed reset was 85.60% in B against an assumed 82% minimum. This geometric margin warrants attention. The 22 source holds and the previously recorded ventilation, outdoor plant and gravity gaps remain. Additional development inputs for C still hit the return or supply terminal with the proposed drain. No claim of field verification or blind-test credit.

Verified in an isolated checkout based on `2a9d5f43` with 2,397 tests across 123 suites plus all three dedicated Revit tests. The [geometry tests](../tests/test_retained_services.py) and [independent fault cases](../tests/test_independent_retention.py) include locked infeasibility, rotated frames, reversed flows, a substituted trunk, non-reciprocal references and inconsistent energy totals. An early replay from the staging directory lost its input path at handoff. Kept that interrupted attempt outside the verdict. Repeated against the delivered package using the externally saved receipt. All 12 revised EnergyPlus runs replayed with 8,760 hours and 147 outputs each.

| Record | SHA256 |
|---|---|
| Revised manifest | `da6a94bd9494642f7ed38a31a60f42da14077457412f331b5d9138559a982795` |
| Linked independent review | `f490ed9452790bdf4c4b0b34975ddf5f2a4902c9eb0ca0264f9abe92577e16fb` |
| Revised series replay | `8c2d4016c911dfc10090e6f3bf4bc19965ec84dc3a2bc37359ac3919cf7b22b1` |

## Route insulated services through verified interior partitions

Checked [MahmoudAllamAEC/ClashAutoFix](https://github.com/MahmoudAllamAEC/ClashAutoFix/blob/dcfe59216a9b8f8725cf40bbc0bc6c10cd211860/Revit/Detection/IntersectionDetector.cs) for detection of penetrations in Revit. It works from solids after placement. A README badge could not establish the source grant for this snapshot. [josephrewald/pipe-route-solver](https://github.com/josephrewald/pipe-route-solver/blob/56cac14929397025ae694a172e190d07f7591fa5/pipe_route_solver/solver.py) and [ngaymai/MEP-auto-routing](https://github.com/ngaymai/MEP-auto-routing/blob/5ae01a53db41922d242103bec32e8e6cd73e56ed/src/pathfinding.py) search grids for pipe or joist routes. Neither provided a verified source licence in the trees inspected. [red1oon/mep_engineering](https://github.com/red1oon/mep_engineering/blob/29d41928538904f22f40730a7b108a466bb15589/tool.py) carries GPL-3.0-or-later code for Blender / Bonsai. Conduit waypoints there do not address these normal taps and swept gravity sections. No code was run or copied from these four projects.

Kept the attributed [RevitAirflowDesigner port](../src/bsa/plant/route_options.json) and [textalloc candidates](../src/bsa/_cad/textalloc/upstream.json). Added [BSA source](../src/bsa/plant/service_passage.py) for cabinet normals, reciprocal partitions, full-width room strips, access protection and trial movements in the design search. Reused [opening sizing](../src/bsa/plant/routed_sleeves.py), [whole-floor selection](../src/bsa/plant/routed_context.py) and [outdoor checks](../src/bsa/plant/routed_exterior.py). One [section](../src/bsa/plant/routed_sections.py) per drain now shows all wall stations. The [report](../src/bsa/plant/routed_report.py) follows individual pipes. The independent readers measure the [IFC and native rooms](../benchmarks/independent-hvac/check_air_openings.py), [drain panels](../benchmarks/independent-hvac/check_routed_sections.py) and [passage rows](../benchmarks/independent-hvac/check_room_plant.py). See the [brief fields](workflow/ROUTED_AIR.md#run-room-services-across-a-partition) and [regressions](../tests/test_service_passage.py).

Retested the same [SUM4Re dwelling](https://doi.org/10.5281/zenodo.23808860) by Balado Frías, CC BY 4.0. Used the `bsa_deliver_hvac` MCP entry with the IFC, development brief `f04034c39dd83c75ea471d4cc9f65347080c53a026749aac84a2b6faaa0c4941` and Affoltern weather. The change in initial conditions relative to the area study was confined to plant. Added assumed outdoor and water options at D with mirrored tap offsets, permission to consider B and additional short drains in B. The survey, air criteria, weather, loads and room identities remained fixed.

The first layouts hit U02 and R02A. An exploratory layout reached 378 wind alignment hours against a 300 hour study limit. In the automated search two moves failed before a 442.3 mm shift of U02 cleared the passage without relocating its ventilation hoods. The screening solution for U04 had two lines of 5.8 m. With all sources active the issued lines were each 6.5 m. The selected exterior scenario produced 286 h of directional alignment and 48.887 dBA at the governing receiver under the study assumptions. These are estimates of risk and noise. Neither quantifies actual recirculation. The first leader search also failed on S02A. Added narrower bearing intervals and more distances in [bank_annotation](../src/bsa/plant/bank_annotation.py) while preserving the duties, arrow clearances and 3 mm paper text.

M-303, M-401/402, M-505 and the first report on page 23 agree on the gravity route. Independent readback found CU04 through s650 then s254 with a 5,200 mm plan run, 65 mm drop, 5,200.41 mm developed length, 120 and 121 mm openings at +2.2133 m and +2.1711 m. Across all pipes and air ducts there were 22 wall openings. The other two proposed passages through both walls are the gas and liquid lines.

Revised D with `bsa_deliver_hvac` and order `f683d827731cbb1af4dd2100bd393b3f1ed1c721b86a1e1a9b9c7a397904ca96` against the sealed issue. Only S04 and R04 were released. Compared both captures with `check_routed_package.py`. The 18 protected terminals and the complete pipe and equipment geometry stayed fixed. Each Revit capture found 180 ports, 90 physical pairs, 20 routes, 50 airflow cells and zero unexpected open ports, assigned zero volumes, cell faults or warnings. Each issue included 20 AutoCAD DWGs after adding the operating schedule. Reviewed changed plots and matched other render digests. Inspected the revised fan, equipment and transit report tables on pages 13, 14 and 24. There were 41 then 42 pages. PDF PageMode notices persisted.

| D and the same six-cell study | First | Revised |
|---|---:|---:|
| Local supply and return each, m³/h | 61 | 94 |
| Reopened supply and return schedule, L/s | 16.9 | 26.1 |
| Assumed outlet curve | Quiet | Long |
| Duct diameter, mm | 125 | 125 |
| Higher path loss, Pa | 17.49 | 13.07 |
| Loaded speed, % | 56.9 | 64.8 |
| Loaded input, W | 1.23 | 1.65 |
| Study electricity on the more exposed boundary, kWh | 3,902.334 | 3,970.285 |
| Study peak on that boundary, kW | 2.606 | 2.634 |

No site observation. Still 22 holds, missing dedicated outside air at C through F and missing outdoor units and wet-coil drains in C, E and F. This is a repeat development building. An additional four-person test in the transit room itself conflicted with CU04. Keep that failure for the next branch study.

An isolated checkout of `49a4bd5c` plus this change passed 2,327 tests across 121 suites. All three dedicated Revit tests then passed. All 16 initial and 12 revised EnergyPlus runs replayed at 8,760 hours per output with 143 to 147 outputs per run.

| Issue | Manifest SHA256 | Independent read SHA256 | Replay SHA256 |
|---|---|---|---|
| Initial | `74ee3ab82fbae44b32b8e0c3914415a216a5c1d23f233801286342327a6bf75a` | `22bb50e263349e36d74f19d8c2d33ebe411c29b0d5b53b6232ffb3c8f68d7f8d` | `f122d60da2a48758135487ac2c737747c580158ebf8b3666fb9cdabbdd2b7b9e` |
| Change | `060ccdbd1794b45063b0c0767ddea683985a4d1e9082561698c8de2c6675b92b` | `56ad7ef8b8027c51121a6c51293de5f316d64cc727113ce011bc879b88152d7e` | `400487365b96759fb13eec3c2a1dc5be4be4a991f4dd610ec73e7751e1a2ebe7` |

## Check assigned supply area and wall setbacks on the reopened floor

Ported [CirclePolygonIntersection.h](https://github.com/kth-competitive-programming/kactl/blob/a699a7a26a2e61d0fdac07fc3f062c7661420009/content/geometry/CirclePolygonIntersection.h) by chilli and Takanori MAEHARA to [circular_area.py](../src/bsa/plant/circular_area.py). The header specifies CC0. Checked the [earlier author's dedication](https://github.com/spaghetti-source/algorithm/blob/c577f7b76fa729f940177a6b9a9540d63621dcb8/README.md). See [attribution, revisions, digests and changes](../src/bsa/plant/circular_area.json). The existing visible-grid tests in split_system and roomair serve other purposes. For these visible cells integrate the circular sectors and triangles, give each point to the nearest supply and do not count throw through the neighbour's cell. Independent review uses dense polygon clipping against the native room outlines.

Rechecked the [RevitAirflowDesigner tree code](https://github.com/RevitAirflowDesigner/RevitAirflowDesigner/blob/b0505195723ea8583849375b0f8cfe829a2d6c05/python/RevitAirflowDesigner.py) and reused its [MIT port](../src/bsa/plant/route_options.json). [Room trees](../src/bsa/plant/room_trees.py) can move an inner station onto the cabinet axis while retaining the number of outlets. Reject a clean-duty shortfall before solving for duct sizes. [M-800 plans](../src/bsa/plant/outlet_plan.py) are in survey coordinates. The [independent reader](../benchmarks/independent-hvac/check_outlet_plan.py) checks assignments, hatch extents, marks, columns, area, duty, report rows and symbol positions. See the [workflow](workflow/ROUTED_AIR.md#check-assigned-area-and-wall-setback) and [regressions](../tests/test_outlet_plan.py).

Ran `bsa_deliver_hvac` on the same [SUM4Re dwelling](https://doi.org/10.5281/zenodo.23808860) by Balado Frías, CC BY 4.0. Retained the three assumed outlet curves and weather. Applied project study limits of 300 mm to the wall, 82% plan coverage and NC 25 at the device. Brief `397951a70b7c25abf8e33d88d5d32a857e538ee9b8a59533d2f830b7ee6f95ce`. Changed B from one to four people with order `42983e0e806d227c6f6365df5f75386550c8baa4d10827098cc9d6686f5dc99a`. First minimum wall distance 398 mm and minimum loaded coverage 91.41%.

The change initially stopped on a gas pipe tag in M-504. Kept that failure. Reused the [textalloc source](../src/bsa/_cad/textalloc/upstream.json) and added alternate stations to the [leader solver](../src/bsa/plant/bank_annotation.py). Check the same centreline, both connector clearances, other services, leader wings and drawing frame. The [direction cases](../tests/test_routed_captions.py) exercise a pipe with shorter parallels on both sides. GU02 took an arrow at 75% of the same run. The automated retry produced identical design and plan digests `33d505a6` and `da024870` before drawing.

| B after the same occupancy change | Prior outlet workflow | With assigned areas |
|---|---:|---:|
| Local air and separate outdoor air, m³/h | 252.8 and 83.8 | 252.8 and 83.8 |
| Minimum supply centre to wall, mm | 202.0 | 465.5 |
| Clean coverage | 83.85% | 89.91% |
| Loaded before reset | 81.60% | 87.58% |
| Gap before reset, m² | 2.002 | 1.352 |
| Minimum T50 to far distance | 78.36% | 78.11% |
| Local joints and straight run, m | 6 and 3.436 | 4 and 1.791 |
| Critical loss, Pa | 21.289 | 21.015 |
| Loaded reset input, W | 6.627 | 6.547 |
| Whole study adverse HVAC electricity, kWh | 4,417.470 | 4,417.076 |

Both prior wall distance and loaded area fail the additional limits. Compared the earlier plan separately with 8,192 segments per quadrant. Note the slight loss of minimum radial reach and the small annual energy difference. The new minimum distance to the assigned cell boundary in B is 323 mm, distinct from the wall clearance. No occupied velocity or combined sound measurement. Development regression only.

Ran the two issues via the ordinary MCP entry, with 17 DWGs per RVT. Checked the changed sheet plots and matched unchanged render digests. Compared both M-801s against report pages 18 and 19 respectively. Re-read the M-504 dimension and the three arrow segments in the AutoCAD export. Confirmed 3,000 mm and a common tip at 0.75 along the gas line. The independent review found 168 then 192 ports, 84 then 96 pairs, 20 then 22 routes and 50 then 58 displayed airflow cells. No reported unexpected open ports, assigned zero volumes, cell faults or Revit warnings. The report grew from 39 to 40 pages on change. PDF PageMode notices persisted. Each issue has 21 source holds and continues to lack separate ventilation and plant with drains in C through F.

In an isolated checkout of `af62c081` plus the changes, 120 suites gave 2,277 passes. Three additional dedicated Revit tests passed. The change rebuilt six circuits and protected sixteen terminals. Independently replayed both weather boundaries. Each of the 28 comparisons covered 8,760 hours, with 143 outputs for four runs and 147 for the other 24.

| Issue | Manifest SHA256 | Independent read SHA256 | EnergyPlus replay SHA256 |
|---|---|---|---|
| Initial | `c7327832f42f1a7d1f438b81016b5ea20683cc973cb27283d9ebd4129b434c15` | `a0a128459b1aabb5c1b0980b12d73fd01e8e141484b19f69ba13d8553b60e3e0` | `ec8517b16fffacb4d7e39033eb6ae6c4a8d43595e02e0acb0355cb3cd5063ea4` |
| Change | `379da451221d385c75da841a24a9e228ef5ab0ff2491b422f965a70949abbc0e` | `ddc02b8587190e99638bef749d4bfcce4ff2ab7b2cd39b4cee8c75830167a2dc` | `6e1316788723bcca972a6f054657b3c30ac0852279ac98d9d61120bbde6262f2` |

## Select radial supply assemblies at three filter duties and recover congested labels

Rechecked [Wenta Fan.cs](https://github.com/ModelTok/wenta/blob/3e2e2577d6b042c53883f2fe3b8214dddae78ac9/csharp/Wenta.Core/Fan.cs) against the [existing MIT port](../src/bsa/plant/wenta.json). Reuse the bounded interpolation on separate project **total** loss and throw curves. The pressure basis stays with the project. The [K-Select reader](../src/bsa/_air/kselect/upstream.json) covers a different task, reading a GRD selection at a duty point. Consulted [Titus engineering guidelines](https://www.titus-hvac.com/file/7561/grd_eng_guidelines2018.pdf#page=5) on throw. No catalogue tables redistributed. For editable plan labels rechecked [textalloc candidates](https://github.com/ckjellson/textalloc/blob/5ab4319e9798e76e07d05eb105b555855061e05f/src/textalloc/candidates.py) against the [pinned MIT modules](../src/bsa/_cad/textalloc/upstream.json). No new external runtime.

[Room outlet selection](../src/bsa/plant/room_outlets.py) screens equal-envelope alternatives against individual branch flows at clean duty, unchanged speed after loading, and reset. The visible assignment cell supplies the minimum and maximum travel distances. Apply project NC, T50 reach and overrun limits. Try permitted extra balanced local volume, then additional pairs. Recalculate the whole tree and fan. Read the [operator instructions](workflow/ROUTED_AIR.md#select-radial-supply-outlets-at-design-flow-and-with-a-loaded-filter), [register](../src/bsa/plant/outlet_schedule.py) and [independent reconstruction](../benchmarks/independent-hvac/check_room_outlets.py). This is a geometric isothermal test. It does not establish room NC, ADPI, discharge pattern or measured air movement.

Used `bsa_deliver_hvac` on the [SUM4Re dwelling](https://doi.org/10.5281/zenodo.23808860) by Balado Frías, CC BY 4.0, IFC `818dc205285628cfe71538e8484b80714e78bbb30d66660ee1d51909f5ddfe94`, Zurich Affoltern sensitivity weather and brief `3cf3dd5af005db267666c779d0d5fe02097c267d0ca61a8d42917bd52dca2b71`. Three assumed curves, minimum reach ratio 0.75, maximum overrun 2.6 m, NC limit 27 at the device. The least reach was 79.67% of the assigned radial distance in the first issue. A used three Long assemblies at 139.9 m³/h each. B used one Std at 160, falling to 154.37 before reset. C through F used Quiet. Peak upper bound 25.

Changed B from one to four people with the receipt-linked order `7d59774ee4c0dd5632714b74d147fcb292c1acc323fec785eaef6a3b298f2ecc`. With the plant in place, 111.4 m³/h per supply fell short. The permitted extra 15 per outlet gave two Long at 126.4 each with 83.8 outdoor separately. The first automatic issue stopped on congested air labels before Revit. Kept the failed attempt. [Routed labels](../src/bsa/plant/routed_sheets.py) retry tighter whitespace and a deeper search at the same 3 mm text height. Identical design and plan bytes on retry, digests `f32d7734` and `143d8857`. No manual CAD edits or project authoring scripts.

The changed network used six fittings and 3.436 m of straight local ducts. The loaded reset input was 6.627 W. Before reset both supplies delivered 122.30 m³/h in the branch calculation. The 202 mm centre setback **fails** the separate, stronger 300 mm reference criterion. Keep this failure for the next area and setback check. In the adverse boundary case HVAC electricity was 3,901.969 and 4,417.470 kWh respectively, at electrical peaks of 2.569 and 2.910 kW. The first issue with a previous fixed 8 Pa assumption used 3,892.024 kWh. These are different design assumptions and duties.

Reopened both RVTs and 16 DWGs per issue. Checked changed plots M-101, M-202, M-203, M-601, M-602, M-701, M-702 and the revised M-901. Matched identical plots by rendered hash. Checked the outlet pages of both performance reports (38 and 39 pages). Independent review confirmed 168 then 200 ports, 84 then 100 pairs, 20 then 22 routes, 50 then 60 displayed airflow cells and 16 unchanged terminals. Zero unexpected open ports, assigned zeros, cell faults or Revit warnings. PDF PageMode notices persist. Both still have 21 source holds. C through F lack separate ventilation, plant and drain paths. No independent blind-test score or site acceptance.

In a private checkout of `ee0be063` with these changes, 119 suites gave 2,241 passes including the [outlet tests](../tests/test_room_outlets.py) and [congested captions](../tests/test_routed_captions.py). All three separate Revit tests passed. Independent EnergyPlus replay matched 16 then 12 runs of 8,760 hours each (143 or 147 columns).

| Issue | Manifest SHA-256 | Independent review SHA-256 | Annual replay SHA-256 |
|---|---|---|---|
| First | `9bb41afcf032b51d624d8c6593fea5934f16235cf09c22f8ad0725ab9dfb0877` | `317bf2c0fc99ce3b1e7779bd7eb6ea11dea62764c94780efecb1c31240c0873c` | `480ece43398fdfd4f61a5e859abde62303b4e30fdd4e8d4f8191d7382d52d855` |
| Changed | `6b31750ffe078602619eb5d634d063eb24feb1f1126f8d2eb57a1cc78a118a8a` | `392d403fe76b9927c3441cdfca4a03b14b0d47b6c934aa7b13ab371db95f3be2` | `8ec1d1f01ebbeb9c4446edbd68312f32a9927530a06e15802cd42d84578debfc` |

## Trace physical air circuits and dimension gravity sections

Reviewed [D3 hierarchy cluster.js](https://github.com/d3/d3-hierarchy/blob/7bea49efdc1093b28a8d60d2f8717d8a17803564/src/cluster.js) and its [ISC licence](https://github.com/d3/d3-hierarchy/blob/7bea49efdc1093b28a8d60d2f8717d8a17803564/LICENSE) at v3.1.2. Ported the postorder layout to [duct_cluster.py](../src/bsa/plant/duct_cluster.py) with Mike Bostock's copyright and full licence. See [revision, file digests and changes](../src/bsa/plant/duct_cluster.json). Use ordered equipment marks, closer sibling spacing and physical plotting coordinates. No JavaScript runtime. Retained the existing RevitAirflowDesigner [tree port](../src/bsa/plant/route_options.json), [sheet utilities](../src/bsa/plant/bank_sheet.py) and [wall cut evidence](../src/bsa/plant/routed_sleeves.py).

The [system diagram](../src/bsa/plant/routed_schematic.py) places the equipment on the left, preserves the airflow direction and paginates long or wide trees. The [longitudinal section](../src/bsa/plant/routed_sections.py) uses reopened ports and wall crossings for direct gravity connections. Both run in the [routed delivery](workflow/ROUTED_AIR.md#trace-each-air-circuit-and-gravity-connection). The independent [diagram check](../benchmarks/independent-hvac/check_routed_schematic.py) and [section check](../benchmarks/independent-hvac/check_routed_sections.py) read the AutoCAD exports. Regressions cover altered or missing arrows, labels, rows, pressure, dimensions and opening locations. See [tree tests](../tests/test_routed_schematic.py) and [drain tests](../tests/test_routed_sections.py).

Rebuilt the [SUM4Re dwelling](https://doi.org/10.5281/zenodo.23808860) by Balado Frías, CC BY 4.0, from the same `4a06438f` brief and sensitivity weather with `bsa_deliver_hvac`. Linked a new load order `84d38527caf7ad03b726e1223d0f15a6f7b86fabd3f209d425e5fc5ff790c5ec` to the first receipt. Four occupants replaced one in B. No project authoring script or manual drawing edit. Six affected circuits, fourteen protected circuits and sixteen unchanged terminals.

Read and visually checked M-201 through M-203. All 20 circuit trees were present with 30 then 38 straight runs. M-201 showed the outdoor path rising from 29.8 to 83.8 m³/h. On M-202 a single 160.0 m³/h outlet became two 111.4 m³/h outlets. The common D160 supply split to D125 branches at 17.46 Pa design loss. Item 14 moved to M-203. M-301 and M-302 showed four gravity branches at 1:5. The 1,520 and 1,800 mm horizontal runs fell 19 and 22.5 mm respectively. The aligned dimensions read 1,520.12 and 1,800.14 mm. Levels display to the nearest millimetre. Verify traps, supports and disposal separately.

Independent reads of the 15 native sheets and the two RVT files found 168 then 200 ports, 84 then 100 physical pairs, 20 then 22 terminal routes and 50 then 60 displayed airflow cells. No reported unexpected openings, assigned zero flows, cell faults or Revit warnings. Compared the paired outputs on report pages 35 and 36. Existing sheets rendered identically to the reviewed cases. PDF PageMode notices persisted. The receipt retains 21 source holds. C through F still have missing outdoor, paired plant and drain paths. Keep the same assumed equipment and weather limits. Development regression only.

In an isolated checkout of `9060640d` with these changes, 117 suites gave 2,207 passes and the three separate Revit tests passed. Replayed 16 then 12 annual runs independently.

| Issue | Manifest SHA-256 | Native review SHA-256 | Annual replay SHA-256 |
|---|---|---|---|
| First | `6c64ad27ff5d42c7ff94a0f62d24c1634ba6fcd9f2bce549d45e8034c9e43358` | `2605b893b65cac28aa3e94714ca10d5f67d223926423af556786e08ce3c658fc` | `d1d9403a470b28d14bc965119742f8ab4b136dbfc3e933f55ae2137f15e0e1b0` |
| Linked change | `34e45d08b846dec12e01d6090011797185ac3eb06f7d861eb1d5ed8fac545dec` | `f07fac1eb68195885d9f2825ba21ecf778998467f6225e781871e68837e5a80c` | `2786ee5246d382a258a40e0f90763bd6ef8400ac9e5239b213fda1ca48046d00` |

## Reselect an outdoor unit after a simulated occupied shortfall

Rechecked [EnergyPlus 25.2 terminal capacity after piping correction](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/HVACVariableRefrigerantFlow.cc#L12299-L12313) (blob `aca2aa977becab57902c3693c866d06e998290ce`). Retained the simulation engine and [BSA coil model](../src/bsa/plant/routed_control.py). The model accepts declared net ratings and limits each pair to the lower indoor and outdoor output. No inferred VRF curves or new vendor code. Reused [the earlier intake selection](../src/bsa/plant/routed_intake.py), fixed-flow simulation and whole-system geometry checks. BSA owns the new [outdoor decision](../src/bsa/plant/routed_capacity.py), [read-only reconstruction](../benchmarks/independent-hvac/check_routed_capacity.py), [failure tests](../tests/test_routed_capacity.py) and [input contract](workflow/ROUTED_AIR.md#replace-a-limiting-outdoor-unit-after-annual-simulation).

Ran `bsa_deliver_hvac` from the same [SUM4Re dwelling](https://doi.org/10.5281/zenodo.23808860) by Balado Frías, CC BY 4.0. The comparison used Zurich sensitivity weather. Brief `4a06438f77f2eeda8e70196fa0df5ae478298182df62ee897c7a13db663bc1d5` retained two target sets with 23.95 / 23.50 °C summer / winter, with and without 69% RH control where eligible. Separate trials with lower winter targets had failed the higher airspeed comfort check. Additional indoor capacity alone did not lift the 2,600 W outdoor limit.

At unchanged controls and flow, A's assumed 2,600, 2,700 and 2,800 W outdoor heating steps gave 10.0, 2.5 and 0.0 min occupied supply limitation in the adverse case. Zone unmet time stayed at 0 h. The simulation stopped at 2,800 W before trying the allowed 2,900 W. Outdoor unit ODU01 retained 2,600 W cooling, limited to 2,520 W at the indoor unit. Across the six cells adverse HVAC electricity rose from 3,890.346 to 3,892.024 kWh, hourly peak from 2.493 to 2.566 kW. The 0.20 m/s comfort result stayed at 2,648 of 3,285 hours in A. Review the cost of eliminating this supply limitation. Constant COP, sound power, line kit, ratings and compatibility are assumptions.

Load order `b7b3da5c16380b70817d51967f23168784ea0d3e207549a55f85b0d6de73eed5` released B only, increasing occupancy from one to four. B's original intake had 67.167 occupied hours of limited supply under adverse exposure. Selecting HX2 reduced this to zero. B reached 222.8 m³/h local and 83.8 m³/h outdoor air. ODU01 and 16 protected terminals stayed fixed. Adverse total reached 4,403.432 kWh and 2.904 kW. Four unpaired rooms and their missing outdoor and drain paths remain open, along with 21 source holds. No site verification or blind score.

The first independent reader confused the outdoor intake with the local unit because both supply air. Now identify local equipment by both circulation paths and reject multiple matches. Reread the unchanged issue. Checked Revit comments, 168 then 200 ports, 50 then 60 displayed flows and 10 native DWGs per issue. No unexpected zero flow, open ports, Revit warnings or schedule mismatches. Inspected M-503 and the paired tables on pages 35 and 36 respectively. Other plots matched already reviewed renders. AutoCAD PDF PageMode notices persisted.

Ran 115 suites in an isolated checkout of `cedc96a0` with these changes. 2,182 tests passed. All three host-only tests passed separately. Independent replay of the 16 first and 12 changed EnergyPlus runs compared the archived hourly records for every case.

| Issue | Manifest SHA-256 | Independent review SHA-256 | Replay SHA-256 |
| --- | --- | --- | --- |
| First | `b84b77495cfda57304deb86836a4a98ff7de7995d31ffaf2459a567f7a26274c` | `120cd4c3c5ab2b4faf20168aa3fb55c68a5bef39f0b3bb61182ec95d5ef41d3c` | `33b1ea80d5e23abdcc00470c122fa47ed9c73179dd72dd9afab43824c1f30290` |
| Change | `d53701d1d26a421454e422a8f2fbc198336f9c7462956ec261a56545e1e6af2d` | `c2d8bf4477efa32f8d6c0a55dcf81e9b8c7ff0d9c7d2562824d8d56dd1744d17` | `f4543fe48f2393e36c7dea15d3cf3cc3f71339b54efa37fa42f517b2be32fe82` |

## Match ventilation coils to dedicated outdoor units

Checked [EnergyPlus 25.2 piping corrections](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/HVACVariableRefrigerantFlow.cc#L12301-L12313) (blob `aca2aa977becab57902c3693c866d06e998290ce`) against the [engineering reference](https://bigladdersoftware.com/epx/docs/25-2/engineering-reference/variable-refrigerant-flow-heat-pumps.html). The dedicated split study lacks product curves for a VRF correction. Require net capacities across approved lengths for all eligible coils, including replacements. Retained BSA [pipe selection](../src/bsa/plant/room_plant.py), wall checks, [intake pairing](../src/bsa/plant/room_intake_drain.py), [facade recovery](../src/bsa/plant/room_siting.py) and package checks. See [brief inputs](workflow/ROUTED_AIR.md#connect-each-neutral-air-unit-to-a-dedicated-condenser).

Rechecked the MIT [textalloc candidates](https://github.com/ckjellson/textalloc/blob/5ab4319e9798e76e07d05eb105b555855061e05f/src/textalloc/candidates.py) and overlap tests against the [existing port and attribution](../src/bsa/_cad/textalloc/upstream.json). Retained that implementation. BSA [prunes unsupported label positions](../src/bsa/plant/bank_annotation.py), tries stacked labels and can place a side register at 1:50. No new third-party code. [Rotation and tamper cases](../tests/test_room_intake_plant.py) include swapped gas receiver, room, clearance side, insufficient capacity, missing connector and incorrect aperture.

Development using the same [SUM4Re dwelling](https://doi.org/10.5281/zenodo.23808860) by Balado Frías, CC BY 4.0, with Zurich sensitivity weather. Brief `cb294a327b80c4f430cacafd14bb9f10645ec5cc86d4d72047f338bfd39db95b` assumes dedicated 1,400 W cooling and 1,600 W heating condensers at 60 dBA sound power, a revised local XL connection kit and the listed access and pipe choices. Two separate refrigerant pairs ran 5.0 and 3.6 m per line. Two 1.52 m intake drains fell 19 mm each to separate air breaks. Actual product matches, charge, support, maintenance, discharge, site airflow and noise remain open.

The first Revit run stopped at DOAI01 on s110, 195.25 mm observed against 195 mm with a 0.2 mm tolerance. Projecting jambs between unrelated cuts introduced a 1.714 mm strip. Splitting the sound 19.5 mm lintel halfway clipped a 10 mm probe by 0.25 mm. [Partition by vertical bands](../src/bsa/roomair/native.py) keeps the full web from 2.110 to 2.1295 m. [Both slicers](../tests/test_roomair_wall_columns.py) still reject physical 1 mm piers. Reissued from IFC with unchanged tolerances.

Used `bsa_deliver_hvac` twice. Order `399c6d75cc9a2822132724480aa3207a950f98c5c26b795d3e0dc8714305b816` raised B from one to four occupants. B changed from Study M to H, 160.0 to 222.8 m³/h recirculation and 29.8 to 83.8 m³/h outdoor air. F02 loaded power rose from 2.893 to 5.148 W, each ODU02 line from 3.0 to 3.6 m. Screened 20 windows at 49.561 then 48.780 dBA, 297 then 295 h worst wind alignment. Six-zone HVAC estimates were 3,218.304 / 3,890.346 then 3,773.409 / 4,401.733 kWh in the two envelopes. U01 still had 10 min of occupied supply limitation under adverse exposure. Four rooms lacked outdoor paths, local plant and drains. Retained 21 evidence holds in each issue.

Native readbacks found 168 then 200 ports, 84 then 100 physical pairs, 20 then 22 terminal paths, 50 then 60 airflow displays. No unexpected zero flow, open ports, warnings or schedule mismatches. All 16 openings retained correct sizes at each issue. Inspected the changed AutoCAD plots including M-101, M-401, M-501 through M-504 across the two issues, with remaining renders matching previously inspected plots. Ten DWGs each. Reviewed the intake tables on pages 19 and 20 respectively. PDF PageMode notices persisted. The first cross-issue audit tried to subtract nested plant records. [Compare each protected record](../benchmarks/independent-hvac/check_room_reselection.py) exactly and allow tolerance only on scalar measurements. Rechecked the unchanged packages. All 16 protected terminals remained in place.

Isolated checkout from `3f8fe0e3` plus this work, 114 suites, 2,157 passed. Ran the three host-only tests separately, all passed. The two review packages contain 215 and 217 files. Independent EnergyPlus 25.2 replay checked all 40 runs at 8,760 h and 143 or 147 channels each. Development evidence only.

| Issue | Manifest SHA-256 | Independent review SHA-256 | Replay SHA-256 |
| --- | --- | --- | --- |
| First | `30d29bc25e237edf1ec824357a0cdf9a9ebadfe57cb95a9eee0039f8e0d67f3a` | `78956717c0d45ebe55fd3eee154d85f77fa48c26a2650c2bdc33ae99aea68b89` | `e9b889514602d60e7f51c519029997f8ae5fc38c233641cfb7b2758aea7f2dd4` |
| Change | `e719ea92c1726d0de25a4ac5493c9d550bea683dadd582e05612a2f96817ed20` | `602eba2d9dd936684becd6d098d61777034982ed6fa7bc5d1dad5f19d8852457` | `a93604275f0d6f235d13dd2aaf8bc6d6484c5c93378478952bc00bef1ff2ad2c` |

## Refit the room trees and recover an exposed ventilation inlet

Rechecked [RevitAirflowDesigner](https://github.com/RevitAirflowDesigner/RevitAirflowDesigner/blob/b0505195723ea8583849375b0f8cfe829a2d6c05/python/RevitAirflowDesigner.py) against [BSA's existing MIT port](../src/bsa/plant/route_options.json). Retained its graph and airflow logic. Reused the BSA station alignment, outdoor path, fan, pipe, aperture and [exterior checks](../src/bsa/plant/routed_exterior.py). The [end stations](../src/bsa/plant/room_trees.py), [assembly replacement](../src/bsa/plant/room_siting.py) and [independent review](../benchmarks/independent-hvac/check_routed_exterior.py) are BSA code. No new third-party source. [Inputs and search limits](workflow/ROUTED_AIR.md#recover-a-rejected-outdoor-air-layout), [fault cases](../tests/test_room_siting.py).

Development on the same [SUM4Re dwelling](https://doi.org/10.5281/zenodo.23808860) by Balado Frías, CC BY 4.0. A second direct plant with the smaller cabinet and taps could not fit the first arrangement. One of the rejected trials screened 2,286 pairs without meeting the specified gap and 300 h limit. A separate sensitivity brief `dac22fa4816ad0538c4e5c6973ddda0c18fd06d6cf23b6331067748fa184399e` assumed a 1.38 m cabinet for A with access at either end and liquid, gas and drain offsets of −240, −400 and −640 mm. All product sizes, sound powers, weather applicability and permissions remain assumptions.

From the IFC, `bsa_deliver_hvac` shifted U01 by 2.167 m to an end station and rebuilt supply and return. All initial outdoor routes failed. The first complete geometry gave 50.318 dBA and 383 h. The retry screened 330 pairs in A and eight in B. Moving HI01 and its branch, unit, drain and openings brought worst alignment from 306 to 297 h at the same 10.8 m total copper. Predicted sound at the critical window stayed at 48.902 dBA. Rechecked against 20 IFC windows and Zurich sensitivity weather. Inspected page 22. The 3 h margin is small, and alignment cannot quantify re-entrainment.

Change `76474273134101723163c12c9c4c6a1ef6e63279b223d68d9d89df570d209245` increased B from one person to four. Recirculation rose from 160.0 to 222.8 m³/h, outside air from 29.8 to 83.8 m³/h and F02 loaded power from 2.893 to 5.148 W. ODU02 moved from 3.0 to 3.6 m. Predicted 47.969 dBA and 295 h. The other 16 terminals stayed fixed. Reopened 152 then 184 ports, 20 then 22 terminal paths, 50 then 60 schedule cells and 12 openings each. No open port, unintended zero flow, schedule fault or Revit warning. Ten AutoCAD DWGs each, reviewed plots including M-101, M-401, M-504 and revised schedules. Identical renders reused prior visual checks. AutoCAD PDF PageMode notices persisted.

Annual estimates rose from 3,218.304 to 3,773.409 kWh under declared exposure and 3,890.346 to 4,401.733 under outdoor exposure. U01 still reached a limit for ten occupied minutes in the latter case. Both full split checks **failed** for AI01 and AI02. C through F lacked dedicated ventilation, plant and drains. There are 21 source holds. Neither issue is eligible for blind scoring or approval.

- First manifest `a3816081ced63c37891a83656eed4990a408886635dbedc47426ec6c3358142c`, review `12f0854b2edf301c2304e35e198e217e0d5a46b6285e2f318c19b48c614073c8`, replay `11fa9247aa91ab1247ab40056706c343a11fe6639c5b28e6c79d161d7fc9894d`.
- Revised manifest `ca719248934d9cbc8c99362ab70416f9c3446b6d82f7819da5fdbf29b020a60f`, paired review `14e1427c8c64e3350fe9faa050b1fc86a01b265bce4450cb132f6b8220c0fb92`, replay `3a608f6e2a7387ee9bb9823ccd460a824f3afa31bedb90dce5fdac2c6c02ea0b`.
- Across both issues 40 EnergyPlus replays matched the saved hourly series. From `c1a122aa` plus this change, 2,126 tests passed across 113 suites. Three licensed cases passed separately. Verified Revit exit.

## Check coil water and separate intake drains after reopening

Compared [EnergyPlus 25.2 WaterCoils.cc](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/WaterCoils.cc#L4688-L4698), blob `7e34d2141b3a2a2b4b35e86e67bab755b2955970`, with BSA's existing mixed humidity calculation, gravity capacity, [taps](../src/bsa/plant/room_intake_drain.py), [control](../src/bsa/plant/routed_control.py) and [comparison](../src/bsa/plant/routed_condensate.py). Reused the pinned simulator, BSA routing and Revit API adapters. No new upstream code. Meter dry-air flow times humidity ratio reduction before reheat. Compare the latent balance with the leaving temperature correction, annual mass and subhourly maximum from SQL. This assumes immediate drainage. [Inputs and physical limits](workflow/ROUTED_AIR.md#drain-each-intake-independently). No pan dynamics, trap, downstream connection, discharge consent or field evidence.

Development on the [SUM4Re dwelling](https://doi.org/10.5281/zenodo.23808860) by Balado Frías, CC BY 4.0. Same Zurich sensitivity weather as below. Assumed a 720 mm wide intake case for the new outlets. Running `bsa_deliver_hvac` on brief `b1d0150942f005aa42e2bd723715cb4dcf122136bd4a315c42aca660582cda21` rejected the 140 mm offsets for interference and used the authorised 290 mm offsets. Each line has 1.52 m horizontal run and 19 mm fall. A first Revit reopen caught a 121 × 122 mm hole for CAI02 where 121 × 121 was required. The former horizontal wall slices dropped a 1 mm interval between unrelated opening crowns. [Partitioning by cut footprint](../src/bsa/roomair/native.py) keeps separate elevations and rejects true thin webs at the original readback tolerance. Reissued from IFC. [Wall cases](../tests/test_roomair_wall_columns.py), [outlet and fault cases](../tests/test_routed_condensate.py).

Order `184ab8bd6ad2078bddf0aba306f9fe91508838017bc8b0097515e31b5942483b` changed B from one person to four. Circulation rose from 160.0 to 222.8 m³/h, ventilation from 29.8 to 83.8 m³/h. B's intake water rose from 33.529 to 94.285 kg/year, peak 0.1863 to 0.5239 L/h. Local peak rose from 0.4280 to 0.7415 L/h under declared exposure. AI01 stayed at 73.920 kg/year. Reopened 140 then 172 ports, 20 then 22 terminal paths and 50 then 60 schedule values. No open ports, unintended zero flow, warnings or schedule faults. Preserved 16 terminals. Nine DWGs each. Checked M-101, M-401, M-501 through M-503 and water tables on pages 29/33 then 31/35. Remaining renders matched inspected plots. AutoCAD PDF PageMode notices persisted.

The [independent review](../benchmarks/independent-hvac/check_routed_condensate.py) initially stopped at two incomplete splits, then found an intake with a third connector, a tilted outlet face extending 0.30 mm and a structured change record. Rechecked the untouched transfers against separate air and pipe ports, both inclined lip corners, protected drain assemblies and the simulated water balance. The unchanged whole-system check still **fails** for AI01 and AI02. Their air breaks establish no refrigerant pair. Five other wet units lack drains, four rooms lack outdoor paths and 21 source holds remain. Neither issue qualifies for blind scoring or approval.

- First manifest `67029a3de385a398a0d63473fbcc056f4de26708e9ef8cc95555d42c23595e90`, review `a2ea9f3489e80340fbe121c70dea21613c1a32c56b1299171a771277c26fc38f`, replay `ba2ca74f15b1ca79ef9a8d8b1f58201854a480001d6af02dd589e42df30742b9`.
- Revised manifest `a17fbb3d65a8eb7c31f7ae9a8aadc8f454e754914da18b41a71cc0ed61eafbe3`, paired review `ea158ce20cb65dcf71a8674abcbe5c4daee940c7be17bc7662bd401681002ef7`, replay `7e81aa422b7fd28a6238f2359ff070eb63534377b86b699deb6dc7c7696d5e00`.
- Across both issues 40 EnergyPlus replays matched the saved hourly series. From `271a835d` plus this change, 2,109 tests passed across 112 suites. Three licensed cases passed separately. Verified Revit exit.

## Re-select an intake coil from occupied performance

Checked [EnergyPlus 25.2 OutdoorAirUnit.cc](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/OutdoorAirUnit.cc), blob `6dc80d81ad8b7d5af21ad4dc705a8dead7d4c6d1`, particularly the downstream fan adjustment, against BSA's [two-stream control](../src/bsa/plant/routed_control.py) and [outdoor peak treatment](../src/bsa/plant/room_outdoor.py). The upstream simulator remains a Setup-pinned engine. The missing decision was whether meeting peak duty leaves enough sensible capacity to dry the supply during the year. Reused the existing simulator, physical readback, [annual search](../src/bsa/plant/routed_annual.py) and [schedules](../src/bsa/plant/routed_seasons.py) with a [BSA-owned interchangeability and rating check](../src/bsa/plant/routed_intake.py). No new third-party code or product data. See [conditions and decision order](workflow/ROUTED_AIR.md#re-select-the-ventilation-coil-after-annual-review) and [fault tests](../tests/test_routed_intake.py).

Same [SUM4Re exercise](https://doi.org/10.5281/zenodo.23808860) by Balado Frías, CC BY 4.0. The two `bsa_deliver_hvac` runs used the original IFC, brief `b7ef21c4dacbf48ad9586ec2128234e9372e9cc880ced44c18680570fb5de3bc` and linked order `70dc57c144f57071bde98dcd54d42253c3f72ef4c609f439b95eb4ac06a200c2`. For development only, permitted a higher capacity coil at the same resistance, COP and geometry. Required zero occupied supply temperature limit hours. Eight settings per boundary. The first issue selected HX2 for A and retained Base for B. Increasing B from one person to four selected HX2 there as well. Its occupied limit fell from 67.17 to 0 h. Peak simulated sensible cooling reached 572.94 W against the previous 400 W rating. The changed room's declared occupied RH maximum fell from 72.20% in the held design below to 65.57%. The four hours above 70% fell to zero. Total HVAC electricity increased by 1.245 and 0.529 kWh against the same load change below. These estimates assume the same COP. The other five room controls were locked.

The [independent checker](../benchmarks/independent-hvac/check_routed_annual.py) initially indexed the heater fields from the end of the expanded schedule and rejected the first PDF. It now checks those values separately from the intake columns. Rechecked the same untouched delivery. Both transfers had seven native drawings. Checked both M-901 plots and the coil and moisture tables. Other plots matched previously inspected renders. Reopened 132 and 164 ports, verified 20 and 22 paths and 50 and 60 schedule values. Sixteen protected terminals stayed fixed. No open ports, assigned zero flows, Revit warnings or schedule faults. AutoCAD PDF PageMode notices remained. Both boundaries met the exercise's thermal checks. Four missing outdoor paths, five unpaired units, drain provision and 21 original source holds still preclude acceptance.

- First manifest `839d90825628360dee9915c95f02b835a49eb12b13eb37487b230bf40dea73d9`, independent review `c3448c5c0a69619ce5e7db0c741c562e0f9b7e0adabe42f9f34407ac3e3bbc71`, replay `db3dbe11302c93e316e866f9e832b7a3ae91b42eb286c1e402308bbb37bf6e90`.
- Revised manifest `d09de2cc28f5d1fbf4b86a6ec925fa46e3fab98a1d0b755697f6421347e2a049`, paired review `d1d1545c2d3ebf1f4b663152795512477c20c2164588779e3f62bb01c5b7aa1c`, replay `c1e4d48985a7987165a3a9b4c97f839164aa9be7640b4688eab8e48271a54dc9`.
- Forty EnergyPlus replays reproduced all 8,760 values per series. Isolated at `f3818c4d` plus this change, 2,091 tests passed across 110 suites, followed by three licensed host tests. All job Revit processes exited.

## Deliver simulated routed layouts through the normal HVAC command

Compared the existing [EnergyPlus adapter and simulation checks](../src/bsa/plant/routed_annual.py), [native correction certificate](../src/bsa/plant/issue_audit.py), [private transfer](../src/bsa/roomair/transmittal.py) and [fresh host comparison](../src/bsa/roomair/delivery.py) with the upstream host and engine workflows below. The missing operation was routing and verifying a single handoff across these implementations. Reused those functions in [routed delivery](../src/bsa/plant/routed_delivery.py). Revit, AutoCAD and EnergyPlus remain pinned host or engine integrations. No new upstream code or data. The [normal command](workflow/ROUTED_AIR.md#deliver-a-simulated-layout) validates both digests, excludes author scratch files, compares the staged RVT and all DWGs with fresh host results, checks the input files once more and transfers only on agreement. [Tests](../tests/test_routed_delivery.py) cover changed inputs, wrong lineage, failed reopens and compatibility. The [independent package checker](../benchmarks/independent-hvac/check_routed_package.py) imports no BSA design functions.

Used MCP `bsa_deliver_hvac` twice from the original [SUM4Re development IFC](https://doi.org/10.5281/zenodo.23808860) by Balado Frías under CC BY 4.0 with the same hypothetical moisture requirements as below. Changed B from one person to four by order `441e6803c84e76b309486dbf8d8b51732b93b198423345528138c017b16c9da6`. Neither run needed a project author script or repair. Study M became H. Recirculation rose from 160 to 222.8 m³/h, outdoor air from 29.8 to 83.8 m³/h. Sixteen terminals stayed fixed. Fresh readbacks gave 132 and 164 ports, 20 and 22 traced paths, 50 and 60 verified schedule cells. Neither had an open port, a zero assigned terminal flow, a schedule fault or a Revit warning. All seven DWGs reopened both times. Checked the changed M-901 plot and the duty and humidity tables in the 31 and 32 page reports. The remaining plots matched inspected renders. AutoCAD PDF PageMode notices persisted.

The change **failed** the occupied humidity exercise on the declared boundary. With no feasible setting B retained the first target, with four hours above the ceiling. The best trial still missed one hour. Intake AI02 was limited for 67.17 occupied hours. The transfer flags this result and retains four missing ventilation paths, five unpaired units and 21 source holds. These are review packages. No building, product or field acceptance is implied.

- Initial manifest `9f152c1168504710557dc55a096e1ec7f4f93ba163853c177db93a3c67101885`, independent check `fcb00811ee4142a4e260bfc706e40a6f2b583f72864c7e17be3e0c0b2385cbf0`, replay `dc354be8e2282a73df4df57315b4f3ce7f9154de93374fd1847f649521199802`.
- Revised manifest `6dfa480301f5afae7e1265ee326d141a6b1b6edde5e07540c28a5c2ad000ac75`, paired check `2600ae37a0efa45edc00c604473b51ae8f06031bb626c9e1a69e23be1543f788`, replay `900b66f4be97a4b29a124d0b9730cffb211438d72797574b90359512f3a97d42`.
- Across both packages, 24 independent EnergyPlus replays agreed on every hourly series. Isolated at `b687f423` plus the nine code and test files for this change, 2,075 checks passed across 109 suites. All three separate host tests passed. Job Revit instances exited.

## Screen moisture control with declared integral heat

Compared the [EnergyPlus 25.2 unitary CoolReheat control](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/UnitarySystem.cc) (blob `31c38bdf874c74b76e754dfeb287b7a67211ae9b`) with [shared terminal trim](../src/bsa/plant/bank_trim.py) and [coil contact](../src/bsa/plant/bank_contact.py). The large engine remains pinned by Setup. A terminal heater requires its own physical installation. This option applies only to the rated integral heater in the selected cabinet. No hardware or capacity is inferred from the cooling rating and no new external code or data is distributed. BSA [calculates a supply humidity target](../src/bsa/plant/routed_moisture.py) from the occupied latent gain, infiltration and outdoor path, limits the cooling request by available trim, and [meters electricity](../src/bsa/plant/routed_balance.py) at unity for the resistance stage. The [room comparison](../src/bsa/plant/routed_annual.py) keeps an initial trial without active drying and rejects excess occupied humidity, including invalid comfort periods. See the [example](workflow/ROUTED_AIR.md#check-humidity-and-integral-electric-reheat), [capacity tests](../tests/test_routed_annual.py) and [read-only audit](../benchmarks/independent-hvac/check_routed_annual.py).

Same [SUM4Re development model](https://doi.org/10.5281/zenodo.23808860) by Balado Frías, CC BY 4.0. Assumed 70% ceiling on occupied hourly mean RH and a 300 W option on Study L only. The original setting exceeded the test limit for 2,084 occupied hours in C and 2,493 in F on the declared envelope. A 61% command used 1,014.00 kWh resistance electricity on that boundary and missed the other boundary's comfort target in C and E. The search retained sensible operation for A and B. At a 69% target for C through F the combined cases had no excess or unavailable hours and met the two comfort tests. Reheat cost 442.77 and 536.92 kWh. Total estimates increased from the sensible-only summer reset of 2,614.63 and 3,194.15 kWh to 3,222.61 and 3,896.18 kWh. This is a cost of meeting the additional exercise requirement. Missing routes, heat rejection, drain provision and product approval still require review.

MCP `bsa_author_air_network` and `bsa_reopen_hvac` on brief `cd3ce7193d848939f0955bf71b490129b20ffccbbdeb8abee1552c408769ec88`. Issue `ebd9c6b4df410e47a0f33214e9d8f1295eeac74a24640f51954d6d5f62da2252`, independent audit `879344c0311f232f721ec9452c98a9ef0c19f55a43aebaedac756892ed02bab7`. Verified 132 ports and 20 air paths. Checked the new M-901 plot and moisture table in the 31-page report. The other six plots matched earlier inspected renders. AutoCAD PDF PageMode notices remained. All 12 independent EnergyPlus replays reproduced the full 127 or 131 hourly series exactly, ledger `baab558a3c5b02c4aa1e27dcd491075fcde10b7c176dbe31d6b2081a68ae879f`. Isolated against `674b6fb6` with this change, 2,067 tests passed in 108 suites. All three additional licensed host tests passed. Job Revit processes exited.

## Simulate seasonal controls before and after the native room issue

Checked the [EnergyPlus v25.2.0 ideal loads implementation](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/PurchasedAirManager.cc) against [the shared controller](../src/bsa/plant/bank_control.py) and the [zone writer](../src/bsa/roomair/energy.py). Keep the large simulator as a [pinned adapter](../scripts/setup_energy.py). The simulator accepts EMS supply mass, temperature and humidity overrides. The source duty and actual capacity constraints still have to come from the design. Reused the existing [attributed MIT comfort port](../src/bsa/roomair/upstream.json) with its domain checks. No new engine source, proprietary data, weather or standards text imported.

The [envelope adapter](../src/bsa/plant/routed_envelope.py) checks the IFC grid contacts before returning to world coordinates. BSA's [two-stream control](../src/bsa/plant/routed_control.py) balances the separate fresh air duty and room predictor load, limits wet cooling by bisection on leaving temperature, adds fan heat and sends the combined state to the zone inlet. The [balance](../src/bsa/plant/routed_balance.py) checks all hourly inlet values and subhourly peaks against the design. The [control search](../src/bsa/plant/routed_annual.py) binds both exposure cases to the design, equipment comments, [M-901 and performance tables](../src/bsa/plant/routed_seasons.py). See [operation](workflow/ROUTED_AIR.md#run-annual-simulations-and-write-the-selected-controls-to-the-model), [real-engine regression](../tests/test_routed_annual.py) and [independent checks](../benchmarks/independent-hvac/check_routed_annual.py).

Development on the same [SUM4Re](https://doi.org/10.5281/zenodo.23808860) six dwelling cells by Balado Frías (CC BY 4.0). MCP `bsa_author_air_network` with study `17b782dd3efe4496442c6583982a601382b2ebaa9ba126875bd9d54473c3ec0a`. The first draft correctly stopped when comparing a room in the combined run with a different whole-floor trial. Room C differed by one comfort hour on declared faces and 0.001745 kWh with all disputed faces outdoors. The fix simulates the combined settings before Revit. It requires exact reproduction of the combined input, climate, results and hourly electricity on replay after reopening. The retained draft was never promoted.

Three target pairs, two boundaries, a combined check and native replay per boundary. First control search moved four rooms to 23.95 °C in May through September. In the declared case the 0.20 m/s counts improved from 2,451 to 2,706 for A and from 2,602 to 2,944 for B out of 3,285 hours. Electricity for this 53.83 m² scope changed from 2,628.32 to 2,617.96 kWh and from 3,206.55 to 3,198.08 kWh with the disputed walls exposed. After the one-to-four person order for B (`622da9f0d19a2b43a79a21c72274fb2d361587ef1a756bbad85b2155c6f06327`), Study M became Study H. Recirculation rose from 160.0 to 222.8 m³/h and the balanced outdoor duty rose from 29.8 to 83.8 m³/h. The other settings stayed fixed. The revised estimates were 3,171.45 and 3,708.41 kWh. C and F still require humidity review. The upper exposure case has five and 86 hours respectively outside the comfort domain. Four cells lack a proposed outdoor path and five lack paired plant. Ratings, operations, room uses, orientation and comparison station are exercise assumptions. No field evidence or release credit.

Issues `c8ea17d72f84df55e0e7919e5cfea138ef8b19a6ddc800799991e337397c74e3` and `64148fa8298319d243356f325abcc613dfce5c5c4a01a2956e0d288fdbe0ac1b`. MCP `bsa_reopen_hvac` and independent review digests `353d1d49f42e4990a921b4fef4d1e3f6a4164f4c98894e6c28796880fd00bf2a` and `bfc9e7f824bd54002849f82b54a17e771035a86a16864f2b89bd226d71f18224`. The two fresh captures had 132 and 164 ports, 20 and 22 complete paths, 50 and 60 verified airflow cells, no warnings, open ports, zero assigned terminal flows or cell errors. No manual modelling or native retry. Six affected circuits and 16 unchanged terminals. Each set had seven AutoCAD reopenings. Inspected M-901 plots and annual tables. All twelve other plot renders matched the preceding inspected plots pixel for pixel. The PDF reader still reports duplicate AutoCAD PageMode metadata. The performance reports had 29 and 30 pages. Occupied unmet time was zero even though intake AI02 reached a coil bound for 67.17 occupied hours after the change. Keep that limitation visible.

Also ran the [standalone reviewer replay](../benchmarks/independent-hvac/replay_room_series.py) with the original EPW, receipt and separate EnergyPlus executable. Each of 20 runs reproduced all 127 series exactly at every one of 8,760 hours. Replay digests `b60d3048b05034dc2259858f33668bacf5bb05c9b12fa8c25e5f75345a064726` and `91e8d77291f1796e6e9c2a853fdf972e30ff1d99cb16f572c7b1f819fe17317c`. Isolated against `7593e539` plus these changes, 2,064 tests passed across 108 suites. The three licensed host tests passed separately. Confirmed job host exit.

## Bind simultaneous cooling measurements to a routed room issue

Rechecked [Wenta balancing](https://github.com/ModelTok/wenta/blob/3e2e2577d6b042c53883f2fe3b8214dddae78ac9/csharp/Wenta.Core/Balancing.cs), [Buildings volume sensing](https://github.com/lbl-srg/modelica-buildings/blob/v12.1.0/Buildings/Fluid/Sensors/VolumeFlowRate.mo) and [pythermalcomfort ankle draft](https://github.com/pythermalcomfort/pythermalcomfort/blob/d5aab373285c0c65ff3495378036986360354067/pythermalcomfort/models/ankle_draft.py). A calculated branch flow, a simulation sensor or a local ankle prediction cannot fill a missing observation. Kept the existing attributed BSA ports and the existing [split traverse](../src/bsa/split_system/field.py), [CSV reduction](../src/bsa/split_system/air_log.py), [simultaneous distribution checks](../src/bsa/split_system/coincident.py) and [shared log quality and residuals](../src/bsa/plant/bank_measurements.py). No additional external source, library or field log shipped. Added [routed measurement plans and review](../src/bsa/plant/routed_measurements.py), [independent native comparison](../benchmarks/independent-hvac/check_routed_measurements.py), [usage](workflow/ROUTED_AIR.md#plan-a-cooling-test-and-review-simultaneous-readings) and [regressions](../tests/test_routed_measurements.py). The 5 Pa tolerance on total fan rise is a project screen independent of the shared design's static pressure test.

On the same [SUM4Re development dwelling](https://doi.org/10.5281/zenodo.23808860) by Balado Frías, CC BY 4.0, issued the preceding exterior brief through `bsa_author_air_network` and changed B from one to four people using order `20a699a5130e46e77a55aee1b8df52283a13b7bbd2ba347b8626fda0e6ff29d6`. Receipts `db6f105c80ebcddc5bbfdd3f5b35320127be395427d00b32326eac233b73b933` and `d1a9069b013352954836204b600994e8d1ac11b4e974affc2a8155ac643bd577`. After `bsa_reopen_hvac`, independent records `8da0a5c5adf515b996eb08bb61d7d83f568160f463f30563fc0d327053642b66` and `63fad435a19bcff31efab9522a859f8d4849434dd5831b0f9969dc6bda0e36d1`. Paired comparison `226d4538aa44aaeebc757625cb020f904236618fb8a0835efc9b9b8464b8ca26`. Native readings gave 132 then 164 ports, 20 then 22 terminal paths, four weather hoods and 50 then 60 displayed flows. No open ports, Revit warnings, assigned terminal zeros or schedule discrepancies. The twelve DWG renderings matched the visually checked air and plant sheets at 1,370 pixels. Visually checked the room and fan tables in the 24 and 25 page reports. Rechecked every printed station row. An alias test retained native identity when the plotted number differed. Thirteen faulty station or print records failed.

An initial MCP call caught a missing worker registration. Added a registration test. The working `bsa_check_routed_measurements` generated 156 then 158 channels and rejected reuse of the old map. B's target per side rose from 52.72 to 85.17 L/s. Each plan called for 20 air circuit checks, 10 fan groups and 48 blank temperature and speed locations. C and F could not provide full traverses. Three synthetic timestamps tested simultaneous readings. Moving 139.9 m³/h from S01B to S01A at one timestamp kept both the room and circuit totals correct and failed exactly those two stations. CLI `check-routed-measurements` held missing data, located the four out-of-band points at the middle timestamp and failed the faulty unit, circuit, fan rise and fan balance. Even the log at target stayed pending. No actual readings, commissioning claim or blind score. In isolation on `0cad4ddb` plus these changes, 2,058 tests passed in 107 suites. The three licensed host tests passed separately. Verified host exit.

## Screen direct routes against whole-window sound and intake exposure

Rechecked the existing [Acoustic Toolbox sum](https://github.com/MitchellAcoustics/acoustic-toolbox/blob/df035ef0914c4aa84a084b384be54dd7b2cc1cda/acoustic_toolbox/decibel.py) and [Pawan Gu's divergence](https://github.com/PawanGu/iso9613/blob/e940ce18fa2ca3b0b72fb0a9e78077bc49609023/iso9613/propagation.py) against [BSA's retained source records and licence references](../src/bsa/split_system/upstream.json). Reused those ports in [sound](../src/bsa/split_system/sound.py), the exact sphere correction in [bank_exterior](../src/bsa/plant/bank_exterior.py), [station alignment](../src/bsa/plant/bank_weather.py) and the [EPW fields](https://bigladdersoftware.com/epx/docs/22-1/auxiliary-programs/energyplus-weather-file-epw-data-dictionary.html). No new external code, weather data or standard text redistributed. The common air handler screen used window centres and an annual cooling mask. For this separate layout scope [direct routing](../src/bsa/plant/routed_exterior.py) checks entire window volumes and simultaneous operation, then checks the chosen arrangement at reopened coordinates. Reused the attributed textalloc candidates through [bank_annotation](../src/bsa/plant/bank_annotation.py) with an explicit pipe centreline target and nearest-segment guard. See [usage](workflow/ROUTED_AIR.md#screen-outdoor-sound-and-intake-exposure-during-routing), [regressions](../tests/test_routed_exterior.py) and [independent review](../benchmarks/independent-hvac/check_routed_exterior.py).

On the [SUM4Re dwelling](https://doi.org/10.5281/zenodo.23808860) by Balado Frías, CC BY 4.0, same IFC `818dc205285628cfe71538e8484b80714e78bbb30d66660ee1d51909f5ddfe94`, used the Zurich Affoltern TMYx EPW `da3080bece54c41ab3021ed09eba7e268064bcbae64203a0f8ac81ca7ae340ec` as a sensitivity case only. Used hypothetical 60 and 41 dBA powers, 51 dBA project ceiling with 1 dB held back, 0.3 m near-field cutoff, directivity 2, 1 m plan gap and 300 aligned hours per pair. These study conditions provide no local climate, manufacturer or statutory evidence.

Issued with `bsa_author_air_network` from `1c0a1c7f67af6e13964a21da058781375c2bcb6259128d2d1860a90919c07a8b`, receipt `944306d5f88c88d3c178981212f985f510dc5436fa9f05877ff7a219d062f5c9`. After `bsa_reopen_hvac`, independent `check_routed_air.verify` record `6458e7446bc9a45a567e392eef109a6015785ed450005c8e8e9dda492faf5ef8`. Five sources, twenty IFC opening prisms and six source–intake pairs. Of 8,760 hours, 1,446 were calm. At one person in room B the first feasible arrangement used 5.4 m copper, 49.903 dBA at o13104 and at most 289 h across five wind bearings. The 0.097 dB remaining margin is smaller than realistic input uncertainty. Rejected 18 in-memory faults including moving a source, dropping a window, changing station, direction counts, product power, field status, copper length or the printed decision.

Reissued through the same MCP command with `revise_from` and four people in B, order `9a4d8b5537cceaaee70ad779c35e8d4d512278a35d5e92bf45fb148cf56e1c38`, receipt `177a1e03d5039a80eaf277c278d8e8fe59d21bd403f4834af5049e4f9de43375`. After a fresh native read the independent review reconstructed each alternative from both pipe axes and the actual external casing. The 2.7 m run per line reached 50.584 dBA and 382 h. The 3.0 m option met the sound budget at 49.327 dBA but reached 381 h. Selected 3.6 m per line at 47.684 dBA and 295 h. Compared to keeping the two short runs at the new duty, the screen trades 1.8 m of additional copper for 2.900 dB and 87 h reductions. The exterior unit moved 920 mm from the initial issue and the air break 20 mm. Independent record `70dde78c35b3d73d252b506da33679aaa8416260e4c6946e50f9dac9248a7b97`, paired `check_routed_change.verify` record `226d4538aa44aaeebc757625cb020f904236618fb8a0835efc9b9b8464b8ca26`.

A draft could not dimension and label the longer gas line. A regression also exposed an ambiguous unled tag between parallel lines of different lengths. After the generic fix, issued both sets again with no hand edits. Visually checked M-501, the new M-101 location and exposure report tables. The remaining plots matched visually reviewed renders at 1,370 pixels across. AutoCAD's PDF PageMode metadata warning recurred. Six reopened DWGs and a 21 then 22 page report per issue. RVT reopened with 66 then 82 physical pairs, 20 then 22 terminal paths and 50 then 60 verified display cells. Six changed circuits, 16 unchanged terminals, no open ends, unintended zero flows, schedule discrepancies or Revit warnings. Twenty-one source holds remain. This six-cell study covers ventilation in A and B and a direct pair in B only. The calculation cannot establish re-entry, annual run hours, actual field levels, site airflow, mounting permission or full design acceptance. Excluded from blind scoring. From `caec6379` plus these changes in isolation, 2,042 tests passed across 106 suites. All three licensed host cases also passed in a separate run. Verified host exit.

## Route direct DX and gravity services with a room selection

Compared [ClashAutoFix intersection checks](https://github.com/MahmoudAllamAEC/ClashAutoFix/blob/dcfe59216a9b8f8725cf40bbc0bc6c10cd211860/Revit/Detection/IntersectionDetector.cs) and [geometry helpers](https://github.com/MahmoudAllamAEC/ClashAutoFix/blob/dcfe59216a9b8f8725cf40bbc0bc6c10cd211860/Revit/Geometry/GeometryHelper.cs) with BSA's own air opening, water port, pipe selection and drain capacity code. No verified upstream grant for these files. No import or execution. Generic intersection filtering alone does not establish the permitted through-wall volume, service side, grade or usable access. Reused the BSA port geometry, Manning calculation and route search. Added [room plant selection](../src/bsa/plant/room_plant.py), [passage checks](../src/bsa/plant/routed_sleeves.py), [independent measurements](../benchmarks/independent-hvac/check_room_plant.py), [tests](../tests/test_room_plant.py) and [workflow](workflow/ROUTED_AIR.md#connect-a-room-unit-to-outdoor-plant-and-a-proposed-air-break). Reused the leader solver for dense plant labels.

On the same [SUM4Re dwelling](https://doi.org/10.5281/zenodo.23808860) by Balado Frías, CC BY 4.0, IFC `818dc205285628cfe71538e8484b80714e78bbb30d66660ee1d51909f5ddfe94`, kept six selected cells and ventilation for A and B. Added assumed outdoor and gravity options for B's local cabinet. Issued via `bsa_author_air_network` from `76276f93165bbfdcb45e8a17f75988d3ff6903e8705cdf5dcfa817a1b6eb520c`, receipt `a8ae5e79ca7bdd32e7f4dbbcb59c20e676ad23eff98931e7c647f770f7a11724`. Changed B from one to four people via `revise_from` and `c3607c654255436f811cd272cc1977afdcfa286e041315270ecec96c7c1a7c69`, receipt `e932d26b0a096a94a6d728b68066c1c9e2d85be013e320f0b5e164cb38b1c3b6`. Reopened both native sets via `bsa_reopen_hvac`. Independent `check_routed_air.verify` records `e0de552841d11049e622126e69bf802ad5b60fdd27d85801d15d54f5f2ce450f` and `d00d82a10726aa1607449815e5dc5c6220a2217f03f6d8e6071bc4373ea95c2f`. Paired `check_routed_change.verify` record `9597b24b8a0fba93bb99a184def2e108461d01ee81741d8dd1a3087ea90a7e73`.

The design rejected a short line pair and an air break conflict. Each copper line runs 2.7 m. The drain falls 22.5 mm over 1.8 m to the proposed air break. Two 118 mm and one 121 mm square reservations cross a 200 mm wall. Reconstructed the 48 mm collar corners including the 0.30 mm vertical projection from the slope after independent review. Replayed both plans and designs exactly. The wider cabinet moved both external endpoints 20 mm. At 1.05 then 1.82 kW thermal, the assumed all-latent condensate estimate rose from 1.543 to 2.674 L/h against a calculated 273.284 L/h half-full capacity. Recirculation rose from 160 to 222.8 m³/h with two pairs replacing one. B's outdoor flow rose from 29.8 to 83.8 m³/h per side. Duct length rose from 13.9493 to 16.9857 m.

RVT reopen gave 66 then 82 physical pairs including six pipe connections per issue, 20 then 22 terminal paths, 50 then 60 matched flow cells and 16 protected terminals. No openings left disconnected, warnings, unintended zeros, schedule discrepancies or manual host edits. Reviewed all twelve reopened AutoCAD plots and pairing tables in the 17 and 18 page reports. Thirteen in-memory faults rejected including mismatched equipment, shifted tap, changed bore designation, reverse slope and stale report. Twenty source holds remain. This limited development study leaves opening evidence, four rooms without outdoor paths, site access, actual equipment ratings, noise, re-entry, installation details, downstream drainage and annual performance unresolved. No blind score. In isolation from `a2297299` plus this change, 2,025 tests passed across 105 suites. The three host-only tests also passed separately. Verified host exit.

## Route independent supply and extract together with local room layouts

Compared [EnergyPlus 25.2 PurchasedAirManager](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/PurchasedAirManager.cc) and [Buildings 12.1 HeaterCooler_u](https://github.com/lbl-srg/modelica-buildings/blob/v12.1.0/Buildings/Fluid/HeatExchangers/HeaterCooler_u.mo) with BSA's room duty, exposed contact survey, common fan solver, intake screen and reserved service geometry. An ideal load or prescribed heat rate cannot locate physical intake and discharge paths in the IFC. Kept the existing EnergyPlus adapter for annual work. Reused the existing [Wenta port](../src/bsa/plant/wenta.json) and [RevitAirflowDesigner route options](../src/bsa/plant/route_options.py) inside the ordinary selection. Added BSA's own [paired layout and checks](../src/bsa/plant/room_outdoor.py), [usage](workflow/ROUTED_AIR.md#route-balanced-ventilation-from-the-room-brief), [tests](../tests/test_room_outdoor.py) and [independent physical comparison](../benchmarks/independent-hvac/check_room_outdoor.py). No new upstream code or dependency.

Reused the [SUM4Re development dwelling](https://doi.org/10.5281/zenodo.23808860) by Balado Frías, CC BY 4.0. IFC `818dc205285628cfe71538e8484b80714e78bbb30d66660ee1d51909f5ddfe94`. Kept the six selected wall cells. Requested independent outdoor treatment for A and B without points, marks, circuits or route sizes. All input ratings and clearances are study assumptions. Via `bsa_author_air_network`, brief `85ff28c23bd813c3f786ddb0750638f27ed536131a047a91eaf1f54d65374821` held B at 91.065% and 92.651% predicted retention before speed reset. Added hypothetical smaller wheels to the candidate list and retained the 94% requirement. This input extension was manual. The search selected the wheel and both paths automatically.

Issued `67f035f38d5222a4c2bf5aa769572c91a97fca93575225efb44a90491fb64c2f` and a linked change `9363e17364a303fcd3b3d8551086567cf063243a1554f00da75804feb78bcd3f` through the same MCP. Reopened each RVT and all five DWGs with `bsa_reopen_hvac`. Reviewed ten plots, outdoor air tables and the changed capacity schedule. Receipts `b15f5fcc187e3652210ece061c8419a49a3070dfb0cea639b52ab89d5d04dca0` and `d9734fc6353109a480d4bf28c1848d1ea06ae40a9a0e7105a3140e4850decd28`. Independent sorted JSON `34e411405da708ec168a910a76f62ffce65aeb42809a9fe9aa9324888e9631b9` and `02552957f96a2a4f535108e1405ceb723626542472c35f70756f4fb00be1575e`. [Linked change](../benchmarks/independent-hvac/check_routed_change.py) `b58120970e6f7cfe2c6d92ed38fdba976be2dca92de23cc3ea8e2e8536b22416`.

A kept 65.7 m³/h in each direction. B went from one to four assumed people. The search skipped ten local layouts that left no compatible pair. Its dedicated supply and extract each went from 29.8 to 83.8 m³/h and the hood gap fell from 2.595 to 1.852 m against a 1.75 m study minimum. Required neutral cooling including reserve rose from 208.8 to 587.1 W. Recirculation rose from 160.0 to 222.8 m³/h, local straight length from 0.400 to 3.436 m. Six circuits changed. Sixteen other terminals retained their duties and physical neighbours. Verified 120 then 152 ports, 60 then 76 pairs, 20 then 22 terminal routes and 50 then 60 displayed flows. Both had four penetrations and ten access bays. No open ports, expected flows at zero, schedule faults, warnings or manual model edits. The first independent check exposed the distinction between the native family body and the coordination envelope. Checked eight casing corners 12 mm inside the envelope and the actual collar endpoints on the full faces. Fifteen in-memory faults rejected, including false field status, moved connector, stale report and short capacity.

The 16 and 17 page performance reports cover the selected circuits. Nineteen source holds remain. The other four cells have no independent outdoor paths and this study does not verify external recirculation, acoustic levels, annual performance or field delivery. No blind score. In an isolated checkout based on `f9ee38d6` plus these changes, 2,003 tests passed across 104 suites. All three host-only tests passed separately with licensed Revit and the pinned runner. Verified host exit.

## Coordinate normal air duct crossings on rotated IFC facades

Reviewed the [IfcOpenShell opening feature](https://docs.ifcopenshell.org/autoapi/ifcopenshell/api/feature/add_feature/index.html), [feature source](https://github.com/IfcOpenShell/IfcOpenShell/blob/v0.8.0/src/ifcopenshell-python/ifcopenshell/api/feature/add_feature.py) and [Shapely affine operations](https://github.com/shapely/shapely/blob/2.1.2/shapely/affinity.py) against the existing BSA wall survey, service cutter, native probes and detail sheet builder. Keep installed geometry engines behind their APIs. IFC feature authoring would change the source architecture. BSA proposes service cuts in its own coordination model. New local [normal crossing check](../src/bsa/plant/routed_context.py), [plan footprint](../src/bsa/plant/bank_space.py), [detail generator](../src/bsa/plant/routed_penetrations.py), [independent checker](../benchmarks/independent-hvac/check_air_openings.py), [tests](../tests/test_air_openings.py) and [replay instructions](workflow/ROUTED_AIR.md#coordinate-a-duct-normal-to-a-rotated-wall). No new third-party code or dependency.

Reused the [SUM4Re dwelling](https://doi.org/10.5281/zenodo.23808860) by Balado Frías under CC BY 4.0. Original IFC `818dc205285628cfe71538e8484b80714e78bbb30d66660ee1d51909f5ddfe94`. Explicit circuit input `193fe0aa5bdfe8a623718f9c424bf7d22b15ed10e701b91d2d123a45366ddd18` reused the six development recirculation circuits and added separate intake and exhaust paths for A and B. Specified positions for this check. No custom host authors. Outdoor supply and extract of 65.7 and 29.8 m³/h per side use rounded development duties. Four other cells have no dedicated ventilation. Equipment curves are assumptions. No automatic facade choice, thermal treatment, separation, field flow, structural or fire approval claimed here.

Issued via `bsa_author_air_network` and separately read the RVT and five DWGs via `bsa_reopen_hvac`. Reviewed all five AutoCAD plots and page 11 of the twelve-page report. The independent check reconstructed four normal D125 crossings through 200 mm walls from IFC and reopened axes. Checked rectangular clear voids, returns, H-PASS outlines, M-401 native 195 × 195 and 200 mm dimensions, four centres and report rows. Verified 120 ports, 60 reciprocal connections, 20 terminal paths, 50 displayed duties, 15.6093 m of duct, 920.4 m³/h supply, 824.9 return and 95.5 exhaust. Receipt `0d7cf60d106cf0b5f2e6e917dc93ed5ffc98835103316c09c11768aac60d40fc`. Independent sorted JSON `715b2348e26d07ba3641736a1e84c7cb5032dc51bcde857785cd3ddcc47b1212`. A 0.5 degree skew at DOAAI failed preflight. Twelve in-memory faults failed independent review including a 1 mm obstruction, missing entire register, changed bore, approval claim and stale report. After enforcing at least 10 mm geometric returns at the sill and head, rebuilt and matched the full plan. Development only. In a clean copy based on `26e9ea64` with just these changes, 1,982 tests passed in 103 suites. All three skipped host tests then passed with licensed Revit and the pinned runner in an isolated copy. Verified host exit.

## Reject room fans with inadequate predicted delivery before a speed reset

Rechecked [Wenta Fan.cs](https://github.com/ModelTok/wenta/blob/3e2e2577d6b042c53883f2fe3b8214dddae78ac9/csharp/Wenta.Core/Fan.cs) and [Buildings pressure.mo](https://github.com/lbl-srg/modelica-buildings/blob/v12.1.0/Buildings/Fluid/Movers/BaseClasses/Characteristics/pressure.mo) against the common fan and branch solver. Retained [BSA's Wenta port](../src/bsa/plant/wenta.py), its [MIT notice](../src/bsa/plant/wenta.LICENSE) and [original hashes and changes](../src/bsa/plant/wenta.json). Wenta interpolates static pressure. The local selection needs total pressure at the declared boundary. BSA keeps bounded speed scaling, solves the two circuits together and uses the same added resistance once. The [mover reference](https://build.openmodelica.org/Documentation/Buildings.Fluid.Movers.UsersGuide.html) provides background on speed control. No extra engine or upstream source file required.

[Room sizing](../src/bsa/plant/room_layout.py) now tries cabinet-specific options. [Fan selection](../src/bsa/plant/routed_fans.py) replays candidate bores in isolation, rejecting unverified or underperforming [branch solutions](../src/bsa/plant/routed_response.py) when a minimum is specified. [Read-only review](../benchmarks/independent-hvac/check_routed_fans.py) uses the native lengths, diameters, path duties, selected curve, equipment comment, schedule and performance report. A room change can also select another drive. Protected rooms retain their curves, predicted response, settings, geometry, connections and displayed quantities. See [controls and limitations](workflow/ROUTED_AIR.md#select-a-fan-with-the-room-layout) and [regressions](../tests/test_room_fans.py).

On the same six SUM4Re cells described below, used two hypothetical fan curves per cabinet, 5 Pa added loss and a 94% minimum before reset. No equipment data or field values inferred. The six lower-power options failed at the issued layouts. Raising the threshold from 90% in a design-only comparison to 94% changed total controlled loaded input from 13.917 to 16.821 W and straight length from 10.869 to 11.549 m. The smallest predicted fraction went from 91.237% to 94.003%. This narrow margin warrants checking the product, resistance and controls. Do not equate the additional resistance with a general efficiency gain.

Ran `bsa_author_air_network` and `bsa_reopen_hvac` on layout `a9903fb86fa053b1bfd60dbd7d6ec11aea6aa1137c36f3a9e548878878487bfc`, then the four-person B change `f07b7589e5675169bdd3200b97f842a88762879af01babfb486b1bbdfcbeeab3`. First and revised receipt digests `67f63484da780ddf873b4c4758e4a338dd91b3e1e7179d05bb281fc82d1f15cb` and `56182233caf9574b9f815399c8622ac7505c99faa2d71c353692e39e96b60eb4`. Independent sorted JSON `817de8d2dc3135f0517fe8e3d932ea7f9385659f270ff334e9433c3c1e9b720a` and `02876c66485e06e4cf10723e12e58ad429ece891df645b69dbf0f935c77f2160`.

The selected B fan changed with its cabinet. Combined loaded head rose from 31.24 to 39.49 Pa at reset and input rose from 2.89 to 5.09 W. Its limiting pre-reset fraction went from 96.584% to 96.231%. Reopened the two RVTs and all eight AutoCAD DWGs, inspected the actual plotted plans and schedules including M-701 and checked report tables over 11 and 13 pages. The first issue had 88 ports, 44 pairs, 16 paths and 38 displayed quantities. The change had 120 ports, 60 pairs, 18 paths and 48 displayed quantities. Fourteen other terminals remained intact. No open ports, unexpected zero flows, Revit warnings, manual corrections or schedule faults. The reviewer rejected eight in-memory faults affecting the target, retained fractions, pressure, flow, field claims, power, speed and printed margin. AutoCAD emitted PDF metadata warnings.

The same example with 100% retention left an unissued hold before host startup. Initially the short duct error obscured 53 filter rejections across 723 trials. Added grouped diagnostics, repeated the blocked MCP request and replayed both successful designs and full plans unchanged. The isolated selection passed 1,953 tests across 102 suites. The three separate Revit tests passed. The job Revit processes exited. Only the job’s own temporary links were detached. Concurrent storage edits were excluded. The trial excludes ventilation delivery, annual performance and blind scoring.

## Size room recirculation against disputed wall exposure

Read the [buildingSMART wall property definition](https://ifc43-docs.standards.buildingsmart.org/IFC/RELEASE/IFC4x3/HTML/lexical/Pset_WallCommon.htm) alongside the existing section solver. A wall property and the free region behind a wall answer different questions. Retain both and test the room with and without disputed internal contacts exposed. The [EnergyPlus surface balance reference](https://bigladdersoftware.com/epx/docs/25-2/engineering-reference/outside-surface-heat-balance.html) illustrates effects outside this steady sizing model. These documents supplied context only. No clauses, datasets, engine or product tables were imported.

[Section evidence](../src/bsa/split_system/ifc_exposure.py) uses BSA's prismatic wall checks, opposite-side test and linked void solids. [Room duties](../src/bsa/plant/room_thermal.py) reuse the existing roomair design model and the maintained [OpenStudio Standards source adaptation](../src/bsa/roomair/ventilation-source.json). Rechecked the Ruby original at `a3cf6031cb0e7d88ec1f230d8dd6c74a16c51d6a`, SHA-256 `e61c6e42a9418db9f3482f19c5075781b544aafa85257f439c83f37b65807ecc`. Attribution, [terms](../src/bsa/roomair/ventilation.LICENSE) and modifications remain in place. Local equipment must meet simultaneous sensible, latent, total cooling and heating requirements with reserve. [Leaders](../src/bsa/plant/bank_annotation.py) refine the existing [MIT textalloc samples](../src/bsa/_cad/textalloc/upstream.json) at congested terminals while retaining collision checks and paper text size. No additional installation. See [brief and limits](workflow/ROUTED_AIR.md#size-from-ifc-perimeter-evidence), [tests](../tests/test_room_thermal.py) and [independent remeasurement](../benchmarks/independent-hvac/check_room_thermal.py).

Reused the previously seen [SUM4Re development building](https://doi.org/10.5281/zenodo.23808860) by Balado Frías under CC BY 4.0. Original IFC `818dc205285628cfe71538e8484b80714e78bbb30d66660ee1d51909f5ddfe94`. No drawing or model redistributed. Six coordination cells have assumed uses, gains, weather, glazing fractions and cabinet limits. Eight disputed room contacts and twelve unassigned fills on the floor remain flagged. Room A had 14.881 and 23.008 m of perimeter in the two cases, yielding 1,311.6 and 1,407.1 W sensible. The first plot preflight could not place a middle return label. Refinement kept all air duties, selected geometry and tags.

Ran `bsa_author_air_network` against the IFC with layout `8b760f2acff98f52e1a30aaf1983d57ed074e8d23dc6e93137f346cb43be04eb`, then `bsa_reopen_hvac` and the independent routed check. Linked a four-person B revision `7b775d7cc80149d3612c34e0e789d75c06924139aec4dc9a9a4533a98f9febdb` to the first receipt, issued through the same MCP and independently reopened again. Native RVT and three AutoCAD DWGs each time. Inspected both sets of actual plots. Receipts `b387892198e25ec729121b99c73bce6a3466708a51b00fc328869a83e8c1be50` and `7bb2070c964ee2a3ebf4b14b0747d5fddc7aa8e532a737730fb16878ab775cfc`. Independent sorted JSON `a18f597949a73cdc21a86353899d782b7b60d900f1950f24f22ffe5b4a26bb4c` and `edeedbe47aeca31dd473dffbfce039ab9a89dce1695b6b4432ecbd9f07852e85`. Extended the comparison to cover nested thermal evidence and replayed the two unchanged issues.

B went from one assumed person to four, 536.5 to 746.5 W sensible, 705.9 to 1,085.4 W total cooling including reserve and 8.26 to 23.26 L/s separate outdoor air demand. The selected sensible limit rose from 750 to 1,300 W. One pair at 160.0 m³/h on 160 mm branches became two at 111.4 each on 125 mm branches. Straight length rose from 0.400 to 2.382 m and the governing individual tree went from 13.12 to 17.25 Pa. Fourteen unaffected terminals and the other five rooms retained their duties and connections. Supply and return each rose from 824.9 to 887.7 m³/h. Verified 88 and 120 ports, 44 and 60 reciprocal pairs, 16 and 18 paths, and 38 and 48 displayed flows. Zero open ends, unintended zero flows, Revit warnings, schedule faults or manual edits. The seven and eight page reports retain a separate outdoor treatment duty. Ventilation, fan operating points, annual performance and actual field delivery remain outside this recirculation check. No blind score.

Rejected twelve in-memory changes to wall identity evidence, contacts, openings, glass, gains, use, outdoor flow, unsupported verification, omitted fills and capacity limits. The original independent result remained unchanged. AutoCAD repeated PDF metadata warnings. Only job-owned temporary links were detached. Released Autodesk locks remain eligible for retry. The isolated selection passed 1,935 tests across 101 suites. Three additional licensed Revit tests passed, including the 16 and 224 port checks. The job Revit processes exited. Concurrent local storage work was excluded.

## Keep unverified slab edges out of an air layout

Compared the installed [IfcOpenShell shape utilities](https://docs.ifcopenshell.org/autoapi/ifcopenshell/util/shape/index.html) 0.8.5, shape.py SHA-256 `85c1cd9328225ea39bed38af7ed609bae1bde12e600403fbc545250585875204`, and [Shapely coverage diagnostics](https://shapely.readthedocs.io/en/stable/reference/shapely.coverage_invalid_edges.html) 2.2.0, _coverage.py SHA-256 `ea48465095eb0d8085de3c2f6a0d1209e001ebafb3c0a058a785966135b5f1e0`. Projected footprint area and invalid coverage edges do not identify a load-bearing contact or establish overhead clearance. Keep the pinned geometry engines. Reuse BSA's [horizontal face survey](../src/bsa/split_system/ifc_vertical.py), [section checks](../src/bsa/split_system/ifc_cells.py), native volumes and marked air services. No new third-party source, model or package.

[Strip recognition](../src/bsa/split_system/ifc_soffit.py) preserves the missing area and its review status. [The author](../src/bsa/plant/soffit_edge.py) reserves the gap plus project clearance and checks the physical volume, access and service extents. The [separate verifier](../benchmarks/independent-hvac/check_soffit_edge.py) intersects reopened room outlines with the original IFC triangles and compares both native faces, DWG boundaries, actual closest approach and report rows. See [limits](workflow/ROUTED_AIR.md#keep-an-unverified-soffit-edge-clear) and [fault cases](../tests/test_soffit_edge.py).

On the same Longyearbyen development IFC, two partial soffits at F28-P004 and P006 had a 1 mm edge gap over 2,105.629 and 1,173.371 mm. The model precision is 0.01 mm. Kept both clear with an additional 20 mm. Ran `bsa_author_air_network` and `bsa_reopen_hvac` with six selected cells covering 53.833 m², the same hypothetical local load conditions and no assigned terminal positions. Checked the three AutoCAD plots and the gap schedule in the five-page report. S06A was 575.6 and 265.5 mm from the two uncovered strips. Both remain open review items. This scope excludes unbounded areas, other floors, structural closure, validated uses, ventilation and annual performance.

Receipt `ef64332ecf47440b9f20f84fe9c9fd7a77d23de238a4ad80b4614cbdb836022b` on brief `14650ddb255410758dfe527d4c48c56377934c8120e18ca9d21be93cb4918f22`. Independent sorted JSON `8065cd3c259fa659f0e9120aca2a2f300343309043bbbdee787fd308c432d776`. The two air totals were each 610.7 m³/h. Verified 80 ports, 40 reciprocal pairs, 14 paths and 34 displayed quantities with zero warnings, open ends, unintended zero duties, schedule errors or manual corrections. The separate verifier rejected eight in-memory faults involving a missing solid, displaced top vertex, access and equipment incursions, understated clearance, false closure, altered report and incorrect nearest distance. AutoCAD metadata warnings persisted. The survey explanation and single-face restriction were tightened after issue. Repeated the survey and retained the two gap measurements. Local storage edits remained outside the change.

The isolated selection passed 1,909 tests across 100 suites. All three separate Revit tests passed. The two network cases covered 16 and 224 ports and three and 24 routes with zero warnings and zero exit codes. The job sessions exited. Released temporary files with Autodesk locks remained eligible for automatic retry.

## Re-select a room assembly from an amended load

Checked [IfcDiff](https://github.com/IfcOpenShell/IfcOpenShell/blob/v0.8.0/src/ifcdiff/ifcdiff.py) at source SHA-256 `4d088cb534a3a7c3471f8cce9d4b49f30d2587aa4b14cf21854857ee33cbb7a4`. It tracks changes by IFC GlobalId. Here the original architecture stays fixed and Revit regenerates native IDs. Reuse the existing [room path port](../src/bsa/plant/route_options.json), pressure search, authenticated [revision](../src/bsa/plant/routed_revision.py), issued marks and physical neighbours. [Room reselection](../src/bsa/plant/room_reselection.py) rebuilds only released assemblies from the original room survey, protects other edits, compares native quantities and records the shortfalls of the prior selection. No new external source, data or dependency. See the [order and replay](workflow/ROUTED_AIR.md#re-select-the-room-system-after-a-load-change) and [regressions](../tests/test_room_reselection.py).

Reused the four-space SUM4Re issue below, for development only. Submitted a single 210 W gain increase in B via `bsa_author_air_network`. The order supplied neither a replacement product nor a branch arrangement. Of 152 layout trials, 96 failed overlap or length, 12 failed at an obstacle and 44 passed the local screens. Including reserve, the prior cabinet was short by 149.2 W. The unit and existing pair fell short of the new airflow by 16.0 and 6.0 m³/h. B changed from 500 to 750 W assumed capacity, 113.4 to 176.2 m³/h and one to two pairs. Straight lengths rose from 0.400 to 2.382 m, fittings from zero to six and worst calculated pressure from 13.55 to 15.30 Pa. Reviewed the plotted plan, both duct sheets and the comparison in the five-page report. The separate `bsa_reopen_hvac` capture counted 96 ports, 48 pairs, 12 paths and 36 airflow cells with zero open ends, assigned zero flows, cell faults or warnings. Eight terminals outside B remained unchanged.

An infeasible order required 1,428.03 W with reserve against the largest 1,300 W option. The MCP call returned a hold before starting Revit and left the earlier issue intact. A fresh order withdrew the increase. The two reissued DWG plots and report showed the original duties and shorter network. Native readback recovered all 36 initial component marks, locations, sizes and flows, 64 ports, 32 pairs, ten paths and 26 display cells. No warnings or flow errors. These tests check edit propagation on a hypothetical local system. They give no manufacturer, site, whole-building, annual or blind acceptance.

The [independent comparison](../benchmarks/independent-hvac/check_room_reselection.py) also rejected nine in-memory mutations of source scope, protected branches, marked equipment, positions, dimensions, duties, pressure, capacity evidence and report fields. Increased and withdrawn order receipt hashes were `c8b9e3a83a4193c07edc9f061df68d8057cd4690285d21915dc5b2d00d825e5e` and `c232e472b8ff61f090530003c491384dc8698f5c28ba7b5d4c78ebe43daf4d10`. Ordered JSON comparison hashes were `f6a7b113f5f0fa5948b11cd7d6e950afba04d5874b12664a110d104a2c670cb3` and `71cccf92616db50b1d6f322339c4496373d03b5b808900b00ff87d51e347793f`. AutoCAD PageMode warnings persisted. The capacity diagnostic was refined between the first and second orders. Local storage edits remained outside this change. The isolated test selection passed 1,883 tests in 99 suites. Three separate Revit tests passed. Their two network readbacks covered 16 and 224 ports and three and 24 paths, with zero warnings and zero exit codes. All job sessions closed. Released temporary locks were left for automatic retry.

## Develop editable air trees from room loads

Reviewed the [RevitAirflowDesigner source](https://github.com/RevitAirflowDesigner/RevitAirflowDesigner/blob/b0505195723ea8583849375b0f8cfe829a2d6c05/python/RevitAirflowDesigner.py#L81-L238) at b0505195723ea8583849375b0f8cfe829a2d6c05. Copyright (c) 2017 RevitAirflowDesigner. The [BSA source port](../src/bsa/plant/route_options.py) includes the per-target path product, graph construction and shared branch demand calculation. See [MIT terms](../src/bsa/plant/route_options.LICENSE) and [revision, original hashes and changes](../src/bsa/plant/route_options.json). Stream the product, bound its size, reject reconvergence within each tree and collapse duplicate choices. Omit the UI, graph library internals, files, drawings, sample data and constant friction sizing. BSA independently recomputes both directions using the existing Wenta implementation. Also checked [revit-airflow-calculator](https://github.com/farbodp/revit-airflow-calculator/tree/49c7ca35cddb806f2a816d891150a895430f6053) and [HVAC-AI-Autoconnec](https://github.com/SurajCCtech/HVAC-AI-Autoconnec/tree/7ece1f83fb8e3de0dde3bfb565f825edca978a3f). No reusable licence identified on these revisions. No source taken from either.

The existing [layout study](../src/bsa/_air/air_layout_study.py) evaluates specified positions. [Room trees](../src/bsa/plant/room_trees.py) now generates positions, joints and paths in local axes. [Room layout](../src/bsa/plant/room_layout.py) compares cabinet options, checks maximum distance over clipped Voronoi cells, issues the normal editable source and audits the whole layout after a change. No additional runtime. See [workflow and commands](workflow/ROUTED_AIR.md#start-with-room-loads) and [tests](../tests/test_room_layout.py). The [independent reader](../benchmarks/independent-hvac/check_room_layout.py) uses pairwise half-plane intersections, reopened room loops, port quantities, cabinet clearances, access solids, DWG geometry and printed values.

Reused the Longyearbyen IFC below under CC BY 4.0 for development. Selected F28-P001, P002, P003 and P005 from the survey, with hypothetical uses, loads of 32 W/m² plus 32 W per room, a 10 K difference, 55 m³/h recirculation minimum, 10% spare sensible capacity, three assumed cabinets, 230 mm end access and a 200 mm minimum straight. No coordinates, branches, quantities per terminal or chosen units in the input. Plan distance limit 3.6 m. No credit for throw, fresh air, noise, product performance, annual energy, measured flow, omitted spaces or blind work.

Ran `bsa_author_air_network` and `bsa_reopen_hvac` for initial and linked issues with the same original IFC. The design selected two pairs in the largest space and one pair in each other space. A previous trial split the duct register across two sheets. The revised layout fits 16 duct rows and eight paths on M-601. Inspected M-101, M-601 and the four and five-page reports. Each issue had 64 ports, 32 reciprocal pairs, ten traced paths and 26 displayed air values. Zero Revit warnings, open ends, unintended zero flows, schedule faults or manual model repairs. S02A moved out 180 mm and changed from 113.4 to 148 m³/h. R02A matched automatically, both changed from 125 to 160 mm and the supply path fell from 13.55 to 13.04 Pa using fixed terminal losses. The other three room checks were unchanged.

Brief SHA-256 `d5edb8e2c353d56cff40838376716030c82b3abc3fe36b94e5a9c4dbcccf339f`, initial receipt `7057af955a097908bdeb9e5469fadc4dddb919ac8c02506a8b712e5a98546bf5`, order `f817d3d468348fac18f4e08c6e3ece5da5ce1b7da266495544d3dda7520e61eb`, changed receipt `f3db341e738b2b2b2a6536bbaeee5c16cb2138cd3cacfad5db15c419b5637a0a`. Paired read-only replay `384e3b70256d9d6201e1698362cef5ac84835c6d7ad4da2978302175120547e3`.

The second space alone originally failed the minimum printed dimension length. Reissued via the same MCP entry after adding an alternative dimension between the two neck connections. Reopened and reviewed both native sheets. The reader recovered a 920 mm span and two 200 mm duct lengths. Receipt `3deb56bd3adff46915506de03747dcf4f61ad054cfd7232a73975570d757633b`. In memory, the independent reader rejected a 1 mm translation of both extension points, a wrong span, shortened duct, changed report flow, missing access solid and displaced upper vertex. Replayed the four-room pair with the stricter dimension reader and reproduced the original comparison. AutoCAD PageMode metadata warnings persisted. Local storage edits were present during MCP runs.

An isolated checkout passed 1,864 tests across 98 suites. All three separately run licensed Revit tests passed. The two network cases verified 16 and 224 ports, three and 24 paths, no warnings and zero host exit codes. Job sessions exited. Temporary Autodesk locks remained eligible for automatic retry.

## Coordinate paired unfilled openings in a section survey

Checked buildingSMART's [opening](https://ifc43-docs.standards.buildingsmart.org/IFC/RELEASE/IFC4x3/HTML/lexical/IfcOpeningElement.htm), [host](https://ifc43-docs.standards.buildingsmart.org/IFC/RELEASE/IFC4x3/HTML/lexical/IfcRelVoidsElement.htm) and [fill](https://ifc43-docs.standards.buildingsmart.org/IFC/RELEASE/IFC4x3/HTML/lexical/IfcRelFillsElement.htm) references and the installed [IfcOpenShell feature API](https://docs.ifcopenshell.org/autoapi/ifcopenshell/api/feature/index.html). In 0.8.5 the SHA-256 of add_feature.py was `a740fc7497c77ec2d5426bb91691b89ffb424dc5426b947bcce3939abd65279f` and add_filling.py was `8d22de6a7ad93f2ec3ea86aad675a988a98090ad4587e3d2786effc61071c838`. Both create relationships. This task needs a read-only comparison. The [MOOSAS topology port](../src/bsa/_bim/moosas/transform/stages/topology.py) at dbf4eb6ed955a1ba9d5052ed0e1d4a9f3411a66c handles adjacency and vertical voids. Neither establishes the usable cross-section of two independent wall cuts. Retain the existing geometry engine and Autodesk adapters. No new upstream code, document excerpts, examples or dependencies.

[ifc_passages](../src/bsa/split_system/ifc_passages.py) reuses the wall sections and unfilled body evidence. [routed_openings](../src/bsa/plant/routed_openings.py) checks separate room balances, keeps services out of the cavity and compares reopened probes. The [native reader](../src/bsa/_bim/_read_services.py) captures individual extrusions in shared coordinates without proposed test points. The [independent check](../benchmarks/independent-hvac/check_wall_leaves.py) rebuilds the IFC rectangles from fresh vertices, compares wall faces, volumes, jambs, heads, room frontage, terminal flows, CAD crosses and printed dimensions. It reads neither the author's probe results nor designer code. For compact callouts [bank_annotation](../src/bsa/plant/bank_annotation.py) reuses the existing MIT [textalloc candidate port and hashes](../src/bsa/_cad/textalloc/upstream.json) at 5ab4319e9798e76e07d05eb105b555855061e05f. BSA supplies collision checks for the leader, wings, text, equipment and dimensions. See [routing limits](workflow/ROUTED_AIR.md#coordinate-both-leaves-of-a-wall).

Reused the Longyearbyen dwelling in [Balado Frías et al., SUM4Re](https://doi.org/10.5281/zenodo.23808860) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Local unmodified IFC SHA-256 `818dc205285628cfe71538e8484b80714e78bbb30d66660ee1d51909f5ddfe94`. Development only. This is an old comparison input, renamed locally. The project was given a hypothetical two-cell coordination order with explicit equipment, positions, available pressure and duties. It has no verified occupancy, load, outdoor air, installed product, annual performance or construction approval.

Ran `bsa_survey_ifc_air`, `bsa_author_air_network` for initial and linked issues and `bsa_reopen_hvac` on both. The survey retained one conflict on a different level and found two cells that require joint selection. Two 1,500 mm wide cuts had separate 2,073 and 2,074 mm heads in 110 mm leaves with a 56 mm cavity. The checks covered 78 wall solids, 16 ports, eight physical pairs, four complete paths and eight displayed flows per issue. No Revit warnings, open ends, unintended zero flows or schedule errors. Reviewed both section plates, plotted M-101 and M-601 and the two and three-page reports. Repeated PDF PageMode metadata warnings from AutoCAD persisted.

The first trial printed the short 385 mm runs on the duct register. Reissued both models and drawings with these lengths on the floor table too. The single 120 mm movement and 160 to 290 m³/h supply change resized both affected branches from 160 to 200 mm, rebalanced the return and changed the supply length from 1,145 to 1,025 mm. The other cell remained at 70 m³/h each way with both 385 mm runs. Recalculated supply path loss rose from 9.58 to 9.87 Pa at the assumed fixed terminal loss. A product curve is still required. Independent in-memory mutations rejected a 4 mm slice of infill, a 1 mm cross displacement and the old supply length restored to the new table.

Final initial and revised routed receipt hashes were `1b074d583b37775af776691685df23ace53741f7c522e0b078b857757db05105` and `9acc24c8cb4f779711a9494cfdd213aecfd35681763ea7c65642596601884443`. [Paired replay](../benchmarks/independent-hvac/check_routed_change.py) SHA-256 `147a46bdffcc194b7455e057d7a51f3a5ba86805a9efbad4196e6a14a895c258`. The joint-selection guidance in the survey was refined after the first plan. The model source and selected design were unchanged. Local storage changes were present during MCP runs.

The isolated selection passed 1,844 tests across 97 suites including the [paired opening and drafting regressions](../tests/test_ifc_passages.py). All three separately run Revit cases passed on the same selected files. The two hosted network tests counted 16 and 224 ports, three and 24 paths, zero warnings and exit code zero. Project Revit sessions exited. The host retained a released temporary lock pending automatic retry.

## Recheck outside air against station wind after native authoring

Consulted the [EnergyPlus 25.2 wind pressure equations](https://bigladdersoftware.com/epx/docs/25-2/engineering-reference/airflownetwork-model.html#wind-pressure-calculations) and its [AirflowNetwork solver](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/AirflowNetwork/src/Solver.cpp). Keep EnergyPlus as the existing pinned engine. The BSA test applies unit adverse differential pressure coefficient to the station velocity pressure at each fan independently. A site calculation would need local speeds, pressure coefficients and a coupled pressure solution. The [ERQ A7W1B installation guide, section 3](https://www.daikin.eu/content/dam/document-library/installation-manuals/ERQ-A7W1B_4PWEN51323-1B_Installation%20manuals_English.pdf#page=6) identifies a prevailing wind concern. Do not transfer the RXM installer threshold to this product. These are technical references. No reference text, weather data, manufacturer material or new upstream code was packaged.

[bank_weather.py](../src/bsa/plant/bank_weather.py) reuses the [station reader](../src/bsa/split_system/wind.py), the audited coil and fan histories and the [Wenta pressure port](../src/bsa/plant/wenta.json). [bank_intake.py](../src/bsa/plant/bank_intake.py) supplies a bounded source change to the existing service solver and annual feedback loop. Both modules are original BSA code. For assumptions and the ordinary entry points see [shared air](workflow/SHARED_AIR.md#station-wind-and-make-up-air). The [independent check](../benchmarks/independent-hvac/check_bank_weather.py) reads fresh Revit and DWG evidence, calculates angular sectors independently of the projection test and checks the parent, per-source counts, moved parts, duty labels and report. It imports no designer modules.

The first KIT development replay stopped after native reopening. EMS cancellation left up to 2.052 × 10⁻¹² W across the discrepant on/off samples. With a numerical zero of 10⁻⁶ W for the cooling mask only, the four 8,760-hour masks agreed exactly. The energy integral uses the unfiltered loads. The held work and the original sealed pressure exercise stayed separate. [Regression cases](../tests/test_bank_weather.py) cover reversal, north wrap, incomplete hours, altered readback, rollback on a service change, swapped speed labels, a stale plan and an incorrect bore.

The earlier drawing trial passed the numeric readback but visual inspection found the new duct-speed note just inside the title block on both schematic plates. A failing regression reproduced its 45 mm baseline below the 49 mm separator. Re-authored the full floor from source with the note at 59 mm. [The title band regression](../tests/test_bank_measurements.py) and the independent checker now cover that fault. In a separate negative test a 90 mm stale wall opening coordinate on M-301 was also rejected.

Used `bsa_deliver_hvac` and `bsa_review_plant` on the known KIT educational floor with its 17 offices and separate services. Local storage edits were present. The first transfer SHA-256 was `57ca0cc0fbdb918cb9078c7585d0784af4c6b11783fdf4fe1330b54622a39ca6`. [check_prestart.py](../benchmarks/independent-hvac/check_prestart.py) produced audit `44a55cb95beb0c4136696e8c83278dc827830b533b45690074719e8cbe7dc607`. The package replay included 11 annual calculations, 216 components, 42 terminal routes, 38 wall openings, 136 displayed air quantities, 35 report pages and nine DWGs. Independent native capture counted 424 ports, no open ends, no zero-duty terminal readings, no Revit warnings and 2,951 editable CAD entities. Checked the plotted M-201, M-202, M-301 and both new report pages. Remaining plots matched the reviewed earlier rasters at 2,360 pixels across. AutoCAD PDF files still triggered a repeated PageMode metadata warning. The historical pressure package replayed unchanged. The isolated source selection passed 1,826 tests across 96 suites with three separate host cases reserved.

The calculation checked 12 weather connections, 60 pairs, 4,745 scheduled hours, 477 calm hours and no missing wind samples. Of ten equivalent positions, nine worsened at least one direction or source. The 90 mm translation moved the hood, fan, terminal, both ducts and the wall opening together. EA01E to OAPS002 fell from 585 to 395 aligned hours at nominal bearings. The independent audit verified the complete native branch in plan, coordinates on the opening register, eight main duct duties with their own labels and the pressure and exposure report rows. The maximum calculated receiver increased by 0.00044 dB across 206 windows. The minimum remaining fan pressure did not cover all adverse test hours. This study gives no measured air, site recirculation or release credit.

Reissued through `bsa_deliver_hvac` with the original transfer digest and the desk change. The second transfer was `925487e51163e6a2def09e8f55ec2d941ae747a9c4f5571cf130904320b4b993`. The replay via `bsa_review_plant` covered 14 simulations, 216 components, 42 terminal paths, 38 openings, 1,625 drawing texts and a 40-page report. Fresh native reads again returned 424 ports, 136 displayed air quantities, four drains, no Revit warnings, open ports, unintended zero terminal flows or schedule faults. Nine reopened drawings held 2,952 editable entities. Visually checked M-101, M-201, M-501, M-502 and M-601 and the two station wind report pages. Four unchanged plots matched the initial issue at 2,360 pixels across. The AutoCAD PDF PageMode metadata warning recurred.

The independent audit was `58e2bad8cbcff5b75680abd79b52e1b488389cbbfc88e7ffed5c0381d6467f91`. [Paired review](../benchmarks/independent-hvac/check_service_revision.py) returned `db90c84ee5c48853ac62161b677b21777ad5c273532252314c3f263da5f00ef2`. The other 16 offices passed its protected checks. The 90 mm intake choice remained eligible. Increasing occupancy in room 207 from four to six changed the two pairs from OMNI8 to OMNI10, 203.2 to 254 mm and 414 to 432 m³/h per outlet. See [the desk change](workflow/SHARED_AIR.md#station-wind-and-make-up-air) for the energy and comfort trade-offs. This repeated educational example has no blind comparison credit.

All three dedicated host cases passed on a separate checkout of `44b26e0638aed70d81b9fa50d843f73640762820` with the licensed Revit host and pinned runner. They exercised restoration in another process, adjoining rooms with shared separators and the sealed draft with a private host cache. The two native network checks reported 16 and 224 ports, three and 24 routes, zero warnings and exit code zero.

## Recover available pressure margin on a fixed shared-air network

Rechecked [Wenta fan calculations](https://github.com/ModelTok/wenta/blob/3e2e2577d6b042c53883f2fe3b8214dddae78ac9/csharp/Wenta.Core/Fan.cs) and [balancing](https://github.com/ModelTok/wenta/blob/3e2e2577d6b042c53883f2fe3b8214dddae78ac9/csharp/Wenta.Core/Balancing.cs) against the installed [MIT port and source hashes](../src/bsa/plant/wenta.json). Kept the port for constant-volume pressure and input power. No new third-party code or runtime. The discrete common-path assignment belongs to BSA. [bank_graph.py](../src/bsa/plant/bank_graph.py) now supplies one set of admissible bores for the hard fan budget and the secondary search. [bank_relief.py](../src/bsa/plant/bank_relief.py) runs the existing [pressure and area calculation](../src/bsa/plant/pressure.py) across all terminal paths to bound the optional margin per fan before minimising added surface. The load and project reserve remain fixed. Historical comparisons without search limits use the original policy.

[check_shared_margin.py](../benchmarks/independent-hvac/check_shared_margin.py) separately walks the endpoint graph and iterates Colebrook losses on allowed sizes, checks the change list, opening sizes, fixed loads, air quantities, motor input, annual ledger, disclosed gaps and the transition into preconditioning. Ran [test_bank_relief.py](../tests/test_bank_relief.py) including deliberate changes to the attainable target, missing historical evidence, control scope and an unrelated duct. The acceptance path preserves the parent on service, space, electricity, peak, comfort or revision holds. The [shared floor exercise](workflow/SHARED_AIR.md#compare-pressure-margin-and-material) reused the known KIT educational example and a common comparison climate. It stays outside the blind sample.

The unmodified optional target of 20 Pa was impossible on two return fans. Preliminary trials at half, three quarters and the attainable full target gave 154.64, 240.25 and 322.72 kWh of annual clean-filter savings, adding 4.42, 7.84 and 14.64 m² of straight duct respectively. Only the last trial was repeated through the default host workflow. No installed cost, site air movement, product endorsement or measured savings follow from these calculations.

A development source run of `bsa_deliver_hvac` followed by `bsa_review_plant` started each issue from the raw IFC, brief and weather, then used the first transfer digest to protect the change. Local storage edits were present. No per-project author script, host correction or hand patch was used. The native transfers had 216 checked components, 424 ports, 42 traced terminal paths, 38 openings, four gravity drains, 136 flow cells and no warnings in each issue. The replay verified 10 and 13 annual calculations and the 33 and 38 report pages. Checked plots for M-101, M-201, M-202, M-401, M-501 and M-601 against the preceding first issue, then M-101, M-201, M-501, M-502 and M-601 for the change. The remaining plots matched the earlier reviewed rasters at 2,360 pixels across. The PDF reader still noted repeated PageMode metadata on AutoCAD plots. Review-only status remains on both transfers.

| Private evidence | First issue SHA-256 | Changed issue SHA-256 |
|---|---|---|
| Transfer manifest | `ceca13ef0cb4d01d71ce3087dd2956e8f5599612ab34abb79483e6e6e84ddbb5` | `4855bd667fd2d9cff9cf21bbf2eb98cf91f9eba79d6c7e4ce227816537322517` |
| Independent control audit | `f8f6a6cfcc5fa176e5fe376a658e89ef58fa66f2d0d445a1e64836c86ae1abba` | `d05d8eb882684f33f2675eb3acbfd3dc5c1edf0ac121923a895c27eb8f93fc03` |

The independent comparison of both transfers, SHA-256 `db90c84ee5c48853ac62161b677b21777ad5c273532252314c3f263da5f00ef2`, checked all 16 protected rooms. The reported before-and-after energy comparison is between BSA proposals on the same task. No change to the closed blind results or release decision.

The isolated development suite passed 1,805 tests. Three host tests ran separately with the installed Revit and reviewed runner, all passed. Two exercised native repair and adjoining-room routing and one checked temporary file isolation during a host request. All dedicated sessions exited. The previous first issue (`628f197d`) still replayed through `bsa coordination review-plant` with an unchanged manifest.

## Compare wet bypass dispatch with recovered discharge conditions

Checked [EnergyPlus 25.2 EMS clock handling](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/RuntimeLanguageProcessor.cc#L190) and the installed [Large Office demand manager](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/testfiles/PythonPluginDemandManager_LargeOffice.py) (installed example SHA-256 `d757556bd4238d62e5ea0863fc69f4c7686671be96d5ceae1b5ca4a45c5cc09d`). The example changes lights and temperature settings. The comparison holds these fixed. Reused BSA's existing dry-air mixing, coil capacity checks, seasonal profiles and sealed native issue path. The new calculation in [bank_prestart.py](../src/bsa/plant/bank_prestart.py) solves the treated fraction using enthalpy, sensible demand and a moisture bound. Retained the pinned EnergyPlus engine. Checked [Autodesk's parameter access](https://help.autodesk.com/view/RVT/2026/ENU/?guid=Revit_API_Revit_API_Developers_Guide_Basic_Interaction_with_Revit_Elements_Parameters_html) and extended the existing Revit reader to capture the actual room comment field. No new third-party source or data redistribution.

[Reproduction](workflow/SHARED_AIR.md#reduce-a-coincident-cooling-and-reheat-peak) uses the same KIT exercise above. Capping cooling to 25% on central-only handlers cut the simulated peak to 16.606 kW but start-hour supply moisture reached 11.71 g/kg against 9.80. Simple reheat reductions lost occupied comfort hours. Even with the moisture guard, the initial temperature recovery test flagged up to 0.271 h of intervention error at short steps. Retained these development trials separately. The selected control calculates required reheat before accepting each change. Active steps in both deliveries had zero recorded faults.

Ran `bsa_deliver_hvac` and `bsa_review_plant` with the original IFC, floor brief and EPW and then the two additional desks on the same floor with the sealed first issue. The source version had separate local storage changes. No project-specific host script or manual model edits. Both used the original mixed-air groups, independent sanitary extract, four DX pairs and four gravity drains. The 17 conditioned rooms account for 298.32 m². The initial Revit read was supplemented with `bsa_reopen_hvac` after extending room capture. The change used the integrated reader throughout. Both verified all 21 room programmes and 17 control notes against the source, 424 ports, 42 terminal paths, 38 openings and 136 displayed air quantities. Nine DWGs per issue had 2,941 then 2,942 editable entities. Looked at each changed plot. The other plots reproduced the already reviewed images. AutoCAD's plot metadata still triggered duplicate PageMode warnings in the PDF parser.

| Scope | Parent peak kW | Issued peak kW | Issued HVAC kWh | Worst unmet hours | Report pages |
| --- | ---: | ---: | ---: | ---: | ---: |
| Initial offices | 22.5555 | 19.0124 | 19,850.385 | 31.17 | 33 |
| Additional desks | 22.6744 | 19.1429 | 20,002.799 | 6.00 | 38 |

The [independent reader](../benchmarks/independent-hvac/check_prestart.py) reconstructed simultaneous demand from 8,760 SQL hours in each parent, trial and reopened run. Both retained the peak in hour 5,310. The start control saved 27.63 and 27.54 kWh relative to the respective earlier controls. No room lost occupied comfort in either control comparison. The separate occupancy change increased annual electricity by 152.41 kWh. Room 207 changed from 230 to 240 L/s, two OMNI8 to two OMNI10 terminals and 203.2 to 254 mm branches. The modelled reach fraction fell from 99.55% to 98.09%. The two comfort counts changed by −11 and +193 hours and temperature misses fell to zero. The first two change options cost rooms 205 and 206 each 14 hours at 0.10 m/s. Lowering the winter request recovered the losses. The [paired service reader](../benchmarks/independent-hvac/check_service_revision.py) confirmed protection of all 16 unchanged offices. No measured air speed, equipment turndown, construction approval or independent competition result follows from this study.

Initial and changed transfer hashes were `628f197dc12f5b076b9647a3a7e8849b29c2fc5cdb586546b9fab7a8d2e2f1ad` and `107e8126dbf92b4fc72a9dff4c5abfe27681b05b8ee4bb4c82b71820e692bf08`. Independent reader outputs in the private study hashed to `df5dd84d78e8fd8de6b9e602ef93ca60b880f842d6a7c7775595a4b0b1846c9c`, `8825679581802809d5b9318b3d7f1e5d3d40e90086dc6210ed6a6e50ba5ed2aa` and `ed02934dc44dd45de712bbeef885e8b3e70676be3b4def2c69f94c0688aac99b` for the initial, changed and paired reads. The isolated 88-file regression suite passed 1,754 tests with two live Revit cases reserved for dedicated execution. Both passed separately on Revit 2027.3. The controlled open joint and independent zero-flow terminal were corrected in one author pass, with 224 ports and 24 terminal paths in the second process. The adjoining room test verified 16 ports, three paths, ten distinct separation edges, the 3.05 m underside, 2.7 m³ reserve and native schedule units. Both second reads had zero warnings. All four dedicated Revit processes exited. The minimum simulated dirty-filter margin on the office floor remained 0.0991 Pa in both deliveries and needs supplier and installation checks.

## Verify loaded fan duties from the original office brief

Compared the existing BSA loaded-filter calculation, service reader, commissioning drawings and host capture verifier. Reused their native evidence and the independent reader's own airflow, path resistance and power calculations. No new engine or external source was needed. The independent reader now requires the sealed project increments on each side, reconciles clean and loaded electrical power and rejects missing pressure rows. The earlier 5 Pa case remains a regression. The test also changes just the exhaust increment while keeping the supply increment unchanged.

Ran `python benchmarks/independent-hvac/coil_brief.py institute.ifc --level 1` via its task builder against the existing [KIT example](https://www.ifcwiki.org/index.php?title=KIT_IFC_Examples). Both level tasks reproduced byte for byte. The first task (`bee1df2b4319ce60d4a08275f684d1980b4443f4b02837f3cd31245b6e30f384`) uses 20 Pa on both sides, mixed air only within office groups and separate sanitary ventilation. The two fans and transfer assumptions in `separate-exhaust.json` reproduce the worked example in SHARED_AIR.md. They have no product or site approval.

Delivered and reviewed via MCP from 4dee4f56 with local storage changes. Reopened the RVT and nine DWGs, inspected the plots and checked the sealed delivery (`399c66b92a67831a74f0fef7fbc463e73134d5c984b1f2f81b3655ee4876d1d4`) with `check_shared_dx.audit` and `check_service_revision.audit`. The fixed 5 Pa reader had rejected S011A. Rechecking the same files against both 20 Pa increments gave a minimum loaded margin of 0.0991 Pa. Check filter and fan data before relying on this small residual. The scope included 17 conditioned offices, 42 terminals, 424 ports, 38 wall openings, 136 displayed flow values, four condensate lines and two local heaters. The 8,760-hour model returned 19,878.012 kWh and 22.5555 kW peak hourly mean. The independent reader suite passed 41 tests. This public example remains a development case.

## Use installation evidence and simulate a wet coil control change

Checked the [EnergyPlus 25.2 EMS dispatch](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/RuntimeLanguageProcessor.cc#L2165), [dew point functions](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/Psychrometrics.hh) and [DX outlet checks](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/DXCoils.cc#L611). Raw file SHA-256 values at v25.2.0 in that order were `a2861a7075bee9b6f95074b373883a39497726d10e87f597abbea90bd21ca271`, `bf52623f71aa66043707f2f9fdfc4b96b922072c8c56aca24a3ce7e2e79cab02` and `3942c3a48aa053742df486a216c0db7fc283376e49b5dd2f4c02a874de7ac0d2`. Retained the pinned simulation engine, its psychrometrics and its calling conventions. BSA's [control trial](../src/bsa/plant/bank_contact.py) adjusts the bypass request inside the energy balance. The [system selection](../src/bsa/plant/system_choice.py) reuses the FDXM-F9 guide and BSA height checks below. No new copied code, dependency, rating table or manual. Revit and AutoCAD remain host integrations.

Followed the [development procedure](workflow/SHARED_AIR.md#reproduce-the-kit-development-change) with the [KIT IFC example](https://www.ifcwiki.org/index.php?title=KIT_IFC_Examples), Institute for Automation and Applied Informatics, Karlsruhe Institute of Technology. The authors allow use with attribution. This imaginary building was already used in development. The [task builder](../benchmarks/independent-hvac/coil_brief.py) reproduces both briefs byte for byte from the public repository inputs and the IFC. No model or EPW redistribution. Used a live local checkout with separate storage changes and an isolated test checkout of the engineering changes.

Ran `bsa_deliver_hvac` and `bsa_review_plant` on four named offices from the original IFC, then repeated with two more people in the largest office, the first transfer and its saved SHA-256. Despite 55 to 66 direct axes per room, the most favourable base was 2,480 mm above floor against a 2,500 mm requirement. The authorised alternative kept all four offices. Four simulated handlers initially had 12.67 to 14.17 h of saturation holds. A full-contact retry removed them with the same hourly supply temperatures and humidity ratios. Two rooms still failed the comfort study. Selective trim then met both assumed-speed checks. The weakest room passed 2,629 of 3,285 occupied hours at 0.20 m/s, one hour above the threshold.

The [independent reader](../benchmarks/independent-hvac/check_coil_contact.py) checked the source geometry, duties, hourly heat balance, PMV, PPD, transfer, controls, service paths, displayed flows, drainage, DX pairs and report. Both issues had 168 ports, ten terminal paths, four gravity branches, 40 flow cells and 1,203 editable entities across seven AutoCAD sheets. Both had zero host warnings and zero occupied unmet hours. The outdoor unit calculation at 206 window receptors peaked at 48.98 dBA. Supply in the changed room rose from 180 to 190 L/s, room cooling from 2,363 to 2,593 W and total annual HVAC electricity from 8,911.952 to 9,117.383 kWh. Peak hourly mean demand rose from 9.7192 to 9.9433 kW. Three unchanged banks had identical design and native performance inputs and stable comfort counts. Their annual electricity changed by −0.018, −0.026 and −0.025 kWh. The two local heater changes were −0.0252 and −0.0245 kWh. The cause of those small variations remains unverified.

Visual inspection found an empty control list in the first revision report. Retained it, corrected the generator and repeated the revision from the initial transfer. Verified six settings on page 4 and identical plots after the correction. The transfer manifest SHA-256 values were `32a6acec03846b796177cb3452a97cc9fb3ca7d0da854ebb78188b4175b96129` and `24fce825756d1078cacb1c1ad08164999cc538c594053403502fa249cfbd1860`. The reader accepts a retired duplicate only with the matching original, manifest and host readback. Ordinary blind capture verification still requires the duplicate. No measured airflow, supplier certification, structural approval, downstream waste connection, full-floor acceptance or independent contest result is claimed. The [controls tests](../tests/test_bank_contact.py) and broader isolated run passed 1,695 tests, with one dedicated Revit fixture skipped. Revit and AutoCAD worker processes exited after the separate native runs.

## Check indoor mounting height against the floor and a possible cavity

Rechecked the [FDXM-F9 installer guide](https://www.daikin.eu/content/dam/document-library/Installer-reference-guide/ac/split/fdxm-f3/FDXM-F3.FDXM-F9_Installer%20reference%20guide_4PEN550955-1D_English.pdf#page=21), edition 4P550955-1D, June 2025, p. 21. Its SHA-256 `76290f505c3306b44a00994ec8e37116b1365ec4c3c5fce139aefd69dc078e08` matches the existing da1 reference. Used the manufacturer's dimensions as product data. Rechecked the [slab reference frame](https://ifc43-docs.standards.buildingsmart.org/IFC/RELEASE/IFC4x3/HTML/lexical/IfcSlab.htm) and [layer set usage](https://ifc43-docs.standards.buildingsmart.org/IFC/RELEASE/IFC4x3/HTML/lexical/IfcMaterialLayerSetUsage.htm) against the IFC entities. Kept the pinned IfcOpenShell 0.8.5 engine and its [material lookup](https://docs.ifcopenshell.org/autoapi/ifcopenshell/util/element/index.html). Local util file SHA-256 values were `938f3fb4dc803f79c5b1102884e2ef140f1c91f4420e78dfcefe2d0e2a919243` for element and `9b04f436797a7de08ff27a97c10bcae91f025142ca18a0279daad0870563590b` for placement. Reused BSA's IFC section and vertical face checks. The [room layer check](../src/bsa/split_system/ifc_ceiling.py) and [installation review](../src/bsa/split_system/indoor_height.py) are BSA code. No new dependency, copied manual, standard text or IFC file.

Repeated the [AccesS](https://doi.org/10.5281/zenodo.18414845) development staffing change through [the normal delivery path](workflow/OCCUPIED_ROOMS.md#check-indoor-mounting-height-and-any-proposed-ceiling-space) with a 150 mm reserve over the largest occupied room. The two slabs above Z002 shared 328 mm of the named layer. The assumed remaining 178 mm falls 62 mm short of 240 mm. The space is unverified. The actual layout kept the axes 2380 mm above the floor. Every FDXM was at least 120 mm short of the 2500 mm requirement on this axis. The first attempt correctly withheld publication after revision replay omitted the new evidence. Restored the separate native check in the comparison and reran from the unchanged original IFC and order. M-001 and M-002 show the four and three affected circuits. The other twelve plotted drawings matched the previous visual reference at 2300 pixels wide. Checked page 40 of the 77-page report and the seven Revit issue locations.

The second delivery completed for review only. The new host run verified 228 physical ports, 25 terminal routes, 61 flow cells, seven drains and 3290 editable objects in 14 reopened DWGs. The [separate reader](../benchmarks/independent-hvac/check_indoor_height.py) measured the original IFC from the bottom of the downward slab stacks, checked the reopened Revit air ports and room levels and compared both plan schedules, the open BCF links and the performance report. The reader binds the original IFC through its delivery manifest even where the named scope omits an optional brief digest. The [tests](../tests/test_indoor_height.py) cover reversed layer axes, adjacent slabs, failed and uncertain heights, contradictory installations, loss of a limit from the report and revision replay. The wider run passed 1665 tests with one dedicated Revit fixture skipped. The 287-file manifest SHA-256 was `72c25b6526f14ed6ceeffddff877129f5beec6940dc25f3e4ca5a425e6198a59`. Retained 45 open topics, including the seven height failures. The existing bedroom loss of one passing hour at the higher assumed air speed also remains. No field, construction or blind comparison claim.


## Resolve wind alternatives around other services

Rechecked installed SciPy 1.18.1 `optimize/_milp.py` (SHA-256 `803785ebcc365d1c04967a267650953da01ed285ee8be1c7a66a9fe3dbf75c3c`), its [HiGHS](https://github.com/ERGO-Code/HiGHS) 1.12.0 interface and the Shapely 2.2.0 [STRtree predicates](https://shapely.readthedocs.io/en/stable/strtree.html) (`strtree.py` SHA-256 `9535bbef96fbcec13a1b7b493ee167981d2c4a96293ddfa5e2bc85a5a873f09b`). Kept these engines and the existing installation, line limits, acoustic and wind models. The [conflict analysis](../src/bsa/split_system/wind_fit.py), [assignment exclusions](../src/bsa/split_system/joint.py) and [report](../src/bsa/split_system/wind_fit_report.py) are BSA code. No new upstream source or runtime. See the [workflow and limits](workflow/OCCUPIED_ROOMS.md#check-proposed-service-moves-against-retained-work).

The AccesS development floor produced the same seven circuit choices on a fresh layout calculation and a revision. Reissued the west staffing change from the original IFC through `deliver-hvac --revise-from`. Z003 had 16 positions with lower axial exposure. All crossed the Z001 service reservation. Even the shortest permitted runs crossed it. Page 72 of 76 records the maximum plan overlaps of 0.866 m² for indoor access and 0.200 m² for services. Kept the original 146 primary unit-hours. The [independent check](../benchmarks/independent-hvac/check_wind_fit.py) found all 32 contacts, checked the 21 final pairs, surveyed positions, line endpoints and both operating years. Ten in-memory faults involving geometry, omissions, reasons, duties and installed positions were detected. The shortened and alternate assignments succeeded in controlled tests only.

The host issue reopened 228 ports, 25 air terminal paths, seven drain routes, 61 airflow cells and 3,290 editable DWG objects. Inspected the new page and matched all 14 plot images against the previous reviewed drawings. The 287-file manifest is `6085788a00ec4a9e183b5889c7ac83d3ad5b873879b01be23a8c4df3b3d380ef`. AutoCAD duplicate PageMode warnings persist. After authoring, aligned numerical contact at a rotated tangent across the spatial index, depth check and final pair check. The MCP replay rechecked the same decisions. Five bearings with two obstacle positions agreed with exhaustive point tests. [Regressions](../tests/test_wind_fit.py) and related isolated tests passed 1,612 with one separate Revit fixture skipped. Dedicated hosts exited.

The [FDXM guide, page 21](https://www.daikin.eu/content/dam/document-library/Installer-reference-guide/ac/split/fdxm-f3/FDXM-F3.FDXM-F9_Installer%20reference%20guide_4PEN550955-1D_English.pdf#page=21), already pinned under `da1`, requires a 2.5 m unit underside height. The proposed axes were at 2.38 m. The air model and its path checks cannot establish a compliant installation. Keep selection, clearance, comfort, wind and site evidence open. No change to the frozen trial or release status.

## Check a water emitter before simulation and read its actual operating point

Adapted the sizing and crossflow calculations from [EnergyPlus version 25.2.0](https://github.com/NatLabRockies/EnergyPlus/blob/cf7368216c73c43181e057fa33b479c4e0c86df0/src/EnergyPlus/HWBaseboardRadiator.cc#L1120-L1158), the [operating equations](https://github.com/NatLabRockies/EnergyPlus/blob/cf7368216c73c43181e057fa33b479c4e0c86df0/src/EnergyPlus/HWBaseboardRadiator.cc#L1274-L1305) and the relevant pure-water properties into [emitter.py](../src/bsa/roomair/emitter.py). The [source record](../src/bsa/roomair/emitter.json) pins the commit, three original file hashes, attribution, modifications and matching [licence](../src/bsa/plant/return_balance.LICENSE). The engine retains annual plant and moist air calculations. BSA checks temperature crosses, tries only the [ordered temperatures from the brief](workflow/OCCUPIED_ROOMS.md#screen-local-water-heat-for-a-cold-room) and leaves the installed heat pump at full duty. The [Lindab example](https://itsolution.lindab.com/lindabwebproductsdoc/assets/production/NGRhNmMzOWQtZmZlNi00MTI0LWJkMDUtZGQ2YzI3ZDYxMTUz/5250038217337503239/Atrium_Plana_GLOBAL.pdf?t=919858296) and [Zehnder rating tables](https://zehnder.hu/wp-content/uploads/2023/05/asset-technical-brochure-zehnder-zfp.pdf) describe product-specific temperatures, geometry and flow conditions. No commercial tables copied. No panel selection inferred.

Reissued the retired AccesS occupancy change through `deliver-hvac --revise-from`. The 45 and 47 °C proposals crossed the 47.53 °C rating air outlet. The next authorized 55 °C setting gave 59.299 W/K, matching the engine sizing output. The dry full-flow estimate was 851.21 W at 23 °C against 1,029.44 W before reserve. The calculation retains a 178.23 W shortfall. The 1 kW label alone would obscure it.

The [independent reader](../benchmarks/independent-hvac/check_emitter.py) checked all 2,629,644 system steps in eight SQL databases, with a maximum water heat discrepancy below 0.000006 W. The primary 50% trial had 9,506 heating steps with rounded duration. Using the SQL minutes as exact would give 1,434.65 W instead of 1,066.40 W. At one minute the cold start reached 1,073.33 W at hour 558 with 14.71 °C entering air. The occupied peak reached 855.04 W and the greatest hourly average 865.22 W. No heat credit taken. The finer trials still cost passing hours elsewhere.

Replayed `review-room-air`, the independent revision and both fan and water checks. Reopened 228 ports, 25 paths, seven drains, 61 airflow cells and 3,290 editable objects across 14 DWGs. All plots matched earlier inspected images at 2,300 pixels wide. Inspected the two new tables in the 75-page report. The 287-file manifest is `8f40d839343835743d7838172f4ed6bf76c993b16ff9d152127931cb0d840349`. AutoCAD PDF duplicate PageMode warnings remain. The [new regression cases](../tests/test_emitter.py) and related isolated tests passed 1,582 with one separate Revit fixture skipped. Native hosts ran separately and exited. Comfort, equipment, installation and field evidence remain open. No blind comparison credit.

## Screen rendered documents before independent review

Checked PyMuPDF 1.26.7 [page text and rendering](https://pymupdf.readthedocs.io/en/latest/page.html) and [pixel rectangles](https://pymupdf.readthedocs.io/en/latest/pixmap.html) against the installed module SHA-256 `c8c2f024434bbe7358a4d9b6e32ef306ea6faa0ca5a5b681b972ddcb73197479`. The operator continues to use the separate pinned renderer under its existing licence. No renderer code copied. The [screen and handoff](../benchmarks/independent-hvac/visual_review.py) use the existing sealed inventory. An operator must inspect each rendered image for residual attribution and obscured content before dispatch. A flagged image holds its whole document. A possible disclosure in the separate review requires a page and a reason. It still blocks independence.

A private regression rendered 180 pages across the twelve retired issues. The earlier 171 images included 168 byte matches and three pages with only mask changes. Reproduced both hashes for each of these three from the same source by applying the respective rectangles. One provenance hash had trailing punctuation. Clipped two pages' mask extents to clear neighbouring line padding. A technical use of stock describing duct transitions had previously withheld a nine-page document. Those pages now reach operator inspection. The original freeze, submissions, judgements and scores remain unchanged.

Also rendered the 87 development pages of the changed AccesS issue, including all 73 performance pages with tool labels. [Screen tests](../tests/test_visual_screen.py) and [packet lifecycle tests](../tests/test_independent_hvac.py) passed 48 tests. The technical checks do not prove anonymity. Logos, vector marks, recognizable styles and raster text still need separate inspection under the [new protocol](../benchmarks/independent-hvac/RUN.md).

## Preserve occupied hours when comparing controls and changes

Rechecked Federico Tartarini's [pythermalcomfort PMV and PPD](https://github.com/pythermalcomfort/pythermalcomfort/blob/d5aab373285c0c65ff3495378036986360354067/pythermalcomfort/models/pmv_ppd_iso.py) and underlying PMV calculation. Both files, utilities and MIT licence match the four [previous SHA-256 values](../src/bsa/roomair/upstream.json). Reused the attributed NumPy implementation. [Occupied state comparison](../src/bsa/roomair/comfort_shift.py), the [report](../src/bsa/roomair/shift_report.py) and pressure rollback are BSA code. No new upstream copy or runtime. [Independent review](../benchmarks/independent-hvac/check_hour_change.py) uses pythermalcomfort 4.8.1 directly with unrounded output and a separate SQL reader.

Reissued the same retired AccesS six-to-nine person change through `deliver-hvac --revise-from`. The previous air issue predates the hourly states. Rebuilt them from the original databases and rechecked their hashes. The previous and revised issues had 3,285 occupied hours per room. The changed room gained 27 passing hours and lost seven at 0.10 m/s in the primary case. At 0.20 m/s it gained 43 and lost none. The retained bedroom went from 2,092 to 2,091. At hour 4,833, PMV moved from −0.48615 to −0.48939 but PPD crossed from 9.9374% to 10.0040%. Kept the 2,628-hour minimum and the failure. The separate slab and partition cases lost an hour on different dates. These observations do not identify a physical cause.

One preheat trial exchanged a passing hour in an untouched room and left its total unchanged. The controller reported the loss in both cooling cases. Selected pressure trim saved 22.784 kWh against the untrimmed revision with unchanged classifications. Neither minute water trial was accepted. Replayed all six trial pairs and all four issue comparisons. Reopened the RVT and 14 DWGs in the packaged issue, checked 228 ports, 25 terminal paths, seven drains, 61 schedule cells and 3,290 editable drawing entities. Reviewed all six new performance pages and matched all plotted images against the previous reviewed run at 2,300 pixels wide. AutoCAD PDF duplicate PageMode warnings remain. The 287-file manifest is `b6b7017b9512539f7c8d3ef8cef891a5810b9e9288e76b17b3dacdd43bf33d9c`.

The [hour exchange tests](../tests/test_comfort_shift.py), [fan rollback](../tests/test_ventilation_pressure.py) and related isolated regressions passed 1,539 with one dedicated Revit fixture skipped. Both host jobs exited. Existing holds for comfort, equipment ratings, access, wind and field checks remain. No blind score or release.

## Recover ceiling clearance by lowering an authorized air assembly

Rechecked the installed IfcOpenShell 0.8.5 placement and connection sources against the [recorded hashes](#move-terminal-branches-while-retaining-the-original-connections). Compared [Revit instance geometry](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/22d4a5d4-dfc2-7227-2cae-b989729696ec.htm), the BSA family generator, the [Wenta adaptation](../src/bsa/plant/wenta.json), fitting travel and the ceiling survey. Reused the MIT flow and pressure code. Kept Autodesk and IfcOpenShell behind their existing interfaces. [BSA](../src/bsa/plant/routed_levels.py) computes the governing overlap and the least whole-millimetre lowering at the selected sections. The [reader](../src/bsa/_bim/_read_services.py) measures shared coordinates of the individual family solids. The [separate comparison](../benchmarks/independent-hvac/check_routed_change.py) recovers movement at equipment, fittings and duct ends from physical neighbours. No new third-party source, data or dependencies.

Ran the [linked workflow](workflow/ROUTED_AIR.md#lower-a-released-system-if-a-new-restriction-conflicts) on the preceding Anoeta station development issue. A further 100 mm reservation stopped the fixed Unit1. A 35 mm allowance was 1 mm short. A 150 mm reservation with 100 mm permitted travel would need an 86 mm move and breach the 2.10 m free height. All three cases stopped before starting a native host. For the 100 mm reservation with 50 mm available, the initial 15.685 mm overlap and the required 20 mm gap led to a 36 mm drop. The revised source retained the four pressure paths and both 300 m³/h totals. R2 stayed fixed.

Issued via CLI, then repeated the same order via `bsa_author_air_network` and `bsa_reopen_hvac`. The three AutoCAD renders matched the inspected plots. The report shows 20.3 mm design clearance and 32.3 mm to the reopened solids in R1. BSA's central casing is recessed 12 mm per face to accommodate collars. The larger design envelope governs. Neither value establishes available site clearance. The comparison rejected an outlying vertex, missing family geometry, altered printed gap and altered measurement in four in-memory trials. [Automated cases](../tests/test_routed_air.py) include an eccentric collar, a held tee, pinned duct, pipe and riser constraints, excess travel, a stale report and a rotated casing. Isolated regression passed 1,515 with one licensed fixture skipped. Host runs were separate. This covers explicitly movable independent recirculation assemblies only.

## Coordinate below a surveyed ceiling surface

Reviewed buildingSMART [IfcCoveringTypeEnum](https://ifc43-docs.standards.buildingsmart.org/IFC/RELEASE/IFC4x3/HTML/lexical/IfcCoveringTypeEnum.htm) and [IfcFaceBasedSurfaceModel](https://ifc43-docs.standards.buildingsmart.org/IFC/RELEASE/IFC4x3/HTML/lexical/IfcFaceBasedSurfaceModel.htm), IfcOpenShell 0.8.5 [shape utilities](https://docs.ifcopenshell.org/autoapi/ifcopenshell/util/shape/index.html) (`util/shape.py` SHA-256 `85c1cd9328225ea39bed38af7ed609bae1bde12e600403fbc545250585875204`) and the [existing ifc2plan source inventory](../src/bsa/split_system/upstream.json). A projected area alone lacks incidence and elevation evidence. Kept the engine intact and used the existing geometry reader. [BSA face checks](../src/bsa/split_system/ifc_vertical.py) retain the slab and ceiling as separate evidence. [Routing](../src/bsa/plant/ceiling_reserve.py) excludes the entire volume between them. The [independent checker](../benchmarks/independent-hvac/check_ceiling_surfaces.py) rebuilds planar coverage using the original IFC triangles and the reopened room perimeter. No new upstream source copied.

Replayed the previously seen [Anoeta station IFC from SUM4Re, Balado Frías and colleagues](../benchmarks/independent-hvac/REPEAT.md#selected-architecture). `survey-ifc-air` measured 13 horizontal ceiling surfaces. Two of thirteen cells can now proceed to use confirmation below the sheet at +2.754315 m. Both have a complete +0.160 m floor and +4.700 m soffit. One roof and three beam envelopes over each room lie inside the resulting exclusion. The hall still lacks full floor and soffit evidence.

Two assumed recirculation branches went through `author-air-network`, a linked change, separate `reopen-hvac` captures and [independent comparison](../benchmarks/independent-hvac/check_routed_change.py). No manual repair of the delivered files. R1 added 150 mm overhead, moved the supply 100 mm and changed 110 to 175 m³/h. Return followed. Supply length increased from 545 to 645 mm, both diameters from 125 to 160 mm. The minimum service gap fell from 234.3 to 84.3 mm against a 20 mm study requirement. R2 retained 125 m³/h, 125 mm branches, both lengths, both path losses and its 234.3 mm gap. Each issue had eight connected pairs, four terminal routes, eight displayed flow cells, two exclusion solids, zero open ports and zero Revit warnings. Inspected all six AutoCAD plots and the change report. The rotated-cell regression caught a false overlap from comparing areas before and after grid rounding. The corrected test intersects distinct sheets and reproduced the station survey and both branch plans. Isolated tests passed 1,499 with one licensed fixture skipped. The native runs were separate. Construction, occupancy, whole-storey loads and actual airflow remain unverified. No blind score.

## Separate a misplaced opening from the room below

Checked [IfcRelVoidsElement](https://ifc43-docs.standards.buildingsmart.org/IFC/RELEASE/IFC4x3/HTML/lexical/IfcRelVoidsElement.htm), [IfcOpeningElement](https://ifc43-docs.standards.buildingsmart.org/IFC/RELEASE/IFC4x3/HTML/lexical/IfcOpeningElement.htm), the [ifc2plan adaptation](../src/bsa/split_system/upstream.json) at `ece4ca2ab7f6d10f81e03c3f062f306de14fa904` (geometry engine Git blob `9c82c270b60df201705c82e9c61d382749eb21a1`) and IfcOpenShell 0.8.5 geometry and element helpers. Kept the attributed MIT section source and installed engine intact. [BSA](../src/bsa/split_system/ifc_voids.py) records disjoint heights and positive intersections on other walls. [Room selection](../src/bsa/split_system/ifc_cells.py) checks both gaps. [Routing](../src/bsa/plant/routed_context.py) tests the actual Body across levels. No new third-party code or model distributed.

Replayed two retired SUM4Re models by Balado Frías and colleagues ([source and rights](../benchmarks/independent-hvac/REPEAT.md#selected-architecture)). Inspected four enclosure plates from `survey-ifc-air`. In the housing IFC the opening at STEP 484 starts 579 mm above both wall 448 and the soffit of F28-P002. It intersects wall 1307 over 0.165 m² at elevation 3.990 m. In the station IFC the opening at 51366 touches its declared wall and cuts 0.01125 m² on wall 51443. Retained both original relationships and pending entries. Housing candidates awaiting use rose from three to four of twelve. Station candidates stayed at zero of thirteen.

Ran `author-air-network` and its linked revision on the newly available 10.882 m² housing cell with a recirculation test duty. Moved the supply 100 mm and changed only its duty from 110 to 175 m³/h. Return followed, both diameters grew from 125 to 160 mm and the 545 mm lengths became 645 and 545 mm. Replayed each RVT and both DWGs via `reopen-hvac`. The [independent change check](../benchmarks/independent-hvac/check_routed_change.py) verified both paths, four connected pairs, both registers and the two and three page reports. Calculated supply and return losses changed from 9.74 and 6.93 Pa to 9.59 and 6.71 Pa. Inspected all four plots. Both original surveys and both branch plans reproduced after adding the host height cross-check. Isolated regressions passed 1,482 tests with one licensed fixture skipped. The host runs were separate. These assumed duties establish no occupancy, performance or installation approval. No change to the closed scores.

## Refit crowded ventilation annotations and measure the ducts on both plans

Checked the [textalloc 1.2.4 distribution](https://pypi.org/project/textalloc/1.2.4/) (wheel SHA-256 `3c148a2d2eacffe7d83c44d00d81fd50186288ad801da9c8dacf02d840862f0b`). All three upstream files and the MIT licence match the existing [Christoffer Kjellson source inventory](../src/bsa/_cad/textalloc/upstream.json). Reused the retained position generator. Existing tag and dimension orderings can both fail on a feasible plan. [BSA annotation placement](../src/bsa/plant/bank_annotation.py) then searches both kinds together, trying the most constrained group first and excluding intersecting text, dimension and extension envelopes. The bounded search stops the issue on exhaustion. No new upstream code or dependency.

Inspected the [ezdxf lightweight polyline representation](https://ezdxf.readthedocs.io/en/stable/dxfentities/lwpolyline.html) and the installed 1.4.5 entity and layer readers (SHA-256 `55115c1079357f8f189d06fa8b9b42ef57df909d2f600335966b16c143bc3724`, `dd30991e4ab72df0ab764848226f476049710bf4828567cc0e44bf5509eeab49`). Used the pinned reader to recover world coordinates and plot state. [BSA](../src/bsa/roomair/duct_outlines.py) projects each corner onto the physical port axis. [Independent inspection](../benchmarks/independent-hvac/check_details.py) matches opposite edge midpoints to the reopened ports. Both reject stale 254 mm projections under 355.6 mm labels. Sorting the endpoints for the enlarged drawing preserves the same outline when Revit changes connector enumeration. Kept ownership, direction and assigned flow untouched.

The AccesS ground-floor development change increased one control room from six to nine people. The first issue stopped at M-301 after Revit reopen. Six dimensions fit alone, but placing them first left no position for a fan tag. Placing text first blocked the second dimension. Preserved the failure. The new solver reproduced the earlier 15 ventilation drawings unchanged across three prior issues. All 18 marks and six dimensions fit on the revised M-301. Repeated `deliver-hvac --revise-from` with identical IFC, weather, brief and previous package. No project authoring script or manual drawing edits. The old pair had a 48.6 W winter shortfall per unit under the chart assumptions.

The [paired audit](../benchmarks/independent-hvac/check_split_change.py) recomputed loads on the saved survey, checked both annual SQL files per issue, the second Revit capture, the plotted schedules and the [wall intersections](../benchmarks/independent-hvac/check_ventilation_setout.py). Cooling increased from 3,617.52 to 4,308.49 W and heating from 3,681.41 to 4,224.65 W. Both indoor units changed from FDXM35F9 to FDXM50F9, both supply outlets from TMS20 to TMRA. Each loop increased from 145 to 263 L/s and 254 to 355.6 mm. Outdoor flow increased from 43.15 to 58.15 L/s. Both hood setbacks increased from 2,060 to 2,560 mm. The other five recirculation circuits retained their settings and positions.

The 287-file handoff manifest was `3626cd7987dbba63dc844ec1185795cca56f9fe299f683996f76a746932fdcd6`. Reopened the packaged RVT and 14 DWGs. Confirmed 114 physical pairs, 25 terminal paths, 61 displayed flows, seven gravity routes and 3,290 editable drawing entities. Checked all 11 changed plots and the revision pages of the 67-page report. The other three rendered plots were pixel-identical. Reviewed the unchanged original and the revision via `review-room-air`. AutoCAD PDF duplicate PageMode notices remain. Both Revit jobs exited. Isolated [geometry](../tests/test_duct_outlines.py), [placement](../tests/test_branch_annotation.py), [paired review](../tests/test_independent_split_change.py) and related regressions passed 1,461 with one licensed fixture skipped.

The changed room improved from 2,662 to 2,705 governing passing hours with unmet time down from 1.17 h to zero. Whole-floor HVAC electricity rose from 8,078.26 to 8,430.35 kWh with a 6.689 kW peak. Compared with the same changed programme at original pressure, fan adjustment saved 22.78 kWh. The predicted window bound reached 52.15 dBA. The unchanged bedroom lost one more hour at 0.20 m/s. At hour ending 09 on 21 July the independently calculated PPD changed from 9.9374% to 10.0040%. Kept the failure and existing holds for rating, access, openings, wind and field checks. No blind or construction credit.

## Repeat an imbalanced water trial with a matched air reference

Checked the [surface heat balance](https://github.com/NatLabRockies/EnergyPlus/blob/cf7368216c73c43181e057fa33b479c4e0c86df0/src/EnergyPlus/HeatBalanceSurfaceManager.cc#L5195-L5208) and [HVAC manager](https://github.com/NatLabRockies/EnergyPlus/blob/cf7368216c73c43181e057fa33b479c4e0c86df0/src/EnergyPlus/HVACManager.cc) at EnergyPlus 25.2.0 (Git blobs `da42790a8531136729c9db1674fad4a021ac1123` and `56b9f7c14af2c7fb03101f73488297ecbec3d292`). Surface calculations can run again while a radiant source is active. This alone does not establish why another zone changes. Kept the engine intact. [BSA's retry](../src/bsa/roomair/radiant_refinement.py) uses the existing controls, water meters, completion checks and whole-floor comparison. Both template and expanded model must reproduce the corresponding parent with only the time resolution changed. No external source copied.

Reissued the previous AccesS development brief through `deliver-hvac`. The two failed 12-step trials triggered six annual simulations at 60 steps per hour. Air and two water options under both coil assumptions reproduced the earlier separate study. Both water options balanced with zero simultaneous heating and DX cooling steps. Against 2,099 hours in the matched bedroom, the primary results were 2,632 and 2,787 hours at 0.20 m/s with 7.847 and 22.585 kWh extra electricity. Another room lost three and one passing hours respectively. Both options remained excluded. The issued air system still misses the bedroom target. Product data, plant layout and field performance remain open.

Reopened RVT and 14 DWGs, checked 114 connector pairs, 25 traced terminals, 61 displayed flow cells, seven gravity routes and the 68-page performance report. Replayed all 24 annual cases through `review-room-air` and checked the [radiant evidence](../benchmarks/independent-hvac/check_radiant.py) independently. The [single-pass SQL reader](../benchmarks/independent-hvac/check_hourly.py) reproduced all 141 hourly series from the previous reader over 8,760 hours in a 5,965,651-row trial. The observed read took 1.04 s versus 71.36 s on this file only. Isolated [retry](../tests/test_radiant_refinement.py), [reader](../tests/test_independent_hourly.py) and related tests passed 1,391 with one licensed fixture skipped. Native testing ran separately. No blind score.

## Test water heat against a cold room and verify the radiant transfer

Inspected EnergyPlus [water emitter source at 25.2.0](https://github.com/NatLabRockies/EnergyPlus/blob/cf7368216c73c43181e057fa33b479c4e0c86df0/src/EnergyPlus/HWBaseboardRadiator.cc#L1304-L1357) (Git blob `3624c6e36d0223eeaa1076f50d3631b9a542fea3`), the installed input dictionary (SHA-256 `5f71380fdeb7d2456dbfb71913b90c40f87e109051c62c44f08577451974f44f`) and the water circuit fields of 5ZoneCoolingPanelBaseboard.idf (`7733bf757ad4763c57bd3c9d70665d8be23b2d41a2ef9b124e57044d9ec6b8d3`). The total heating response uses surface convection and direct gains. Meter the actual water input separately. Kept the large solver behind the existing interface. [Model](../src/bsa/roomair/radiant_model.py), [meters](../src/bsa/roomair/radiant_meter.py), [trial and replay](../src/bsa/roomair/radiant_study.py) and [report](../src/bsa/roomair/radiant_report.py) are BSA code. No upstream files copied. The [Lindab panel guide](https://itsolution.lindab.com/lindabwebproductsdoc/assets/production/MDM0OGE5ZjEtMjAzMi00ZDdlLWJjMDktYjk1ZGY0NmM3NDY1/5249733184578860761/Atrium_Plana_GLOBAL.pdf?t=1475407859) and [installation guidance](https://itsolution.lindab.com/lindabwebproductsdoc/assets/production/YjMxNmM3YTYtZjJhZS00MTk2LWFiNmQtZTM3MjJhNzlhYmNh/5249812472375471083/Theory_water_Heating_GLOBAL.pdf?t=1276586843) illustrate why application, panel geometry, height and rating conditions need separate checks. No product selection or catalogue reproduction.

The AccesS development study used the [documented assumptions](workflow/OCCUPIED_ROOMS.md#screen-local-water-heat-for-a-cold-room). A prior 45 °C supply trial had a severe sizing diagnostic. The issued 55 °C comparison used the same IFC, brief conditions, pressure selection, weather and 12 zone steps per hour as the previous air system. Two hypothetical 1 kW emitters gave apparently compliant comfort in both coil cases. At 50% radiation the primary run had 414 hours of surface energy discrepancy and 582 simultaneous water heating and DX cooling steps. At 70% radiation there were no simultaneous steps but 966 hours of mismatch totalling 247.628 kWh. Rejected both. No savings credited. The issued bedroom stayed at 2,092 hours for 0.20 m/s against 2,628 required.

A separate paired development calculation at 60 steps per hour used the same controls. Rebuilt and rechecked the air-only case and both water options with two coil assumptions. The primary 50% and 70% cases gave 2,632 and 2,787 passing hours against 2,099 at the same resolution. Both reconciled the radiation meters but increased HVAC electricity by 7.847 and 22.585 kWh. Both still lost passing hours in another room. With emitter availability off the primary air-only comfort counts, power peak and 8,099.939 kWh total were reproduced. Keep the cross-room sensitivity open. There is no verified water plant, installed water network or field comfort result.

Ran `deliver-hvac` and repeated `review-room-air` on the 254-file package (manifest `18c4cd92b7fe742116d2a0b3d5f762e6537be1840e16aab64119415071e95731`). Reopened 228 ports, 114 pairs, 25 terminal paths, 61 displayed airflow values, seven drains and 14 DWGs with 3,296 editable entities. Twelve plots matched prior reviewed pixels. Inspected the other two and checked the four shifted polyline starts. Reviewed the new report pages. The [independent water reader](../benchmarks/independent-hvac/check_radiant.py) recomputed the four cases from native SQL, including individual receivers, step overlap, comfort and electricity. Repeated the pressure, step, slab, wall, detail and ventilation readers. Isolated regression including [water tests](../tests/test_radiant_study.py) passed 1,374 tests with one licensed fixture skipped. The native run was separate. Engineering review remains open.

## Replay native simulation completion for every annual case

Rechecked the [EnergyPlus end report](https://github.com/NatLabRockies/EnergyPlus/blob/cf7368216c73c43181e057fa33b479c4e0c86df0/src/EnergyPlus/UtilityRoutines.cc) at 25.2.0. The successful exit message can coexist with a count of severe errors. BSA's [completion classifier](../src/bsa/_energy/energy_completion.py) already checks that count, raw diagnostics, process, SQL and a narrowly pinned Windows build exception during simulation. Reused that classifier and the original source hashes in [annual replay](../src/bsa/roomair/completion.py). No engine code copied. Replay retains the recorded executable identity and process code, reopens the native evidence, checks the receipt and matches warning text by component for each trial. It cannot independently attest to which executable ran on another host.

Repeated `review-room-air` on the AccesS pressure revision. Six issued cases and eight control cases passed completion checks with the existing engineering holds intact. In a disposable copy of a rejected trial, appended a severe diagnostic and renewed its file hash in the receipt. Replay refused the result. The original transmittal stayed unchanged. Isolated [tests](../tests/test_room_air_replay.py) and related suites passed 1,357 tests with the dedicated Revit test skipped.

## Balance dedicated fans at fixed flow and protect comfort

Revisited [Wenta fan calculation](https://github.com/ModelTok/wenta/blob/3e2e2577d6b042c53883f2fe3b8214dddae78ac9/csharp/Wenta.Core/Fan.cs), [branch balancing](https://github.com/ModelTok/wenta/blob/3e2e2577d6b042c53883f2fe3b8214dddae78ac9/csharp/Wenta.Core/Balancing.cs) and the [variable air volume reset example](https://github.com/lbl-srg/obc/blob/master/specification/source/example.rst). The design has no VAV damper requests. Retained BSA's [existing MIT port](../src/bsa/plant/wenta.py) with [original attribution and hashes](../src/bsa/plant/wenta.json) and the dedicated air path calculations. The [fixed-flow controller](../src/bsa/split_system/ventilation_pressure.py), annual rollback and native change tracking are BSA code. No additional source copy or runtime.

Repeated the occupied floor revision on the retired AccesS development building through `deliver-hvac`. The first attempt stopped at the comparison with the previous Revit note. Extended operating change review to track pressure and reject an incorrect note. Reissued from the same source and prior manifest. Ran `review-room-air` on the delivered folder with manifest `84c41ba5cccf4487d6cc91dee6bcc14194ea671b49ab3366ef8b9df99e32717c`. Reopened 228 ports in 114 pairs, traced 25 terminals and seven drains, checked 61 airflow cells and 3,296 editable entities across 14 DWGs. Reviewed changed plots and report pages. The other nine plots matched prior reviewed pixels.

The [separate reader](../benchmarks/independent-hvac/check_fan_pressure.py) replayed four control states for each coil assumption. At 95 Pa the west control room lost one passing hour. The controller restored 100 Pa, protected the cold bedroom and retained 91 and 92 Pa in the other two rooms. For 144.951 L/s outdoors including 30 L/s transferred to three WCs, the 11 paths retained at least 2.360 Pa of clean balancing allowance after travel and had 12.509 Pa minimum loaded reserve. Modelled clean power fell from 57.98 to 54.89 W. The assumed lower bound on trim is 2 Pa. Confirm pressure control, balancing and delivered flow on site.

Annual HVAC electricity fell by 14.358 and 14.325 kWh at unchanged occupied comfort counts in the two main cases. The corrected rating summary flags the bedroom at 0.20 m/s. It met 2,092 hours in the primary case and 2,107 in the alternate against 2,628 required. Separate floor, wall, timestep, detail, schematic and sanitary readers also ran. The slab and partition sensitivities still flag additional rooms. No whole-floor acceptance or blind score. Isolated regression including [control tests](../tests/test_ventilation_pressure.py) passed 1,338 tests with one licensed fixture skipped. Native work ran separately.

## Interior wall mass and occupied comfort

Reviewed [IfcOpenShell material resolution](https://docs.ifcopenshell.org/autoapi/ifcopenshell/util/element/index.html), BSA's IFC face and slab readers, the [EnergyPlus 25.2 adiabatic convention](https://bigladdersoftware.com/epx/docs/25-2/engineering-reference/adiabatic-boundary-conditions.html) and [wall construction inputs](https://bigladdersoftware.com/epx/docs/25-2/input-output-reference/group-surface-construction-elements.html). Kept the large engines behind their existing interfaces. IfcOpenShell 0.8.5 util/element.py SHA-256 `938f3fb4dc803f79c5b1102884e2ef140f1c91f4420e78dfcefe2d0e2a919243` and EnergyPlus 25.2 executable `51715987663666eaff1c8d3bd6ac2d7fe0486d8bc93673eea87c6912a79103f0` were used. [IFC layer and contact reader](../src/bsa/split_system/ifc_partition.py), [thermal equivalence and SQL checks](../src/bsa/roomair/partition.py) and [report](../src/bsa/roomair/partition_report.py) are original BSA code. No additional runtime or external source copy.

The retired [Bezas AccesS development model](https://doi.org/10.5281/zenodo.18414845) supplies SI density and thickness. Thermal assumptions use the [B-570 sheet p3](https://altocy.com/wp-content/uploads/2019/08/TDS_FIBRANgeo_B-570_eng.pdf#page=3), [Gyproc FireLine declaration](https://www.british-gypsum.com/download-documents/declaration-performance-dop/british-gypsum-dop-board106-uk-gyproc-fireline.pdf) as a proxy for both board and gypsum finish, and [SAP 10.0 July 2018 p137](https://files.bregroup.com/sap/sap-10.0_24-07-2018.pdf#page=137) for indicative heat capacities. These sources support sensitivity inputs only. Product documents remain with their publishers. See [input example and limitations](workflow/OCCUPIED_ROOMS.md#how-sensitive-is-occupied-comfort-to-the-interior-walls).

The 82 mm partition includes 1 mm finish and 15 mm board on each side of a 50 mm core. The physical layer model covered 105.78 of 138.55 m² of gross interior wall faces. Two partial contacts kept the original assumption. The 0.20 m/s bedroom result improved from 2,092 to 2,375 compliant hours. The 0.10 m/s living room fell from 2,686 to 2,563. Both miss 2,628 hours. Annual HVAC electricity changed from 8,092.62 to 8,302.65 kWh and peak hourly demand from 6.314 to 6.613 kW. Three coil warnings persist. The alternative cannot certify the controls or a saving.

Also screened [electric radiant convective baseboards](https://bigladdersoftware.com/epx/docs/25-2/input-output-reference/group-radiative-convective-units.html) in isolated expanded models before changing the walls. First heating priority, 80% radiant with 60% of that to the floor and equal shares of the remainder on four walls, no direct radiation to people. At 600 W occupied only, the bedroom reached 2,538 h at 0.20 m/s. At 1,000 W over the full running period it reached 2,642 h but fell to 2,471 with ground coupling. Local electricity excluding unchanged ventilation rose from 681.85 to 1,305.76 kWh in the exposed case. Eleven hours included heat and cooling, with no inference of coincident steps. Rejected for exceeding the 80 kWh development allowance and lacking product and installation evidence. No baseboard was installed.

The first issue failed on the report area calculation. The next one missed the partition simulation in the review copy. Fixed both and added a second check against the published annual receipts. The incomplete copy now fails verification. Reissued through `deliver-hvac` and repeated `review-room-air` on the 185-file copy with manifest `1e42f0971b31c7dd91da0504d25937e61a014114e059ffa6025738a443a32af2`. The [independent wall reader](../benchmarks/independent-hvac/check_partitions.py) checked the two contact gaps of 3.709 and 0.220 m, both hourly cases, the report and five native BCF selections. The floor, coil step, detail and ventilation readers also ran. Reopened 228 ports, 114 connected pairs, 25 traced terminals, 61 airflow cells, seven drains and 3,296 editable entities across 14 DWGs. All 14 plots matched the earlier visual review. Inspected the changed report pages. The rating summary still counted only the first comfort speed, understating review needs. No engineering sign-off. Isolated rerun including the [wall tests](../tests/test_partition.py) and both handoff suites passed 1,319 tests with one licensed fixture skipped. Native work ran separately.

## Retain ventilation openings through an occupied floor revision

Rechecked BSA's [joint solver](../src/bsa/split_system/joint.py), [sound propagation](../src/bsa/split_system/sound.py), physical clearance tests and [SciPy's mixed integer interface](https://github.com/scipy/scipy/blob/v1.18.1/scipy/optimize/_milp.py). The installed SciPy 1.18.1 interface still hashed to `803785ebcc365d1c04967a267650953da01ed285ee8be1c7a66a9fe3dbf75c3c`. Kept the large HiGHS engine in SciPy. [Branch retention](../src/bsa/split_system/outdoor_retention.py) reuses the existing attributed acoustic functions. Assignment constraints, compressed conflicts, exact solid exclusions, native evidence and report are original BSA code. No new source copy or runtime.

Repeated the AccesS sanitary revision from the same IFC, brief, weather and preceding ground study. The sampled pool had 1,515 individually viable branches. Keeping the two prior intakes would leave at most 2.270 and 2.330 m to separate WC discharges. The design requires 3.140 m before the two hood travel allowances. A three-edit alternative took 29.822 m of duct. The issued four-edit solution retained all eight previous outdoor opening geometries within 28.672 m of duct. Four cuts changed function and the earlier three same-flow reviews stayed open. The first feasible solution retained seven cuts with 12.776 m² of straight duct surface. The issue needed 12.978 m². Both sound bounds rounded to 52.08 dBA. This is a trade-off with no performance win claimed.

Manifest `4b5bc3314992d7ec99ffcc51140fb51c692dd8fa04fa87404cf8bacc8d389202` reopened with 114 connected pairs, 25 traced terminals, 61 airflow cells, zero warnings and 3,296 editable entities across 14 DWGs. Reviewed five changed plots and three report pages. The other nine plots matched the preceding visual check. Replayed `review-room-air`, the sanitary and ground readers and the [three-package comparison](../benchmarks/independent-hvac/check_ventilation_revision.py). The latter checks measured outcomes. Only the planner evaluates the unbuilt alternative and sampled minimum. The first isolated run exposed an obsolete wind test signature. Extended it to check prior installations and first issues. Rerun of 69 suites passed 1,281 tests including [retention cases](../tests/test_outdoor_retention.py), with one dedicated licensed fixture skipped. Native testing ran separately. Site review and comfort failures remain open.

## Route separate WC exhaust from occupied donor rooms

Rechecked the [OpenStudio standards exhaust source](https://github.com/NatLabRockies/openstudio-standards/blob/a3cf6031cb0e7d88ec1f230d8dd6c74a16c51d6a/lib/openstudio-standards/hvac/exhaust/create_exhaust_fan.rb) and [license](../src/bsa/roomair/ventilation.LICENSE) against [the pinned hashes and attribution](../src/bsa/roomair/ventilation-source.json). The Ruby file and license matched. Reused the existing BSA adaptations of donor ranking and exhaust arithmetic in [exhaust.py](../src/bsa/roomair/exhaust.py), the Wenta pressure adapter and the shared bank fan, annotation and Revit tools. No new third-party code was needed. The [source review and joint donor search](../src/bsa/split_system/sanitary.py), [routing](../src/bsa/split_system/sanitary_route.py), [diagrams](../src/bsa/split_system/sanitary_sheets.py) and [elevations](../src/bsa/split_system/sanitary_elevations.py) are BSA code. Duties, wall approvals and proposed grille characteristics must come from the project.

Reissued the [AccesS development building](https://doi.org/10.5281/zenodo.18414845) from the same IFC with the [sanitary scope](workflow/OCCUPIED_ROOMS.md) using the previous ground study receipt. The IFC supplied three named WCs and no typed sanitary fixtures. Two occupied rooms provided 30 L/s in total. The three independent exhaust paths used 12.252 m of straight duct. Reopened airflows balanced at 144.951 L/s each way. Each grille carries an assumed 5 Pa. The minimum available fan margin after loading and reserve was 4.51 Pa. Under the assumed controlled pressure and common efficiency, the annual fan meter stayed at 275.12 kWh. The 29-source window bound including set-out increased to 52.08 dBA.

Manifest `3bac27d8dd661adfa687ef3b4fb0442d28d662748dc725e3c72a7d4943038cdd` reopened with 114 physical pairs, 25 paths, 61 displayed airflow values, seven drains, zero open ports and zero Revit warnings. AutoCAD reopened 14 DWGs with 3,296 editable entities. Inspected the nine changed or new plots, transfer report and both ventilation change pages. Compared the remaining plots against the previous review. The [independent reader](../benchmarks/independent-hvac/check_sanitary.py) checked raw boundaries, 176 solid measurements, ten elevation dimensions, directional arrows, pressure, electricity and the report. Rechecked ground performance, coil steps and details. Isolated run of 68 suites passed 1,266 tests including the [new faults](../tests/test_sanitary.py). One dedicated host fixture skipped. Ran the native delivery and standalone review separately.

This development issue remains on hold. The revision flagged three same-flow relocations. The review identified 37 open observations including 16 proposed ventilation openings, five coil rating questions and adverse comfort. Confirm the overhead transfer near the door, other partitions, fan support, pressure and actual air direction. Four conditioned rooms plus three exhaust-only compartments do not cover the storey. No new blind result or construction approval.

## Test the lower floor against the surveyed site

Checked [Kiva](https://github.com/bigladder/kiva), its [EnergyPlus 25.2 formulation](https://bigladdersoftware.com/epx/docs/25-2/engineering-reference/ground-heat-transfer-calculations-using-kiva.html), the local 25.2.0 dictionary and the tagged [manager](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/HeatBalanceKivaManager.cc) and [foundation solver](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/third_party/kiva/src/libkiva/Foundation.cpp). SHA-256 at that tag was `b97235682efaa74897a1256569c09f6c26bffb55a18fa7a95ad32bba0096cae2` for the manager and `6f19c6c6bef000932f7c12ca18ed97a659322058ca761518ff9e08896a5f5af2` for the solver. The [Kiva license](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/third_party/kiva/LICENSE) hashed to `5e877108285a35c4742eb8fee4366f33be97d6b3384f84bd98f4a3a5bb8fd021`. Kept the numerical engine in EnergyPlus. The [IFC face check](../src/bsa/split_system/ifc_ground.py) reuses BSA's existing mesh and vertical survey. [Layer reduction, model generation and comparison](../src/bsa/roomair/slab.py) are BSA code. No new dependency or third-party source copy.

Ran the [documented sensitivity](workflow/OCCUPIED_ROOMS.md) on the same AccesS development IFC and living room revision. The selected 305 mm core and insulation assembly is 20 mm above the site face. Used 100 mm aggregate insulation from two named layers, an assumed equivalent core, edge and soil. Kept all other inputs fixed. The ground case used 7,191.11 kWh versus 8,092.62 kWh of HVAC electricity and a 5.598 versus 6.314 kW hourly peak. This comparison changes the floor boundary and mass. It gives no saving credit. The west control room fell from 2,662 to 2,583 comfortable hours at the higher air speed. The bedroom fell from 2,092 to 1,995. The threshold stayed at 2,628. Zero occupied unmet hours in the coupled case did not clear either comfort failure.

The first delivery held at a missing coordination action in the report. Added the action and reran `deliver-hvac --revise-from` from the original IFC. Manifest `0d36ab0221bddf5ff9312423ec0aee1693ced30071d75c12a06c870b2bd87988` reopened with 204 ports, 22 traced terminals, 52 airflow cells, seven drains, zero Revit warnings and 2,767 editable entities across eleven DWGs. Inspected the changed plot and three report pages. M-103 differed by one raster pixel at unit channel intensity with a different starting vertex on the same closed outline. The other ten plots matched the previous visual review. [Independent IFC and SQL verification](../benchmarks/independent-hvac/check_ground.py) checked both designs and all three BCF selections against Revit identifiers. The [fault tests](../tests/test_ground_study.py) cover incomplete and overlapping supports, sloped terrain, input changes, material evidence and missing adverse results. Isolated copy passed 1,239 tests in 67 suites with a licensed host fixture skipped. Native review ran separately. This is a four-room development result. Wet extraction, site and product checks and full-storey acceptance remain open.

## Reconcile mode changes against HVAC solver steps

Checked the [EnergyPlus reporting frequencies](https://bigladdersoftware.com/epx/docs/26-2/input-output-reference/input-for-output.html) and the Detailed output in the installed 25.2 engine against the existing hourly startup check. [Coil evidence](../src/bsa/roomair/coil_steps.py), the [independent SQL reader](../benchmarks/independent-hvac/check_coil_steps.py) and [fault tests](../tests/test_coil_steps.py) are original BSA code. The runtime uses the existing EnergyPlus adapter. No additional upstream files or dependencies. [Reproduction and scope](workflow/OCCUPIED_ROOMS.md) include the distinction between a mode change and outputs in the same simulated step.

Reissued the AccesS development IFC with `deliver-hvac --revise-from` and the previous manifest hash. Raised the living room count from three to four. Its outdoor flow went from 28.35 to 33.35 L/s. The prior two pairs fell 56.1 W each below winter duty and changed to FDXM35F9 with RXM35R9. The five other pairs were retained. The independent weather and chart replay, supply and exhaust, detail and schematic readers and `review-room-air` checked the new issue. Reopened manifest `bc47a934381c9c25498de514a9d249efdd5bb49c0a2fb8b226ee8dea0035940c` had 102 physical pairs, 22 traced terminals, 52 flow cells, seven drains, zero open ports, zero assigned but unserved terminal ports and no Revit warnings. Eleven DWGs contained 2,767 editable entities. Inspected nine changed plots and four report pages. M-002 and M-202 matched the prior reviewed plots.

Independent schedule and detailed SQL replays covered both capacity assumptions for both attempts and final delivery. The primary run had 111,151 HVAC steps and 31, 15, 4 and 0 mixed hours by room. No overlapping steps. Preheat at 23.9 °C introduced 173 mixed hours in the bedroom over 111,660 steps. All 173 were reversals in separate steps. The trial failed the mixed-hour guard and comfort requirement. The retained bedroom reached 2,092 of 3,285 hours at 0.20 m/s against 2,628 required. The revised primary HVAC electricity rose from 7,952.56 to 8,092.62 kWh and the hourly peak rose from 6.073 to 6.314 kW. Review remains open on comfort, openings, equipment ratings and site conditions. Isolated regression passed 1,226 tests in 66 suites with one licensed fixture skipped. Native checks ran separately.

## Cold weather capacity and explicit source changes

Reused the SI wet bulb balance and bisection from [PsychroLib](https://github.com/psychrometrics/psychrolib/blob/3066345dc8cf91bf59134147cf917f982c1fce13/src/python/psychrolib/__init__.py) in [physics.py](../src/bsa/field/physics.py). The [manifest](../src/bsa/field/upstream.json) records the revision, original hashes and changes. Preserved the [MIT notice](../src/bsa/field/psy.LICENSE). Checked original SHA-256 `37e08506bdc2e652a77026e7107ece7eaabb1c40997b563b88fe2951385aefdf` and license SHA-256 `3372ab6db04ab898605cd8a4c47eee35e668d14ca05481f00107239be0e3b46e`. Used the [EPW field definitions](https://bigladdersoftware.com/epx/docs/8-2/auxiliary-programs/energyplus-weather-file-epw-data-dictionary.html) for station pressure and dry bulb and dew point. [Weather screening](../src/bsa/split_system/winter_weather.py) is BSA source. Normal delivery needs no extra packages. The [independent reader](../benchmarks/independent-hvac/check_winter_weather.py) uses the original pinned Python file as psychrolib.py in an isolated review environment. Compared all 8,760 hours directly. Maximum wet bulb difference was 0.000491 °C.

On the AccesS development scope the original pair in each living room sector had a 2.54 W shortfall before margin during one operating hour with outdoor dry bulb −8.6 °C. This was colder than the brief. All three exact matches to the −7 °C design dry bulb fell outside the scheduled hours. Exercised the [optional all-hours assumption](workflow/OCCUPIED_ROOMS.md) through `deliver-hvac --revise-from` for comparison. The lower wet bulb of −7.823 °C at the same design dry bulb put each previous pair 5.86 W below the requirement including reserve. Both changed to FDXM35F9 and RXM35R9. The other five pairs and eight ventilation routes stayed in place. Replaying `design-room-air --weather` against that issue retained every choice.

Manifest `6f31b35aed5ab97dc650395fd09f270effa37f594349e45fea7c2029b28b9bbb` reopened with 204 ports, 22 traced terminals, 52 airflow cells, seven drains, zero warnings and 2,767 editable objects on eleven DWGs. Eight changed plots and the winter report pages were visually reviewed. Ran `review-room-air` and the independent winter, detail, schematic, outdoor air and annual checks. All seven pairs covered the steady loss across 1,447 sampled operating hours. The window bound rose from 51.099 to 51.142 dBA. Living room unmet hours fell from 2.33 to 0.08. HVAC energy rose by 34.43 kWh and the peak hourly demand by 0.191 kW. Retain this as a sensitivity case only. The bedroom failed the 0.20 m/s comfort study in both runs. The 65 isolated modules returned 1,219 passes and one licensed host skip.

## Fractional duct diameters on installation plans

Compared the M-0 schedule, M-1 details, M-2 system diagrams and the existing ezdxf and AutoCAD export readers. The [detail writer](../src/bsa/split_system/detail.py) now uses the same millimetre precision for supply and return as the other sheets. The [independent drawing reader](../benchmarks/independent-hvac/check_details.py) resolves multiple physical circuits per IFC room and compares plan cells and diagram labels to the reopened duct identities. BSA source only. Kept the existing host adapters and pinned libraries.

Running `check_details.py ISSUE` on the previous development revision first exposed a vertical dimension with a horizontal round-trip error below 0.000001 mm. Sorting on the drawing grid preserved the original endpoint and text tolerances. The check then rejected M-102 S002 with a 356 mm label on a 355.6 mm duct. The earlier seven-circuit issue with integer diameters passed.

Rebuilt from the AccesS IFC and same brief using `deliver-hvac` without an earlier issue or a siting seed. Manifest `c42b39be99556d59f8c9f1a3d8a2b13d25855ba8159148530e737decdef23604` passed native reopen with 204 connectors, 22 air terminals, seven drains, 52 airflow cells and 2,767 editable objects in eleven DWGs. Reviewed changed plots M-001, M-102, M-201 and M-501. Seven other plots matched the previous reviewed pixels. All seven dimensions and 35 callouts across three installation sheets passed independent replay. The two 355.6 mm branches now agree across all views. The 13 isolated modules returned 346 passes. The bedroom comfort hold remains.

## Split winter capacity and retained installations

Rechecked the heating TC columns of [Daikin EEDEN21B](https://e2e.si/wp-content/uploads/2023/04/RXM-R9_tehnicno-1.pdf#page=29) pp. 29 and 33, charts 4D133740 and 4D133725, and [EEDEN21A](https://api.klimakosar.hu/storage/3600/daikin_perfera_ftxmr_datasheet_eng.pdf#page=47) pp. 47 and 53, charts 3D110080C and 3D110081C. The [selection references](../src/bsa/split_system/rating.py) bind the document SHA-256 and the exact indoor and outdoor models. Checked the [25](https://www.daikin.es/content/dam/MDM/TechnicalDrawings/Split/RXM-R9/FDXM25F9-RXM25R9_capcoolheat_4D133740_EN.pdf) and [35](https://www.daikin.es/content/dam/MDM/TechnicalDrawings/Split/RXM-R9/FDXM35F9-RXM35R9_capcoolheat_4D133725_EN.pdf) standalone drawings and the [PsychroLib](https://github.com/psychrometrics/psychrolib/tree/3066345dc8cf91bf59134147cf917f982c1fce13) wet bulb bound. BSA owns the [interpolation and decision trace](../src/bsa/split_system/winter.py) and [independent PDF and native reader](../benchmarks/independent-hvac/check_winter.py). Only numerical capacity facts for the selected operating window were transcribed. No vendor documents, third-party code or extra runtime added in this change.

On the retired [AccesS](https://doi.org/10.5281/zenodo.18414845) four-room development scope, ran `bsa coordination deliver-hvac` from the IFC with the previous diagram issue and its digest. The room design conditions were 23 °C indoors and −7 °C outdoors, both dry bulb. No coincident wet bulb was supplied. Two nominal 4 kW pairs each fell 361.65 W short of the factored 2,636.65 W requirement even at the favourable chart limit. The new selection uses two FDXM50F9 and RXM50R pairs with 3,302 W each at the reference conditions. Five other pairs stayed in place. The two affected outdoor air routes moved. The seven installed pairs still need a qualified winter duty review.

Manifest `d798eeb820024d01038f249959af73c93f28251c590992b2b02363b5dda69a46` reopened with 204 connectors, 102 pairs, 22 air terminals, 52 verified flow cells, seven drains, zero host warnings and 2,767 editable entities on eleven DWGs. Reviewed all changed plots against the previous issue. The M-102 detail rounded 355.6 mm to 356 mm. The system diagram and plan retained the fractional size. A window head review was added. The independent connector check initially rejected a 0.0000231 L/s unit conversion drift and now checks the actual ports within 0.0001 L/s. The issued plan must equal the catalogue airflow.

Ran `review-room-air`, `check_winter.py ISSUE EEDEN21A.pdf EEDEN21B.pdf`, `check_split_schematic.py`, `check_direct_ventilation.py` and the independent hourly replay. The changed room went from 15.67 to 0.08 unmet hours. HVAC electricity rose from 7,894.97 to 7,952.56 kWh and peak hourly demand from 5.404 to 6.073 kW. The governing sound bound was 51.098 dBA. The bedroom still missed the 0.20 m/s study target with 2,092 of 3,285 occupied hours. Keep the engineering hold and all 26 BCF topics. No blind score. The 64 isolated test modules returned 1,206 passes and one licensed host skip. Live host execution was separate.

## Editable diagrams from reopened split systems

Reviewed the existing [bank schematics](../src/bsa/plant/bank_schematic.py), [pipe trace](../src/bsa/split_system/audit.py), [native document comparison](../src/bsa/_cad/drawing_document.py) and the line, text and polyline writers in [ezdxf](https://github.com/mozman/ezdxf). Installed 1.4.5 `graphicsfactory.py` SHA-256 `aa2a3f9286615be4d74b72a4a0fdb95a348c1a70597ea092fa901040cd6c2b9e`, Manfred Moitzi, MIT. Reused the pinned package, existing BSA page and arrow functions and AutoCAD adapter. The [path register](../src/bsa/split_system/air_paths.py), [schematic layout](../src/bsa/split_system/schematic.py) and [independent reader](../benchmarks/independent-hvac/check_split_schematic.py) are BSA source. No new third-party dependency.

Issued the four-room [AccesS](https://doi.org/10.5281/zenodo.18414845) development revision again through `deliver-hvac`. The first run held at a model-space text coordinate of 472.875 mm read back as 472.8749999999999. Matching the original five-place BSA drawing grid passed all 136 text entities and still rejected a 0.001 mm shift. The next attempt produced two correct diagrams but the multi-page manifest check failed. It now requires one diagram assignment for each circuit and one copy of each assigned sheet.

Final manifest `a67a92f0ef057a3a4fa12ee41421837ec356d772657e24aa40b37d0817081947` reopened with 102 physical pairs, 22 traced terminals, 52 flow cells, seven drains and 2,776 editable AutoCAD objects across eleven sheets. No open ports, assigned zero-flow ports or Revit warnings. Independent replay checked 110 parts, seven loops, 1,015 L/s of recirculation, four dedicated pairs and the refrigerant and drain connections. Inspected both diagrams, M-103 and the report register. The final eleven plots matched the visually checked output. [Regressions](../tests/test_split_schematic.py) include an eight-unit room across two sheets and intentional port, flow, label and manifest failures. A clean copy with the staged source changes passed 1,183 tests in 63 suites. The licensed fixture was skipped and native runs were separate. The room comfort failure and twenty topics remain. See [operating instructions](workflow/OCCUPIED_ROOMS.md#trace-the-issued-room-systems).

## Bind cooling bypass factors to the exact indoor and outdoor pair

Checked the four [near-rating selections](../src/bsa/split_system/rating.py) against both original data books. The retrieved files matched the two pinned SHA-256 values. [EEDEN21B](https://e2e.si/wp-content/uploads/2023/04/RXM-R9_tehnicno-1.pdf) pages 29 and 33 give 0.17 for both ducted units. The upper table on page 33 gives 0.40 for the FCAG35B cassette. That value had been assigned to the FDXM35F9 in error. The lower chart 4D133725 and the separate [Daikin drawing](https://www.daikin.es/content/dam/MDM/TechnicalDrawings/Split/RXM-R9/FDXM35F9-RXM35R9_capcoolheat_4D133725_EN.pdf) agree on 0.17 at 8.7 m³/min. The drawing SHA-256 is `3ae028ffe809ba0d454470b85e38be35edca541c40f0370cf18e90ef8ba490a1`. [EEDEN21A](https://api.klimakosar.hu/storage/3600/daikin_perfera_ftxmr_datasheet_eng.pdf) pages 47 and 53 confirm 0.11 and 0.12 for the two larger pairs.

Moved each factor into the record with the chart ID and airflow. Only the [wet-coil sensitivity](../src/bsa/split_system/coil_state.py) uses this value when direct transfer is supersaturated. Three recent development replays across the two and four room cases gave exactly the stored states. None had used the fallback. Older cases where that particular fallback was active require a fresh run. Kept manufacturer documents external and retained the existing psychrometric port. [Regression](../tests/test_cooling_basis.py) verifies all four bindings and forces the affected branch with a synthetic fan heat input. An isolated source copy passed 92 tests in six suites.

## Check preheat decisions against both hourly coils

Reviewed the [EnergyPlus hourly reporting interface](https://bigladdersoftware.com/epx/docs/25-2/input-output-reference/input-for-output.html), existing [occupied event checks](../src/bsa/roomair/comfort_hours.py) and [annual replay](../src/bsa/roomair/annual.py). Kept EnergyPlus 25.2.0 behind its existing adapter. The [startup comparison](../src/bsa/roomair/startup.py), optional [authorised grid](workflow/OCCUPIED_ROOMS.md) and independent SQL readback are original BSA code. No new third-party source. Hourly thermal totals cannot resolve simultaneous operation or short cycling.

The previous two-room [AccesS](https://doi.org/10.5281/zenodo.18414845) development change moved the west room from five to four people. A 23.9 C startup passed comfort but increased local startup hours with both heating and cooling from 2 to 141. Re-issued that headcount change from the same sealed original and source IFC, this time permitting 0.2 K intermediate steps. Primary mixed hours at 23.2, 23.4, 23.6 and 23.8 C were 2, 13, 52 and 108. Both cooling assumptions rejected every setting above 23.2 C. At the selected 23.2 C the primary comfort count rose from 2,616 to 2,634 of 3,285 hours. The sensitivity reached 2,639. Primary HVAC electricity increased by 15.84 kWh over the failing baseline at the new headcount and fell by 62.17 kWh relative to 23.9 C. Mornings with final-hour heating followed by first occupied cooling rose from 66 to 69. Review the occupancy load step.

Reopened manifest `d0c424823f9835a0c1e480f938f132b940be860f3e78258a8b3edaf1a90fbf35` contained 56 physical pairs, 12 terminals, 28 flow cells, four condensate routes and 1,276 editable entities across five DWGs. No unconnected or assigned zero-flow ports or Revit warnings. Inspected M-001, M-501 and the decision pages. The other three plots matched the prior review. [Ventilation replay](../benchmarks/independent-hvac/check_direct_ventilation.py) retained 60 parts with six updated flow cells. [Independent SQL replay](../benchmarks/independent-hvac/check_schedule.py) checked both capacity assumptions for all six trials and the final installation. [Regressions](../tests/test_startup.py) cover missing evidence, non-finite values, calendar edges, refusal, report changes and setpoint authority. Isolated source copy passed 1,045 tests across 56 suites. One licensed fixture skipped and native runs were separate. Eight topics remain on ratings and openings. This development result does not clear the four-room comfort failure or the release gates.

## Weather hood placement, pressure and window allowance

Reviewed the existing [Acoustic Toolbox](https://github.com/MitchellAcoustics/acoustic-toolbox) and [ISO 9613](https://github.com/PawanGu/iso9613) functions used in [sound.py](../src/bsa/split_system/sound.py). [Provenance](../src/bsa/split_system/upstream.json) retains the upstream paths, revisions, original hashes, modifications and licence references. Reused those ports and the existing duct friction and collision checks. The [axial travel bounds](../src/bsa/split_system/hood_allowance.py), selection, annotations and [independent replay](../benchmarks/independent-hvac/check_direct_ventilation.py) are original BSA work. No additional upstream source or installation.

On the four-room [AccesS development floor](https://doi.org/10.5281/zenodo.18414845), revised the preceding sealed package through `deliver-hvac --revise-from`. Assumed ±20 mm hood travel and allowed one additional 3 m fan offset. Only FVS004, OAVS004, BVS004 and DOAVS004 changed geometry. [Readback](workflow/DIRECT_VENTILATION.md) gave 3.1572 m nominal and at least 3.1172 m between intake and exhaust, at least 2.5935 m to a condenser and at least 7.0307 Pa balancing pressure. The separate reader reconstructed 23 sources and 34 windows, 51.1002 dBA upper bound, eight paths, 88 aperture checks, 139.9506 L/s each way and 265.63 kWh of fan electricity. Platform support and field adjustment need site verification.

Manifest `fbf07eaa5339a79872037d5b7a1a362797daf95f4348b919d459001e1e5c5725` reopened with 102 physical pairs, 22 traced terminals, 52 schedule cells, seven drains and 2,311 editable AutoCAD entities. No open or assigned zero-flow ports or Revit warnings. Checked five plots visually and matched the remaining four to the preceding review. [Regression tests](../tests/test_hood_allowance.py) include nominal passes that fail on travel. Clean source copy across 55 suites gave 1,025 passes with one licensed fixture skipped. Native runs used the development installation separately.

**Engineering hold retained.** Independent hourly replay found the same 7,894.97 kWh, 5.404 kW peak and 63.68% worst occupied comfort. Twenty coordination topics remain. This revision tests field allowance and preservation of the other circuits. It does not qualify for the blind trial.

## Re-select split installations around outdoor air paths

Rechecked BSA's [joint solver](../src/bsa/split_system/joint.py), [wall routes](../src/bsa/plant/bank_exhaust_route.py) and [paper annotations](../src/bsa/plant/bank_annotation.py). The [new room constraint](../src/bsa/split_system/outdoor_fit.py) uses the same [SciPy mixed-integer interface](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.milp.html) to [HiGHS](https://github.com/ERGO-Code/HiGHS). Kept the engine behind the existing SciPy 1.18.1 pin. Installed `optimize/_milp.py` SHA-256 `803785ebcc365d1c04967a267650953da01ed285ee8be1c7a66a9fe3dbf75c3c`. The room filtering, alternative wall bands, wind safeguard and reversible annotation order are BSA code. No additional upstream source or installation.

Used the same [AccesS research testbed](https://doi.org/10.5281/zenodo.18414845), now four occupied rooms and seven split pairs. Compared candidate wall layouts using the preceding development fan assumptions with grille centres 0.36 m inward and outdoor fan centres at 1.30, 1.80, 2.45 or 2.90 m outward. These offsets require site and platform confirmation. The initial bedroom layout left no eligible intake. [Re-selection](workflow/DIRECT_VENTILATION.md) kept two of 64 cooling alternatives and solved the whole floor. A first native run stopped at an obstructed fan label. Reversing annotation order preserved the two dimensions on M-302. A regression on oblique detail clearance was isolated and corrected. The final source reproduced both ventilation drawing documents exactly.

Manifest `5144a1e157dd644b75561bebe0e09d168243839f1aba24eb3fcba92fcccfb04b` returned 204 ports in 102 pairs, 22 paths to equipment, 52 flow cells, seven drains and 2,311 editable AutoCAD entities on nine sheets. No open ports, zero-duty terminals or Revit warnings. Inspected the seven changed plots. The two unchanged installation plots matched earlier visual checks. The [separate reader](../benchmarks/independent-hvac/check_direct_ventilation.py) checked eight outdoor paths, 88 aperture readings, 139.95 L/s in each direction and 265.63 kWh fan energy. The combined window bound was 51.11 dBA. Nearest hood spacing was only 3.1045 m against a nominal 3.1 m minimum.

**Development failure retained.** The [hourly replay](../benchmarks/independent-hvac/check_schedule.py) recovered 7,894.97 kWh HVAC, 5.404 kW peak and 2,092 of 3,285 passing bedroom hours at 0.20 m/s. A rejected preheat trial reached 2,238 against 2,628 required. Seven spaces remain outside this design. Review returned twenty topics across coil ratings, speed sensitivity, wall and lintel checks. A clean source copy passed 1,012 tests across 54 suites with one licensed fixture skipped. [Regressions](../tests/test_outdoor_fit.py) cover adjacent installations, failed retries, unchanged geometry, wind and label clearance. Native reopening ran separately. This case remains outside the blind set.

## Ventilation and equipment changes on the same floor

Compared [IfcDiff](https://github.com/IfcOpenShell/IfcOpenShell/blob/v0.8.0/src/ifcdiff/ifcdiff.py) (Dion Moult, LGPL 3 or later, Git blob `eb480bc12f33f98897f7263463b5699a5f317673`) and the existing BSA installation and programme comparison. A headcount change on the same IFC needs native joint, pressure and schedule evidence. [Ventilation comparison](../src/bsa/split_system/outdoor_change.py) uses the issued services and measurements, the existing Wenta port and the previous sealed issue. The [separate comparison](../benchmarks/independent-hvac/check_direct_ventilation.py) reads native exports, the additive programme and SQL directly. Both are BSA implementations. No new upstream code or runtime was added.

Repeated [the controlled change](workflow/SPLIT_REVISION.md) on the same two rooms of the [AccesS testbed](https://doi.org/10.5281/zenodo.18414845). A west-room reduction from five to four people changed its supply and exhaust from 38.15 to 33.15 L/s each. The previous transmittal digest stayed unchanged. Revised manifest `2f36df333ac477a9f732df552a1026248638deacbc9c5bfb7dbf035f581abcc6` returned 112 ports, 28 flow cells, 12 terminal paths, four drains, zero Revit warnings and 1,276 editable DWG entities. All 60 parts retained their locations and connector geometry. Only the two west grilles and four associated ducts changed displayed volume. Annual ventilation electricity fell from 184.19 to 174.70 kWh. Inspected M-001, M-301, M-501 and the new paired report. Both other plots matched the prior reviewed plots.

On the new brief the west startup adjustment restored 69 passing hours to 2,685 in the primary simulation at the higher assumed speed, with a 78.01 kWh HVAC penalty against the same revised brief without preheat. The independent hourly check returned 5,072.08 kWh and 3.345 kW peak. The east room retained 2,776 hours. Four coil topics and four wall cuts still require review. Replay rejected separate in-memory changes to the previous position and outdoor air duty. [Tests](../tests/test_outdoor_change.py) cover changed fan type, unintended moves, parent identity, drops, schedules, mismatched ducts, openings and report rows. Clean source regression passed 974 tests in 52 suites with one licensed fixture skipped. Licensed native delivery ran separately. These are development results.

## Physical ventilation for rooms served by splits

Reviewed [Wenta fan calculation](https://github.com/ModelTok/wenta/blob/3e2e2577d6b042c53883f2fe3b8214dddae78ac9/csharp/Wenta.Core/Fan.cs) by Bartłomiej Tokarzewski (MIT, Git blob `2ce1505f8cfc0a66ce255ff0049966e4849d94a8`) against [the attributed Python port, file hashes and changes](../src/bsa/plant/wenta.json). Reused its pressure interpolation, path checks and power calculation along with BSA's controlled exhaust routing, filter allowance, BIMCraft checks, facade sound and native air authoring. [EnergyPlus 25.2 airflow documentation](https://bigladdersoftware.com/epx/docs/25-2/input-output-reference/group-airflow.html) defines the balanced zone model. The project supplies pressure, efficiency, fan curves, clearances and sound power. No additional external source or runtime was required. These [design](../src/bsa/split_system/outdoor_air.py) and [drawing checks](../src/bsa/split_system/outdoor_sheets.py) are BSA code.

Used [the public AccesS research testbed](https://doi.org/10.5281/zenodo.18414845) by Bezas and colleagues under CC BY 4.0, again limited to two ground-floor control rooms. The [fan input](../benchmarks/independent-hvac/direct-ventilation.json) is a development assumption. An initial coincident cut left a sliver at the IFC face. BSA now carries the cutter 1 mm beyond each face along the wall normal and keeps clear dimensions unchanged. A second run caught an absent report action for proposed openings. Both stopped before handoff. Repeated [the full workflow](workflow/DIRECT_VENTILATION.md) from IFC with the corrections. Manifest `2e2e200a0513d7e9a2ec5df2d31853b3ec7bb514172c86aeed425e3ebf418999` covers 112 reopened ports, 56 physical pairs, 12 paths to equipment, 28 flow cells, four drains and 1,274 editable entities across five AutoCAD sheets. No open ports, zero-duty terminals or Revit warnings. Inspected M-001, M-301 and the ventilation report. All three remaining plots matched the earlier reviewed plots pixel for pixel.

The [separate reader](../benchmarks/independent-hvac/check_direct_ventilation.py) recovered four directed outdoor paths and checked 44 wall probes, pressure calculations, DWG schedules, report rows and 8,760 hourly flow and fan readings per zone. Both directions totalled 97.045 L/s. Minimum pressure remaining after loading and reserve was 4.51 Pa. Simulated ventilation fans used 184.19 kWh over 4,745 enabled hours, already counted in HVAC. Condensers alone reached 47.23 dBA. Adding the ventilation fans and hoods gave a window bound of 50.02 dBA. Four coil rating and four penetration topics remain open. Nine spaces were excluded. [Regression tests](../tests/test_direct_ventilation.py) include pressure, openings, separation, alternative search and annual meter failures. A clean source copy passed 963 tests in 51 suites with one licensed fixture skipped. The native run was separate. No blind, site or construction claim.

## Checking the operating programme of a retained installation

Reviewed [IfcDiff](https://github.com/IfcOpenShell/IfcOpenShell/blob/v0.8.0/src/ifcdiff/ifcdiff.py) by Dion Moult (LGPL 3 or later, Git blob `eb480bc12f33f98897f7263463b5699a5f317673`) and BSA's [physical comparison](../src/bsa/split_system/revision.py). The input IFC can be identical while use, ventilation and controls change. [Room operation comparison](../src/bsa/split_system/operation_change.py) uses the two issue records, thermal room mapping, native survey and annual simulations. It reports physical changes separately from programme and thermostat changes. This is BSA code. No upstream source, product data or runtime was added.

Repeated the preceding two-room [development change](https://doi.org/10.5281/zenodo.18414845) using [the formal revision commands](workflow/SPLIT_REVISION.md). The first transmittal stayed byte-identical. Revised manifest `8773b0d028462a4ce01c544198556134c3000f6e97fef1c862e8396859b97d80` retained both physical layouts and identified only the west room in each operating change list. On the primary model the east room kept 2,776 passing hours at the governing speed. The revised west room recorded 2,685 against 2,637 before the programme change. Occupied unmet time fell from 14.50 to 10.58 h. The two runs have different internal gains and outdoor duties.

Reopened 80 ports, eight air paths, 16 native flow cells, four drains and 1,006 editable AutoCAD entities. Inspected the new M-001 thermostat rows and the paired operating review page. The other three plots matched the earlier visually reviewed versions pixel for pixel. Recomputed the paired record, then confirmed that changing the purported prior headcount in memory failed replay. The separate hourly check again found 5,072.08 kWh HVAC and 3.345 kW peak. All four coil topics remained open. [Tests](../tests/test_operation_change.py) cover distinct change types, omitted cells, stale evidence, retained circuits, older plots and report drift. A clean source copy passed 915 tests in 48 suites with one licensed fixture skipped. Native delivery ran separately. This scoped result carries no blind or construction approval.

## Scheduled cold and warm failures and morning preheat

Compared the [EnergyPlus thermostat schedule fields](https://bigladdersoftware.com/epx/docs/25-2/input-output-reference/group-hvac-templates.html#field-heating-setpoint-schedule-name), BSA's [existing attributed PMV implementation](../src/bsa/roomair/upstream.json), split sizing and the shared-air startup controller. BSA now [classifies failed occupied hours](../src/bsa/roomair/comfort_hours.py) using the actual coincident air and radiant temperatures, RH and coil operation. The [preheat study](../src/bsa/roomair/preheat.py) covers temperature authority, schedule constraints, peak duty and comparison against electricity and comfort limits. Original BSA code using the pinned simulator. No additional external source or runtime.

Reran the same four-room [AccesS development case](https://doi.org/10.5281/zenodo.18414845) from IFC with `deliver-hvac`, the fixed COP calculation and a bounded 05:00 to 08:00 trial at 23.9 C. The bedroom had 1,193 cold hours at the higher test speed. Mean radiant temperature was below air temperature in 1,032 of these hours. Heating occurred in 742 and cooling in 289. These are hourly observations and cannot establish causation. The primary trial gained 146 passing hours at a cost of 27.53 kWh and an additional peak of 0.054 kW. Both rating assumptions still failed. The issued room and schedule retained 23 C heating and 24 C cooling. The report disclosed the rejected trial.

Package `67a78b6cd2276ef0aa86ff2e06cdf69c653d7120e7cfc66526fd11d7d7d641b5` reopened with 140 ports, 14 paths, seven drains, 28 flow cells and 1,771 editable entities. Inspected both changed plots and all three diagnostic pages. The other five plots matched the reviewed equivalents pixel for pixel. `review-room-air` returned twelve topics. The cold-hour topic bound three actual Revit identifiers, for the indoor unit and both terminals. [Independent SQL and PMV replay](../benchmarks/independent-hvac/check_schedule.py) confirmed the event counts, states and worst valid hour in the issued models. [Regression tests](../tests/test_preheat.py) include missing observations, warm-only responses, schedule overlap, equipment sizing, approval, demand veto and report changes. A clean source copy passed 904 tests in 47 suites with one gated fixture skipped. The licensed job used the hosts directly.

Also ran the two control rooms on that floor through first delivery and a new brief with one fewer person in the west room. Both used `deliver-hvac` on the original IFC. The change used `--revise-from` and a pinned first manifest. Proposed west outdoor air fell from 38.15 to 33.15 L/s. Before corrective action the primary calculation fell from 2,637 to 2,616 passing hours at the higher speed, below 2,628 required. West-only preheat restored 2,685 hours. The rating sensitivity improved from 2,618 to 2,687 hours. The east room kept its passing counts and occupied unmet time. Primary additional electricity was 78.01 kWh with a 0.0954 kW peak increase against development limits of 80 kWh and 0.1 kW. The independent checker reproduced the trials, unchanged occupied settings, revised duty, 5,072.08 kWh of final HVAC electricity and 3.345 kW coincident peak.

First and revised manifests were `dcc01e03fcbc1ad22ee699fb099461726d9eea0c10bcb64a90c9f7ec93a98d56` and `55fe4181f55bfae057e73b5e8684eb27ecf780c1dab6a2016f5d459de9a20a86`. Both reopened with 80 connected ports, eight paths, 16 flow cells, four drains, no Revit warnings and 1,004 editable entities in four DWGs. Inspected the initial plots, changed M-001 and M-501, control decision and startup pages. Installation plots were pixel-identical. The proposed times and temperature survived RVT and AutoCAD readback. Both reviews retained four coil range topics. Existing ventilation, product capabilities, outdoor conditions and local air movement still need confirmation. These scoped development checks excluded nine other spaces and do not count toward blind acceptance.

## Monthly electricity at fixed effective COP and separate DX meters

Reviewed the [EnergyPlus 25.2 coil definitions](https://bigladdersoftware.com/epx/docs/25-2/input-output-reference/group-heating-and-cooling-coils.html) and [DX reporting code](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/DXCoils.cc#L14449-L14504). Simplified [BSA shared-air end-use accounting](../src/bsa/plant/bank_annual.py) into a common [electricity calculation](../src/bsa/roomair/electricity.py). Applied the same fan and thermal boundaries to split cases. This comparison uses effective COPs imposed by the brief. The EnergyPlus curve outputs and end-use meters remain available. No additional upstream source, licensed data or external production dependency.

Reran the previous [development IFC](https://doi.org/10.5281/zenodo.18414845) and timed brief using `deliver-hvac` with `simulation.electricity_basis` as in [the split instructions](workflow/OCCUPIED_ROOMS.md). Checked hourly coil output, outdoor and room fans, electricity, peak hour, monthly totals and comfort with the [read-only checker](../benchmarks/independent-hvac/check_schedule.py). Effective heating and cooling COPs of 2.75 and 3.0 gave 7,894.97 kWh of HVAC electricity and 16,016.43 kWh overall. The first coincident HVAC peak was 5.404 kW at hour 534. The DX HVAC sensitivity was 10,796.16 kWh. The near-rating case required 7,810.29 kWh of HVAC electricity on the fixed basis. The same bedroom failed the second speed test. No site performance or design improvement inferred from the accounting change.

The package `a1cda8bc324a223a118d12c8ae7f4f6f0251bfbf41b50159c865e3d527a2afde` reopened with 140 ports, 14 traced paths, seven drains, 28 flow cells and no Revit warnings. All seven reopened plots matched the preceding visually checked drawings pixel for pixel. Inspected the revised report overview, comparison and schedules. [Electricity regressions](../tests/test_split_electricity.py) cover noncoincident loads, first peak hour, mixed input methods, resistance heat, corrupt evidence and missing authority. A clean source copy passed 889 tests across 46 suites with one gated Revit fixture skipped. The native delivery job ran outside that suite.

## Scheduled room heat pumps and occupied unmet time

Checked the [EnergyPlus template](https://bigladdersoftware.com/epx/docs/25-2/input-output-reference/group-hvac-templates.html), [balanced outdoor air](https://bigladdersoftware.com/epx/docs/25-2/input-output-reference/group-airflow.html), [unit availability implementation](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/UnitarySystem.cc#L11550-L11553) and BSA shared-air controls. Shared and split writers now use the same [local schedule builder](../src/bsa/roomair/program.py). [Hourly checks](../src/bsa/roomair/operation.py) are BSA code. No new third-party source or production dependency. The standalone [comparison replay](../benchmarks/independent-hvac/check_schedule.py) uses the existing pythermalcomfort 4.8.1 checker, separate from the production calculation.

Used the preceding [AccesS development IFC](https://doi.org/10.5281/zenodo.18414845) with four selected rooms and seven circuits. Kept the changed headcount, heating at 23 C, cooling at 24 C and glazing SHGC at 0.35. Used 12 zone steps per hour. Running 05:00 to 18:00 and occupied 08:00 to 17:00 gave 4,745 available hours and 3,285 occupied hours. No simulated ventilation, recirculation fan or coil output in 4,015 disabled hours. The independent reviewer found a maximum of 15.67 occupied unmet hours. The bedroom met the combined comfort criteria in 2,892 and 2,092 hours at 0.10 and 0.20 m/s. This room failed the second test despite zero occupied setpoint deviations. The two speeds must be checked separately.

Run `python benchmarks/independent-hvac/check_schedule.py ISSUED` in the [checker environment](../benchmarks/independent-hvac/README.md). This read-only study checks both primary and near-rating SQL for the stated conditions and uses explicit occupancy overrides from the development brief. The fixed effective COP calculation gives 7,894.97 kWh HVAC electricity and a 5.404 kW hourly peak for the primary case. The EnergyPlus equipment curves give 10,796.16 kWh. Do not claim a saving by switching methods.

The first issue failed to package because the room status overwrote the Revit process exit code. Preserved the failure. Separated both values and repeated `deliver-hvac` from the IFC. Package `cbb522816f21e1427c18c20794d258cc8e3748765e522ad7c2c4f18cc0199577` reopened with 140 ports, 14 traced paths, 28 flow cells, seven drains, zero host warnings and 1,762 editable entities in seven DWGs. Reviewed changed plots and confirmed two installation plots matched reviewed images. M-002 showed 63.7% and CHK. `review-room-air` retained twelve coordination topics. The separate checker reproduced the bedroom failure. [Clock, energy and status regressions](../tests/test_room_program.py) ran in a clean source copy with 681 passing tests in 43 suites and one gated Revit test skipped. Both jobs used the licensed hosts separately. The study does not establish full-floor ventilation or field performance.

## Room-specific heating and conditional solar control

Compared the [simple glazing input](https://bigladdersoftware.com/epx/docs/25-2/input-output-reference/group-surface-construction-elements.html) with the [EnergyPlus 25.2 material implementation](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/Material.cc#L3072-L3212), existing BSA solar refinement and thermostat trials. [Room selection and evidence checks](../src/bsa/roomair/zoned_control.py) are original BSA work. The large engine remains external. No additional upstream code or library. Changing the specified whole-window SHGC is a study option requiring explicit authority. Inputs retain U-value, visible transmittance and the original peak sizing basis. A product and daylight review remains necessary.

Reran the CC BY 4.0 [AccesS development IFC, Bezas et al.](https://doi.org/10.5281/zenodo.18414845) through `deliver-hvac --revise-from` with the preceding four-unit issue and the seven-unit load case below. All three common heating adjustments failed. The mixed trial kept primary heat at 23 C except for one 23.3 C room and proposed SHGC 0.28 in one room with unmet cooling, down from 0.35. The latter gained 198 hours of near-rating comfort at 0.10 m/s, from 2,615 to 2,813 of 3,285. The bedroom gained 91 primary hours at 0.20 m/s, from 2,541 to 2,632. All four rooms met both speed tests in both calculations. Primary annual electricity increased by 63.00 kWh to 19,913.02. Near-rating electricity increased by 66.31 kWh to 19,836.23. These are development estimates with extended plant availability. Keep fixed envelope and thermostat conditions in any comparison that requires them.

The delivered package `9134f037e968f871eb5dc1241041b836992c3df0ad5968f8841879ce1f26b411` reopened with 140 ports, 14 paths, 28 flow cells, seven drains and no host warnings. AutoCAD reopened seven drawings containing 1,770 editable entities. Checked both changed plan schedules, service sections and the report. Three installation plots matched the previously inspected plots pixel for pixel. Independent readback via `review-room-air` retained eleven coordination topics. Coil data, the facade proposal, openings, wind and site evidence still hold approval. [Regressions](../tests/test_zoned_control.py) and related tests in a clean source copy passed 667 tests across 43 suites with one gated fixture skipped.

## Multiple paired units sharing a room

Reviewed [EnergyPlus 25.2 zone dispatch](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/ZoneEquipmentManager.cc#L4512-L4589), [Shapely affine transforms](https://github.com/shapely/shapely/blob/main/shapely/affinity.py) and the existing BSA terminal, fan, receiver and partition models. [Parallel service](../src/bsa/split_system/parallel.py) uses original BSA code for equal-area allocation, simultaneous matched duty and room-to-circuit reconciliation. The external EnergyPlus template receives one equivalent unit per mixed room. Independent sequencing remains outside this approximation. The sheet grouper reuses the [attributed Hilbert ordering](../src/bsa/split_system/upstream.json). No additional runtime, upstream code or manufacturer material copied.

The development input was the previously used [AccesS model by Bezas and colleagues](https://doi.org/10.5281/zenodo.18414845), CC BY 4.0. Four selected rooms and seven excluded rooms. Changed one room from six to nine people and enabled up to two matched pairs. Ran `deliver-hvac` from the IFC and the [scoped brief](workflow/OCCUPIED_ROOMS.md). The supply count rose from four to seven. Revit retained four rooms. Both control rooms and the living area received two systems each. The report, room comments and thermal zones retained 19 people and 139.95 L/s of separate ventilation. Worst low loaded coverage reached 85.2% across the seven sectors. The resulting window sound bound rose from 46.64 to 49.56 dBA. Four 8,760-hour simulations retained 149.835 square metres. Primary electricity rose from 19,606.16 to 19,850.02 kWh with the changed load, equipment and controls.

The first fresh issue reopened with 140 ports, 70 physical pairs, 14 air paths, 28 flow cells and seven drain routes. A revision from the four-unit package kept the bedroom installation. Uniform heating alternatives failed the comfort or energy gates. The first revision packaging attempt saw inconsistent imports while code was changing. Retained the failed work folder. A fresh `package-hvac`, `reopen-hvac` and `review-room-air` verified the unchanged revision output. Seven drawings with 1,769 editable entities were visually inspected. Checked the two overview schedules, three installation plans and two service sections. All four annual cases and 112 plotted duty and comfort cells replayed. Twelve topics remained, including seven coil warnings, two interior penetrations, two window heads and one comfort sensitivity. Bedroom comfort regressed despite unchanged hardware. Keep the previous package and withhold approval. Field performance, complete floor coverage and blind comparison remain open.

The [multi-circuit regressions](../tests/test_parallel_service.py) include rotated and disconnected geometry, uneven flows, stale membership and plotted-cell substitutions. A clean source copy passed 657 tests across 45 suites including real MCP clients. One separately gated Revit fixture was skipped. The two native jobs above used licensed hosts outside the test suite.

## Separate filter coverage from nominal reach and capacity

Checked the existing Titus references, [fan curves](../src/bsa/split_system/performance.py) and [EnergyPlus uniform loading](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/ZoneEquipmentManager.cc#L4512-L4589). The engine dispatches equipment against available duty. For preselection, [BSA capacity checks](../src/bsa/roomair/capacity.py) test total, sensible, latent and heating demand separately, including the selection margin. [Filter review](../src/bsa/split_system/distribution.py) reuses the BSA sight grid and the pinned pressure and diffuser interpolators. No upstream code, manufacturer document or new engine imported.

Replaying the preceding four-room IFC issue through `review-room-air` raised one additional topic at S001. With 20 mm set-out tolerance, minimum coverage was 82.7% at high speed, 80.2% with filter loading and 63.3% at low speed with filter loading. On `deliver-hvac --revise-from` the control study kept all four installations and adjusted only the fourth heating setpoint. Primary electricity rose from 19,572.83 to 19,606.16 kWh. Four rooms met the occupied comfort tests at both assumed air speeds. Local air movement remains unmeasured. Review returned eleven open topics after revision, including three low fan checks and the loaded filter.

Inspected the new overview and two installation plots. The service plot rendered identically to the previous reviewed sheet. Four DWGs reopened with 324, 215, 216 and 272 editable entities. Both Revit captures matched, including 80 ports and 16 flow cells. Checked the new overview cells and the report summary, coverage, revision and control schedules. A separate `survey-ifc-air` order raised occupancy from 16 to 19. The largest single pair lacked 106.83 W sensible capacity despite meeting the total. The capacity screen retained the hold. The [regressions](../tests/test_air_distribution.py) ran in an isolated 40-suite set with 614 passes and one gated Revit fixture skipped. Development evidence only.

## A proposed line set through one selected neighbouring room

Compared the existing IFC opening and envelope reader, the [BIMCraft clash port](../src/bsa/spatial_review/upstream.json), [Shapely affine transforms](https://github.com/shapely/shapely/blob/main/shapely/affinity.py), the shared-air wall reader and [Revit solid probes](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/8e04f956-b262-7f3e-59cb-d2c02c2769d7.htm). Retained the [textalloc port](../src/bsa/_cad/textalloc/upstream.json) for congested plans. Service sections have one known alternate position under each unit. [BSA's preflight](../src/bsa/split_system/labels.py) measures the label box and checks the alternate against the figure. [Transit planning](../src/bsa/split_system/transit.py), the rectangular opening probes and checks on the three pipe axes are BSA code. No new runtime, host code or third-party source was copied.

Used the [documented inputs](workflow/OCCUPIED_ROOMS.md) on the retired research testbed. The living room had zero direct axes and 39 through the permitted use. The joint search rejected 5,594 pairs of conflicting options. Its selected 11.35 m line set shares the crossing with a 10.02 m horizontal drain run falling 120.24 mm. The first `deliver-hvac` stopped on a 0.315 mm tag clearance on M-501. After the general preflight change the same IFC and brief regenerated all four rooms without a project script. The opening measured 430 by 355.48 mm and the wall 82 mm at both sides, head and sill. Both models reopened. The second delivery confirmed 40 physical pairs, eight paths to equipment, 16 airflow cells and zero open ports, assigned zero-flow terminals or warnings. The four AutoCAD reopen counts were 314, 215, 216 and 272 editable entities. Inspected the four plots and performance, opening, pipe, BCF and drawing index pages. The first issue was retained on hold.

The `review-room-air` replay returned eleven BCF topics including the new opening, which links C001, L001 and G001. Four annual runs completed. Three rooms met both assumed comfort cases. The living room also missed the 82% grid target at higher filter resistance. Seven other spaces, separate ventilation, structure, fire stops, access and drainage beyond the air breaks remain outside verification. No blind credit. [Fault tests](../tests/test_adjacent_service.py) cover rotated geometry, forbidden crossings, wrong probes, missing lines, obstruction, competing reservations and tag clearance.

The isolated 39-suite run passed 602 tests. The remaining gated test for adjoining rooms passed separately in licensed Revit. Checked host exit after the test.

## Match annual diagnostics and window head holds to the reopened installation

Rechecked the [Text2BIM component reader](https://github.com/dcy0577/Text2BIM/blob/b71b83d0d6640e7dfe7af3fda17b40fb3cfd70dc/tool_agent/solibri_checker.py) against the [existing MIT ports and hashes](../src/bsa/spatial_review/upstream.json). Reused its viewpoint mapping and DDC pattern grouping. BSA's [reviewer](../src/bsa/spatial_review/review.py) binds proposed window cuts to the three reopened pipes and coil diagnostics to the indoor and outdoor pair. It checks EnergyPlus diagnostic files against completion records and replays the cooling sensitivity from the installed duties. No new upstream code or runtime.

On the retired three-room development scope, `coordination deliver-hvac --revise-from` kept the other rooms at 23 °C. The lowest-energy passing heating trial at 23.3 °C raised occupied hours meeting both comfort targets at assumed 0.2 m/s from 2,541 to 2,632 of 3,285. The second cooling basis gave 2,565 to 2,652 hours. Primary model electricity rose from 14,257.98 to 14,291.32 kWh. Revit reopened 60 ports and 12 flow cells without warnings. AutoCAD reopened 277, 287 and 213 editable entities on the three sheets. Inspected all three plots and the review, revision and control tables. `review-room-air` with the original IFC returned eight issues before and seven after. Two coil ratings, two low-speed reach checks, two fan ranges and one window head remain open. Actual air movement and thermostat resolution require field evidence. [Regression cases](../tests/test_spatial_review.py) ran with 566 checks passing and one separate native fixture skipped. This scope excludes eight spaces and has no blind score.

## Window head clearance and cooling coil inlet conditions

The [survey](../src/bsa/split_system/window_heads.py) uses the existing ifc2plan opening resolution, IfcOpenShell 0.8.5 meshes, Shapely 2.2.0 and the [BIMCraft clash port](../src/bsa/spatial_review/bimcraft.py). Checked [IfcOpeningElement](https://ifc43-docs.standards.buildingsmart.org/IFC/RELEASE/IFC4x3/HTML/lexical/IfcOpeningElement.htm), the [plan index](https://shapely.readthedocs.io/en/stable/strtree.html) and [clash.rs](https://github.com/IPedrax/BIMCraft/blob/48cc95101ee094155d4e583c9d4a652ff0b69f2d/crates/core/src/clash.rs). BSA checks vertical overlap separately. A window requires its own opening, a constant-section host and a stated study clearance. Door and uncertain sections remain excluded. Exclusion prisms can overstate the extents of sloping, stepped or perforated bodies. Services, movement and concealed structure require separate review.

Adapted three further SI functions from [PsychroLib](https://github.com/psychrometrics/psychrolib/blob/3066345dc8cf91bf59134147cf917f982c1fce13/src/python/psychrolib/__init__.py) into [physics.py](../src/bsa/field/physics.py) for specific volume, humidity ratio and dry bulb. Rechecked the [source hashes and changes](../src/bsa/field/upstream.json) and [MIT notice](../src/bsa/field/psy.LICENSE). BSA owns the [coil state check](../src/bsa/split_system/coil_state.py). Reviewed the EnergyPlus 25.2 [inlet constants](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/DXCoils.hh#L68-L70), [CalcCBF](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/DXCoils.cc#L11303-L11328) and [bypass relation](https://bigladdersoftware.com/epx/docs/25-2/engineering-reference/coils.html). EnergyPlus remains an external engine. Matched cooling bypass factors to the four pair IDs and airflows on [EEDEN21B pages 29 and 33](https://e2e.si/wp-content/uploads/2023/04/RXM-R9_tehnicno-1.pdf#page=29) and [EEDEN21A pages 47 and 53](https://api.klimakosar.hu/storage/3600/daikin_perfera_ftxmr_datasheet_eng.pdf#page=53). Revalidated both document hashes against [rating.py](../src/bsa/split_system/rating.py). No vendor PDF, project geometry or engine source added.

Development replay used the [retired research testbed](../benchmarks/independent-hvac/REPEAT.md) through `survey-ifc-air`. On the four selected rooms the 50 mm and 5 degree search retained 237 candidate bedroom axes. A shading device blocked all three living room axes and twelve in another room. Checked the shading mesh at the pipe elevation. The full scope remained held. The increased headcount also failed sensible capacity. Neither failure was removed from the four-room record.

A separate three-room `deliver-hvac` exercise retained the two control rooms and bedroom, assuming external balanced ventilation. The first annual sensitivity stopped on an EnergyPlus severe diagnostic despite zero process exit. At 267 L/s the outlet and dew point were 12.40 and 12.79 C. With the same IFC, brief, plan and reopened design measurements, the bypass sensitivity changed gross SHR from 0.7426 to 0.6913. The independent PsychroLib balance moved from a negative margin of 0.37 K to a positive 1.26 K. All four simulations covered 8760 hours. The primary and sensitivity HVAC electricity were 8549.36 and 8533.40 kWh respectively. Two primary airflow-to-capacity warnings and one sensitivity warning remain. Only two rooms passed comfort at both speeds. Two low-speed reach reviews remain.

Revit 2027 reopened the editable model with 60 ports, 30 physical pairs, six traced terminals, twelve matching schedule cells, three condensate paths, zero open or assigned-but-zero terminal ports and no host warnings. AutoCAD 2027 reopened M-001, M-101 and M-501 with 273, 287 and 213 editable entities. Inspected all three plots and the key pages of the 24-page report. The service sheet and report showed 26.4 mm above the bedroom opening with a 20 mm study assumption and lintel review outstanding. PDF PageMode warnings remained. The dedicated Revit jobs exited. The isolated suite passed 555 tests with the separate licensed routed-air test skipped. See [window checks](../tests/test_window_heads.py), [coil checks](../tests/test_cooling_basis.py) and [workflow](workflow/OCCUPIED_ROOMS.md). This is partial development evidence with no field, release or blind credit.

## Thermal perimeter and opening conflicts

Checked buildingSMART's [connection surface definition](https://ifc43-docs.standards.buildingsmart.org/IFC/RELEASE/IFC4x3/HTML/lexical/IfcConnectionSurfaceGeometry.htm) and [linear extrusion](https://ifc43-docs.standards.buildingsmart.org/IFC/RELEASE/IFC4x3/HTML/lexical/IfcSurfaceOfLinearExtrusion.htm), the BSA [ifc2plan adaptations](../src/bsa/split_system/upstream.json) and IfcOpenShell 0.8.5's placement and decomposition utilities. Inspected `util/placement.py` (SHA-256 `9b04f436797a7de08ff27a97c10bcae91f025142ca18a0279daad0870563590b`) and `util/element.py` (`938f3fb4dc803f79c5b1102884e2ef140f1c91f4420e78dfcefe2d0e2a919243`). Use the installed geometry library for transforms and product relationships. BSA owns the new [surface coverage checks](../src/bsa/split_system/ifc_connections.py) and [thermal allocation](../src/bsa/split_system/ifc_apertures.py). No upstream code, standards text or model data was copied.

Replayed the [retired research testbed](../benchmarks/independent-hvac/REPEAT.md) using `survey-ifc-air` with the original IFC and two project briefs. A study assumption treats one internal virtual boundary as adiabatic and assigns the whole glazed door opening to the transmitting area as an upper bound. One duplicate window was assigned to the room contacting its actual opening. On the four occupied rooms the change from 16 to 19 people increased design outdoor air from 124.951 to 139.951 L/s and cooling from 12.866 to 13.557 kW thermal before reserve. Three unchanged room duties matched exactly. The current direct mounting option still held two rooms and the revised single-unit capacity check failed. This was an occupancy and load replay without an installation or approval. [Regression tests](../tests/test_ifc_connections.py) cover the coordinate transformation, virtual and physical contacts, missing walls, conflicting exposure, duplicate openings and fractions.

## Room sections on a rotated IFC

Compared the [existing ifc2plan adaptation and source hashes](../src/bsa/split_system/upstream.json), [section cuts](../src/bsa/split_system/ifc_section.py), wall contacts and [vertical survey](../src/bsa/split_system/ifc_vertical.py). Separate roundings after rotation can displace the seam between surfaces with different vertex spacing. The [enclosure survey](../src/bsa/split_system/ifc_enclosures.py) resolves contacts and cover in the original world grid and rotates the completed geometry once. The change uses existing dependencies and BSA code. No upstream file or model was added.

Replayed the original housing IFC from the [closed repeat](../benchmarks/independent-hvac/REPEAT.md) with `survey-ifc-air`. Checked both enclosure plots. Vertical evidence improved from six to eight of twelve cells. The two corrected profiles now have four wall contacts each and remain on hold for unfilled openings. Four other partial slabs, 24 section observations and three cells awaiting use remain. [Frame tests](../tests/test_ifc_enclosures.py) include an actual narrow loss of soffit cover. This is a development geometry result only.

## Overhead service exclusions on a routed issue

Compared the pinned [pyRevit geometry helpers](https://github.com/pyrevitlabs/pyRevit/blob/960e6d827d8ffe9a1955a860bcadc89b128e0f17/pyrevitlib/pyrevit/revit/db/create.py), the existing room extrusion adapter, the BSA section search and the [DirectShape API](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/de35fe1d-a1e4-b003-ff87-66978f6a19f0.htm). BSA uses the existing host integration with [name validation](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/68b151b1-b170-f351-914a-5aa09ecdb1af.htm) and controlled room identifiers. The source note stays separate from the object name. No additional upstream code, case files or dependencies were imported.

The [room exclusion module](../src/bsa/plant/ceiling_reserve.py) checks every intersecting air service including crossing trunks, independently of which room the terminal serves. [Use and scope](workflow/ROUTED_AIR.md#reserve-overhead-space-in-a-room). The [controlled regression](../tests/test_routed_air.py) reduced a blocked 200 mm crossing to 160 mm after a 150 mm overhead change and retained the required 12 Pa reserve. The [separate replay](../benchmarks/independent-hvac/check_routed_air.py) rejected an oversized main, a stale drawing cell and a stale report field.

A four-room development run on the previously used KIT office IFC went through `bsa_author_air_network` and a separate `bsa_reopen_hvac` after each issue. The order moved one terminal 120 mm east and 100 mm north, raised its duty from 432 to 540 m³/h and reserved the top 150 mm of room 202 from an assumed soffit at +5.700 m. The two returns changed from 192 and 240 to 270 m³/h each. Both supply and return changed from 1,800 to 1,908 m³/h. The Revit solid measured 3.828 m³. The [independent change check](../benchmarks/independent-hvac/check_routed_change.py) measured the smallest gap of 25 mm at JE012A among 14 services, against a 20 mm study requirement. Both RVTs had 46 connected pairs, nine terminal paths, 29 matched flow cells and zero warnings or open ports. All nine AutoCAD sheets reopened. The plot review included the changed 1:50 plan, branch lengths, pipe, duct, fan and ceiling schedules. The seven-page revision report retained the design assumptions. The fan settings use study curves. This test provides no field measurements or annual energy result and has no role in blind scoring.

The companion run retained the original cabinet heights and used the same terminal duty and horizontal displacement without the ceiling order. Both fans moved from C1 to C2. The loaded supply point was 48.83 Pa and 52.82 W, the loaded return point 50.31 Pa and 54.42 W. A second capture of each RVT again matched all 29 scheduled airflow values and traced all nine terminals. The eight DWGs were reopened and their plots inspected. Fan selection was recalculated for each network.

## Check the visible airflow in Revit

Compared the pinned [pyRevit parameter and mark queries](https://github.com/pyrevitlabs/pyRevit/blob/960e6d827d8ffe9a1955a860bcadc89b128e0f17/pyrevitlib/pyrevit/revit/db/query.py#L258-L291) with BSA's standalone [schedule reader](../src/bsa/_bim/_air_tables.py). An itemized cell can use a [field format override](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/c0f20eb6-3e5e-11b3-458c-f38acbe2cddd.htm). Reading the mark and stored parameter alone leaves the visible cell unchecked. Retained the existing licensed host adapter. No pyRevit library, Autodesk source or new runtime was imported.

The [BSA flow check](../src/bsa/plant/air_readback.py) compares the element display and the cell separately with the numeric duty. It uses the observed decimal symbol, step and unit conversion for each. The same comparison runs on initial issue, [changes](../src/bsa/plant/air_tables.py) and independent [standalone readback](workflow/COORDINATION_TOOLS.md#visible-airflow). The [tests](../tests/test_air_tables.py) include two identical stale displays, grouped numbers, an overridden column, hidden units, zero and duplicate rows. The isolated 20-suite run passed 656 tests and skipped four requiring Revit or private native inputs. Replaying three prior KIT office captures matched 78 of 78 cells. Replacing both visible values of one 120 L/s outlet with 75 L/s in each in-memory copy raised three findings. Those earlier captures had explicit unit strings. This replay did not execute the new host format reader or modify any RVT.

## Multiple air returns on a room revision

Ported the proportional adjustment and fixed return exclusion from [EquipConfiguration::calcReturnFlows in EnergyPlus version 25.2.0](https://github.com/NatLabRockies/EnergyPlus/blob/cf7368216c73c43181e057fa33b479c4e0c86df0/src/EnergyPlus/DataZoneEquipment.cc#L2305-L2476). The [BSA module](../src/bsa/plant/return_balance.py) ships with the [full redistribution terms and attribution](../src/bsa/plant/return_balance.LICENSE) and the [upstream revision, file SHA-256 values and changes](../src/bsa/plant/return_balance.json). Checked both original files against the upstream Git blobs. The license file is byte-identical to the source. No case data, product tables or standards were copied. The full simulation engine remains a separate installation.

The implementation takes common-density design volumes in m³/h, preserves explicit and protected duties within each unit and room, and iterates at the edges of supported pressure tables. Insufficient range holds the change. Existing [duty recovery](../src/bsa/plant/air_duties.py) handles a known source schedule. The new [revision path](../src/bsa/plant/routed_revision.py) updates that schedule and the terminal losses in the design source. [Independent checks](../benchmarks/independent-hvac/check_routed_change.py) recover the common multiplier by bisection and compare each printed allocation.

On the earlier office development IFC, two returns at 192 and 240 m³/h redistributed to 270 and 270 m³/h with the second at the upper test limit. The supply rose from 432 to 540 m³/h. The two principal fans changed from C1 to C2 under assumed curves. Both designs passed preflight for M-101, M-501, M-601 and M-701. The isolated 13-suite run passed 559 tests and 190 subtests, including constrained increases and decreases, protected and manually changed returns, incompatible limits, a biased split at the correct total and altered printed values. Three dedicated Revit tests were skipped. This development record covers calculation and drawing preflight only.

## Branch response before a speed reset

Rechecked [Wenta Solver.cs](https://github.com/ModelTok/wenta/blob/3e2e2577d6b042c53883f2fe3b8214dddae78ac9/csharp/Wenta.Core/Solver.cs) alongside [Wenta in BSA](../src/bsa/plant/wenta.py), the [single split operating point](../src/bsa/split_system/performance.py) and the [constant-volume filter calculation](../src/bsa/plant/bank_filter.py). Wenta propagates specified end flows. BSA retains its own port, [MIT attribution](../src/bsa/plant/wenta.LICENSE) and [revision, hashes and changes](../src/bsa/plant/wenta.json). The [Modelica Buildings mover guide](https://build.openmodelica.org/Documentation/Buildings.Fluid.Movers.UsersGuide.html) was checked for the distinction between imposed flow and imposed speed.

The new [coupled branch calculation](../src/bsa/plant/routed_response.py) reuses the existing pressure and curve routines, SciPy 1.18.1 and fluids 1.3.1. No new copied source or engine. After section and fan selection it solves common duct flows and fan pressure at the clean speed with increased filter resistance. The [read-only replay](../benchmarks/independent-hvac/check_routed_fans.py) reconstructs paths from the circuit and checks pressure and flow against reopened lengths, diameters and printed values without invoking the production solver. [Scope and assumptions](workflow/ROUTED_AIR.md#check-branch-flow-under-filter-loading).

The [regression cases](../tests/test_routed_air.py) compare unequal branches and their common return with a nested scalar solution and test a limited pressure table, a changed balance loss, unrelated fan changes, stale report values and a redistributed load with a correct total. The isolated 13-suite run passed 547 tests and 190 subtests. Three dedicated Revit tests were skipped. On the earlier office development IFC with hypothetical curves, a 432 to 540 m³/h terminal change produced supply totals of 1,800 and 1,908 m³/h after reset. Without a speed change the predicted loaded totals were 1,762.63 and 1,859.58 m³/h. These figures are independent plenum sensitivities from the design stage. They give no evidence of site delivery, simultaneous fan response or a blind win.

## Rectangular connections in model coordinates

Checked [Connector.CoordinateSystem](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/cb6d725d-654a-f6f3-fed0-96cc618a42f1.htm) and [Autodesk's IFC connector export](https://github.com/Autodesk/revit-ifc/blob/00e0601422b6b4f8562b3e95dce9d9e45598ec6b/Source/Revit.IFC.Export/Exporter/ConnectorExporter.cs) (blob `3499107f8565029c586e501f538434757c3a8b40`). The exporter transforms local connector axes to the owner frame. It does not evaluate physical fit across two owners. Retained BSA's [native axis capture](../src/bsa/_bim/_read_services.py) and [connector placement convention](../src/bsa/plant/_bend.py). No third-party code or new dependency added.

[Profile comparison](../src/bsa/plant/rectangular_faces.py) uses the measured frame and tests both dimension assignments. [Direct connection planning](../src/bsa/plant/joints.py), [native face verification](../src/bsa/plant/joint_check.py) and [physical path review](../src/bsa/plant/continuity.py) share the check. Replayed the two captures from the earlier fitting-mark development run (SHA-256 prefixes `0eae690360025bcc` and `5173a28a17dcd2e2`). Both had 186 aligned rectangular pairs. On the latter capture, rotating the local frame of one end at each pair by 90 degrees while transposing its dimensions preserved all 81 traced terminals. Swapping only the dimensions gave 186 section faults and reduced the confirmed paths to 35. Missing width axes gave 186 profile holds. These were in-memory fault injections on a read-only capture. The original 25 faults and 76 holds remained in the unperturbed result. No change to the frozen comparison or signed historical files.

The isolated 13-suite run passed 540 tests and 190 subtests. Three tests requiring a dedicated Revit process were skipped. The rectangular regressions include a vertical duct at a device, diagonal runs, rotated squares, swapped labels, skew frames, reversed normals and a twisted rectangular opening.

## Fan selection across connected air paths

Rechecked [Wenta Fan.cs](https://github.com/ModelTok/wenta/blob/3e2e2577d6b042c53883f2fe3b8214dddae78ac9/csharp/Wenta.Core/Fan.cs) (Git blob `2ce1505f8cfc0a66ce255ff0049966e4849d94a8`). The [BSA port](../src/bsa/plant/wenta.py) keeps the existing [MIT notice](../src/bsa/plant/wenta.LICENSE) and [file hashes and changes](../src/bsa/plant/wenta.json). Its bounded interpolation now also serves terminal curves in their own flow unit. The fan calculation retains m³/s and requires a total pressure basis common to the circuit. Reviewed [Buildings pressure.mo](https://github.com/lbl-srg/modelica-buildings/blob/v12.1.0/Buildings/Fluid/Movers/BaseClasses/Characteristics/pressure.mo) (Git blob `dec8f078e3bdbaff4b64722f34422d7304fbe4c5`) and the [mover documentation](https://build.openmodelica.org/Documentation/Buildings.Fluid.Movers.UsersGuide.html) for speed scaling. Retained [BSA speed calculation](../src/bsa/plant/air_pressure.py) on finite curves. This requires neither Modelica nor a new external source file.

Compared [constant-volume filter allowance](../src/bsa/plant/bank_filter.py) and [branch sizing](../src/bsa/plant/pressure.py). The [joint sizing step](../src/bsa/plant/routed_fans.py) combines the pressure choices of two series trees without double counting filter loading. It retains the selected bores for hydraulic replay. The [read-only checker](../benchmarks/independent-hvac/check_routed_fans.py) uses an analytical pressure root and reads printed duties and equipment comments. [Inputs and operating limits](workflow/ROUTED_AIR.md#size-ducts-and-select-a-controlled-fan-together).

The isolated 15-suite run passed 367 tests and seven subtests. Three licensed tests were skipped. In a synthetic two-tree regression each path separately fit the full-speed head of 43.68 Pa. Their sum was 67.00 Pa. Sizing against the common fan reduced that sum to 38.20 Pa, with 43.20 Pa required under the assumed 5 Pa loading. The area matched brute force over 625 diameter combinations. A higher duty forced an option change in a separate regression. The tests include stale equipment text, changed loaded settings, unsupported curves and altered resistance on the automatically matched return. This is development evidence on imposed data. No new native issue, field performance or blind score is established by this run.

## Move terminal branches while retaining the original connections

Compared the [Revit duct connector contract](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/d4a329e7-ba33-21dd-c281-2e1fa7ab71c7.htm), [takeoff creation](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/9aef4be8-349b-ee4c-c1bc-b41d6211c79c.htm) and IfcOpenShell's [connect_port](https://github.com/IfcOpenShell/IfcOpenShell/blob/v0.8.0/src/ifcopenshell-python/ifcopenshell/api/system/connect_port.py) (LGPL, blob `6c43df1b8b7060b43e86ee61938ed0bbc18e6d89`). The pinned IfcOpenShell 0.8.5 files `api/system/connect_port.py` and `api/geometry/edit_object_placement.py` have SHA-256 `d57c6ef4884e6ced88b395551e254a35391ff1aaf5fb309b3606bbab1d2acf0d` and `6c2ba06c50b26fad9d6ed53597b1f5ce7f0776665665885bb21b1b8b1ab30457`. These APIs address connection and placement, leaving the travel of other fittings to the caller.

BSA's existing [joint repair](../src/bsa/plant/_junctions.py) addresses defects in existing models. For a design instruction the new [motion calculation](../src/bsa/plant/routed_motion.py) propagates perpendicular travel across connected parallel runs and checks every resulting end pair before authoring. [Source revision](../src/bsa/plant/routed_revision.py) keeps equipment, fixed fittings, risers and unmodified terminal positions in place. A [separate comparison](../benchmarks/independent-hvac/check_routed_change.py) reads the old and new Revit connector references by neighbour and checks actual face offsets, direction, room duty, movement records and printed values. No upstream code or dependency added. See [change inputs and commands](workflow/ROUTED_AIR.md#change-a-terminal).

The [tests](../tests/test_routed_air.py) exercise rotated eccentric collars, simultaneous instructions, a locked tee, vertical risers, neighbour constraints, reversed segments and an intentionally displaced connector. The old KIT office passed another linked issue through both MCP calls. A 320 mm transverse and 100 mm axial move translated one tee by 320 mm, changed neighbouring spools from 5.54 and 5.54 m to 5.86 and 5.22 m, and extended the branch from 1.01 to 1.11 m. The terminal and matching return rose from 432 to 450 m³/h. The six other terminals retained their positions and duties. Total supply and return each rose from 1,782 to 1,800 m³/h. The independent reader checked 18 spool axes, both connection offsets per spool and four room balances. Recomputed critical supply and return pressures were 45.26 and 45.05 Pa. Straight surface increased from 45.80 to 46.06 m². The new receipt starts with `55af8c98483d34f8`. Three AutoCAD plots and four report pages were visually inspected after the separate reopen. This remains a development coordination study with assumed conditions. It does not demonstrate annual performance, field delivery or comparative quality.

The isolated ten-suite pass covered 429 tests and 190 subtests. The two licensed tests were also exercised in the 82-test Revit run with `test_routed_air` and `test_hvac_transport`. These counts overlap.

## Direct plant services and shared room boundaries

Checked [Autodesk Pipe.Create](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/9550265f-5760-3c28-d023-d0373285855b.htm) and [RevitMEPFitting](https://github.com/AlexanderMorozovDesign/RevitMEPFitting/tree/8e38b5387d85651662dc8ddbe47e419fd3e5586b) (`AddPipe.cs`, Git blob `cc56e3c82f54d20e149a66a177d188913cdda590`). The latter targets a Grasshopper integration. No reuse licence was established for that file. BSA retains its own [Revit adapter](../src/bsa/split_system/_revit.py) and [physical trace](../src/bsa/split_system/audit.py). The [routed design](../src/bsa/plant/routed_piping.py) now tests combinations of straight pairs and falling drains, derives connector axes in the family frame and uses explicit pipe sections. The [detail drawing](../src/bsa/plant/routed_details.py) checks registered dimensions against physical pipe ends in the reopened model.

Compared [EnergyPlus 25.2 DX condensate accounting](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/Coils/CoilCoolingDX.cc#L699-L711), blob `52a7ad15f6e7b6afe489bf318d7cf34c2a153b2c`, with the existing [BSA dry-air moisture balance](../src/bsa/plant/drain_duties.py). Reused the latter, [full latent envelope](../src/bsa/plant/bank_drain.py) and [half-full Manning calculation](../src/bsa/plant/condensate.py). An explicit wet-coil design point uses the declared density at the airflow station. The native pipe note, drawing and revision distinguish that estimate from the capacity envelope. This check does not run EnergyPlus or represent monitored condensate.

Reviewed [overlap failures](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/a63a1a21-d01c-f778-3481-a9d0901037bb.htm), [GetBoundarySegments](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/8e0919af-6172-9d16-26d2-268e42f7e936.htm) and [Shapely node](https://shapely.readthedocs.io/en/stable/reference/shapely.node.html). Checked the installed pinned Shapely 2.2.0 `constructive.py`, SHA-256 `44df96cd12cf564945b0d109df5316c6dede4e2371fbcdc73963efed8e84ac96`, which delegates to the geometry engine. The [room frame](../src/bsa/roomair/frame.py) reuses this operation to split partial shared spans. It verifies coverage before authoring and compares the actual second-open room loops to each surveyed outline. The tests include an equal-area displaced room. No new third-party source, model, licence or runtime was added.

The [diameter recovery search](../src/bsa/plant/routed_issue.py) applies the existing [pressure optimiser](../src/bsa/plant/pressure.py) with tighter diameter limits on the conflicting runs. It keeps pressure reserve separate from branch losses. The [performance review](../src/bsa/plant/routed_report.py) uses the existing bank report approach and pinned ReportLab 4.4.9 (`pdfgen/canvas.py`, SHA-256 `8e4256dbca70956dd511dc6f2f31e7b6908bcb607c6e5633d285c232563b6262`) and pypdf 7.0.0. Reopen checks retain the model, drawing and report hashes across a revision. See the [inputs and replay commands](workflow/ROUTED_AIR.md).

**Development replay on a previously used KIT office.** The IFC digest starts with `cfb2124497b25d9a`. This exercise covers four selected rooms and uses project study assumptions. The first issue stopped because the reader counted the Revit schedule headings as a data row. The reader now requires matching header metadata and cell content to omit that row. Two fresh MCP issues and separate `bsa_reopen_hvac` runs then passed [independent air](../benchmarks/independent-hvac/check_routed_air.py) and [pipe](../benchmarks/independent-hvac/check_routed_lines.py) checks. Both had 84 ports, 42 pairs, eight terminal paths and three pipe rows. All six AutoCAD plots and all seven report pages were visually inspected. The two receipt digests start with `6ae9d1cde76c39da` and `493824e931a10b4b`.

* A project allowance of 52 Pa with 6 Pa protected would have required a 400 mm duct at a restricted opening in the first sizing solution. A 355 mm duct there and a 315 mm section elsewhere passed. Compared with the unprotected case, calculated supply pressure fell from 51.98 to 45.22 Pa. Straight duct surface rose from 43.39 to 44.59 m².
* A 180 mm outlet move and 432 to 468 m³/h duty change raised total supply and return from 1,746 to 1,782 m³/h each. The branch dimension changed from 1,010 to 1,190 mm. The other six terminal duties stayed fixed. Estimated coil drainage rose from 8.24 to 8.41 L/h. Both 2.40 m refrigerant lines and the 1.25 m gravity run with 25 mm fall were dimensioned on both M-501 sheets.
* A separate licensed Revit test with three partially adjoining rooms reopened with 10 unique edges, areas of 32, 30 and 18 m² and no warnings. These are coordination regressions. Product matching, final discharge, on-site measurements, annual simulation and whole-building acceptance remain open.

An isolated checkout with these changes passed 899 tests and 263 subtests across 52 suites. All four skipped licensed cases ran in the separate 105-test pass over `test_routed_air`, `test_transition_replay`, `test_plant_placement` and `test_plant_feedback`. The two counts overlap.

## Reopen an air layout in an IFC without saved spaces

Reviewed [IfcOpenShell opening subtraction](https://docs.ifcopenshell.org/ifcopenshell/geometry_settings.html#disable-opening-subtractions) and [shape utilities](https://docs.ifcopenshell.org/autoapi/ifcopenshell/util/shape/index.html). Compared the footprint implementation in IfcOpenShell 0.8.5, `ifcopenshell/util/shape.py`, SHA-256 `85c1cd9328225ea39bed38af7ed609bae1bde12e600403fbc545250585875204`. An aggregate footprint cannot identify a missing support face or the first obstruction above a room. The new [vertical survey](../src/bsa/split_system/ifc_vertical.py) keeps storey, face normal, elevation, coverage, contributing products and possible intrusion envelopes. It uses the existing geometry engine with openings enabled for these solids, separately from the wall cuts. The [cell screen](../src/bsa/split_system/ifc_cells.py) reuses BSA's opening exclusions and [attributed ifc2plan section code](../src/bsa/split_system/upstream.json). A project-supplied use remains an assumption unless supported by project evidence. See the [survey workflow](workflow/IFC_ROOM_AIR.md#check-a-section-for-air-coordination).

Compared [ezdxf aligned dimensions](https://ezdxf.readthedocs.io/en/stable/tutorials/linear_dimension.html) with the existing BSA drawing document adapter and split detail checker. [Routed sheets](../src/bsa/plant/routed_sheets.py) keep native aligned entities and match extension locations to reopened duct ports even on rotated plans. The [change operation](../src/bsa/plant/routed_revision.py) reuses BSA's terminal branch map, the attributed [Wenta](../src/bsa/plant/wenta.json) flow and pressure calculations, the existing duct search and [physical audit](../src/bsa/plant/issue_audit.py). A project change preserves the net air surplus per unit and room. Matching a return cannot establish installed fan capacity, transfer or outdoor air adequacy.

Checked the [IronPython 3.4.2 baseline](https://github.com/IronLanguages/ironpython3/releases/tag/v3.4.2), [Python path API history](https://docs.python.org/3/library/os.path.html#os.path.commonpath) and the grammar limits of [CPython 3.12](https://docs.python.org/3.12/library/ast.html#ast.parse) and [3.14](https://docs.python.org/3.14/library/ast.html#ast.parse). The fixed [batch launcher](../src/bsa/_bim/revit_batch.py) catches incompatible syntax and direct uses of the later commonpath API before launching. The [native author](../src/bsa/plant/_revit.py) checks the actual family and project paths on save and project path on reopen. Static checks are limited and host tests remain necessary. No third-party command is executed by this preflight. No new external source, host runtime, design ratings or building data redistributed.

Development replay used the [previous Tartu residential IFC](../benchmarks/independent-hvac/DRAW.md) from [Guilherme Tassari and RETIME](https://doi.org/10.5281/zenodo.22125339). The CLI and MCP surveys returned identical inventories. Of 197 section cells, 145 had vertical evidence, 52 stayed unresolved and 39 passed the combined geometry screen pending a declared use. Two slanted cells were selected for a controlled recirculation example. The author retained 88 source observations for review and 195 unselected cells. These are assumed duties and envelopes. This exercise cannot determine occupied loads, ventilation, building coverage or annual performance.

The [terminal change](workflow/ROUTED_AIR.md#change-a-terminal) through MCP moved one supply terminal 120 mm and raised its target from 90 to 160 m³/h. The single matching return changed with it. Initial and revised issues used only the installed host APIs and BSA commands. A second `bsa_reopen_hvac` run per issue and [separate calculation](../benchmarks/independent-hvac/check_routed_air.py) found 16 ports, eight connections, four terminal paths, four duct rows and eight flow cells each. No open ports, assigned terminals at zero, straight-run overlaps or Revit warnings. Each side rose from 190 to 260 m³/h. Both affected sections grew from 125 to 160 mm. The supply length went from 775 to 895 mm. The other three lengths remained at 775 mm. Both original 100 m³/h duties in the second room and their 10.30 Pa calculated paths were unchanged. The reviewed M-101 plans carried all four aligned dimensions and room and branch captions. Both M-601 registers agreed. The AutoCAD PDFs produced duplicate PageMode warnings during parsing. All four plots rendered and were inspected. No field readings or comparative credit.

The isolated checkout passed 726 tests and 257 subtests, with three licensed-host cases skipped there. All three ran in a separate group of 58 passing tests. Seven private Revit jobs in that group exited. The two final issue and capture sequences also exited. Coverage includes [vertical geometry](../tests/test_ifc_vertical.py), [revisions, held plots and displaced dimensions](../tests/test_routed_air.py) and [host compatibility](../tests/test_native_receipt.py). A stale prior digest through MCP was stopped before host start.

## Recover missing transition marks in a working RVT

Rechecked [Autodesk's traversal sample](https://github.com/jeremytammik/TraverseAllSystems/blob/23e70905952f92eba0121519bd7e88471387d5b7/TraverseAllSystems/TraversalTree.cs), [MechanicalFitting.PartType](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/b25f4fc4-75f4-197d-0089-4ab74e9e9233.htm) and [the transition classification](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/4182a378-a3cc-7f0c-87b3-d230c2540267.htm). The sample reports part types and follows connected systems. Its file notice grants distribution in object code form. No source was taken. BSA already names secondary fittings on newly fitted tees in [_junctions.py](../src/bsa/plant/_junctions.py). The new [identification check](../src/bsa/plant/transition_marks.py) uses the same convention on blank marks, including pre-existing transitions between rigid ducts. It reuses the two-sided joint tests in [joint_check.py](../src/bsa/plant/joint_check.py). It requires actual native part type, opposing normals, changed section, service identity and unique marked neighbours. See [inspection and revision](workflow/HVAC_JOINTS.md#recover-missing-duct-transition-marks).

Compared [ElementId.Value](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/6f216e39-b66d-5df5-c60c-b9aaccb1e28a.htm) and the [IronPython 3.4.2 JSON encoder](https://github.com/IronLanguages/ironpython3/blob/v3.4.2/Src/StdLib/Lib/json/encoder.py). BSA uses the supplied encoder's default callback in its [receipt writer](../src/bsa/_bim/_native_receipt.py). A boxed Int64 becomes an integer through its decimal digits without a floating point conversion. Invalid values return a failure to the controller. This applies to the fixed plant author, joint writer, airflow reconciliation and independent service inventory. No encoder code copied, added runtime or change to the frozen operator.

The development test removed 20 previously recorded secondary marks in a fresh copy of an older staged network. Revit 27.3.0.28 returned the 20 native IDs and the exact integer 9007199254740993. The [CLI replay](../tests/test_transition_replay.py) restored the original 14 round and six rectangular marks across 1,910 service elements and 3,726 ports. Reopening confirmed 94 scheduled terminal duties and 94 visible flow cells. The number of terminal ports with positive assignments and zero reported flow went from 80 to zero. Warnings fell from 102 to 47 during the combined controls and marking run. Only 87 terminals traced to equipment. Fourteen open ports and eight incomplete components remained. The result stayed on review with no issued Air.rvt. The source and the fault input retained their hashes.

The isolated Git regression run passed 404 tests and 190 subtests. The three host tests skipped there passed separately in seven dedicated Revit processes. These included a disconnected outlet with a second zero-duty outlet and a 2 mm placement error requiring rollback. Run the [mark](../tests/test_transition_marks.py), [receipt](../tests/test_native_receipt.py), [reopening](../tests/test_reopen_hvac.py) and [joint](../tests/test_hvac_joints.py) checks with pytest. For native replay set `BSA_TEST_REVIT`, `BSA_TEST_PYREVIT` and `BSA_TEST_TRANSITION_CASE` to the host, runner and retained staged job with its original before capture, Duties.json and secondary fitting record. Run `tests/test_transition_replay.py`, `tests/test_plant_feedback.py` and `tests/test_plant_placement.py`. The fixtures and results are outside the frozen comparison.

## Author a project air network from connected endpoints

All three augmented first attempts in the [retired trial](../benchmarks/independent-hvac/RESULTS.md) requested an AutoCAD save without confirming the active path. None of those first requests launched Autodesk. Later station programs were project-specific and still did not deliver a first RVT. The existing [guarded CAD writer](../src/bsa/_cad/drawing_document.py) and [Revit author](../src/bsa/plant/native.py) already support both hosts. The latter expected a duct mark constructed from each terminal mark. The shared author, Revit notes, itemized schedules and readback now use [the incident duct](../src/bsa/plant/air_tables.py). Repeated or missing branches stop the issue.

Compared [Autodesk MEP creation](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API/files/Revit_API_Developers_Guide/Discipline_Specific_Functionality/MEP_Engineering/Revit_API_Revit_API_Developers_Guide_Discipline_Specific_Functionality_MEP_Engineering_MEP_Element_Creation_html.html) and [TraverseAllSystems](https://github.com/jeremytammik/TraverseAllSystems/blob/23e70905952f92eba0121519bd7e88471387d5b7/TraverseAllSystems/TraversalTree.cs) with BSA's [independent physical audit](../src/bsa/plant/issue_audit.py). Kept the latter to check direction, duty and exact expected routes on both ends. No C# code imported. Reverified all four [Wenta MIT pins](../src/bsa/plant/wenta.json). The [network compiler](../src/bsa/plant/routed_air.py) uses the attributed flow and critical-path code, BSA's minimum surface search and the existing Darcy calculations. Reused the [ifc2plan adaptation](../src/bsa/split_system/upstream.json), project frame, [survey context](../src/bsa/plant/routed_context.py), [drawing and label routines](../src/bsa/plant/routed_sheets.py) and licensed host adapters. No new runtime or source data distributed.

[CLI and MCP exercise](workflow/ROUTED_AIR.md) on the original KIT IFC and four offices of a previously issued air group. Used different device and duct marks, generic envelopes and a 52 Pa allowance on the supply and return trees only. The first layout test incorrectly treated every wall hole as solid. A subsequent plot showed an ambiguous colour legend on monochrome paper and a 1 mm discrepancy from conversion of 5.4375 m to internal feet. Both final plots use direct service labels and +5.438 m. The CLI issued the first model and `bsa_author_air_network` the revision. Both verified eight resized wall openings, four Revit room numbers and areas, eight labels and 26 schedule entries. No project host script or manual model repair. Both A1 pairs inspected. These are coordination drawings for the selected trees. The IFC has 78 other rooms.

In new `bsa_reopen_hvac` sessions both jobs returned 37 components, 72 ports, 36 physical connections, eight terminal paths and zero warnings. All dedicated sessions exited. The [read-only checker](../benchmarks/independent-hvac/check_routed_air.py) ran with the control interpreter and no BSA imports. It recomputed turbulent friction, branch sums and route costs against the reopened sections and 18 DWG rows per issue. Each drawing pair contained a 5,540 mm native dimension. Straight duct length increased from 49.47 to 49.65 m after moving one outlet by 180 mm and increasing its and its return's duty from 432 to 468 m³/h. Both unit sides increased from 1,746 to 1,782 m³/h. Three straight runs changed diameter. Supply and return fell from 58.420 and 55.624 Pa to 51.984 and 51.565 Pa within the first issue. After the change the corresponding reductions were 62.794 and 59.924 Pa to 51.966 and 49.097 Pa. These small margins do not validate a fan, a loaded filter or a measured operating point. The [tests](../tests/test_routed_air.py) compare sizing with enumeration and exercise direction, flow, clearance, link, source identity and pressure failures. The broader run passed 789 tests and 268 subtests with two skips.

The separate clean candidate `94732bb1` (archive SHA-256 `577138ae8c1723fe975e31dfba3d9aec967ac579b3c6d8b02a71b7781cebe6f7`) passed one Setup and a revision via installed MCP. Verified 4,192 files before and after the revision and reviewed the four AutoCAD plots. The control matched Python 3.12.16 and 75 packages and could not import BSA. This installation precedes the routed author.

## Place floor labels against the actual plan export

Verified the MIT licence and candidate generator of [textalloc](https://github.com/ckjellson/textalloc/tree/5ab4319e9798e76e07d05eb105b555855061e05f) against the [retained hashes and adaptation record](../src/bsa/_cad/textalloc/upstream.json). Reused that source without further edits, the split-system label approach, ezdxf and the existing Revit and AutoCAD adapters. The [room and leader checks](../src/bsa/_bim/air_floor_labels.py), [bounded projection reader](../src/bsa/_cad/storey_plan_ink.py) and native correction are BSA code. The reader checks lines, lightweight polylines, circles, arcs and ellipses with a 1 mm model chord allowance. Review fills, unsupported entities and legibility on the actual plots.

On the [offset exercise](../benchmarks/issued-revision/README.md#check-the-annotations-on-both-issues) the old placement left four labels outside their owner rooms. A first layout using only model footprints still put a duct note over linework. The exported curve check rejects that file. A first reopen also caught an incomplete provisional sheet list. Both passes now compare the complete sheet identities.

Reran both issues via `bsa_issue_air_floor` from the original development files. AutoCAD returned 29,464 and 29,469 provisional curve segments. Both issues repositioned the vestibule and stair notes in Revit. All ten editable plan notes and 282 schedule cells per issue passed readback. Inspected all four AutoCAD plots including the 35 and 45 L/s leaders. Both point to the moved branch without obscuring the wall. Revit calculated 377.19 and 377.41 Pa on the system critical path. This exercise does not establish installed flow, fan adequacy or the duties of the other 19 unloaded members. [Regression coverage](../tests/test_air_floor_labels.py) includes a door swing. The broader selection passed 461 tests and 268 subtests with one host test skipped.

## Correct a specified unloaded outlet on an offset branch

Reused the [physical trace](../src/bsa/_bim/air_floor_duties.py), [Revit movement adapter](../src/bsa/_bim/native_air_change.py) and [Autodesk MoveElements API](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/3cf8c9dc-f4d1-12f0-d7a9-e126331cd858.htm). The new [choice of straight duct and mobile group](../src/bsa/_bim/air_floor_change.py) uses the actual port order. Compare the displacement of every port before issue and after reopen. A zero-flow correction with no movement changes only the terminal parameter. The work order is copied byte for byte and checked against its digest. No new third-party software added.

[Exercise](../benchmarks/issued-revision/README.md#restore-an-unloaded-branch-before-moving-it) on a different terminal of the development model via `bsa_issue_air_floor`. A strict preflight rejected two existing circular face inclinations of about 0.11 and 0.16 degrees. A separate exercise order allowed a 0.2 mm rim offset bound. The maximum observed bound stayed at 0.179 mm rounded up. Revit restored 0 to 35 L/s. The second issue translated five members 200 mm, lengthened the adjustable duct from 973.95 to 1,173.95 mm and raised the terminal to 45 L/s. Equipment duty rose from 263.89 through 298.89 to 308.89 L/s. Both reopens checked 39 physical joins, 18 ducts and four junctions. Five other terminals and 14 ducts still read zero. The model supplies no field proof. All four DWGs reopened. Visual inspection found the initial outlet label masking a wall and a leader crossing a nearby symbol. This run did not clear visual acceptance.

A separate clean installation from `528ff2f2` verified 4,186 files before and after the [installed MCP revision](../benchmarks/issued-revision/installed_mcp.py) at the configured project root. All four AutoCAD plot rasters matched the inspected original order and change. That package predates the offset correction and exercised the original branch only. Tests include [two straight directions and joint limits](../tests/test_air_floor_offset.py) and [order identity and replay boundaries](../tests/test_installed_air_revision.py). The broader selection passed 452 tests and 268 subtests, with one private host test skipped.

## Verify a supply route across levels and issue the evidence on the schedule

Compared the [Revit API](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/cb6d725d-654a-f6f3-fed0-96cc618a42f1.htm) and [Autodesk's connector coordinate conventions](https://help.autodesk.com/cloudhelp/2024/ENU/Revit-Customize/files/GUID-4CEA251D-6898-471B-B6E1-84EA00608020.htm) with the existing [floor reader](../src/bsa/_bim/native_storey_reader.py), native edit operation and branch checks. Retained the host adapter. BSA's [physical path comparison](../src/bsa/_bim/air_supply_route.py) checks both peer references and connector centres, axes, sections, directions, duty balance and the designated source port. The first whole-model check found eight rectangular joints with perpendicular local width axes. Accept a width and height interchange only where the two observed frames justify it. No additional third-party source or sample files are distributed.

Ran `bsa_issue_air_floor` on the two hash-pinned Golden Nugget samples, then repeated it with the first issue as prior. The source order declares the equipment outlet and two accessory passages. Both native reopens traced 37 connections through 17 ducts and four junctions. Moving the terminal by 300 mm and changing its duty from 41.67 to 50.00 L/s changed the equipment outlet from 263.89 to 272.22 L/s. Revit reported 376.47 and 376.63 Pa for the system critical path. Fan suitability and installed performance remain open. The 24 existing unloaded members still require review.

The [editable schedule notes](../src/bsa/_bim/air_floor_notes.py) retained all nine identities. Checked both AutoCAD DWGs, 282 schedule cells and the two plotted pages on each issue. Separate read-only `bsa_capture_air_design` sessions confirmed both model hashes. The 742 captured elements outside the 38-member path matched across issues. The task Revit processes exited. The two reopened duty records have SHA-256 `39b298040e0eddb82977dd165ea10c4a5de98151b8d7122f308fb41209a6e2e0` and `df123d25f2f19e6c9692a680a30bdf9c296317078fbbce2b5bc95eddf04b2ea7`.

[Regression cases](../tests/test_air_supply_route.py) include misaligned, open and falsely swapped ports, wrong equipment, undeclared passages, lost or redistributed duty and changed note identity. The broader selection passed 424 tests and 268 subtests with one host fault test skipped. This development change exercises an existing RVT. It is excluded from the independent building study.

## Follow a changed supply duty beyond the floor outlet

Consulted Autodesk's [duct sizing and flow configurations](https://help.autodesk.com/cloudhelp/2023/ENU/Revit-MEPEng/files/GUID-99B57EF9-BBDD-4C34-8AE2-50EA6AE446E7.htm) and [connector properties](https://help.autodesk.com/cloudhelp/2025/ENU/Revit-Model/files/GUID-3DE410FC-7BB7-44FD-B75E-A02C4F42C1AD.htm). Rechecked [Wenta](https://github.com/ModelTok/wenta/tree/3e2e2577d6b042c53883f2fe3b8214dddae78ac9/csharp/Wenta.Core) against the [retained MIT source record](../src/bsa/plant/wenta.json). Forward propagation from known leaves cannot establish loads for an incomplete existing network. Reused BSA's end-port readings, allowed duct and fitting sets, declared passage policy, physical branch checks and native schedule comparison. The [new reader](../src/bsa/_bim/air_floor_duties.py) checks differences before and after a change, including the fixed handoff and tees. No extra third-party code, Autodesk family or example RVT is shipped.

Ran [the installed Golden Nugget exercise](../benchmarks/issued-revision/README.md#read-the-airflow-checks) with the development MCP twice, from the original installed RVTs and then with the first issued RVT. Outlet 70 and seven ducts read 41.666667 then 50 L/s. Two tees balanced with zero residual. The floor inventory alone cannot check the inlet of tee 3101339. Both issues kept all 79 original connections and 83 member IDs. All 47 scheduled duties remained accounted for, including 18 unloaded ducts and six unloaded terminals outside the ordered route. Reopened both pairs of DWGs through AutoCAD, checked 282 schedule cells in each issue and inspected both plans and schedules. The dedicated Revit sessions exited.

Separate `bsa_capture_air_design` sessions verified both model digests. The next duct outside the floor rose from 125 to 133.3333 L/s. A whole-model investigation found an additional accessory and rectangular sections with reversed width and height in local connector frames. The storey checks do not certify the run through those parts. The [regressions](../tests/test_air_floor_duties.py) exercise undeclared passages, unrelated changes, lost duties, unresolved neighbouring sections, one-sided references and a stale trunk. The broader selection returned 398 passes and 268 passing subtests. One private Revit fault injection was skipped here and passed in the preceding dedicated run.

## Compare duct sizing at fixed room duties

Rechecked the three cited C# sources and MIT licence of [Wenta](https://github.com/ModelTok/wenta/tree/3e2e2577d6b042c53883f2fe3b8214dddae78ac9/csharp/Wenta.Core) against the [original digests and adaptation notes](../src/bsa/plant/wenta.json). Reused the attributed [path and fan calculations](../src/bsa/plant/wenta.py), the existing [minimum surface sizing search](../src/bsa/plant/pressure.py) and the [EnergyPlus fan reference](https://bigladdersoftware.com/epx/docs/25-2/engineering-reference/air-system-fans.html). BSA owns the [additional margin search](../src/bsa/plant/bank_relief.py), its [rollback policy](workflow/SHARED_AIR.md#compare-pressure-margin-and-material) and the [independent path and electricity check](../benchmarks/independent-hvac/check_shared_margin.py). No new upstream source or product curve is distributed.

Ran the original KIT development IFC, Zurich weather and the same initial and changed development briefs through `bsa_deliver_hvac`. The extra pressure target is a search preference equal to one further 5 Pa filter increment on each side. The specified loaded point and the 30 Pa project reserve stayed fixed. The initial layout increased two return diameters, from 250 to 280 mm and 224 to 250 mm. The minimum margin over the reserve rose from 1.963 to 6.104 Pa at design geometry. Added straight surface was 0.4469 m². Clean fan input decreased by 4.5667 W and simulated electricity fell by 21.6692 kWh. These are design estimates. The saving alone is below the blind study threshold.

The first independent check used the lengths from native readback for both simulated design trials and reopened plant. It rejected the 0.00000256 kWh mismatch in annual auxiliary fan electricity. The corrected reader calculates power from each trial's endpoints separately and cross-checks against the independent host capture. The hourly ledger retains its original tolerance.

The changed programme increased four return diameters. The same calculation gave 0.0559 to 5.4664 Pa, 0.9649 m² additional surface, 9.2355 W lower clean input and 43.8225 kWh lower annual electricity. In both comparisons, each room retained its supply, outdoor flow, heaters and comfortable hours at both assumed speeds. No room gained unmet time. This comparison is to the qualifying controls under the same brief. The increased occupancy and separate ventilation made the second issue consume more electricity than the first.

Both native issues reopened with zero unexpected open ports, zero assigned but unloaded terminal ports and no Revit warnings. The independent captures returned 424 and 452 ports, 42 and 44 terminal paths, four condensate routes each and 136 and 145 flow cells. Reviewed changes on M-101, M-202, M-501 and M-601 in both AutoCAD plot sets and M-201 in the revision. Compared the remaining rasters with the corresponding previously inspected plots. The new report tables on pages 4 and 5 give the pressure results and extra straight surface. Actual fan performance, sound and field airflow remain unconfirmed.

[Independent revision replay](../benchmarks/independent-hvac/check_service_revision.py) used `--change-exhaust --captures FIRST_CHECK SECOND_CHECK` on the two transferred packages. All 16 unchanged office briefs passed the paired checks. Final estimates were 19,943.748 and 22,841.696 kWh and 20.9636 and 22.5099 kW. The respective transmittal digests were `246fbc3676ba537f609f017cf7d34157e9d1d1328e8ca9fd42e5dbbc5fd7db2c` and `bdea79639ff098a846a349547c8ea27e8f68285f9270bff322a9092669942655`. [DX review](../benchmarks/independent-hvac/check_shared_dx.py) found peaks of 52.393 and 52.387 dB(A) across 206 receptors. Both blank measurement templates stayed pending. Both synthetic sets passed at clean and loaded duty and failed with no transfer pressure or mismatched transfer flow.

The broader regression returned 1,311 passes and 357 passing subtests. Re-ran all three skipped native tests with dedicated hosts. All passed, including the forced terminal displacement and the joint and zero-duty repair. The [15 pressure tests](../tests/test_bank_relief.py) include the two later auxiliary regressions, a changed room demand, falsified loss, bore and sleeve records, infeasible sizes and retention on lost comfort or greater peak load. All dedicated Revit sessions exited. These are development cases only.

## Reserve unfilled IFC wall openings during HVAC design

Rechecked [ifc2plan geometry_engine.py](https://github.com/datarefinerylab/ifc2plan/blob/ece4ca2ab7f6d10f81e03c3f062f306de14fa904/src/ifc2plan/geometry_engine.py) and its MIT licence against [the pin and original file hashes](../src/bsa/split_system/upstream.json). Both match. Reused the attributed [ring and envelope routines](../src/bsa/split_system/ifc_section.py), [wall frontage and jamb checks](../src/bsa/split_system/ifc_enclosures.py), IfcOpenShell geometry and the BSA collision checks. The [buildingSMART description](https://standards.buildingsmart.org/IFC/DEV/IFC4_3/HTML/lexical/IfcOpeningElement.html) distinguishes a Body subtraction from a Reference supplied alongside a real cut. It does not establish a physical fill, available transfer area or glazing. The new [BSA code](../src/bsa/split_system/ifc_voids.py) reads only the nominated representation, verifies a common section, reserves the full obstacle volume and flags exposed rooms. No additional third-party source or IFC data are distributed.

Ran [bsa_survey_ifc_air](workflow/IFC_ROOM_AIR.md#unfilled-wall-openings) on the original three development models retained from the previous [independent trial](../benchmarks/independent-hvac/RESULTS.md). Of 411 unfilled wall features, 84 could be bounded with evidence at their host and 327 remained on hold. Lisbon yielded nine exclusions and 302 unresolved openings, Žilina 21 and 11, Tartu 54 and 14. Total pending counts including other failures fell from 322, 39 and 69 to 313, 18 and 15. No room or approved design was invented. A separate `bsa coordination survey-ifc-air` on the second model reproduced the MCP survey byte for byte (SHA-256 `22f931d28fa4ad652f54ab2cbf0facd8948d70dac169ee7076d9e7b716b7e7a6`).

Removed one fill at a time on controlled copies of the KIT development IFC. A transfer door and a door one floor above both contained an auxiliary Box and two adjacent Body solids. Tests initially stopped on these representations and then over-reported rooms along the same wall. The [regressions](../tests/test_ifc_voids.py) cover explicit representation selection, contiguous prisms, offsets and rotations, height checks, wrong hosts, physical obstruction and room selection. After repair `bsa_design_plant` stopped on the missing transfer between rooms 213 and 222 with its opening GUID. There was no plan. The other five rooms along that wall were clear. The upper-storey change affected 314 and 320 only. The selected floor reproduced all 17 office duties, service groups, separate ventilation, heat rejection and condensate records unchanged through the same annual simulation and selection.

The 106-file regression run passed 1,291 tests and 357 subtests with ten skips. Explicit runs with the pinned MOOSAS transform and AutoCAD enabled passed 12 and seven tests respectively. The preceding commit `6b9a9e78` also passed a single `Setup.cmd` run in fresh local and roaming profiles with no Python, pip, Git, Node or BSA on PATH. The source archive SHA-256 was `17a859f53795e4022cb03e834548233b61247216ecc0715672a4ff1f5bf46a57`. The installed example reopened an eight-room RVT and two DWGs with 47 scheduled members. Both AutoCAD plots were inspected. The source inventory and readback both showed zero flow on 18 duct segments and six terminals. The installation checks its designated route and drawing workflow only. Do not sign off all flows from this example.

## Separate supply, exhaust and transfer through native issue

Reused the [OpenStudio(R) adaptation](../src/bsa/roomair/exhaust.py) and its [source record](../src/bsa/roomair/ventilation-source.json) for the source air schedule. The [controlled fans](../src/bsa/plant/bank_exhaust.py) reuse the existing [Wenta interpolation](../src/bsa/plant/wenta.py) and [MIT pin](../src/bsa/plant/wenta.json) with project pressure losses and clean and loaded points on both sides of each transfer. The task needs the original IFC wall, external access and the rest of the plant at the same time. [Route selection](../src/bsa/plant/bank_exhaust_route.py) uses BSA service solids and clearance tests and backtracks on weather separation and downstream conflicts. The [drawing](../src/bsa/plant/bank_exhaust_sheet.py) and [annotation checks](../src/bsa/plant/bank_annotation.py) work in the existing AutoCAD issue process. The Revit witness merges coincident intervals across wall slices and checks bores on either principal axis. No further upstream code, product values, approved openings or case files were imported.

Ran [the shared workflow](workflow/SHARED_AIR.md#issue-separate-makeup-and-exhaust) with the original KIT development IFC through `bsa_deliver_hvac`, `bsa_verify_hvac_package` and `bsa_review_plant`. An early model exposed a double count at a window head. The first drawings had colliding marks and reversed dimension text. A change was then stopped when the comparison lost the four auxiliary circuits. Fixed the source, retained the failed attempts and reran both issues. The [tests](../tests/test_bank_exhaust.py) distinguish a dropped branch from a retained one and exercise reversed annotations, pressure, flow, service clearance and readback.

The first package (`e9af706a9b7c7cf8ff3793c019d2d0526431a36a70f243017b51fb55b39b90c0`) contained 17 conditioned rooms and separate ventilation for two donor rooms and two compartments. One of seven control studies passed. Worst occupied shortfall fell from 1,706.1 h to 33.47 h with two 500 W heaters and a revised control request. The minimum comfort shares at the two assumed speeds were 91.14% and 81.55%. Predicted electricity rose from 18,800.9 to 19,965.4 kWh including 19.44 kWh for the separate fans. The reopened model gave 424 ports in 212 pairs, 42 terminal paths, 136 duct and terminal schedule values and 38 proposed wall bores. The combined 24-source estimate across 206 windows reached 52.39 dB(A), leaving 0.61 dB after the project reserve.

The change raised one office from three to nine occupants and the allowance per untyped compartment from 10 to 20 L/s. BSA selected 170 L/s for the office in place of 120 L/s, changed one OMNI10 pair to two OMNI8 pairs and revised three neighbouring branches on the same handler. Thirteen other offices retained their layout and operating data. The added separate duty resized all four 80 mm ducts to 100 mm and the proposed square bores from 150 mm to 170 mm. The two net transfer areas rose from 67 to 134 cm² each. The changed package (`5f9cb8fef2ae8e36ecdae1e9a9b25cdeed3667bbf46607e924308d4eb51b9d63`) contained 452 ports in 226 pairs and 145 schedule values. Electricity reached 22,885.5 kWh including 41.47 kWh for the separate fans. The coincident hourly peak increased from 20.97 to 22.52 kW. Of the increase in annual electricity, 1,778.3 kWh came from the new heaters in the neighbouring branches. The worst main fan margin above the loaded duty and 30 Pa reserve dropped from 1.96 to 0.056 Pa. Confirm the installed pressure losses and fan curve. The changed room's predicted comfort share at the nominal speed fell from 91.14% to 90.62%.

The [read-only comparison](../benchmarks/independent-hvac/check_service_revision.py) with `--change-exhaust --captures FIRST_CHECK SECOND_CHECK` traced the original IFC, reopened plant and the revision. It required no regression in either comfort count, unmet duration, noise bound, coverage or clearance in all 16 unchanged office briefs. Ran [check_shared_dx.py](../benchmarks/independent-hvac/check_shared_dx.py) separately on each package, including [the separate fan and opening review](../benchmarks/independent-hvac/check_shared_exhaust.py). Each round used Revit and AutoCAD reopening with four drain paths and nine DWGs. Reviewed the plots on M-301, M-401 and M-601 and the changed plan. The remaining plots matched previously inspected development sheets by raster hash. Checked the ventilation, source, change and condensate report tables. This visual review leaves the issued files and their pending professional sign-off untouched. The host processes exited. A regression selection covering 100 test files returned 1,258 passes, two skips and 345 passing subtests.

The `bsa_check_shared_measurements` templates for 507 and 509 channels remained unverified when blank. Both passed synthetic clean and loaded logs. A zero door pressure difference failed the direction check. Opposing 9% errors in outlet and transfer readings failed the residual check. The fan envelopes, losses and operating conditions were exercise assumptions. Neither issue verifies the actual product capacity, installation, support, frost protection, door grilles, re-entry, odour, site air speeds or noise. Unconditioned spaces have no thermal or comfort result. This is a development regression with no blind score.

## Separate exhaust survey and source air

Adapted the makeup priority, largest adjacent space and zone contribution calculations in [create_exhaust_fan.rb](https://github.com/NatLabRockies/openstudio-standards/blob/a3cf6031cb0e7d88ec1f230d8dd6c74a16c51d6a/lib/openstudio-standards/hvac/exhaust/create_exhaust_fan.rb) from OpenStudio(R) standards to [exhaust.py](../src/bsa/roomair/exhaust.py). See the [revision, original hashes and changes](../src/bsa/roomair/ventilation-source.json) and [licence](../src/bsa/roomair/ventilation.LICENSE). The new calculation uses area only within one verified floor and the task's use priority. It restricts adjacency to a real opening between two spaces and charges the full flow to the supply side. It reuses [BSA transfer sizing](../src/bsa/field/transfer.py) with zero credit for an unknown undercut. [IFC fixture matching](../src/bsa/split_system/ifc_exhaust.py) checks type, placement and containment. Consulted [buildingSMART](https://standards.buildingsmart.org/IFC/DEV/IFC4_3/HTML/lexical/IfcSanitaryTerminalTypeEnum.html) on fixture names and the [EnergyPlus reference](https://bigladdersoftware.com/epx/docs/25-2/input-output-reference/group-fans.html) on zone exhaust accounting. No default rates, regulations or sample buildings are included in this source adaptation.

Ran [survey-ifc-air and bsa_survey_ifc_air](workflow/SHARED_AIR.md#separate-exhaust-survey) and shared source intake on the original KIT development IFC. All three gave the same two door routes and 20 L/s total. The model has no typed sanitary terminals. The exercise used the explicit fallback of 10 L/s per compartment. Each proposal requires 67 cm² of clear area at a maximum 1.5 m/s. A protected door returned an unresolved makeup route. Source intake with survey data alone stops before HVAC issue. These are proposed openings subject to fire, acoustic and site approval. The [fixture and door tests](../tests/test_exhaust.py) include IFC2X3 and IFC4, rotated and disputed locations, cumulative makeup, barriers and insufficient aperture. The survey, room scope, shared design and alternative regressions passed 126 tests.

## Filter duty and sizing on both shared air paths

Rechecked [Wenta Fan.cs](https://github.com/ModelTok/wenta/blob/3e2e2577d6b042c53883f2fe3b8214dddae78ac9/csharp/Wenta.Core/Fan.cs) against [the recorded MIT source](../src/bsa/plant/wenta.json). The original SHA-256 still matches `3cc0cb3c24948b0b8fee1278b816d1ac6df6f3f1f77baeba73c104a23b2d8f4f`. Used the attributed [pressure interpolation and electrical power](../src/bsa/plant/wenta.py), the existing [discrete duct search](../src/bsa/plant/pressure.py) and [fan heat and coil calculations](../src/bsa/plant/duty.py). Compared the [EnergyPlus fan reference](https://bigladdersoftware.com/epx/docs/8-7/engineering-reference/air-system-fans.html) and [room split solver](../src/bsa/split_system/performance.py). The latter finds the operating point on a fixed fan setting. A shared [constant-volume design](../src/bsa/plant/bank_filter.py) requires a declared control envelope. BSA resolves each loaded path and fan input at the specified flow with the separate filter increase and project reserve. No additional runtime, fan rating or standard allowance imported.

Used the [optional project condition](workflow/SHARED_AIR.md#filter-resistance-and-controlled-flow) on the existing KIT development IFC, with an assumed 5 Pa on each stream in addition to the 30 Pa reserve. The peak additional fan electrical input includes both fans. Recomputed supply fan heat, coil and reheat duties. Retained the clean condition for the annual simulation. The new report and system schematic distinguish pressure targets, loaded state and available cap. A numerical screen at either duty does not establish field performance.

The [synthetic selection tests](../tests/test_shared_air.py) reproduced a clean-only network failing the loaded pressure test, a repair by resizing, a change of handler and a case with no feasible selection. Retained the split and earlier shared readbacks. The [separate reader](../benchmarks/independent-hvac/check_shared_balance.py) checks the pressure table, per-path loss, branch duties, actual duct capture, electrical inputs, original sizes and amended drawings. The station tool checked separate synthetic clean and loaded logs against the same sealed package. A single 3 Pa increase at AH02W/E exceeded its remaining pressure margin even though it stayed within the 5 Pa static screen. See [field regressions](../tests/test_bank_measurements.py).

Issued from the original KIT IFC and two development briefs through `bsa_deliver_hvac`, with a sealed predecessor for the change. The two manifest digests were `b5dd4160623715cfc18bd80dc600e24025813a93926070b36d809c84cf537647` and `9f7748f5df328773e83727b3cf4e54308093dda24915bcb4f81af096ee8375fe`. Increasing one room from three people to nine changed its supply from 120 to 170 L/s and one pair to two. The [independent revision review](../benchmarks/independent-hvac/check_service_revision.py) checked the other 16 offices. The controlling loaded pressure margin after reserve was 1.963 Pa initially and only 0.056 Pa on revision. DEA01W measured 355 mm in the revised capture. Both runs need supplier and commissioning checks. Estimated clean annual electricity rose from 19,945.98 to 22,844.05 kWh under the change. No measured saving was claimed.

Revit returned 392 and 420 physical ports, 38 and 40 connected terminals and 124 and 133 scheduled flow values, with no open ports or zero assigned terminal duties. AutoCAD reopened eight drawings in each issue. Inspected changed plots and compared unchanged renders with the previous development issue. `bsa_review_plant` replayed the 30 and 34 page reports. The broader regression run passed 1,223 tests with two skips and 345 subtests. These results cover the specified office scope and the controlled pressure scenarios. They do not qualify as a fresh independent trial.

## Shared air schematic and synchronized survey

Reviewed [Wenta Balancing.cs](https://github.com/ModelTok/wenta/blob/3e2e2577d6b042c53883f2fe3b8214dddae78ac9/csharp/Wenta.Core/Balancing.cs) against the [existing port](../src/bsa/plant/wenta.py), [project pressure limits](../src/bsa/plant/pressure.py), [cooling traverse](../src/bsa/split_system/field.py) and [logger reader](../src/bsa/split_system/air_log.py). Reused the MIT source already adapted in the repository with [file digests and changes](../src/bsa/plant/wenta.json) and [licence](../src/bsa/plant/wenta.LICENSE). The schematic gives balancing losses. Damper opening requires a product curve. Consulted [ASHRAE Handbook Applications 2019 chapter 39](https://handbook.ashrae.org/handbooks/A19/IP/A19_Ch39/a19_ch39_ip.aspx) for the distinction between equipment, distribution and field checks. The project screens retain BSA's existing criteria. No handbook text, new external solver or instrument data were imported.

[Stations](../src/bsa/plant/bank_field.py) follow the reopened circuit, including intermediate heat and downstream duct sections. [M-201 onwards](../src/bsa/plant/bank_schematic.py) shows takeoff order, design flow, governing runs, necks, weather air and balancing duty. A first prototype mistook the extra section at a heater for a main. Path continuity, role and volume now govern the trace. [The external reader](../benchmarks/independent-hvac/check_shared_balance.py) starts at the actual terminal, counts fittings through the physical capture and checks marks, branch sizes and flows in the AutoCAD exports. Its rectangular survey bound check is specific to this development IFC. [The field review](../src/bsa/plant/bank_measurements.py) checks both fan curves at each recorded volume and compares simultaneous samples, with [CLI and MCP instructions](workflow/SHARED_AIR.md#shared-air-measurement-plan).

Issued the retained KIT development floor and its occupancy change from IFC, brief and EPW through `bsa_deliver_hvac`. Replayed both via `bsa_review_plant`. Transfers for the two reviews were `178dcd61d5b8fa8a50545ed059e139214e6abe0766f48c6b1f58af51520c24b1` and `0d88909e8ca164b789fd6f45a6e0dc12347bb22f306b7704b976b871c3dd3a3c`. Independent Revit and AutoCAD reads covered 392 then 420 ports, 196 then 210 pairs, 38 then 40 terminal paths, 124 then 133 displayed flow cells, four drains and eight drawings per issue. No open ports, zero-duty active terminals, straight overlaps or host warnings were found. The six earlier plots per issue matched the reviewed rasters. Inspected all four new schematic plots and the measurement pages in the 29- and 33-page reports. AutoCAD PDF metadata produced duplicate PageMode warnings. Both job instances exited. The checker reproduced the 17 office scopes, 204 traverse positions at height, four outdoor systems and the unchanged annual results of the previous run including the comfort decline in the changed room. Five other spaces remain outside that programme.

The CLI produced 487 then 489 logger channels and rejected the first map on the revision. Via `bsa_check_shared_measurements`, four synchronized synthetic samples on the first package passed the numerical screen at design values. Two supplies with opposite alternating 25 L/s errors kept their means and total yet failed six checks. One 7% intake reduction failed the outdoor share in four rooms. Three fast readings together failed one traverse. A missing return stayed pending. A 67 Pa increase failed both static and margin checks. None gives field approval. See [station regressions](../tests/test_bank_measurements.py) for out-of-curve, nameplate and timing tests. No transfer was edited. These are development exercises only.

Separately tested the preceding scale change on the Windows source archive from `dc30d4b9`, SHA-256 `d6d037dc118ed184bad2a63c83a8f0714489e0468da742b497666d82ec8c636c`. One Setup.cmd run with fresh profiles, no developer tools on PATH and the installed licensed hosts reproduced the two reviewed sample sheets, eight rooms and 47 rows. Verified 4,161 source files and Revit exit. This installer check predates the shared survey changes.

## Native air plan and DWG scales

Compared the current [BSA storey writer](../src/bsa/_bim/native_storey_views.py) and [residential DWG checks](../src/bsa/_cad/residential_cad.py) with the [pyRevit placement helpers](https://github.com/pyrevitlabs/pyRevit/blob/960e6d827d8ffe9a1955a860bcadc89b128e0f17/pyrevitlib/pyrevit/revit/db/create.py) and the [pinned ezdxf viewport transformation](https://github.com/mozman/ezdxf/blob/v1.4.5/src/ezdxf/entities/viewport.py). The former aligns a view to one corner or the centre and depends on pyRevit's library context. BSA uses its existing [private runner](../locks/pyrevit-runner-windows.json) as the host adapter. No GPLv3 pyRevit library code was copied. Used the Autodesk [view overrides](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/ee90e635-7a78-3d14-9159-23a87f1655cc.htm) and [viewport outline](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/034750ce-be6c-456b-7f3f-ee0ab5b5e2c0.htm) API. BSA checks view labels separately because the viewport box excludes them.

The [layout](../src/bsa/_bim/storey_layout.py) uses the room boundaries, leader endpoints and selected member extents in crop coordinates. It adds a whole-floor key plan when a detail improves linear scale by at least 25%. Both are native views. [DWG verification](../src/bsa/_cad/storey_viewports.py) reads actual paper viewports and independently projects all four locator edges. The merged key plan can have a model-space offset. The checks include scale, paper margins, title clearance, active crops and the visible terminal. The lower-right title reservation is a layout assumption for the supported frame. Another title family or a different arrangement needs visual review.

Ran `bsa coordination issue-air-floor` twice on Autodesk's installed Golden Nugget ground floor using the [bound order](../benchmarks/issued-revision/golden-nugget.json), then `--prior` with the first issue. The 1:50 original is now a 1:25 plan with 3.5 mm notes and a 1:100 index. AutoCAD measured 740.849 by 412.676 mm and 244.439 by 291.515 mm respectively. In the first layout trial the duct colours plotted solid black. View-specific overrides removed the projected duct fills for members in scope. Both final pairs of AutoCAD plots were reviewed. Eight rooms, 83 primary members, 53 alternatives and 47 scheduled rows retained their scope. The modification preserved 79 physical edges, both viewport identities and all ten labels. Moving the outlet 300 mm changed its branch length from 257.37 to 557.37 mm and both terminal and duct annotations from 41.67 to 50.00 L/s. This exercise covers a specified branch and existing sample equipment. Other sample zero-duty members remain reported as found.

The [separate operator](../benchmarks/issued-revision/native_operator.py) opened byte-identical copies against the original architectural link, exported both revisions again and closed both task sessions. The [14 independent checks](../benchmarks/issued-revision/grade.py) all passed on each. All four AutoCAD plot rasters matched the reviewed originals. The [new tests](../tests/test_storey_layout.py) include rotated axes, missing members, duplicate and overlapping views, wrong scales, displaced paper views and missing locator geometry. In the wider run a Windows room test dropped empty Git configuration values on restoring the process environment. Scoping the mock to Python fixed the reproduced failure. The same 17 test modules then passed 130 tests and 289 subtests.

## Coincident sound and outdoor locations for shared air handlers

The [new calculation](../src/bsa/plant/bank_exterior.py) reuses the previously integrated [iso9613 and Acoustic Toolbox methods](../src/bsa/split_system/upstream.json). It restores the exact sphere area constant when allocating the remaining budget after a reserve. The cooling value for each heat pump comes from the ERQ table below. Reviewed [AHRI 260-2024 sections 1 and 4.2](https://www.ahrinet.org/sites/default/files/AHRI%20Standard%20260-2024%20%28SI.I-P%29.pdf) for the distinction between ducted, casing and free terminal ratings. Treat combined ratings as indivisible. No new external source code, standard, manufacturer document or licensed dataset enters the distribution. The [example](../benchmarks/independent-hvac/outdoor-sound.json) uses three distinct assumed procurement ceilings at 65 dBA per air handler. No certification, measured sound or compliance is inferred.

The [location search](../src/bsa/plant/bank_dx.py) now accounts for casing, intake and relief emissions at their separate native coordinates. It screens near-field locations and sums energies across all co-operating sources at each window centre, retaining the independent heat pump check. [M-401](../src/bsa/plant/bank_exterior_sheet.py) shows pair positions, working envelopes, run dimensions and receiver contributions. The report identifies the basis by source. The [independent reader](../benchmarks/independent-hvac/check_shared_dx.py) reconstructs terms from the original IFC and host capture, verifies the editable plan and schedule against the model and checks report values. [Regressions](../tests/test_bank_dx.py) cover budget exhaustion, missing contributions, changed coordinates and retained scope on amendment.

### Development evidence

Replayed the same [paired exercise](workflow/SHARED_AIR.md#concurrent-outdoor-sound) below with the additional sound budget. The old arrangement produced 53.300 dBA with all sources included. The target of 55 dBA less 2 dB reserve excluded it. The selected location extended two pairs from 8 to 10 m each, retaining the other two at 5 m. This adds 8 m of copper across the two services compared with the former runs. The current simulation uses the same effective COP and does not model that length penalty. The 16 sources and 206 windows yield 3,296 contributions. At o154201 the recomputed simultaneous level was 52.3403 dBA, leaving 0.6597 dB beyond the specified reserve. The values remain sensitive to assumed sound power, shielding, reflections and background.

The default MCP `bsa_deliver_hvac` issued two versions from the same IFC and weather, with `revise_from` and the transfer digest on the second. Both `bsa_review_plant` replays succeeded. Reviewed twelve AutoCAD plots, the concurrent sound pages in the 27- and 31-page reports and the change table. The independent [paired checker](../benchmarks/independent-hvac/check_service_revision.py) initially rejected the sixth drawing. It now derives mandatory sheet counts from the brief and plant count and still requires equality of all drawing digests. Replayed the untouched transfers. The two captures have 196 and 210 physical pairs, 38 and 40 terminal paths, 124 and 133 flow cells, 34 openings and four gravity lines each. Both have zero open ports, unexpected zero terminal flows, straight overlaps or host warnings. All job-owned Revit processes exited.

The increased office occupancy drove outdoor air from 1,114 to 1,381 m³/h and total supply from 6,318 to 6,498 m³/h. Minimum fan allowance fell from 36.96 to 31.74 Pa. The independent annual replay returned 19,945.977 and 22,857.647 kWh, with hourly peaks of 20.964 and 22.513 kW. The affected room gained 3.72 percentage points in estimated reach and lost 17 and 39 comfortable hours at the two study velocities. Sixteen other rooms passed the change protections. These are developer checks on selected offices. They do not cover the entire building or count toward the blind trial. The 82-module regression ran 1,085 tests with two skips and 260 subtests before the paired reader update. The six focused modules passed 116 tests after that update.

The clean Windows installation of the preceding paired build at `3e977021` used source package SHA-256 `bb8dc1f17d4007e7998ea7cc8f17ff4dcba5b633b0e319c846781b9f9cbb4dc1`. The parity check matched 4,153 files. Setup opened the installed Autodesk sample, issued eight linked rooms, 47 scheduled members, two sheets and two DWGs, verified both native formats and exited Revit. Visual review found an opportunity to enlarge the main plan while retaining distant services. The clean trial predates the additional acoustic budget.

## Reversible pairs on shared air handlers

The [BSA pairing screen](../src/bsa/plant/bank_erq.py) records source URLs, file SHA-256 values, pages and rating conditions for the Daikin [ERQ-AW1 product table](https://www.daikin.eu/en_us/products/product.table.html/ERQ-AW1.html), [outdoor unit manual](https://www.daikin.eu/content/dam/document-library/installation-manuals/ERQ-A7W1B_4PWEN51323-1B_Installation%20manuals_English.pdf) and [EKEACBVE / EKEXVA manual](https://www.daikin.eu/content/dam/document-library/installation-manuals/opt-and-acc/ekeacb/EKEACB.EKEXVA_Installation.Operation%20manual_4PEN724517-1C_English.pdf). These are manufacturer references for a limited set of physical facts. No manuals, product drawings, proprietary code or OEM selection software are distributed. The [study fragment](../benchmarks/independent-hvac/paired-air.json) identifies the assumed field AHU coils, tapping locations, availability fractions, local reheat capacities and proposed platform. Confirm all of these for a project, including the refrigerant and statutory conditions.

The [layout and replay](../src/bsa/plant/bank_dx.py) reuse the [acoustic implementation](../src/bsa/split_system/sound.py) adapted from iso9613 and Acoustic Toolbox under the [recorded licences, revisions and hashes](../src/bsa/split_system/upstream.json), plus BSA's existing native pipe authoring, mixed air and gravity checks. The [controller](../src/bsa/plant/bank_startup.py), [installation drawings](../src/bsa/plant/bank_dx_sheet.py) and paired equipment model are maintained in BSA. EnergyPlus remains the pinned simulator. Reviewed its [extended SQLite report](https://bigladdersoftware.com/epx/docs/9-6/output-details-and-examples/eplusout-sql.html) and tested the system-step maxima returned by the installed 25.2 engine. There is no new runtime.

In the initial KIT development trial the 52 dBA condenser budget rejected shorter runs. Four window-screened outdoor units needed two 8 m and two 5 m pairs. All six default annual trials failed. The delivery stopped before native issue. Diagnosis on the retained selective trial found short cooling peaks of 12.35 kW on two 11.4 kW units and central reheat over its separate rating. The hourly means alone hid these spikes. The new search retains the initial overload by unit and component. With bypass available it limits unoccupied operation and re-solves air temperature and moisture before applying the zone supply. A repeated full delivery selected the seventh trial, with 2, 4, 22 and 21 minutes of limited operation in the four simulated systems. The independent calculation of cooling and heating electricity uses the common COP assumptions. Central resistance reheat, branch heat and fans are accounted separately.

The first change from three to nine people in one office stopped during common peak sizing. The supported DX handlers could not serve that band under the common reset. The [revision path](../src/bsa/plant/bank_response.py) now recalculates requirements directly from the amended programme and original IFC identities when no common route survives. It can re-establish prior group boundaries with permitted local heat. Without a matching prior issue, permission or a valid service plan the hold remains. There is no project-specific authoring script or change to the permitted equipment.

In the repeated simulation the first revised geometry overloaded all four systems at short time steps. Capping preconditioning cleared capacity but reduced the occupied-comfort hours in three unchanged rooms. The first seasonal adjustment still lost hours in two of them. Of six annual trials only three protected the other 16 rooms and passed both speed checks. The final trial reduced outdoor demand from 1,406 to 1,381 m³/h relative to the preceding winter-reset trial by increasing the supply fraction to the governing room. It saved 362.75 kWh relative to the first acceptable changed design. Do not compare the two occupancies as an efficiency saving. The earlier packaged-air exercises also used a different reheat boundary.

Ran `bsa_deliver_hvac` from original architecture, programme and common EPW for the known KIT offices, then with `revise_from` and the recorded transfer digest. Reused the mixed-air study, [paired input fragment](../benchmarks/independent-hvac/paired-air.json) and the existing [revision exercise](workflow/SHARED_AIR.md#change-an-issued-floor-programme). The prior release procedure is unchanged.

In the reopened issues the supply to the amended room rose from 120 to 170 L/s. A single OMNI10 supply and return pair became two OMNI8 pairs at 306 m³/h per terminal. The affected AHU moved from 1,746 to 1,926 m³/h. Its supply path rose from 346.82 to 356.87 Pa. Intake and discharge ducts changed from 200/200 to 224/250 mm. The four paired line installations and four local drains remained in position. Only the affected handler changed condensate production.

The two physical captures had 392 then 420 ports, 196 then 210 pairs, 38 then 40 terminal routes, 124 then 133 flow cells and 34 wall penetrations each. No open ports, zero-duty active terminals, straight overlaps or host warnings appeared. Reviewed all ten AutoCAD plots, including both pipe registers and the 612 m³/h room total on the amended control sheet, plus the heat pump, short-step and change pages in the 26- and 30-page reports. The [independent DX reader](../benchmarks/independent-hvac/check_shared_dx.py) reproduced the four circuits, 206 opening centres and peak 51.6547 dBA with exact hemispherical area, within 0.01 dB of the rounded divergence convention. It checks separate gas and liquid connections, their elevations, actual lengths, nominal diameters, equipment marks, catalogue thermal bounds, control interventions, drawing rows and resistance heat accounting. The production trace separately checks both outer and inner diameters against the requested copper sections.

The first independent transfer check failed when it sorted sheets instead of following the issued sequence. The reader now binds the saved order to the exact set and hashes of submitted DWGs. Tested rejection of reordered, replaced and additional drawings without modifying the issue. The [earlier packaged system](../benchmarks/independent-hvac/check_shared_condensate.py) still fails the full trace on four absent pairs. The separate four-office split regression reopened with 80 ports and eight paths. Its four plotted sheets matched the previously reviewed rasters pixel for pixel.

The [paired room reader](../benchmarks/independent-hvac/check_service_revision.py) checked every unchanged office and the electrical boundary with separate captures and pythermalcomfort 4.8.1. The estimate changed from 19,945.98 to 22,857.65 kWh and the hourly peak from 20.964 to 22.513 kW. Worst occupied shortfall stayed at 33.47 h. The lowest comfort share at 0.20 m/s stayed at 81.55%. In the changed room, passing hours out of 3,285 fell from 2,994 to 2,977 and from 3,130 to 3,091 at 0.10 and 0.20 m/s respectively. The new distribution increased calculated reach coverage from 86.94% to 90.65%. These are simulated values under the common comparison climate. Both transfer manifests still require review. Full platform design, real product availability, airflow measurements, support reactions, intake recirculation, other outdoor sources and downstream waste are unverified.

Reproduce on the private development inputs with the [shared-air commands](workflow/SHARED_AIR.md#paired-outdoor-units). Run the transfer check once for each version, followed by the paired check using the independent reader environment.

```text
python benchmarks/independent-hvac/check_shared_dx.py MODEL BRIEF ISSUE CAPTURE MANIFEST_SHA256
python benchmarks/independent-hvac/check_service_revision.py MODEL FIRST CHANGE --captures FIRST_CAPTURE CHANGE_CAPTURE
python -B -m pytest -p no:cacheprovider -q tests/test_bank_dx.py tests/test_bank_response.py tests/test_bank_revision.py tests/test_independent_hvac.py
```

The 81-module regression passed 1,069 tests with 260 subtests and skipped two opt-in host cases. Both opt-in modules then passed 43 tests with actual Revit and confirmed process exit. These tests use known buildings or controlled fixtures and earn no blind credit.

## Local gravity drainage for field air handlers

Reviewed the pinned [fluids 1.3.1 Manning implementation](https://github.com/CalebBell/fluids/blob/1.3.1/fluids/open_flow.py) and [equation](https://fluids.readthedocs.io/fluids.open_flow.html#fluids.open_flow.V_Manning). The installed open_flow.py SHA-256 was `d7cbb783652572cb85573a7e82a0ab1754bbdb8734c195986110b6c85bbec8d7`. A separate call with hydraulic radius 0.005 m, grade 0.02 and n of 0.011 gave 212.58112 L/h in a half-full 20 mm bore. [BSA hydraulics](../src/bsa/plant/condensate.py) reproduced it. Reused that implementation, the [native pipe and port audit](../src/bsa/split_system/audit.py) and the existing Revit and AutoCAD bridges. No new upstream source or runtime. The [shared route search](../src/bsa/plant/bank_drain.py) and [change protection](../src/bsa/plant/bank_response.py) are BSA code. The tapping, pipe assumptions and local air break are declared in the [study brief](workflow/SHARED_AIR.md#local-condensate-connections).

Ran `bsa_deliver_hvac` on the known KIT offices and their occupancy change with a separate manifest digest. The first revision stopped before authoring because prediction dropped the drain data. After correcting the candidate projection, reran into a fresh work directory and preserved the failed attempt. The revised search compared seven annual runs. Three protected all unchanged rooms. Rebuilt and reopened the selected system, then replayed each delivery with `bsa_review_plant`.

The [separate reader](../benchmarks/independent-hvac/check_shared_condensate.py) checked the two transfers, Revit and AutoCAD captures, 8,760 hourly EMS drain samples per handler, M-502 text and performance PDFs. The 17 offices had 360 then 388 ports, 38 then 40 terminal routes and four gravity connections in each issue. Reviewed all eight plots and the drain and change pages of the 23- and 27-page reports. Raising one room from three to nine people kept all four 900 mm runs and 18 mm drops. AH01W's peak hourly mean rose from 4.56962 to 6.18064 L/h and annual mass from 1,302.66 to 2,206.54 kg. The other three duties were unchanged. Both air layouts and annual summaries matched the earlier no-drain runs to 1e-7 excluding the new peak field. Room control and wall opening plot texts matched. Neither run proves site conditions. The full independent service check still failed all four handlers for absent refrigerant pairs. Verified that repackaging the initial issue disclosed that gap with all payload hashes unchanged.

[Fault regressions](../tests/test_bank_drain.py) include blocked access, a detached pipe, incorrect direction, UID substitution, backfall, excess duty, changed receiver and a missing trial projection. A second live run on the separate four-office split regression preserved all 80 ports, eight paths and four plotted sheets. The [independent siting check](../benchmarks/independent-hvac/check_siting.py) confirmed the original positions and 206 window receptors. Development runs only.

## Select a storey from IFC room areas before system choice

Checked the installed IfcOpenShell 0.8.5 placement source and [placement API](https://docs.ifcopenshell.org/autoapi/ifcopenshell/util/placement/index.html), [buildingSMART storey properties](https://standards.buildingsmart.org/IFC/RELEASE/IFC4_3/HTML/lexical/Pset_BuildingStoreyCommon.htm), the existing [ifc2plan adaptation](../src/bsa/split_system/room_scope.py) and [space section checks](../src/bsa/split_system/ifc_footprint.py). IfcOpenShell remains the pinned geometry and schema adapter. [Storey selection](../src/bsa/split_system/storey_choice.py) is BSA source. It preserves missing elevations, checks the block identity and records entrance evidence. No new upstream source or data was bundled.

Ran [survey-ifc-air](workflow/IFC_ROOM_AIR.md#select-a-storey-from-the-task) on the known KIT model with a first-word office glossary. The export gave no designated entrance. The first run held for evidence. A second brief assumed ground-floor access by GlobalId for this exercise. Five storeys and 82 rooms were recorded. The basement was below the boundary. Selected office totals were 225.28, 298.32, 298.32 and 0 m² in ascending order. The lower of the two tied floors supplied 17 offices, with five other rooms excluded. Thirteen lacked a direct split axis. The normal delivery MCP selected the authorised shared alternative and reopened the RVT and three DWGs. All three plots matched the reviewed named-storey run. A 22-page report included the area comparison and entrance source.

The [independent development reader](../benchmarks/independent-hvac/check_shared_air.py) checked this export's gross quantity totals, declared elevations and engineering report against the original IFC. The [host and annual audit](../benchmarks/independent-hvac/check_service_revision.py) reproduced the same scope, 344 ports, 124 flow cells and original design performance. [Tests](../tests/test_storey_choice.py) exercise conflicts, unresolved competing storeys, overlaps, missing evidence, duplicate names, ties and report changes. This exercise concerns offices in a single building. A complete mixed-use installation and blind comparison remain separate.

## Use hourly duty before issuing a split layout

Checked the existing [wind study](../src/bsa/split_system/wind.py), [simultaneous siting solver](../src/bsa/split_system/joint.py), the manufacturer references in [OUTDOOR_WIND](workflow/OUTDOOR_WIND.md), existing source adaptations in [sound.py](../src/bsa/split_system/sound.py) and the pinned [SciPy 1.18.1 MILP implementation](https://github.com/scipy/scipy/blob/v1.18.1/scipy/optimize/_milp.py). The candidate generator, constraints, simulation replay, reporting and receipt are BSA code in [wind_design](../src/bsa/split_system/wind_design.py) and the normal room-air workflow. Keep SciPy and EnergyPlus as the existing maintained engines. No new vendor source, data or dependency was imported.

On the known KIT office split, ran the [delivery MCP](workflow/COORDINATION_TOOLS.md#deliver-a-room-hvac-design) from the original IFC, brief, EPW and a deliberately less favourable adjustable initial position for one room. This is a controlled repair test. The initial proposal was evaluated before authoring. BSA moved the Z004 bay and rotated the proposed discharge from 90° to 105°. Combined axial exposure fell from 200 to 191 unit-hours in both annual models. Z004 fell from 12 to 3, with unchanged counts for the other three rooms. Estimated peak combined window sound fell from 46.206 to 45.102 dB(A). The model does not apply a wind correction to electricity or capacity. Separate replay of the normal initial and revised designs retained their positions when local options conflicted with the joint constraints.

Verified all four AutoCAD plots and the new report page. The transfer had 80 ports, eight terminal paths, four condensate routes, 16 flow cells and 987 editable CAD entities. No host warnings or manual corrections. The [independent reader](../benchmarks/independent-hvac/check_siting.py) used the frozen survey geometry, brief, both seasonal SQL records, window volumes, reopened machine centres and rear ports. Recalculated 206 receiver bounds and checked bearings, annual counts, CAD labels and report entries. To repeat with a project transfer and separate receipt digest, run `python benchmarks/independent-hvac/check_siting.py input.ifc brief.json Siting Siting-work/check DIGEST`. The [regressions](../tests/test_wind_design.py) cover changed bearings, false duty, site-data gaps, per-speed coverage, increased sound, conflicting installations, line lengths and changed fan duty. Field airflow, local recirculation and equipment rating remain under review. This trial has no blind comparison credit.

## Reopen both shared deliveries from a clean installation

One run of Setup.cmd from commit `3e0914784279b9604d1237fa0ec4dbbab75b253c`, source archive SHA-256 `d9007e99a901c7ce82590bea87d2ef8506bdc78ffb8e73181ef3e062804128f1`, restored a clean set of Windows dependency profiles and caches. Python, pip, py, Git, Node and BSA were absent from PATH. Licensed Revit and AutoCAD 2027 were available. Checked all 4,136 committed members and both provenance files. The installation exercise reopened eight rooms, 47 schedule members and two example drawings. Both plots matched the previously reviewed renders.

The installed CLI and MCP ran the [delivery workflow](workflow/COORDINATION_TOOLS.md#deliver-a-room-hvac-design) with the known KIT office brief and the original IFC. Thirteen of the 17 offices lacked a direct split axis. The brief permitted shared plant, with five other spaces excluded. The first CLI submission used the station request validator. The MCP change used its original transfer digest. No project-specific authoring script or manual repair was needed. Revit exited after each operation. All six AutoCAD plots matched earlier inspected plots and were reviewed again. The PDFs have duplicate PageMode metadata. The 21 and 24 page performance reports agreed with earlier renders apart from pages referencing the new file identities.

The independent [revision check](../benchmarks/independent-hvac/check_service_revision.py) now accepts specific host capture directories. It reuses the repository's [port traversal](../benchmarks/independent-hvac/ports.py) and independently compares reopened flow cells to the issued duties. No additional engine or upstream code was added. Run with the reviewer interpreter and its existing dependencies from the repository root.

~~~powershell
python benchmarks/independent-hvac/check_service_revision.py input/model.ifc submission/First change/Revised --captures draft/initial/check draft/change/check
~~~

Both fresh reads had zero open ends, assigned zero-flow terminals, straight overlaps or warnings. The check found 344 then 372 ports, 38 then 40 terminal paths, 124 then 133 schedule cells and 34 wall openings each. Matched 1,461 then 1,529 editable CAD entities. Supply and return each rose from 6,318 to 6,498 m³/h. Office 204 changed from three to nine people, one to two outlet pairs and 120 to 170 L/s. Calculated coverage rose from 86.94% to 90.65%. Comfort hours fell from 2,994 to 2,977 and 3,130 to 3,091 at the two assumed velocities. No other office lost compliant hours. Simulated HVAC electricity rose from 18,491.871 to 21,102.013 kWh and minimum pressure reserve fell from 36.963 to 31.735 Pa. These are development results with assumed packaged equipment, without field readings, complete DX services or construction approval. The installation predates the subsequent automatic siting and storey changes.

## Deliver and reopen a room design from the project sources

Checked the pinned [ezdxf 1.4.5 entity reader](https://github.com/mozman/ezdxf/blob/v1.4.5/src/ezdxf/sections/entities.py), BSA's [editable entity comparison](../src/bsa/_cad/drawing_document.py), [independent host capture](../src/bsa/_bim/revit_services.py), [physical issue audit](../src/bsa/plant/issue_audit.py) and the package replay below. The reader alone cannot attest to a particular saved model, its schedule or the plotted set. [Delivery](../src/bsa/roomair/delivery.py) is BSA source. It uses existing adapters for Autodesk applications. No new foreign code, catalogue entries or runtimes were required.

The [single command](workflow/COORDINATION_TOOLS.md#deliver-a-room-hvac-design) ran on the known four-office KIT regression from the original IFC, project brief and hourly weather. The first issue used the CLI. Its saved package and manifest digest were supplied to MCP with the changed brief for the second. No project-specific authoring scripts, manual edits or operator repairs were used. The scope excludes the rest of the floor. Each issue had 80 reopened service ports, eight traced terminals, four condensate paths and sixteen schedule flow cells. All eight AutoCAD plots were inspected. Compared 987 initial and 983 revised editable entities with the source drawings. The new captures showed no open connections, assigned zero-flow terminals or straight overlaps. The outdoor wind and product-rating reviews remain open. The approval flag stays false.

Four earlier handoffs also passed the fresh comparison across 876 ports and 14 DWGs. Revit enumerated some connectors in a different order. Every keyed port, owner, table and system remained equal. [Fault tests](../tests/test_hvac_delivery.py) vary ports, flow tables, paths, overlaps, receipt contents, DWG identities, drawing geometry, input data and host exit. Failures withhold the output and retain the working evidence.

A prior installation check used committed source `68b82c20ef3d2c2d973e5d15c88fce664e8bf2bc`, archive SHA-256 `ea26f434c85df77211eb34bf87359c8b9a881e731548d88a27175dec55a82f25` and [clean_release.py](../benchmarks/whole-floor/clean_release.py). One Setup.cmd completed in empty dependency profiles without Python, pip, py, Git, Node or BSA on PATH, with existing licensed applications. Reopened eight rooms, 47 schedule members and two sheets. Both plots were inspected. The floor view has heavy lines and substantial unused area. The installed MCP verified 893 files across four existing review copies. This check predates the integrated delivery command.

The first revision attempt stopped on Windows access error 5 during the reviewed-directory rename. No partial delivery was published. The full retry passed in another working directory from the same sources. The independent [readback](../benchmarks/independent-hvac/ports.py) found matching supply and return of 2,512.8 then 2,937.6 m³/h. Recomputed contributions at all 206 window receptors. The three unmodified offices retained their simulated comfort hours at both airspeeds. The promotion helper now retries transient Windows rename failures for a bounded period and rechecks both sources and package before each attempt. Tests cover contention, persistent failure, other IO errors, intervening edits and a newly arrived user directory. On the separate 17-office task without permission for shared plant, MCP retained all 13 missing installation axes and the source survey, returned a hold and created no delivery.

## Portable native HVAC review copies

Compared the existing source release builder, handoff evidence, [drawing verifier](../src/bsa/_cad/drawing_document.py), [shared replay](../src/bsa/plant/bank_review.py), [split revision snapshot](../src/bsa/split_system/revision.py) and [native certificate](../src/bsa/plant/issue_audit.py). A source release and a private model issue have different inclusion rules. The [local package](../src/bsa/roomair/transmittal.py) uses these existing native and analytical checks and Python standard-library file operations. No new upstream dependency or licensed model content was imported.

Exercised [both CLI and MCP](workflow/COORDINATION_TOOLS.md#local-hvac-review-package) on initial and changed KIT split and shared issues. Matched all 893 source artifacts and the four separate receipt digests. Reopened the four RVTs and 14 AutoCAD drawings from the packages. No warnings, open ports, straight overlaps or zero terminal assignments were reported. The plotted PDFs were byte-identical to the inspected issue plots. A split change using a relocated first issue reproduced its choices and revision record. Independent shared-air calculations from the packaged pair matched the original duties and annual results. The package preserves review and hold states. Tests reject changed receipts, lost, renamed, linked, added or modified files and source changes during copy. No coursework, model or private receipts were transferred to the repository.

## Reduce excess outside air and branch heat after a programme change

Rechecked the existing [mixed-air model](../src/bsa/plant/bank_control.py), [BSA plant selection](../src/bsa/plant/banks.py) and EnergyPlus 25.2 controller and timestep sources below. The critical outdoor fraction follows from the project outdoor minimum and each room's selected supply in a common mixed-air system. Reuse the existing solver and independent psychrometrics. The [additional search](../src/bsa/plant/bank_energy.py) is BSA code. There is no new external implementation or installer dependency.

In the [KIT replay](workflow/SHARED_AIR.md#check-the-energy-cost-of-a-recovered-design), reducing winter heat requests saved 179.65 kWh. Raising the critical room flow and reselecting the system saved another 138.25 kWh. Reopened and checked the changed RVT, 372 ports, 40 terminal routes, 133 flow cells, 34 openings, 905 text entities on three DWGs and a 24-page report. Inspected all three plotted drawings. A separate calculation from the IFC, native readback and SQL reproduced 21,102.013 kWh. Regressions include equal controlling fractions, minimum outside fraction, rejection for insufficient pressure or unchanged outdoor volume and cheaper but harmful trials. These measures compare BSA designs on known data only.

## Shared-air revision after a change in service boundary

Reviewed [EnergyPlus 25.2 single-duct reheat](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/SingleDuct.cc#L4318), [zone boundary conditions](https://bigladdersoftware.com/epx/docs/25-2/input-output-reference/group-thermal-zone-description-geometry.html) and the [HVAC manager](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/HVACManager.cc#L285-L302). Keep EnergyPlus as a pinned simulation engine. The single-duct equipment implementation has plant and state dependencies. BSA already has an EMS discharge model, a licensed comfort calculation, physical heater placement, local loss accounting and native readback. No further upstream code was imported. The new bounded heat balance, IFC-identity service recovery and independent-group validation live in [bank_zoning](../src/bsa/plant/bank_zoning.py) and [bank_domains](../src/bsa/plant/bank_domains.py). The separate [KIT checker](../benchmarks/independent-hvac/check_service_revision.py) reuses the independent pressure and thermal checks, with pythermalcomfort 4.8.1 and the per-handler EnergyPlus SQL. Project data and manufacturer material remain external.

The [paired study](workflow/SHARED_AIR.md#office-occupancy-regression) used an existing KIT model. Reopening both native issues found no warnings, open connectors, zero assignments or straight duct overlaps. All 17 office duties, 38 then 40 terminal paths, 34 openings per issue, 257 displayed flow cells and six plots were checked. The changed design needed three additional heaters and 2,928.04 kWh more annual HVAC electricity. The worst unmet time was 33.47 hours in both issues. The independent reader also passed both earlier upper-floor annual issues from the corrected study. It rejected a separate earlier development record whose modulating requests were logged at 1.0 despite an actual setting of 0.7. Preserve that discrepancy. The new tests exercise coupled, shaded, repeated and missing domains, noncoincident peaks, malformed energy records, physical losses despite a thermal pass, winter capacity and recovery. No field readings, product certification, blind result or release credit.

## Anonymous HVAC review packet and pre-reveal lock

Use the existing pinned PyMuPDF 1.26.7 renderer in the separate operator environment. The [page rendering API](https://pymupdf.readthedocs.io/en/latest/page.html#Page.get_pixmap) and [pixmap rectangle operation](https://pymupdf.readthedocs.io/en/latest/pixmap.html#Pixmap.set_rect) allow a raster-only review derivative. Keep this large AGPL/commercial engine external. No upstream renderer source, projects or proprietary reports were copied. BSA owns the packet, masking limits, randomized aliases, source digests, round receipts and fail-closed checks in `benchmarks/independent-hvac/{seals,visual_review}.py`.

On three previously seen development issues, rendered 65 performance pages and 15 native drawing plots at 144 dpi. Compared all 371,136,760 RGB pixels with direct source-page renders. All 1,268,880 pixels in 113 recorded rectangles were neutral grey. All other pixels matched exactly, including every plot pixel. The 12-attempt protocol regression withholds a visible author path, blocks changed pages, verifies every review and rejects identity exposure or incomplete findings on an all-pass verdict. Rendering and numeric comparisons cannot certify human blinding or engineering quality. See [the operator workflow](../benchmarks/independent-hvac/RUN.md#anonymous-plot-and-report-review).

## Pair split plans with the correct service sections

Reviewed [ezdxf drawing layout](https://github.com/mozman/ezdxf/blob/v1.4.5/src/ezdxf/addons/drawing/layout.py) and the existing installation detail grouping. Page transforms alone leave the schedule limit unresolved. Adapted Gabriel Altay's [Hilbert distance implementation](https://github.com/galtay/hilbertcurve/blob/6599899ee2156fe7833b15447325f330cf5b8113/hilbertcurve/hilbertcurve.py) into [sheet_sets.py](../src/bsa/split_system/sheet_sets.py). See the [MIT licence](../src/bsa/split_system/hilbertcurve.LICENSE), [pinned source hashes and changes](../src/bsa/split_system/upstream.json) and [tests](../tests/test_sheet_sets.py). BSA compares rotated orders and axis sweeps, keeps installations whole and checks the reopened schedule positions. No new dependency.

Ran a controlled four-block test with translated architecture from the previously seen [Swiss Dwellings](https://doi.org/10.5281/zenodo.7788422) building 18609. Eight perimeter systems on the same level used one model, two plans, four installation details and two service sheets. Issued with `bsa_issue_room_air`, then reopened with `bsa_reopen_hvac` and replayed with `bsa_review_room_air`. The second read matched all nine native file hashes. It found 80 physical pairs, 16 terminal paths, no open ports, zero assigned terminals with zero flow and no straight overlaps. The issue checked eight gravity routes to proposed air breaks. Reviewed all eight plots and both registers in the 20-page report. The PDF parser warned about duplicate PageMode metadata. Wind and cooling ratings remain on review. This is a drawing regression, excluded from independent testing. No source geometry or host output is included.

## Select a shared system when a direct split installation cannot cover the task

Inspected [OpenStudio Standards system groups and type selection](https://github.com/NatLabRockies/openstudio-standards/blob/a3cf6031cb0e7d88ec1f230d8dd6c74a16c51d6a/lib/openstudio-standards/standards/Standards.Model.rb#L1282-L1303) alongside BSA's facade grid, IFC scope, split and shared design duties, central air balance and native readback. The upstream policy uses baseline classifications such as occupancy, fuel, area and storeys. It cannot determine whether a direct installation axis is available or whether a brief permits shared returns. Reused the existing attributed ventilation, catalogue and duct calculations. BSA owns the [eligibility, load reconciliation and report](../src/bsa/plant/system_choice.py). No new upstream code or prescriptive systems table imported.

Ran the [first office study](workflow/SHARED_AIR.md#office-study) from an original development IFC and one combined brief via the MCP design and issue tools. The original direct system missed 13 of 17 installation axes. Reconstructed the same source scope during the shared review and checked the reopened installation. [Negative tests](../tests/test_system_choice.py) cover the absence of permission, drawing-only limits, missing rooms, changed people or outdoor air, missing or repeated load components and input drift. No sampled building was used.

## Recover declared IFC plan curves for HVAC review

Rechecked [ifc2plan](https://github.com/datarefinerylab/ifc2plan/blob/ece4ca2ab7f6d10f81e03c3f062f306de14fa904/src/ifc2plan/ifc_processor.py#L747-L882), [IfcOpenShell containment](https://docs.ifcopenshell.org/autoapi/ifcopenshell/util/element/index.html), [IFC indexed curves](https://ifc43-docs.standards.buildingsmart.org/IFC/RELEASE/IFC4x3/HTML/lexical/IfcIndexedPolyCurve.htm) and [space quantities](https://ifc43-docs.standards.buildingsmart.org/IFC/RELEASE/IFC4x3/HTML/lexical/Qto_SpaceBaseQuantities.htm) against the existing mesh cuts and named-storey selection. Confirmed the source SHA-256 `ea99374877a0fafc5420a867c0f3d2d6d70d9c69417b15462850eae037ebbc64` and licence bytes against [the existing pin](../src/bsa/split_system/upstream.json). Adapted space_geometry_settings, _polygon_from_edges and space_outline_polygon in [ifc_footprint.py](../src/bsa/split_system/ifc_footprint.py). The [MIT notice](../src/bsa/split_system/ifc2plan.LICENSE) credits Burak Yildiz and Data Refinery Lab. Restricted extraction to the explicit FootPrint representation. Removed largest-fragment and unordered-vertex fallbacks. Added BSA checks for holes, invalid curves, world elevations, distinct gross and net quantities, body extent, storey provenance and selected-space holds. No new runtime, external service, case data or standard text imported.

Ran `bsa_survey_ifc_air` on the three retired input models. The [area review](workflow/IFC_ROOM_AIR.md#compare-room-outlines-and-quantities) covered five visually checked plates and 20 space comparisons. All five former failed cuts provided closed plan outlines, including two with holes. The school still reported 143 space sections. The residential survey still retained 197 review regions. Replayed the 17-office shared change from both saved issues after integrating plan extraction. The three unselected upper-level profile questions did not change that office design. [Geometry](../tests/test_ifc_footprint.py) and [scope](../tests/test_ifc_air_scope.py) tests check conflicts, source heights, holes, broken curves, containment and design holds.

## Recalculate a shared air system after a programme change

Checked [IfcDiff](https://github.com/IfcOpenShell/IfcOpenShell/blob/v0.9.0/src/ifcdiff/ifcdiff.py) at Git blob `343a1074fd97a0649ca29e91b61773ce7bd69632` (LGPL-3.0-or-later) against [split revisions](../src/bsa/split_system/revision.py), shared air controls, model readback and [EnergyPlus EMS](https://energyplus.readthedocs.io/en/v25.1.0/ems-application-guide/ems-application-guide.html). The IFC stays fixed. The differing records are Revit installations, per-branch paths and pressures, seasonal requests and two whole-floor annual runs. Reused the existing ventilation, seasonal controls, occupied comfort and saved simulation readers. New BSA [revision comparison](../src/bsa/plant/bank_revision.py) and [bounded recovery](../src/bsa/plant/bank_response.py) use original space identities, retain supply floors, rescreen equipment and test revised requests only where occupied seasonal discomfort warrants it. No new third-party code, engine or project data imported.

The [development replay](workflow/SHARED_AIR.md#development-replay) used the normal MCP issue, separate native reopen and read-only two-issue review. Eleven alternatives and the reopened year retained the changed demand and protected the other sixteen offices. Three alternatives qualified. The selected one used 21,362.08 simulated HVAC kWh. Checked the physical paths, settings for rooms with and without terminal heat, schedule entries, all three plots and the report. The [revision tests](../tests/test_bank_revision.py) cover breaks in provenance, coverage and unchanged-room checks. [Control tests](../tests/test_bank_response.py) cover a cheaper but failing option, trial isolation, invalid limits and a missing survey. The two opt-in native fault regressions passed with Revit. No field performance or blind comparison inferred.

## Recover plan enclosures around pre-cut inserts

Reviewed the [IFC void](https://ifc43-docs.standards.buildingsmart.org/IFC/RELEASE/IFC4x3/HTML/lexical/IfcRelVoidsElement.htm) and [fill relationships](https://ifc43-docs.standards.buildingsmart.org/IFC/RELEASE/IFC4x3/HTML/lexical/IfcRelFillsElement.htm), the [IfcOpenShell geometry settings](https://docs.ifcopenshell.org/ifcopenshell/geometry_settings.html), BSA's [MOOSAS sources](../src/bsa/_bim/moosas/upstream.json) and existing [MIT ifc2plan adaptations](../src/bsa/split_system/upstream.json). Suppressing Boolean subtraction cannot restore missing parts of an exported mesh. Reused the attributed [filled opening code](../src/bsa/split_system/ifc_section.py) at the recorded revision and factored out mesh construction for a second, common horizontal section. New [jamb, incidence and closure checks](../src/bsa/split_system/ifc_enclosures.py) and the [survey plate](../src/bsa/split_system/enclosure_plate.py) are original BSA code. No new upstream code, runtime or model data imported.

[Executed the survey](workflow/IFC_ROOM_AIR.md#survey-buildings-exported-without-spaces) through stdio MCP on the previously used residential IFC. The run checked the existing project hash, retained unresolved evidence and wrote five review plates. [Regression cases](../tests/test_ifc_enclosures.py) include rotated sections, wrong hosts and storeys, duplicate voids, unhosted envelopes, a gap, a square opening and a window without door access. No space was automatically approved.

## Restore design duties and direct joints before issue

For the two IFC issuance paths, compared the [existing author](../src/bsa/plant/_revit.py), [face verification](../src/bsa/plant/_physical.py), [pipe extension](../src/bsa/split_system/_revit.py), [read-only continuity](../src/bsa/plant/continuity.py), [schedule reader](../src/bsa/_bim/_air_tables.py) and [upstream connector adaptation](../src/bsa/_water/hydro_vendor/upstream.json). The latter retains Thayna Barreiro's MIT source, revision, hash and modification notes for external fitting jobs. A nearest-port search cannot identify a generated design branch or its intended duty. The new [bounded author pass](../src/bsa/plant/_feedback.py) and [saved model checks](../src/bsa/plant/issue_audit.py) are original BSA code. Autodesk documents [joining](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/04ee99c9-f411-aabe-7b87-013a6f9adb1d.htm), [connection identity](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/75b99645-4c94-e9ac-9b2b-2017a5b8ce8a.htm) and the [disconnect operation used in the test](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/bf1b1a52-ae96-d4b7-d2d6-cc43cf57e88e.htm). Revit remains an installed host. No additional upstream code, catalogue, model or runtime was copied.

[Executed checks](workflow/HVAC_JOINTS.md#development-checks) include the fault injection, displaced family rejection and a full KIT shared-air issue with an independent capture and drawing and performance replay. [Offline tests](../tests/test_plant_feedback.py) check distribution at equal total flow, direction, size, route identity, duplicate ports, wrong visible values, grade and changed evidence. M-501 uses the existing [BSA panel geometry](../src/bsa/split_system/terminals.py) and ezdxf readback. [Panel tests](../tests/test_outlet_choice.py) check the note baselines against the divider. The engineering study and original drawing inputs stay outside the repository.

## Coordinate adjacent bend choices on one duct route

Reviewed BSA's [source-driven rectangular bend](../src/bsa/_air/rectangular_elbow.py), [straight clearance](../src/bsa/plant/interference.py), [native fitting grouping](../src/bsa/plant/_junctions.py) and the public routing sources recorded below. Those fitting calls do not allocate a common straight between competing pairs. The new [bounded offset search](../src/bsa/plant/joint_offsets.py) uses the existing [Geometric Tools segment adaptation](../src/bsa/plant/segment.py) and preserves its [source ledger](../src/bsa/plant/geometric_tools.json) and [Boost license](../src/bsa/plant/geometric_tools.LICENSE). The search and production verification are original BSA code. No new external files or dependencies imported.

[Two whole-model runs](workflow/HVAC_JOINTS.md#chain-replays) covered shared straights, a change of angle, a retained obstruction and independent readback. [Tests](../tests/test_hvac_joints.py) also cover retry after collision, search exhaustion, order independence, competing choices and partial rollback.

## Model rectangular duct turns in the native connector workflow

Checked the [existing hollow IFC elbow](../src/bsa/_air/rectangular_elbow.py), the [round sweep writer](../src/bsa/plant/_bend.py) and the fitting sources reviewed below. The IFC author needs wall thickness and cardinal axes. It cannot place or check hosted Revit connectors. Autodesk's [family creation](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API/files/Revit_API_Developers_Guide/Discipline_Specific_Functionality/MEP_Engineering/Revit_API_Revit_API_Developers_Guide_Discipline_Specific_Functionality_MEP_Engineering_Family_Creation_html.html) and [duct connector overloads](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/397c6cd9-1047-03c2-f24f-228780ef9a48.htm) document the host interface. The BSA writer adds constant-section solid sweeps and roll checks, reusing the existing licensed connector lookup and [straight interference check](../src/bsa/plant/interference.py). [Turn translation](../src/bsa/plant/joint_offsets.py) is BSA code. No additional dependency, third-party code, proprietary template, family or case data imported.

In the [residential development run](workflow/HVAC_JOINTS.md#residential-comparison), 38 of 40 rectangular turns passed independent native readback. The [offline suite](../tests/test_hvac_joints.py) covers opposing and parallel legs, reserved lengths, rolled faces, wrong sections, missing permissions and obstructed changes. Revit warnings, open ends and absent fabrication evidence still prevent issue.

## Recover scheduled air duties across native joint revisions

Compared Autodesk's [flow configuration](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/f9d97242-5293-595c-516c-f9e8034b5a07.htm), [connector domain](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/1312512f-c408-f59f-09ed-6c3080b2705d.htm) and [system membership](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/f40dba23-b703-6a37-0e09-7dfcd2eb1955.htm) APIs with the local [plant writer](../src/bsa/plant/_revit.py), [terminal controls](../src/bsa/plant/_preset.py), [port trace](../src/bsa/plant/continuity.py) and [earlier independent review](../benchmarks/independent-hvac/ports.py). Both development models already had numbered systems. Forcing membership could conceal a disconnected branch. [Reconciliation](../src/bsa/plant/reconcile.py) reuses the MIT-based joint writer below and the plant schedule builder. [Air recovery](../src/bsa/plant/air_recovery.py) rechecks the actual component graph after native regeneration. [Equipment changes](../src/bsa/plant/_equipment_flow.py) require explicit authority and a complete family scope. This adds BSA code only. The host documentation is a reference. No additional source, runtime, project data or family assets are distributed.

The [development replays](workflow/HVAC_JOINTS.md#terminal-control-replays) cover 445 active terminals, a retained path-count discrepancy and a [separate check of the saved evidence](../benchmarks/plant/check_staging.py). The [offline regressions](../tests/test_reopen_hvac.py) exercise ambiguous branches, opposing duties, controlled edit scope, altered working files, missing connections and false schedule cells.

## Install and verify native HVAC joints

Compared the [existing elbow route](../src/bsa/_bim/residential_node.py), [family author](../src/bsa/plant/_revit.py), [Revit batch runner](../src/bsa/_bim/revit_batch.py) and [air and drainage traces](../src/bsa/plant/continuity.py) with three public projects. [Thayna Barreiro's routing source](https://github.com/Thaynabarreiro/revit-hydro-designer/blob/c08b5a0f12e40110e230338fce3e55c6781f302b/tools/m6g_rede_final.py) is MIT licensed. The [source ledger](../src/bsa/_water/hydro_vendor/upstream.json) pins commit `c08b5a0f12e40110e230338fce3e55c6781f302b`, input SHA-256 `0a08071cbcdfdcdd08c701eac61def8d9d86ae6ccef0624b51f6435bab896e03` and the [license](../src/bsa/_water/hydro_vendor/LICENSE). [BSA's adaptation](../src/bsa/plant/_junctions.py) of `conector_perto` and `liga` requires an identified free end, orders the tee branch last and records failures. It excludes destructive cleanup and the direct-connect fallback for a missing fitting.

Reviewed [RevitMEPFitting](https://github.com/AlexanderMorozovDesign/RevitMEPFitting/blob/8e38b5387d85651662dc8ddbe47e419fd3e5586b/RevitMEPFitting/Components/Fittings/AddElbowFitting.cs) and [Sprinklers Auto Connector](https://github.com/mahynoursalah/Sprinklers-Auto-Connector/blob/fba8454851da8e8cc599904113c033c90d696f2a/Services/TeeService.cs). Neither inspected tree established a source redistribution license. No code imported. Autodesk's [elbow](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/6f206b7d-f982-bdbd-8342-ed99719e9d81.htm), [tee](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/c261a205-f1fc-8552-6e8f-8c81186b6b6d.htm), [sweep](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/0b9e6079-8c3b-2071-4311-c8c0b0e45ee9.htm) and [connection](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/04ee99c9-f411-aabe-7b87-013a6f9adb1d.htm) documentation guide host calls. The bounded offset solver, face checks, transaction isolation and independent comparison are maintained in BSA. No templates, proprietary assets, case data or new runtime dependencies are included.

The [regression record](workflow/HVAC_JOINTS.md#development-replays) covers both default issue paths, a failed stock fitting control, new swept families, paired offset corrections, incomplete old projects and the [offline fault suite](../tests/test_hvac_joints.py). Two independently reopened default issues had 240 verified physical pairs in total.

## Make a sanitary branch respond to its source and preserve the evidence gaps

Compared the [standalone reader](../src/bsa/_bim/_read_services.py), [storey schedule bindings](../src/bsa/_bim/native_storey_views.py), [split-system drainage screen](../src/bsa/split_system/performance.py) and Autodesk's [direction mismatch guidance](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/System-Name-It-is-not-possible-to-calculate-the-flow-since-the-flow-direction-mismatch-when-trying-to-calculate-flow-for-piping-systems-in-Revit.html). A correctly directed outlet and receiver can both be calculated, leaving no source duty. [PipingSystem.GetFlow](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/949e7120-6845-a62f-6156-b0504e243f84.htm) can also reject a calculation independently of connector readings. These references guide host use. No Autodesk binaries, documentation or project data are bundled.

[Native binding](../src/bsa/plant/_drain_write.py) uses the BSA shared definition pattern for the actual family outlet, including restoration of the private runner's definition file setting. [Validation](../src/bsa/plant/drain_duties.py) uses the existing reciprocal joint trace and a [shared half-full capacity function](../src/bsa/plant/condensate.py) factored from BSA's split code. Compared the upstream [fluids Manning implementation](https://fluids.readthedocs.io/fluids.open_flow.html#fluids.open_flow.V_Manning) in the pinned 1.3.1 distribution. The installed `fluids/open_flow.py` SHA-256 is `d7cbb783652572cb85573a7e82a0ab1754bbdb8734c195986110b6c85bbec8d7`. Kept this separate implementation as the [independent check](../benchmarks/plant/check_condensate.py). No new vendor code or dependencies are required.

In [two development issues](workflow/VENTILATION_REPLAY.md#drainage-regression), eight native family bindings supplied 27 sizing flows. Separate Revit reopens verified 216 ports and 54 pipe parameters per model. M-710 and the report retained unverified defrost loads and missing system calculations. A deliberate overload stopped before editing. [Regressions](../tests/test_reopen_hvac.py) include stale schedule rows, mismatched services, disturbed refrigerant data, grade, pressure-independent duties and pagination.

## Recalculate balanced ventilation after native edits

Rechecked [Wenta Fan.cs](https://github.com/ModelTok/wenta/blob/3e2e2577d6b042c53883f2fe3b8214dddae78ac9/csharp/Wenta.Core/Fan.cs) at `3e2e2577d6b042c53883f2fe3b8214dddae78ac9` against the [manifest](../src/bsa/plant/wenta.json). SHA-256 of the original is `3cc0cb3c24948b0b8fee1278b816d1ac6df6f3f1f77baeba73c104a23b2d8f4f`. The [maintained Python port](../src/bsa/plant/wenta.py) now includes the ordered search from `Fan.PickFan` and retains the [MIT notice](../src/bsa/plant/wenta.LICENSE) of Bartłomiej Tokarzewski. It uses an explicit curve domain and returns a catalogue index or no match. BSA checks both fans, cabinet volume limit and feasible speed separately. A first curve match alone gives no permission to replace equipment.

[Pressure replay](../src/bsa/plant/air_pressure.py) uses the existing [duct section calculation](../src/bsa/field/routes.py), native port traces, Wenta balance and power functions, and project loss coefficients. The fixed-density fan similarity calculation follows the [ASHRAE Handbook fan laws](https://handbook.ashrae.org/Handbooks/S24/IP/S24_Ch45/S24_Ch45_ip.aspx). This is a formula reference. Project and manufacturer data require their own permissions and evidence. The native [register](../src/bsa/plant/air_register.py) reuses the plant sheet and AutoCAD workflow. No new runtime or host redistribution is required.

[Tests](../tests/test_air_pressure.py) check the hand-calculated laminar example, unsupported branches, curve limits, one-sided failure, reopens and document generation. A [separate calculation](../benchmarks/plant/check_ventilation.py) walked the joints in reverse, solved the friction equation independently and compared both AutoCAD registers and performance PDFs on an already seen development floor. The [two-issue record](workflow/VENTILATION_REPLAY.md#development-check) includes a low-pressure rejection and outstanding checks.

## Verify displayed air duties and update declared design text

Compared [native storey schedule reads](../src/bsa/_bim/native_storey_job.py), [residential schedule creation](../src/bsa/_bim/residential_views.py) and Autodesk's [GetFlow](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/2d5d9ef7-2f4c-ebe2-b1a7-710b0ade9ab2.htm), [RefreshData](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/c7608e08-d821-8fd7-c037-7aa3ca4754bc.htm) and [formatted cell guidance](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/c3459397-26e5-0784-e247-6b5d27503bb7.htm). A native rollback after calculation invalidated the displayed values. The new [shared reader](../src/bsa/_bim/_air_tables.py) requests current flows after the editability test. The [table comparison](../src/bsa/plant/air_tables.py) checks positive source duties, model parameters and actual visible text. BSA code and the existing proprietary host boundary suffice.

On the [office court regression](../benchmarks/plant/COURT.md), a first native issue exposed 16 cells showing `Calculating...`. After correcting the operation order, all four terminal and 12 duct rows agreed. The verified issue had 48 physical ports, four terminal paths, eight AutoCAD dimensions, two reopened DWGs and an eight-page report. Visually reviewed the two AutoCAD plots. Labels and duty rows were legible with considerable unused sheet area. The reopened RVT digest was `4cc4eda2fc166e5e5e26ef6a9c4c76b67c80896d41a45ea25a7f2d6caedbf2f1`.

Replayed the separate 70-terminal development change below with 61 explicitly bound design comments. Revit changed 19 comments and the reopened schedules confirmed all 19 changes and 70 terminal flows. One equipment pressure comment still needed recalculation. The port and table record digest was `47b5302e57ac0ad358907bd4c102c765f8fa3c2fa508f35ad8b44ca02dc8c21a`. [Tests](../tests/test_air_tables.py) reject stale or duplicated cells and ambiguous edits, including measured and rated values. No project data, third-party source or extra installer is included.

## Regenerate terminal airflow in existing native trees

Compared the [Autodesk air handler sample at 4ca6a3d](https://github.com/jeremytammik/RevitSdkSamples/blob/4ca6a3d6f0ae6e166b514e8324f65f057da27b64/SDK/Samples/FamilyCreation/CreateAirHandler/CS/Command.cs), [assigned connector configuration](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/44c79e5e-0993-3189-0c3a-0490ccecdab0.htm), [family association API](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/a047ea58-0351-b419-d856-85ed23734ee8.htm), [existing floor change](../src/bsa/_bim/native_air_change.py) and [BSA family author](../src/bsa/plant/_revit.py). The SDK sample gives object-code redistribution terms. No sample source was imported. The shared [instance binding](../src/bsa/plant/_preset.py) comes from BSA's author. The [new network checks](../src/bsa/plant/air_duties.py) reuse the [maintained NetworkX traversal with BSD source pins](../src/bsa/_bim/port_paths/upstream.json) and [reciprocal port tests](../src/bsa/plant/continuity.py). No additional runtime or project data ships.

Ran [the MCP operation](workflow/COORDINATION_TOOLS.md#reconcile-terminal-airflow) on a development copy after the independent comparison had been locked and disclosed. The original RVT digest was `0c39dce47a99fcdd93de9903223337949f3278fa48984415aa8e8233b02e1595`. All 70 assigned terminals had zero native flow. Rebinding 36 families gave 70 directed paths on 36 systems and agreement at 688 air ports. The 740 physical pairs, 27 existing condensate warnings and 12 equipment items without service ports were retained. The first run's private port evidence digest is `b02d0e78016b7de1d6cd93fc495a62d2007cae96a6a76f50c00bf382091427a9`.

A controlled supply change from 10 to 13 L/s alone left the other three equipment ports at 80 L/s. The added CLI balance check held that input before launching Revit. With explicit extract and weather grille dependencies, a second MCP issue reloaded no families, changed 56 ports and retained 632. The four unit ports each read 83 L/s. The reopened port evidence digest is `4a46f0e0ac8615eb4f0eb889cac46cbcb5a3139edae254bb77caef721869083b`. The largest model deviation was below 0.00018 L/s. The [regression tests](../tests/test_reopen_hvac.py) include wrong splits at the right total, incomplete scope, changed geometry and failed promotion. The flow operation left static comments stale in this test. No field measurement, delivery acceptance or rescoring is implied.

## Trace named condensate runs after native reopening

Expanded the [system label screen](../src/bsa/plant/condensate.py) after checking the same pinned NetworkX traversal and BSA's [host system capture](../src/bsa/_bim/_read_services.py). Revit system names are project data. Keep abbreviations separate even when the pipe classification is sanitary. The [regression cases](../tests/test_reopen_hvac.py) cover an adverse slope under four explicit names, ambiguous service codes, pumped lines and steam returns. No other upstream source or dependency was needed.

A separate development replay of 11 distinct saved port inventories increased explicitly identified ports from 324 to 3,645. Of those, 2,321 remained untraced. The service screen found 83 paths and kept 308 additional ports under abbreviated names pending, with 104 associated warning leads. Counts include incomplete diagnostic files. They measure recognition on that set only. The private aggregate record digest is `f486be12a63ef92f863735a585c1247d80549304bf3c41302dc259301b4ba5cf`. The frozen comparison uses its original reader.

Checked the [NetworkX source](https://github.com/networkx/networkx/blob/49ca2290b80c1389eb4d8d8e49dcba73f8fec016/networkx/algorithms/shortest_paths/unweighted.py) against the [existing BSD source and hash record](../src/bsa/_bim/port_paths/upstream.json). A shortest path through a branch can omit a drainage leg. The [new inspector](../src/bsa/plant/condensate.py) follows the unique reciprocal pairs from [continuity](../src/bsa/plant/continuity.py) through two-port pieces, stopping at branches. This reuses the [split design slope screen](../src/bsa/split_system/performance.py) and distinguishes Autodesk [instantaneous direction](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/2b1dc55a-6597-7143-4af9-6e92e4c4d024.htm) from the [assigned direction](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/17222532-ea11-5ce8-9529-be2a17202693.htm). No new vendor code, runtime or project data is bundled.

Ran [the normal MCP reopen](workflow/COORDINATION_TOOLS.md#reopen-a-standalone-hvac-submission) against the earlier KIT split development RVT with SHA-256 `b3afded73ae44a106ade5f516648de8c0030178283300075651f7aa811c5dcf5`. The source and copy matched before and after inspection. Revit exited normally. Of 80 physical ports, 16 belonged to four traced drains. Drops from U001 through U004 were 86.1, 26.8, 57.8 and 26.8 mm, each with a gradient of 0.02. The [regressions](../tests/test_reopen_hvac.py) include a rising bend on a descending run, vertical drops, live direction conflicts, branches, unverified joints, missing axes and host warnings. This is a development check. It provides no field or construction acceptance.

## Reselect shared air terminals around columns

Compared [Honeybee Radiance sensor grids](https://github.com/ladybug-tools/honeybee-radiance/blob/master/honeybee_radiance/sensorgrid.py), the existing [BSA visibility grid](../src/bsa/roomair/design.py), the [single-outlet bound](../src/bsa/split_system/reach.py) and the shared air layout and penetration checks. A Radiance sensor grid does not determine discharge performance. Reused the BSA grid with an explicit sampling lattice and the pinned Shapely geometry engine. The [new module](../src/bsa/plant/bank_columns.py) screens paired branches and checks throw after Revit reopen. No new external source, product file or dependency is bundled.

Checked the airflows and horizontal isothermal throws against [Titus OMNI F125](https://www.titus-hvac.com/file/890/OMNIperf_diffusers_2017.pdf#page=1). Both existing numeric subsets retain the manufacturer, drawing references, conditions and source digests. The [8 inch](../src/bsa/plant/omni8.json) and [10 inch](../src/bsa/split_system/omni24.json) products use the same module. The load assumptions, coverage threshold and offsets are study inputs or BSA design choices. The placement filter and visibility calculation do not predict room air velocities or verify the installation.

In the [two-issue test](../benchmarks/plant/COURT.md#column-change), one column forced two supply and two extract branches in place of one pair. Separate Revit and AutoCAD reopens, four plot inspections and an [independent ray count](../benchmarks/plant/check_columns.py) verified the change, including the unchanged second network. [Regression tests](../tests/test_shared_air.py) exercise relocation, reselection, partial obstructions, infeasibility and changed native evidence.

## Trace reopened air terminals to their equipment

Audited the NetworkX [single-source implementation](https://github.com/networkx/networkx/blob/49ca2290b80c1389eb4d8d8e49dcba73f8fec016/networkx/algorithms/shortest_paths/unweighted.py) against the [maintained port search](../src/bsa/_bim/port_paths/__init__.py) and verified its [source pin](../src/bsa/_bim/port_paths/upstream.json) and BSD licence. The new [continuity reader](../src/bsa/plant/continuity.py) reuses that adaptation. BSA owns the port graph construction, flow checks and evidence format. The separate design and [benchmark](../benchmarks/independent-hvac/ports.py) audits retain their own target and service tests. No new vendor code or project data was imported.

Autodesk documents both physical and logical links in [AllRefs](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/bfd0a83e-c6a4-cec6-8428-b5b8b4357ee5.htm). Keep the two-ended physical API check and verify owner, connector ID, domain and geometry before inferring a flow path. [Connector flow](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/9e4a6207-9f27-e5bf-8bf9-be19d1923680.htm) is a model value. The test fixture uses [CopyElement](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/d0f532b7-2d30-c1d2-cd58-16237ec168e3.htm) on one named development duct in a disposable document. Revit remains a user installation.

The [native regression](../benchmarks/plant/COURT.md) found all four terminal paths in the saved original. Separate MCP reopens identified the deliberately zeroed supply, disconnected extract and pair of overlapping ducts. [Tests](../tests/test_reopen_hvac.py) cover mixed services, missing information, mismatched identities and flows, asymmetric links, branch balance and unknown passages. A trace stops at the first equipment port. A matching design, measured delivery and full clearance still require separate evidence.

## Coordinating shared networks and locating straight-service intersections

The existing [IFC clash workflow](../src/bsa/_bim/clash.py) and [closed mesh checks](../src/bsa/_bim/solid_clash.py) require triangle meshes. [Shared-air planning](../src/bsa/plant/bank_space.py) checks clearances with plan footprints and height bands. The standalone Revit capture provides service axes, dimensions and physical ports. A finite-axis test is useful before creating these runs and again on the saved native geometry.

Adapted the robust closest-segment implementation in David Eberly's [Geometric Tools](https://github.com/davideberly/GeometricTools/blob/a8bf19c871ed5efab7f4942119b9adb21f52bfb0/GTE/Mathematics/DistSegmentSegment.h) directly into [segment.py](../src/bsa/plant/segment.py). The [pin and modification record](../src/bsa/plant/geometric_tools.json) includes the original header and licence hashes. The header specifies the [Boost Software License 1.0](../src/bsa/plant/geometric_tools.LICENSE). BSA maintains the scalar adaptation and [finite profile test](../src/bsa/plant/interference.py). No new runtime or example data is required. The nominal profiles can establish an overlap at a specific point. They cannot exclude other contacts.

[Tests](../tests/test_service_interference.py) compared 320 segment pairs against independent least-squares and edge projections. They also exercised parallel runs, end contacts, sloping drains, rectangular ducts, missing profile evidence, pre-host stops and backtracking. The [court regression](../benchmarks/plant/COURT.md) took two synthetic office bays through design, automatic route change, native issue, review and separate reopen. Independent verification found 24 physical links, four terminal paths and eight dimensions. Inspected both AutoCAD plots and the report change page. `bsa_reopen_hvac` also checked the previously issued KIT shared and split models, with 100 and 20 straight runs respectively, no skipped runs or nominal overlaps, 480 connected ports and seven unchanged DWG hashes. All dedicated Revit processes exited.

## Check family placement before creating the first service run

Compared Autodesk's [Document.Regenerate example](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/22468e2c-9772-8478-0816-c9759aa43428.htm) and [Connector.Origin](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/28a9cf5e-9191-f9ce-74c8-622a681201f6.htm) with BSA's [batch placement](../src/bsa/plant/_revit.py), [pipe attachment](../src/bsa/split_system/_revit.py) and [reopened service checks](../src/bsa/split_system/audit.py). The project already regenerated before measuring the level offset. The existing nearest-port checks ran separately during creation. They could reach the last line before discovering a displaced instance. A connector can also be close to two planned ends.

Kept the Revit API and pinned pyRevitRunner adapter. The [matching logic](../src/bsa/plant/placement.py) is original BSA source shared with the licensed process. It checks the insertion point and all planned port assignments after regeneration and before routing. No additional runtime, Autodesk code, sample files or external source was imported. See the [failure receipt](workflow/IFC_ROOM_AIR.md#before-routing-in-revit) and [tests](../tests/test_plant_placement.py). The match is a geometric precondition. It cannot establish project approval, airflow or a physical connection.

Replayed the KIT split and shared air development inputs via `bsa_issue_room_air` and `bsa_issue_plant`, then `bsa_reopen_hvac` on each saved model and its drawings. The [independent reader](../benchmarks/independent-hvac/ports.py) reported the following. All dedicated Revit 2027.3 processes exited.

| Study | Moved instances | Matched family ports | Reopened physical pairs | Duct terminal paths | Liquid, gas and drain lines | DWGs | Linear dimensions |
|---|---:|---:|---:|---:|---:|---:|---:|
| Four split systems | 20 | 40 | 40 | 8 | 12 | 4 | 14 |
| Seventeen offices | 104 | 200 | 200 | 42 | 0 | 3 | 18 |

In both cases all instance shifts corrected the level placement, the maximum residual port distance was below 0.000001 mm and independent readback found no open ports or Revit warnings. The seven plots matched earlier rendered sheets. Inspected each plot and changed report page. AutoCAD plots still yield duplicate PageMode dictionary warnings in the Python PDF reader. The four-room key plan is dense. Native evidence is for these development inputs only. No frozen entrant, checker or scoring rule changed.

To reproduce the adverse case, set `BSA_TEST_REVIT` and `BSA_TEST_PYREVIT` to the local Revit executable and pinned runner DLL and run `python -B -m pytest -p no:cacheprovider -q tests/test_plant_placement.py`. In the synthetic three-storey case a 2 mm displacement of S32 left 111 of 112 positions matched, identified BS32 end b and the unused family connector, rolled back without creating any run and produced no RVT.

## Persistent warnings on native HVAC readback

Checked the installed Revit 2027 reference and Autodesk's [Document.GetWarnings](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/4774613d-600a-e1b5-b5aa-f1ee3b14394c.htm) and [FailureMessage.GetFailingElements](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/d4cb3371-7f54-d414-9e68-63c58a2da83f.htm) against the existing [reader](../src/bsa/_bim/_read_services.py). The transaction handler uses FailureMessageAccessor. The persistent document reader receives FailureMessage. Use the latter's failing and additional reference collections separately. Keep the proprietary host behind the existing API adapter. BSA owns the [warning index](../src/bsa/_bim/revit_services.py) and [tests](../tests/test_reopen_hvac.py). No upstream source or dependency was added.

The original reader stopped at the first warning on a private disconnected checkpoint. Ran the development MCP reader on a fresh copy in Revit build 27.3.0.28 and reopened 14 associated drawings with AutoCAD. All 237 flow warnings had empty failing sets. Each had two reference IDs, including one marked member matching the independently indexed system name. Preserve the distinction in `warnings.json`. Matching a system is an inspection lead only. All 4,623 physical ports remained open. This diagnostic replay is outside the frozen comparison and cannot replace a missing submission. The earlier warning-free office control retained the same normalized observations, 200 physical pairs, 400 ports and three DWG exports. Both jobs exited. No project files are distributed.

## Independent pipe traversal and neutral host startup

Compared Autodesk's [physical connector API](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API/files/Revit_API_Developers_Guide/Discipline_Specific_Functionality/MEP_Engineering/Revit_API_Revit_API_Developers_Guide_Discipline_Specific_Functionality_MEP_Engineering_Connectors_html.html) and the existing native service capture. Reused the captured endpoint pairs and extended [ports.py](../benchmarks/independent-hvac/ports.py) to walk unbranched rigid services through two-port fittings. Check every straight drain and each bend chord. Passive OtherPipe ports can both report bidirectional. Check the actual indoor source and receiving equipment separately. Branches, reducers, untraceable service identities and internal fitting geometry need separate review. Ran the two previous direct-line captures with assigned directions. The revised case passed all 12 paths, the earlier design retained four direction failures and a much earlier capture lacking assignments remained under review. [Regressions](../tests/test_reopen_hvac.py) exercise a local uphill bend, vertical drop, broken connection and both reversible service types. The bend cases are fixtures.

Checked the [pyRevit batch entry](https://github.com/pyrevitlabs/pyRevit/blob/develop/docs/extensions.md) and the existing project-specific launcher. The [independent launcher](../benchmarks/independent-hvac/transport.py) writes only local dispatch files, passes the station path and posts exit on an empty session. Each entrant supplies all authoring. Retained the installed pyRevitRunner 7.1.0.26319+1907 adapter and verified its pinned DLL. An API probe returned Revit 2027 with zero documents and normal process exit. No third-party source or building files were added.

## Seasonal heat requests from hourly comfort failures

Compared the [EnergyPlus EMS guide](https://energyplus.readthedocs.io/en/v25.1.0/ems-application-guide/ems-application-guide.html) with the Buildings library [VAV terminal reheat controller](https://build.openmodelica.org/Documentation/Buildings.Controls.OBC.ASHRAE.G36.TerminalUnits.Reheat.Controller.html). The latter expects variable airflow and damper control. The present problem fixes airflow and uses electric resistance heat. Retained the existing EnergyPlus 25.2 adapter, BSA's prior shared bank model and comfort calculation. Implemented the sign check, bounded resimulation, room constraints and rollback in [bank_season.py](../src/bsa/plant/bank_season.py) and [bank_feedback.py](../src/bsa/plant/bank_feedback.py). No new outside source, data or dependencies were shipped. The proposed fractions, tolerances and calendar have no standards status.

Ran the formal MCP design, issue, review and independent reopen on the controlled KIT office model. Verified three native room settings, M-601, the report, physical services and hourly results via [independent replay](../benchmarks/independent-hvac/check_seasonal.py) using pythermalcomfort 4.8.1. [Evidence](../benchmarks/independent-hvac/seasonal-result.json) records the energy saving and the one-hour sensitivity loss in room 304. [Tests](../tests/test_bank_season.py) include failed candidates, rollback and hidden changes outside the worst room.

## Independent thermal, acoustic and material comparisons

Reused the [independent hourly SQL audit](../benchmarks/independent-hvac/check_shared_annual.py), [native port reader](../benchmarks/independent-hvac/ports.py) and the separate pythermalcomfort 4.8.1 implementation in the reviewer environment. Kept this outside the installed design runtime. Wrote the [measurement checks](../benchmarks/independent-hvac/measurements.py) and [prospective decision rules](../benchmarks/independent-hvac/quality.py) in BSA without importing the design solver or adding outside code. The acoustic check sums contributions in linear energy. It does not independently establish product emissions or validate the propagation assumptions.

Ran [the development replay](../benchmarks/independent-hvac/check_quality.py) on two common-air issues with 8,760 hours each and a separate split issue with 206 window receptors. See the [measured quantities](../benchmarks/independent-hvac/measurements.json) and [scope](../benchmarks/independent-hvac/REVIEW.md). Exercised label reversal, mixed benefits, inconsequential differences, unequal inputs, rejected rounds and incomplete evidence in [protocol tests](../tests/test_independent_hvac.py).

## HVAC boundaries absent from an IFC export

Checked the [Bonsai spatial workflow](https://github.com/IfcOpenShell/IfcOpenShell/blob/v0.9.0/src/bonsai/bonsai/core/spatial.py) and [IfcOpenShell space utility](https://github.com/IfcOpenShell/IfcOpenShell/blob/v0.9.0/src/ifcopenshell-python/ifcopenshell/util/space.py) for line closure and point selection. The Blender workflow is GPL and the library helper is LGPL. Copied neither. BSA already carries the [pinned MIT ifc2plan adaptations](../src/bsa/split_system/upstream.json) and MOOSAS. Its previous IFC surface workflow needed identified rooms. Reused the maintained section and filled-opening code with the installed IfcOpenShell and Shapely engines. Added BSA's own [whole-storey wall complement and opposing-face check](../src/bsa/split_system/wall_cells.py), with explicit origin flags through native issue and report. No new runtime or vendor sources.

Ran [gap, overlap, classification, partial export, host identity and mitred junction tests](../tests/test_wall_cells.py). The [controlled omission study](../benchmarks/independent-hvac/README.md#missing-ifc-boundaries) checked all 79 recoverable space outlines against IAI's KIT example and held back the three roof rooms. The [BIM4EEB Project data](https://doi.org/10.5281/zenodo.6685810) are separate CC BY 4.0 inputs. Read wall sections from local copies. Publish aggregate findings only. Kept all three unlabelled shells outside sizing. Reopened the revised office delivery in the native hosts, replayed the six completed trials and the installed balance, and inspected the affected report page and three plots.

## Independent HVAC delivery preflight

Audited the [earlier timed runner](../benchmarks/floor-network/run_phase.py), [clean setup](../benchmarks/whole-floor/clean_release.py) and [Codex permission profiles](https://developers.openai.com/codex/permissions/). Reused the clean setup and the installed Codex CLI. BSA owns the [release comparison](../benchmarks/independent-hvac/parity.py), [Windows preflight](../benchmarks/independent-hvac/isolation.py) and [attempt records](../benchmarks/independent-hvac/seals.py). This measurement code imports no external implementation and supplies no design data to either station. Earlier common inventories and drawing production are excluded. The executable and installed version fingerprints are in the [run record](../benchmarks/independent-hvac/preflight.json).

Ran [the protocol regressions](../tests/test_independent_hvac.py), four alternating disposable read tests and two local Codex import and output tests. Replayed five [native captures](../benchmarks/independent-hvac/reopened-ports.json) and compared the installed reader on the revised split. Original observations remain byte-hashed. A second digest tolerates unordered API results while retaining geometry and flow. The [limitations](../benchmarks/independent-hvac/README.md#windows-preflight-and-two-round-records) include persistent Windows permissions, readable public code outside the trial, refusals with a zero exit code and the need for separate native execution.

## Native inspection without a submitted component inventory

Reused BSA's pinned private Revit batch runner and path-checked AutoCAD export. Existing storey and pipe tools cover a selected active view or a submitted inventory. The [new reader](../src/bsa/_bim/_read_services.py) enumerates the host document in a dedicated process. It takes no proposed elements or connections. The [independent checker](../benchmarks/independent-hvac/ports.py) reads the resulting physical observations, including missing references, and accepts no BSA design objects.

Compared [TraverseAllSystems](https://github.com/jeremytammik/TraverseAllSystems/blob/master/TraverseAllSystems/TraversalTree.cs) at Git blob `faf8f99082e45475fd71a7882a58fde811cd8f7e`. The repository carries Jeremy Tammik's MIT licence. The individual traversal file carries an Autodesk object-code permission. Left its source outside BSA. Implemented the checks independently using Autodesk's [connector guide](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API/files/Revit_API_Developers_Guide/Discipline_Specific_Functionality/MEP_Engineering/Revit_API_Revit_API_Developers_Guide_Discipline_Specific_Functionality_MEP_Engineering_Connectors_html.html), [AssignedFlowDirection](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/17222532-ea11-5ce8-9529-be2a17202693.htm) and installed Revit 2027 API documentation. Both isolated equipment and incomplete systems matter here.

Ran the [regression tests](../tests/test_reopen_hvac.py) and [five native inspections](../benchmarks/independent-hvac/reopened-ports.json). An initial implementation counted instantaneous flow as the provisioned family direction. A genuine native rejection exposed this error. Reread both values. All eight prior reversible lines had bidirectional family assignments. Four gravity runs lacked defined equipment directions. Corrected [family authoring](../src/bsa/split_system/_revit.py) and [issue review](../src/bsa/split_system/audit.py), then regenerated both split designs. The old changed RVT remains a negative case.

## Annual control and issue review for common air units

Checked the [EnergyPlus constant volume EMS example](https://bigladdersoftware.com/epx/docs/24-1/ems-application-guide/example-7-constant-volume-purchased-air.html), installed EMSConstantVolumePurchasedAir.idf and IDD at 25.2.0-cf7368216c and [PurchasedAirManager.cc at v25.2.0](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/PurchasedAirManager.cc) (SHA-256 `d9f043a1d425828e58cf5c34c605a141410463bf6bd082af8e568bfeb18d1b97`). Keep the large solver behind the pinned room air adapter. BSA owns the new [common discharge controller](../src/bsa/plant/bank_control.py), [simulation](../src/bsa/plant/bank_annual.py), [search](../src/bsa/plant/bank_feedback.py), [terminal heat](../src/bsa/plant/bank_trim.py) and [read-only review](../src/bsa/plant/bank_review.py). The controller uses simultaneous load predictions, recovery and idealised coil bypass. The search checks branch space and pressure before counting terminal heat.

Reused the existing python-hvac mixing, PsychroLib, Wenta, OpenStudio ventilation and pythermalcomfort adaptations. Independently recalculated comfort with pythermalcomfort 4.8.1 in the study environment. Consulted [Thermolec installation instructions](https://www.thermolec.com/uploads/documents/20230725192005_451_installation_instructions.pdf#page=1) on air velocity and straight runs. All heater dimensions, distances, 500 W duty and 8 Pa loss here are development allowances. No product selection or field approval follows from that example. No engine code, model, EPW or manufacturer document added.

Ran [failure and replay tests](../tests/test_shared_annual.py) and the [occupied office exercise](../benchmarks/independent-hvac/README.md#annual-control-in-partitioned-offices). A preliminary run exposed a later search step mutating earlier recorded controller settings. Retained independent trial inputs and checked them against the simulated controls. Reissued both cases at a five-minute zone step. The [independent record](../benchmarks/independent-hvac/shared-annual-result.json) covers twelve completed search trials, two installed simulations, 364 reopened Revit objects and six reopened AutoCAD drawings. Also replayed the earlier all-outdoor and mixed-air checks.

## Permitted recirculation in common air units

Adapted [AdiabaticMixing from python-hvac](https://github.com/TomLXXVI/python-hvac/blob/94247560a667905bfbf67e45a58965a58254fce8/hvac/air_conditioning/core/process.py) by Tom Christiaens under MIT. [Revision, original SHA-256 and changes](../src/bsa/plant/mixing.json), [licence](../src/bsa/plant/mixing.LICENSE) and [maintained port](../src/bsa/plant/mixing.py) ship together. Only the two-inlet forward balances were needed. BSA already has PsychroLib primitives. Checked the balance against the [EnergyPlus outdoor air mixer](https://bigladdersoftware.com/epx/docs/8-4/engineering-reference/outdoor-air-mixer.html). No engine source, manufacturer documents or project geometry imported with this code.

Each outdoor inlet and relief branch carries its own calculated outdoor duty. The full supply and return streams set the two fan flows. A defined return permission and an eligible unit are necessary. The critical room sets a lower bound on the common outdoor fraction. Use the same reference density for all volume rates. Sensible recovery applies to outdoor and relief air only. Check the internal mixing loss within the specified unit pressure allowance. The calculation includes supply fan heat after cooling and omits return fan heat. Hold cases with condensation in the mixing chamber. This screen cannot establish hygiene acceptability, damper authority or operating airflow.

Ran [mixer tests](../tests/test_air_mixing.py), the original all-outdoor reconstruction and the [mixed-air development pair](../benchmarks/independent-hvac/return-air-result.json) via both plant MCP entries. Two Revit jobs reopened 344 editable items with no host warnings and exited. Four reopened DWGs yielded 1,176 checked drawing texts. Visually reviewed the four AutoCAD plots and 28 report pages. Duplicate PageMode notices occurred in AutoCAD PDFs. Independent checking caught eight rounded centre heights on M-501. Reissued both designs with fractional coordinates and repeated the original checks without changing the tolerance.

## Shared air for aligned rooms on a named IFC floor

Reused the existing IFC survey, room boundaries and OpenStudio ventilation adaptation, the Wenta tree port above the ducts, and BSA's diffuser, native connector and heat recovery modules. The [licence and hash record](../src/bsa/plant/wenta.json) applies to the pressure solver. BSA supplies the [grouping and selection](../src/bsa/plant/banks.py), [air circuits](../src/bsa/plant/bank_graph.py), [room selections](../src/bsa/plant/bank_rooms.py), [opening coordination](../src/bsa/plant/bank_space.py), native checks and drawings. No additional third-party code or model geometry bundled. Considered the Wenta and python-hvac sources below for network sizing. Neither source determines the openings or terminal coverage on a particular IFC floor.

Checked [Titus OMNI performance F125](https://www.titus-hvac.com/file/890/OMNIperf_diffusers_2017.pdf#page=1) and [OMNI 1.0 border 3 drawing](https://www.titus-hvac.com/file/295/OMNI-SUB.pdf#page=1) against the retained PDF digests. Added [selected numeric facts for the 8-inch neck](../src/bsa/plant/omni8.json) alongside the existing 10-inch data. Both use a 24-inch module. Only interpolate within the selected horizontal, isothermal range. The NC bound concerns a single diffuser with the manufacturer's room absorption assumption. Confirm combined sound, plenum losses and non-isothermal delivery. Manufacturer documents remain separate from source licenses.

Executed both MCP plant entries directly on the known [KIT example](https://www.ifcwiki.org/index.php?title=KIT_IFC_Examples) and an imposed design brief. Repeated from the IFC with one headcount change. Checked 344 editable objects and 68 openings across two reopened Revit documents. Measured clear spans across cut solids and adjacent wall depth. AutoCAD reopened four DWGs. Re-read 1,144 drawing texts by location and visually inspected four plots and 26 performance pages. Both Revit jobs exited without host warnings. Retained duplicate PageMode notices from AutoCAD PDF output. Altering the measured width by 10 mm stopped both audits. See [tests](../tests/test_shared_air.py), [independent reconstruction](../benchmarks/independent-hvac/check_shared_air.py) and [results](../benchmarks/independent-hvac/shared-air-result.json). All platform, curve and cabinet selections are development assumptions.

## Pressure feedback on a shared supply and extract network

Reviewed [Wenta](https://github.com/ModelTok/wenta/tree/3e2e2577d6b042c53883f2fe3b8214dddae78ac9/csharp/Wenta.Core) against the existing BSA radial network. Ported flow accumulation, critical paths, balancing coefficients, pressure interpolation and fan power to [wenta.py](../src/bsa/plant/wenta.py). Bartłomiej Tokarzewski, MIT. The [source record](../src/bsa/plant/wenta.json) identifies the exact revision, checksums of all three C# files and changes. The [license](../src/bsa/plant/wenta.LICENSE) ships alongside the port. No upstream sample designs, damper opening estimates, manufacturer data or normative material incorporated. BSA retains its own Revit authoring, duct friction and verification.

Also inspected [comfort-draft](https://github.com/i-platonov/comfort-draft/tree/63836c177242ce22fe84856b20ed330be895d8ad) for interactive drafting and [hvac-network-solver](https://github.com/FatehChaabat/hvac-network-solver/tree/fd15bd36299bb5b55e13d3c7516a847c057b4238) for a reusable solver. Interactive snapping and a remote solver interface do not address physical duty replay. Existing [python-hvac](https://github.com/TomLXXVI/python-hvac/tree/94247560a667905bfbf67e45a58965a58254fce8) fitting work remains separate. [OpenBSE](https://github.com/bbrannon4/OpenBSE/tree/3970235f9b8bd6e00179ce99404ca469acc42481) is a full simulation engine. No additional import from these four.

The [sizing module](../src/bsa/plant/pressure.py) optimises extra cylindrical barrel area on each fixed topology. At a junction it adds the material costs and propagates the larger remaining pressure deficit. Checked against exhaustive enumeration of 24 small forests and a separate SciPy integer program on 60 pressure changes across three previously used buildings and their three station layouts. All 51 feasible costs agreed within 0.000001 m2. Both methods rejected the remaining nine. Tree sizing also avoids native solver diagnostic messages on MCP standard output. The design path uses project air viscosity and checks every branch after sizing. Explicit proposals are validated without repair. Never infer a commissioned damper angle or fan curve from a pressure budget.

Replayed Berlin way 193392039, an assumed two-storey industrial open-plan conversion. Only the fan pressure conditions varied. The autonomous MCP issued three editable models, six DWGs and three reports. Independently recovered terminal paths through physical ports and verified 168 schedule cells. The 330 Pa case stopped before authoring. The original minimum-bore contest remains unchanged. This is a development regression. See [reproduction and limits](../benchmarks/independent-hvac/README.md), [checks](../benchmarks/independent-hvac/check_pressure.py), [record](../benchmarks/independent-hvac/pressure.json) and [tests](../tests/test_duct_trees.py).

## Paired office change and time resolution

Checked the [EnergyPlus zone and system timestep documentation](https://energyplus.readthedocs.io/en/stable/guides/input-output-reference/1.5-group-simulation-parameters.html) and [25.2 HVAC manager](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/HVACManager.cc#L285-L302). The system step can shorten for the entire simulation. Kept the supported engine adapter. New named IFC studies use minute zone steps and isolated, concurrent scenario directories. Replay recognises legacy four-step models. A different time resolution requires a paired reissue. BSA retains its licensed [comfort kernel](../src/bsa/roomair/upstream.json). The independent check uses pythermalcomfort 4.8.1. No further source import.

On the known KIT four-office floor only the office 201 occupancy override changed, from three to seven. At four steps per hour the revision was held. The independent PPD calculation in room 207 crossed 10% at the hours ending 09:00 on 16 June and 9 July. Repeated both models with 12 and 60 zone steps per hour. Neither pair reproduced those crossings. The finer steps exposed a separate failure in office 219. At 60 steps its original reduced comfort count was 2,604 of 3,285 occupied hours against a required 2,628. Under the second cooling model it was 2,620 hours. Use these results as a sensitivity assessment. A precise numerical cause and field performance remain unconfirmed.

The separate minute-resolution pair ran from raw IFC with a development authority for heating adjustments of 0.1 or 0.2 K and at most 30 kWh extra in both plant calculations. No designer choices were supplied. Both issues selected 23.1 C in office 219, with 2,652 and 2,664 compliant hours. Verify actual thermostat resolution. The seven-seat change increased office 201 cooling from 2.135 to 3.056 kW, raised outdoor air from 22.392 to 42.392 L/s, changed FDXM35F9 to FDXM50F9 and increased supply and return from 145 to 263 L/s. The gas line changed from 9.525 to 12.7 mm. The separate balanced ventilation remains an assumption. Retain the generic coil warnings and AutoCAD PageMode warnings.

Reviewed four reopened RVTs and 16 AutoCAD plots across both pairs. Revit exited each time. Reviewed the 24 and 25 page minute-resolution reports, including identical renderings. See [checks](../benchmarks/independent-hvac/check_office_change.py), [results](../benchmarks/independent-hvac/office-change.json) and [time resolution tests](../tests/test_room_air_steps.py). Run `python benchmarks/independent-hvac/check_office_change.py COARSE COARSE7 BASE SEVEN` on the four project folders containing brief.json, issued and network-review. No input models or weather data are bundled. Neither pair enters the independent competition.

## Low fan correction after balancing

Reused BSA's existing visibility, [SciPy fan intersection](../src/bsa/split_system/performance.py), joint placement and BIMCraft envelope checks. Added the [offset review](../src/bsa/split_system/reach.py) to option pruning, selection, revision and native replay. No new solver dependency or copied third-party code. [Titus OMNI F125 and F126](https://www.titus-hvac.com/file/890/OMNIperf_diffusers_2017.pdf#page=1) and [OMNI 1.0 sheet 1](https://www.titus-hvac.com/file/295/OMNI-SUB.pdf#page=1) supply the [pinned dimensions and performance subset](../src/bsa/split_system/omni24.json). Both original SHA-256 values verified. OMNI measures D above the tee and E across the plaque. The BSA family uses an enclosing solid and proposed turning box. No upstream PDF or family is redistributed.

The KIT four-office development task ran from raw IFC without a terminal list or a designer proposal. Both new design and revision passed the fixed-flow and reduced-speed screens. Revision replaced only S003. Across nominal and two 20 mm offsets, the worst modelled loaded L coverage rose from 77.57% to 84.13%. Design path loss rose from 23.02 to 26.30 Pa with 3.74 Pa trim left. The separate annual model retained its three coil warnings and energy prediction. No measured delivery, approved plenum or blind-test result.

Visual review found the first report still generalised a 440 mm supply drop. Reissued from the source after linking the summary to the actual 440 and 520 mm schedule. Reopened RVT, confirmed Revit exit, checked four AutoCAD plots and 24 report pages including identical renderings, then repeated the raw IFC coordination call. Zero topics in this scope. AutoCAD PDF PageMode warnings remain. Run `python benchmarks/independent-hvac/check_low_duty.py PANEL REVISED` on the folders with issued and network-review, plus plan0.json and plan1.json from fresh and revision design calls in REVISED. The [independent replay](../benchmarks/independent-hvac/check_low_duty.py) bisects the L fan curves, counts grid points, compares 40 marks and reads DWG exports. See the [record](../benchmarks/independent-hvac/low-duty.json), [regressions](../tests/test_outlet_choice.py) and [workflow](workflow/IFC_ROOM_AIR.md#screening-and-revising-the-outlet).

## Single-outlet rejection and physical substitution

Compared the existing TMS20 assembly, BIMCraft clearance prisms, BSA coordination topics and the shared SciPy mixed-integer choice and fan intersection routines with the problem of inadequate throw. Added a BSA [grid bound](../src/bsa/split_system/reach.py) and same-position replacement to those modules. The general geometry and solver routines already integrated do not supply the manufacturer's operating range. [Titus F110](https://www.titus-hvac.com/file/871/TMSperf_diffusers_2017.pdf#page=1) and [D-TMS-1.0 sheet 1](https://www.titus-hvac.com/file/287/TMS.pdf#page=1) provide the 12-inch neck data and dimensions. Verified both source digests against [the recorded facts and conditions](../src/bsa/split_system/tms24.json). No manufacturer drawing, family, third-party code or additional runtime is distributed here. BSA's side-entry plenum remains a proposal.

On the known KIT four-office development issue, enabling TMS24 and passing the previous issue to the raw IFC workflow replaced just S001. The 222 L/s TMRA upper bound was 2,146 points against 2,185 required. The simulated L loaded coverage changed from 64.23% to 83.22%, design pressure from 20.94 to 25.14 Pa, and terminal NC upper estimate from 23 to 24. The 13.775 mm dry plate gap excludes insulation. Reviewed the four AutoCAD plots and 22 report pages, including identical renderings. Revit exited. The annual model was unchanged and retains three coil warnings. AutoCAD PDF PageMode warnings remain. The original coordination results missed L operating-point failures. Separate replays raised them at S001 and S003 before the revision and S003 afterwards. No site readings or blind-test credit.

Run `python benchmarks/independent-hvac/check_panels.py PILOT PANEL` with the two folders containing issued and network-review. See [replay](../benchmarks/independent-hvac/check_panels.py), [record](../benchmarks/independent-hvac/panels.json), [regressions](../tests/test_outlet_choice.py) and [application limits](workflow/IFC_ROOM_AIR.md#screening-and-revising-the-outlet).

## A named IFC storey from inventory through issue and review

Rechecked the license and both pinned Python files in [ifc2plan](https://github.com/datarefinerylab/ifc2plan/blob/ece4ca2ab7f6d10f81e03c3f062f306de14fa904/src/ifc2plan/ifc_processor.py) against [the recorded SHA-256 values](../src/bsa/split_system/upstream.json). Adapted get_room_name_original and get_room_type in [room_scope.py](../src/bsa/split_system/room_scope.py), including the optional first-word conversion. Copyright (c) 2024 Burak Yildiz and (c) 2026 Data Refinery Lab, [MIT](../src/bsa/split_system/ifc2plan.LICENSE). BSA preserves the original labels and requires the brief to resolve all uses and exclusions. The existing [IfcOpenShell](https://docs.ifcopenshell.org/autoapi/ifcopenshell/util/element/index.html) geometry adapter supplies the wall solids and original relationships. BSA's [perimeter check](../src/bsa/split_system/ifc_faces.py) reconciles [physical space boundaries](https://ifc43-docs.standards.buildingsmart.org/IFC/RELEASE/IFC4x3/HTML/lexical/IfcRelSpaceBoundary.htm) to those sections. No new runtime dependency.

Ran the [four MCP operations](workflow/IFC_ROOM_AIR.md) on the original 82-space KIT Institute development model, IAI / Karlsruhe Institute of Technology, [KIT IFC Examples](https://www.ifcwiki.org/index.php?title=KIT_IFC_Examples). No model, site survey or weather file is redistributed. The 22 spaces on 2. Obergeschoss included 17 offices and five explicit exclusions. An independent calculation found two 0.20 m internal stair returns misclassified as external in room 304. Corrected the model-derived envelope from 6.20 to 5.80 m and repeated the survey, design and issue requests. All three agreed. Under illustrative gains, density and ventilation the 298.32 m2 of sections gave 39 people, 284.496 L/s outdoor air and 25.923 kW room cooling. Declared net area totalled 289.3704 m2. The 13 unavailable direct routes and service sheet limit prevented partial issue.

On 1. Obergeschoss a separate four-office development task used the raw IFC with no proposal. The independently requested plan matched the issue. Reopened the RVT and four DWGs, reviewed the plots and 20-page report including repeated renderings and reran coordination from the IFC. Room 207 retained a speed-range BCF finding at 222 and 243 L/s. Revit exited. PDF PageMode and coil rating warnings remain. No measured performance or comparative credit.

[Scope tests](../tests/test_ifc_air_scope.py), [boundary tests](../tests/test_ifc_air_boundaries.py), [replay](../benchmarks/independent-hvac/check_storey.py) and [results](../benchmarks/independent-hvac/ifc-storey.json). Run `python benchmarks/independent-hvac/check_storey.py MODEL.ifc HELD PILOT`. Both development folders contain brief.json, survey and plan.json. HELD includes the stopped issue folder named issue. PILOT includes the native folder named issued. The check integrates the original connection-plane polygons independently and uses opening dimensions, base quantities and project assumptions to check per-room duties.

## Recheck a control change after reissuing four storeys

Reused the [control study](../src/bsa/roomair/controls.py), [setting-out checks](../benchmarks/independent-hvac/check_details.py) and the external pythermalcomfort check described below. For building 1050 in the installation plan study, the original brief specified a 23 C heating setting. A separate development brief added authority to consider 23.1, 23.2 and 23.5 C within 30 kWh/year of modelled additional electricity. The only change to the inputs was this authority. Used `bsa_issue_room_air` with `revise_from`, then `bsa_review_room_air`. The reopened Revit room property, M-001 and Performance.pdf reflect 23.1 C in Z002. The other seven rooms retained their settings and in-band hours. The review went from one sensitivity topic to zero. All 80 physical marks retained their dimensions, positions and connections. The Revit job exited. Inspected the four revised floor plots and changed report pages. The 12 other AutoCAD plots matched the previously inspected renderings. The PDF PageMode warnings persist.

Run `python benchmarks/independent-hvac/check_multilevel.py ROOT` against `ROOT/issues/1050/issued` and `ROOT/control1050/issued` with the external comfort package. The [read-only check](../benchmarks/independent-hvac/check_multilevel.py) reproduced [the decision](../benchmarks/independent-hvac/change-1050.json) over 12 databases and 840,960 zone-hours. Primary sensitivity rose from 2,603 to 2,686 of 3,285 hours, with 10.05 kWh/year more facility electricity. Z002 design heating rose from 800.50 to 803.16 W. At 23.2 and 23.5 C the near-rating Z003 sensitivity count fell from 2,940 to 2,939. This triggered the conservative no-regression rule. The one-hour difference alone has no demonstrated physical significance. The 23.5 C option also exceeded the electricity allowance. Eight primary coil warnings remain. Actual thermostat increments, air speeds and comfort require site evidence. No blind trial credit.

## Dimensioned installation plans for split systems

Rechecked the candidate and overlap source hashes and MIT license of [textalloc by Christoffer Kjellson](https://github.com/ckjellson/textalloc/tree/5ab4319e9798e76e07d05eb105b555855061e05f) against [the existing integration](../src/bsa/_cad/textalloc/upstream.json). Reused that code, ezdxf 1.4.5, [drawing verification](../src/bsa/_cad/drawing_document.py) and [label clearances](../src/bsa/split_system/labels.py). BSA owns the [room grouping, setting out and replay](../src/bsa/split_system/detail.py). No new upstream files or dependencies.

On a preliminary 1 in 40 plot the second dimension was upside down at 179.55 degrees even though its measurement passed. Ordered the witness points before computing signed offsets. The repeated 1 in 25 AutoCAD plot had an angle of -0.45 degrees and two 1,720 mm spans. [Fault tests](../tests/test_split_detail.py) include reversed text and overridden dimensions.

Reissued three known [Swiss Dwellings v3](https://zenodo.org/records/7788422) cases (Standfest et al., Archilyse AG, CC BY 4.0) via `bsa_issue_room_air` and `bsa_review_room_air`. Site 523 used a project brief and a survey. Sites 2925 and 1050 reused earlier layouts. Reopened three RVTs and 24 DWGs. Inspected the plots including 12 details at scales from 1 in 20 to 1 in 50. All three Revit jobs exited. AutoCAD PageMode warnings remained. The [read-only checker](../benchmarks/independent-hvac/check_details.py) found 1,710 editable detail entities, 70 equipment marks, 14 dimension pairs and 42 service projections. Run `python benchmarks/independent-hvac/check_details.py ROOT` with `ROOT/<site>/issued`. [Recorded results](../benchmarks/independent-hvac/detail-results.json) retain the Z002 air-speed sensitivity issue at 1050. This tests drawing production on development data. No field, whole-building or blind design credit.

## Annual comfort review before issuing the split installation

Compared [OpenStudio(R) example schedules](https://github.com/NatLabRockies/OpenStudio-resources/blob/develop/model/simulationtests/lib/baseline_model.rb) with the existing glazing comparison, [EnergyPlus thermostat templates](https://bigladdersoftware.com/epx/docs/25-2/input-output-reference/group-hvac-templates.html) and [reported zone setpoints](https://bigladdersoftware.com/epx/docs/25-2/input-output-reference/group-zone-controls-thermostats.html). The example constructs schedules. BSA already generates constant controls in its engine adapter. [Control decisions](../src/bsa/roomair/controls.py) now reuse the [licensed comfort kernel](../src/bsa/roomair/upstream.json), room outdoor loads, full-speed fan resistance, paired equipment and near-rating sensitivity. BSA owns the constrained comparison, decision record and [control schedule](../src/bsa/roomair/control_report.py). No additional third-party code or runtime dependency.

Used [the documented workflow](workflow/OCCUPIED_ROOMS.md) on the known 523 model and the preceding headcount scenario. The task authorised 23.1, 23.2 and 23.5 C from 23 C for rooms missing comfort criteria. At 30 kWh/year allowance the first room selected 23.1 C. Primary electricity rose by 11.21 kWh and near-rating electricity rose by 11.16 kWh. Hours passing at 0.2 m/s improved from 2,592 to 2,659 and from 2,604 to 2,666 respectively out of 3,285. Heat duty including outdoor air rose from 1,037.93 W to 1,041.39 W. At five people the normal temperature passed unchanged after equipment reselection. The separate 1 kWh limit case retained the failed setting and a BCF topic. The first cover counted only the main speed. Reissued all three through `bsa_issue_room_air` to show the two-speed count on the cover. Reopened three RVTs and six AutoCAD DWGs, inspected plots and reports including rendered repeats, and ran `bsa_review_room_air` on each. The three dedicated Revit jobs exited. AutoCAD PDF PageMode warnings remained.

[Control regression](../tests/test_room_air_controls.py), [read-only comparison](../benchmarks/independent-hvac/check_controls.py) and [results](../benchmarks/independent-hvac/control-results.json). Run `python benchmarks/independent-hvac/check_controls.py ROOT` with issued folders below `normal`, `revised` and `limit`. The external development check used [pythermalcomfort 4.8.1](https://pypi.org/project/pythermalcomfort/4.8.1/) by Federico Tartarini and contributors, wheel SHA-256 `3454ac7f97ef19f5d803f4044d894ef3161f871138c78da8e42304bc36f75837`, NumPy 2.5.5, SciPy 1.18.1, Numba 0.68.1 and llvmlite 0.50.0. Independently recalculate PMV, PPD, facility electricity and setpoints from 30 SQL files (525,600 zone-hours). The external library shares the underlying comfort algorithm. This is implementation cross-checking. No independent design benchmark or field validation. The primary calculation retains coil rating warnings. Actual control increments and occupied-zone velocities require measurement.

## Reproduce the primary simulation during standalone coordination review

The [review command](../src/bsa/spatial_review/review.py) compared the reopened service calculation to a file that also contained an [outdoor wind assessment](../src/bsa/split_system/wind.py). Running `bsa_review_room_air` on the unchanged one-person issue returned `Stale service review`. It now rebuilds the primary input, reconciles the original EnergyPlus hourly database read-only, checks room use and outdoor flow, then recomputes the outlet exposure from reopened connections, station data and coil operation. It compares the entire services record. The existing wind, EnergyPlus and [OpenStudio(R) adaptation](../src/bsa/roomair/ventilation-source.json) cover the task. No additional upstream source or dependency.

Repeated the MCP review on both [unchanged native deliveries](../benchmarks/independent-hvac/people.json). The first reproduced one air-speed sensitivity finding and the second reproduced zero findings. [Regression cases](../tests/test_room_air_replay.py) include edited inputs and results. A fresh review requires the original base simulation files. Weather-station exposure remains a screen for field follow-up.

## Room use, ventilation and a change of occupancy

[OpenStudio(R) thermal-zone information](https://github.com/NatLabRockies/openstudio-standards/blob/a3cf6031cb0e7d88ec1f230d8dd6c74a16c51d6a/lib/openstudio-standards/thermal_zone/information.rb) provides a compact space airflow calculation. [BSA's Python adaptation](../src/bsa/roomair/program.py) of `thermal_zone_get_outdoor_airflow_rate` keeps the four terms and Sum or Maximum per space. The [pinned revision, original hashes and changes](../src/bsa/roomair/ventilation-source.json) and [license](../src/bsa/roomair/ventilation.LICENSE) accompany the module. OpenStudio(R), Copyright (c) 2008-2023, Alliance for Sustainable Energy, LLC. No rate table was imported. The existing [EnergyPlus 25.2 engine](https://bigladdersoftware.com/epx/docs/25-2/input-output-reference/group-airflow.html) handles the separate balanced flow. BSA reconciles scheduled heat, standard-density volume and both fans against SQL. [Input and boundaries](workflow/OCCUPIED_ROOMS.md).

On the known two-room 523 geometry from [Swiss Dwellings v3](https://zenodo.org/records/7788422) (Standfest et al., Archilyse AG, CC BY 4.0), two `bsa_issue_room_air` runs changed the first room from one to five people with illustrative project rates and imposed weather. The second used `revise_from`. Outdoor duty rose from 8.51 to 28.51 L/s. Cooling rose from 918.52 to 1,839.82 W and FDXM25F9 changed to FDXM35F9. Both operating points used 145 L/s and a 254 mm connection. Annual electricity rose from 4,795.82 to 5,103.41 kWh. The one-person issue retained a sensitivity finding at 78.90%. Neither run establishes actual fresh-air delivery.

[Tests](../tests/test_room_program.py) and the [independent replay](../benchmarks/independent-hvac/check_program.py) cover the [two native issues](../benchmarks/independent-hvac/people.json). Run `python benchmarks/independent-hvac/check_program.py ROOT` with the original issues at `ROOT/1/issued` and `ROOT/5/issued`. Eight SQL files gave 140,160 zone-hours. Both Revit jobs exited, four DWGs reopened and the plots and reports were inspected. Requiring identical second-room simulation results initially failed. Its sensitivity improved by one hour, with a maximum hourly air-temperature difference of 0.061 C. The development replay now requires unchanged second-room physical positions within 0.2 mm, equal headcount, duty, model, ventilation and fan energy, and no sensitivity deterioration. These are development results only.

## Retain feasible physical installations during a change

The [BIMCraft port](../src/bsa/spatial_review/upstream.json), [service constraints](../src/bsa/split_system/facade.py), [existing change comparison](../src/bsa/_air/spatial_terminal_revision.py) and [joint selector](../src/bsa/split_system/joint.py) already cover geometry, traceable prior output and simultaneous integer assignment. The new [revision module](../src/bsa/split_system/revision.py) combines those patterns. It identifies the old station physically and minimises the number of replaced layouts subject to the current acoustic and geometric constraints. It ranks feasible ties with the original objective. The minimum applies to the retained, generated alternatives. No new third-party source or dependency.

The [controlled revision](../benchmarks/independent-hvac/revision.json) repeated the 523 obstruction with the earlier native delivery supplied. CLI and MCP proposals matched. The first room changed. The second kept its original air and pipe installation and 89.35% reduced-speed coverage. The window bound reached 39.91 dBA, 0.08 dBA above unrestricted replanning. The modelled annual meter was unchanged. Independent verification returned 654 checks with no failed item. The dedicated Revit job exited. Both native plots and the 17-page performance report were reviewed, including comparison of identical rendered pages. Replaying the opened data with five separate faults held each revision for review. [Tests](../tests/test_revise_room_air.py) also cover altered files and enumeration of minimum-change solutions. [Usage and limits](workflow/SPLIT_REVISION.md).

## Split service apertures and overlapping storeys

Reviewed [BIMCraft clash.rs](https://github.com/IPedrax/BIMCraft/blob/48cc95101ee094155d4e583c9d4a652ff0b69f2d/crates/core/src/clash.rs) against the existing [MIT port, hashes and attribution](../src/bsa/spatial_review/upstream.json). Reused its prism sweep and overlap tests in [facade.py](../src/bsa/split_system/facade.py), with a Shapely spatial index over all surveyed levels. The existing facade pier screen used one normal ray and same-level reservations. BSA now tests the actual axis across the entire 430 mm sleeve at each height discontinuity. Wall chord lengths are piecewise linear between vertices. Check both limits, reject disjoint crossings and require the original 90–520 mm normal-thickness interval. These dimensions are BSA survey limits. No additional upstream code, installation dependency or structural approval is implied.

The normal design and issue commands check the outdoor reservation, drain air break and wall profile. The service sheet and report use measured endpoint elevations and the opened survey model. The [regressions](../tests/test_facade_sleeve.py) cover skew, a thin jamb, openings, vertical discontinuities, service tolerances, overhangs, printed collisions and altered tables. The [development record](../benchmarks/independent-hvac/facade.json) gives the prior 523 input and the exact added obstruction. Append that item to the original elements for the second run. Reuse the original low-speed brief and weather. Run `bsa_issue_room_air` without a proposal into two new directories. Each final run reopened 20 editable pieces, four air and twelve pipe edges, two AutoCAD DWGs and a 16-page report. The independent placement judge returned 654 checks per issue. We inspected both pairs of plots and the report pages. Both Revit jobs exited. AutoCAD PDF PageMode warnings persisted. An earlier run mixed source revisions and failed at report creation. The first complete plots had a 17 mm heading overlap. The final headings have 13.01 mm clearance, checked against a 2 mm drawing allowance.

The controlled conflict blocked O001 and shortened each refrigerant run from 2.47 to 1.57 m. Simultaneous re-optimisation also moved O002. Its reduced-flow coverage dropped from 89.35% to 89.28%. The cooling bound increased from 38.71 to 39.83 dBA and annual electricity stayed at 4,406.35 kWh. This is an engineering trade-off on a known case. It gives no independent comparison credit. Unmodelled overhangs, fire stopping, fixing details, field delivery and local airflow remain unresolved.

## Cooling test locations and printable readings

We checked [Honeybee Radiance SensorGrid](https://github.com/ladybug-tools/honeybee-radiance/blob/master/honeybee_radiance/sensorgrid.py) at Git blob `9af270a75bfd896cc13b435d92d0b7233978da52` and the repository's [AGPL-3.0 license](https://github.com/ladybug-tools/honeybee-radiance/blob/master/LICENSE). Its directional sensor grids serve lighting calculations. The cooling test must preserve BSA's existing room quadrants, heights, station IDs and survey coordinate system. Generating a second grid could disconnect the log from the original traverse. No code or data was taken from that project.

The [BSA field book](../src/bsa/split_system/field_book.py) uses the existing Shapely geometry, ReportLab and pypdf from the HVAC installation. It reads reopened terminal positions, the [field template](../src/bsa/split_system/field.py), the [simultaneous log checks](../src/bsa/split_system/coincident.py) and the existing licensed [sound calculations](../src/bsa/split_system/sound.py). The logger and PDF use the same function to flag excursions. [Controlled regressions](../tests/test_field_book.py) cover close and coincident markers, UID and receiver errors, blank forms, a failed balance with acceptable individual flows and peaks hidden by averages.

Running the [existing MCP tool](workflow/SPLIT_MEASUREMENTS.md) against the [three reissues](../benchmarks/low-speed/reissued.json) left all three field-review files byte-identical. The 38 pages show 168 empty traverse positions and 422 window centres. We checked the plotted plans and read the coordinates, terminal identifiers, simulated sound and blank observations back from the PDFs. A separate synthetic CSV with 231 channels and three timestamps triggered 181 expected failures across two rooms and 175 windows. The CSV was isolated from the real projects. No site readings were inferred.

## Survey orientation, thermal enclosures and leaders on reopened plans

[Autodesk documents the 0.2 degree warning region](https://help.autodesk.com/cloudhelp/2023/ENU/RevitLT-Troubleshoot/files/GUID-E8BF9268-4C26-439E-BB27-50EBF3638D3A.htm) for lines near orthogonal and diagonal axes. The [Revit API ProjectLocation methods](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API-MainReference/files/html/45724712-d710-eb12-5a48-63a31a54f09f.htm) support independent coordinate readback. We also inspected [Autodesk revit-ifc](https://github.com/Autodesk/revit-ifc/blob/master/Source/Revit.IFC.Import/Data/IFCImportFile.cs) for project north handling on IFC imports. BSA creates a new mechanical document from survey numbers. Its [coordinate transform](../src/bsa/roomair/frame.py) rotates the internal plane only when required, retains family-local connectors and reads back the saved basis, endpoints and MEP locations in survey space. The input survey stays unchanged. No linked model or user's project location is edited. No Autodesk source was imported.

The [EnergyPlus 25.2 enclosure test](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/SurfaceGeometry.cc#L12187) compares surface edges and tries to recover collinear vertices. Inspected source blob `443cc2d05ac4665eb0b21f5c5a86eb4213d8bbc4`. Additional diagnostics identified Z004 in 2925. Its eleven wall segments met a simplified nine-edge floor. Retaining all collinear vertices alone still left the volume fallback. The [IDF writer](../src/bsa/roomair/energy.py) uses the existing Shapely constrained triangulation for re-entrant caps and verifies directed edges. It keeps a continuous convex floor and ceiling. A development check that also divided convex faces changed 1050 HVAC electricity from 9,232.63 to 9,173.89 kWh through numerical discretization. We discarded that change. [Annual review](../src/bsa/roomair/annual.py) rejects the enclosure warning even if the fallback volume matches. The engine stays external.

The existing textalloc candidates, ezdxf and Shapely spatial index also support [leader checks](../src/bsa/split_system/labels.py). Both placement and exported geometry now check walls, glazing and doors. All additions are BSA code with the existing pinned dependencies. [Regression tests](../tests/test_roomair_reopen.py) cover displaced endpoints, missing and duplicate lines, incorrect bases, cap topology, leader crossings and hidden enclosure fallbacks. The [three automatic reissues](../benchmarks/low-speed/RESULTS.md#automatic-reissue-after-reveal) retained the original decisions, cleared three plan crossings and one Revit warning element, and reconciled 56 zone volumes in twelve annual simulations. They carry no new blind credit.

## Refining external service stations

The [architectural survey](../src/bsa/split_system/geometry.py) measured exterior wall piers at 100 mm and permitted 15 degree rotations up to 30 degrees. A support frame can now use verified subdivisions while retaining those coordinates. The [installation](../src/bsa/split_system/installation.py) and [existing IFC sections](../src/bsa/split_system/ifc_section.py) still supply openings and access requirements. The new options are design assumptions until the support and penetration are verified. [Shapely STRtree](https://shapely.readthedocs.io/en/stable/strtree.html) supports batched predicates in XY. We partition by room, reject disjoint elevation ranges before XY lookup and check each remaining Z pair explicitly in the [common solver](../src/bsa/split_system/joint.py). Fine single-floor grids also use the existing mixed integer solver. These extensions are BSA source. No upstream code or new dependency was added.

The [facade tests](../tests/test_facade_survey.py) check preservation of nominal coordinates, window avoidance and detection of off-grid and obstructed choices. The [intersection test](../tests/test_joint_split.py) compares every conflicting pair to direct enumeration across mixed installation heights. On the previously used 1322 input, 50 mm and 5 degree options expanded 462 stations to 2,476. A development issue passed 208 independent design checks, with 30 editable objects, 12 air and 18 service connections, two reviewed plots and 15 report pages. The cooling sound bound fell from 41.56 to 41.22 dBA. Each line set service increased by 0.460 m in total and axial wind exposure rose from 162 to 177 unit-hours. No paired credit was assigned. The [new protocol](../benchmarks/low-speed/PROTOCOL.md) retains the original release thresholds.

## Reduced fan pressure and distribution

The existing [pdf2plot port](../src/bsa/_air/pdf2plot/upstream.json) supplies the coordinate conversion for [chart replay](../benchmarks/low-speed/check_fans.py). The K-Select port verifies product exports and does not supply installed fan curves. We reused the H pressure law in [performance.py](../src/bsa/split_system/performance.py) with the L curve and unchanged trim. The network comparison, [readback](../src/bsa/split_system/low_speed.py) and [independent bisection](../benchmarks/low-speed/judge.py) are BSA implementations. No new vendor library or document is redistributed.

Store the original [three chart PDFs](../src/bsa/split_system/catalogue.json) as fan25.pdf, fan50.pdf and fan60.pdf. Run `python benchmarks/low-speed/check_fans.py folder` against files matching the recorded SHA256. The three rotated polylines had 30, 28 and 28 vertices. All 29 L pressure samples matched to 0.0051 Pa. This checks transcription precision only. The [workflow](workflow/LOW_FAN.md) records the 3D081329C unit discrepancy, the [later original drawing](https://catalogues.daikin.eu/flipbooks/EN/Air_conditioning/ECPEN26-100/166/) and the review limits. [Tests](../tests/test_low_fan_network.py) compare all six permitted equipment and terminal combinations over six spans. Three [native reissues](../benchmarks/low-speed/retrospective.json) passed 2,551 design checks, editable pipe and duct checks, DWG and performance report readback. They retain the field review and do not change the blind result.

## Wind at split-system discharge grilles

The [installer sources](workflow/OUTDOOR_WIND.md) cover RXM25R9 and RXM35R9 in 4P519439-12W p.28 and RXM50R and RXM60R in 4P519439-14P p.26. [Source identifiers, URLs and SHA256](../src/bsa/split_system/wind.py) refer to the original manufacturer documents. We retained the 18 km/h opposing wind warning and did not distribute either document. The [EPW dictionary](https://bigladdersoftware.com/epx/docs/9-2/auxiliary-programs/energyplus-weather-file-epw-data-dictionary.html) defines the station fields. [WMO guidance](https://www.weather.gov/media/epz/mesonet/CWOP-WMO8.pdf#page=122) supplies the wind-from convention. The survey geometry retains its separate [Swiss Dwellings attribution](../benchmarks/operating/RESULTS.md).

BSA already reads hourly EnergyPlus SQL and checks both refrigerant connections. We extended those checks to recover the assumed rear face. The [siting search](../src/bsa/split_system/wind_option.py) reuses the existing SciPy MILP for collision and simultaneous window constraints. The axial diagnostic, per-mode constraints and placement comparison are original BSA code. The large solver and building simulator remain installed engines. No external program or source copy was added.

[Regression tests](../tests/test_outdoor_wind.py) cover rotation, missing weather, independent piping, zoning, opposing duty and overlapping stations. Both MCP strategies ran on all three inputs. The CLI reproduced the protected 1958 proposal. Separate changes to model readback, SQL and EPW stopped the CLI before output. The [independent verifier](../benchmarks/operating/verify_wind.py) checked [five distinct reissues](../benchmarks/operating/wind.json) with 300 editable items, 120 air and 180 service connections. The comparison remains outside the blind score. Station estimates leave local wind and actual fan operation unresolved.

## Visibility from a moving ceiling outlet

The [existing interval search](../src/bsa/split_system/layout.py) overestimated how many cells a jet can reach around a corner. One shortlisted wall station in a recessed room caused 408 complete set-out evaluations. Repeated GEOS coverage predicates accounted for 6.39 s of the 8.10 s profile. The installed [Shapely vector predicates](https://shapely.readthedocs.io/en/stable/reference/shapely.covers.html) and [prepared geometry](https://shapely.readthedocs.io/en/stable/reference/shapely.prepare.html) support the final segment checks. The [visibility search](../src/bsa/field/search.py) does not bound a moving source on a rail. The new [interval calculation](../src/bsa/split_system/shadows.py) is original BSA code. It clips the source rail against three signed area inequalities for each obstructing wall. Keeping at most one strict crossing interval per target preserves an optimistic bound. A room-local [sight grid](../src/bsa/roomair/design.py) shares exact visibility masks across speeds and setbacks. No additional engine or upstream code was distributed.

The same station needed eight full set-outs after pruning. The [rotated, recessed and perforated room tests](../tests/test_throw_shadows.py) compare retained rays directly with GEOS. A separate random diagnostic checked 4,693,729 rays at 3,136 positions without finding a false exclusion. The [post-trial command replay](../benchmarks/operating/automatic.json) reproduced all 19 decisions and 2,399 independent checks in three fresh directories. These results are outside the [blind scores](../benchmarks/operating/RESULTS.md).

## External check of acoustic energy addition

The [IEA HPT Project 63 database](https://heatpumpingtechnologies.org/project63/database/) credits CETIAT, AIT, Empa and Fraunhofer IBP. The [study of frequency and directivity](https://heatpumpingtechnologies.org/publications/open-database-with-frequency-and-directivity-resolvedacoustic-source-data-to-improve-heat-pump-placement/) concerns measured air-to-water heat pumps. It cannot provide directivity or field levels for the selected ducted splits. The [BSA diagnostic](../benchmarks/operating/check_hp_power.py) pins the 16 October 2026 workbook member by SHA256. It reads stored XML values with the standard library and runs no Office code. We retain only the new reader and [aggregate checks](../benchmarks/operating/hp_power.json). No rights to redistribute the workbook, figures, macros or product data are assumed.

Run `python benchmarks/operating/check_hp_power.py $download` with the original archive or the named workbook. Both the installed candidate and development interpreter reproduced 49 operating points and 294 spectra. Of these, 73 end at 6.3 kHz and 221 at 10 kHz. No missing band was padded. At a diagnostic difference of 0.1 dB, one spectrum and three five-face sums require investigation. Retain the differences and 17 rows containing levels below −50 dB for review. Do not use them to calibrate the window model.

## Whole-window sound and low-flow sensitivity

The [pinned Acoustic Toolbox and ISO spreading sources](../src/bsa/split_system/upstream.json) cover energy addition and divergence. Neither module models the extent of a surveyed opening or the positions shared by several contributors. The [BSA calculation](../src/bsa/split_system/sound.py) projects each unit to the actual window polygon and vertical interval using the existing Shapely dependency. It reports an upper bound, a common sample and centre sound separately. The [layout search](../src/bsa/split_system/layout.py) also screens low-speed throw across the same three set-outs as the design flow. Existing catalogue and host code are reused. No additional external code or licence is needed.

Enable `split.whole_window` and `split.low_tap_reach` on a project brief before intake. The latter requires flow tables and a positive installation tolerance. The [operating trial](../benchmarks/operating/PROTOCOL.md) includes the conditions and separate [independent equations](../benchmarks/operating/judge.py). On the KIT development issue, evaluating the same four condensers at 206 full windows raised the estimate from 41.53 to 43.41 dBA. A new MCP issue under both project criteria returned 42.78 dBA at the critical bound, 42.76 dBA at the loudest common sample and 41.39 dBA at the loudest centre. The shorter design used 9.31 m of liquid pipe. The new design used 10.585 m. Both also need equal gas lengths.

Reopened RVT SHA256 `ba76e0a096bbc01ae2f4a354617f88193f717075bea6899f9f8c37fc8ffcea14` passed all 40 editable item checks, 16 air and 24 service connections. Independent replay passed 1,245 design checks. Both AutoCAD plots and all 14 performance pages were inspected. Annual consumption stayed at 8,136.293 kWh for the modelled scope, with four rating warnings. This development exercise is excluded from the prospective comparison. No site acoustic measurement, confirmation of the platform or real low-speed commissioning is implied.

## Ceiling jet selection and native neck geometry

The existing [TMRA and fan calculation](../src/bsa/split_system/performance.py) handled one diffuser per diameter. The [Titus TMS product](https://www.titus-hvac.com/Products/Diffusers/TMS), [F110 data](https://www.titus-hvac.com/file/871/TMSperf_diffusers_2017.pdf#page=1) and [D-TMS-1.0 submittal](https://www.titus-hvac.com/file/287/TMS.pdf#page=1) support a second horizontal ceiling jet option. These are manufacturer documents. No licence to redistribute the documents, drawings or BIM families is assumed. The [local data](../src/bsa/split_system/tms20.json) record the PDF hashes, conditions, four bracketing measurements and dimensions used. BSA owns the [selection and envelope checks](../src/bsa/split_system/terminals.py), host geometry and independent replay. Existing pinned interpolation, bisection, geometry and solver dependencies suffice.

The [KIT replay](workflow/IFC_ROOM_AIR.md#diffuser-selection) used both original inputs verbatim. The first reopen exposed an inflated curved-solid bounding box. Reading concentric arcs on the two rims and checking native volume resolved it. A full repeat passed 185 independent design checks and native verification. The [new controls](../tests/test_terminal.py) cover operating points, neck, headroom, altered curves, misplaced schedules, face geometry and inlet clearance. All 131 selected tests passed. No added runtime or field evidence.

## IFC room intake for ducted split design

Existing IFC surface preparation validates restricted space prisms. It stops at 100 spaces and does not relate filled openings to outdoor stations. [ifc2plan](https://github.com/datarefinerylab/ifc2plan/tree/ece4ca2ab7f6d10f81e03c3f062f306de14fa904) supplied the MIT-licensed whole-ring nesting algorithm and opening and box helpers. [BSA source](../src/bsa/split_system/ifc_section.py) retains Burak Yildiz and Data Refinery Lab attribution. See [hashes and adaptations](../src/bsa/split_system/upstream.json) and the [licence](../src/bsa/split_system/ifc2plan.LICENSE). BSA owns the survey, GUID binding, north rotation, room schedule and reopened sheet checks. It reuses the pinned section dependencies and split pipeline. No upstream CLI or extra install is needed.

The [actual workflow](workflow/IFC_ROOM_AIR.md) ran through CLI and MCP. The KIT model SHA256 was `cfb2124497b25d9a72101075e84be0feb44ff669cb1bd3251be11efebeea945c`. It yielded 82 spaces, 121 walls, 77 doors, two columns and 206 windows. KIT permits use with attribution requested. No model is distributed in the source tree. Separately, [Veliskaki et al., SmartlivingEPC](https://zenodo.org/records/15782433), CC BY 4.0, supplied a real office and laboratory IFC for a rejection check. Of 115 spaces two had open or invalid section edges. Missing geometry on 24 windows and three doors, 30 unresolved curtain walls and 73 unfilled wall openings brought the review total to 132. No design input was emitted. The 125 selected regressions passed, including five new source, geometry, identity and swapped-label checks.

## Simultaneous flow and occupied-zone readings

An average supply and return check can hide opposite departures in adjacent intervals. The existing instrument reader already converts the input units and rejects non-increasing timestamps. The existing [project field criteria](../src/bsa/split_system/field.py) now use one effective draft temperature equation for both screens. The [paired calculations](../src/bsa/split_system/coincident.py) use the original rows. Acoustic Toolbox still supplies the separately attributed sound energy average. No new external software, standard text or numerical source was copied.

The [ERS check](../benchmarks/split-system/check_ers_flow.py) uses Naghmeh Ghalamsiah's [Figshare v3](https://doi.org/10.6084/m9.figshare.29297999.v3), real Iowa ERS measurements dated 23 August 2007. The source guide `01_RBC-ASHRAE1312/00_explanations.pdf` (SHA256 `e08f7992a4fa27057da62b152e56b82128133393486f46a01838255cd084882b`) and `FeaturesNames.xls` (`503eebeb66546de279ca6a661f70b60d7b1738737dd937638a7e18be338fcf55`) identify two parallel AHUs and their flow channels. The checker pins the two source CSVs. The API supplied no licence name. No raw readings, guide or spreadsheet are distributed.

The actual CLI and MCP runs agreed on both instruments' logs. For each unit SF-SST was 1 for the same 720 one-minute records from 06:01 through 18:00. The other 720 rows in each file were excluded, including two negative baseline return readings. The mean signed differences were −124.0874 and +323.7256 L/s for baseline and introduced return fan failure. The largest absolute departures occurred at 06:23 and 16:25. Independent conversion from cubic feet per minute matched within 1e-9 L/s. Neither log was assigned to an issued split or used for a pass claim.

Five separate synthetic controls used the logger map for the reopened commercial model. The two MCP tools flagged alternating ±24 L/s supply minus return and a 9/12 in-band distribution even though the averaged differences were zero and the averaged points were all in band. Each isolated effect and the combined case returned review. A sustained failure returned fail and an in-range control passed the software check. None grants site acceptance. See [replay instructions](workflow/SPLIT_MEASUREMENTS.md).

## Cooling capacity and indoor fan heat

The [exposure trial](../benchmarks/exposure/RESULTS.md) revealed a cooling airflow per capacity warning in each of 22 rooms. BSA passed the UK design point directly into a gross DX coil field. The [EnergyPlus 25.2 cooling reference](https://bigladdersoftware.com/epx/docs/25-2/input-output-reference/group-heating-and-cooling-coils.html) and [fan equations](https://bigladdersoftware.com/epx/docs/25-2/engineering-reference/air-system-fans.html) distinguish the coil duty from fan heat. OpenStudio model authoring and the large EnergyPlus engine are maintained separately. The installed, pinned EnergyPlus adapter already expands, runs and reconciles the reopened model. The new [BSA comparison](../src/bsa/split_system/rating.py) uses this path.

Daikin's [EEDEN21B](https://e2e.si/wp-content/uploads/2023/04/RXM-R9_tehnicno-1.pdf#page=29) and [EEDEN21A](https://api.klimakosar.hu/storage/3600/daikin_perfera_ftxmr_datasheet_eng.pdf#page=47) supplied one nearby net cooling test point per listed pair. These are manufacturer facts. BSA retains references, page and drawing IDs, file digests, suffixes and units. No proprietary tables, software or manual files are distributed. See the [assumptions and calculation](workflow/SPLIT_RATING.md). The fan heat estimate comes from BSA's modeled pressure and efficiency. The difference in test conditions stays explicit. No certified gross rating is inferred.

In [three post-trial reissues](../benchmarks/exposure/ratings.json) the installed host adapters and development MCP code produced the same decisions directly from the two inputs and weather. The original three annual inputs and meter totals were preserved. The additional gross cooling sensitivity reduced flow-per-capacity warnings from 22 to zero. All reports retained the original warnings. The [independent replay](../benchmarks/exposure/verify_ratings.py) confirmed SQL fan power, total capacity, sensible fraction, 8,760 hourly records per meter, native model, plot and report identities. No trial score changed.

## Field flow and multi-storey verification

The frozen simultaneous design and all four geometry, collision, issue and review integrations ran on [three fresh buildings](../benchmarks/exposure/RESULTS.md). Reopened native evidence passed for both arms. All three engineering comparisons tied. The post-reveal bound uses the independent platform geometry relaxation, existing SciPy linear and integer programs and a new discrete score feasibility check. No new solver or source was imported.

An additional [instrument replay](../benchmarks/split-system/check_office_flow.py) uses the September to October CSV in [Melgaard et al., Aalborg University, v3](https://zenodo.org/records/10673763), CC BY 4.0. [Table 9 of the measurement paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC11000166/) identifies the units and the earlier period with flow and pressure corrections. Keep the original external. The checker verifies SHA256 and copies only timestamps, supply fan airflow and differential pressure to a comma-delimited CSV without changing any cell strings. No upstream summary script or building management data is distributed.

The clean installed CLI and MCP both returned 9,504 five-minute samples of each channel, from 2 September to 4 October 2023, with no timing gaps. Independent recomputation agreed within 1e-10. Mean and peak flow were 1,085.7662 and 2,677.9399 L/s, including 3,614 zero-flow readings. Mean and peak fan differential pressure were 268.0556 and 981.1000 Pa. This unrelated BMS log has no issued IDs. Both checks kept its project status at review.

## Simultaneous multi-storey outdoor operation

The earlier platform run optimized one active level against windows at all heights. Running that search once per floor misses the energy from the other active floors. [Joint selection](../src/bsa/split_system/joint.py) is BSA source. It uses the existing [SciPy MILP interface](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.milp.html) to [HiGHS](https://github.com/ERGO-Code/HiGHS) as in the duct selection workflows. SciPy 1.18.1 is already pinned. The inspected scipy/optimize/_milp.py has SHA256 `803785ebcc365d1c04967a267650953da01ed285ee8be1c7a66a9fe3dbf75c3c`. Both projects use BSD-style or MIT terms respectively. Keep the maintained solver as an installed dependency. No solver source or extra user install was added. The original acoustic source and license record stays in [the split manifest](../src/bsa/split_system/upstream.json).

The discrete model selects one feasible package per zone and rejects intersecting exterior access footprints at overlapping casing elevations. A secant bounds log energy on each search interval. All surveyed receivers are checked after every solve. The reported gap applies only to retained stations. [Tests](../tests/test_joint_split.py) checked 20 comparisons against 256 combinations each, clipping, infeasibility, conflicts and 3D sound. The [separate checker](../benchmarks/exposure/judge.py) rebuilds receivers, sums source energy and checks circular service clearance at three positions. A change of 0.25 dB in a single source contribution was rejected at window o49. Replaying all six original platform issues preserved the previous tie and failed gate.

Development rerun on [Swiss Dwellings](https://zenodo.org/records/7788422) building 18609, site 11905, used six perimeter rooms on three levels and 40 recorded windows. Two choices changed against separate floor selection. With all six units on in both comparisons, the peak fell from 44.0841 to 43.7320 dBA, total one-way refrigerant length from 13.90 to 13.77 m, and the least loaded reach fraction from 0.99648 to 0.99383. The MCP issue passed 263 independent checks, including one reopened RVT, 60 editable objects, 24 air and 36 service edges. Six reopened DWG plots and 11 report pages were inspected. Three 8,760-hour simulation scenarios included a proposed 11,573.331 kWh facility case. These are predictions for the selected rooms with generic curves. Supports, service access above the casing, actual background, field flow and downstream disposal remain open. No trial credit was taken for this development building.

## Timestamped airflow measurements

The earlier split check compared a typed traverse with the selected RVT and a record digest. It could not establish whether the transcribed readings matched the export. The [log reader](../src/bsa/split_system/air_log.py) now reads raw channels, preserves timing exceptions and rebuilds the values for [the field check](../src/bsa/split_system/field.py). The existing CFD probe and TCF fan readers handle simulation and catalogue data respectively. Neither is a field instrument reader.

The equal-duration sound level mean in [sound.py](../src/bsa/split_system/sound.py) adapts dbmean from [Acoustic Toolbox](https://github.com/MitchellAcoustics/acoustic-toolbox/blob/df035ef0914c4aa84a084b384be54dd7b2cc1cda/acoustic_toolbox/decibel.py). The original file and BSD-3-Clause notice were rechecked against the [pinned hashes and modification record](../src/bsa/split_system/upstream.json). Two 50 dBA samples give a mean of 50 dBA. Two simultaneous 50 dBA sources give 53.0103 dBA. Unit conversions, timing and template checks are BSA code.

The independent [AAU replay](../benchmarks/split-system/check_air_log.py) uses [Melgaard, Juul, Nielsen and Jensen, v5](https://zenodo.org/records/21262042), CC BY 4.0, with the [measurement paper](https://www.nature.com/articles/s41598-025-11048-0) for instrumentation. Raw files are external. Both CLI and MCP read 16 velocity channels at 7,601 timestamps in the 50% server load interval. All sample means and extrema agreed with an independent reader. A 1,112 second interruption exceeded the declared 10 ± 1 second sampling interval. There was no project binding. This record does not establish flow, speed or noise at any of the retrofit sites.

On development building 18609 the MCP issue reopened one RVT and two DWGs with 20 editable objects, 8 air edges and 12 service edges. The two plots, 11 report pages and generated 96-channel map were checked. Simulated complete, interrupted and fluctuating series returned pass, review and review. The CLI rejected a changed log, a changed reading and an unrelated template. A manually transcribed file remained pending. See [the workflow and replay instructions](workflow/SPLIT_MEASUREMENTS.md).

## True room clearance

The [installed source check](../benchmarks/platform/RESULTS.md#installed-continuous-clearance-check) covers the change in the actual Setup.cmd package. Three fresh MCP issues reproduced the selected placements and passed native reopening and visual checks. The installed command rejected the 509.971579 mm clearance before issuing a model. No field measurements were supplied.

The [independent grid bound](../benchmarks/platform/ceiling.py) exposed a 0.028 mm shortfall hidden by a polygonal cap. The [clearance test](../src/bsa/split_system/geometry.py) uses line-to-boundary distance and column distance from the existing Shapely runtime. No new upstream code or data are included. The software test checks a wall normal between polygon vertices, exact contact with the allowed clearance, and the recorded Z004 near miss through the project solver. The installed solver's unchanged valid choices were confirmed separately through development MCP. See the [frozen study and later diagnostics](../benchmarks/platform/RESULTS.md).

## Readable room tags and complete rack search

Review of [the platform plots](../benchmarks/platform/RESULTS.md) identified a wall behind a room identifier and outdoor labels wider than their section outlines. The default [split label placer](../src/bsa/split_system/labels.py) now uses [the existing MIT textalloc candidates](../src/bsa/_cad/textalloc/upstream.json) from ckjellson/textalloc at 5ab4319e9798e76e07d05eb105b555855061e05f. The pinned file hashes and licence stay in that module. We reused its candidate grid and the BSA CAD text measurement function. Placement, nearest-edge leaders and the separate post-AutoCAD audit are BSA code. These are conservative font-box tests. Visual review remains required.

The acoustic solver now bounds whole groups of options before expanding a branch. It reproduced the three final submitted choices directly, including the four-room solution which the augmented session had improved on its own. The regression suite checks the bound against exhaustive small problems, a wall crossing a tag, a missing tag, and clearance after export. On a two-room development job the formal MCP issue, independent checks and visual inspection of both AutoCAD plots confirmed the relocated section IDs and 20 editable objects. The 59 focused tests passed. This work postdates the comparisons and cannot change their grades.

## Set-out tolerance, rack placement and glazing exposure

The [platform study](../benchmarks/platform/PROTOCOL.md) retains the pinned dbsum and geometric divergence implementations below and the previously integrated CAD checks. The layout search, service clearances, three-position stress checks, all-level survey and independent scorer are BSA code. No additional redistributed model files, licensed engines or dependencies. See [Titus, F69, 14-inch horizontal throw](https://www.titus-hvac.com/file/827/TMRAperf_diffusers_2017.pdf). Rechecking larger pairs found a one-foot discrepancy in two entries in the older short study table. Split selection now derives all throw rows from the same hashed product catalogue as the fan calculation. The original study inputs remain unchanged.

At development sites only, the independent judge reproduced three placement scores to 1e-6 across 70, 689 and 40 receivers. On 18609 the two MCP operations bsa_design_room_air and bsa_issue_room_air, followed by the independent native audit, recovered 20 editable items, 8 air connections and 12 pipe connections. Inspected both reopened CAD plots and all eleven report pages. The 57 split, room-air, spatial and setup checks included 5 mm placement, ±20 mm access, another storey's controlling receiver, large-unit minimum line length, all four catalogue pair duties and a one-micrometre reach boundary. Replayed the earlier six native issues, retaining the earlier release failure. Site air distribution remains unmeasured.

## Outdoor and pipe design for room splits

The new [split-system module](../src/bsa/split_system) builds on roomair loads and air placement, spatial_review, the existing Revit batch lifecycle and the native pipe creation and reopen examples in adapters/revit. The new outlet circuit and service schedules stay inside the private Revit job. Real connectors, OD, bore, fall and positions are read back. Reference wall voids are proposed allowances. A centreline intersection with any remaining background solid is a failure. Supports, weather sealing, structural and fire approval are outside the geometry check.

* [Acoustic Toolbox](https://github.com/MitchellAcoustics/acoustic-toolbox/blob/df035ef0914c4aa84a084b384be54dd7b2cc1cda/acoustic_toolbox/decibel.py) dbsum (BSD-3-Clause) and [Pawan Gu's propagation model](https://github.com/PawanGu/iso9613/blob/e940ce18fa2ca3b0b72fb0a9e78077bc49609023/iso9613/propagation.py) divergence_attenuation (MIT) are incorporated in sound.py. They were checked against their pinned Git blobs. [File hashes and changes](../src/bsa/split_system/upstream.json) accompany both licences. Python Acoustics supplies a similar summation and was excluded as a duplicate. Two identical 60 dB sources gave 63.0103 dB. Geometric divergence at 1, 10 and 100 m gave 11, 31 and 51 dB. Only broadband direct propagation is evaluated. Full octave-band site evidence would be required for a standards assessment.
* Manufacturer inputs are numerical readings. [Catalogue and provenance](../src/bsa/split_system/catalogue.json) identifies each PDF by URL and SHA-256. H tap data are interpolated on the plotted vector paths of Daikin drawings 3D081327C, 3D085960C and 3D081329C. Pressure at 145 L/s is 30.04 Pa on the smaller pair. Compare the 30 Pa chart marker. The larger pair has no untrimmed intersection within the chart for the short test circuit. That result stays unavailable. The project filter scenario and design trim are assumptions. The [FDXM manual](https://www.daikin.eu/content/dam/document-library/Installer-reference-guide/ac/split/fdxm-f3/FDXM-F3.FDXM-F9_Installer%20reference%20guide_4PEN550955-1D_English.pdf) and outdoor manuals bound the drain and line checks. Printed catalogue data, manuals, standards and native binaries are separate from the licensed source ports and are not redistributed as libraries.

Development controls on Swiss Dwellings building 18609 used two rooms, six independent native pipes, two outdoor equipment envelopes and two proposed air breaks. Revit 2027 saved, closed and reopened the second probe with a five-field pipe schedule, 12 reciprocal pipe links and zero service centreline intersections. Dedicated job exit 0. Mutations of the readback each triggered rejection for a disconnected liquid line, backfall, wall obstruction, reduced bore, wrong OD, exchanged system type and displaced condenser. These controls exercise the adapter independently of the final issue. The first probe lacked the penetration check. A focused 28-test run covering split systems, plant, room air and spatial review passed.

The formal room-air path now combines those sources with a BSA facade and discharge-space search, joint receiver optimization, read-back service verification, fan/system intersection and two editable sheet types. Pascal, BIMCraft, DDC and Text2BIM derivatives continue to run in the same issue. The occupied-zone check is a BSA implementation of [AIRAH equation 1](https://airah.org.au/Common/Uploaded%20files/Archive/Ecolibrium/2014/02-14-Eco-005.pdf) with [ASHRAE 2015 SI cooling bands](https://handbook.ashrae.org/Handbooks/A15/SI/a15_ch57/a15_ch57_si.aspx). No handbook or instrument software was copied. Four locations at three heights, the tolerance on flow, pressure, and the 80% sample target are project screens. A plotted throw circle, an assumed PMV air speed and a traverse are different evidence. A traverse requires a retained record, instrument IDs, calibration date and unchanged station identities.

MCP development issues on buildings 18215 and 18512 used two and four rooms. Both jobs exited successfully after RVT reopen, 20 and 40 editable mechanical objects respectively, 12 and 24 reciprocal pipe links, two AutoCAD reopen checks per job and visual inspection of both sheet pairs and 10 and 11 report pages. The larger floor required a 1:300 overview and enlarged plan and section details. A blank template on the four-room job returned review with 118 missing items. Re-reading the smaller job through bsa_review_room_air and bsa_read_bcf recovered its speed sensitivity with no unresolved referenced elements. The development controls also exposed a shared indoor identifier in two schedules, an invalid CAD line weight and an unregistered worker. These were corrected before freezing. Warnings on generic coil ratings, alternative speeds, envelope coverage and downstream drainage remain explicit.

## Validated integration on partitioned dwellings

The [paired study](../benchmarks/roomair/RESULTS.md) keeps design scores separate from later source ports. Running the new coordination and BCF readers on all six original deliveries linked every referenced component. Both arms retained two primary comfort findings in building 324 and eight air-speed sensitivity findings across all sites. The supplementary control placed three artificial columns in development building 14870. The reopened replan cleared all three equipment reservation overlaps. One air-speed concern and an enclosure requiring 0.1 mm gap treatment remain. See the [numerical record](../benchmarks/roomair/evidence.json).

The integrated package uses the four MIT adaptations below. Other inspected files had narrower applicability to this job.

- [Pascal room graph](https://github.com/pascalorg/editor/blob/c7ac5442e4c30789ff43f54faeafc81147a772c8/packages/core/src/lib/room-graph.ts) processes wall endpoints, centreline offsets and curves in an editor node graph. These test inputs already contain metric polygons. Preserving their measured edges avoids closing real gaps with an editor's junction tolerance.
- [BIMCraft schedule generation](https://github.com/IPedrax/BIMCraft/blob/48cc95101ee094155d4e583c9d4a652ff0b69f2d/crates/core/src/schedule.rs) expects BIMCraft family parameters and expressions. Here, the native Revit schedule and an independent check of actual DWG entities retain the issued element identities. The separate RVT parser and its third-party sources remain outside BSA.
- [DDC validation reporting](https://github.com/datadrivenconstruction/DDC_Skills_for_AI_Agents_in_Construction/blob/410ed1e71e4a5c6fd231afd0c8d1e586a9f546e8/1_DDC_Toolkit/BIM-Analysis/bim-validation-report/SKILL.md) covers configurable data completeness. BSA keeps its measured port, schedule and meter checks tied to the submitted design.
- [Text2BIM's workflow](https://github.com/dcy0577/Text2BIM/blob/b71b83d0d6640e7dfe7af3fda17b40fb3cfd70dc/tool_agent/multi_agents_workflow.py) uses a Solibri installation for its review loop. The local design option replays the original annual evidence before issuing a separate conditional proposal. It has no Solibri dependency.

The source licences cover the adapted code. The [building data](https://zenodo.org/records/7788422) have separate CC BY 4.0 terms. The product tables, weather archive and their source hashes are identified in the [project inputs](../benchmarks/roomair/brief.json). Manufacturer PDFs, climate archives, Autodesk binaries and project deliverables are excluded from this commit.

## Reopened room context and coordination feedback

The room issuer now consumes four source ports from the screenshot review. They live in `src/bsa/spatial_review` behind installation review and BCF import. Each selected file and its licence was matched to the Git blob of the specified revision. The directory contains the corresponding MIT notices, [input hashes and changes](../src/bsa/spatial_review/upstream.json). No new upstream checkout, model training or editor runtime is required.

| Reviewed source | Incorporated and exercised | Limits |
| --- | --- | --- |
| [Pascal Editor, zone-coverage.ts](https://github.com/pascalorg/editor/blob/c7ac5442e4c30789ff43f54faeafc81147a772c8/packages/core/src/agent-operations/zone-coverage.ts) | `pascal.py` ports clear-floor subtraction, equivalent width and exclusion of narrow residuals. Controlled cases include a 0.6 m2 shared patch, a 3 m2 unclaimed strip and a 140 mm sliver. | Shapely opening with mitre joins replaces edge-band booleans. Heuristic widths are screening values. Report raw and 0.1 mm edge closure separately. Unmeasured or adjusted boundaries require review. |
| [BIMCraft, clash.rs](https://github.com/IPedrax/BIMCraft/blob/48cc95101ee094155d4e583c9d4a652ff0b69f2d/crates/core/src/clash.rs) | `bimcraft.py` ports Box3 overlap, deterministic sweep on the widest axis, category filters and pair budgets under the MIT option for crates/core. The 0.5 m3 prism intersection, disjoint profiles with overlapping bounds and touching faces were checked. | Revit readback positions and dimensions determine vertical reservations. True plan intersections exclude false bounding-box hits. A reservation is conservative for round ducts. No mesh kernel or RVT parser copied. |
| [DDC, Python in clash-resolution-analyzer](https://github.com/datadrivenconstruction/DDC_Skills_for_AI_Agents_in_Construction/blob/410ed1e71e4a5c6fd231afd0c8d1e586a9f546e8/2_DDC_Book/4.3-BIM-Validation-Pipeline/clash-resolution-analyzer/SKILL.md) | `ddc.py` includes the discipline matrix and repeated system-pair grouping. Three added columns in a copy of development building 14870 produced three unit reservations and one repeated pattern. BSA moved the three units by 1.22, 0.96 and 1.22 m on replanning. | Only MIT skill code excerpts were adapted. The [separate notices](https://github.com/datadrivenconstruction/DDC_Skills_for_AI_Agents_in_Construction/blob/410ed1e71e4a5c6fd231afd0c8d1e586a9f546e8/NOTICE.md) cover other resources. No book, price database, automatic resolution approval or third-party agent instructions added. |
| [Text2BIM, solibri_checker.py](https://github.com/dcy0577/Text2BIM/blob/b71b83d0d6640e7dfe7af3fda17b40fb3cfd70dc/tool_agent/solibri_checker.py) | `text2bim.py` adapts issue counting, topic text and component references. BCF 3 roundtrip, a legacy topic with an unrelated viewpoint, IFC lookup, missing IDs and an invalid link were tested. | Read referenced entries in memory. Use explicit selection and identity, retain unresolved references. Reuse BSA's pinned bcf-client and IfcOpenShell. Excludes web_palette SDK, host scripting and Solibri execution. |
| [PerAct²](https://github.com/markusgrotz/peract_bimanual/tree/bb0232a6ba3fe116566e9568f0c7af980ed6703d) | Examined repository structure, root Apache 2.0 terms and task description. No source imported. | Bimanual manipulation policies require robot state and demonstrations. No applicable architectural partition or terminal sizing function identified. |

New MCP operations `bsa_review_room_air` and `bsa_read_bcf` also work on earlier saved deliveries. The automatic path links BCF topics to native IDs and reports coverage and uncertainty. The original seven-room development issue had 54 possible mechanical / background pairs, zero positive intersections and one additional air speed concern in Z001. The generated BCF reopened with all three requested Revit references resolved. See tests/test_spatial_review.py. Tests with deliberate conflicts are controls, separate from the held-out trial.

## Reopened room air systems

Reused the BSA plant connector family builder, private Revit batch lifecycle, native drawing document export and plot checks, field geometry and the independent paired runner. No third-party host code was copied. In `src/bsa/roomair`, real room boundaries become Revit rooms and separate unconditioned reference solids represent source walls, columns and openings. Per-room supply and return systems use rotated native families with editable instance flow, two physical duct links and one nominal indoor unit envelope. The selected outdoor pair is metadata. The shared plant host keeps its original roof and shaft path. The new MCP operation bsa_issue_room_air loads the project weather, restores a dedicated, checksum-verified EnergyPlus tree on first use and derives results after reopening. A separate tree avoids treating local Python caches from the older OpenStudio integration as verified release bytes.

Development run 14870 used both an explicit plan and automatic issue via stdio MCP. Revit 2027 reopened 7 rooms and 35 editable mechanical objects with 14 reciprocal paths. No host notices. Both dedicated processes exited with code 0. AutoCAD 2027 reopened 2 DWGs per run and preserved editable entities including dimensions. The inspected plots matched the automatic run pixel for pixel. Final report reopened with 6 pages including 3 fan speeds per room and 3 annual simulations. Changing a flow, a peer or T50 is rejected by the regression suite. A missing physical peer was also rejected in a modified in-memory copy of the real receipt. No computed PMV, pressure margin or catalogue reach can stand in for actual commissioned measurements. See [trial protocol](../benchmarks/roomair/PROTOCOL.md).

## Partitioned rooms and annual comparison

* Reused BSA field space polygons, glazing attribution and the pinned fluids interpolation used by the existing terminal module. The prior annual rectangular envelope cannot represent these room polygons. New service in `src/bsa/roomair` uses the existing Windows EnergyPlus 25.2.0-cf7368216c installation, expansion utility and native completion audit. It fixes explicit flow at each fan, unit and coil, checks each against SQL and accounts for every hour, meter and room. The documented unwritten SQL flags exception remains visible. No patched simulation results.
* Incorporated the MIT [pythermalcomfort](https://github.com/pythermalcomfort/pythermalcomfort/tree/d5aab373285c0c65ff3495378036986360354067) Fanger kernel, PPD transformation, applicability checks and SI conversion into `comfort.py`. See adjacent `upstream.json` for pinned original file hashes and changes, and `comfort.LICENSE` for the original notice. NumPy replaces the runtime compiler. Across 204 dry bulb, clothing and speed combinations the maximum absolute PMV difference against the frozen scalar source was zero. Occupied hours outside applicability remain in the denominator. Relative air speed is an assumption, independent of diffuser neck velocity.
* [Swiss Dwellings v3](https://zenodo.org/records/7788422) by Matthias Standfest et al., Archilyse AG, CC BY 4.0. Field extractor changes include metric room identifiers and coordinates, inferred exposures, simplified thermal surfaces and redistributed glazing. Source heights may include defaults. [Daikin UK performance](https://www.basildonacr.co.uk/wp-content/uploads/2023/11/FDXM-F9-RXM-R-Datasheet.pdf#page=2) and [Titus horizontal TMRA](https://www.titus-hvac.com/file/827/TMRAperf_diffusers_2017.pdf#page=1) supply selected numerical facts for the task. References, file digests, assumptions and units in `benchmarks/roomair/brief.json`. No permission to redistribute product sheets, standards or weather is assumed. The [Zurich comparison weather](https://climate.onebuilding.org/WMO_Region_6_Europe/CHE_Switzerland/) is a separately provided input. The 25 model uses the documented medium tap to stay within generic DX flow bounds. Fan curves and non-isothermal throw require evidence.
* Development building 14870. CLI design-room-air produced seven selections. Each of three runs reconciled 8760 hours, 12 months and annual totals with zero EnergyPlus warnings. At 22 C, 4/7 rooms met the project PMV and PPD hour threshold, at 22.8 C 7/7 did. Electricity was 12867.38 and 13430.57 kWh respectively. Changing SHGC from 0.45 to 0.31 at 22.8 C increased it to 13558.55 kWh. Served areas only, imposed climate, idealized interzone boundaries, single-speed curves. No calibrated prediction or construction approval. Regression cases in tests/test_roomair.py include missing hours, product and throw limits, coordinates, comfort and bad weather.

## Independent roof plant validation

[Final comparison](../benchmarks/plant/RESULTS.md) and [machine-readable results](evidence/plant-final.json).
The installed source freeze `5a8ff2be7458ca5919043dca9af2c5c6a7e6fc8e`
excluded 84 prior candidate sites. Three new building types were selected before design.
Both arms passed 65/65 checks and reopened all three coordinated issues. The direct MCP
calls independently passed 65/65 with the same selected specs as the assisted jobs.
The three direct files were issued separately. Each cohort included 199 editable
MEP objects, 40 full paths and six visually reviewed AutoCAD plots. This validates
the bounded air-side design method. The shorter layouts increased required terminal
reach. Equipment selection, measured comfort and building approvals remain open.

No further third-party source was added. Reused [the existing port check](../benchmarks/plant/trace_control.py)
on nine native issues, including the three direct ones. The clean package installed its
own dependency environments and used the licensed Autodesk hosts. Focused application,
MCP, IPC, field and coordination tests passed 60 cases and 199 subtests. The reference
library case that patches the entire environment was isolated in a separate test process
after a Windows empty Git configuration value disappeared on restoration. The CadQuery
check used the setup-provisioned interpreter.

## Frozen replication and direct product replay

[Per-answer checks](evidence/plant-replication.json) at `4f1a9ce` cover three existing
Berlin shells. The inferred open plates, occupancy and new roof plant were study
conditions. Codex with BSA and stock Codex both passed 69/69. Six native RVTs,
14 DWGs and 44 report pages were checked, with 96 physical terminal routes.
Cumulative design time was 629.25 versus 889.32 seconds. Duct lengths totalled
172.6212 and 179.7353 m. The workshop required an agent-authored solution after
the direct BSA command rejected a box. The office layout was also adjusted.

[The revised command](workflow/ROOFTOP_HVAC.md) was then invoked without a submitted
proposal at `5a8ff2b`. Three replays passed 69/69, reopening all three models, seven
new DWGs and 22 report pages. These are known cases. No host edits or UI interventions
during either set of jobs. The independent [route check](../benchmarks/plant/trace_control.py)
uses standard Python only. It walks reopened port observations and checks ordered
pressures, direction and balance. It also rejected four altered records on a
development model. This extra check did not alter the anonymous grades.

## Independent placement at recessed facades

A separate direct MCP call at `4f1a9ce` failed on a recessed workshop. A uniform
640 mm inset could put a junction beyond one face even where the terminal fit.
Reused the existing Shapely and NumPy engines, the station fabrication interface and
the network and pressure validators in [plant](../src/bsa/plant). No new third-party
source or model output embedded. [stations.py](../src/bsa/plant/stations.py) checks
opposing half-strip polygons and takeoff and outlet envelopes independently. It
offers reach, central and compact arrangements at several shaft positions.
The ranking uses length, surface, static pressure and displacement scaled by strip
width and depth. These are screening heuristics. Supply throw and comfort are open.

On previously seen inputs the new solver passed 69/69 checks on the three new plates
and 92/92 on the four earlier plates, using the current independent judge. The new
three proposals used 81.35, 20.77 and 56.68 m between duct faces.
`tests/test_plant.py` passed seven tests including mirrored synthetic recesses, a
shorter route against central stations at no increase in maximum static, and rejection
of an impossible reach. The check made no change to the second frozen comparison.
See [the next trial](../benchmarks/plant/PROTOCOL.md) for the independent replication.

## Native plant replication gate

[First lock and post-run controls](evidence/plant-pilot.json). Revision
`ea9865f411640bc2ef1061a9ec545d43064c27f1` was installed with a clean Setup.cmd.
The first independent referee clipped some west facade at a nominal strip edge. Its raw
counts are invalid evidence for a superiority claim. Recalculation for both arms found a
15 m³/h building deficit in the stock office plan. Five of the six original plans issued.
The industrial OSM tag conflicted with a municipal office record for site 125208759.
An industrial supplemental pair was locked separately before running either group.
Both supplemental operators stopped at a 2.76 mm endpoint-sum offset. Its BSA design
command failed, and Codex provided its own plan. No submitted answer was overwritten.

The [replication protocol](../benchmarks/plant/PROTOCOL.md) excludes all 41 distinct ways
queried during this selection. It requires evidence for actual use, local geometry translation
before computing orientation, and independent area and facade closure checks. `plant.sheet`
now dimensions the two actual extrema. Native drawing errors in the first run reached
1.31 mm. A fresh two-floor control showed 0.00 mm at both extremes after correction.
The revised package binds instance airflow, compares symmetric endpoint setbacks and checks
schedule completeness. The retail control measured 71.7954 m between duct faces, including
weather and shaft segments. Both revised AutoCAD plots were visually inspected.

The three physical controls in `benchmarks/plant/controls.py` ran on the revised development
model. The equivalent safe operator and a second DWG-to-RVT check are retained in
`benchmarks/plant/operator_native.py` and `supplementary_readback.py`.
The recalculation and controls are separate from the frozen design grades.

## Residential drawing replay and editable air quantities

Further development on the same three former residential cases samples usable wall strips at
up to 32 intervals and refines the air terminal grid in `field/design.py` and `field/search.py`.
The wall-opening and minimum-distance filters remain in force. `field/transfer.py` assigns
local T marks to proposals. Both the coordination drawing and report now use those identifiers.
No third-party code was added. This follows the earlier assisted-routing reuse record below.

The existing 503 independent checks passed again. 963, 17042 and 2085 used 164.14, 69.57
and 91.17 m respectively, 324.88 m total with 17 turns. The three IFC readbacks found
147 segments, 294 connections and zero schema errors. All 14 floor-unit DWGs reopened
in AutoCAD. Reviewed all 14 A1 plots, matched 19 T marks and free areas in native exports,
and balanced each room within 0.01 m³/h using the transfer ledger. Survey and approval of
the free paths are still open. The three field cases are now development material.

Revit 2027 development controls used a dedicated duplicate of the retail rig. Changing a
terminal type could create an unmarked fitting. The reviewer now names the unknown neighbour.
AssignedFlow rejected a write on a fixed connector. The existing Autodesk API integration now
binds the connector flow to an editable instance parameter. The saved control retained 12115 m³/h
at VS2 while BS11 and BS21 changed from 1810 and 1795 to 1795 and 1810 m³/h.
Physical disconnection at S11, a false label at S11 and equal-total swapped duties each failed
review after reopening. Job processes exited normally. These controls test the checker independently
of the blind design submissions. `tests/test_plant.py` covers missing references and locked duties.

## Physical supply and extract from rooftop plant

The earlier dwelling workflow stops at a service interface. The new `bsa.plant` package uses a
packaged all-outdoor-air heat pump with balanced sensible heat recovery. It is scoped to open-floor
refurbishments. No recirculating, process, combustion, smoke-control or wet distribution service is inferred.

* [ht/hx.py](https://github.com/CalebBell/ht/blob/85e0ee686ec91b35919925fd31d73d140a9de135/ht/hx.py#L322-L329)
  by Caleb Bell, MIT, revision `85e0ee686ec91b35919925fd31d73d140a9de135`.
  Adapted only the independent counterflow branch for the two balanced streams in `recovery.py`.
  Retained the unmodified notice in `ht.LICENSE` and both original SHA-256 values and changes in
  [upstream.json](../src/bsa/plant/upstream.json). Tested unity, unequal capacity rates and invalid states.
  No third-party equipment tables. Reused BSA's existing PsychroLib moist-air code and the pinned
  fluids Colebrook engine. Inputs in [brief.json](../benchmarks/plant/brief.json) are trial project conditions.
* Native ducts, editable fitting and terminal families, real supply, return and weather systems, walls,
  pierced slabs, views and schedule are issued via the installed Revit API and pinned private runner.
  [native.py](../src/bsa/plant/native.py) compiles data for the fixed command in `_revit.py`.
  [readback.py](../src/bsa/plant/readback.py) validates both physical references, direction, flow,
  size, origin, edit rollback, tags and every terminal path against the submitted design.
  AutoCAD remains the existing drawing-document adapter. No host binary redistributed.
* Development shell [OSM way 118861198](https://www.openstreetmap.org/way/118861198),
  © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL 1.0.
  Height and floor count from [Berlin Environmental Atlas](https://daten.berlin.de/datensaetze/gebaudehohen-umweltatlas-wfs-d918088d),
  dl-de-zero 2.0. Geodata and native files are separate from the source licence.
  Floor spacing, new penetrations, site access and roof capacity need confirmation.
* A development probe with two connected ends gave zero flow until a mechanical system and calculated
  source were assigned. The first full trial exposed a return main with the right quantity and wrong
  classification. Rebuilding with explicit system types resolved it. A dedicated development instance
  required one Windows accessibility acknowledgement of off-axis outline warnings. The private command
  now journals those warnings and IDs, rolls back errors and rejects unexpected warnings at review.
  An early plotted title collided with the frame. The revised layout passed both plot inspections.
* 2026-12-13, MCP `bsa_design_plant` then `bsa_issue_plant`, two occupied floors, 8 zones,
  12115 m³/h, 77 editable objects, 38 physical ducts, 16 complete paths, two native DWG reopenings
  and seven PDF pages read back. Both 50 mm controls measured 49.996 mm. The job exited with code zero.
  RVT SHA-256 `6101a59ceb2e753569517e7d698bbd321fc836e0b32e70ef806f5a0100dd7f62`.
  Performance PDF SHA-256 `5b6e22c6fff4e26d739ffe5cd773e65be1d4cadb94478454dcc4516069d49755`.
  Regression command `python -m pytest tests/test_plant.py`. The physical readback and plot
  results do not certify the building, fittings or products.

## Generalising assisted residential repairs

The 2026-12-13 development replay uses the former [paired inputs and unchanged checks](../benchmarks/field/RESULTS.md).
The author's own BSA-assisted scratch work from that run informed this change.
Case 3 route.py (SHA-256 `8765a6395f0336ad703d371376b50deffccab9f2e1622f85f9db332adf3c6ed9`)
and finalise.py (`a15b94136b700e5d17256abb7a35bceee73076772eb7a1bb0357a2eb95f7ccf8`)
supply the vectorised visibility and adjacency sampling in `bsa.field.search`.
Case 2 refine.py (`dc164c86667432f57b779c7f42995c3d2b830f5473c2fe55936ab4cf173bda45`)
informed endpoint variation. No case IDs, plans, input geometry or sampled answers are embedded.
BSA now tests several hub placements, a bounded neighbourhood of the retrieved seed, usable wall strips,
and inset visibility vertices. Exact branch envelopes are checked against other branches in each service plane.
The 2.85 m search limit and strip dimensions are coordination heuristics. Throw and coverage need review.

`bsa.field.transfer` uses integer min-cost flow on the existing pinned NetworkX engine. It prices door
adaptations, inferred open passages and possible internal grilles separately. It then rechecks the rounded
additional free areas on a fresh capacity calculation. Obstructed, protected and unexplained gaps cannot
supply a new path. Provide known protected room, wall and door IDs in `air.protected_ids`.
All added paths need a survey and fire, acoustic and structural agreement. No new downstream licence.

| MCP bsa_design_building, then benchmarks/field/judge.py | Checks | Branches | m | Turns | Projected residual m³/h |
| --- | ---: | ---: | ---: | ---: | ---: |
| 963 | 130/130 | 40 | 170.51 | 13 | 0 |
| 17042 | 162/162 | 48 | 81.37 | 0 | 0 |
| 2085 | 211/211 | 59 | 95.71 | 8 | 0 |

The 347.59 m sum includes both hydronic legs. The middle case is still 1.89 m longer than stock.
The earlier 408.37 m assisted design had five fewer bends. The 503 prior checks do not score transfer.
Supplementary tests cover blocked paths, openings, protection, missing evidence and balance.
Ran `python -m pytest -q tests/test_field_design.py tests/test_field_issue.py tests/test_field_physics.py` (11 passed).
These are in-sample design regressions. The original blinded results are unchanged.

## Dwelling field study results and reproducible checks

The [frozen study](../benchmarks/field/RESULTS.md) and [redacted invocation and issue evidence](evidence/dwelling-field.json)
separate the original six paired runs from two post-study presentation changes.
The existing AutoCAD reader and BSA MCP IFC port inventory were applied to both arms.
The supplementary contact list uses IfcOpenShell and Shapely on the saved centre lines.
These engines are pinned in the existing HVAC installation. No additional upstream
sources or private model geometry were distributed.

The three frozen CLI replays without agent iteration passed 495 of 503 checks.
Assisted design passed 503 and stock Codex passed 493. The first issuer completed
two of three buildings in each group. With the same plan bytes, a separate issuer
compatibility replay reopened six IFC models, 28 DWGs and six performance reports.
Design scores were left unchanged. Outstanding transfer, aperture and plant checks
remain explicit in the results. Nine field tests passed after the reporting changes.

## Apartment issue and frozen comparison method

The [IFC4 author](../src/bsa/field/model.py) reuses the pinned IfcOpenShell runtime
and the distribution port conventions already used by BSA route inspection.
It reopens each branch, checks bore, loss, flow, physical reciprocal port edges and
takeoff ownership, checks placement and tessellates the saved shape.
The [two-view sheets](../src/bsa/field/sheet.py) use the existing drawing document
contract with AutoCAD Core Console path guards, DWG entity readback and calibrated
plot checks. [Thermal reporting](../src/bsa/field/report.py) reuses ReportLab and
PyMuPDF. There is no additional host plug-in, family library or UI automation.
The [study protocol](../benchmarks/field/README.md) distinguishes these operations
from an RVT test, full plant or construction acceptance.

MCP `bsa_issue_building` regenerated development building 483 from the saved
proposal. The IFC reopened with 66 spaces, 105 runs, 210 reciprocal links and
zero schema errors. Six DWGs passed independent reopening with 2,112 corresponding
editable entities. All six A1 plots were inspected. The second apartment type
exposed an exhaust mark on a wall, corrected by testing the architectural ink
envelope and replotting apartment 12266. The performance PDF reopened with eight
pages. The revised plan tests disconnect a port, change a bore, change a duty
and refuse a stale proposal against a changed brief. Independent development scores
were 335/335 for 483, 358/358 for 1349, 308/308 for 17092 and 42/42 for 2980.
These examples must not be counted toward the held-out score.

## Dwelling distribution and independently checked retrieval

[Design](../src/bsa/field/design.py) reuses the pinned Shapely geometry engine,
NetworkX visibility search and minimum cuts, BSA's [Darcy solver](../src/bsa/_networks/network.py)
and its pinned fluids Colebrook implementation. All are already maintained or provisioned
within the project. The project-specific candidate ranking, radial containment checks and
door sizing live in [routes.py](../src/bsa/field/routes.py). There is no extra solver checkout.
The apartment interface bounds this design. Local coil return, transfer openings, changes of
plant mode, facade connections and minor losses require review.

[Development screening](../benchmarks/field/screen.py) tried 87 buildings, retained 613 unique
single-terminal room signatures from 58 buildings and preserved
[rejection counts and scope](../src/bsa/field/screened.json). A unit must pass the separate
[geometric and hydraulic tests](../benchmarks/field/judge.py) with room peaks checked by a
[three-node matrix solution](../benchmarks/field/reference.py). A calculated door improvement
is allowed. Retrieval checks new clearances and does not copy a previous room's duties.
Run `python benchmarks/field/screen.py ARCHIVE OUTPUT` to regenerate from the base seeds.

On development building 483 the CLI `bsa coordination design-building` and stdio MCP
`bsa_design_building` agreed on 6 apartments and 105 runs. All 335 automatic checks passed.
39 out of 42 served rooms used unit-screened examples. The seven tests in
`tests/test_field_design.py` and `tests/test_field_physics.py` also cover a disconnected
route, misplaced airflow with an unchanged total, blocked balance and a revised brief.
This evidence does not establish installation suitability or blind-test performance.

## Dwelling geometry and seasonal design days

The residential tree commands start from project duties. The new [field modules](../src/bsa/field)
derive outdoor air and room loads from a client brief and metric geometry. These calculations
do not replace project weather, a ventilation standard or a construction review.

* [RC_BuildingSimulator](https://github.com/architecture-building-systems/RC_BuildingSimulator/tree/97c1cdd72679de891e2a8526a991dc59234873bb)
  supplies the hourly nodal equations and setpoint interpolation. Credit the Department
  of Architecture and Building Systems, ETH Zürich in any research, as required by its amended MIT license.
* [PsychroLib](https://github.com/psychrometrics/psychrolib/tree/3066345dc8cf91bf59134147cf917f982c1fce13)
  supplies the SI saturation, humidity ratio and enthalpy kernels under MIT.
  [Source pins, original hashes and changes](../src/bsa/field/upstream.json) accompany both complete licenses.
  The adapted implementations run locally without either upstream checkout. With the pinned
  files under rc/ and psy/, `python benchmarks/field/parity.py ROOT` reproduced all 100 RC
  states including ideal convective delivery and all 101 moist-air states from -40 to 60 °C.
* [Swiss Dwellings v3](https://zenodo.org/records/7788422) by Standfest et al., Archilyse AG,
  is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) geometry, separate from software licensing.
  Archive SHA-256 is 382e528fae3220b7747f4e6bc7d79261fee1b5d4d7902f18c548c0e6f22ef80a.
  `python benchmarks/field/library.py ARCHIVE src/bsa/field` produced 7,112 room profiles
  from 100 buildings on 100 development sites and 5,411 unique use/shape seeds passing
  reprojected 450 mm disk clearance. See [transformations and digest](../src/bsa/field/rooms.json).
  These are architectural examples with generated seeds. No installed terminal, as-built
  service, confirmed headroom or engineering approval is inferred. The search excludes
  same-site and identical signatures and checks the proposed points again.
* [Daikin FWT data](https://www.daikin.eu/content/dam/document-library/installation-manuals/as/fan-coil-units/fwt-ct/FWT-CT%2CFWT-GT_R08019037507J_Installation%20manual.pdf)
  and Zehnder [Q350](https://www.zehnder.co.uk/en/indoor-ventilation/solutions/mechanical-ventilation-with-heat-recovery/zehnder-comfoair-q350-st/zehnder-comfoair-q350)
  and [Q450](https://www.zehnder.co.uk/en/indoor-ventilation/solutions/mechanical-ventilation-with-heat-recovery/zehnder-comfoair-q450-st/zehnder-comfoair-q450)
  are references for nominal points only. No manuals, product families or normative texts are redistributed.
  The trial client assumptions are separate in [brief.json](../benchmarks/field/brief.json).

`python -m pytest -q tests/test_field_physics.py` passed four checks covering numeric
anchors, periodic loads, latent capacity shortfall, the site split, holes and spacing.

## Residential native issue and independent review

See the [source and host acceptance record](evidence/residential-air.json) for both timed
planning runs, clean installation, reopened fault fixtures and subsequent diagnostic checks.

The [exercise and entry points](../benchmarks/residential/README.md) reuse Revit 2027.3 through
the pinned private pyRevitRunner and native AutoCAD Core Console through cad_intake and
storey_sheet_check. Host content remains local. The BSD-3-Clause NetworkX 3.7 traversal
in `_bim/port_paths` checks reachability separately at the equipment interfaces. Geometric
checks distinguish curve taps on the duct skin from ordinary end contacts. Authoring, branch
revision, local-search moves, intersection volume checks and report generation are BSA source
under `_air`, `_bim` and `_cad` with the residential prefix. The PDF uses the pinned ReportLab
dependency. No additional upstream code or manufacturer documents were copied.

The stock and assisted proposals, original default and refined default all passed grade.py
using the same survey. It rejected a broken physical contact, a wrong distribution preserving
total flow and a stale label. The refined issue retained 83 identities, 15 terminal paths,
an editable 2,075 to 2,325 mm dimension, 45 schedule cells and 15 plan notes after AutoCAD
reopening. Both refined AutoCAD plots were visually inspected. One cupboard returned by
the Revit intersection filter had zero positive intersecting solid volume. The 15 nonzero
partition contacts are held for review. The independent native reader matched all 14 supply
terminals to their expected rooms. The return grille on the boundary stays unassigned in the case
index. The tested host recipe is scoped to the sample and the specified change.

## Setup geometry starter set

The HVAC profile now runs `bsa.knowledge.starter` inside the installed interpreter.
It uses the already registered [buildingSMART community sources](https://github.com/buildingsmart-community/Community-Sample-Test-Files/tree/31eb1dd0a0406fb9ebf0ebd823b48e1ec95afc08)
and their fixed LFS hashes in `knowledge/case_samples.py`. BSI (2020), Medical-Dental Test Files
and Duplex Apartment Test Files, CC BY 4.0. Original files are downloaded locally. Derived room
and supply-pair checks use the existing IfcOpenShell and BSA geometry readers. Reopening the two
indices yielded 263 and 42 rooms respectively, with 13 and 0 admissible pairs at geometry grade.
No reviewed flow, product approval or engineering acceptance is implied. The eight direct zones
on the residential floor had no eligible layout match. The design recalculated from the brief.
An explicit project library remains authoritative. The starter and setup tests include selection,
hash rejection and preservation of existing data.

## Residential preliminary air design

The operator and independent planning runs share the [frozen brief](../benchmarks/residential/order.json)
and the [exchange requirements](../benchmarks/residential/work-order.md). The supply layout, single
offset search, transfer grouping and equal-weight comparison in `_air/residential_*.py` are BSA code.
Existing sources reused in place include MOOSAS (room boundaries), the MIT hvac-fitting-loss SI
section functions (revision 5158848, see `_air/section_duty`), BSA air_load and air_tree_flow, the
pinned fluids Colebrook solver through network.friction_factor and Shapely polygon predicates.
Source, attribution, hashes and modifications remain with each prior integration. No new external
repository or CAD path generator is required. The [GMCAIR 4KTA table](https://www.gmcairgrille.com/files/products/units-of-measurement/en-us-english/performance-data/4-way-aluminum-square-ceiling-diffuser-performance-data.pdf)
supplies one effective area from page 1 for a velocity screen. No catalogue, product family or
Autodesk model is redistributed. The trial loads and local coefficients are assumptions.

`bsa coordination design-air` on the fresh L1 survey returned 26 accounted primary spaces,
8 direct zones, 14 supply outlets and six layouts. Each layout was checked again with the
specified change. The initial choice was 57.254 m including the return and tail with 435 L/s.
The shared checker recalculates both stages from the submitted coordinates. The residential,
whole-storey and coordination tests passed (23 tests), including a concavity with an interior
void, an equal-total allocation error and a capacity threshold crossed on revision. MCP route
checks passed. This result alone does not establish a constructible design.

## Repository-level drawing inventory

### Residential air survey

The [Autodesk Pacific Continental Residence](https://help.autodesk.com/cloudhelp/2027/ENU/RevitLT-GetStarted/files/GUID-8D515481-AF33-4C33-9DBC-962D4E969D6A.htm)
is a local Revit 2027 teaching sample. No prior case or benchmark in this
checkout used it. Keep licensed RVTs, templates, families and native logs
local. The documented Revit API and pinned private runner read the primary
options, space loops, physical solid bounds and port sizes in a copy. The
temporary family transaction is rolled back. A first exploratory family
copy needed a duplicate-material confirmation in the private host. The
subsequent copy probe used the native destination-type handler and exited
without interaction.

The [MOOSAS source](../src/bsa/_bim/moosas/upstream.json) is maintained at
dbf4eb6 under Apache-2.0. The contour and assembly stages use discovery
cutoffs for area and width. These suppressed a 610 mm wide closet. The
wrapper now scopes the cutoffs and area precision to a single known native
enclosure, restoring the original constants in the same worker. The shared
storey validator checks each closed-space XML reload, its height, boundary,
holes and area. The CLI survey of L1 found 26 primary rooms totalling
197.127 m², four secondary room records and four candidate air handlers.
Maximum absolute area difference was below 0.000001 m². Two plumbing
fixtures and two walls without positive volume remain unverified. All 21
focused storey, MCP startup and coordination tests passed, including a
0.2738 m² triangular niche. The SDK route audit passed.

### Engineering case retrieval

The [admission replay](../benchmarks/model-cases/check_admission.py) used
five freshly authored and reopened Revit controls. The issuer now fixes the
initial 30.1625 mm gap, so the benchmark creates its low-clearance control
in a separate model from the original plan. The independent validator
agreed with CLI and MCP on eight checks, including the wrong handoff and
the capped-tail comparison. The five admission trials agreed across both
interfaces. Only the baseline created a case in each private library.
The [admission record](evidence/model-case-qualification.json) includes
the new observation hashes and the separate final sheet-model review.

The [native comparison](evidence/model-case-design.json) records two fresh
Sales Office issues from the same pinned Autodesk model, link, family map
and task. The CLI control disabled references. The stdio MCP issue found
the project library automatically, excluded Sales Office, and borrowed
only relative outlet positions from Clinic HVAC 2D11. Revit 27.3.0.28
confirmed the four duties of 45, 55, 50 and 60 L/s after saving and reopening.
The two VAVs each moved up 47 mm to leave 77.1625 mm for the exercise's
76.2 mm vertical condition. Both cases passed 38 checks to the specified
primary inlets. A separate capture of the final sheet model confirmed the
selected positions, 11.069699 m of duct and 79.472501 Pa. Admission replay
on that model qualified only 010 and 011. The other fourteen rooms remain
outside the branch design review.

The [replay script](../benchmarks/model-cases/check_design.py) cross-checked
the MOOSAS metre boundaries against linked Revit rooms in millimetres
and reproduced both choices from the saved library and control branches.
A second search using only Clinic HVAC and the held-out control returned
the same room and all four plan positions. The script also checked the
eight editable dimensions, 20 physical links, 22 notes, title fields and
228 schedule cells against saved observations and AutoCAD exports. Plot
review used the PDF output of all three reopened DWGs for each issue,
including a close view of the two bays. The door arc crossed the first
010 symbol in the control. Reversing the transverse offsets in 010 kept
the symbol clear. Room 011 used the fitted pair directly. The earlier
overrunning detail failed replay. The remade one passed. The 6.486%
shorter run is specific to this geometry and the comparison is internal
to BSA. There was no desktop interaction. The 83 focused tests passed.

The office issue now reuses the [maintained textalloc overlap kernel](../src/bsa/_cad/textalloc/upstream.json)
under MIT in `storey_callouts.py`. It checks model-space rectangles before
placing native room and leader notes, then recomputes text extents from the
AutoCAD export with the installed ezdxf engine. The first two plots had 16
of 44 text frames intersecting projected HVAC bounds. After moving the notes,
the controls had no such intersections. Enlarged plot review also exposed
a door arc over a terminal and an east-wall label overrun. The planner now
tests reflection against door zones. The native view and detail author put
the mark on the inside when needed. The DWG check rejected the earlier
overrun and verified eight mark and flow labels on the regenerated detail.
Door zones are a graphics screen only. The [qualification record](evidence/model-case-qualification.json)
links the case counts and negative controls. A local stale-copy test also
confirmed that a change to the access source invalidates the stored review.

The floor planner and `case-find --scope layout` share the same cross-project
filter, ranking and source checks. The Ifc2Graph storey and mesh adaptation,
IfcOpenShell 0.8.5 world-coordinate vertex reader and Shapely projection are
reused. BSA checks explicit space and port relations, horizontal supply
bodies, elevation, overlap and containment. Thirteen of fourteen candidate
pairs in the Clinic HVAC example passed this geometry-only screen. Native
pairs need the replayed air review. No reference contributes target flows.

The source bearing and outlet location come from a matching target VAV
symbol. BSA fits the pair to the available trunk, keeping the native
400 mm flex approach and checking the spacing and room-corner distances.
In the first default-library MCP issue both direct mappings from Clinic 2D11
failed. Both fitted pairs passed. Independent RVT recapture and the drawing
grader measured 11.069699 m of duct against 11.837513 m in the control.
The two critical losses were 79.4725 and 79.4740 Pa. The changed terminal
locations preclude a fixed-station pressure comparison. These are layout
observations, with no inferred energy saving. All 79 targeted tests passed.
The first whole-floor plot revealed a callout over the moved diffuser.

The admission gate reuses the existing NetworkX port path implementation,
the source-linked air brief reader, face-host and service-space checks and
native critical-section reconciliation. A connected component alone cannot
establish a discharge route or project duty. On the independently recaptured
Sales Office issue the CLI and MCP admitted exactly rooms 010 and 011 with
a critical drop of 79.474 Pa. The disconnected, redistributed and inadequate
clearance captures failed. A missing clearance reference stayed pending.
None of the four controls published a reference. The library excluded the
same project on a second search. The 39 focused tests passed including
rejection of a room carrying an unverified review flag.

For attribution review, the installed Shapely STRtree and the existing native
room validator share the same polygons and strict interior test. The installed
IfcOpenShell 0.8.5 containment helper returns the first direct container. The
exception inspector enumerates every original relation to expose storey-only
assignments. Both remain pinned geometry engines. BSA owns the audit in
`src/bsa/knowledge/case_quality.py`. Ten CLI audits and paged inspections
accounted for 189 distinct exceptions within their models. There were 85
height misses, 68 outside the XY footprints, 33 inside overlapping prisms and
three IFC sidewall terminals on a storey only. Five height differences were
0.0438 mm. No tolerance was inferred to promote them. Tests cover holes,
boundaries, missing insertion points, overlapping spaces and small height gaps.

The [two-building replay](../benchmarks/model-cases/README.md) needs only
the default HVAC installation and two opt-in community IFC files. BSA reads
the IFC spatial hierarchy, uses the adapted algorithms below and stores
source-linked room and network records. No graph server, model API or extra
checkout is required. Community case data carry their own credits, licence
and original file digests. The source-code licences cover the respective
algorithms only. The library does not import standards or certify examples.

An [isolated Windows installation](evidence/model-case-install.json) of
`dc1bc48` ran `Setup.cmd --skip-floor` and all five installed MCP tools.
Esplan 119 returned three Clinic air references and no qualified native
supply reference. The two prism volume checks gave 63.840885 and
50.950835 m². An IfcMonetaryUnit present in Esplan is skipped when selecting
the declared length unit. Failed public imports can be retried at the same
output name. The updated targeted suite passed 55 tests.

The [extended trial](evidence/model-case-library.json) verified ten entries
from seven projects. Seven out of seven queries matched the specified count
and first result with identical CLI and MCP responses. The Golden Nugget
diffuser matched the separately recorded initial position within 0.001 mm,
125 mm connector and 41.6667 L/s within 0.0001 L/s. The raw reciprocal
neighbour was 3100553. Across all observations, 189 of 1,145 terminals
remained unassigned. The 1,209 room records include different disciplines
of the same building. No retrieval score establishes engineering acceptance.

The [Ifc2Graph adaptation](../src/bsa/knowledge/ifc2graph/upstream.json) retains
storey traversal and world-space mesh grouping. BSA uses GlobalIds instead of
room-name keys and skips the dense voxel grid and pickle cache. IfcOpenShell
0.8.5 remains the model engine. Projected triangle union and Z extents describe
geometry. Direct IFC containment and explicit port relations describe associations.
In the public Medical-Dental Clinic HVAC IFC, 437 of 440 air terminals had direct
space containment. The file's unqualified IfcReal flow values remain unknown in
L/s. The Duplex MEP export had 105 flow terminals and zero typed air terminals.
Their identities and the CC BY 4.0 collection are pinned in
[case_samples.py](../src/bsa/knowledge/case_samples.py).

The Revit reader uses the project's room area boundary setting. For the Japanese
sample, applying CoreCenter increased the number matching native areas from 7 to
113 of 113. It records reciprocal curve taps separately from coincident ends.
The five case tools ran over local stdio. Snowdon architectural room 302 returned
four cross-project air references while 301 returned none at the default area
ratio. The CLI and worker, case controls, knowledge, coordination, native floor,
startup and installer regressions passed 54 tests.

The existing document knowledge index provides FTS5 text search. The case library
uses [Dorian Brown's BM25Plus](../src/bsa/knowledge/bm25/upstream.json) on filtered
room names and [NetworkX connected components](../src/bsa/knowledge/components/upstream.json)
on reciprocal native HVAC contacts. BSA maintains both adapted source modules.
The fixed pyRevit job reuses native_storey_reader for room boundaries, sections
and physical connector peers. Revit 27.3.0.28 read Snowdon Towers (57 room
records, 2,627 HVAC members, 17 sheets) and Golden Nugget (86, 487, 19) and
both processes exited with code zero. These counts precede geometric filtering.
Autodesk models stay on the licensed host. The source and licence pins are
checked by tests/test_case_algorithms.py.

The default floor issuer now consumes the saved-model checks in `air_design_review`. A clearance deficit in an owned branch yields a measured vertical translation of its equipment, trunk and takeoffs. The floor issuer reopens the corrected RVT and checks the design before exporting. In the Sales Office host trial the two measured gaps increased from 30.1625 to 77.1625 mm against the project's 76.2 mm requirement. The final native critical path was 79.474 Pa.

The existing MOOSAS source module, its retained upstream licence and the pinned GEOS/Shapely runtime cover the Golden Nugget room surfaces. Straight native wall segments split at inserts are coalesced within 0.001 mm for face adjacency. The unsimplified source polygon still grades the reconstructed room. BSA owns the single-drop correction, native drawing refresh and regression cases. The Revit and AutoCAD APIs remain host adapters. The installed Golden Nugget model and architectural link are Autodesk example data, recorded by SHA-256 in the [floor order](../benchmarks/issued-revision/golden-nugget.json). The source release ships the work order and code. [Autodesk project description](https://blogs.autodesk.com/bimblog/bibliothek/golden-nugget/)

The HG ground floor has 83 main-model and primary-option HVAC members and 53 members in a secondary alternative. The native trial preserved all 79 scoped physical edges when diffuser 70 moved 300 mm and changed from 41.67 to 50 L/s. The existing rigid approach lengthened from 257.37 to 557.37 mm. Revit and AutoCAD reopened two sheets, including 47 scheduled members. [Revision tests](../tests/test_air_floor_change.py) · [Clean installation, native readbacks and stock Codex comparison](evidence/windows-beta6-acceptance.json)

The German A0 family places its sheet origin at the lower right. The AutoCAD grader measures the four full-size frame edges in paper space and plots the resulting window at 1:1. It then checks the printed sheet number, plan notes and schedule values inside the PDF. The issue preserves the title graphic's black ink on white paper when Revit exports a transparent PNG with AutoCAD transparency disabled. The same procedure was exercised on the translated E1 office frame. [Plot regressions](../tests/test_storey_plot_window.py)

The supply-air design review uses the NetworkX 3.7 breadth-first path helper from
`algorithms/shortest_paths/unweighted.py` at commit `49ca2290b80c1389eb4d8d8e49dcba73f8fec016`.
The original BSD-3-Clause licence, upstream and shipped file hashes and modification
record accompany the BSA-owned [port path module](../src/bsa/_bim/port_paths/upstream.json).
The existing storey comparison identifies changed peer owners. This review needs a
path of reciprocal port IDs through a specified side of a supply boundary. Its own
adapter supplies those permitted edges and the declared internal equipment passage.
[Regression cases](../tests/test_air_design_paths.py) cover a cyclic graph,
boundary isolation, a one-sided peer, coincident disconnected ends, an unknown passage,
an external peer and a return-air port.

### Reopened supply-air design review

| Material inspected | Maintenance decision and applicability |
| --- | --- |
| [NetworkX 3.7 source](https://github.com/networkx/networkx/blob/49ca2290b80c1389eb4d8d8e49dcba73f8fec016/networkx/algorithms/shortest_paths/unweighted.py) | The small breadth-first helper is the newly incorporated upstream source. Its BSD licence and original file hashes ship with the installed module. A native physical path is established by BSA's port semantics and equipment binding. |
| [Shapely 2.2.0](https://github.com/shapely/shapely/tree/2.2.0) | Reuse Setup's pinned Shapely and GEOS geometry engine for polygons with holes and union of ceiling faces. BSA owns the room, linked hosting and vertical service-volume checks in `air_design_placement.py`. Existing engine notices are recorded in THIRD_PARTY.md. |
| [pyRevit runner](../locks/pyrevit-runner-windows.json) and [Revit MEPSection API](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/a618b793-4084-a631-191a-043aac84d039.htm) | Reuse the pinned GPLv3 external runner with the user's licensed Revit. The new BSA native reader captures actual curve lengths, fitting part types, physical peers, ceiling tops, system calculation settings and critical section pressures. The BSA reviewer independently adds each numbered section and checks its scope and terminal against the native port sequence. |
| [Autodesk public mechanical lesson](../benchmarks/floor-network/brief.json) | The two source RVTs are public tutorial data. The harness verifies the original hashes and keeps RVTs, generated control copies and native reports in the local project. The source-code licences apply to their respective code modules. |
| [Titus FB-IOM-1.0](https://www.titus-hvac.com/file/11695/fb-iom%2012-11-23.pdf) | A manufacturer document supplies the vertical service dimension adopted as a benchmark design target. BSA records its page, edition, file hash, conversion and specific scope in its own [requirement record](../benchmarks/floor-network/air-review-basis.json). The manufacturer PDF and its diagrams stay with the publisher. The generic training family has no verified Titus product identity. |
| Existing BSA floor, delivery and DWG checks | Reuse the native floor reader, the delivery review's hashed JSON field access, named duty checking and the native AutoCAD sheet grader. BSA owns the evaluation rules. The [native results](evidence/air-design-review.json) and [replay procedure](../benchmarks/floor-network/README.md) cover both formal transports and the independent drawing grade. |

The December full-storey review inspected one or more named implementation files at fixed
revisions for all 67 former external runtimes and candidates. The review records the
implementation and licence file hashes, the drawing task, the decision, and the local
source manifest for each adopted algorithm. One repository had no redistribution licence
in its reviewed tree. The signed Revit host and numerical engines retain their original
maintenance boundaries. [Per-repository evidence](../src/bsa/_platform/drawing-source-review.json)

BSA now maintains the Shapely room-label search, the projected area calculation from ezdxf,
the Horizun rectangular section label parser, and the SI duct section and velocity functions
from Jeremy Simonneau's HVAC pressure package. BSA uses the first two in the native floor key
plan and the latter two in editable duty schedules. The L2 trial read 193 rigid and flexible
ducts and 51 air terminals from Autodesk's coordinated Snowdon Towers sample. It queried native
body parameters on tapped ducts and the neck dimensions of single-port terminals. The
AutoCAD reader compared 1,464 reopened schedule cells on four A3 sheets with those model
rows. An independent same-task Codex run with BSA produced five native sheets on its first
submission. Stock Codex produced four native sheets after one AutoCAD import correction.
Both covered all 244 members within the work order's numerical tolerances.

Two native observations of this existing floor yielded 855 HVAC ports. Of 397 reciprocal
pairs on the floor, 39 had separated origins at the 0.1 mm comparison tolerance.
Another 61 references led outside the floor selection. The two observations agreed on
these conditions. A dedicated Revit API job subsequently saved, closed and reopened a copy
with editable native sheets and itemized schedules. The recovered storey has seven architectural
rooms, seven mechanical spaces and three measured room voids. On the public Sales Office floor,
BSA recognized all 16 rooms, retained the original 44 elements and issued two new VAVs and four
ceiling terminals. The two new discharges carried 100 and 110 L/s. The native issue and the
paper-space AutoCAD reopening are available through the installed MCP tools.
Setup retains the signed pyRevit engine's upstream directory structure. Its 68 hashed files include
the shared assemblies the loader resolves two directories above the engine. The native job requests
exit after closing its own saved documents. The issuer waits for that process to finish before starting
the next Revit stage. [Runtime lock](../locks/pyrevit-runner-windows.json)

The extra pyRevit source origin supplies the signed job-local runner. BSA maintains the native
reader, family placement, connectors, sheet authoring and drawing reconciliation. [Native results and per-sheet hashes](evidence/snowdon-l2-mcp-schedules.json) · [Floor work order](../benchmarks/whole-floor/brief.json)

Setup uses a pinned Inno Setup archive reader in redirected Windows profiles to provision the verified vendor bridge. Standard profiles use the vendor installer. [Native bridge setup](workflow/INSTALL.md)

BSA maintains the MOOSAS surface-to-room algorithm, space objects and XML/GEO readback
in its Python package. The provider and native floor planner use this module by default.
The upstream checkout is optional for independent comparison. NumPy, SciPy, Shapely and
NetworkX remain pinned numerical dependencies installed by Setup. [Source and upstream hashes](../src/bsa/_bim/moosas/upstream.json)

The [drawing upstream audit](research/DRAWING_UPSTREAM_AUDIT.md) maps the named
repositories to operations, source records and specific gaps. Run
`bsa coordination upstreams` for the same catalogue from an installed BSA checkout.
The [paired native floor trial](../benchmarks/floor-network) records the measured
Revit/DWG result with stock Codex and BSA on identical public source models.

## Composing the researched drawing and engineering tools

The [engineering task catalogue and replay guide](workflow/COORDINATION_TOOLS.md)
maps wall voids, fitting manufacture geometry, room recognition, sheet production,
quantity annotation, property edits, coordination issues and native Revit authoring
to the installed CLI and MCP entries. It includes links to source pins, measured
saved-file outputs and two independently graded comparisons with native Codex.

## BIM tool selection for service opening coordination

Earlier investigations covered general drawing engines, specialist Revit tools,
open-BIM authoring and downstream review. Their executed scope determines the
following reuse decisions.

| Engineering operation | Selected upstream and role | Scope of existing evidence |
| --- | --- | --- |
| Editable IFC wall/service coordination | IfcOpenShell feature, geometry, placement, unit and EXPRESS APIs. Manifold3D checks reopened material and gap | The [service opening issue](bim/IFC_SERVICE_OPENINGS.md) composes these tools on metre and millimetre IFC4 models. Bonsai's documented opening workflow uses the same IFC feature concept. The executed author here is the Python API. [Bonsai opening authoring](https://docs-unstable.bonsaibim.org/guides/authoring/basic_modeling/opening.html) |
| Setting-out elevations and DWG | textalloc, ezdxf and guarded AutoCAD Core Console | Measured native DWG and plot for the new wall elevation. ACadSharp remains available for a separate independent DWG inventory. LibreDWG's recorded JSON inconsistency limits its role. |
| Information requirements and issues | IfcTester for issued IDS, bcf-client for BCF, isolated official IfcMCP for supported queries | Each has a separate saved-model workflow. The IfcMCP 0.9 geometry DLL was blocked in its recorded host trial. |
| More complex fitting bodies | Existing CadQuery and native IFC geometry workers. Dodo/OSE Piping and FreeCAD MCP remain candidates | OSE shoulder/socket geometry differs from a through-wall void. FreeCAD Part failed host admission in the recorded test. |
| Native RVT and building-services analysis | Signed Horizun for the verified two-pipe elbow. Hydro Designer for bounded cold-water calculations. HVAC-AI-Autoconnec for placement interchange. MOOSAS for space and analysis exchange | Use the host-specific adapters when their output is required. Their recorded capabilities cover different objects and engineering checks. |
| Other drawing and collaboration candidates | U-C4N for verified AutoCAD source/schedule operations, QCAD Professional for a possible licensed plot comparison, Speckle for prospective exchange | Existing independent DWG reopening and plot checks continue to apply. Speckle deployment and concurrent drawing editing are unverified. |

The new workflow reuses the existing geometry, drawing and native plotting
engines. Project-specific work binds the authorised pair, clearance basis,
coordinate frame, model revision and plotted mark. See the [pinned tool register](../THIRD_PARTY.md).

For separate implementation readback, That Open's web-ifc 0.0.81 WASM kernel
parsed and sectioned both the synthetic issue and a buildingSMART wall/window
with an additional declared test service. Its distinct tessellation and void
subtraction expose cross-engine contour differences. Sections and exact pins
are in the [readback record](evidence/web-ifc-openings.json).

IfcTester 0.8.5 executed the issued-pair IDS against the saved models, with
14 requirements on the synthetic pair and seven on the public-model issue.
The missing-opening control exercises the minimum occurrence of its exact GUID.

## NIST FDS command-line temperature probe

The Windows FDS 6.11.1 / Smokeview 6.11.2 upstream package is pinned by SHA-256
in the probe. It uses Python's ZIP reader to extract the selected FDS binary,
the bundled OpenMP library and the Intel MPI directory, then invokes the
bundled Intel MPI launcher locally with one process. It does not execute the
installer. Avoiding the alternate solver and development utilities reduced
the extracted runtime from 260,703,504 to 134,639,216 bytes per new run.
The native uniform and interpolation reruns reproduced their prior
temperature table hashes. Existing runs remain readable by the verifier.
The extraction list now pins ten solver, launcher and runtime-library files
individually and totals 132,120,432 bytes. The verifier checks those files
even when the saved report contains only the original solver and launcher
hash fields. Workflows reviewing saved probes include the runtime components
in their input inventory. The current native uniform run reproduced the
same temperature table, and stdio verification rejected a modified
`libfabric.dll` with the report and output files intact.
New reports expose all ten identities in `runtime_sha256`. Offline verification
can reconstruct that listing for older saved probe reports. The workflow
verifier checks that the expected evidence is present in its inventory.
Actual run and review controls rejected workflow manifests with the
`libfabric.dll` binding removed, even though the DLL bytes were still present.
NIST is the source of FDS and the case. Engine files and case bytes stay in
ignored local runs. [Release](https://github.com/firemodels/fds/releases/tag/FDS-6.11.1)
[NIST software notice](https://github.com/firemodels/fds/blob/FDS-6.11.1/LICENSE.md)

Download the published Windows package and the unchanged
[temperature case](https://github.com/firemodels/fds/blob/FDS-6.11.1/Verification/Miscellaneous/devc_interpolation_temperature.fds).
Run `bsa fds-temperature-probe --release <package.exe> --source <case.fds> --out <new-run>`.
The installed Python module and the original script delegate to the same
runner. MCP `bsa_run_fds_temperature_probe` accepts project-relative
`source` and `out`. Supply `--fds-release <package.exe>` at host startup.
Both interfaces ran the actual bundled engine and reproduced the same
line-table SHA-256 and numerical deviations. The stdio test also exercises
missing host configuration and rejects tool-supplied runtime overrides.

Recheck an existing run with `bsa fds-temperature-verify <run>` or
`bsa_verify_fds_temperature_probe` with a project-relative `out`. The
read-only check uses the saved case, pinned engine and launch identities,
console, native log and CSV files to reconstruct the report. It also
rechecks runs produced before the time-step summary was added. Two actual
saved runs passed, and a copy with the reported center-line error edited
to zero was rejected through stdio. Integrity checks do not authenticate
the origin of a complete set of self-consistent artifacts.
Both inputs must match the probe pins. It retains native outputs and their
hashes. Console and native completion markers, the release identity, and the
final simulation time are checked before the line table is read.
The verifier now reconciles all reported step/time pairs between the native
console and steps CSV. The baseline has 392 reporting samples and ends at
solver step 37,368. The CSV is a sampled record. Tests reject omitted
samples, a changed terminal step, reversed time and nonfinite step size.

The direct OpenMP launch with only the OpenMP DLL exited with Windows
0xC0000135. The bundled MPI run exited zero and reached 200 s. Independent
comparison to the linear 20–25 °C reference observed maximum absolute errors
of 0.9999545 °C on each outer line and 25 °C on the center line, whose column
contained zeros. Preserve this result for diagnosis. It does not establish
numeric acceptance or the behavior of other FDS cases. No generalized CFD,
experimental validation, or code compliance is claimed by the probe.
[Upstream reference table](https://github.com/firemodels/fds/blob/FDS-6.11.1/Verification/Miscellaneous/devc_interpolation.csv)

Two native controls used the pinned package and local one-rank launcher.
The bundled OpenMP binary with one thread and the unchanged input produced
the same line-table SHA-256 as the baseline. In a separate diagnostic copy,
only the center device's X coordinate changed from 0.50 to 0.49 m. Its
zero column changed to a profile with a 0.9999545 °C maximum absolute
deviation. Both outer profiles retained their prior maximum deviations.
This is evidence of sensitivity to sampling position in the tested build.
The cause in the solver and numerical acceptance remain unresolved.

The repository-authored `examples/fds/uniform_temperature.fds` provides a
second pinned input to the same CLI and MCP tools. Its closed uniform
22.5 °C field gives a point-temperature check with an independent constant
reference. Native output contains six samples at each of two devices.
Both match to the exported precision. The checker uses the saved sample
times, including 0.45 and 0.65 s in this release's output, and retains errors
for each device. This limited check establishes point-output behavior for one
case. The upstream interpolation deviations remain separate.

A workflow can consume saved probe evidence using kind
`fds_temperature_review` with a plan-relative `report` path ending in
`report.json`. The task pins the input deck, binaries, report and relevant
native outputs, then writes `probe-review.json`. Use the default pending
review for project CFD evidence. An explicit
`"check":"uniform_point_temperature"` lets the task pass a narrowly stated
benchmark requirement when the pinned uniform case reports zero discrepancy
at exported precision. An interpolation run cannot satisfy this check.
Actual saved outputs exercised both outcomes through MCP. The project-level
design status remained unaccepted and the separate manual review remained
pending. A changed upstream CSV invalidated the workflow's integrity check.

To run a pinned case directly in an interpreted plan, use task kind
`fds_temperature_probe` with a plan-relative `source` path. It accepts the
same optional uniform check as the saved review. Supply the Windows package
with `bsa workflow ... --fds-release <package.exe>` or the same flag on MCP
server startup. Without that host configuration the task remains pending
and produces no probe directory. The run pins the package in
`runtime_inputs`. Actual CLI and MCP workflow runs on the uniform case
passed the scoped check and retained a pending engineering review.
The ready-to-run [benchmark plan](../examples/fds/plan.json) includes the
brief and input deck in the same directory. Copy all three files to a new
selected workspace, then run `bsa workflow plan.json --out probe-run
--fds-release <package.exe>`. An exit status of 2 is expected while the
manual engineering review is pending. Inspect the task-level result and run
`bsa workflow-verify probe-run`. The same plan executed through MCP from
a fresh external workspace with only those inputs and the pinned release.
Workflow verification also reconstructs the FDS report and task status.
A modified native case receipt remained invalid after refreshing its
recorded artifact hash. Recovery diagnosis distinguishes missing
`--fds-release` from a case whose bytes do not match a supported input.

## Saved IFC port inventory

The CLI `bsa ifc-port-inventory <file.ifc> --out <fresh-report.json>` and MCP
`bsa_ifc_port_inventory` share pinned IfcOpenShell 0.8.5 and its upstream port
ownership helper. They preserve IFC2X3 and IFC4 relationship endpoints and
directions, class counts and candidate owners. Only explicitly opposing
SOURCE/SINK declarations are reported as directed. There is no geometry,
internal fitting path or hydraulic proof.

Use `bsa ifc-port-bcf <file.ifc> --tolerance-m <m> --out <new.bcf>` or
`bsa_export_ifc_port_bcf` to hand measured gaps to a coordination reviewer.
To recheck a received standalone export against its exact source IFC and
original tolerance, use `bsa ifc-port-bcf-verify <file.ifc> <file.bcf> --tolerance-m <m>`
or the read-only MCP tool `bsa_verify_ifc_port_bcf`. To check a revision,
use `--baseline <previous.ifc>` on both CLI commands (MCP field `baseline`).
Supply the same optional `--max-port-shift-m` and `--alignment` settings
on export and verification. Baseline packages record the baseline hash,
shift limit and any alignment hash in the BCF project name.
The CLI export and MCP replay were tested on a saved IFC translated by
100 m and a second revision retaining local port displacement after
alignment. With a 5 mm shift limit, the pure translation produced zero
topics and the residual revision produced two movement topics. Replaying
either package with a whitespace edit to the alignment file was rejected,
confirming that replay checks the file bytes as well as the computed issues.
Revision exports include added and removed port GUIDs and changes to current
ports' owner or flow direction when the exports share port identities.
An offline trial changed one flow direction and replay confirmed one
attribute topic. A second trial swapped two peers while retaining the
relationship count and replay recovered four changed-pair topics.
When two revisions share no port GUIDs, the BCF includes a baseline identity
review topic without a viewpoint. A CLI round trip after regenerating all
port GUIDs retained the pending baseline review, even though both current
relationships were measurable and within the trial gap tolerance.
With an explicit shift limit, a shared port whose origin is missing from
either revision gets a movement-coverage topic. A CLI round trip with one
missing baseline placement retained that topic and a current-model viewpoint.
New exports record the port gap tolerance in the BCF project name, including
packages with zero issues. Verification returns the checked `tolerance_m` and
`archive_tolerance_bound`. A legacy project name can still be replayed, but
its receipt reports `archive_tolerance_bound: false`.
The receipt includes measured and unavailable relationship counts and the
scoped `ifc_review_status` with its reason. An archive with zero topics can
still have a pending IFC review when there are no measurable relationships.
Declared relationships with an unmeasurable gap receive individual topics.
A saved IFC trial with one missing port placement reproduced a pending
topic on export and replay, with a viewpoint at the surviving endpoint.
Connected ports without supported owner evidence get an individual topic
with the port GUID and its current origin when available. A saved IFC
trial removed an owner attachment while retaining the port placement and
connection, and CLI replay recovered the pending ownership finding.
Multiple relationships declaring the same unordered port pair fail the
IFC review and appear together in a BCF topic. A saved IFC trial added a
reversed relationship and replay detected the duplicate even though all
three recorded relationship distances were within tolerance.
A relationship whose endpoints have the same port GUID fails the IFC
review. CLI export and replay reproduced a dedicated self-connection
topic with a current-model viewpoint in a saved IFC trial.
The optional `bcf` extra reuses pinned IfcOpenShell BCF-XML tooling. It
writes open topics with source and port IDs, the measured gap and tolerance,
and a viewpoint selecting the exported owner products when available.
It reopens the archive and reconciles topic text and selections before
publication. CLI and MCP trials on the saved 20 mm gap produced one topic
and selected two products. The clean IFC produced an empty topic set.
Connected ports with conflicting owner claims also generate topics. The topic
records both attachment relationship IDs and owner claims. The saved IFC4
conflict produced one topic despite coincident origins. With the port placement
removed, the topic and its evidence still reopened without a viewpoint.
Unavailable relationships are counted separately. External viewer import and
model repair remain untested.

Set `export_bcf: true` on an `ifc_port_gap_review` task to retain
`port-issues.bcf` alongside `port-review.json`. The workflow verification
reconstructs the expected topics and selections from the saved IFC. CLI and
MCP workflow runs recorded the 20 mm gap as a failed check with a readable
BCF handoff. Replacing it with an unrelated empty archive and refreshing
its hashes still failed verification. With a baseline and shared port GUIDs,
the archive also includes changed peer pairs and movements exceeding an
explicit shift limit. A viewpoint uses current IFC positions. The movement
topic retains the baseline, raw current and aligned position when available.
Actual CLI and MCP workflow trials reopened one missing-pair topic and two
shift topics. Other baseline discrepancies remain in the JSON report.
Repeated CLI and MCP exports from the same IFC bytes preserve the BCF project
GUID and the GUID of each issue with the same title. Verification reconstructs
both identifiers from the IFC hash and issue titles. This stability is scoped
to one IFC snapshot. The test reopened both archives with pinned `bcf-client`
and compared the project and topic GUIDs.

Workflow verification also reconstructs the perspective camera from the
current IFC issue location and the pinned BCF library. It compares the
saved camera origin, direction, up vector, field of view and aspect ratio.
A one-metre edit to the camera origin was rejected through MCP after
refreshing the archive and receipt hashes.

Independent XML validation uses PowerShell 7 and .NET's XML Schema validator.
Download `extensions.xsd`, `markup.xsd`, `project.xsd`, `shared-types.xsd`,
`version.xsd` and `visinfo.xsd` from buildingSMART's pinned BCF 3.0 schema
directory. Keep them together and run
`./scripts/verify_bcf_schema.ps1 -Archive <generated.bcf> -SchemaDirectory <schemas>`.
The script validates the schema hashes and every XML member of the generated
package. Five actual exports passed, covering empty, unplaced conflict,
measured gap, missing pair and shifted ports. A control with the required
topic title deleted failed. The validator also resolves topic folders and
viewpoint references, checks their GUIDs, and rejects unreferenced viewpoint
files. All five archives passed this independent check. Controls with a
missing viewpoint, substituted viewpoint GUID and unreferenced viewpoint
all failed. This checks the XML structure and internal BCF references
for these archives.
Client-specific import and rendering remain untested.
[buildingSMART BCF XML 3.0 schemas](https://github.com/buildingSMART/BCF-XML/tree/5834466b2477ac700d7a61990b4e67ec1005cc68/Schemas)

Each port now retains the exact attachment relationship's GUID, class and
owner claim. When the coordinate review is requested, conflicting claims on
linked ports fail the combined review. Missing supported owner evidence keeps
it pending. On a saved IFC4 control, an injected legacy attachment claimed
a different owner than the existing nesting relationship. The CLI and MCP
workflow found the conflict although the exported port origins coincided.

Add `--baseline <previous.ifc>` in the CLI or `baseline` in MCP to compare
saved exports by port GUID. The report lists added and removed ports,
ownership or flow-label changes, and changes in endpoint-pair multiplicity.
Changing a relationship's own GUID or order does not create a lost
connection. With no shared port GUIDs, the report explicitly records the
identity coverage gap. A controlled copy of the public Revit export had one
port relation removed, another relation GUID replaced and one port reassigned.
The CLI and MCP reports matched and identified exactly the removed pair and
the changed owner. Physical continuity and remapping remain unresolved.

For two exports known to use a common model coordinate frame, supply
`--position-tolerance-m` in the CLI or `position_tolerance_m` in MCP.
IfcOpenShell resolves local placement chains and explicit length units.
The report flags shifts above the supplied tolerance and lists shared ports
with unavailable coordinates. An IFC4 saved fixture with both peers moved
20 mm retained the original pair and both movements were found by CLI and
MCP. The public Revit IFC2X3 export had no local placements on its 970 ports,
so none could be position-compared. This does not reconcile georeferencing
or prove material contact.

The same tolerance also checks origin separation for existing connections in
one saved IFC, without requiring a baseline. The report lists separated
relationships with endpoint IDs, the two origins and measured distance.
Relationships missing either position are listed as unavailable. A saved
IFC4 control with one peer translated 20 mm retained its relationship and
both CLI and MCP found the gap. All 485 relationships in the public Revit
IFC2X3 export were unavailable for this check.

Workflow kind `ifc_port_gap_review` takes plan-relative `source` and positive
`tolerance_m`. It records a scoped pass when all exported relationships are
measurable and within tolerance, a fail when any measured separation exceeds
it, or pending when coverage is incomplete or the relationship set is empty.
Use `requires_pass` for work that needs this particular check. Verification
reconstructs the report from the source IFC. Actual CLI and MCP trials
exercised the three states and rejected a changed report with a refreshed
artifact hash. This gate covers the exported origins and relations.
An optional plan-relative `baseline` also requires matching exported port
identities, owners, direction labels and endpoint pairs. Use this when both
exports are expected to preserve the same topology. No shared port identity
keeps the comparison pending. In a saved IFC trial, the surviving pair
passed its gap check after another pair was removed, but the combined review
failed and the MCP workflow verifier confirmed the recorded failure.
When both exports use the same model frame, the optional `max_port_shift_m`
sets a separate baseline movement limit. The CLI flag is
`--max-port-shift-m`, and MCP and workflow use the field name directly.
A control translated both peers 20 mm in the same model frame, resolving
each local frame separately. The connection gap check passed, while
the 5 mm movement check failed and the workflow replay verified that failure.
Missing aligned positions remain pending when the shift limit is requested.
When the origins differ by a known translation, the optional `alignment`
JSON records a source locator, `baseline_sha256`, `current_sha256`, and
`current_to_baseline_m` as three metre offsets added to current coordinates.
Pass it as `--alignment` in the CLI or `alignment` in MCP or the workflow.
No offset is inferred from the model. A controlled 100 m origin change
reconciled successfully, while a separate 20 mm movement still failed.
The workflow pins the alignment document. For a known horizontal rotation,
optionally declare `current_to_baseline_yaw_deg`. The checker applies the
right-handed rotation around model Z first and adds the translation second.
Translation-only files remain compatible. A native saved-IFC control with
a 90-degree frame change and translation reconciled through CLI and MCP.
An additional 20 mm movement still exceeded the 5 mm limit. Tilt, scaling,
reflection and georeferencing reconciliation remain outside this scope.

The Revit 2013 IFC2X3 community Duplex Plumbing export at commit
`31eb1dd0a0406fb9ebf0ebd823b48e1ec95afc08`, SHA-256
`abfaf5c0979b6b4b05182aec7ada8945374bdb414db76c763724d549b41b212b`,
had 498 products, 970 ports and 485 relations. Of these, 190 had explicit
opposing source and sink labels. Actual CLI and stdio reports matched.
[Community source](https://github.com/buildingsmart-community/Community-Sample-Test-Files/blob/31eb1dd0a0406fb9ebf0ebd823b48e1ec95afc08/IFC%202.3.0.1%20%28IFC%202x3%29/Duplex%20Apartment/Duplex_Plumbing_20121113.ifc)

The SketchUp IFC4 Infra-Plumbing sample at commit
`80d976a9b193a26a8e928c3e79bff67af1de68a8`, SHA-256
`f44c401de3bbc1b08d7717807b5add12a1c319f98b42a6c633a69fbcf61d83d1`,
had 26 distribution products and no exported ports. These are upstream
sample imports. They do not establish live Revit export or RVT authoring.
The source IFCs remain in ignored local runs and are not redistributed.
[Certification sample](https://github.com/buildingSMART/Certification-datasets/blob/80d976a9b193a26a8e928c3e79bff67af1de68a8/IFC%204.0.2.1%20%28IFC%204%20ADD2%20TC1%29/Simple-Scene/Infra-Plumbing.ifc)

## Autodesk Automation command-line candidates

The [APS Revit Automation CLI](https://github.com/autodesk-platform-services/aps-revit-automation-cli/tree/dcfdf26e4c2540e2d4f45dd6d2117b979795e0f6)
is MIT licensed (Autodesk Platform Services). In the inspected commit,
`YamlConfigService` requires `cloudWorksharedModel` and a folder URL.
`DesignAutomationService` fixes the Activity transfer filenames to
`revitmodel.json`, `toolinputs.json` and `result.json`. Our standalone fixture
Activity starts with `input.rvt` and a staged request and can return both a
saved RVT and a receipt. Direct use would change the model and evidence
contract. Retain this upstream as an option for a separate cloud-model workflow.

The [APS DA CLI](https://github.com/autodesk-platform-services/aps-da-cli/tree/438f18ee667f77c28f998b13cb71d3c797349fa3)
is MIT licensed (Autodesk). Its JSON configuration accommodates custom
Activity parameters and WorkItem arguments. The pinned `index.js` reads
credentials from that configuration and logs the submitted body, which can
contain signed transfer URLs. Its polling loop has no deadline and downloads
the APS report separately from the model output. These are integration gaps
for automated handling of private artifacts. Do not use it as an unattended
runner for those artifacts. The local staging and read-only evidence checks
remain applicable to separately authorized APS test runs.

Both source trees were checked out at the revisions linked above. With
Node 26.13.0 and npm 11.20.0, `npm ci --ignore-scripts` and
`node index.js --help` succeeded for the DA CLI. The install audit reported
10 dependency advisories (two critical) for that lockfile at the time of
the trial. No APS credentials were available in the host environment and
no WorkItem was submitted. Native Revit persistence remains unverified.

## Offline RVT metadata candidate

[rvt-rs v0.25.0](https://github.com/DrunkOnJava/rvt-rs/tree/e3a94048a851bf35deffeb5c6b99d54534910b55)
is Apache-2.0 licensed. The Windows x64 `rvt-0.25.0-cp38-abi3-win_amd64.whl`
matched the published [PyPI digest](https://pypi.org/project/rvt/0.25.0/#files)
`3de8f94129219b7456427fcaa2dad694da6e5f009ce55683aaa66fdd86e69126`.
It was installed to an ignored local trial directory with its bundled licence.
`RevitFile.version`, `metadata()` and `basic_file_info_json_strict()` executed
against two byte-identical copies of a Revit 2027 test sample. The reader
reported release 2027 and worksharing `Not enabled`. A synthetic text file
with an `.rvt` extension raised `OSError`. Pre/post hashes of all checked files
matched. No personal metadata was emitted or copied into evidence documents.

Use this candidate for scoped metadata preflight. Treat missing or unfamiliar
worksharing values as unresolved. A metadata read leaves native open, link
resolution, writable state, physical connectors and authored persistence
unverified. The converter, geometry reader and upstream MCP were not exercised.
Install the optional `revit-metadata` extra and use `bsa revit-file-metadata
<file.rvt>` or MCP `bsa_read_revit_file_metadata` with a project-relative `source`.
The tools return the model hash, saved release and optional worksharing and
single-user-cloud flags. The reader uses upstream redaction and emits only
these selected metadata fields.

The CLI and MCP also returned identical metadata for the two public projects in
the [pinned magnetar corpus](https://github.com/magnetar-io/revit-test-datasets/tree/fd755e18cec40ed016d06b082f420d796571fef1).
The downloaded bytes matched their Git LFS SHA-256 identities. Core Interior
reported Revit 2024 and Einhoven reported Revit 2023. Both reported worksharing
disabled. Three upstream tier-one metadata fixtures returned unknown sharing
flags. A real workshared project has yet to be exercised. Models remain local.

## Offline Revit inventory access

The main CLI and MCP tool reuse the existing saved-inventory diagnostic and
pinned MCP SDK. An external selected-workspace test uses synthetic evidence
through the actual CLI and stdio worker. It detects a 20 mm connector
displacement, compares the reports byte-for-byte, and rejects output reuse,
path escape and stale model bytes. No new dependency is required.

Pipe request preparation shares the existing generator across the main CLI
and MCP worker. A repository-local project test produces byte-identical
requests through both paths and verifies that the MCP basis cannot reference a
source outside the selected project. Preparation does not run Revit.
An offline .NET 10 probe also deserialized the CLI output using the compiled
adapter's actual PipeRequest type and checked the saved hash, endpoint and
diameter. That probe uses synthetic RVT bytes and does not open a model.

An optional expected-connection schedule uses the same extracted connector
references and confirmed pairs. Executed controls reject coincident wrong-peer
swaps and missing links, retain unavailable endpoints as pending, and detect
changes to the source schedule during workflow verification. The CLI and stdio
test agree on a displaced pair that is observed but cannot be confirmed.

Offline diagnosis and creation-request preparation reuse the shared streaming
SHA-256 reader for RVT identity checks. On the local 40,624,128-byte Autodesk
plumbing sample, both readers produced the same hash. Python tracemalloc peak
for a single hash fell from 40,633,039 to 272,004 bytes. This measures file
hashing only. A mutation control confirms diagnosis still rejects a model
changed before report publication.

The shared CLI digest now uses the same streaming reader for workflow input
and artifact manifests and verification. The public digest remains SHA-256 of
all file bytes. A local hash-only check on the same RVT again matched the
whole-file digest, with a Python allocation peak of 271,626 bytes. In a
small cached timing comparison, the RVT took about 14 ms per streaming hash
versus 20 ms previously, while the small project metadata file took about
0.11 ms versus 0.03 ms. These timings do not measure end-to-end workflows.

Autodesk documents that desktop Revit has no standalone Core Console. APS
Automation for Revit is the supported headless service and requires a separate
verified cloud setup. Native add-in loading and saved RVT execution remain
pending on this host.
[Autodesk Support](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/Cannot-find-the-RevitCoreConsole-exe-program-in-Revit.html)

## Scoped native IFC triangle conversion (2026-11-18, remote recovery verified)

The public scripts/profile_native_ifc.py reuses the existing synthetic saved IFC
and shared Win32 counter snippet from profile_worker_transport.py. No new
measurement dependency/service. Three samples/path retain exact source hashes
and equivalent checked output; original six import/transport probes also pass
the shared-counter smoke. See workflow/NATIVE_IFC_RESOURCES.md for reproducible commands
and bounded Windows results. Measurement scripts do not expand design support.

Reuse the already pinned IfcOpenShell0.8.5 CGAL kernel only for one direct closed
Body tessellation consisting entirely of triangles, without openings; keep the
original OpenCascade path for swept/boolean/mapped/other geometry and conversion
RuntimeError fallback. No dependency, tessellation precision, bounds/volume
tolerance or source/topology check changes. A batch iterator retained the same
conversion cost; global hybrid-kernel conversion failed existing curved-profile
volume checks and was rejected. The guarded native three-piece fixture retained
checks and measured23.179→5.670seconds in the exploratory probe. The previously
timed-out first mixed-recovery test passed locally in173.59seconds under the
unchanged600second budget before the final regression additions. These timings
are Windows studies, not proof of Linux/full-suite acceptance. Final targeted
and head-specific CI results must be recorded separately. Final local checks:
35of36targeted cases pass, one native case skipped in that group then executed
separately with actual AutoCAD and passed;245architecture/module cases pass.
All three receipts independently verified. First mixed case183.301s in this
group. Retained synthetic native sheet21entities/19GUIDlinks,60mm reference
measured59.9863mm; actual PDF inspected separately, producer pending unchanged.
Matching full remote CI remains open. No new vendoring or
license terms. Existing IfcOpenShell attribution remains in THIRD_PARTY.md.

## Knowledge task ownership from existing validated inputs (2026-11-18)

Reuse knowledge.workflow.inputs for document, Git, saved-index and nested project
input closures. Capture path membership against the existing workflow hash map;
reuse the original checkpoint's workflow snapshot instead of creating a second
set of manifests/archives or a new dependency engine. Saved verification rebuilds
ownership; impact consumes the bound original set after sources change. Existing
SQLite runtime, shared/global gates and numerical reuse whitelist remain. Actual
four-role source study preserves independent lighting math/report bytes and all
review requirements. See workflow/KNOWLEDGE.md for evidence and remaining
conservative consumers; no new engine/dependency, vendored source or license.

## Repeated-source verification optimization (2026-11-18)

Keep the pinned external DIALux reader and original module verifier. Reuse the
fixed worker operation boundary, standard-library ContextVar/JSON and existing
method/source pins for a small bounded parsed-source memo. No new cache service,
solver or third-party engine is needed for this gap. First verifier extraction
remains independent of production, all facts/artifacts/math compared everytime;
no lighting result-cache eligibility. Actual off/on samples retain byte-identical
calculation/report and allreview gates. See workflow/AUDIT_REPLAY.md for measured scope,
limits, opt-out and evidence; upstream license/attribution stays unchanged.

## Executed thin lighting-source adapter (2026-11-18)

Reuse the surveyed clean pinned external DIALux toolkit summary reader; no code
vendoring, no new photometric engine or upstream guard changes. The new adapter
uses its fixed CLI through a host-owned toolkit root, existing pypdf7.0 page-copy
support, original-page/hash mapping and source replay. Reuse common identities,
quantity/input catalogue, workflow/MCP, checkpoint and knowledge adapters.
Actual186fixture source audit and10W allowance propagation now execute through
9SDKcalls,188commonentities,4ownedinputs and a40,960byte project index. Original
source workspaces stay read-only. Sparse-coordinate extraction remains rejected,
not silently replaced. See lighting/LIGHTING_SOURCE_AUDIT.md for executed scope and limits.
NOASSERTION upstream licensing remains; external user-provisioned runtime only.

## Typed parameter ownership reuse and lighting source survey (2026-11-18)

Reuse engineering_data.inputs mapping, stable IDs, quantity dimensions and
existing source validators for typed differences. Extract the read-only mapper
without a new parameter/units engine. Archive primary JSON/request bytes tied to
original module evidence; paginate explicit changes rather than enlarging every
MCP response. Common input-bundle schema/behaviour stays compatible.

The existing sibling DIALux Agent Toolkit is clean at
ade128b7ae446c6ea253776a5ead866280d6bf4a. Root license is NOASSERTION (no root
LICENSE found); treat it as an external user-provisioned CLI, no source vendored.
Actual report-read succeeds on a copied two-page native Summary with original
physical-page/hash mapping retained. Source workspace stays read-only. Existing
single-product and arrangement coordinate readers reject this sparse native
field case; keep both failed diagnostics, do not weaken upstream guards or call
unexecuted geometry correspondence verified. Source bindings, native PDF and
power/area basis are available for a scoped adapter; source listing alone is not
completed lighting integration. Private source data remains outside snapshots.

## MCP selective replay composition (2026-11-18)

Reuse the original workflow runner/provider selection, existing module result
paths/verifiers, artifact API and delivery review. Add2thin MCP worker operations
and optional execution checkpoint, keeping every previous tool (42total now).
Use bundle2 provenance outside canonical module folders rather than duplicate
cache data or a new execution engine. Extend delivery input reconstruction to
include checkpoint/method pins; retain disabled providers, explicit runtimes,
all original requirements and pending review. Actual foreign-output and Windows
link/junction checks guard the canonical target. ExistingMCP1.30.0/stdlib pins and
licenses remain; no new package installed or source vendored. Actual80source
control succeeds; observed small-case verification overhead exceeds saved work,
so report no acceleration. See workflow/CHANGE_IMPACT.md and selective-replay.json.

## Change impact and numerical reuse adapter (2026-11-18)

Actual gap: source/method changes must invalidate consumers while allowing a
verified independent numerical result to be reused. Reuse module result inputs,
provider verify_evidence, workflow artifacts/task gates/context, doctor exact
profile checks and common-data/report export. Existing HVAC refresh, drawing
revision and bounded recovery controllers remain; do not replace their native
or domain acceptance. Use a thin read-only checkpoint/impact layer plus stdlib
byte-preserving copy and original verifiers, not a new solver/build framework.
Actual air/electrical cases run; native/inherited/other-provider cache adoption
remains unsupported and original execution is preserved. No new dependency or
vendored engine. Record only existing upstream pin scope, not authentication of
all transitive installed code. See workflow/CHANGE_IMPACT.md and its executed evidence.

## Knowledge workflow and citation-quality correction (2026-11-18)

Reuse the existing40MCPtools, workflow task/gate validation, artifact audit and
delivery review. Add thin knowledge_index/knowledge_query task adapters around
the existing local index, not another service or engine. Reuse nested common-data
and provider verification for project-fact dependencies. Actual SDK corpus
execution exposed metadata-wide ADPI false matches: index passage text only,
retain metadata/conditions as attached information and explicit filters. A new
control prevents metadata terms from masquerading as page citations. Existing
indexes/failed probe logs are preserved; rebuild fresh rather than rehash. The
old-review-file guard also held during the actual probe; recovery reads the saved
workflow and writes a fresh review without repeating numerical/index execution.
See workflow/KNOWLEDGE.md and evidence/knowledge-workflow.json for actual controls/results.

## Local knowledge adapter executed (2026-11-18)

Actual gap: searchable cited passages must preserve publication version,
physical page, applicability/review gaps and separation from project facts.
Reuse documents.extract (pypdf7.0.0), immutable reference_library, source-pinned
rule caches, verified bundle2 inputs and existing host workspace/context controls.
Use stdlib SQLite FTS5 through a bounded thin adapter, not a new vector framework.
Official FTS5 and SQLite public-domain notices reviewed; no engine source/binary
vendored and no new package/service installed. Runtime fingerprint pins actual
SQLite/Python/binary per index. Shared file hashing now streams bytes while
preserving the old module_bridge reference API. Existing provider engines remain.
See workflow/KNOWLEDGE.md for actual corpus/query/control results and retained boundaries.
Cross-platform CI configuration is not yet a completed verification claim.

## Knowledge retrieval runtime preflight (2026-11-18)

Prefer the existing immutable reference library, document extraction/review and
source-pinned rule packs, with Python's existing SQLite engine for a first local
text index. The [official FTS5 documentation](https://www.sqlite.org/fts5.html)
was consulted. This host's sqlite3 reports3.53.1; an actual in-memory FTS5 table
creation, parameterized insert and literal MATCH query succeeds. No dependency
or external service installed. See evidence/knowledge-runtime-probe.json.
This proves runtime availability only, not an implemented knowledge base,
source/citation completeness, Chinese query quality or engineering applicability.
Keep reference knowledge, executable rules and project facts distinct; preserve
version/page/condition/review metadata and host workspace boundaries. Broader
source/license review and actual integration/control cases remain next work.

## Source parameter ownership (2026-11-18)

Actual gap: common computed quantities must not be treated as editable inputs.
Reuse existing module-request/source hashing, provider-specific project schemas,
air_load unit/classification records, electrical field semantics, common entity
IDs, explicit unit conversion, pinned JSON Schema and report/workflow/MCP routes.
Existing HVAC refresh and CAD/layout revision helpers remain authoritative for
their own bounded modifications; a second generic JSON edit engine is not added.
No new dependency/solver/upstream source. Original THIRD_PARTY notices retained.
Source parameter IDs and RFC6901-style pointers are thin binding glue; unknown
numeric coverage remains visible.74local regression/36minimal controls and an
actual six-call historical HVAC data replay execute; see workflow/ENGINEERING_INPUTS.md.
Knowledge applicability/authenticated citations and impact/reuse remain separate.

## Project identity and common-data workflow integration (2026-11-18)

Reuse stdlib UUID4 for persisted project identity, the existing module request,
source-plan/dependency machinery, classified allocation/electrical providers,
independent producer replay, common-data exporter and all40existing MCP tools.
No new native engine, orchestration framework, dependency or vendored upstream.
The workflow remains a thin fixed-kind adapter; documents still cannot choose
runtime commands. Identity is not derived from mutable engineering values or
folder names. Exact declared request/result and context/method pins are checked;
the known legacy allocation placeholder cannot masquerade as a common project.
Actual SDK five-call historical HVAC replay,64local regression controls and
27minimal-profile cases pass. Attribution/licenses remain in existing notices.
See workflow/ENGINEERING_DATA.md. Source-input editing and later phases remain unfinished.

## Common engineering data foundation (2026-11-18)

Actual gap: existing versioned domain payloads have no single shared identity,
semantic-unit view and report consumer. Reuse their trusted module runner and
independent provider verification, existing jsonschema4.26.0 pin, source reader,
workspace guards and stdlib hashing/HTML escaping. The reference library remains
the future knowledge-source boundary; do not replace it with an unverified RAG
framework. No new solver, dependency or upstream code is vendored. The small
explicit unit table is scoped conversion glue, not a general unit parser.
Existing THIRD_PARTY notices remain unchanged. Actual air/electrical controls,
fresh minimal environment and historical real HVAC input replay execute;
see workflow/ENGINEERING_DATA.md and its aggregate evidence. General data authoring,
workflow/MCP integration, knowledge and impact analysis remain unfinished.

## Lightweight planar HVAC profile

Reuse existing Shapely 2.2.0 / NumPy 2.5.4 pins in a spatial-only extra instead
of installing Matplotlib or IFC for planar allocation. No geometry engine
reimplementation or new upstream version; retain existing notices/licenses.
Fresh old/new profiles share identical common distribution versions. Actual
seven-stage native project replay passes in the smaller profile with equal
calculation rows/report text and identical viewed-page pixels. Measured installed
dependency reduction is 25,558,050 bytes; no runtime-memory claim follows.
See air/HVAC_LIGHT_PROFILE.md and its evidence. Full GIS/section extras remain intact.

## MCP candidate contract gate

Reuse the existing pinned MCP Python SDK 1.30.0 public list_tools/call_tool
interfaces, current fixed worker registry and stdlib AST inspection. No new
protocol engine, native implementation or dependency. Actual catalogue has
40 tools, all39 fixed operations have source routes, and40 unknown-field calls
reject before dispatch locally. This is a contract gate, not native acceptance.
See workflow/CANDIDATE_SUPPORT.md; existing SDK attribution/license remain unchanged.

## Candidate packaging and water import compatibility

Reuse existing Git archive to preserve source-relative adapters and resource
trees without shipping environments/history. No new archive engine or package
dependency. Two same-commit builds have identical hashes; extracted default
profile executes the electrical example. See workflow/SOURCE_CANDIDATE.md for limits.
WNTR1.5.0's actual clean Linux trace imports undeclared six; water now pins
six1.17.0 (MIT, Benjamin Peterson, https://github.com/benjaminp/six).
Corrected remote water job133969615769 passes its native smoke, tests and
workflows. Existing WNTR/EPANET engines and physical checks remain unchanged.

## Lazy recovery and explicit model QA profiles

Retained existing finite ranking, pump/fan solvers and native geometry validators.
The actual remote failure identified optional-domain import coupling; conditional
imports now reuse each engine only at its domain boundary. Existing source/method
pins, ranking and validation remain intact. Pure numerical MCP excludes IFC/
Manifold; coupled model QA still uses the existing declared clash extra. No new
engine/dependency or weakened checks. See
[executed dependency/import evidence](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/CI_RECOVERY_DEPENDENCIES.md).

## Self-contained rendering and core CI

Reused pinned pypdf7.0.0 public page/content APIs, actual Poppler rendering and
existing workflow inventory/SDK validators. The synthetic rectangular PDF is a
controlled producer fixture recorded before inventory, not an engineering or
native-CAD result. No new dependency/solver was added. New CI reuses existing
actions/checkout v4 and setup-python v5, pinned to resolved official source SHAs.
Existing notices remain applicable. See [actual local profile evidence](workflow/CI_PROFILES.md).

## Bounded-memory worker transport

Reused MCP1.30.0 and the existing fixed engineering worker/response contract.
The actual measured gap was native diagnostic buffering, not a numerical engine.
Python standard-library TemporaryFile/codecs now bound log reads and preserve
UTF-8 boundaries; a thin transport module separates IPC from MCP declarations.
No upstream solver, dependency or supported function was replaced or removed.
See [executed before/after measurements](https://github.com/LYUml/building-services-agent/blob/cd2990dd50c56033b2e9447820005a34cf222fe8/docs/RELEASE_CANDIDATE.md).

## Saved host path diagnosis

Reused the existing lightweight host_runtime.PATH_ARGUMENTS registry and Python
standard-library TOML/hash/path checks. No new config engine, subprocess, native
loader or dependency was added. The actual gap was a saved removed Poppler path
that package-only doctor could not see. Explicit read-only profile diagnosis now
finds it; no generic MCP validity or execution is inferred from file presence.
See [actual before/after evidence](evidence/profile-path-doctor.json).

## Shared optical/native usability

Reused existing pinned Radiance6.0.2 build c1700d56cc, shared electrical/IFC
binding, native AutoCAD writer, artifact-page renderer and separate delivery
review. The actual gap was an obsolete Poppler host path and missing Radiance
startup flag; existing selective configuration refresh repaired it. No solver,
source model or dependency was changed. Existing Radiance/IFC/MCP notices and
pins remain retained. See [executed scope](lighting/SHARED_LIGHTING_USABILITY.md).

## Public recovery usability

Reuse the existing pinned fluids1.3.1(MIT), laminar pump solver, catalogue
controller and MCP1.30.0(MIT) SDK runner. The public case derives from the
existing original analytic test fixture and adds no engine/dependency. A shared
catalogue input diagnostic now states the exact supported ranking objective;
ranking and candidate eligibility are unchanged. Actual CLI/MCP execution and
independent numerical comparisons are in
[public recovery evidence](evidence/public-pump-recovery.json).

## Supporting evidence handoff integration

Reused existing source interpretation binding, workflow supporting-evidence
inventory and delivery validation. The gap was stale task IDs across adapters;
original thin mapping now retains split/overlapping relationships and source
provenance. No graph/review/engineering engine or dependency was added. Existing
upstream pins/notices remain unchanged. Actual installed execution and failure
controls are in [handoff evidence](evidence/handoff-support-links.json).

## Installed review entry reuse

The actual gap was CLI discoverability of existing workflow verification,
dependency diagnosis and source-bound delivery review. Thin command dispatch
now reuses those unchanged implementations; existing electrical/fluids/IFC
adapters execute the public cross-domain trial. No upstream package, solver,
review engine or dependency was added. Existing pins and THIRD_PARTY notices
remain applicable. See [commands and actual evidence](workflow/PROJECT_CLI.md).

## Native energy reuse and MCP transport

Existing pinned OpenStudio3.11.0, EnergyPlus25.2.0 and IfcOpenShell0.8.5
adapters were reused under their retained notices in THIRD_PARTY.md
without a replacement solver or new dependency. The gap was mixed native
stdout/JSON transport, repaired with Python standard-library private result
files. Existing upstream notices/licenses remain retained. Actual annual,
saved-IFC, PTAC and MCP execution evidence, exact engine pin and remaining
synthetic scope are in [native usability](energy/NATIVE_ENERGY_USABILITY.md).

## Agent startup and drawing usability

All seven existing drawing schemas now compose into the same workflow task,
reusing existing configuration readers/compositors and native verification.
The new input collector binds DWG/IFC/supplementary sources and the already pinned
rectpack0.2.2(Apache-2.0)/textalloc1.2.4(MIT) runtime files. Host Graphviz remains
explicit and hash-bound; no graph, packing, label or IFC engine was rewritten.
One actual seven-native-sheet workflow and49related checks are recorded in
[seven-schema evidence](evidence/seven-schema-drawing-workflow.json).

The same existing document/native/plot adapters now compose through project
task `drawing_document`. Fixed-field validation, method/runtime pins and native
reconstruction are workflow glue. No new drawing or geometry engine was added.
Actual clean CLI, clean MCP and current desktop MCP execution are recorded in
[general drawing workflow evidence](evidence/general-drawing-workflow.json).

Reuses the existing ezdxf1.4.5(MIT), pypdf7.0.0(BSD-3-Clause), MCP1.30.0(MIT)
and guarded native drawing adapters. The drawing extra pins the previously
executed NumPy2.5.4(BSD-3-Clause), FontTools4.68.0(MIT), pyparsing3.3.3(MIT)
and typing_extensions4.16.0(PSF-2.0). No new solver, geometry engine or dependency
is introduced. The fixed worker whitelist is unchanged; imports are deferred
to the requested operation. Clean CLI/MCP native execution is recorded in
[usability evidence](evidence/agent-usability.json).

## Retained-coursework appendix milestone

No new solver or CAD engine added. The actual alternative reuses the pinned
K-Select toolkit0.1.1/Apache-2.0 commit3eecd3710e976927c4b7c639900e833d12150453,
ezdxf1.4.5(MIT), Shapely2.2.0(BSD-3-Clause), fluids1.3.1(MIT), existing guarded
native revision/VAV/duct adapters and ReportLab4.4.9(BSD-3-Clause). PyMuPDF1.26.7
(AGPL-3.0 runtime) independently reads/render-checks reports; no runtime bundled.
OnlineDuctulator V1.0.8 is checked as a website, not imported/copied code.
48native exports,2352independent scalars,375native schedule fields and1280ratio
recomputations execute. Main engineering is preserved under user instruction.
See [executed evidence](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/evidence/coursework-supplementary-load-delivery.json).

# Reuse survey â€” 2026-11-09

The current coursework refinement reuses existing air_layout_study geometry,
Shapely2.2.0, explicit fixed service cells, all49unchanged K-Select conditions
(Apache-2.0 toolkit commit3eecd3710e976927c4b7c639900e833d12150453),
ezdxf1.4.5(MIT), guarded native export/plot/preservation and VAV schedule adapters,
and ReportLab4.4.9 vector figures. No new solver or ADPI engine is added. Actual
native and numeric evidence: [refined delivery](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/evidence/refined-coursework-delivery.json).

A thin pinned node-order adapter now passes tests and all265741actual main-cell correspondence checks. No solver or pressure acceptance. See [node ordering](simulation/CFD_NODE_ORDER.md).

An executed 30/60-layer axial bend comparison passes numerical checks, with pressure change about0.061% but unresolved conditional velocity discrepancy. No full grid independence. See [axial follow-up](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/DEVELOPED_BEND_CHECK.md#axial-grid-follow-up).

The developed-inlet bend now passes complete numerical-window checks; conditional experimental discrepancy remains. See [bend check](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/DEVELOPED_BEND_CHECK.md).

A native developed reference inlet now passes terminal residual, flow, axial and export-flux checks. Actual bend validation and project pressure remain pending. See [developed inlet](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/DEVELOPED_REFERENCE_INLET.md).

Two actual plenum layered meshes now pass independent boundary/port checks. A thin adapter removes only proven internal wall markers while preserving volume connectivity and coordinates. Pressure remains unaccepted. See [mesh boundary verification](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/CFD_MESH_BOUNDARY.md).

Two current plenum geometry families now have source-native air volumes with independent volume, five-port and material-overlap checks. Pressure remains pending. See [plenum air domains](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/PLENUM_AIR_DOMAIN.md).

Saved CFD native-line probes now execute on a frozen upstream bend field with complete mesh/node binding and host/output controls. Experimental agreement and project pressure remain unaccepted. See [native probes](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/CFD_NATIVE_PROBE.md).

Actual CFD geometry reuses IfcOpenShell 0.8.5, isolated Gmsh 4.15.2 and official SU2 8.6.0 Windows OpenMP. Fifteen real air solids fuse and mesh; RANS is not converged or accepted. Pins and licenses: [CFD air domain](simulation/CFD_AIR_DOMAIN.md).

Actual164body constant-core candidate reuses pinned compound/transition native,
source prescribed-flow, cap, bounded-table and AutoCAD adapters.22queries execute;
no new dependency/engine. Primary5-35 equal opposed areas required revising the
unequal-cross trial. Component support does not resolve69.416mmclose-coupling.
See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/CONSTANT_JUNCTION_CORE.md).

The existing native inventory/tree, source-prescribed flow, bounded fitting-table,
pressure ledger and isolated native CAD engines now compose on the actual
reduced-branch network copy. No new solver is introduced. One plateau-only
maximum-flow elbow binding is extended to the same publisher lower-Re row for
minimum flow, with independent arithmetic; no extrapolation. The project-scoped
trial is not a registered common MCP producer. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/REDUCED_BRANCH_NETWORK.md).

Reduced-branch sharp tees reuse the original rectangular tee template, pinned
IfcOpenShell0.8.5 ShapeBuilder/Boolean APIs, Manifold3D3.5.4 and existing
SciPy bounded source lookup. No engine/table database is copied. The prior
hvac-pressure rounded-branch source is not substituted for sharp geometry.
Thirteen real local candidates, one supported source query and actual native
local DWG/PDF execute; full-network merge remains pending. See air/REDUCED_BRANCH_TEE.md.

Existing pinned OpenStudio3.11.0/EnergyPlus25.2.0 now execute through the unchanged
energy adapter;14formerly failed/error cases pass targeted re-execution. No new
solver or package is introduced. K-Select/GRD now execute, but their dedicated MCP
is deferred to the user separate folder. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/ENERGY_RUNTIME_RECOVERY.md).

Manufacturer ADPI comparison reuses pinned MIT pdf2plot linear calibration,
existing native LINE splitting in the isolated PyMuPDF1.26.7 runtime, source
polygon/service allocation and fluids terminal interpolation. No comfort solver
is invented. Actual365points/54performance rows and48sampled neck/layout pairs
replay; no whole-layout pair passes the declared diagnostic. K-Select13.3.54
was then sourced from the official site, hash/signature verified and statically
inspected; no install/run or integration is claimed. See air/MANUFACTURER_ADPI.md.

Actual VAV placement revision reuses Shapely 2.2.0 rectangle centroids and existing
source-native topology checks, fluids 1.3.1 finite candidate sizing and the pinned
MIT U-C4N AutoCAD backend. The gap is source-preserving relocation and preventing
longer trunk sections from worsening the existing straight-friction diagnostic,
not another optimizer, pressure solver or CAD transport. Ten groups move, three
inherited sections resize, all twenty path estimates are nonincreasing and native
DWG/A1 visual checks execute. No dependency is added; see air/VAV_RECENTER.md. Original
IFC/pressure/report scenarios are retained separately; full engineering is open.

VAV connection tables reuse the already pinned MIT ezdxf 1.4.5 writer, existing
source/native terminal inspector and isolated AutoCAD save/reopen/plot adapters.
The actual gap is a readable group-level maximum/minimum flow and planar-length
handoff, not a drawing transport or numerical engine. No additional upstream
package is needed. Actual 20-group/80-terminal native execution, independent
coordinate/flow/cell checks and inspected A4 output are in air/VAV_SCHEDULE.md.
Installed length, hardware and complete engineering acceptance remain pending.

Round-duct graphical comparison reuses the pinned MIT raster calibrator and the
existing fluids1.3.1 equivalent-round engine. It replays original manual points,
then compares declared diameter/flow endpoints without another friction solver.
Automatic black-curve separation remains unsupported; overlap is not acceptance.
Actual two-point execution and fourteen related tests are documented in
docs/air/ROUND_DUCT_CHART_CHECK.md.

Raster chart gap survey: dilawar/PlotDigitizer at8e0613a712b9a086fcf0cb2ffaeceea666c0a26c
(GPL3) documents single-trajectory limitations; dense same-colour friction curves
are not a verified automatic extraction target. WebPlotDigitizer at
3a3ecb11606945d0701c8a488777e6861be70056 (AGPL3 frontend) supplies an interactive
alternative, not an executed CLI integration. Huang Jianing's MIT scientific-plot-
digitizer at165b2b3e954e7185359e37f274d9c2dc5b1304f6 has a small independent
axis-calibration function. Its unmodified script/license are retained and pinned;
only pixel_to_data is reused through a source-bound manual-point adapter. Actual
log-axis tick conversion executes, not automatic curve extraction or full upstream
skill installation. See workflow/RASTER_CHART_POINTS.md for evidence and limitations.

Remaining-review scheduling reuses delivery.assess effective review states and
workflow_status dependency/input diagnosis. No new solver, parser or dependency
is introduced. The gap was that reviewed manual obligations remained in the
execution recovery list with no separate remaining-review queue. Source records
and original execution gates stay intact; see docs/workflow/DELIVERY_REVIEW.md.

Tool-change HVAC replay reuses hvac_project source/method inventory and config
creation, the common source-requirements provider, workspace validation and the
existing full package runner. The actual gap was stale-tool versus changed-data
diagnosis and fresh requirement binding, not another engine. Private-project
native/report replay was executed; see air/HVAC_REFRESH.md for aggregate evidence.

HK shared-model release reuses existing electrical_paths same-phase calculation,
electrical_regulations and the pinned 2025 EMSD rule pack; no new solver/package.
The actual input has L1/L2 circuits, so explicit dedicated-return group glue is
needed rather than relabelling phases or assuming unavailable neutral/impedance
data for a phasor solver. Official index and fresh PDF bytes were checked; native
positive and blocked controls executed. See power/COUPLED_HK_ELECTRICAL.md.

Native shared-model delivery reuses existing ifc_native/native_cad/cad_intake/
cad_overlay/cad_sheet and installed AutoCAD Core Console. The gap was dependency
composition and native method/runtime pin coverage, not another DWG engine.
Actual saved/reopened DWG, fixed-scale PDF and full-page visual inspection were
executed; upstream/host licensing is unchanged. See workflow/COUPLED_NATIVE_HANDOFF.md.

Shared pump/electrical handoff reuses existing source intake, engineering_handoff,
water model sizing, pump solving, GUID/port binding, native clash and saved-IFC
drawing adapters. Explicit measure/unit writing is thin IfcOpenShell API glue,
not a new engine or dependency. Installed IFC4 schema declarations were inspected
and saved units/schema/scale controls executed. See workflow/COUPLED_HANDOFF_UNITS.md.

Engineering handoff reuses project_start/workflow_draft, workflow validation,
the requirements inventory module, executor and diagnosis. The existing engines
already execute the scoped electrical/air/water/IFC tasks; the actual gap is
host-interpretation-to-task glue, not another solver or external package.
No new dependency or third-party code is added. See workflow/ENGINEERING_HANDOFF.md.

Catalogue recovery reuses circular_fan_selection and its shared preference
screen/fluids solver, requirements source inventory, workflow execution and
dependency diagnosis. Thin plan/provenance glue is needed; no new engine or
dependency. See workflow/CATALOGUE_ITERATION.md for executed evidence and limitations.

Recovery scheduling reuses workflow_status diagnosis, delivery.context integrity
and declared dependencies. No new engine/dependency is needed. Saved positive
and no-feasible workflows and 29 tests exercise conditional recovery waves.
See workflow/RECOVERY_SCHEDULE.md and evidence/recovery-schedule.json.

Saved stub geometry and flow now feed the existing fluids straight-friction
engine with density inherited from the original room balance. Two actual
provider results match;short-duct development,entry/joint losses and whole-system
acceptance remain pending. See air/SPATIAL_STUB_FRICTION.md.

Retained coordination failures now enter the existing source-backed action queue
with native element/port evidence and affected requirements. Two actual diagnoses
retain6interface requests each;disabled source creates none. No repair or waiver
is applied. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/COORDINATION_RECOVERY.md).

Short-stub authoring and exact-model consumers now run automatically. Two actual
14element studies retain6interface clearance failures under the unchanged
synthetic policy;required review blocks,12requirements remain. See
[historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_STUBS.md). No new engine or automatic contact waiver.

Verified inlets now feed explicit hollow short-duct studies through the existing
circular-wall engine. Two actual6stub cases preserve native geometry/flows and
directed coincident links;upstream ends,physical openings and full-network
acceptance remain pending. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_STUBS.md).

Logical inlet authoring now executes in workflows,and coordination/preview
resolve the exact augmented IFC. Native/MOOSAS/disabled trials preserve11
requirements;valid old-model substitution rejects. Physical joints/network and
full acceptance remain pending. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_MODEL.md).

Terminal envelopes now accept source-classified logical inlet ports and declared
air-system groups through existing IFC APIs. Native/MOOSAS cases preserve
identical port identities/geometry and original entities;physical joints and
complete design stay pending. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_INLETS.md).

Saved terminal IFC now has source-bound multi-view visual diagnostics using the
existing renderer:blue foreground,transparent original context and explicit
port roles. Two provider images match;side-view label overlap and full BIM/design
acceptance remain pending. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_PREVIEW.md).

IFC terminal envelopes and full-model coordination now execute as inherited
automatic tasks. Native/MOOSAS/disabled workflows preserve10requirements;real
collision controls retain failure and final manual review stays pending. See
[historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_COORDINATION.md). Reuses existing authoring/clash tools.

Terminal-envelope coordination now inherits the exact authored IFC and reuses
existing full-model triangle/Boolean checks. Two actual8element studies pass
the declared synthetic policy;deliberate overlap fails and original findings
remain unwaived. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_COORDINATION.md).

Verified spatial terminal positions/flows now author source-classified IFC
envelopes while preserving original concave rooms and every source entity. Two
actual provider chains pass native geometry/schema replay;visual BIM,ports and
full engineering remain pending. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_IFC.md).

Native AutoCAD now executes as an inherited automatic spatial-drawing task.
Four actual scenarios verify production/runtime/source gating;9requirements
remain and full manual review stays pending. A backend-order label defect was
found visually and corrected. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_NATIVE.md).

Spatial schematics now separate terminal IDs from a keyed airflow schedule and
include legend/scope notes. Actual AutoCAD1:75PDF inspection resolves the prior
small-text/overlap findings for one synthetic sheet;full engineering stays pending.
See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_DRAWING.md). Reuses existing ezdxf TEXT,not a new engine.

Actual AutoCAD save/reopen and fixed-scale PDF checks now run on spatial airflow
schematics through existing adapters.24entities reconcile;visual review flags
small text,so sheet/engineering acceptance remains pending. See
[historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_NATIVE.md).

Source-bound DXF drawing now runs inside the automatic spatial/HVAC workflow.
Native/MOOSAS/disabled scenarios verify exact producer binding and execution
gates;all8requirements remain and final manual review stays pending. See
[historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_DRAWING.md). No new engine or dependency.

Verified spatial allocations now produce editable metre-unit DXF room/terminal
airflow schematics through pinned ezdxf. Saved geometry/flow replay and two actual
preview checks execute;native DWG,physical layout and full design remain pending.
See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_DRAWING.md).

Studied terminal candidates now materialize as complete new workflow plans with
all original requirements and dependencies preserved. Native/MOOSAS replays pass
the scoped numeric chain while manual engineering review remains pending. See
air/SPATIAL_TERMINAL_CANDIDATE_PLAN.md.

Explicit terminal candidates now rerun existing allocation/performance engines
against the same verified room balance. Native/MOOSAS synthetic trials remove
two catalogue-range gaps without changing total airflow or accepting the design.
See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_REVISION.md).

Inherited terminal flows now query pinned product T0.25/Ps/Pt tables through the
existing fluids-backed calculator. Native/MOOSAS trials agree and retain two
out-of-range cases as pending;ADPI/product/installation/full acceptance remain
unverified. Twenty-five related tests pass. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_PERFORMANCE.md).

Spatial balance-to-terminal gap: reuse existing air_allocation.prepare,
air_load and the Shapely nearest-centre partitioner. Add whole-boundary handling
for one terminal,source-classified positions/turndown,and exact inherited room
balance/geometry binding. No new solver. Two actual provider chains,disabled
controls,independent Decimal checks and22related tests pass. See
[historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SPATIAL_TERMINAL_ALLOCATION.md);ADPI/installation/full design remain pending.

Geometry-to-HVAC balance gap: reuse existing verified neutral-space providers,
air_load.calculate and workflow/delivery source checks. Bind geometry-derived
area only;preserve the other five classified quantities. No new solver or
simulation engine. Three actual workflow scenarios and19distinct related tests
pass,with independent Decimal arithmetic and source/method rejection controls.
See air/SPATIAL_AIR_BALANCE.md;detailed room load and full acceptance remain pending.

Polygon provider replacement gap: reuse the already verified native
ifc_space_surfaces.prepare and pinned IfcOpenShell/Manifold/Shapely stack through
a thin registered provider. Preserve the same IFC/settings source contract and
consumer fields;declare no added native-adapter grid rather than claim MOOSAS
snapping. Actual same-request replacement yields equivalent geometry and identical
bound lighting inputs;25distinct related tests pass. No new solver/dependency;
shared extraction is not independent validation. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/POLYGON_PROVIDER_REPLACEMENT.md).

Recognition project-workspace gap: reuse existing workspace.allowed host policy
in common workflow request discovery and the already verified MOOSAS worker/
providers. Keep upstream/dependency installations repository-local and pin the
workspace policy;no solver/runtime replacement. Twenty-three related tests and
an actual temporary external-project trial pass scoped checks. See
workflow/PROJECT_WORKSPACE.md;universal external-adapter support remains unfinished.

Direct native recognition dispatch gap: compose the existing ifc_space_surfaces
and moosas.surface-room-recognition through a thin registered provider and reuse
module_exchange orchestration. Source tolerances,frame,GUIDs,raw IFC pins and
nested evidence are preserved. Three actual IFC-to-LPD workflows and25related
tests pass;no new kernel,solver or framework. See bim/IFC_SPACE_SURFACES.md.

Native IFC recognition intake gap: inspect existing thermal_binding/box_geometry,
cad_ifc/solid_clash and reuse IfcOpenShell0.8.5 world-SI meshes,Manifold3D3.5.4
closed-solid validation,Shapely2.2.0 planar unions and NumPy2.5.4. A thin vertical-
prism adapter emits source surfaces/expectations;the existing MOOSAS provider
replays native source extraction. No new kernel or solver. Actual saved concave
three-space trial and19distinct related tests pass;see bim/IFC_SPACE_SURFACES.md.

Recognition workflow/LPD gap: existing module_exchange dispatch already supports
the registered recognizer. Reuse that runner and extend only the existing office
LPD area consumer to validated polygon payloads;no new regulator or solver.
Five actual official-source-pinned workflows and24related tests retain exact
geometry IDs/areas,breaches,unknown facts,missing files and disabled gates. See
bim/MODULAR_SPACE_RECOGNITION.md;full engineering/conformity remains unfinished.

Common recognition boundary: wrap the already executed pinned MOOSAS probe and
existing Shapely source-boundary checker in the trusted module runner. Add a
polygon-space contract rather than forcing nonrectangular rooms into box fields.
No new geometry engine/dependency;Apache-2.0 attribution remains. Three actual
standalone provider trials and23related tests pass. Runtime scope and missing
workflow/thermal consumers remain explicit in bim/MODULAR_SPACE_RECOGNITION.md.

MOOSAS coordinate fidelity follow-up: source inspection found geom.POINT_PRECISION
controls importer quantization and recognition snapping. Add an explicit process-
local host grid option to the existing probe,restoring it after native reload or
failure. No new engine,upstream file patch or relaxed acceptance tolerance.
Actual finer-grid rotated/notch trials now pass source correspondence and eight
tests retain default/failure/closed/open controls. See moosas-transform-finer-grid
 evidence and examples/moosas-transform/README.md;arbitrary geometry remains unproven.

Recognition fidelity gap: reuse existing pinned MOOSAS transform and Shapely2.2.0
Hausdorff/symmetric-difference operations through a thin source expectation check.
No geometry kernel or solver added. Actual concave,rotated and narrow-notch
trials distinguish completed recognition from geometry correspondence;16related
tests pass. Rotated rounding and small-feature upstream failure remain explicit.
See evidence/moosas-transform-boundary-check.json.

MOOSAS recognition gap: inspected transform.pipeline,CCR generation,assembly,
GEO importer and configure_model_resources before implementation. A thin probe
calls the existing pinned upstream pipeline,with explicit geometry-only catalogue
selection and native XML reload. Four actual cases retain default catalogue
failure and verify1/2/0recognized spaces against synthetic expectations. No new
geometry engine or dependency;Apache-2.0 notice retained. See
examples/moosas-transform/README.md and evidence/moosas-transform-probe.json.

Workflow allocation gap: reuse the registered classified-air-allocation provider
and existing downstream allocation.json contract through a thin source-bound
bridge. Host provider selection,disabled/failure gates and delivery replay now
execute;no solver/dependency added. Actual external coursework passes four stages
without a native host;48related tests pass. Full engineering acceptance remains
pending. See air/MODULAR_AIR_ALLOCATION.md.

Common airflow allocation gap: wrap existing air_allocation/air_load/service_areas
and pinned Shapely2.2.0 behind the existing trusted module runner. No new engine
or dependency. Preserve original classified-source result with source replay and
a typed thermal-kW/L/s terminal projection. Actual80terminal result matches the
legacy workflow exactly;41related tests pass. Workflow dispatch and full room/
ADPI/native/engineering acceptance remain unfinished. See air/MODULAR_AIR_ALLOCATION.md.

HVAC requirements replay gap: reuse requirements_binding.bind and the existing
workflow requirements_result option through thin package/configuration arguments.
No parser, solver or dependency added. Complete source/artifact pins and exact
plan identity survive configuration replay;28related tests pass and an actual
private configuration loads. This configuration trial does not establish full
package execution or engineering acceptance. See air/HVAC_PROJECT.md.

HVAC package orchestration gap: reuse the existing workflow executor, dependency diagnosis, delivery template, source-bound HTML report and pinned ReportLab renderer. A thin CLI adds navigation, artifact hashes and retained stage errors; no new engine or dependency. Actual native coursework execution and synthetic upstream-failure controls pass. Full engineering and requirement acceptance remain separate. See air/HVAC_PACKAGE.md.

Rectangular bend pressure gap: extend existing finite circular route/arc/K reconciliation through section-aware rectangular helpers, preserving the fluids engine and native saved wall inspector. Source face frames check width/height roll and opposed normals; per-piece excess K and true arc lengths avoid duplication/chord substitution. Actual three-piece native pressure/coordination and saved-K/normal/roll/low-pressure controls pass; no new solver or inferred circular fitting K. Native fan flow rederivation removes only derived aggregate K before rebuilding it from source pieces. Catalogue bend redesign/drawings and real product/fabrication acceptance remain pending.

Rectangular finite-bend geometry gap: inspect existing circular-elbow arc reader and pinned IfcOpenShell standard swept-profile support; IFC4 documentation confirms the profile/revolution local-plane contract. Reuse native hollow rectangular profile plus IfcRevolvedAreaSolid, existing source BIM/ports/schema validation and native through-bore/Manifold mass checks through a thin analytic adapter. Actual signed-axis native cases and mutation controls pass without mesh repair/tolerance changes; no new kernel/dependency. Pressure K/joint-roll/assembly/drawing and full acceptance remain pending. See air/RECTANGULAR_ELBOWS.md.

Combined rectangular HK delivery: compose existing source stage, native sizing/pressure, fan-rule binding, coordination, independent DXF audit and guarded AutoCAD/PDF adapters. Refactor the earlier demo into stage/run without changing its default behavior; no new engine/dependency. Actual positive produces reopened/inspected native sheet; exceeded/unknown rule branches stop before authoring, and missing-CAD remains distinguishable in tests. Real fan inventory, controls, installation and full acceptance remain pending. See air/HK_FAN_POWER.md.

Native fan-rule flow gap: reuse rectangular port-chain derivation, saved wall/port inspector (extracted as inspect_saved), fresh fluids-backed calculation, numerical input hashes and the existing fan-power pack. Thin denominator binding forbids independent airflow overrides and requires explicit whole-supply meaning; workflow retains same-producer drawing gates/artifact pins. No new solver/engine. Actual 2000 L/s native model and pass/exceeded/unknown correspondence cases plus mutation controls executed; motor/inventory authenticity, operating point and full acceptance remain pending.

HK fan-power gap: reuse the existing versioned regulation evaluator, official-source fetch/hash checks and generic workflow gates through a thin base CAV/VAV method. Reviewed official BEC 6.7.1â€“6.7.3/6.7.5 and TG 6.7(a)(i) source pages; both fresh PDFs match pinned hashes. Explicit drawn electrical motor power/inventory/flow/exemption assertions are required; no pressure solver, Q*pressure motor estimate or new rules engine. Actual five-case fact workflows retain exceedance/missing/exempt/adjustment blocking; native fan/flow binding and full acceptance remain pending. See air/HK_FAN_POWER.md.

Rectangular independent-audit gap: reuse existing raw DXF space-marker preservation and pinned ezdxf reader/text-box guards through a thin saved-entity comparator. Expected rectangles/axis/notes come from source-checked native records; no writer execution or success flags inside audit. Both saved DXF and native reopened export pass actual 11-entity checks; geometry/text/GUID/visibility mutation controls reject. No new engine/dependency; actual PDF review and full acceptance remain separate.

Rectangular sheet gap: existing ifc_views extracts circular hollow profiles and diameter labels, so it cannot be passed rectangular data unchanged. Reuse pinned IfcOpenShell native rectangular checks, existing box validator, ezdxf snapshot/GUID reconciliation and guarded AutoCAD native-reopen/PDF-scale adapter through a thin outer-envelope projector. No new engine/dependency. Actual same-model clash-gated native sheet/PDF inspection passes; failed coordination blocks before authoring. Diagnostic notes, not hidden-line or complete installation drawings.

Rectangular coordination gap: expose existing source-bound native producer paths to generic IFC readers and reuse existing triangle-clearance/Manifold Boolean engine unchanged. Extend existing in-memory artifact pinning to rectangular model/binding producers and check around inherited clash. Actual clear/intrusion synthetic envelope workflows and byte-mutation integrity control executed. No new dependency or collision algorithm; product fidelity, complete obstacles and installation acceptance remain pending.

Rectangular automatic revision gap: reuse circular network_model_design's baseline/selection/rebound and semantic GUID comparison pattern, existing rectangular finite search, native hollow-wall author and saved port/pressure binding. Thin width/height/wall-aware resize preserves fixed endpoints and retains space-based rejections; no new optimizer/kernel/solver/dependency. Actual selected native rerun and no-feasible/space controls pass; real product, clash, finite fitting and full acceptance remain pending.

Rectangular model-binding gap: extract small section-aware hooks from existing network_binding port-chain derivation/reconciliation while preserving circular public contracts. Reuse actual rectangular native geometry inspection, pinned IfcOpenShell/Manifold, source BIM author and fluids pressure calculator; no new topology/pressure/geometry engine. Actual positive and low-pressure workflows plus saved-profile mutation blocking pass. Source-derived dimensions are matched to saved native walls; automatic selected-model revision, finite junction physics and full acceptance remain pending.

Rectangular wall gap: reuse pinned IfcOpenShell 0.8.5 standard hollow rectangular profile/extrusion through the existing BIM author, stable identities/systems/ports/native reopen and schema/EXPRESS validation. Reuse circular closed-wall through-bore audit and existing Manifold mass/connected-solid check, not a new geometric kernel. Actual X/Y/Z walls and saved mutation controls pass; round-profile downstream network binding cannot be reused as if rectangular. No new dependency; fabrication, selected-network binding and installation review remain pending.

Rectangular selected handoff: reuse the existing pump-screening source-reconstruction pattern, workflow in-memory artifact pins and rectangular catalogue search/pressure engine. Thin selected_input validation rederives the ranked candidate, verifies saved bytes/source/rerun association and feeds the inherited saved input to fresh analysis. No new engine/dependency. Positive actual handoff and replacement/no-feasible/rewritten-hash controls pass; geometry and engineering acceptance remain pending.

Rectangular sizing follow-up: reuse the existing exhaustive network_design catalogue validator, enumerator/ranker, baseline/candidate reporting and selected rerun, plus the pinned fluids rectangular pressure adapter. Small internal hooks carry section dimensions/calculator without changing circular public contracts; no new optimizer, dependency or upstream source. Actual 27-candidate selected rerun and no-feasible workflow controls retain rejection evidence. Fixed local-K/route and correlation applicability remain assumptions requiring real sources. See air/RECTANGULAR_AIR_NETWORKS.md.

Rectangular air-network gap: inspected existing fluids 1.3.1 friction API (no dedicated rectangular correlation exposed) and official ASHRAE duct-design section 3.1/3.2. Reuse pinned MIT fluids Colebrook plus the existing tree/topology/budget/output code through a thin actual-area/hydraulic-diameter adapter; no new pressure solver/dependency. Turbulent noncircular approximation requires sourced applicability and level constant-density air; laminar/transition and nonlevel cases reject. No copyrighted fitting data copied. Actual positive workflow and negative target/unsupported controls executed; full geometry, fan and HK acceptance remain pending. See air/RECTANGULAR_AIR_NETWORKS.md.

Plan bootstrap gap: compose the existing pinned pypdf/Word extractor, document-bundle identities, workflow plan schema and unresolved-input gates; no new parser, model service or orchestration engine. The thin scaffold preserves every extracted passage and leaves interpretation blocked, rather than claim generic automatic engineering planning. Real semantic decomposition and adapter selection remain host-agent work.

Recovery handoff follow-up: reuse the existing workflow executor, source/byte validation and dependency-root diagnosis, rather than introduce another orchestration engine. The thin grouped action queue carries full affected requirement records and existing scope/evidence/input blockers. No new engine/dependency; declared graph roots are not engineering cause diagnosis or automatic repair.

Phase-balance workflow follow-up (2026-11-10): the existing rule evaluator and current binding now form registered `three_phase_regulations` prerequisites for `three_phase_drawing`. A new explicit coverage snapshot detects the scheduled partial module. Actual positive native output, exceeded/missing-basis blocking and altered/mismatched producer/gate rejection are verified without adding another engine. Full conformity stays unresolved. Earlier standalone-only notes are historical.

Hong Kong phase-balance follow-up (2026-11-10): reuse the existing generic `bsa.regulations` evaluator and pinned pandapower study evidence for selected BEC 2024 clause 7.6.3. Official primary PDF definition/limit pages were visually inspected; source hashes, explicit protective-device rating and RMS/model applicability are retained. No new rules engine is built. The standalone calculation binding is tested; workflow/coverage-catalog integration and full compliance remain pending. See power/HK_PHASE_BALANCE.md.

Native electrical workflow follow-up (2026-11-10): `three_phase_drawing` now inherits the verified study, invokes existing Graphviz/ezdxf/AutoCAD adapters and carries native plots/schedules into requirement evidence. Actual one-invocation numerical-plus-DWG/PDF execution passed its two technical tasks; full engineering review stayed pending. Missing runtimes, failed targets, replacement project inputs and altered producer bytes are tested blockers. Earlier standalone-only notes describe the previous milestone.

Electrical schematic gap (follow-up 2026-11-10): reuse the existing official-portable Graphviz 13.1.2 CLI for graph layout, pinned by executable hash, plus already pinned ezdxf/AutoCAD/Poppler adapters for CAD and review. The original electrical binding checks source/result identity, graph endpoints/labels, native entity/XDATA correspondence and paper reference. Actual DWG reopening and rendered PDF inspection passed for the synthetic three-bus fixture. Graphviz uses EPL-2.0; external binaries are not vendored. See power/THREE_PHASE_DRAWINGS.md. This is a standalone calculation schematic/schedule operation, not complete installation drawings or protection/code acceptance.

Three-phase follow-up: workflow kind `three_phase` now invokes that pinned isolated runtime through a fixed repository runner and validates source, version, numerical and target evidence. Actual positive, overload, missing-runtime and deliberately contradictory-report tests are executed; standalone-only notes below are historical. CAD/BIM, protection and local-code acceptance remain pending. See power/THREE_PHASE_NETWORKS.md.

The selected pandapower 3.5.6 engine now also powers an original thin [source-bound network adapter](power/THREE_PHASE_NETWORKS.md), with actual three-bus radial/mesh, nonzero reactive demand, native-model reload, overload and result-corruption checks. It reuses upstream network creation/serialization/solver APIs; independent source correspondence and electrical residuals are repository glue. It is standalone, with workflow, CAD/BIM, protection and Hong Kong rule integration still pending.

Three-phase electrical gap: upstream pandapower 3.5.6 (BSD-3-Clause) is now installed in an isolated runtime with exact Windows/Python 3.12 package-artifact hashes. Its existing `runpp_3ph` engine actually solved balanced, unbalanced and overloaded two-bus synthetic cases. Independent voltage/current/power/loss checks and deliberate result-corruption controls passed; the overloaded target remained failed. See [trial scope and evidence](power/THREE_PHASE_TRIAL.md). Reuse this engine when developing a source-bound three-phase adapter rather than implementing another power-flow engine. No production workflow integration, arbitrary-network verification or complete electrical acceptance is established.

User preference: actively reuse existing CLI/MCP tools and engineering libraries before implementing equivalent engines. GitHub/API snapshots are in research/reuse-candidates-2026-11-09.json. Commit pins identify researched source snapshots, not automatically installed software.

| Tool | Practical role and decision | Verified status |
|---|---|---|
| [IfcTester](https://docs.ifcopenshell.org/ifctester.html) / [source](https://github.com/IfcOpenShell/IfcOpenShell/tree/v0.8.0/src/ifctester) | Adopt official IDS information checking rather than invent an equivalent rules engine | Installed 0.8.5 with existing IfcOpenShell 0.8.5; real CLI positive and missing-property negative cases executed. Original thin bsa.ids_check reads JSON audit status because upstream returns exit 0 for both. LGPL-3.0-or-later source notice inspected; attribution retained. |
| [IfcMCP](https://docs.ifcopenshell.org/ifcmcp.html) | Official query/edit/shape/drawing MCP; prefer evaluating it before another bespoke IFC tool surface | Installed and protocol-tested in isolated tools/ifcmcp-runtime: the actual distribution is ifcopenshell-mcp==0.9.0 (the documentation name ifcmcp returned 404). Uses IfcOpenShell/IfcQuery/IfcEdit/Ifc5D 0.9.0 and MCP 1.26.0. Real stdio initialization, inventory, model loading, summary, pump/pipe selection, tree and reset controls passed; a sourced new pump property-set addition/save/reload also passed preservation checks. 2D floorplan/elevation attempts are blocked by host signing policy on the 0.9.0 OpenCascade geometry DLL (recorded Code Integrity events); no images produced. Broader editing/rendering remain unverified. See bim/IFCMCP_TRIAL.md. |
| [FreeCAD MCP](https://github.com/neka-nat/freecad-mcp) | MIT bridge candidate for driving parametric FreeCAD, inspection and existing workbenches | Source snapshot/license detection recorded; not installed or runtime verified. |
| [Dodo](https://github.com/oddtopus/dodo) and [OSE Piping](https://github.com/rkrenzler/ose-piping-workbench) | Priority next geometry evaluation: pipe/fitting components and connection operations; directly relevant to remaining finite tee and pump-interface gaps | Dodo advertises LGPL-3.0. OSE README says GPLv3 while GitHub detects LGPL-3.0, so inspect file-level notices before copying. OSE default branch last push observed 2022-12-11; current FreeCAD compatibility not established. Pinned Tee.py API inspected and unmodified source checked out. Official FreeCAD 1.1.4 portable archive hash verified, but Windows Code Integrity blocks Part.pyd import before geometry execution. Prepared trial remains unexecuted; see cad/OSE_FREECAD_TRIAL.md. |
| [OpenStudio MCP](https://github.com/NatLabRockies/openstudio-mcp) | Reuse existing energy authoring/simulation tools and workflow guidance | Existing checkout already installed at 9f8b6bd0b5a58fd4f97cfd8b9f7393f222a1bb43; newer researched default head is separate. Existing energy evidence/notices remain authoritative; no silent upgrade. |
| [AutoCAD MCP](https://github.com/thewisekape/autocad-mcp) | Candidate live-CAD interface with IPC/COM/headless backends | Apache-2.0 detected; README capabilities not runtime validated. Existing native AutoCAD reopening/plot review gates remain required. No live user document was touched. |
| [Speckle Server](https://github.com/specklesystems/speckle-server) | Future model versioning, sharing and multi-tool collaboration | Research only; not deployment or proof of simultaneous DWG editing. README default Apache-2.0 has module exceptions and API license detection is inconclusive; review chosen components before deployment. |

## Adopted CLI reproduction

Install optional dependencies with `python -m pip install -e ".[ids]"`. Run `python -m bsa.ids_check examples/ids/pump-selection.ids path/to/model.ifc --out runs/new-ids-check`. This uses upstream IfcTester rather than reimplementing IDS. The example checks presence of four selection-provenance properties on pumps and requires at least one applicable pump. It does not validate curve physics, geometry, authentic source documents or Hong Kong statutory compliance. Empty/vacuous checks cannot pass the wrapper. Evidence: docs/evidence/ifctester.

Priorities: use upstream IDS now; evaluate FreeCAD/Dodo/OSE finite fittings next; use the verified isolated IfcMCP query trial and evaluate mutation/geometry separately; retain the already tested OpenStudio/EnergyPlus, WNTR/EPANET, Radiance, IfcOpenShell, ezdxf and Manifold runtimes. Custom code should focus on provenance, jurisdiction applicability, cross-tool data binding and delivery checks where existing tools do not supply the project contract.

The installed IfcOpenShell 0.8.5 ShapeBuilder bend/transition helpers and geometry.add_boolean API were inspected for fitting reuse. A separate executed equal-bore hollow-tee trial now composes upstream cylinder unions/difference and verifies the saved native mesh with pinned Manifold3D 3.5.4, independent volume and blocked-bore controls. See bim/IFC_TEE_TRIAL.md; this is not yet a production fitting/network adapter.

## Follow-up discovery â€” 2026-11-09

Latest native execution evidence supersedes the registration-pending notes below: Revit discovered the registered inventory command, but Windows Code Integrity blocked Bsa.Revit.dll at invocation (3077/3033). No inventory or native authoring ran. See [the captured events](evidence/moosas-review/revit-native-policy-block.json). On follow-up inspection, CurrentUser/My contained no code-signing certificates. Microsoft's [Smart App Control signing guidance](https://learn.microsoft.com/en-us/windows/apps/develop/smart-app-control/code-signing-for-smart-app-control) requires a trusted-provider certificate for its signature trust decision; this is guidance, not proof that a particular certificate would satisfy this machine's recorded policy. A self-signed build or alternate loader is not an established deployment fix. No certificates, trust settings or security policies were changed.

### Executed follow-up and remaining native gaps

Runtime follow-up: installed Autodesk DynamoCLI 4.2.1.5887 was actually invoked on an empty, Python-free graph with process-local analytics/network disabled and repository-local data folders. It emitted an engine-startup assertion despite exit code 0; see `evidence/moosas-review/dynamo-cli-empty-probe.json`. The UI also rejected generated inventory graphs and later crashed after a failed load. Do not select either path as verified Revit inventory execution. The Python/C# inventory implementation itself has not yet run in the host.

The official [Revit 2027 add-in registration contract](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-API/files/Revit_API_Developers_Guide/Introduction/Add_In_Integration/Revit_API_Revit_API_Developers_Guide_Introduction_Add_In_Integration_Add_in_Registration_html.html) documents `AllowLoadIntoExistingSession` and default discovery of newly added manifests without restarting. This offers a direct route to the already compiled original read-only command, avoiding a second custom bridge. Registration remains unexecuted pending the user's explicit exception for the single manifest outside the repository. Installed Add-Ins Manager DLLs alone do not prove SDK-style dynamic command loading; the built-in manager's enable/disable UI is a different capability.

The following supersedes the initial research-only MOOSAS status below. Detailed source hashes and trials are in [Revit/MOOSAS evidence](bim/REVIT_MOOSAS_DIRECTION.md).

| Actual gap | Pinned upstream and reuse decision | Executed evidence and limit |
|---|---|---|
| Common spatial model and performance-model exchange | KLEGB/MOOSAS `dbf4eb6ed955a1ba9d5052ed0e1d4a9f3411a66c`, Apache-2.0; reuse MoosasModel/space/surface and XML/GEO APIs with original source-binding glue | Three saved IFC-space envelopes export/reload with GUID, per-space boundary and whole-face contact checks. Ordinary upstream IFC loading lost all three spaces in this trial; do not select it automatically. No thermal readiness or complete MEP acceptance. |
| Airflow project generation and native solver | Same MOOSAS pin; reuse bundled MoosasAFN adapter and NIST CONTAM rather than write a solver. CONTAM has its own public-domain notice | Synthetic network JSON generated. MoosasAFN.exe launch failed with WinError 4551; CONTAM was not attempted. Keep this provider unavailable for verified simulation. Source geometry contact does not establish an airflow opening. |
| Revit bridge/API-context execution | rui-branco/revit-mcp `0a99726d2fc95f71c24b373cbd74bda0d5e907d8`, MIT; useful ExternalEvent reference, no source copied or server installed | Source inspection found advertised pipe creation uses DirectShape cylinders, without native Pipe/connectors. It does not satisfy the native MEP authoring gap. Official Revit MCP tool coverage and Dynamo entry constraints are documented separately; installation is not inferred. |
| Native Revit pipe/fitting authoring | Thaynabarreiro/revit-hydro-designer `c08b5a0f12e40110e230338fce3e55c6781f302b`, MIT; inspect native API pattern, reject whole-project deletion and unverified connection fallback | Upstream not executed or copied. Original thin adapter calls installed Autodesk Pipe.Create and Extensible Storage APIs; it does not rebuild a BIM engine. C# compilation and offline diagnostics pass, but host creation, rollback and saved reopening remain unexecuted. |

Before extending these capabilities, identify the missing operation against this table and the detailed trial rather than repeating a broad tool search. Reuse an already verified path where its scope fits; an unavailable engine or insufficient upstream authoring function remains an explicit integration gap. Reassess newer releases only when they address that gap, and preserve the prior pin/evidence when evaluating an upgrade.

The user's [MOOSAS reference and Revit direction](bim/REVIT_MOOSAS_DIRECTION.md) are now source-reviewed. Pinned MOOSAS standalone Python modules offer geometry/model exchange and explicit simulation-coupling patterns; no installation or runtime acceptance is claimed. Evaluate Autodesk's Revit MCP preview before building a redundant bridge; independent open-source bridges remain alternatives. Actual native MEP objects, connector semantics and saved RVT/sheet acceptance are required.

[SWMM toolkit evaluation](water/SWMM_TRIAL.md) adds an existing drainage-network engine candidate: upstream swmm-toolkit 0.17.0 / aenum 3.1.17 installed, licenses and native hashes retained. Actual import is blocked by host Application Control on swmm5.dll; no hydraulic simulation is verified. Keep it a candidate, not an available adapter. SWMM network capabilities do not replace building sanitary-stack/vent design or Hong Kong rules.

Rechecked the upstream IfcMCP, IfcTester, OpenStudio MCP, AutoCAD MCP, FreeCAD MCP and Dodo pages. Existing pinned, locally executed evidence above takes precedence over newer upstream capability claims; this review does not upgrade dependencies.

Additional candidates:

| Upstream | Reuse opportunity | Decision and evidence boundary |
|---|---|---|
| [Honeybee Radiance](https://github.com/ladybug-tools/honeybee-radiance) | Documented `honeybee-radiance` CLI for daylight/radiation simulation; evaluate before implementing annual daylight orchestration | Research only. Not installed, pinned or executed in this review. Existing electric-light Radiance checks remain authoritative. Inspect selected release, license and engine compatibility before adoption. |
| [Honeybee Energy](https://github.com/ladybug-tools/honeybee-energy) / [CLI documentation](https://www.ladybug.tools/honeybee-energy/docs/cli/index.html) | EnergyPlus/OpenStudio model translation and CLI operations, particularly if incoming work uses Honeybee models | Research only. Avoid adding a parallel energy stack without an input/workflow need; existing verified OpenStudio workflow is preferred. No default construction or program library should be treated as Hong Kong regulatory evidence. |

Selection policy: prefer an existing verified CLI/API over adding MCP solely for its interface. Reuse upstream geometry and simulation engines; keep project-specific provenance, model/result correspondence, jurisdiction applicability and delivery acceptance in this repository. MCP availability alone does not establish engineering correctness or local-code compliance.

Real-product geometry discovery: the official Victaulic library supplies reusable native CAD/STEP content under a proprietary license. A local AutoCAD block extraction/reopening trial succeeded using the existing isolated engine and pinned ezdxf, with original `bsa.cad_block` identity/structure checks. This avoids remodelling a supplied product by guesswork; solid fidelity, ports, hydraulic applicability and IFC integration are not established. Vendor content is not committed. See workflow/PRODUCT_INTAKE.md.

Straight electrical IFC investigation (2026-11-10): reuse installed IfcOpenShell 0.8.5 official API/ShapeBuilder and Manifold 3.5.4, preserving existing LGPL/Apache attribution. Saved synthetic swept-disk cables pass schema checks, but four upstream tessellation settings across two cables all fail solid validation. No replacement engine, repaired mesh or verified electrical BIM integration is claimed. See power/THREE_PHASE_IFC.md for executed evidence and the next extrusion/upstream investigation.

Cable extrusion follow-up (2026-11-10): the existing pinned upstream ShapeBuilder.extrude/IfcCircleProfileDef path produces valid native straight cable envelopes without custom triangulation or mesh repair. Eight native mesh cases and ten saved-model correspondence/mutation tests pass. Original failed swept-disk evidence is preserved. See power/THREE_PHASE_IFC.md; workflow and connected electrical design are not yet integrated.

Electrical IFC workflow follow-up (2026-11-10): reuse the existing source-bound study, IFC reader and native drawing adapters in three_phase_ifc, without another engine. Actual staged synthetic execution reaches reopened DWG and inspected A4 PDF; missing/altered/mismatched inputs remain gated. Forty-two related tests pass. See power/THREE_PHASE_IFC.md for commands and attribution. Earlier standalone-only statements are historical.

IFC-driven electrical project follow-up (2026-11-10): reuse existing IfcOpenShell/Manifold saved-solid inspection and pinned pandapower bridge. Thin snapshot/source adapter derives lengths without rebuilding either engine. Actual 80/50 to 40/25 m software control changes voltages; assumptions retain their source kind and failed current targets remain failed. See power/THREE_PHASE_IFC.md and its executed evidence.

IFC-derived workflow follow-up (2026-11-10): compose the existing IfcOpenShell/Manifold inspector, source snapshot adapter, pandapower bridge, generic regulation evaluator and Graphviz/AutoCAD drawing path. No new engine/dependency introduced. Actual IFC-driven three-scenario runner reaches native output only for the conditional selected-rule pass. See power/THREE_PHASE_IFC.md for commands, failure controls and pending engineering scope.

Electrical connection gap (2026-11-10): reuse installed IfcOpenShell 0.8.5 system.add_port, assign_system, connect_port and util.system APIs, plus existing native cable geometry/Manifold checks. Official IFC4 port nesting/distribution-board/system concepts were consulted. Thin graph correspondence and synthetic fixture code add no engine/dependency; LGPL/Apache attribution retained. Actual saved 3-board/2-cable/8-directed-arc check and failure controls are exercised. See power/ELECTRICAL_IFC_TOPOLOGY.md; logical common-node correspondence does not establish installed terminals, conductors or protection.

Electrical model-binding follow-up (2026-11-10): reuse existing file-digest, source-plan, saved-IFC and producer-pin mechanisms rather than another model comparison engine. The release contract is exact IFC plus cable-binding bytes, allowing identical copies and rejecting different revisions even when standalone geometry/graph checks pass. Actual two-model proof and fresh native workflow retained in power/ELECTRICAL_IFC_TOPOLOGY.md. This adds correspondence protection, not geometry authoring or engineering conformity.

Circular cable gap (2026-11-10): pinned IfcOpenShell 0.8.5 has no ShapeBuilder revolution helper; use standard IFC4 IfcRevolvedAreaSolid entities through its existing API/kernel rather than custom tessellation or a new engine. Official IFC4 sweep/profile/axis definitions were consulted. Actual saved schema/EXPRESS and Manifold checks pass; independent volume, centroid and full rigid-placement bounds use analytic quarter-circle geometry. LGPL/Apache attribution retained. See power/CABLE_QUARTER_BENDS.md; the existing swept-disk failure remains unwaived.

Cable bend requirement gap (2026-11-10): reuse the saved IfcOpenShell/Manifold geometry inspector, util.element property reader and existing source digests for a thin declared-limit comparison. Official Nexans product data was checked; separate installed/pulling values and unresolved radius datum prevent a universal inferred factor. A real-source mismatch fails; synthetic native comparison tests pass. No new engine, external dependency or vendor catalogue redistribution. See power/CABLE_BEND_LIMITS.md.

Bend-limit workflow follow-up (2026-11-10): compose the existing source-bound bend comparator, saved geometry, isolated numerical runtime and native drawing adapters through three_phase_bend_limits. No new engine/dependency. Source-backed copied-fixture metadata uses existing IfcOpenShell API, with a fresh model/study after revision. Actual scoped pass/fail/pending, artifact/source identity controls and positive native page evidence retained in power/CABLE_BEND_LIMITS.md.

Electrical coordination gap (2026-11-10): reuse existing IfcOpenShell tree plus Manifold overlap/clearance tools and extract the already-executed route_obstacles append engine into shared obstacle_boxes. New thin ifc_obstacles input adapter avoids fabricating a water-route contract for generic source boxes. Native source/entity preservation and existing route regressions are retained. Actual clear/near/intrusion and unwaived legacy joint failure evidence is in power/CABLE_COORDINATION.md. No new kernel, dependency or broader engineering approval.

Continuous cable trial (2026-11-10): pinned IfcOpenShell 0.8.5 native add_boolean UNION merges the existing quarter revolution and a tangent extrusion. Saved schema/EXPRESS, single connected positive mesh, analytic volume/bounds/centroid passed without mesh repair or tolerance changes. No new engine/dependency. See power/CABLE_CONTINUITY_TRIAL.md; independent Axis, binding and general routing remain pending.

Composite Axis follow-up: reuse existing quarter_cable analytic correspondence and upstream standard IfcCompositeCurve segments, not a new route engine. Saved native probe plus six positive/mutation tests pass; ports/electrical workflow remain pending. See power/CABLE_CONTINUITY_TRIAL.md.

Continuous cable electrical follow-up: compose the existing quarter/straight inspector, native IfcOpenShell/Manifold validation, source-bound length derivation and declared bend comparator. No new engine. Four saved composite integration tests and ten existing bend-limit tests pass; source-driven authoring and solved/native drawing workflow remain pending. See power/CABLE_CONTINUITY_TRIAL.md.

Continuous cable author follow-up: extend existing synthetic fixture author with standard IFC UNION and exact composite Axis through pinned IfcOpenShell; reuse length-source derivation and isolated pandapower. Actual source-driven native geometry plus fresh numerical study pass in continuous-cable-study-v2; seven continuity tests pass. No new dependency/engine or installation approval. See power/CABLE_CONTINUITY_TRIAL.md.

Continuous cable workflow follow-up: compose existing source demo, obstacle append, declared bend, native clash/clearance, workflow identity and AutoCAD/Graphviz adapters. Actual same-model positive reaches reopened DWG and inspected PDF; failed inside-radius target blocks drawing. Both integrity/delivery contexts pass. No new dependency or engine. See power/CABLE_CONTINUITY_TRIAL.md and continuous-cable-workflow evidence.

Cable route drawing gap: existing hollow-pipe route drawing assumes bore/wall labels and distinct IFC GUIDs per piece, so it cannot directly represent one continuous solid cable. Reuse the saved electrical geometry reader, pinned ezdxf, snapshot/reconcile and existing native AutoCAD/plot adapter through a thin single-cable projection adapter. Actual true ARC/LINE/OD drawing, native reopen and 1:20 PDF inspection pass; first text-spacing failure retained and corrected. Four projection and four existing native tests pass, one existing native test skips; separate native execution is actual. No new engine/dependency. See power/CABLE_ROUTE_DRAWINGS.md; workflow/installation release remains pending.

Cable route workflow follow-up: compose existing numerical producer/model bindings, rule ancestry, in-memory artifact pins, saved geometry reader and native route adapter; no new engine/dependency. Actual positive reaches reopened/inspected 1:20 route sheet; failed bend blocks; actual freshly executed artifact-tamper control refuses before drawing adapter. Seven new graph/identity/inventory tests and five original schematic workflow tests pass. See power/CABLE_ROUTE_DRAWINGS.md.

Cable obstacle projection gap: reuse ifc_obstacles source contracts, project-derived stable GUIDs, native IfcOpenShell box geometry and existing box_mesh validator through thin obstacle_projection. The existing water-route obstacle reader is XY/water-contract-specific, so do not invent that contract for cable views. Actual complete two-element native route drawing with explicit depth intervals passes; six new source/native/coverage plus eleven related tests pass. No new engine/dependency. See power/CABLE_ROUTE_DRAWINGS.md.

Cable saved-entity audit gap: reuse existing raw DXF group-67/visibility handling from route_drawing_qa and pinned ezdxf; the hollow-pipe per-piece leader/label contract cannot be fabricated for one continuous cable. A thin independent entity reader compares actual geometry/dimensions/text/identities with source-checked cable/box values, before and after native reopening. Actual 21-entity native trial and 21 distinct related tests pass. No new engine/dependency; font/layout and installation acceptance remain separate. See power/CABLE_ROUTE_DRAWINGS.md.

Lead/quarter/tail cable gap: extend existing pinned IfcOpenShell revolution/extrusion/UNION author and composite-curve reader; reuse analytic primitive properties, Manifold and pandapower adapters. No new engine/dependency. Global independently transformed pieces initially failed native manifold checks; common-local-frame Boolean plus one object placement passes compound rotation without mesh repair or tolerance changes. Actual three-piece study and 28 distinct related tests pass; physical route drawing still rejects the unsupported new shape. See power/CABLE_CONTINUITY_TRIAL.md.

Lead-route drawing follow-up: reuse bounded native UNION leaf extraction, existing true-circle projector, ezdxf, independent saved auditor and guarded AutoCAD adapter. Add incoming axis/OD/dimension coverage while retaining the tail's unique scale-reference layer; no new engine/dependency. Actual three-piece/box positive reaches audited native DWG and inspected 1:20 PDF, failed bend blocks, and removal of lead axis is rejected. Twenty-nine distinct related tests pass. See power/CABLE_ROUTE_DRAWINGS.md.

Rotated text-placement gap: reuse pinned ezdxf 1.4.5 font bounding boxes and existing route_drawing_qa LINE clipping. Official ezdxf docs explicitly limit text-boundary accuracy; retain approximate-box scope and actual native print review. Thin whole-box outward placement plus independent source-relative and text/graphic guards replaces a bad fixed insertion rule. Five new tests, ten saved-audit tests and one default three-piece regression pass; actual rotated native 1:25 sheet and audits pass. No new engine/dependency. See power/CABLE_ROUTE_DRAWINGS.md.

HK cable-table gap: reuse existing versioned regulations evaluator, pinned official-source fetch/hash checks, IfcOpenShell/Manifold saved cable geometry and numerical/model/artifact binding gates. Existing IDS/MCP information checks do not establish a sourced local-code radius comparison; add a thin method/adapter from visually inspected CoP 2025 25C(1)(h), not a new engine. Official fresh download matches pinned d69ae0c5 hash. Actual pass/tight/unknown/HV native and workflow controls, positive native schematic/PDF inspection and forty distinct tests pass. Manufacturer/no-damage/full conformity remain pending. See power/HK_CABLE_BENDS.md.

Combined HK physical-route release: compose existing declared product-limit comparator, native 3D coordination, source-pinned HK table and exact numerical/model/artifact gates; no new engine/dependency. One explicit synthetic selection record associates both limit and classification metadata. Actual positive native route/PDF, stricter-product-fail despite code-pass, and unknown-code despite product-pass controls behave correctly. Thirteen binding tests pass; real vendor and multi-document evidence/no-damage acceptance remain pending. See power/HK_CABLE_BENDS.md.

Separate cable evidence follow-up: reuse pinned IfcOpenShell property sets, existing source hashes and both native comparators; no new engine or dependency. A thin explicit classification hash field preserves the product-limit source independently, with absent-only legacy compatibility. Actual distinct-document native workflow passes; negative native evidence controls retain missing/mismatch rejection. Authenticating/extracting real vendor documents remains pending. See power/HK_CABLE_BENDS.md.

Rectangular elbow drawing intermediate evidence (2026-11-10): the existing pinned IfcOpenShell/ezdxf projection and independent saved-entity auditor now support bend-plane finite quarter elbows with three true ARC entities, radial end caps and source-linked radius/arc-length notes. Actual synthetic lead/bend/tail DXF has 18 entities. Eighteen drawing/audit tests pass, including chord, radius, hidden-arc and false-length rejection. Native DWG reopening and visual PDF acceptance for this curved sheet remain pending; no installation or full regulatory acceptance is claimed.

Rectangular elbow native delivery (2026-11-10): `examples/rectangular-air/elbow-drawing-plan.json` now runs source-bound pressure, same-model material/clearance checks and curved drawing through isolated AutoCAD. Actual `runs/rectangular-elbow-native-sheet-v1` passes all three technical tasks; final engineering review remains pending. Native reopen and independent exported-DXF audit retain all 18 GUID-linked entities. The 1:20 A4 PDF reference measures 49.9957 mm against 50 mm; rendered sheet was viewed with readable notes and continuous true arcs. A separate 1 Pa supply control fails pressure and produces no drawing directory. See `docs/evidence/rectangular-air/elbow-native-sheet.json`. Duplicate PDF PageMode warning persists; PDF standards conformance is not established. Real fitting selection, fabrication/detail, automatic bend catalogue revision and full Hong Kong acceptance remain pending.

Curved HK delivery (2026-11-10): scripts/run_rectangular_hk_fan_delivery.py --elbow composes existing fixed-section lead/quarter/tail binding, same-model clash, scoped HK fan rule and native drawing. Actual runs/rectangular-elbow-hk-delivery-v1 passes native pressure/coordination and positive fan comparison, then independently audits/reopens 18 drawing entities with a visually inspected 1:20 PDF. Exceeded power and unknown supply meaning block before drawing folders exist; all final reviews remain pending. Two delivery and six fan-binding tests pass. Explicit 2 m3/s, 15 m/s target and 3200/3201 W values are synthetic gate-test assumptions, not equipment/design recommendations. Evidence: docs/evidence/hk-fan-power/elbow-delivery.json. Real fitting K/product, motor/inventory, controls, installation detail, bend catalogue sizing and full Hong Kong acceptance remain pending. Reuses pinned upstream engines and existing adapters; no new engine/dependency.

Rectangular fan operating point: existing bounded pump interpolation/solver hooks plus pinned fluids actual-area rectangular pressure engine now solve a sourced total-pressure curve for one level free-flow path; no new engine/dependency. Actual synthetic standalone/workflow and eight fan/nine core pump tests pass. Static curves, density mismatch, unsupported domains, extrapolation and inadequate flow/velocity cannot pass. Air power is distinct from electrical input. Broader pump-pattern regression has one host-blocked pandas/EPANET circulation test (16 pass). Native geometry/product/HK binding and full acceptance remain pending. See air/RECTANGULAR_FAN.md and evidence/rectangular-air/fan-operating.json.

See the [rectangular fan guide](air/RECTANGULAR_FAN.md) for the method, executed checks and applicability limits.

Public real-brief intake: benchmarks/mit-4401-2018 now pins five official educational PDFs with separate attribution/CC-BY-NC-SA material notices, 21 preliminary obligation groups and classified facts/decisions/gaps. Existing document extraction/workflow_draft staged 41 interpretation tasks and 29 unacknowledged PDF layout/annotation reviews. Actual source-hash tampering and unreviewed execution controls reject. Only five selected pages have visual review; no models/simulation answers or completed independent designs are claimed. Reuses existing intake engines, no new dependency. See benchmark README and docs/evidence/document-intake/public-course-benchmark.json.

Public course source QA: all 26 pages and annotation destinations were inspected, with 29 source-specific notes in benchmarks/mit-4401-2018/source-review.json. Reviewed-byte/issue/context-text guards permit only seven boilerplate context dispositions; 34 technical interpretation blockers remain. Actual unified CLI produces pending diagnosis and delivery-review without engineering acceptance; two source-loss controls pass. Pinned official archive inventory (305 files) contains matching five PDFs but no referenced GH/model/weather/workbook files; absence is limited to that archive. See archive-review.json and docs/evidence/document-intake/public-course-review.json.

Concept massing reuses pinned IfcOpenShell 0.8.5, existing BIM authoring/box geometry inspection and Matplotlib preview through a thin explicit concept-space scope. No new dependency or geometry engine. Three actual public-brief variants and partial unified workflow executed; stable IDs, source/storey metadata/placement, geometry and fake-MEP rejection exercised. Course material attribution remains separate. See cad/CONCEPT_SPACES.md and evidence/document-intake/public-concept-spaces.json.

Concept thermal-geometry handoff reuses existing saved-native thermal_binding.extract and thermal_geometry boxes/adjacency, with no new dependency. Actual three-model area/contact/WWR-target budgets and source-mutation controls pass; no windows or simulation authored. See cad/CONCEPT_SPACES.md and evidence/document-intake/public-concept-thermal-geometry.json.

Public concept window layout reuses thermal_windows rectangle/fit/interzone/overlap engine through explicit geometry-only validation. No new dependencies; default simulation validation still requires sourced glazing. Actual 8/8/16 draft rectangles reconcile 40 percent WWR budgets; seven concept and one existing window-input tests pass. Native windows/simulation remain pending. See cad/CONCEPT_SPACES.md.

Unified concept layout now extracts benchmark script composition into bsa.concept_layout and reuses it from an optional bim-task settings file. Settings plus native extraction/adjacency/window modules are inventoried; output hashes cover drafts. Actual public workflow three passes/34 pending and two new integration controls pass; no new dependency or completed simulation. See cad/CONCEPT_SPACES.md.

Native concept facade reuse: checked official IfcOpenShell geometry.add_wall_representation and feature.add_feature/add_filling documentation, then executed installed pinned 0.8.5 APIs. Existing LGPL attribution/lock remains applicable; no upstream source copied or new dependency added. Deliberately use explicit window-envelope boxes instead of default framed-window dimensions. Three variants/32 void groups pass saved schema, original-record, native through-hole/volume/corner/host checks; three tests pass. See cad/CONCEPT_SPACES.md and evidence/document-intake/public-native-facades.json. Documentation inspected: https://docs.ifcopenshell.org/autoapi/ifcopenshell/api/feature/add_feature/index.html and https://docs.ifcopenshell.org/autoapi/ifcopenshell/api/feature/add_filling/index.html .

Facade workflow integration composes existing native facade, BIM inheritance, IFC_ARTIFACTS and preview adapters; no new engine/dependency. Exact input inheritance, producer artifact pins and revised-IFC downstream identity are exercised in actual public workflow and mutation tests. See cad/CONCEPT_SPACES.md and evidence/document-intake/public-facade-workflow.json.

Reviewed work-plan application reuses existing document passage extraction, plan validation, unresolved-input gates and unified execution. No new dependency/classifier/model service. Exact source/text hashes and transactional candidate validation preserve full quotes; explicit planning_records enter workflow source inventory. Three guard tests and actual nine-pass/fourteen-pending public execution verify structure only, not semantic completeness or finished design. See evidence/document-intake/public-work-plan.json.

Honeybee scene trial upgrades the earlier research-only row: pinned Honeybee Radiance 1.66.304 and 17 dependency versions installed in an isolated runtime, with AGPL worker/license notices. Official sensor-grid/writer API and installed source were checked; actual three saved-native IFC conversions produce HBJSON, punched RAD geometry, explicit optical properties and 42,000 total sensor points. Three controls pass. No Radiance execution, annual metrics or complete site scene claimed. See lighting/HONEYBEE_SCENE.md and evidence/document-intake/honeybee-scene.json. Official references: https://www.ladybug.tools/honeybee-radiance/docs/honeybee_radiance.writer.html and https://www.ladybug.tools/honeybee-radiance/docs/honeybee_radiance.sensorgrid.html .

Honeybee unified integration reuses the already executed isolated scene adapter, native facade producer and existing workflow/delivery gates; no new dependency. Actual three scenes inherit regenerated IFC hashes, full source-plan equality remains strict and runtime hashes are recorded separately. Missing runtime and replacement/source/artifact controls pass. See lighting/HONEYBEE_SCENE.md and evidence/document-intake/honeybee-workflow.json.

Candidate climate context reuses already pinned Ladybug Core 0.45.0 EPW/Sunpath APIs plus existing annual_energy.read_weather; no new dependency or solar engine. Official EPW documentation and installed source were inspected. Actual hourly point-field rotation was measured and reconciled against source records; solar timestamps use explicit-year native datetime. Standalone and unified runs retain no-site/no-shading scope; nine tests pass. AGPL worker/retained licenses remain in adapters/honeybee-scene. See energy/CLIMATE_CONTEXT.md and evidence/document-intake/climate-context.json. Official references: https://www.ladybug.tools/ladybug/docs/ladybug.epw.html and https://github.com/ladybug-tools/ladybug .

GIS reuse survey: official Chicago map/data endpoints distinguished from underlying historical syp8-uezg records; official Cook County 2022 height/ground metadata identified but geometry download fails TLS here. Do not infer heights from stories/Z_COORD. Chosen thin pyproj 3.7.2 / PROJ 9.5.1 plus parent Shapely 2.2.0 instead of a larger GeoPandas/OSMnx stack for the actual bounded polygon/projection gap. Native projection executes; exact 34-record snapshot, inverse/area/unit guards, cache replay and inspected map pass three tests. Licenses/notices pinned under adapters/gis-context. See cad/GIS_CONTEXT.md and evidence/site-context/chicago-footprints.json. Official references: https://dev.socrata.com/docs/functions/intersects ; https://pyproj4.github.io/pyproj/stable/api/transformer.html ; https://gis.cookcountyil.gov/traditional/rest/services/buildingFootprint_2022/MapServer/0 ; https://www.arcgis.com/sharing/rest/content/items/7c4f47a3b32944e58c5f18652880fc05/info/metadata/metadata.xml?format=default&output=html .

Native facade section gap: existing pipe views do not calculate material cuts. Reused installed/pinned Trimesh 5.2.0 mesh_plane (MIT) plus existing IfcOpenShell/Shapely, ezdxf and native AutoCAD adapters instead of implementing intersection/CAD engines. Actual three concepts/all eight floors produce saved native sections, independently audited and AutoCAD-reopened DWGs and inspected A4 PDFs. Eight tests pass/one optional native test skips; actual native evidence is separate. Source cut area/below-window, saved mutation and output-path controls pass. See cad/CONCEPT_SECTIONS.md and evidence/document-intake/native-concept-sections.json. Official API: https://trimesh.org/trimesh.intersections.html .

Unified section integration composes the existing tested mesh-section/native-CAD adapters and source inheritance; no new dependency. Exact regenerated IFC, settings/module/runtime pins and no-DXF-only release are exercised. Actual sixteen-pass/fourteen-pending public run delivers eight native sheets with image identity to reviewed finals; nineteen targeted tests pass. See cad/CONCEPT_SECTIONS.md and evidence/document-intake/native-section-workflow.json.

Equivalent-round duct friction: bsa.duct_equivalent reuses pinned fluids 1.3.1 (MIT) Colebrook instead of implementing a friction solver. Thin SI conversion follows ASHRAE 2021 Fundamentals ch21 Eq25/Table3; actual rectangular velocity is retained separately for velocity criteria and fitting losses. Three tests execute published rounded diameter points, independent Colebrook residual and unsupported-input rejection. No new dependency. This callable is not yet a source-bound workflow or complete duct sizing/drawing acceptance. Source: https://handbook.ashrae.org/Handbooks/F21/SI/F21_Ch21/F21_Ch21_si.aspx .

Equivalent-round section screening now retains every supplied size and its velocity/friction/aspect failures, ranks feasible sizes by area/perimeter, and returns no selection when none qualifies. Existing rectangular_design remains the hydraulic-diameter network optimiser; this new section callable uses the already tested equivalent-round adapter and does not replace network/geometry or provenance gates. Four tests pass including rejection/no-feasible and duplicate-ID controls. Full workflow and assignment integration pending.

Terminal throw lookup: inspected installed fluids 1.3.1 numerics.interp (MIT); it clamps out-of-range inputs and assumes sorted finite data. bsa.terminal_throw adds explicit finite/ordering/range guards and maximum/minimum lookup with bracketing row indices, preserving unsupported points rather than clamping. Piecewise-linear throw interpolation is a declared approximation, not manufacturer certification or ADPI prediction. Three tests pass for endpoint/interior, both out-of-range directions and invalid input. Source-bound workflow/catalogue applicability and ADPI acceptance remain pending.

Terminal lookup CLI now adds reviewed-JSON hash binding, unchanged-input checks, separate new outputs and explicit out-of-range exit 2. Reuses the same pinned engine; no new dependency. Seven terminal tests and ten related duct/label tests pass. Actual private 80-terminal, four-direction, maximum/minimum execution completes 640 bounded lookups; original-document transcription, characteristic-length applicability and ADPI acceptance remain separate reviews. See air/TERMINAL_THROW.md. This CLI is not yet a registered full assignment workflow.

Terminal lookup is now registered as workflow kind terminal_throw using the existing executor, input inventory and dependency gates. Catalogue changes invalidate run integrity; out-of-range lookups fail and block dependent tasks. Eighteen terminal/workflow tests pass. Actual private execution adds one passing lookup to the original fourteen pending interpretation tasks, retaining the complete brief. No new upstream engine or dependency; full assignment automation and ADPI acceptance remain incomplete.

Equivalent-round batch schedules reuse bsa.duct_equivalent and pinned fluids 1.3.1 (MIT); no new engine or dependency. Explicit air/section/limit inputs produce hashed JSON and unit-labelled CSV, preserving failed criteria. Seven batch/physics tests and actual private 47-section execution pass. This is supplied-section recalculation, not network sizing or full workflow acceptance. See air/DUCT_SCHEDULE.md.

Registered duct_schedule reuses the unified executor and source/dependency gates. Actual combined private plan executes terminal lookup and 47-section schedule, while eight work packages remain pending. Twenty-six focused tests pass, including exceeded-limit downstream blocking and changed-source integrity. No new engine or dependency. Complete source applicability, network/geometry binding and assignment acceptance remain unresolved.

Service-area allocation reuses installed Shapely 2.2.0 / GEOS 3.14.1 ordered voronoi_polygons, intersection and union_all; no Voronoi engine reimplementation or new dependency. Existing Shapely/GEOS notices remain applicable. bsa.service_areas.allocate accepts planar-metre GeoJSON boundary, terminal IDs/centres and separately supplied load area. It validates coverage, overlap and identity, and retains geometric versus allocated area. Three tests cover analytical asymmetric split, concavity/column exclusion and invalid centres. Three actual private 80-terminal variants replay and match prior trial allocations. This nearest-centre partition is a design assumption, not measured air coverage, spatial heat-load modelling or ADPI length. API reviewed: https://shapely.readthedocs.io/en/2.2.0/reference/shapely.voronoi_polygons.html .

HK flexible connection length reuses the existing generic prescriptive-maximum rule engine and workflow dependency gates; no new engine/dependency. Official FSD 2/2023 PDF was fetched and hash-matched; selected clause 7.2 is separately scoped. Actual source-backed synthetic boundary/exceedance/missing-length controls execute. The actual private candidate stays pending; isolated downstream gate control also blocks. No installed-length or whole-HVAC compliance is inferred from planar routing. See air/HK_FLEX_LENGTH.md.

Rule-of-thumb air load input gap: inspected existing circulation_duty, whose validator is explicitly water-loop/EPANET bound, so it is not reused as an air-system solver. bsa.air_load.calculate adds only classified SI input checking and elementary total-load/sensible-fraction/constant-property heat balance; no new engine/dependency. Every quantity retains source and given/measured/assumed/secondary-transcription status. Three tests check independent energy balance, units/input rejection and overflow; actual private replay reproduces total thermal cooling and supply flow while room sensible-load and design acceptance remain false. Detailed load simulation stays with existing building-energy tools. Workflow/geometry-source binding remains pending.

Air allocation composition reuses air_load and Shapely-backed service_areas, with no new engine/dependency. Eight focused tests include analytical layout-change propagation and conservation. Actual three-variant replay reconciles 240 terminal flows. Uniform allowance, nearest-centre partition and source applicability remain explicit assumptions; no inferred ADPI length or full design approval. See air/AIR_ALLOCATION.md.

Air allocation now has a source-bound CLI with separate geometry hash, input classification retention and new-output protection. Nine focused tests and actual private 80-terminal execution pass; no new engine/dependency. Saved-source correspondence, downstream inherited flows and full workflow acceptance remain separate work.

Unified air allocation and inherited terminal lookup reuse the existing source-bound executor, classified heat balance, Shapely allocation and fluids interpolation. No new dependency or engine. 42 focused tests and actual private 80-terminal / 640-case inherited execution pass; producer mutation, failed allocation, replacement turndown, identity and source-integrity controls execute. VAV/tree flow binding, sizing/drawing regeneration and full design acceptance remain pending. See air/AIR_ALLOCATION.md.

Terminal-to-tree flow gap: inspected bsa.network.validate/_calculate and rectangular_design. Their pressure-network contracts require physical/fluid/supply quantities unavailable to a pure identity binding, so no fabricated pressures or lengths were injected. Added only directed-tree membership/conservation glue in air_tree_flow, retaining pinned fluids 1.3.1 equivalent-round calculations in duct_schedule. No new engine/dependency. 45 focused tests and actual private 80-terminal/20-leaf/47-section inherited execution pass. This is declared prescribed-flow aggregation, not physical-network validation, sizing optimisation or fan selection. See air/AIR_ALLOCATION.md.

Unified candidate duct sizing reuses the already tested duct_equivalent.select_sizes / pinned fluids 1.3.1 (MIT), not a new optimiser or network engine. Inspected existing rectangular_design separately: its hydraulic-diameter pressure-network contract differs from this course equivalent-round section screen. Added only source/choice/result/CSV integration, retaining all rejected candidates and no-feasible failures. 52 focused tests and actual private 47 x 357 candidate run pass; selected sizes match the prior native-reconciled candidate. Native regeneration and full design/coordination remain pending. See air/DUCT_SCHEDULE.md.

Single-line schedule update gap: inspected native_cad.convert (only CIRCLE/TEXT overlays, unsuitable for preserving the full supplied floor plan), cad_intake.export_dwg and existing private native scripts. Selected existing ezdxf 1.4.5 (MIT) entity/tag access plus guarded AutoCAD/Core Console and read-only reopen instead of another CAD engine. duct_sheet adds explicit source/centreline/TEXT bindings and saved-DXF correspondence. 53 focused tests pass; actual private 47-row/235-cell update reaches independently reopened DWG, 624-entity effective-attribute/vertex comparison and inspected PDF. This is fixed-centreline single-line schedule updating, not physical geometry or full acceptance. See cad/DUCT_SHEET.md.

Unified duct-sheet preparation reuses the existing duct_sheet/ezdxf adapter and workflow dependency/integrity checks, with no new engine or dependency. Exact producer hash inheritance avoids manually copied calculation results. 54 focused tests and an actual full-brief four-stage private run pass; changed/missing/failed producer and replacement inputs remain blocked. DXF preparation is separate from native/plot acceptance. See cad/DUCT_SHEET.md.

Repeatable native duct-sheet adapter composes existing guarded native_cad.execute, cad_intake.export_dwg and cad_sheet.plot/pdf_lines, using installed AutoCAD and pinned ezdxf/pypdf. cad_sheet gains enumerated A1 alongside A4; no new engine/dependency or arbitrary plot script input. Actual 624-entity native correspondence, 1:100 physical reference and inspected A1 PDF execute. 55 HVAC plus two CAD-sheet tests pass. Base semantics, nested blocks/XDATA and full engineering acceptance remain outside the explicit generated-layer comparison. See cad/DUCT_SHEET.md.

Unified native duct sheets reuse the just-executed native adapter and existing runtime/source integrity, with exact inherited DXF pins. No new engine/dependency. Actual private five-stage full-brief run produces freshly reopened DWG and inspected A1 PDF, while unresolved requirements remain pending. 55 focused tests pass with missing runtime, changed producer and failed upstream controls. See cad/DUCT_SHEET.md.

Calculation/drawing graph correspondence fixes a real binding gap using existing air_tree_flow membership and ezdxf line geometry; no new engine/dependency. Inherited result sections retain endpoints, and duct_sheet checks endpoint pairs plus consistent shared-node positions. 56 tests and actual 47-segment/48-node native replay pass; same-ID wrong connection and disconnected shared-node controls reject. This remains centreline graph evidence, not physical joint/3D acceptance. See cad/DUCT_SHEET.md.

Workflow-bound HVAC reporting reuses workflow.verify, existing structured calculation artifacts and Python html escaping; no new template engine/dependency. Existing private ReportLab rendering remains separate, rather than claimed as a generic PDF integration. 57 focused tests and an actual 320-direction/20-group/47-section/34-requirement HTML export execute. Full narrative/PDF and engineering acceptance remain pending. See air/HVAC_REPORT.md.

HVAC PDF export reuses ReportLab 4.4.9 (BSD) and pypdf 7.0.0, promoting the previously exercised private layout approach into a bounded generated-report renderer. Installed dependencies Pillow 13.0.0 and charset-normalizer 3.5.2 are pinned; wheel licenses retained under adapters/reporting. Actual synthetic export and private 22-page/387-numeric-row/34-requirement export execute. Orphan headings in the first render were fixed, and all corrected pages visually inspected. Caller font is hashed and not redistributed. Full narrative and engineering acceptance remain separate. See air/HVAC_REPORT.md.

Saved terminal-connection gap: reuse pinned ezdxf 1.4.5, cad_intake unit conversion and air_tree_flow identity/membership validation. Existing rigid duct_sheet checks do not bind leaf symbols or flexible lines, so a read-only thin matcher now reconciles scoped planar symbols/lines to the declared tree. No new geometry engine or dependency. Five controls and actual native-export inspection pass for 80 terminals, 20 groups and 47 rigid sections. Actual installation ports/length, annotations, 3D and rules remain pending. See cad/AIR_TERMINAL_DRAWING.md.

Terminal review source inheritance now reuses workflow.verify/local_path and the existing declared dependency chain. A thin post-run CLI resolves native export, allocation, project and binding without user-supplied replacements. Actual review and wrong-plan/task/output controls pass. No new engine or dependency; package/task registration and full physical acceptance remain pending.

HVAC package terminal review reuses the inherited read-only checker with explicit hash-pinned layer/task settings. No new upstream engine or dependency. Actual fresh native package succeeds within scope, missing-AutoCAD control retains an incomplete package, and six focused tests pass. Physical and full engineering acceptance remain separate.

Independent HVAC example reuses all existing allocation/lookup/sizing/sheet/native/package adapters and pinned upstream components. The input builder creates independent synthetic data with no private coursework source. Actual native four-terminal package, independent heat/area arithmetic, preserved pending acceptance and visual review execute; no new engine or dependency. See ../examples/hvac-package/README.md.

Primary-source allocation provenance reuses existing SHA256/input-inventory checks,
adding optional document references rather than a document engine. Actual retrieved
private Canvas lecture is pinned in fresh allocation/workflow evidence; no course PDF
is committed. Changed-source controls and unchanged-calculation replay pass. No new
dependency; engineering/source interpretation remains separate.

ADPI interval applicability gap: existing terminal_throw/fluids already computes
bounded T/L but intentionally has no criterion verdict. Add only source/declaration
and interval screening; no comfort model, interpolation engine or dependency is
reimplemented. Five controls and actual 640-case pending study execute. Exact source
interpretation remains external evidence; ADPI prediction/full acceptance stays false.

Source-pinned ADPI review reuses workflow.verify, existing artifact identities and
SHA256 handling with the previous screen API. The thin post-run CLI inherits lookup
data rather than accepting a replacement study. Actual 640-case pending execution,
changed-source rejection and five screen tests pass. No new engine or dependency;
source transcription and engineering applicability remain independent evidence.

HVAC scenario comparison reuses workflow.verify and existing allocation/schedule
artifacts; no solver, sizing engine or dependency is added. Thin identity/requirement
checks retain failed candidates and changed inputs. Actual temperature comparison
and an independently executed synthetic pair with stale-artifact control pass.
Comparison does not select a design or resolve source applicability.

Blank-page intake gap: reuse pinned pypdf content-stream/annotation inspection.
No OCR/vision engine or dependency added. Only structurally empty unannotated pages
become review issues; non-text graphics and wholly empty briefs remain blocked.
Actual five-page coursework intake and 22 focused tests (one optional OCR skip)
verify the distinction without inventing source passages.

Domestic fixture-demand gap: inspect USEPA/PPMtools at commit
1c846f072e2d94a6aa1c667d7cc7da1cfb8778b9 (MIT), discovered through the EPA
premise-plumbing page. Static code/README inspection shows stochastic household
usage and water-quality analysis built on WNTR/EPANET, not an implemented IOP
loading/discharge-unit design method for the current task. Retain as a research
candidate; no import, simulation, dependency installation or production integration
claimed. Source/license hashes and decision are in adapters/ppmtools/research.json.
Existing BSA water solvers remain the downstream engine candidates; exact course
method and source tables must be acquired before demand conversion is implemented.

Identical-appliance demand probability gap: prefer existing SciPy1.18.1
scipy.stats.binom (Boost-backed) over a new probability implementation. Official
API and private course model definitions inspected; actual minimum-integer tail
calculation agrees with independent binomial summation. Classroom continuous
approximation is retained as a distinct method. Production adapter, mixed-fixture
IOP conversion and building applicability remain pending. See water/PLUMBING_DEMAND.md.

Identical-appliance API now wraps pinned SciPy1.18.1 binom.isf/sf with explicit
probability/flow/count/basis and minimal-tail checks. Four independent/boundary/input
controls pass; no probability engine is rebuilt. Scoped mathematical output does not
accept source declarations, mixed units or engineering minimum capacity. SciPy and
NumPy are pinned in the demand optional dependency; existing license attribution
extended. See water/PLUMBING_DEMAND.md.

Source-bound appliance study composes the existing binomial API and SHA256/source
classification conventions, adding no engine or dependency. Actual pinned course
example, unknown-model no-calculation branch and mutated-source rejection execute.
CLI help and four numerical tests pass; project applicability/real surveys remain
unverified. See water/PLUMBING_DEMAND.md.

Drainage DU arithmetic gap: reuse standard math.fsum/sqrt alongside existing demand
contracts; the actual classroom source provides the selected relation. No solver,
fixture table or pipe-capacity engine is rebuilt. Actual source-example arithmetic
and five probability/DU tests pass. Connected fixtures and frequency factor stay
explicit; complete drainage demand and statutory applicability remain pending.

Source-bound DU study reuses existing wastewater arithmetic and the shared
plumbing reference-pinning helper. Actual lecture-source execution and unknown/
changed-source controls pass; original binomial wrapper rechecked. No engine or
dependency added. Workflow registration, real building inventory and complete
drainage acceptance remain pending. See water/PLUMBING_DEMAND.md.

Demand workflow registration reuses both existing source-bound studies, generic
executor/reference inventory and dependency gates; no new engine or dependency.
Actual private two-method execution and six focused tests pass while full coursework
review remains pending. Unknown/rejected scope blocks downstream work and source
changes invalidate recorded integrity. See water/PLUMBING_DEMAND.md.

APP-164 floor-selection gap: the existing generic regulations engine supports
maximum metrics but cannot derive floor bands or authenticate connection topology.
Reuse its future conformity gate rather than add a second engine. A small pure
planning helper now selects only 2(d)/(e) relative floor offsets from reviewed
scope/count facts; no solver/library is needed. Four boundary/missing-evidence
tests and six existing demand/workflow tests pass. Official source attribution
and its pinned hash remain in docs/evidence/hk-drainage-source.json. Route checks,
rule-pack integration and full statutory acceptance remain pending.

Declared APP-164 connection review reuses the floor selector and existing pinned
reference helper; no hydraulic/CAD engine or dependency is rebuilt. Existing
regulations maximum metrics alone cannot verify per-floor conjunctions or unknown
inventory. The thin review explicitly checks only supplied single-stack fixture
facts. Four added tests and actual source-pinned positive/fail/pending/hash-rejection
cases execute; saved geometry binding and workflow gates remain unimplemented.

Drainage workflow registration now reuses the existing executor, immutable source
inventory and requires_pass gating. No new engine/dependency is added. Sixteen
related tests and an official-PDF-bound synthetic three-case workflow execute;
blocked downstream computation and stale-reference detection are covered. Saved
geometry and same-inventory DU correspondence remain separate gaps.

Same-inventory stack DU binding now reuses the original connection review,
reference-pinning helper and existing discharge_units arithmetic. No upstream
hydraulic/geometry engine is rebuilt or dependency added. Exact individual IDs
prevent a replacement aggregate count; explicit full-stack completeness remains
required separately from the restricted-floor survey. Five added tests and actual
official-source-bound synthetic calculated/pending/fail cases execute. Inherited
workflow registration, model geometry and full drainage sizing remain pending.

Inherited stack-demand workflow now reuses the existing connection producer,
standalone binding and workflow dependency/integrity machinery. No engine or
dependency is added. Twenty-two related tests and official-source-bound synthetic
six-task execution verify fresh-review correspondence, blocked/unknown inventory
and rejected replacements. CAD/IFC correspondence and full sanitary sizing remain
unimplemented rather than being inferred from a source-facts pass.

Repeatable drainage demonstration reuses the existing workflow/diagnosis/integrity
and same-inventory demand adapters, following the existing plumbing-demo pattern.
No engine/dependency or private assignment source is copied. The public runner
executed official-source-bound positive/upper-route-unknown/prohibited scenarios,
independent5DU/flow checks and wrong-source pre-output rejection. Artifact hashes
were read back. This is synthetic integration evidence only; geometry, real
surveys and full engineering acceptance remain pending.

Water runtime diagnosis reuses the existing isolated energy probe helper rather
than adding a loader or replacing WNTR. Fresh pinned1.5.0 import and a real example
worker both report Application Control blocking _network_isolation before EPANET
execution. The public probe preserves raw evidence/version/timeout and does not
change policy. Full regression is still running; no green-suite claim is made.

Water policy recovery handoff reuses the existing workflow integrity/context and
dependency action queue. It exposes only explicit structured water failure records
corroborated by the recorded worker log, not a new cause-inference engine. Eleven
targeted tests and an actual source-example workflow verify root action evidence,
downstream blocking and rejected stale/unsupported labels. Full regression has
since finished with failures; see [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/REGRESSION_20261111.md). No solver or loader is
replaced, and the blocked environment remains unresolved.

Single-line flow direction gap: reuse pinned ezdxf1.4.5 LINE authoring, existing
tree flow/endpoints, source snapshot preservation and native ordered comparison.
No drawing/geometry engine or dependency is rebuilt. Optional explicit arrow
settings add only annotation and preserve reversed DXF orientation handling. Six
focused tests plus actual47-arrow native reopen/plot and80-terminal recheck execute.
This does not add finite duct geometry, routing or installation acceptance.

Nominal-width plan screening gap: reuse pinned Shapely2.2.0 Polygon/LineString
buffer/intersection/distance and ezdxf1.4.5 source outline inventory. Existing IFC
solid clash remains the path for represented3D materials; no replacement clash
engine is built. The thin adapter verifies supplied planar source geometry and
nominal section dimensions, preserving open-outline/coverage gaps. Eight focused
tests and actual376 source-bound pairs execute; no3D/insulation/fitting acceptance.

Inherited planar review reuses full workflow integrity, native sheet/schedule
lineage and the existing footprint inspector. HVAC package orchestration adds the
same review as an optional stage rather than a second clearance engine. Fifteen
related tests plus an actual five-stage private package verify source/coverage
retention,376 pairs,22-page render correspondence and complete artifact hashes.
Replacement inputs reject; the limited clear projection never releases full design.

Finite fitting reuse follow-up: installed IfcOpenShell0.8.5 transition/bend helpers
were source-inspected and the transition executed/saved/native-reopened for solid
and hollow-profile synthetic inputs. Both yield the same filled outer envelope,
not wall material or automatic ports; independent volume/mesh evidence is retained.
OpenMEP Revit fitting source and license/README are pinned at commit
b172d526b91bdf818f602dfecbc92a3d77be9645; it requires Revit/Dynamo document/transaction
services and is not installed/executed. Prefer upstream shape machinery plus thin
wall/port QA glue; no new engine, dependency, loader or production claim. See
air/MEP_FITTING_REUSE.md and adapters/openmep/research.json.

Transition cavity research now reuses upstream transition/faceted-BREP APIs and
native IFC Boolean DIFFERENCE, plus existing circular_geometry closed-wall and
cad_ifc/Manifold mass/bore checks. No mesh generator, Boolean engine or dependency
is rebuilt. Actual saved schema/EXPRESS, analytic material volume, connected
through-bore topology and filled-envelope negative control pass for a synthetic
centred section-plane-offset model. Constant sheet-normal thickness, ports,
products, pressure and actual project assembly remain unverified; see the public
section-offset-wall probe evidence in air/MEP_FITTING_REUSE.md.

Transition assembly research composes the existing wall probe, rectangular duct
author/verify, upstream system port/connect APIs and existing Manifold material
checks. No fitting kernel or dependency is rebuilt. Actual saved three-component,
six-port/two-interface system passes schema, source frame/body, connected material
volume and centre-bore checks. Independent saved port/straight-solid/transition
shift controls reject. This is a synthetic local assembly, with sheet-normal
thickness, products, pressure, arbitrary junctions and project integration pending.

Rectangular junction gap: ShapeBuilder inventory and pinned OpenMEP review did not
establish an available general headless tee constructor. Reuse the circular-tee
pattern's upstream IFC extrusion/Boolean/system APIs, stable identity/rigid frame
helpers and accepted Manifold checks. The thin sharp equal-section adapter binds
source geometry, ports and independent prism volume; no engine/dependency or
upstream source body is rebuilt/vendored. Two native test methods cover two
dimension/frame cases and rejected mutations; a source fixture saves/reopens with
zero schema/EXPRESS issues. Variable sections, losses, products, assemblies and
workflow release remain pending. See air/RECTANGULAR_TEES.md.

Rectangular tee assembly extension reuses the already pinned IfcOpenShell0.8.5
rectangular hollow-profile author, system/connection/placement APIs, existing tee
UUID/frame/inspection helpers and Manifold3D3.5.4 union/material checks. The fitting
survey above still supplies the upstream gap evidence; no new engine or copied
upstream implementation is introduced. Explicit source lengths bind a local
four-component assembly. Two native geometry tests and workflow handoff tests
execute, including bidirectional/rigid cases and rejected saved mutations. Actual
same-model clash coverage executes with synthetic sourced contact regions.
Products, different-section takeoffs, losses and real installation remain pending.

Real HVAC fitting-gap assessment reuses the existing saved-DXF ancestry and
conserved tree/sizing contracts, pinned ezdxf1.4.5 reading/unit handling and Python
vector math. Existing IFC fitting/transition survey above addresses authoring;
the new review does not claim a new upstream engine or physical fitting creator.
Its original thin binding layer reconciles exact saved handles/endpoints, nominal
sections and flows into node requirements. No upstream implementation is copied.
Actual private native-sheet ancestry identifies differing-section tees and
multi-branch nodes that the equal-section fixture cannot cover. Geometric authoring,
products, end stations and loss data remain separate gaps.

Centred rectangular transition authoring now promotes the previously exercised
IfcOpenShell0.8.5 helper/BRep/Boolean/port APIs into a source-declared adapter.
Temporary profile holders and helper representations are removed. Manifold3D3.5.4
and existing native mesh checks verify positive closed wall material; independent
area-polynomial volume/moment and source corner/station/angle checks bind output.
No engine or upstream implementation is rebuilt/copied. The declared section-plane
offset is explicitly not constant sheet-normal thickness. Reduction, expansion
and crossed width/height change cases execute, with saved mutations and a real
failed upstream length blocking its workflow consumer. Products, joints, loss,
unequal-tee composition and actual project fitting placement remain pending.

Tee/transition composition now reuses the two verified source adapters plus the
already exercised IfcOpenShell0.8.5 project.append_asset and system/connect APIs
(also used by product_alignment). It imports saved native bodies and owned ports;
no new loft/Boolean engine or upstream implementation is copied. Whole-model
inventory checks surround component-scoped transition inspection. Manifold3D3.5.4
material union and independent component integrals verify source-local continuity.
Two/three-arm, directed/bidirectional, oblique and saved mutation cases execute.
Fresh saved-source plan-ray/size/extent binding executes for one actual private
local candidate with explicit study assumptions; it does not establish installed
space, joints, sheet-normal taper construction, pressure or full network acceptance.

Two-end straight-span authoring reuses source-bound fitting review, saved native
port frames and the existing IfcOpenShell0.8.5 rectangular_geometry.author/profile/
port APIs. Source section length minus both fitting reaches, plus independent
saved plane separation, binds the original thin adapter. Manifold3D3.5.4 checks
actual candidate/source-component material intersections. The upstream engines
and existing licenses/notices remain unchanged; no engine implementation is
copied. The output is a standalone boundary-port span, not a merged saved network
or inter-file logical connection. Installation/product/pressure acceptance remain
pending. See air/DUCT_FITTING_SPANS.md.

Saved local duct chains reuse the installed IfcOpenShell0.8.5 append_asset
implementation's owned-port/property/context copying and existing system APIs.
Its inspected inverse whitelist omits logical connections and groups, so the
adapter deliberately rebuilds the exact source links and one system after import.
Source geometry fingerprints, source-native cap frames and a directed placement
tree preserve native bodies without a new engine. The raw-port-offset numerical
failure was reproduced; actual cap-derived frames pass unchanged material volume/
topology checks. Manifold3D3.5.4 verifies21 material pairs and connected four-ended
wall topology. Official isolated IfcMCP0.9 summary actually reports duct classes;
the thin minimum-count contract now accepts those two classes, with executed
positive and shortage controls. Native geometry and inventory scopes remain
separate. See air/DUCT_FITTING_CHAINS.md and bim/IFCMCP_TRIAL.md.

Saved-chain flow/straight-friction analysis reuses the native source chain,
existing duct_equivalent adapter and pinned fluids1.3.1 Colebrook/Darcy API.
Installed fittings signatures and official documentation were inspected: conical
and Crane tee methods use pipe diameter inputs, so rectangular applicability is
not assumed through equivalent diameter substitution. Original glue reconciles
saved port/source flows and native cross-sections; no network/friction engine or
coefficient table is copied. The actual local case computes a separate saved
straight contribution and retains eight null fitting-path coefficients and a null
full pressure result. Method, product, pressure and regional scope remain explicit.
See air/DUCT_CHAIN_ANALYSIS.md; existing third-party licenses/notices remain applicable.

Further rectangular-loss research executed the hash-pinned MIT
[hvac-pressure0.1.1](https://pypi.org/project/hvac-pressure/0.1.1/) wheel through
scripts/probe_hvac_pressure.py. Public APIs return both tee paths, but out-of-range
angle/area queries silently clamp. Candidate metadata requires rounded tee
entrance r/Wb=1 and two-parallel-side transitions, unlike the current sharp tee
and two-dimension-changing tapers. Not adopted as a production dependency; no
upstream code/table or publisher PDF is redistributed. Probe/archive/module/license
hashes and executed observations are retained. See air/DUCT_CHAIN_ANALYSIS.md for
exact pin, reproduction, source/edition and applicability limits.

External fitting data studies now reuse pinned SciPy1.18.1
RegularGridInterpolator and existing saved-chain analysis/body fingerprints.
The thin adapter rejects bounds,blank support cells,changed documents/bodies and
wrong reference ports; signed actual-port pressure contributions remain scoped
pending studies. The official ASHRAE2021 page42 candidate does not cover the two
actual equal-section branch queries. MIT python-hvac commit
94247560a667905bfbf67e45a58965a58254fce8 was inspected as another candidate;
its sparse rectangular tee data and removed interp2d API prevent claiming a
current verified integration. No candidate code/tables or publisher PDF is
redistributed. See air/DUCT_FITTING_DATA.md for contracts and executed evidence.

Fitting-data recovery reuses existing saved-chain/body fingerprints,IfcOpenShell
property-set reading and workflow_status dependency grouping. It preserves full
source-plan requirement records and saved assumed-construction classifications
instead of building another requirements parser or inferring product data. Native
requests,source/model mutation controls and actual recovery grouping execute;
no upstream engine or licensed database is added. See air/DUCT_FITTING_DATA.md.

The official ASHRAE2021 sharp rectangular tee page42 explicitly cross-references
page38's main table. Selected source cells stay private;the existing pinned
SciPy adapter executes two actual main queries with native quantity conditions.
Existing IfcOpenShell world-placement APIs supply port-axis deflection;NumPy
cross/dot and atan2 avoid a new geometry engine. Body/flow references remain
source-bound,and source wall friction/interactions/installation stay unresolved.
No upstream coefficient database or engine implementation is copied. See
air/DUCT_FITTING_DATA.md and evidence/duct-main-loss-study.json.

Transition quantity binding reuses the verified IfcOpenShell0.8.5 centred BRep
authoring/inspection contract,NumPy ring data and existing source-chain checks.
It reads saved inner/outer stations,not another loft/mesh/pressure engine. Pinned
python-hvac ConvergingTransitionA9B API axes were inspected against actual native
quantities;three cases exceed candidate length-ratio support and one is bounded,
without an engine run or coefficient/physical applicability claim. Official
ASHRAE shape-conversion diagrams are not treated as these rectangular bodies.
No new dependency or upstream implementation/database is copied. See
air/DUCT_FITTING_DATA.md and evidence/duct-transition-quantities.json.

Transition source flow guards reuse the saved native transition classifier and
existing bounded SciPy table adapter. They compare explicit source coverage with
native contraction/expansion/mixed geometry before numeric interpolation,without
another flow or geometry engine. Native/reversed/mixed controls retain unknown
coefficients for missing or incompatible declarations. No new dependency or
coefficient database is introduced. See air/DUCT_FITTING_DATA.md.

Whole source-tree studies reuse delivery.context,duct_junction_review saved-native
LINE/source correspondence and duct_equivalent with fluids1.3.1. Original adapter
glue enumerates declared paths and retains nominal centreline contributions;no
network/friction engine or alternate geometry is rebuilt. Physical fitting trims,
local losses and fan/boundary data are not inferred. Actual47-section/20-outlet
execution and source mutation/shared-branch controls run. No new dependency or
upstream implementation is copied. See air/DUCT_SYSTEM_PATHS.md.

HVAC packaging now calls the existing duct_system_paths postprocessor after the
new saved-native workflow;it does not recreate its graph/friction or source
checks. Package-level controls verify exact source handoff,omission,stage failure
and later source mutation without native/PDF mocks being treated as engineering
evidence. No new engine/dependency is added. See air/HVAC_PACKAGE.md.

Transition equal-angle screening reuses native saved-ring angle extraction and
the existing bounded SciPy table-condition checks. Official ASHRAE2021 page20
Fitting4-4 geometry was visually inspected;no publisher table is copied. The
absolute width/height angle difference permits explicit source conditions without
a replacement loss engine. Actual four-body quantities,synthetic positive and
negative controls and the saved-chain workflow execute. This does not infer
source conditions or make a published correlation physically applicable.

HVAC project configurations reuse workflow.validate_plan input discovery,existing
SHA256 provenance and hvac_package orchestration rather than adding another
workflow,requirements parser,solver or external CLI. Closed settings and explicit
host runtimes address omitted review flags without commands in document data.
Source/setting mutation and incomplete-inventory controls execute separately from
native evidence. No new engine,dependency or upstream implementation is copied.
See air/HVAC_PROJECT.md for the source-pinned replay contract.

Preliminary coursework reviews reuse existing planning_records,input blockers,
numerical producers,delivery template/audit and independent scalar arithmetic.
No new requirements parser,loss engine or simulation library is added. Readable
audit sections reuse Python html escaping and native HTML details elements;
source/evidence JSON and existing acceptance gates are unchanged. Actual source
review,scoped assertions and native package evidence remain distinct from tests
of review consistency. See workflow/COURSEWORK_SCOPE.md and workflow/DELIVERY_REVIEW.md.

Saved-schedule equation review reuses the pinned fluids1.3.1 producer and existing
delivery/junction native-source binding. Python math evaluates identities and
the stored Colebrook residual;no replacement numerical solver is built. Actual
classroom chart inspection finds zero native drawings and one raster image on
the chart page,so the pinned vector pdf2plot path cannot yield its curve readings.
The official ASHRAE chapter corroborates the equation family without substituting
its webpage for the original printed edition. Source conditions and graphical
readings stay separate. No new dependency or copied coefficient database.

Flexible-duct routing restrictions reuse the existing regulations count/maximum
evaluation pattern and source/edition/workflow gates. A thin adapter derives
counts from individual sourced assertions rather than another rules engine or
an unsupported CAD-based fire classifier. The official FSD2/2023 PDF was fetched,
hash matched and page14 visually checked. Existing source-native terminal review
stages only declared design-line identity;unknown boundary/attachment facts remain
pending. No external dependency or inferred product/installed metadata is added.

ADPI per-fact evidence reuses the existing source-pinned screen,package and
project inventory rather than a new classification/ADPI engine. A shared settings
reader binds supplemental document bytes and interpretation notes at all three
entry points. Source/mid-run/late-stage mutation checks execute;documents do not
set applicability facts. The course-specific mapping is retained separately from
other manufacturer/handbook taxonomies and unresolved physical conditions. No
new dependency or copied manufacturer catalogue is distributed.

ADPI report integration reuses settings_inputs and the existing adpi_screen
engine for exact replay,plus the established HTML/ReportLab4.4.9 report path.
It adds no ADPI prediction model or new document engine. Existing six numeric
tables retain their contracts;source-scoped paragraphs and source notes are
verified in extracted PDF text. Nested source rechecking strengthens standalone
rendering. Forged review/omitted paragraph/source-mutation controls are separate
from actual native drawing/report execution and visual evidence.

Work-plan CLI handoff reuses workflow_draft,plan_documents,validate_plan and the
existing reviewed decomposition transform. No parser,semantic classifier or new
CAD/BIM engine is introduced. A thin argparse interface exposes source coverage
templates and preservation of the original plan through a new output. Existing
pinned MIT public documents,source review and credited decomposition supply the
actual replay;no upstream material is recopied into distribution. See
workflow/WORK_PLAN_HANDOFF.md and its executed evidence.

Diffuser operating points reuse existing fluids1.3.1 piecewise-linear
interpolation,terminal_throw.evaluate and source/workflow binding. No new loss
solver or acoustic engine is built. Existing reviewed manufacturer performance
tables already contain Ps/NC;the original rendered page supplies separately
reviewed Pt columns and explicit NC conditions. The thin adapter preserves those
columns,source provenance and exact inherited flows. NC interpolation is not
implemented:published adjacent rows remain references only. No dependency or
manufacturer document/table is added to distribution. See air/TERMINAL_PERFORMANCE.md.

Terminal-performance packaging reuses the executed standalone adapter via its
shared settings_inputs reader and existing hvac_package/hvac_project stages.
No new engine or dependency is introduced. Complete document/table/method pins
enter replay configuration and late-stage checks;the index links the unchanged
standalone pressure/NC report. Native/report replay and mutation controls remain
distinct from product,acoustic,ADPI or full fan-pressure acceptance.

Declared diffuser-layout studies reuse existing air_allocation.prepare,
service_areas/ Shapely2.2.0 and terminal_throw.evaluate/fluids1.3.1. The actual gap
is comparing explicit layout choices against those already executed engines,
not another solver or CAD engine. Thin source-pinned orchestration adds planar
panel and cardinal-ray diagnostics;it does not implement a jet simulation or
automatic physical interpretation. No new upstream package or copied engine.
Actual three-layout comparison retains original sources and unselected results.
See air/AIR_LAYOUT_STUDY.md.

Planar terminal revision reuses existing ezdxf1.4.5 editing/serialization and
air_terminal_drawing.inspect,air_tree_flow.aggregate,duct_sheet.snapshot. The
gap is a source-bound copy update of existing panel/label/flex entities,not
another CAD engine or live MCP interface. A thin adapter retains original
rigid/VAV geometry and full entity snapshots,then feeds the existing native
AutoCAD workflow. No dependency or upstream implementation is added/copied.
Saved-DXF checks remain separate from fresh native reopening/plotting and full
physical/engineering acceptance. See air/TERMINAL_LAYOUT_REVISION.md.

Whole-source straight backbone uses existing duct_junction_review and
duct_system_paths source checks,then transforms selected source sections into
bim/rectangular_geometry inputs. Pinned IfcOpenShell0.8.5 authors/verifies native
hollow walls;official spatial.assign_container/root.remove_product APIs remove
the temporary internal envelope from final export. Existing clash/Manifold3D
checks expose retained untrimmed-node interference. No new geometry/kernel,
fitting solver or dependency is introduced. This source bridge is distinct from
the blocked FreeCAD/IfcMCP0.9 native geometry routes documented earlier,and does
not complete physical connections or actual installation. See air/DUCT_BACKBONE_IFC.md.

Finite-elbow source integration reuses duct_backbone_ifc.compile_model,
bim/rectangular_geometry/rectangular_elbow native bodies and official
IfcOpenShell spatial/port operations. Thin source-radius and two-end budget
logic fills the actual gap;there is no new bend kernel or inferred catalogue.
Existing raw clash checks retain remaining failures. Actual47-straight/8-bend
export and16 cap-matched IFC links execute;two specified-radius corners remain
blocked. No new dependency or copied upstream source. See air/DUCT_ELBOW_BACKBONE.md.

The first modular MOOSAS provider wraps the already executed upstream XML/GEO
exchange rather than rewriting it. Contract validation reuses installed
jsonschema4.26.0 (MIT),now pinned in the modules optional dependency. Own versioned
schemas and thin core/provider glue preserve source/face checks and host/runtime
isolation. Actual3-space and public2-space calls pass;disabled and MEP-only inputs
remain unavailable/failed with no payload. Upstream Apache-2.0 pin/attribution and
isolated dependency versions stay unchanged. This is not another engine,an
accepted ordinary IFC loader or proven component replacement. See platform/MODULES.md.

Spatial-provider substitution reuses the already pinned IfcOpenShell0.8.5
(LGPL-3.0-or-later),thermal_binding.extract and existing space_contacts helper.
The actual gap is a native provider adapter for the established common payload,
not a new geometry solver. A fixed subprocess keeps native imports outside the
core. No dependency/source vendoring is added. Actual two-project switching
matches full neutral payloads;both providers preserve failed zero-space inputs
and disabled states. Shared extraction means this is interoperability evidence,
not independent geometric corroboration. See platform/MODULES.md.

Workflow integration reuses workflow.execute/validate_plan/verify and existing
requires_pass gates rather than adding a second DAG scheduler. A thin module
bridge discovers hashed request sources and trusted method schemas;host CLI
selects compatible providers/runtimes. Existing module result verification runs
before later tasks and during workflow verification. No new dependency or solver
is added. Five actual native/MOOSAS scheduling scenarios retain independent
execution and pending engineering acceptance. See platform/MODULES.md.

Neutral-to-annual inheritance reuses thermal_binding.validate_contract,
thermal_geometry.boxes/adjacency and annual_energy.validate/run. The gap is a
source-verified geometry handoff into an already implemented analysis input,
not another thermal engine. Explicit mapping/orientation and non-geometric
template settings remain separate. No new package or upstream engine code is
added. Actual MOOSAS/native preparations produce the same3-space input;host
restrictions still prevent an actual inherited annual simulation. See platform/MODULES.md.

Selection-aware diagnosis/review reuses workflow_status.diagnose,
delivery.context/template/assess and modules.verify_result. The gap was binding
host provider overrides to source/method inputs,not another execution engine.
A thin canonical selection record and verified module-state adapter preserve
pending reviews and existing recovery-root grouping. No new dependency or
upstream source is added. Eight actual source-bound review paths and single-task
override regression controls execute;see platform/MODULES.md.

Author-to-spatial inheritance reuses workflow.IFC_ARTIFACTS,bim.run and the
existing module providers/thermal adapter. The gap is automatically binding a
new saved producer artifact into the versioned request,not another IFC importer
or authoring engine. Public plan/assets reuse attributed synthetic thermal-ifc
and annual-weather examples. No new dependency or copied engine is added.
Four actual authoring-to-input workflows execute;complete simulation/design
remains pending. See examples/modular/README.md.

Spatial lighting rule binding reuses regulations.evaluate,source_paths and
lighting_rules.office_check plus the existing pinned HK office LPD pack and
official EMSD source. The actual gap is inherited neutral-space area/identity,
not another rule engine or new legal thresholds. No new dependency,upstream
source copying or legal interpretation is introduced. Each sourced fixture-W
inventory and statutory-area/edition fact remains explicit. Six actual source-
pinned workflow cases execute with current geometry and replay checks;see
platform/MODULES.md and evidence/spatial-lighting-rules.json.

The native IFC authoring provider wraps the existing bsa.bim CLI and pinned
IfcOpenShell0.8.5 (LGPL-3.0-or-later) in an isolated subprocess. The gap is a common
model-artifact contract with saved-model/report hashes and provider-independent
downstream selection,not a new authoring engine. Existing circular/rectangular
geometry code and native reopen checks remain unchanged/pinned. No dependency
or upstream code is added/copied. Six actual authoring-to-consumer scenarios and
source/frame/disable controls execute. Only one authoring implementation is
verified;see platform/MODULES.md and examples/modular-authoring-plan.json.

Model-artifact drawing integration reuses the existing ifc_views saved-profile
reader,GUID/label checks,ifc_native guarded isolated Core Console save/reopen and
cad_sheet fixed-scale plotting. Common artifact resolution is a thin adapter;
no drawing/CAD engine or native dependency is rebuilt/copied. Existing pinned
IfcOpenShell,ezdxf and pypdf remain in use,with the installed licensed AutoCAD
2027 host. Actual three-DWG/three-page plotting and all rendered-page inspections
execute;centreline-only limitations and hydraulic/full design gaps remain.
See examples/modular-drawing-plan.json and platform/MODULES.md.

The rectangular air-budget module directly calls the existing rectangular_network
CLI/network budget with the already pinned fluids1.3.1 (Caleb Bell,MIT;installed
LICENSE.txt inspected). The gap is a typed analysis boundary and correct completed-
but-numerically-failed gating,not another solver or a substitute native simulation.
No package/source vendoring or new engine is added. Raw branch/node reports stay
available,common results are cross-checked,and independent native work continues
through pressure/velocity/invalid/disabled controls. See platform/MODULES.md and
evidence/modular-air-budget.json.

Saved-native budget binding reuses network_binding._prepare,
rectangular_binding.inspect_saved and rectangular_network.run instead of the
legacy combined runner that regenerates IFC. The gap is common-model/source
resolution and typed binding evidence,not another geometry or friction solver.
Existing fluids1.3.1 MIT and IfcOpenShell0.8.5 LGPL attribution/pins remain;no new
dependency or upstream source is copied. Six actual straight/bend/failure/disable
workflows and metadata/real-profile mismatch controls execute;see platform/MODULES.md.

Common-budget fan handoff reuses rectangular_fan_binding.verified_study/run,
rectangular_fan.solve/run and existing pump bisection/interpolation machinery.
The gap is explicit inherited input identity and source/result replay,not a new
fan solver,curve extraction or equipment selection engine. Optional network_input
artifact references replace filename guesses. No new dependency or upstream
source is copied. Seven actual workflows and legacy fan handoff/selection tests
execute;synthetic curves do not establish real product suitability. See platform/MODULES.md.

The steady-water module wraps the existing bsa.epanet CLI/worker and evaluate
routine,using pinned WNTR1.5.0/EPANET2.2 rather than adding another engine or
loader. Existing water-binding/circulation adapters remain unchanged;the gap is
typed graph output,raw-result replay and workflow gating. Installed WNTR's
LICENSE.md was inspected:Revised BSD,with existing separate EPANET/native notices
retained under third_party/licenses and THIRD_PARTY.md. No new dependency or
upstream implementation is copied. Six actual workflows and60 targeted test
invocations execute;native-model/jurisdiction consumers and full acceptance
remain unfinished. See platform/MODULES.md and evidence/modular-water-graph.json.

Saved-native water integration directly calls existing water_binding.run,
derive/reconcile,ifc_drawing.extract and the same EPANET worker/evaluator through
a fixed script. The actual gap is verified model-artifact resolution and common
binding/raw/result references,not another solver or geometry importer. Existing
WNTR1.5.0 Revised BSD,EPANET notices and IfcOpenShell0.8.5 LGPL-3.0-or-later
attribution remain under THIRD_PARTY.md;no dependency or copied engine is added.
Six actual native workflows and53 targeted invocations execute. Other native
fitting variants,HK handoff,product/physical acceptance remain unfinished.

Saved-water rule consumption reuses the existing epanet_pipe_regulations
quantity binding (extracted unchanged into prepare) and regulations.evaluate/
water_pipe_rules.check. No new friction engine,code threshold or dependency is
introduced. The consumer resolves verified common artifact refs,not provider
filenames,and preserves independent source/classification/edition assertions.
Four actual hash-pinned EMSD BEC2024 trials and11 targeted invocations execute.
Initial CLI/API evidence is retained above;workflow task/gate integration follows.

The existing module_water_rules consumer now also dispatches through the current
workflow scheduler. This adds exact parent/source identities,replayed status,
same-authoring drawing gates and retained missing/failed states,not another legal
or hydraulic engine. The public staging helper copies existing circulation inputs,
pack and verified cached official bytes. No dependency or upstream implementation
is added. Six actual workflow scenarios and85 targeted invocations execute;
typed common rule output and full engineering/jurisdiction acceptance remain pending.

Native-water drawing composition reuses ifc_views,ifc_native,cad_sheet and licensed
isolated AutoCAD2027;only source settings/staging/gates are added. Actual2DWG and
2-page output passes native/reference checks but fails actual visual review due
to straight leaders crossing other projections/leaders. The existing original
route_annotations.layout was checked against this exact gap:plan returns4pieces,
direct front input fails on zero-length end-on symbols. No replacement planner
or new upstream dependency is added;multiview adaptation remains unverified.
See evidence/water-rule-drawing-gates.json. Retain current engine/licence notices.

The visual fix uses a source-keyed tag/parameter-list convention instead of
claiming the finite-pipe planner supports end-on glyphs. Original bounded graphic
placement glue reuses route_annotations.expand and the existing ezdxf,IFC and
native save/reopen/plot pipeline. No dependency,engineering solver or upstream
implementation is added/copied. Saved-DXF tag identity and conservative graphic
box checks are verified;actual2DWG/2page output is separately inspected.14 targeted
invocations:13pass,1optional native skip. The full route_annotations planner remains
unintegrated into multiview end-on handling. See evidence/keyed-view-tags.json.

Characteristic-length trace gap: reuse existing pinned Shapely2.2.0 nearest-point and polygon-ring operations inside air_layout_study. Existing allocation/throw engines and lengths remain;add geometric hit/control provenance only. No new dependency or physical jet solver. Ten tests and actual three-layout/960-direction replay execute;topology does not verify wall semantics,installation or ADPI applicability. See air/AIR_LAYOUT_STUDY.md.

Common rule-output gap: reuse pinned jsonschema validation and existing regulation/water-pipe evaluators plus saved-native producer verification. A thin RuleAssessment projection preserves exact IDs,source editions/clauses and original status;no new rules engine,source pack or dependency. Fresh IFC/EPANET/official-source workflow executes;full acceptance and jurisdiction-provider replacement remain pending.

Registered rule-provider gap: wrap the existing module_water_rules consumer with the trusted modules registry,existing request/result validator and original rule replay. No new engine,dependency or rule interpretation. Official cache is an explicit repository-local host path. Fresh legacy/provider output equality and unavailable controls execute;workflow replacement and a second jurisdiction remain unfinished. See networks/RULE_PROVIDER.md.

Automatic rule dispatch gap: reuse existing module_water_rules task/dependency gates and registered provider runner. Optional trusted provider field materializes the exact upstream producer and keeps legacy plans unchanged. Existing verifier dispatches nested reports and delivery rechecks producer,basis,pack,source and disable identities. Actual enabled,disabled and failed-rule scenarios execute;no new engineering engine or jurisdiction pack.

Cross-project water scope conflict: reuse the existing verified producer binding/system GUID and pinned IfcOpenShell reader to inspect the actual selected system. Explicit domestic cold/hot labels reject the HVAC-only consumer before rule output. No new legal method or geometry engine. Independent native domestic ring hydraulics execute and wrong-scope rules reject;existing chilled-water positive control passes.

Spatial retained-evidence gap: reuse existing source-pinned native/MOOSAS audit records and common jsonschema validation. Project exact GUID,origin,size,area and contacts during result rereading;check original source/process correspondence. No new geometry kernel or simulation engine. Actual3space native/pinned-MOOSAS runs match and schema-valid common-payload substitutions reject. Retained projection consistency is not independent geometry extraction or authenticated execution.

Modular electrical gap: reuse existing engine.calculate and cli.run plus pinned ezdxf1.4.5,common request/result/jsonschema and workflow gates. No new electrical solver,ratings,physical model or rule defaults. Thin typed single-phase circuit adapter retains electrical kW/VA/current/voltage units and source replay. Actual1circuit/2circuit projects and pass/fail/disable gates execute;fault/native/jurisdiction acceptance remains pending. See power/MODULAR_ELECTRICAL.md.

Common electrical-to-rule gap: reuse electrical_paths.calculate_paths/bind_facts and existing regulations.evaluate/source_paths. Shared rule_assessment now projects both electrical and water scoped results without a new rule engine. Source replay must reproduce the inherited branch report before explicit radial feeders supply total-path metrics. Existing pack/official bytes unchanged;new numeric overrides reject. Actual pass/exceeded/unknown/missing controls execute. Initial consumer is CLI/API only;automatic provider/task gates remain unfinished.

Automatic common electrical rules gap: compose the existing module_electrical_rules consumer with workflow source discovery,dependency gates,coverage scheduling and delivery correspondence. No new numerical/rule engine. A public source-only builder records original hashes and omits only the computed metric from the standalone basis. Exact producer and declared topology/basis/pack/cache are rechecked before downstream work and at completion. Native/replacement release consumers remain unsupported and reject.

Native common-electrical handoff: reuse pinned ezdxf1.4.5 (MIT) and existing native_cad isolated AutoCAD converter/plotter, with proprietary installed AutoCAD2027. No new CAD kernel or numerical engine. Add strict source/DXF audit and exact passing-rule lineage. Actual initial coincident-source plot failed visual review; staged explicit schematic layout fixes it without changing electrical calculations. Independent DWG reopen and corrected PDF visual review execute; physical routes and complete electrical acceptance remain pending. See evidence/module-electrical-native.json.

Registered electrical rules: reuse existing module_electrical_rules plus the trusted modules runner and water_rules adapter pattern. No new engine or external dependency. Pin the same existing official bytes;execute direct/registered equality and unavailable/pending/fail controls. CLI/API boundary only;automatic registered workflow dispatch remains unfinished. See power/ELECTRICAL_RULE_PROVIDER.md.

Automatic registered electrical rules: reuse existing module runner,water-rule materialization pattern,electrical workflow gates and native_cad. No new third-party dependency/engine. Execute actual producer-to-registered-rule-to-DWG/PDF chain and four blocked controls. Reuse module_state diagnostics for registered water/electrical rules;no inferred physical repair. Source/disable/task identities remain verified. See evidence/electrical-rule-provider-workflow.json.

Rule host-selection gap: extend the existing workflow_modules trusted override configuration and method/source pinning to the two existing registered rule adapters. Reuse their consumers,materialization,disable gates and module diagnostics;no new regulation engine,dependency or jurisdiction. Actual unchanged-plan enabled/disabled trials execute across electrical and saved-native HVAC water. Cross-domain selections reject. A second provider for either capability remains unfinished. See evidence/rule-host-selection.json.

Common requirements gap: reuse existing workflow.validate_plan/plan_documents,documents.extract and pinned jsonschema4.26.0 through the trusted module runner. No new language/geometry/engineering engine. Inventory all source passages,declared obligations and unresolved inputs;verify complete source replay. Actual electrical/water/HVAC project inputs and fresh automatic project_start execute. Semantic interpretation and design binding remain unfinished. See workflow/REQUIREMENTS_MODULE.md.

Common requirements consumption: reuse existing source-replaying requirements provider and workflow/delivery input and requirement matrices. A thin host binding pins the exact plan/result and preserves blockers before existing domain execution;no new semantic/numerical engine. Actual electrical/native-water/HVAC project runs and CLI trial execute. Same-byte wrong-plan,unavailable inventory,acceptance rewrites and stripped binding reject. Semantic design-input generation remains unfinished. See evidence/requirements-workflow-binding.json.

Original terminal source gap: reuse terminal_throw and pinned fluids1.3.1 interpolation plus existing workflow input discovery/hash checks. Optional source_document binds the actual original manufacturer PDF without introducing a parser,solver or dependency. Actual9row source review/640independent Decimal case checks and native plot review execute in the separate coursework workspace. Source-byte identity is not graphical correctness or ADPI acceptance. See evidence/terminal-original-source.json.

Schedule correspondence review: reuse existing duct_sheet,duct_sheet_native,native reopen export and delivery review;independent Decimal formatting/velocity arithmetic reads the retained47section/235cell data and labels. No new solver,CAD engine or dependency. Actual project run and pixel-equal plot review execute in the coursework workspace. Conditional table presentation is distinct from unresolved sizing/friction/geometry/installation acceptance. See evidence/duct-schedule-native-review.json.

External equation-review gap: reuse existing duct_schedule_check and duct_junction_review,extending only their output guard to the existing explicit host workspace policy and pinning workspace.py. No new friction solver,chart extractor or dependency. Actual47section/16,779candidate audit executes in the coursework workspace;25related tests pass. Official ASHRAE2021source corroborates the equation family,but2013classroom raster readings/physical applicability remain unverified. See evidence/external-duct-equation-review.json.

Native-stub common analysis gap: reuse existing spatial_stub_friction native
source reader, network.friction_factor and pinned fluids1.3.1 (MIT), common
jsonschema contracts and workflow materialization/disable gates. No new solver
or dependency. Exact source/model correspondence is retained; numerical case
completion cannot clear physical-development, joint, fan or full acceptance.
See air/MODULAR_STUB_FRICTION.md for executed cases and remaining scope.

Straight-friction review visibility gap: reuse verified common friction payloads,
module verifier and workflow_status diagnosis. No new solver, dependency or
regulatory threshold. Project source-classified applicability/property/network
review requests separately from numerical execution failures. See
air/FRICTION_REVIEW_QUEUE.md for executed evidence and limitations.

Engineering-review presentation gap: reuse delivery.assess/render and verified
workflow_status requests, existing HTML escaping and source-bound review
records. No new calculation, geometry engine, dependency or regulatory method.
Preserve scoped reviewer assertions separately from engineering acceptance and
retain original failure gates. See workflow/DELIVERY_REVIEW.md.

Terminal physical-geometry gap: review official Krueger dimensional submittal
and manufacturer Revit archive before another authoring adapter. Reuse existing
IfcOpenShell/Revit paths where supported, not a new geometry kernel. Model index
expressly limits dimensional use; nominal neck, actual dimension A and clear
bore must stay distinct. Preserve proprietary attribution and local-only source
bytes. Add a generic assumed-bore request using the existing verified payload
review; no new solver or numerical substitution. See
air/TERMINAL_PRODUCT_GEOMETRY_SOURCES.md.

Saved RFA text-inspection gap: compare the native Revit inventory adapter
(currently blocked by documented host signing policy) with read-only compound
file inspection. Reuse pinned olefile0.47 and standard XML parsing for retained
PartAtom text only. No custom structured-storage parser, geometry kernel or
loader workaround. Preserve raw units and unverified default semantics. Native
geometry, formulas and connectors remain pending. See bim/RFA_METADATA.md.

Automatic terminal-count/position gap: reuse existing source-room balance,
spatial_terminal_revision, air_allocation/service_areas, Shapely2.2.0 clipped
interior points and fluids1.3.1 bounded catalogue calls. Existing study/factory
requires explicit manually authored centres; bounded grid enumeration adds
proposals while retaining original area/flow/product sources. No new geometry
engine, pressure solver or dependency. Existing DXF/native adapters produce the
selected schematic; plot-window revision remains explicit. See
air/AUTOMATIC_TERMINAL_SEARCH.md for executed evidence and remaining scope.

Automatic candidate-to-BIM gap: extend the existing verified candidate-plan
factory with explicit same-room template references; reuse existing IFC
envelope/inlet/stub authoring and inherited common-friction/coordination tasks.
No new engine or dependency. New placements retain old parameter values as
explicit design choices with original classifications separately pinned, not
as new measurements. Preserve complete source tasks/requirements and rerun
all downstream checks. See air/SPATIAL_TERMINAL_CANDIDATE_PLAN.md.

Single-command terminal iteration gap: reuse terminal search, verified full-plan
factory, bsa.source-requirements, workflow.execute and workflow_status.diagnose.
The existing project_start handles conservative raw-source handoff and
hvac_project repeats a configured package; neither performs this studied
terminal-to-BIM iteration. Add orchestration and exact new-plan inventory
rebinding, not another solver or dependency. No implicit geometry templates,
provider substitution or acceptance transfer. See air/TERMINAL_ITERATION.md.

Directed route-plane gap: retain the existing heading-state Dijkstra/heapq
search and fixed-bore pressure optimizer; add sourced endpoint constraints and
an explicit signed-cardinal local/world frame. Reuse existing IfcOpenShell
straight/quarter-elbow bodies, saved geometry reconciliation, elevation binding
and ezdxf projection. Existing signed-axis bodies already support these planes;
no new engine or dependency is needed. Preserve the pinned dependencies and
existing attribution/licenses. Legacy obstacle-height extrusion remains XY-only;
full volumetric obstacle extraction is not implemented by this extension.
See air/DIRECTED_ROUTE_PLANES.md for executed evidence and remaining limits.

Saved endpoint gap: existing product_alignment aligns one junction/connector
bundle; connector_ports derives bidirectional CAD anchors. Neither derives a
grid route from two saved open circular wall caps. Reuse pinned IfcOpenShell
get_ports/get_port_element/get_element_systems/get_local_placement utilities,
product_alignment.aligned_placement's proper-rigid guard, native hollow
extrusion parameters and route_optimize instead of adding a CAD or routing
engine. New route_ports only binds these boundaries and checks saved endpoint
correspondence. Existing IfcOpenShell/NumPy licenses and attribution remain
unchanged; no new dependency. See air/SOURCE_PORT_ROUTING.md for exact supported
sources and separate-IFC/physical-joint limitations.

Same-file port-route gap: existing duct_fitting_chain merges a rectangular tee/
transition/span tree with product-relative frames; its canonical cap and
rectangular roll contracts do not cover the circular searched route. Reuse its
native shape_hash/properties helpers, pinned IfcOpenShell project.append_asset,
shared reuse_identities, system.connect_port, system/spatial assignment and
saved schema validation. Add exact source-preservation and local-chain checks
rather than another BIM authoring engine. Read the installed upstream append
API's unit and name-reuse contracts; require metre IFC4 and disable name-only
reuse. Existing IfcOpenShell LGPL attribution/licensing remains unchanged; no
new dependency. See air/JOINED_ROUTE.md for executed limits, including logical-only
interfaces and unchanged original pressure boundaries.

Circular joined-material gap: retain existing IfcOpenShell mesh extraction,
circular wall/finite-elbow analytic volume specifications, solid_clash.from_mesh,
and pinned Manifold3D intersection/union. Existing duct_fitting_chain and
rectangular_tee_assembly already check material unions, independent volumes and
boundary-bore Euler topology; tee_geometry/product_ports already use cylindrical
bore probes. Reuse these engines and tests' physical counterexamples in a thin
local circular-chain QA adapter. Do not replace the raw clash/clearance policy,
repair models, infer joints or reinterpret probe success as full-bore/CFD or
installation acceptance. No new dependency; existing attribution/licenses apply.

Joined-chain pressure gap: existing ifc_network/network_binding reconcile
original per-body K stored in IFC; they cannot silently assign missing source-wall
or interface losses, nor move original pressure stations. Reuse the existing
network/fluids prescribed-flow calculator, circular specification and saved elbow
arc-length reader. Add an explicit source-classified boundary/roughness/loss
policy, derive the full local chain from saved directed ports, and retain a
per-body ledger. Do not write assumed K into the source IFC or call this a fan
operating point/ambient-gauge model. No new solver or dependency.

Full source-wall pressure stations also need both true native end caps, not only
the selected join port. Reuse the route_ports native extrusion/placement approach
and existing product_alignment proper-rigid guard in circular_native.straight_wall.
Reject a displaced free port even if its distance equals the extrusion depth,
and reject an outer boundary with an actual external peer. No coordinate repair,
extra component or new engine is inferred. Preserve matching compiler-generated
straight-only aggregate K once through its canonical body ledger.

Circular fan intersection gap: existing rectangular_fan already adapts bounded
pump._solve hooks to air-only total-pressure semantics, fixed terminal pressure,
minimum design-flow/velocity checks and no electrical-power inference. Its area
preparer is rectangular-specific. Reuse validate_curve, operating_network,
pump._solve and the existing circular network calculator with a circular
area/Reynolds preparer. Bind only the exact source-checked extended pressure
network; preserve inlet/common-reference/level-boundary assumptions and reject
static curves, fluid mismatch and out-of-domain brackets. No new solver or
dependency, and no real product/installation/stability certification inferred.

Circular catalogue gap: extract the existing rectangular fan ranking loop into
its shared screen(options, trusted_evaluator) function; both domains now call it.
Reuse existing catalogue validation, eligibility and preferred-unknown mechanical
rules. Reuse circular_fan's native source reconstruction through source_project
for both catalogue context and individual trials. Selected handoff reconstructs
all original candidates and exact source ranking, then reruns the selected curve
independently. No new numerical or ranking objective engine and no dependency.
The existing published mechanical-table/class gate remains active when supplied;
missing hardware/curve applicability is not converted into a product certificate.

Operating-airflow BIM gap: the official isolated IFC MCP metadata adapter is
verified for scoped pump text properties, not this selected air operating state.
Keep its runtime/contract unchanged. Reuse pinned IfcOpenShell0.8.5 pset.add_pset /
pset.edit_pset (documented explicit IFC value support), explicit IfcPropertySingleValue
units, existing source-preservation snapshots and saved schema checks. Reuse the
selected fan/source replay rather than copy a scalar or infer motor input. Add
separate calculated scenario properties; do not overwrite original design values,
author a pretend fan body or change whole-system flow on unrelated elements.
No new dependency or numerical engine.
# Shared project command entry

Gap: the installed bsa CLI omitted existing intake and reviewed engineering
handoff. Reuse project_start.start, engineering_handoff.run/verify and existing
workflow provider parsing rather than adding an agent framework, LLM service or
new engineering engine. No third-party code/dependency is added; upstream engines
retain their existing pins and attribution. Actual positive and disabled-provider
CLI execution is recorded in docs/evidence/project-cli.json.

Engineering interpretation preparation gap: reuse existing workflow.validate_plan,
engineering_handoff schema/generic-gap logic and shared CLI. The old work-review
template has a different contract; do not repurpose it or add another agent
framework. No external dependency/engine/code is added. Source-preserving blank
template rejection and actual replay evidence: docs/evidence/handoff-template.json.

Shared CLI MOOSAS host-runtime gap: reuse workflow.execute module_runtime and
existing isolated moosas.box-space-exchange provider, pinned MOOSAS
dbf4eb6ed955a1ba9d5052ed0e1d4a9f3411a66c (Apache-2.0), and its existing dependency
setup. No new engine/dependency or upstream code copied. Actual native/MOOSAS
spatial and thermal preparation match; disabled/unconfigured consumers block.
Both annual attempts fail host OpenStudio import before simulation. Evidence:
docs/evidence/shared-cli-moosas.json; retain this failure and upstream attribution.

Pump-curve recovery gap: existing circulation_pump_design is an EPANET thermal/
pipe-rule catalogue model, not the single-terminal free-flow pump/IFC/electrical
case. Reuse existing pump.solve/run (fluids1.3.1 pressure engine), full-plan
catalogue_iteration, requirements modules and pump_electrical.read_pump source
reconstruction. Extend the thin orchestrator with task-specific source-context/
report adapters, not a new pump solver or catalogue discovery service. Explicit
replacement curves retain sourced data and original targets. Actual positive/
insufficient coupled trials and26related tests are recorded in
docs/evidence/pump-curve-iteration.json. No dependency/upstream code/regulation
added; existing licenses/attribution apply.

Finite pump-catalogue automation gap: reuse rectangular_fan_selection.candidates
with an explicit trusted pump curve validator, its existing shared screen/ranking
loop, pump.solve/run and the source-preserving full-plan catalogue_iteration.
The separate EPANET circulation-pump model does not match this fixed-terminal
network; no engine rewrite, curve extrapolation or new search objective. No
external dependency or third-party code is added. Actual coupled eligible/
no-feasible trials and31tests: docs/evidence/pump-catalogue-iteration.json.
Manufacturer identity, motor/NPSH and complete engineering remain unresolved.

Pump electrical-aware ranking gap: reuse the exact pump_electrical operating
project projection via an extracted pure helper, existing engine.calculate
steady circuit checks and shared preference screen. Explicitly bind the original
downstream pump_electrical task rather than accepting new ratings/PF/projects.
Add a domain-neutral pending eligibility flag to the existing preference blocker;
missing wire-to-water efficiency is unknown, not assumed. No new solver, rating,
rule or third-party dependency. Actual positive/all-electrical-fail/preferred-
unknown coupled trials, final circuit correspondence and26tests are recorded in
docs/evidence/pump-electrical-catalogue.json. Existing motor/protection/NPSH/full
engineering limitations and upstream attribution remain.

MCP host-access gap: reuse installed official MCP Python SDK1.30.0 (MIT), pin the optional extra and retain its license. Official v1 server/client documentation and release were inspected; v2 exists but is not assumed compatible. Existing IFC/OpenStudio MCP clients do not expose this agent orchestration. Add a thin eight-tool stdio server over existing intake/engineering/verification APIs, fixed host roots/runtimes and an isolated JSON worker after an observed in-process SciPy import stall. No protocol/solver rewrite, native-policy change or new LLM service. Actual client execution, controls and22tests: docs/evidence/mcp-server.json.

MCP source-visual gap: reuse the existing Poppler pdftoppm call in ocr.py,
extract it into a shared renderer without OCR inference, and reuse existing
pypdf7.0.0/Pillow13.0.0 for source/page/image checks. Return standard SDK1.30.0
ImageContent plus metadata through the fixed worker. Installed Poppler26.07.0
help/version and actual executable hash are recorded; no renderer binary,
engine implementation or new OCR service copied. Actual protocol PNG bytes,
visual inspection and23passing/1optional-skipped tests: docs/evidence/mcp-source-page.json.

Visual-source handoff gap: reuse source_page receipts, documents extraction/check_review, workflow_draft, common requirements and engineering template. Automatic OCR sidecars require a machine confidence score; do not fabricate one for host visual transcription. Add an explicit confidence-free host sidecar using the legacy plan slot and retain every page/image/source locator and review gate. Keep system renderer runtime inside receipt replay, not project-source input inventory; existing module workspace rules stay unchanged. Actual11-tool protocol, common inventory and34passing/1optional-skipped tests: docs/evidence/visual-transcription.json. No vision/LLM/OCR engine or dependency added.

MCP input-reference gap: reuse installed Git2.56.0.windows.4 ls-tree/cat-file over immutable local commits plus the existing SDK resource interface. Remote GitHub retrieval would not identify the exact local reference revision; no Git object parser, search/vector service or new dependency is added. Limit to committed docs/contracts/examples/regulation text, retain commit/blob/SHA and separate reusable values from project facts. Actual MCP client obtains five inputs, source-verifies and executes four domains; six targeted tests cover revision/worktree/bounds. Evidence: docs/evidence/reference-library.json.

MCP cross-discipline iteration gap: reuse existing pump_catalogue_iteration.run/verify and its ready-failure/source/ranking/whole-graph gates through the fixed JSON worker. No new solver, objective or repair framework; use actual workflow diagnosis and committed input references, with host-only native runtimes. Actual MCP positive excludes electrical-ineligible curve and reruns eight tasks; no-eligible stops with original evidence intact. Seven targeted tests and exact records: docs/evidence/mcp-pump-recovery.json.

MCP artifact inspection gap: reuse delivery.context, workflow.verify, relative_file and the pinned SDK tool transport. A general filesystem MCP would omit requirement/source correspondence and expose unrecorded files; no new browser, audit engine, solver or dependency added. UTF-8/base64 returns exact bounded recorded bytes; engineering acceptance stays separate. See workflow/MCP_ARTIFACTS.md.

MCP delivery-review gap: reuse bsa.delivery.template/assess, existing source locators, fingerprints, dependency diagnosis and Boolean fact checks via the pinned SDK/fixed worker. A second review engine would duplicate existing gates; add no dependency and preserve all pending requirements and separate engineering acceptance. See workflow/MCP_DELIVERY.md.

Recorded-deliverable visual inspection gap: reuse source_page.run/Poppler and pinned SDK ImageContent, surrounded by existing source-bound delivery audit and workflow/artifact identity. Source-page rendering alone lacks recorded-run linkage. No PDF writer, renderer engine or dependency added. Fresh public native coupled workflow and real client delivery execute; observe actual PNG separately and retain manual/full-engineering gates. See workflow/MCP_ARTIFACTS.md.

Multi-step recovery gap: reuse existing pump_catalogue_iteration.run/verify, workflow_status ready-task diagnosis and source-bound delivery/requirements replay. A generic agent framework would not establish engineering readiness or prevent ungrounded parameter edits; add only a bounded declared-policy controller, no numerical engine or dependency. Each step re-diagnoses the whole graph; unknown/no-feasible data stops without approving review. See workflow/RECOVERY_CONTROLLER.md.

Mixed air/water recovery gap: dispatch existing circular-fan catalogue_iteration.run and catalogue_iteration_verify beside the existing pump handler. Reuse rectangular_fan_selection.mechanical_context for declared secondary source pins. Fan no-selection retains its actual revised failed replay; pump no-selection retains the original run. No solver, candidate parser, ranking engine or dependency added. Physical system coupling and real fan motor/product acceptance remain open. See workflow/RECOVERY_CONTROLLER.md.

Durable test-execution evidence gap: reuse Python standard-library unittest TestResult callbacks and subprocess wait/return code, with direct stdout/stderr log and existing source hashing. A new CI/test framework would not recover an unobserved local terminal result. No engine/dependency/copied upstream implementation added; preserve skips, subtest/class errors, source changes and incomplete worker state. See workflow/DURABLE_CHECKS.md.

IFC replay storage/performance gap: inspect installed IfcOpenShell0.8.5 geometry iterator/HDF5 cache and ShapeBuilder implementations. Profiling identifies schema/EXPRESS workload, so do not adopt a mesh cache as a substitute. Reuse triangulated_face_set for the existing all-triangle elbow mesh; enforce triangle length, preserve exact coordinates/indices, keep full native/schema checks and legacy read support. Actual matched-source comparison and full air workflow: bim/IFC_MESH_STORAGE.md.

AutoCAD-first priority imported from the user side conversation: source-review and pin dcc-mcp-autocad d2acd4859b5a724b6032bd3044684291972a26e2 and U-C4N/Autocad-MCP 6f6a538255ca9f885232e845ac32f10b4433fe3e, both inspected MIT licenses. No installation or native integration claimed. Core Console layout coverage is incomplete in the dcc inspection result; COM guards/dependency ranges still need isolated local tests. Same real DWG task, native reopen/plot/visual acceptance and private-workspace boundary govern adoption. See cad/AUTOCAD_PRIORITY.md and evidence/autocad-reuse-review.json.

Actual AutoCAD same-source trial: dcc-mcp-autocad d2acd4859b5a724b6032bd3044684291972a26e2 installed separately with core0.20.36/server0.20.53, but _core import is host-policy blocked before native calls. Select an independent unmodified U-C4N EzdxfBackend at 6f6a538255ca9f885232e845ac32f10b4433fe3e instead, around the existing trusted native export. No blocked DLL is loaded or security policy changed. Real DWG handle/type/layer and three-layout correspondence executes; native writing/plot acceptance remains open. See cad/AUTOCAD_SOURCE_PROVIDER.md.


AutoCAD schedule writing also reuses the exact MIT U-C4N backend above for bound
TEXT edits and arrow LINE creation. Existing calculation/native engines remain.
Actual same-task comparison, source preservation and native/visual results are
recorded in cad/AUTOCAD_SCHEDULE_PROVIDER.md and its aggregate evidence.


The task-chain writer bridge reuses autocad_schedule, its exact pinned MIT backend,
existing numerical replay and duct_sheet_native. Only source/producer binding and
selection glue are added. Actual full-plan/native/visual evidence is recorded in
cad/AUTOCAD_WORKFLOW_PROVIDER.md; no additional engine/dependency is introduced.


Supporting requirement evidence reuses the existing workflow/source inventory,
HTML links and delivery path/hash audit. The actual gap was related-artifact
discovery beside a broad primary requirement, not a missing engineering solver.
No new upstream dependency is needed; see workflow/SUPPORTING_REQUIREMENT_EVIDENCE.md.


Integrated HVAC replay uses the existing hvac_project/package, duct_system_paths,
junction/terminal/ADPI reviews and ReportLab report flow with the pinned upstream
writer. The gap was whole-package executed interoperability, not another engine.
Fresh native and full report visual evidence is recorded in air/INTEGRATED_HVAC_REPLAY.md.


MCP HVAC project access wraps existing hvac_project/package and source-bound
workflow checks through the already pinned official SDK1.30.0. Existing source
page PNG delivery is reused for package PDFs. Public SDK list_tools/call_tool
interfaces add strict top-level argument rejection without modifying upstream.
The gap is AI-client whole-package access, not an engineering solver.


Coupled elbow radius choices use existing source/native elbow compilation plus
SciPy1.18.1 optimize.milp (embedded HiGHS1.12.0), already installed/pinned through
the tee extra. Existing pump/tee catalogue glue does not solve both-end radius
constraints; a thin binary-choice adapter avoids rebuilding an optimizer. Official
SciPy MILP documentation was checked. Actual positive/infeasible/native/tamper
results and retained failed coordination are in air/ELBOW_RADIUS_SELECTION.md.


Source coordination diagnosis reuses existing radius/native replay, clash.inspect
and actual IFC port ownership plus source junction incidents. The actual gap is
a deduplicated source-node work list, not another collision/geometry engine.
The existing tee-transition composer is only a candidate building block for
unfinished nodes; no source-node authoring integration is claimed. See
bim/DUCT_COORDINATION_DIAGNOSIS.md for executed/negative evidence and retained failures.


Source tee compilation reuses the existing tee/centred-transition composer and
source fit assessor. The pinned ShapeBuilder MEP length helper was executed and
its one-dimension station convention did not match some explicit source inputs.
A separately declared source-station path uses official ShapeBuilder.faceted_brep,
not a replacement kernel; legacy mismatch rejection and independent material,
bore, geometry and schema checks remain. Both-end budget/source-ray glue fills
the actual gap. See air/SOURCE_TEE_CANDIDATES.md and air/RECTANGULAR_TRANSITIONS.md.

Source tee integration reuses the existing BIM author, rectangular native solid
checks, reference-storey export, IFC representation/property fingerprints and
the pinned official `project.append_asset` API already used by the local chain.
The actual gap is whole-source endpoint trimming and partial-network assembly;
the existing local-chain solver requires a single connected tree and cannot
represent the explicitly unfinished source nodes. The new adapter preserves
those disconnected obligations instead of forcing artificial links. No new
geometry engine or dependency is added. See air/SOURCE_TEE_NETWORK.md.

Four-arm junctions reuse pinned IfcOpenShell ShapeBuilder extrusions/Boolean API,
native mesh/Manifold checks, tee dimension/source/frame guards and centred
transition authoring. Official upstream junction discussion and geometry docs
were checked; these do not establish an executed ready-made cross integration.
The actual gap is the fourth source arm and native geometry/port/budget checks.
No new kernel or dependency is added. See air/SOURCE_CROSS_CANDIDATES.md.

Source cross network integration reuses the existing two-end source trim compiler,
native BIM/backbone checks, source shape/property/frame snapshots, saved network
inspector and official pinned IfcOpenShell asset/port APIs. The gap is combining
four-arm source identities with already authored tees without double-consuming
straight lengths or overwriting earlier tee trim provenance. No new engine or
dependency is needed. See air/SOURCE_CROSS_NETWORK.md for actual scope/evidence.

Adjacent source junctions do not fit the separate maximum-section core model.
Existing tee/cross composers cannot represent a continuous multi-outlet trunk.
Official IfcOpenShell BRep/Boolean documentation and junction discussion were
checked; the existing pinned ShapeBuilder/Boolean/port and Manifold APIs already
supply the needed engines. A thin compound station/side-takeoff adapter adds
explicit source binding and independent analytic volume/moment/topology checks;
no new geometry kernel or dependency is introduced. See air/COMPOUND_JUNCTION.md.

Compound network integration additionally reuses source_cross_network ancestry,
the native BIM/backbone checks, source_tee_network fingerprints/inspection and
official pinned asset/port APIs. The new glue explicitly accounts for absorbed
source sections, retained straight trims and full represented directed-tree
coverage. Existing separate-core failures and raw clearance remain; a new engine
or broad contact waiver is not required to author this construction revision.

Native interface contact studies reuse the existing IFC mesh/owned-port APIs,
clash.inspect and contact_clearance.prove outside-region implementation. The gap
is source-bound native annular cap recovery/material matching and explicit
nonvacuous-result reporting, not another proximity engine. Raw source policy and
failures remain unchanged; numerical masks are classified assumptions. Earlier
summary pair counts are corrected to IFC GUID identity, as documented in
bim/INTERFACE_CONTACTS.md; no dependency/kernel is added.

Complete represented source-network analysis reuses the original selected-schedule
handoff, duct_chain_analysis.boundary_paths, native material-cap recovery and
duct_equivalent with pinned MIT fluids 1.3.1 Colebrook/Darcy. Official fluids
friction documentation was checked. The actual gap is complete stable-port
source binding, independent downstream-demand accumulation and reconciliation
of the explicitly absorbed common source section. No solver is rebuilt; full
fitting/joint/boundary pressure remains unknown. See air/SOURCE_NETWORK_ANALYSIS.md.

Full-network fitting data reuses duct_fitting_data's pinned SciPy interpolation,
source/schema/sparse-cell/reference-port guards and transition quantity reader.
The gap is applying those existing capabilities to the complete source-bound
network and explicit external project, with canonical native profile dimensions
checked against independently extracted caps. The existing official 2021 source
pages 38/42 were visually rechecked; private cells/PDFs remain undistributed.
No new coefficient database/engine is adopted. See air/SOURCE_FITTING_DATA.md.

Rectangular bend queries reuse native IfcRevolvedAreaSolid/hollow-profile and
saved circular Axis reading plus the existing pinned SciPy table engine. The
actual gap is source radial-width/radius/normal-height and hydraulic-Reynolds
quantity binding, not another fitting solver. Official supplement page12 and
ASHRAE fluid-flow convention were checked; correction grids remain private.
No round-pipe diameter substitution, new engine or redistributed coefficient
database is added. See air/DUCT_ELBOW_QUANTITIES.md.

Transition family applicability reuses native transition quantities and the existing bounded fitting-table adapter; no new engine/dependency. ASHRAE2021 supplement pages19-20 were visually inspected; protected data remains private. See air/TRANSITION_FAMILY_CHECK.md.

The eight transition source queries reuse the exact family guards and pinned
SciPy1.18.1 bounded interpolator without a new engine. Protected ASHRAE2021
Fitting4-4 data stays private, with tentative contraction caveats. Native/source
replay, independent arithmetic and wrong-family null controls execute; see
air/TRANSITION_SOURCE_QUERIES.md.

Transition end-straight friction reuses duct_equivalent and installed MIT
Fluids1.3.1 Colebrook after native ring/port reconciliation. Official Fluids
conical-method documentation and ASHRAE/SMACNA product descriptions were checked;
no applicable unequal-angle rectangular CLI/MCP integration was established.
No new engine, dataset or product purchase. See air/TRANSITION_END_STRAIGHTS.md.

Native-network MCP access reuses existing source_network_analysis,
source_fitting_data, MCP SDK1.30.0 and isolated fixed-operation worker plumbing.
The actual gap was access to these newer adapters, not another solver or MCP
server. No new dependency, copied upstream implementation or native runtime.
See workflow/MCP_NATIVE_NETWORK.md for protocol and real-project evidence.

Fitting-request access reuses artifact_access.LIMIT, workspace/SHA rules and the
existing fixed MCP worker. The gap was bounded reads of newer standalone native
records, not another artifact engine. No new dependency or coefficient dataset.
Native ancestry inspection stays separate from saved-byte reads; see
workflow/MCP_FITTING_REQUESTS.md.

Complete native-network plan projection reuses source_network_analysis.verify,
IfcOpenShell tessellation, existing Shapely2.2.0/GEOS and ezdxf. Official union_all
precision behaviour was inspected. Existing rectangular_drawing requires a
different source device schema and limited profiles; this adapter covers the
actual saved compound network instead. Fixed numerical cleanup is independently
bounded; no new geometry engine/library or native acceptance is claimed.
See cad/SOURCE_NETWORK_DRAWING.md.

Native network contours extend existing ifc_native rather than adding another
DWG engine: cad_overlay already snapshots LWPOLYLINE and AutoCAD export preserves
it. Existing Shapely2.2.0 validates scoped polygon topology, and NumPy scalars are
normalized in this adapter before the unchanged numeric comparator. Real saved/
reopened/re-exported DWG and fixed-scale inspected PDF execute. Shared overlay
code, tolerances and historical source records remain unchanged. See
air/NATIVE_NETWORK_CONTOURS.md.

Composed source-network delivery reuses source_network_drawing, existing IFC
native save/reopen/export, cad_overlay snapshots, Shapely/IfcOpenShell and
cad_sheet PDF-vector reading. The gap was manual stage/layout handoff, not a
new drawing engine. Native-source contour reconstruction and model-reference
remeasurement execute independently of saved success flags. No new dependency,
source model change or publisher dataset. See air/SOURCE_NETWORK_DELIVERY.md.

Composed native-network MCP delivery reuses source_network_delivery and existing
network_analysis_access, fixed worker/host settings and PDF source-page rendering.
The access gap was AI-client invocation and artifact handoff, not a new solver,
CAD engine or runtime. Existing MCP SDK1.30.0 and dependency notices apply. No
new dependency or protected dataset. See workflow/MCP_SOURCE_NETWORK_DELIVERY.md.

Complete native parameter scheduling reuses verified source_fitting_data/native_case,
source-network calculations and IfcOpenShell model identity/properties. The existing
straight-profile schedule and circular-context view-tag helpers were checked;
compound fittings need a separate complete identity/port/path join, not a new
solver or a copied engine. Native source replay and independent arithmetic/HTML
checks execute. No new dependency or public coefficient database. See
air/SOURCE_NETWORK_SCHEDULE.md.

Finite network tag placement reuses view_tags, route_annotations, Shapely2.2.0
and the existing pinned SciPy/NumPy/HiGHS runtime and notices. Existing circular
context labels cannot cover compound projected bodies; this thin adapter adds
actual polygon/exposed-boundary candidates and finite binary selection. No new
engine or dependency. Actual102-tag selection, independent saved/graphic audits
and three tests execute; native/source/engineering acceptance remains pending.
See air/SOURCE_NETWORK_TAGS.md.

Native tag review reuses ifc_native save/reopen/geometry checks, cad_sheet PDF
vector measurements and the original schedule/delivery ancestry verifiers.
The gap is complete tagged-source/native binding, not a new CAD engine. Actual
AutoCAD execution and inspected PDF are retained privately; ten scoped tests
pass, including rehashed native geometry rejection. Existing dependency
licenses/attribution remain unchanged. See air/SOURCE_NETWORK_TAGS.md.

Composed tag delivery reuses source_network_tags, ifc_native and
source_network_tag_review without changing their engines or source contracts.
The gap is manual orchestration of already-tested finite placement/native/review
stages. Existing SciPy/HiGHS, Shapely, ezdxf and AutoCAD runtime attribution/pins
apply; no new dependency. See air/SOURCE_NETWORK_TAG_PIPELINE.md.

Tagged native MCP delivery reuses source_network_tag_pipeline, fixed mcp_worker
operations, existing host path/runtime guards and source-page rendering. The
gap is AI-client orchestration and artifact handoff, not a new engine. Existing
pinned MCP SDK1.30.0 and CAD/scientific dependency notices apply. No new
dependency or protected dataset. See workflow/MCP_TAGGED_NETWORK_DELIVERY.md.

Source pressure evidence accounting reuses existing source_fitting_data native/
source/table verification and duct_chain_analysis outlet paths. Existing fitting
subtotals and MCP missing-request reads were checked first. The actual gap is
independent per-path reconciliation plus shared missing-evidence coverage; no new
solver, routing engine, correlation or dependency. Signed/null/parallel semantics
and separate end-friction exclusion are retained. See air/SOURCE_PRESSURE_LEDGER.md.

The previously inspected python-hvac ConvergingTransitionA9B candidate now has
a data-only bounded probe at commit94247560a667905bfbf67e45a58965a58254fce8.
Exact source/MIT notice pins and AST literal reading avoid executing upstream
code or copying its grid into public snapshots. Existing SciPy1.18.1 supplies
bounded regular-grid interpolation per the official migration guide. This does
not repair/execute the full package or establish physical applicability. Actual
native wall angles/range screening is retained; no formal loss values are added.
See air/CONTRACTION_CANDIDATE.md for attribution, use and evidence.

Signed reference review checked existing python-hvac convert_zeta and installed
Fluids1.3.1 change_K_basis first. It reuses existing verified native velocity
pressures and candidate/source replay with minimal pressure-invariance glue; no
round diameter is invented for rectangular ports and no fitting engine or
dependency is added. Original protected data stays private. See networks/LOSS_REFERENCE.md.

The reference arithmetic correction reuses the same verified source/candidate
chain and Python math; no solver/correlation/dependency is added. Reproduced
absolute-floor and underflow errors in our adapter now reject explicitly, while
true zeros remain valid. Historical method receipts are not rehashed. See
networks/LOSS_REFERENCE.md for scope and fresh replay evidence.

Pressure ledger MCP access reuses source_pressure_ledger, fixed isolated worker
operations, artifact_access.LIMIT and existing inspected-hash pagination/read
patterns. The gap is AI access to reconciled outlet/missing-evidence records, not
a new pressure solver, source table or runtime. Pinned MCP SDK1.30.0 and existing
scientific/native licenses apply. See workflow/MCP_PRESSURE_LEDGER.md.

The ledger correspondence correction keeps existing fitting/source replay and
bounded MCP access. It fixes our subtotal tolerance and straight-identity joins;
no solver, physical correlation, dependency or source table is introduced.
Duplicate/unused definitions, tiny wrong totals and boolean counts now reject.
Historical evidence remains unchanged; fresh client replay is required.
See air/SOURCE_PRESSURE_LEDGER.md.

Independent ledger topology checking reuses duct_chain_analysis.boundary_paths
instead of implementing another graph traversal. The existing parent native
replay already uses this helper; the gap is the ledger layer relying on cached
paths without direct reconstruction. It now pins and executes the same method
against source port/interface/span/boundary records. No new dependency or
physical connection/loss acceptance. See air/SOURCE_PRESSURE_LEDGER.md.

Local Codex startup reuses the existing38-tool BSA stdio server, installed
Codex project-scoped configuration and its generated app-server protocol.
Official OpenAI MCP docs and actual CLI/schema were checked first. The gap is
manual server startup/runtime selection, not another AI or engineering engine.
No new dependency, model turn or source dataset. Actual backend/live-chat
read-only calls execute; see platform/CODEX_LOCAL_SETUP.md.

Explicit Codex runtime refresh now reuses MIT TOML Kit0.15.1 for preservation-
aware editing, with stdlib TOML semantic validation, backups and atomic replace.
Official OpenAI project-config docs and upstream PyPI documentation/license
were checked first. The optional codex-setup extra pins the version; no upstream
source is copied, and the MIT notice is retained. Executed real-profile update,
actual Codex startup/read and seven controls pass. See platform/CODEX_LOCAL_SETUP.md.


2026-11-14 remaining fitting screen: pinned python-hvac A11P data-only replay
of13actualrevisedbranches adds zero support (1existingmatch,12sparsecells).
NewRevit candidates prove angle-only injector/TODO fitting server. See
[air/FITTING_UPSTREAM_SCREEN.md](air/FITTING_UPSTREAM_SCREEN.md) for pinned source
inspections and decision to defer batch staged construction pending a valid
combined-loss basis; no new dependency or accepted correlation.


User K-Select Agent Toolkit0.1.1/3eecd371 is now consumed through actual MCP
stdio, with project-bound verify_result against existing112CFM native PDF.
Seven request checks pass; original hash and actual rendered page inspected.
No duplicate engine/MCP or bypass of blocked live dialog. Native/catalogue
pressure mismatch and ADPI display-precision limits remain. See air/KSELECT_MCP_REUSE.md.


Terminal pressure diagnostic reuses the user MCP/native112/280/300CFM PDFs,
existing Krueger catalogue parser, pinned fluids1.3.1 linear comparison and
Decimal interval intersection. Nine source rows calibrate; three native points
are held out. No production engine/dependency/correlation replaces existing
methods. See air/TERMINAL_PRESSURE_ENVELOPE.md for source-rounding-only limits
and actual160case/960cell reconciliation.


Recentered schedule composition reuses vav_recenter verification, existing
air_terminal_drawing native geometry/flow correspondence, vav_schedule table
authoring and duct_sheet_native AutoCAD save/reopen/plot. No new engine or
dependency. Actual80line/140nativecell/140CSVcell reconciliation closes an old
layout/table mismatch; not a registered MCP producer or full design acceptance.
See air/RECENTERED_VAV_SCHEDULE.md.


Recentered fitting rebase composes the existing source-node compiler, reduced
tee/native station BREP authoring, source family/table lookup and cap/Manifold
checks. Sixactualtees/sixmaintransitions execute; three naturally source-matching
contractions obtain independently checked conditional values. No new engine,
solver or stage joint; network merge and complete pressure remain pending.
See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/RECENTERED_LOCAL_FITTINGS.md).


Recentered whole-network composition reuses the existing source geometry,
cap/tree/native inventory, loss-family and bounded interpolation, ledger,
Manifold raw-clash and GUID-linked native CAD engines. Actual89body/197port/
88link source-prescribed model and matching AutoCAD/report execute; no new
solver/dependency and no contact waivers. Source family guards correctly drop
two old values while three new transitions enter support, net31/32. See
[historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/RECENTERED_NETWORK.md) for scoped actual evidence.

Actual VAV candidate gap: reuse pinned fluids1.3.1 interpolation with explicit
range guards and pypdf source extraction; independent Decimal replay confirms
supported queries. Official LMHS tables, not a new solver, supply capacity and
static-pressure data. Existing K-Select MCP only supports GRD, so no unexecuted
VAV integration is claimed.160candidate/condition cases retain rejections;
static values do not enter total-pressure ledger. See air/VAV_MANUFACTURER_CANDIDATES.md.

Finite VAV placement reuses obstacle_boxes native IFC/source preservation,
box_geometry independent corner/volume checks, solid_clash Manifold booleans,
source_network_drawing projection and ifc_native AutoCAD reopening/plot. The
existing author previously rejected the actual merged source's17Body contexts
and external course output: add explicit host-workspace output and optional
exact context ID, with no implicit context deletion/merge.10targeted tests pass;
actual80boxes169elements and193entitynativeDWG execute. Source catalogue/IOM
supply dimensions/recommendations; datum and both-side reservations are declared
assumptions. No new engine/dependency/waiver. See air/VAV_EQUIPMENT_SPACE.md.

Actual rectangular/round inlet gap: unmodified pinned IfcOpenShell0.8.5 MEP
helper executes20sourceprofiles but its fixed16vertex circle misses existing
cap accuracy; reject without patching package or widening tolerance. Test
CadQuery2.6.1/OCP7.8.1.1.post1 ruled loft/Boolean/STEP upstream in isolation;
common thinworker executes20actual cases with matching BRep hashes and real
STEP units reimports. Downstream project composes positive analytic operands
through existing IFC CSG, canonical exact vertex identity, native ports and
circle extrusions;40bodies80ports20links validate. No custom geometry kernel.
Failed direct/large mesh conversions stay historical, not adopted. Native
trimesh longitudinal sections/AutoCAD execute after raw silhouette union fails.
See air/VAV_INLET_CONNECTIONS.md; no complete pressure, product or network adoption.

Full inlet-tree composition reuses existing IFC asset append, native straight
trimming/owned ports, source snapshots/tree validation, material-cap readers,
Manifold, generic prescribed flows/path tracing/table engine/pressure ledger,
fluids Darcy friction, obstacle-box append, trimesh native sections and AutoCAD.
Actual129body277port128link tree and108rectangular/20circular caps pass. An exact
89body rectangular subgraph feeds the existing analysis;20truecircular spans
extend it without fake rectangle dimensions. Both flow cases re-query oldtables
and trace the actualfullgraph:31conditional/52unknown,not a fullpressure pass.
Updated20casing/inlet datums and inspected native129bodysection execute; no new
solver/dependency/MCP producer. See air/INTEGRATED_INLET_NETWORK.md.


Source-based rectangle-to-round study: see [executed design and reuse decision](air/SOURCED_RECT_ROUND_TRANSITIONS.md). Existing pinned geometry/interpolation engines execute; surveyed python-hvac Reynolds-only A9C is not adopted for the three-axis source table.


Nominal10-to8in branch reducer gap: existing pinned IfcOpenShell native revolved-solid API plus existing Manifold/nativeCAD/fluids/SciPy engines execute on80project reducers and80revised branches. No new dependency/engine or generic MCP capability claim. Source collar dimensions are distinct from nominal assumed clear bores;see [executed evidence and scope](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/EIGHT_INCH_BRANCH_CANDIDATE.md).


Round reducer pressure: executed80nativeprofiles/160flow queries via existing bounded SciPy table engine and thin native revolved-solid reader. Pinned python-hvac A9A inspected but not adopted:minimum area ratio2 does not cover actual1.5625;do not extrapolate or confuse inlet/outlet reference. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/EIGHT_INCH_BRANCH_CANDIDATE.md) and evidence/round-reducer-loss.json. Seven targeted controls pass;no new dependency.


Two unequal-angle main contractions: existing pinned rectangular_transition ShapeBuilder/nativeCSG author,Ifcopenshell append/ports/source-flow graph,table/ledger andAutoCAD adapters execute on actual131body network. No new solver/dependency. Existing sourced4-2one-plane and4-4equal-angle contraction tables reused without relaxing family checks. Actual4stageprofiles/130caps/8Decimalqueries verified;close-coupled interaction remains unverified. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/STAGED_MAIN_TRANSITIONS.md).


Sharp tee missing-cell follow-up: existing pinned source5-28bounded lookup, literal unequal-tee profile reader, IfcOpenShell profile/CSG author, rectangular_transition and nativeCAD/pressure adapters execute on an actual spatially feasible throat/expansion candidate.12queries screened;7have lookup candidates under inherited50mmgrid/internal8m/s target,but6lack downstreamspace. Only1nativecandidate integrated,with4newDecimal checks. No new solver/dependency;higherlocalvelocity and closecoupling remain unaccepted. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/BRANCH_THROAT_CANDIDATE.md).


J0bullhead gap: existing pinned MIT python-hvac94247560a667905bfbf67e45a58965a58254fce8 A11X literal90degree row matches visually inspected PHVAC9printed45Fitting5-33. Package not executed;existing bounded SciPy engine runs8nativeflow queries. Existing IfcOpenShellCSG/profile authoring and thin strict opt-in area-sum reader support actual134body candidate. Shared main/common profiles are detached before resizing. Seven new controls plus one existing profile regression pass;no new dependency/solver. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/BULLHEAD_AREA_CANDIDATE.md). Round-only fluids conical functions do not establish unequal-angle rectangular applicability;no such substitution adopted.


Diverging cross: PHVAC9printed47/48Fitting5-35 explicitly redirects to5-23. Existing pinned native IFC/CSG,pressure/ledger,SciPy andAutoCAD adapters execute an actual136body reduced-branch candidate. Thin literalcross reader has7actual controls;10newqueries agree with Decimal. Pinned MIT python-hvac A11A4selectedbranchcells match primary source;its main-row values differ and are NOTadopted. Package not executed. Reviewed official main row is used without clamping;no newdependency/engine. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/REDUCED_CROSS_CANDIDATE.md).


Constant-height tee geometry: existing native unequal-tee profile/CSG,rectangular_transition,source-flow/pressureledger,SciPy,Manifold andAutoCAD engines execute9in-envelope tee/contraction replacements onactual145body network.65originalstraights andexternal endpoints preserved.54native queries independently match Decimal;16pinnedpython-hvacA11Abranchcells match official5-23,main differences not adopted. Equalheight algebra Ab/Ac=Wb/Wc avoids multiplication-rounding at a source boundary without clamping or padding. Both plan and9actualnative side-cuts execute and are visually reviewed. No new dependency/solver or generic MCP registration. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/CONSTANT_HEIGHT_BRANCHES.md).


Lasttwo sparsebranches: existing nativeCSG/unequalteeprofile/rectangular_transition,SciPy/ledger andAutoCAD adapters execute an opt-in440mmthroat,two45degreeoneplane construction inside originalreach. Actual149body network,16Decimalchecks and2assemblies/4nativeplan-sideviews execute.50mmcorestub is an internalcandidate target;actual118.913/53.021mm,not product approval. No newdependency/engine. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/COMPACT_BRANCH_STAGES.md).


Unequal-angle taper follow-up: existing pinned rectangular_transition nativeCSG author,strictoneplane/equalangle readers,SciPy/pressureledger/IfcOpenShell/Manifold/AutoCAD adapters execute9two-stageassemblies onactual158body network. Primary4-4area4row is visually/native-text checked before boundedlookup;36freshqueries Decimalmatch. Sixassemblies shorten,three lengthen;9straight adjustments preserve equipment datums. Sourcecontractions remain tentative/interaction unaccepted. No newengine/dependency or genericMCPregistration. See air/SUPPORTED_TRANSITION_STAGES.md.

Constant-core pressure follow-up reuses existing saved native cap/profile readers,source_network_analysis,duct_fitting_data,source_pressure_ledger,rect-round source adapter and isolated AutoCAD pipeline on the actual164body model. Fresh114/4over118paths,3native detail views and184physical-body coordination execute. PrimaryAi/Mak2013PMC3872430 is flat-plate obstruction research,not matching branch geometry;no numerical interaction correction adopted. Component sensitivity uses separate internal common-inlet velocities and does not clear4production gaps. No new dependency/CFD engine introduced;read-only WSLprobe reports notinstalled. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/CONSTANT_JUNCTION_CORE.md).

Actual80outlet3Dtrial: reuse pinned IfcOpenShell0.8.5 ShapeBuilder extrusion,IfcRevolvedAreaSolid hollow circle,independent native Axis and official mapped transforms;existing Manifold3.5.4,source prescribed_flows,round-reducer reader,AutoCAD/ezdxf and text-box/Shapely2.2.0STRtree adapters. A thin typed minor-round-bend reader adds no geometry/loss engine;11actual-model controls pass.77executed canonical meshes cover320rigid instances;bounded604body review avoids the failed14.7GBbulk-list strategy. FinalIFC shares whole ProductDefinitionShape assets;bare representation sharing failedWR11 and is not delivered. Existing MITpdf2plot99a8ee1 log/log calibration and isolated PyMuPDF1.26.7 execute on official TripleLock8in source:80max supported,80min outside visible support;per10ft axis preserved,no bend-angle correction inferred. No new dependency/runtime or separateKSelectMCP. See air/THREE_DIMENSIONAL_OUTLETS.md.

Actual logical equipment closure: official pinned IfcOpenShell0.8.5 root.reassign_class/system.add_port/connect_port/source placements join20VAV+20Jplenum candidates to the existing80downstream chains. Existing PTAC-specifichvac_devices adapter is unsuitable for VAVratings and is not substituted. Reuse prescribed_flows/boundary_paths/source_pressure_ledger on604products1287ports,with194conditional/264missing paths. Optional interface-evidence propagation prevents logical joins becoming certified physical caps;7actual controls and8existing tests plus20subtests execute. Existing CAD/font-box/Shapely/ezdxf engines deliver604GUID-linked native plan. No newpressure/geometry engine,dependency orKSelectMCP. See air/LOGICAL_SUPPLY_NETWORK.md.

Smooth rigid branch gap: inspected installed pinned MIT fluids1.3.1 bend_rounded Rennels/Miller and official docs. Reuse existing native round-bend reader plus thin smooth_round_bend adapter;320actual bend evaluations and160terminal path reconstructions execute. Rennels has matching angle/R/D coverage;Miller not selected due sub10degree bends and unresolved disturbance lengths. Explicit roughness0 alternative recalculates160branch straights;arc friction included once. Three input rejection and matched-Re velocity-squared controls pass. Fresh354conditional/104missing percase;no installed flex/device/interaction/fullpressure acceptance. No newdependency. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/SMOOTH_RIGID_BEND_STUDY.md).

VAVpressurestationfollowup: existing pinnedSDIOMPDF re-fetch matches heldsourceea1d801c;actualpage17Table6.A viewed and12/14VP/staticcolumns textchecked. Thin vav_operating_basis calls pinnedMITfluids1.3.1 interp;no pressureengine. Existing officialIfcOpenShellpset APIs add20source-boundcandidate baselines,40savedpropertyrows checked;all43,459originalentities unchanged/schema0.29conditionalpoints,11lowflowsoutsidepressuretable(noextrapolation,no controlrejection). Four domain/knot/typecontrols execute;velocity-plus-static baseline never inserted as two-plane totalpressureloss. No newdependency/KSelectMCP/CADexecution claimed. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/VAV_OPERATING_BASELINE.md).

Terminalpressuregap: existing manufacturer_adpi catalogue reader + pinnedMITfluids1.3.1interp execute squared-flow pressure comparison on9reviewed8in source rows.14held-outPt/Pschecks compatible with declaredsource rounding;3domain/typecontrols. User toolkit0.1.1 report-verify actuallyrechecks2unchangednativePDFs;112CFM linear3.98757Pa versus squared3.64408Pa explains display mismatchunderexplicit0.01inwater roundingassumption,not softwareaccuracy/algorithmproof. Actual80endpointGUIDs×2flows160conditional budgets includeonePtboundaryload,neverPs+Pvagain. New adapterdoesnotreplaceoldADPI/pressureledgers. Plenumdatareviewrejectsfan7-1/ordinaryCrane tee asJ4outletsubstitutes;Illinoisprimaryfetch403(noequationsadopted). No newdependency/runtime/KSelectMCP. See air/TERMINAL_PRESSURE_BUDGET.md.

OpenJplenumconstructiongap: reuse pinnedofficialIfcOpenShell0.8.5ShapeBuilderextrude/nativeCSG/officialunassign-remove APIs,existingManifold3.5.4 closedmesh/connected-bore/primitiveboundschecks,trimeshcuts andAutoCAD/ezdxf. Thinlined_plenum_geometry buildscombinedmetal+linerwall withfouroutlets,no newkernel/solver.20actualmeshes/100caps,independentanalyticvolumes,five-mouthEuler/airprobes/schema0 pass. InitialorphanPDSfailurefixedwithofficialrepresentationcleanup;failedmodelpreservedprivate. SourceA2-10/11defaultliner/dimensionsviewed;0.8mmmetal/outsideW-H/unlinedcollar assumptions explicit.80externalcollarAABBs addnooverlapcandidate;priorcollisionproofonlyidentity/oldoccupiedboxhandoff,notremesh/clearanceacceptance. SixactualmaterialsectionsnativeDWGreopened/PDFviewed.80reducerjoints .254mIDversuscollar.250825mOD remainunverified. No newdependency/MCP orpressurelossclaimed. See air/OPEN_LINED_PLENUM.md.

Collar/reducerfitgap: inspectedprimaryASHRAEconstruction/sealants andFoster32-19currentPDSR0519NP(actualpage2viewed,fd9011c4...),distinguishingmetalapplicationfromUL181flexclosure. No standardmanufacturedconnectorwithmatchedgeometryverified. Separatecustomsteppedcuff author reusesofficialIfcOpenShell0.8.5fullrevolution/wholePDSsharing/placement/realizingrelationship APIs,existingManifoldnative/primitivebounds/trimesh/Shapely/AutoCAD.2canonicalproductmeshes cover160properrigidinstances;160radialintervalchecks/insetairprobes/schema0 andactual4productDWGdetail/PDFexecute.25.4mmlap/0.8mmminimumwall/bondlineproxy remainassumptions;upstreamwall3.1875mmnotuniformgauge. No cure/fastener/leakage/pressure/manufacturerapprovalclaimed. No newdependency/MCP/solver. See air/STEPPED_CUFF_JOINTS.md.

VAVstatic-to-totalgap: primary2012TerminalUnitEngineeringa2-7 pressuredefinitionPDF3bdcce59... actuallyviewed,2021LMHSstaticvalues independentlyDecimal-replayed withoutborrowingambiguousIOMDeltaVps column. Thinstatic_total_balance reuses loss_reference guards/pressureidentity;4tests3subtests execute signed/staticregain/seriescancellation andinputcontrols. ExistingMITfluids1.3.1interp/prescribed_flows/boundary_paths/source_pressure_ledger reconstructcurrent604product1287portcases.40fullyopen VAVterms withASSUMEDnativeupstream/candidateJentrytest-stationcorrespondence yield374conditional/84missing,notmanufacturerstation/controlledlossacceptance.140manufacturerunknownareas retained plus100separatecandidateareas.160terminalbudgets retainonecataloguePt. No newsolver/dependency/MCP orgeometrychange. See air/VAV_CANDIDATE_STATION_PRESSURE.md.

CFD convergence assessment reuses standard-library CSV/math and pinned SU2 history semantics. Actual three-study CLI replay and six controls execute; no new solver/dependency/MCP. See simulation/CFD_AIR_DOMAIN.md; numerical snapshots remain pending.

Actual current-model plan refresh reuses the existing pinned native/IFC stack: 764 GUIDs, saved DWG reopening and inspected plot, matching details and conditional calculations. No complete engineering acceptance. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/COORDINATED_SUPPLY_CANDIDATE.md).


Native pressure backend: official blueCFD-Core 2024-1 / OpenFOAM12 build12-8e8552546d20 GPL3+ runs serial dummy Pstream from isolated runtime files extracted with official innoextract1.9 zlib/libpng. No system MPI or installer scripts. Existing Gmsh2.2 main/two-plenum meshes import without remeshing; writePrecision17 fixes coordinate collapse and all points exactly match source. Three native quality checks still fail in all cases. Thin standard-library log adapter rejects zero-exit failed checks; three tests and actual native log replay execute. No new CFD engine, mesh acceptance or pressure result. See simulation/OPENFOAM_IMPORT_PRECISION.md.

Pinned Gmsh4.15.2 constrained tetra-core optimization executes on actualfamily1 with explicit original interface; preservedprism/surface checks and nativeOpenFOAM review expose residualfailures. Netgen boundary change rejected. OpenFOAM12 nativeflowRateOutletVelocity and surfaceFieldValue execute singleoutlet200signedfluxsamples plus independent savedUdotSf; no newsolver ormultioutlet/physicalacceptance. See simulation/OPENFOAM_IMPORT_PRECISION.md.

OpenFOAM12 prescribed-flow follow-up reuses exact officialtutorial mesh arrays and partitions only outletboundary57faces into30+27 for explicit1:2testtargets.600native steps/200signedwindow plus saved600UdotSf verify bothpatches. Thinstdlibflux-window guard has4targetedtests andactualreplay; wrongsplit/globalbalance andsignreversal rejected. No independentphysicalbranch/pressurevalidation. See simulation/OPENFOAM_IMPORT_PRECISION.md.

Native history gap: thinstdlibopenfoam_history parses exactpinned surfaceFieldValue columns and converts outwardvolume to inwardmass using explicitrho, retainingPaPt; existingcfd_convergence engine/thresholds reused unchanged. Three controls and frozenactual20sample replay execute, correctlyrejectpressure whileflow/masspass. No newsolver oracceptance. See simulation/OPENFOAM_IMPORT_PRECISION.md.

NativehistoryCLI reuses existingparser/cfd_convergence withoutthresholdchanges; hostproject containment/stablereads/sourcehashes/newoutput guards arethin orchestration. Five controls pass andactualfrozen200sample CLI matchespriorresults exactly (pressureFAIL). No solver, unitsinference orengineeringapproval added. See simulation/OPENFOAM_IMPORT_PRECISION.md.

Wallresolutiongap: actualpinnednativefoamPostProcess/incompressibleFluid/yPlus executesonstable1050withoutchangingexistingfields. ExistingpinnedGmsh4.15.2BREP/layers/caps/exterior/verifier/coreoptimizer reused for40um17layer same-depthmesh. Aspectchecknowpasses but2qualitycategoriesremain; nativeportareasidentical. mapFieldsactualbundledsourcecheckedafterunsupportedcellVolumeWeight rejected; interpolate inverse-distance initialization pending, notconservative/pressureapproval. No newengine/dependency. See simulation/OPENFOAM_IMPORT_PRECISION.md.

Native mapping follow-up: packaged mapFields inverse-distance interpolation now executes after target boundary-size validation; original six source field hashes unchanged and all mapped684730cell fields finite. Native postprocess recomputes Pt/yPlus rather than adopting interpolated derived fields. New-grid full-order screen fails; controlled higher-order-U/upwind-k-omega20step counterpart has no negative-k events and measured yPlus<1, but no full-window or engineering acceptance. Existing native engines only; no new dependency. See simulation/OPENFOAM_IMPORT_PRECISION.md.


Course sizing gap: reuse the originalbrief-linked ductulator.com/metric/ V1.0.8
through actual nativebrowserUI for47fixedsections/36uniqueinputtuples. This is
a websitecalculator, not a newlyintegrated open-sourceengine; allrightsreserved,
noenginecodecopied, no dependency added. Existingfluids/csv/sourceboundlimits
provide independent velocity/friction comparison and reportlab/pypdf produce
the matchingreport. Airpropertyidentity and wholeprojectacceptance remainopen.
See workflow/COURSEWORK_SCOPE.md.

General2DCADgap: existing discipline-specific writers and U-C4N schedule adapter cannot accept arbitrary declared symbol/dimension sheets. Reuse pinned ezdxf1.4.5 MIT native aligned-DIMENSION/render and block-reference APIs, checked official documentation and installed code, with existing guardedAutoCAD/export/PDFreference adapters. Thin drawing_document adds declarative fields/identity/source/layer/frame composition and independent native semantic comparison; no newgeometrykernel/dependency. Actual synthetic18entity and realcourse132entityDWG/PDF run. First multiplier100/labeloverlap trials rejected/corrected via actualvisualreview. Scope/remaining in cad/DRAWING_DOCUMENT.md.

General2DMCPfollowup reuses officialMCP1.30.0 fixed-worker routing, host AutoCAD runtime, existing drawing_document author and cad_sheet PDF vectors. Adds no newserver/library/kernel. Independent source-document reconstruction checks DXF even after a forged artifact rehash; actual stored dimensions/blocks/layers and PDFreference reread withoutCADexecution. Seven targetedtests include actual stdio-native roundtrip; separate HVAC project actual132entity/twoDIM author+inspect execute and renderedpixels equal priorinspectedplot. Currentdesktopconnection not restarted/reloaded; no globalconfigchange. See cad/DRAWING_DOCUMENT.md.

Automaticviewlayoutgap: inspected officialsecnot/rectpackAPI/source, exacttag0.2.2==commit123d57e0ef22adb5ae5f09b435c69f0589f521d1,Apache2.0. PyPIsdist15e383505fdfbaeb55ec640a5825d9ca2ce89019a6cdd552d6e57ec36c68ba2a verified; pinnedinstalled9sourcehashes/exact-taglicense retained. Versionoptionalextra. Existingcad_text_layout checks intra-view approximate text boxes but has no viewpacker; existingGraphviz is graph-layout, not boundedCADviewpacking. Thin drawing_layout reusesrectpackMaxRects/ezdxfextents/drawing_document/nativeMCP. No packingengine rewritten. Three layout/five drawing/twoMCPtests pass, actualthreeviewBSE132entity2DIMMCPDWG/reopen/plotinspection execute. Unplacedviews rejected without changing scale; fonts/intra-view collisions remain scoped limitations. See cad/DRAWING_DOCUMENT.md.

Existing-DWGtextrevisiongap: existing U-C4N source/schedule adapter already proves pinned DXF edits and block/paper preservation, but is bound to duct schedule inputs. Reuse ezdxf1.4.5 entity/TagCollector APIs and existing isolatedAutoCADexport/save/plot adapters for declarative TEXT before/after preconditions. No newCADengine/dependency. Initial nativeLISP trials unadopted (inline parse/loadrestriction), preserved privately, no securitysettings changed. Accepted existingDXFwriter path passes actual4609model-entity/4885record course trial with3approvednotes and allother entity/block/paper/style tags preserved; floatdelta2.91e-11withinexisting1e-7drawing-unit bound. Fourrevision/twoMCPtests pass including retainednativeDIMENSION/symbol fixture. Current scope ASCII unaligned unlockedmodelTEXT; arbitraryobjects/MTEXT/Unicode andengineering acceptance open. See cad/DRAWING_DOCUMENT.md.

Within-viewlabelgap: surveyed officialadjustText(text/display iterative) andtextalloc(directbox+line candidate allocation); onlyMITtextalloc1.2.4integrated. VerifiedPyPIwheel3c148a2d2eacffe7d83c44d00d81fd50186288ad801da9c8dacf02d840862f0b,4runtimehashes/exactdependencyversions/wheellicense retained. Thin drawing_labels feedsactualezdxfCADboxes to pinnedlower-levelallocator, reusesexisting route_annotations.path/route_drawing_qa clipping/nativeMCP. No newsolver/kernel/copyofpackingalgorithm. FourBSEsource-linkedlabels143entities/2DIM7leadersegments actuallysave/reopen/plot; tighterboundsunplacedlabelsrejected, initialdimension-crossingplotrejectedthenprotectednativeDIMtext+routedleaderscorrectedandactualcropviewed.14testsPASSno skip includingnativeMCP. OrdinaryLINEleaders/fontAABB/declaredobstacles remain scoped. See cad/DRAWING_DOCUMENT.md.

Current110body drawing reuses existing pinned IfcOpenShell native meshes, Shapely source_network_drawing.project and generic ezdxf/native CLI without a new engine/dependency. Actual native output301entities/110GUIDs/294contours and inspectedPDF prove coverage. NumPy coordinate normalization restores existing comparison tolerance; no engineering threshold changed. See cad/DRAWING_DOCUMENT.md.

Currentbranchdetailgap reuses installed pinned trimesh mesh_plane, IfcOpenShell world meshes/port placements, rectpack view packing and shared generic drawing CLI. Tenactualsidecuts/20GUIDs/10nativeDIM/615entities execute inAutoCAD; all10DIM independentlymatchnativeportseparations. ActualPDF inspected aftertitleoverlapcorrection; no newengine/dependency or pressureapproval. See cad/DRAWING_DOCUMENT.md.

GenericIFCsectiongap: existing concept_section is facade/storey-bound; ifc_drawing and source_network_drawing project specific geometry/network workflows. Reuse their verified pinned IfcOpenShell0.8.5(LGPL)/trimesh5.2.0(MIT) mesh_plane/NumPy2.5.4 APIs with existing circular_geometry.configure, rectpack and generic drawing engines. Thinadapter adds explicit sourceSHA/GUID/orthonormalframe/nativeport dimension binding and regenerated inspection, not a new geometry engine. Two new controls/11relatedtests PASS plus actual10view/20product/10DIM MCP native trial. No new dependency/download. See cad/DRAWING_DOCUMENT.md.

GenericIFCprojectionfollowup reuses existing source_network_drawing.project and pinnedShapely2.2.0, not a new projection engine. Thinframe transform/outputadapter extends sectionrecipe with explicit projection kind. Actual110GUIDMCP/native plan and independent110mesh-bound checks execute; max4.71e-9m coordinateextentdifference. Twelve relatedtestsPASS; actualPDFviewed. No newdependencies. See cad/DRAWING_DOCUMENT.md.

Actualsystemschematictrial reuses previously evaluatedGraphviz13.1.2 exactdot hash from three_phase_drawing, existingezdxfBezierflattening and genericnative drawing. Projectscript adapts nativeIFCportgraph/currentpressureledger; no newlayout engine/dependency or generalMCPschematicadapterclaim. 110nodes109arrowheads239reconciledports/5gapmarkers nativeverified, actualPDFinspected. See cad/DRAWING_DOCUMENT.md.

Genericdeclaredsystemgraph gap: existing three_phase_drawing binds electrical study sources and is not a generic graph contract. Newthin drawing_graph reuses its evaluatedGraphviz13.1.2 exactDOTSHA and ezdxfBezier4P APIs plus genericdrawing/nativepipeline. Declared sourcehashes/nodeedgeidentity/boxlabel fit/host-onlyexe checks added; no layoutkernel copied/newdependency. Actual110node109edge MCP+native trial independentlyreconciledtoIFC, actualPDFviewed. EightrelatedtestsPASS. StoredGraphvizlayout replay isexplicitlynotGraphvizreexecution/authenticatedprovenance or automaticIFCinterpretation. See cad/DRAWING_DOCUMENT.md.

Currentlayoutpressuregap: rebase existing verified compact-branch-stages construction+rectangular pressure adapter onto current110source; reuse pinned IFC/nativeCSG/profile/Manifold/Decimal/SciPy and generic sourcebound section CLI. No newengine/dependency. Actual114body247port113link model preserves108shapes/21boundaries;113nativecaps/0intersections/113unwaivedlinkedcontacts,16Decimalqueries,6nativeDWGDIM andactualPDFexecute. Bothcases79conditional9gaps vs73/11. Originalprotected4-2page19visuallychecked; no rawsource redistribution. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/RECENTERED_COMPACT_BRANCHES.md).

Currentbullheadgap: reuse earlier verified area-sum construction/source5-33+4-2 and native profile/CSG/pressure engines. Adapt existing single-transition translation to bothcurrent downstream transition stages before trimmingactualstraights; no newkernel/dependency. Actual116bodies251ports115links,107unchangedshapes/21boundaryframes,115caps0intersections/115unwaivedlinkedcontacts;8Decimalqueries and3nativeDWGDIM verified, actualPDFviewed afterleftDIMdirectionfix. Bothcases83conditional7gaps. Localmeanoutletvelocitydoubles4.477to8.953m/s; no performanceapproval. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/RECENTERED_BULLHEAD.md).

Currentcrossgap: reuse earlier verified reduced-cross source5-35/5-23 and4-2 construction/pressure/profile engines. Reuse current two-stage-chain translation before trimmingactualstraights; no newkernel/dependency. Actual118bodies255ports117links,109unchangedshapes/21boundaryframes,117nativecaps0intersections/117unwaivedlinkedcontacts;10Decimalqueries and3nativeDWGDIM/actualPDF verified. Bothcases88conditional4gaps,allremainingnumericgapsoncompoundjunction. Source48diverginginstructionvisuallyrechecked. No noise/product/fullpressureapproval. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/RECENTERED_CROSS.md).

NativeIFCtopologygap: existing source_network_analysis/private schematic scripts already use pinned IfcOpenShell0.8.5(LGPL) get_ports/get_port_element and native port relations. Thin drawing_ifc_graph binds those APIs to the existing general Graphviz/ezdxf/native renderer, with explicit selection/SOURCE-SINK guards, external-vs-open boundary records, source hashes and component CSV. No newtopology/layout engine/dependency. Actual118nodes255ports117links MCP/native execution; rawIFCRelNests/ConnectsPorts check,118savedlabels117arrowheads andactualPDFreview execute. Eleven relatedtestsPASS. Scope is connectivity,not geometry/pressure or automatic semantic interpretation. See cad/DRAWING_DOCUMENT.md.

Repeated source IFC projection performance gap: existing pinned py-spy0.4.3 identified native create_shape and GEOS union work in own598product run. Existing forward geometry serialization and pinned IfcOpenShell/Shapely reused for per-compose exactgeometry/context/localnormal caches. No new kernel/dependency. Source inventory598products/182meshkeys/217projectionkeys; not completedbenchmark.14relatedtestsPASS; actualfullnative trialpending. Originalstrict cleanupbound kept; explicitrawretention view/GUIDsrecorded. See cad/DRAWING_DOCUMENT.md.

Completed current full598product CLI trial: exact caches182native meshes/217projection builds per composition; AutoCAD save/reopen and independent source reconstruction/598GUID12,904contour coverage execute. Actual whole PDF/four raw regions reviewed;19related tests pass. Drawing-only .0001m/.05rad target explicitlysourcebound; defaultanalysisquality unchanged. Projected-roundoff area exclusions and four raw retained products recorded, not unqualifiedly accepted as fabricated geometry. No full pressure/ADPI acceptance or desktopreload. See evidence/current-full-network-drawing.json.

Current598open-plenum package reuses verified static_total_balance/2021source curves and existing drawing_document blocks plus pinned textalloc1.2.4/route_annotations:40source-bound VAV rows,368conditional/84numeric gaps,100actual visibleIDs/598nativeblocks/120tablecells independently checked. No new engine/dependency/MCPtool. All controlled/station/manufacturer-area uncertainties retained; source geometry unchanged. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/CURRENT_VAV_STATION_PACKAGE.md).

Current terminal-boundary integration reuses existing manufacturer_adpi catalogue reader, terminal_pressure_curve and pinned MITfluids1.3.1, with the previously verified native K-Select comparisons retained as historical evidence. No new dependency, product choice or native software run. Actual160current-path calculations match Decimal and existing native/drawing identities; no full pressure or ADPI acceptance. See evidence/current-terminal-boundary-pressure.json.

Plenum native hex gap: existing pinned isolated OpenFOAM12 build12-8e8552546d20 blockMesh/snappyHexMesh/surfaceConvert/checkMesh engines and bundled official dictionaries reused directly, no new mesher/solver/MCP implementation. GPL-3.0-or-later attribution and executable/template hashes retained. Actual62995cell coarse hex trial improves old determinant/weight failure classes but fails2004concave cells, lacks wall layers and has measured port drift; not pressure-ready. Pinned Gmsh4.15.2 core-only relocation also executes with protected geometry/connectivity unchanged but does not remove native failures. No new dependency or unchanged pressure rerun. See evidence/plenum-native-hex-feasibility.json.

Actual native mesh-quality gap closed for one unlayered source plenum using pinned OpenFOAM12 official surfaceFeatures150degree template + explicit snappy feature snapping and uniform interior refinement.142480cells pass full native topology/geometry; all five source cap planes/outward normals match. Earlier implicit/cap-projection failures retained; no nSmoothInternal(other fork)/quality-threshold workaround/newengine/MCP/dependency. GPL-3.0-or-later source, dictionaries, edge mesh and native outputs hash-bound; physical pressure/wall-treatment acceptance remains open. See evidence/plenum-native-feature-mesh.json.

Layer-coverage false-positive gap: reuse pinned native OpenFOAM12 foamDictionary rather than adding a dictionary parser. Actual final layer field is read(case-cwd/relativepath workaround), and thin declared-count assess_layer_coverage separately rejects the real MeshOK/zero-layer result. Fourteen related tests including five new controls pass; native file/boundary/helper hashes retained. No new engine/dependency/MCP/height/area/yPlus or pressure acceptance. See evidence/plenum-layer-coverage-gate.json.

Current source system milestone: existing IFC graph + Graphviz13.1.2/EPL2 + rectpack0.2.2/Apache2 + native AutoCAD adapters reused for three actual A1 sheets; 598 reopened labels and 80 flow strings independently matched. No port-routing prototype shipped. See cad/CURRENT_SYSTEM_DRAWINGS.md and evidence/current-system-drawings.json.

ADPI actual spatial gap: existing pinned SciPy1.18.1/BSD3 differential_evolution (source04134c8c..., licensef0f5c56...) reused through private project composition with existing Shapely2.2.0 allocation/source-ray and fluids1.3.1 catalogue/source-curve helpers. No new optimizer/dependency/general agent capability. Two bounded spatial families execute with fresh80cell allocations; final source-based9parameter refinement preserves exact area/flow but fails35terminals. Rejected, not extended/adopted/drawn. See evidence/adpi-spatial-layout.json.

Alternative diffuser source gap: existing pypdf7.0.0 and isolatedPyMuPDF1.26.7 source-coordinate paths reused for official2024Krueger1240/51240 sources (performance92ce989d..., dimensional76d68bc8..., mini2654a6e3...).90rows/360throw triplets pass1530independent scalar checks. Source sheets stayprivate; no new parser/engine/MCP/dependency/general capability. Both userKSelect repos read-onlyHEAD3eecd371, README1400-only/noADPI; not extended/restarted. Published data cannot cover both flows for57of80terminals and ownADPIchartload20doesnotcovercurrent~53.92. No source transfer/adopted candidate. See evidence/modular-core-source-check.json.

Actual current-course native gap closed through unchanged user toolkit3eecd371/Apache2+CLI-AnythingNOTICE, supported1400performanceCLI.49native GRD10.0.2 reports (2critical+47remaining) cover160operating/640directioncases; independent existingPyMuPDF1.26.7 native-coordinate reads vs toolkitpypdf parsing give2401scalarchecks, Decimal640originalcataloguethrows reconcile. NearestCFM, finite display, unknown pressuretype/NCdash and actual load-domain limitation retained. No newengine/dependency/generalMCPcapability or unit tests; thirdrepo trackedtree clean. Actual12page report changed3/11viewed, allotherpagespixelidentical. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/CURRENT_COURSE_KSELECT.md).

Native terminal-pressure follow-up reuses the unchanged 49 user-toolkit reports, existing isolated PyMuPDF coordinate reader and fluids1.3.1 interpolation. Official publisher Reports and Printouts identifies total pressure; actual guide a1-8 describes at least1.5D upstream stations, not proven current installation. Fresh490native pressure-cell checks,160Decimal interpolation and160saved-CSV budget-change checks pass. Source IFC/budget unchanged, all84gaps retained. No new software run/engine/dependency/CAD/MCP capability. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/CURRENT_NATIVE_TERMINAL_PRESSURE.md).

Source-informed transient gap: official DOE2013 Beach/Prahl/Lange report07b071a5... actual pages20/21 viewed; standardk-epsilon/oscillatory-flow methodology reused as motivation only, limited qualitative validation not current pressure data. Existing pinned OpenFOAM12 incompressibleFluid/PIMPLE, standard epsilon/k/nut wall functions and native surfaceFieldValue/yPlus engines used without new dependency/solver/parser/MCP. Separate142480cell20physical-step case actually runs28.547s; source mesh hashes preserved, finite142480cellfields/5nativefluxchecks/nativepostprocessorfieldhashes pass.0.005s is only2.05percent residence; pressure/model/wall/time-grid acceptance remains open. See evidence/plenum-transient-startup.json.

Native OpenFOAM12 extrudeMesh (GPL-3.0-or-later) now executes retained-core four-outlet extension on the actual quality-passed plenum. Thin private source-face mapping preserves original measurement stations; native full check passes. No replacement mesh engine/dependency or extended pressure acceptance. Pins and executed evidence: [outlet extension](evidence/plenum-outlet-extension.json).

Fixed-step physical-time history diagnostics now reuse existing pinned NumPy2.5.4 trapezoidal quadrature through a small strict native reader. Actual five981-row project histories match24prior statistics; no new CFD engine or acceptance gate. See [scope](simulation/OPENFOAM_TRANSIENT.md).
Explicit service partitions reuse pinned Shapely2.2.0/BSD-3-Clause clipping+union and existing air_load composition, adding ID/basis/partition validation rather than a new allocation engine. Python API only; unchanged CLI/MCP. Actual64candidate geometry+192area/flow values match independent strip calculation;11targeted tests pass. See [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/EXPLICIT_SERVICE_PARTITION.md).

### IfcOpenShell invalid-file cleanup

The isolated suite at `21bc26f` finished with 1,760 passed, 246 skipped,
835 passing subtests and two warnings. Both warnings reproduced with
IfcOpenShell 0.8.5 on Windows in the original failed-producer controls.
The malformed text fixtures fail the IFC parser as expected, and the native
drawing tasks remain pending. The wheel's Python file constructor assigns
`wrapped_data` before checking the parser status, then raises before
registering the file pointer. Its finalizer subsequently tries to remove
the absent registry entry and emits a `KeyError`.

Reproduce with `python -m pytest tests/test_ifc_native.py
tests/test_ifc_route_drawing.py -q -W error::pytest.PytestUnraisableExceptionWarning`.
This diagnostic run reported two warning-as-error failures, 11 passes and
two native-host skips. Retain the invalid-input controls and the pinned
reader while evaluating any upstream fix. Similar upstream cleanup context
is recorded in [IfcOpenShell issue 5457](https://github.com/IfcOpenShell/IfcOpenShell/issues/5457),
which covers a different streaming failure.

The drawing and route-drawing paths now check the pinned 0.8.5 native
parser status before wrapping a saved SPF file. The native parser still
runs once and successful results use the normal Python file interface.
Other formats and versions retain their normal open path. A repeat with
both drawing suites and `tests/test_ifc_drawing.py`, with cleanup warnings
treated as errors, passed 20 tests and 16 subtests with two native-host
skips. This mitigation covers these drawing readers.

With `BSA_TEST_AUTOCAD=1` on the same Windows host, the three suites passed
22 tests and 16 subtests with warnings treated as errors and no skips.
The two native tests checked saved DWG reopening, IFC identity links, and
50 mm or 60 mm plotted references within 0.2 mm. Visual plot review was
still pending in the test receipts.

A retained single-sheet plot regenerated from the repository circular-elbow
fixture was visually reviewed after native reopening. The complete route,
both straight legs, the elbow outlines, the three callouts and the scope
note are visible within the page. The leaders and callouts do not overlap.
The reviewed PDF SHA-256 is
`9343b887ace1329ff8750b6eebbca10056e0e80f43317464adcc3eb18918195f`
(without the space). This review applies to that synthetic sheet only.
## CAD readback and Revit integration shortlist

ACadSharp 3.8.35 (MIT) was executed as an isolated .NET 10 read-only
probe using the NuGet package with SHA-256
`020013744e7415e6d7e244d1b2376be25614b83c2596a0ec3a9056237db759d4`.
The release tag resolves to `90c6f871ff6f37a66170316ebd7a736c1b1ca828`.
Using `DwgReader.Read(path).Entities` and grouping by concrete entity type,
the probe matched modelspace counts from archived AutoCAD DXF exports for the
5-entity drawing-intake fixture, the 75-entity HVAC drawing and a private
synthetic/coursework-derived review input. Source DWG hashes remained unchanged.
Counts alone leave coordinates, annotation visibility and preservation during
writing unverified. The next candidate role is an isolated independent DWG
reader of explicit handles and geometry alongside native reopening and plot
review. Production dependencies are unchanged.
[ACadSharp release](https://github.com/DomCR/ACadSharp/releases/tag/v3.8.35)

A follow-up read the same saved DWG directly and compared it to its native
AutoCAD DXF export by hexadecimal handle. All 4,609 modelspace handles,
entity types and layers agreed. Detailed checks covered 1,111 LINE endpoint
pairs, 422 TEXT values, insertion points and heights, and 20 CIRCLE centres
and radii. The maximum coordinate or dimension difference was
`2.92e-11 mm`, below the probe threshold of `1e-6 mm`. The source DWG hash
was checked before and after. A further read compared 146 ARC records and
2,909 LWPOLYLINE records with 11,729 vertices by handle. Arc centres, radii,
angles and normals and polyline closure, elevation, constant width, vertices,
widths and bulges matched. Maximum coordinate or width difference was
`1.46e-11 mm`, maximum wrapped angle difference was `1.34e-15 rad`,
and maximum bulge difference was `1.39e-17`. As a revision control,
the same independent reader compared the original DWG with a separate
AutoCAD-saved three-label revision. All modelspace handles, types and
layers matched. Text content remained identical. The three approved insert
points matched the revision recipe. Supported geometry, including the
arcs and polylines, remained within the existing `1e-7` drawing-unit
tolerance. Some coordinates differed at floating-point serialization
precision. Layout content and writing with ACadSharp remain unverified.

The optional read-only worker in `adapters/acadsharp` reproduces these
inventories. Build with .NET 10 and locked NuGet restore, then invoke its DLL
with one saved DWG path. Standard output contains JSON only on success.
Unsupported modelspace types retain identity with null geometry. The reader
does not start AutoCAD, write a drawing or accept a design. Its output matched
the saved DXF inventories for all three inputs, and a missing source returned
exit code 2 without a JSON receipt. The upstream MIT notice is retained
at `third_party/licenses/acadsharp-3.8.35.txt`.

Set `BSA_ACADSHARP_DOTNET` and `BSA_ACADSHARP_WORKER` to the absolute
paths of the host .NET executable and the built `Bsa.DwgReadback.dll`.
Use `bsa dwg-readback <input.dwg> --out <fresh.json>` or MCP
`bsa_read_dwg_inventory` with project-relative `source` and `out`.
Both return a compact summary and write the full inventory to a fresh file.
The installed CLI and stdio MCP emitted byte-identical reports for the
synthetic DWG. A second call to the same output path was refused.
For cross-checking, pass `--reference-dxf` on the CLI or `reference_dxf`
to MCP with a saved reference export. The report pins both files, checks
handle/type/layer correspondence and compares supported geometry. A mismatch
retains the report and returns CLI exit code 2. An actual displaced-endpoint
control identified the changed LINE by handle. The isolated native revision
matched its reference on all 4,609 handles, including 4,608 geometry records.

Horizun Revit MCP (Apache-2.0, inspected repository head
`d1c94a0f7bbf5875199f2ebd1bfcc618d3049b6f`) is a candidate reference for typed
MEP operations and connector readback. Revit.TestRunner (MIT, head
`6cd268d32e56f309d2a4c02a21ad452273827843`) is a reference for running regression
assertions in Revit's API context. RevitLookup (MIT, head
`766aa41a3821b64befc0b81e3c6b164725b26e87`) is a reference for inspecting Revit
database objects. These candidates were surveyed via their upstream repositories.
Their local execution and compatibility with the host deployment policy remain
unverified. Continue with the existing typed adapter and separately verified
saved RVT evidence.
[Horizun Revit MCP](https://github.com/HorizunGroup/horizun-revit-mcp) ·
[Revit.TestRunner](https://github.com/geberit/Revit.TestRunner) ·
[RevitLookup](https://github.com/lookup-foundation/RevitLookup)

The pinned Horizun source was also checked locally. Its single-element
command calls native `Pipe.Create` and `Duct.Create`. The routing command
creates native runs and elbow fittings, regenerates, and checks actual
connector relationships with `IsConnectedTo`. Its transaction wrapper can
roll back a committed child transaction while the enclosing group is
still open. This is a useful pattern for our adapter, which currently
measures the pipe before transaction commit and separately verifies saved
reopening. A future native trial should test post-commit readback inside
the reversible group, including a forced mismatch and rollback. The upstream
implementation and its numerical tolerances were not imported or run.
[Native route source](https://github.com/HorizunGroup/horizun-revit-mcp/blob/d1c94a0f7bbf5875199f2ebd1bfcc618d3049b6f/src/Horizun.Revit/Commands/MepRoutingRoute.cs) ·
[Transaction wrapper](https://github.com/HorizunGroup/horizun-revit-mcp/blob/d1c94a0f7bbf5875199f2ebd1bfcc618d3049b6f/src/Horizun.Revit/Commands/MepRoutingCommand.cs)

The pinned Geberit Revit.TestRunner source built locally for `Release2027`
with `SkipAddinInstall=true` (17 warnings, zero errors). The unfiltered
offline suite returned 21 passes and four deliberate failure demonstrations.
Excluding the two `TryOutTest` demonstration fixtures gave 19 passes.
The console client produces NUnit XML but runs native tests through an
installed add-in in a licensed desktop Revit session. It may start and close
its own Revit process. No add-in was installed and no session was launched.
The useful target is a dedicated authorized Revit host for create, rollback,
save and fresh reopen tests. Local signing and native execution remain open.
[Pinned TestRunner usage](https://github.com/geberit/Revit.TestRunner/blob/6cd268d32e56f309d2a4c02a21ad452273827843/documentation/Documentation.md)

### Signed Horizun Revit bridge trial candidate

The [v4.0.1 release](https://github.com/HorizunGroup/horizun-revit-mcp/releases/tag/v4.0.1)
reports source commit `f0384484ea994c93e16dddf9e023dc18b76cbc67` in its
Revit 2027 live report. The downloaded Windows installer matched both the
release asset digest and `SHA256SUMS.txt`
(`4ea0677a0997d511f67870afe73cd41197ce09ede02e92da0e5cb69ff3848edc`).
Windows `Get-AuthenticodeSignature` returned `Valid` for the installer
with publisher `HORIZUN GROUP S.A.S.`. The installer was not executed.

The publisher's Revit 2027 report records 612 passing probes, including
coincident unjoined pipes remaining separate, a joined elbow with both
connections read back, and rejection of an elbow across distant endpoints.
On an authorized host, use the bridge as an optional native Revit backend.
Start with `horizun_health` and an isolated fixture. Bind the expected
document and connector peers to the BSA test, then check both connector
identity and coordinate drift after saving and reopening. The local signature
check covers the installer. Local add-in admission, tool execution, and saved
RVT round-trip remain unverified.

The pinned upstream MCP server built in isolation with locked packages using
.NET SDK 10.0.403. On the installed .NET 8.0.33 runtime, a real stdio client
initialized version 4.0.1 and enumerated 113 default tools, including
`horizun_health` and `horizun_connect_mep`. The default catalogue did not
expose `horizun_open_document` or `horizun_save_document`. The health call
returned an error reporting no reachable Revit add-in. This verifies the
server transport only. Check the tool catalogue on the authorized test host
before relying on it for document lifecycle operations.

In the pinned contract, `horizun_connect_mep` belongs to the `mep` pack.
Open, save and document-session tools belong to `administration`. The
[upstream permission model](https://github.com/HorizunGroup/horizun-revit-mcp/blob/f0384484ea994c93e16dddf9e023dc18b76cbc67/docs/security-model.md)
requires the owner to enable `full_write` for session and file operations.
Tool-pack selection limits exposure and does not grant that permission.
Keep the default permission profile for the initial health and readback
trial. Treat native connection and document lifecycle as separate host gates,
and verify the file identity before each authorized change.
In a local stdio comparison, `HORIZUN_TOOL_PACKS=mep` exposed 61 tools and
`mep,administration` exposed 63. Both exposed the health and MEP connection
tools. Neither exposed open, save or document session with the existing
permission profile. Only the child process environment was varied.

## LibreDWG and QCAD command-line evaluation

- [GNU LibreDWG 0.14](https://github.com/LibreDWG/libredwg/releases/tag/0.14)
  (GPL-3.0-or-later) was run as an external Windows CLI. The official x64 ZIP
  matched the release SHA-256 `1ad7e15344d20b3426c3435b078d82fb84b35062815946b2cca9c5fc9810fea8`.
  `dwgread -O JSON` produced valid JSON for the tracked synthetic DWG but
  emitted invalid JSON for an isolated real revision while returning exit 0.
  `dwg2dxf` also returned exit 0 despite diagnostics on associative objects.
  Its DXF matched 4,609 modelspace handles and all supported geometry fields
  against the AutoCAD reopened export. This evidence supports optional external
  cross-checking. Retain ACadSharp for the existing CLI/MCP integration since
  it produced a structured report on the same input. LibreDWG outputs and
  binaries remain in ignored directories.
- [QCAD Professional command-line tools](https://www.qcad.org/en/products/qcad-command-line-tools)
  include DWG-to-PDF and DWG-to-SVG export. This is a candidate for a separate
  rendering comparison with explicit font substitutions and a licensed host.
  Local execution and native plot equivalence remain unverified.

### Learning from engineering runs

For a repeated revision of one project, retain reviewed layer meanings, schedule
column meanings and their evidence alongside the accepted issue. Re-match the
new drawing and check geometry, identity and current design inputs before reuse.
Measure second-issue time, cumulative cost and errors in the delivered native
drawing. See [terminal layout revision](air/TERMINAL_LAYOUT_REVISION.md).

For cross-project improvement, [Voyager](https://github.com/MineDojo/Voyager)
provides a research precedent for storing and retrieving executable skills
after environment feedback. Its evaluated domain is Minecraft. For BSA, a
candidate drafting procedure would need a supported drawing representation,
a native reopen check, a plot review and fresh validation on a separate
project. [GEPA](https://github.com/gepa-ai/gepa) proposes changes to textual
parameters using execution traces and evaluator feedback. A potential BSA
trial is to optimize tool descriptions on released development traces, then
compare tool choice, native deliverables and total cost on untouched cases.
Keep blinded grading material out of candidate generation. Both projects were
reviewed as design candidates; neither is an installed BSA dependency or an
executed CAD integration.

### Revit Hydro Designer residential cold-water estimator

BSA executes the unmodified MIT M2/M3/M4 calculation in a temporary project and checks its selections against project inputs. The fixed version, original license and exact blob fingerprints ship with the adapter in `src/bsa/_water/hydro_vendor`. The two-room control exercises the public CLI. Separate controls reproduce and reject undersized tanks, water meters, pipes and room mismatches. See [operating scope and inputs](water/HYDRO_COLD_WATER.md).

### HVAC-AI-Autoconnec placement interchange

Reviewed the [fixed public source tree](https://github.com/SurajCCtech/HVAC-AI-Autoconnec/tree/7ece1f83fb8e3de0dde3bfb565f825edca978a3f)
for the floor, placement, and connection contracts. The tree contains the
export, AI, placement and connection services, WPF windows and a manifest.
No license file, registered `AutoConnectCommand` implementation or matching
DLL was found in the pinned tree. The Windows project references Revit 2026
and a build step copies the add-in into the Revit 2026 profile. BSA uses
interoperability with the published data fields and ships its own reader.
Upstream installation, build, AI calls, moves and duct writes were unexecuted.
The independent adapter reuses pinned Shapely 2.2.0 (BSD-3-Clause), the existing
Revit saved-file metadata reader and the signed Horizun point-family request
contract. See the [scope matrix and actual trial](../adapters/revit/README.md#hvac-placement-interchange).

### Agent selection in two synthetic project tasks

Fresh Sol sessions received project inputs and requested outputs without tool names. In Windows workspace-write mode one ran the cold-water CLI and selected a 2,000 L tank against a 1,500 L requirement at 0.342 L/s. The other ran the HVAC placement CLI and flagged the return terminal 1.524 m beyond the outline, while accepting the supply terminal and VAV positions. The failed placement check returned exit 2 and produced its review as designed. The earlier cold-water run needed a temporary-directory workaround. After the staging fix a new session used the normal CLI successfully. The [independent output checks](evidence/hydro-hvac-tool-adoption.json) cover input preservation and the two expected results. These trials did not measure comparative drafting performance.
# Native sales-office floor

The Level 1 supply branch workflow composes the pinned MOOSAS surface recognizer with the
Revit 2027.3 native Dynamo PythonNet3 host, linked ceiling references, Autodesk family and MEP
creation APIs, and the existing ezdxf and AutoCAD plotting path. The native model preflight found
the actual discharge, diffuser neck and routing types in the selected sample. An unqualified
native flex creation selected 304.8 mm and inserted eight reducers across four outlets.
Sizing from the terminal connector before connection gave 152.4 mm throughout the four branches
and removed the redundant reducers. [Native evidence](evidence/native-sales-floor.json).

## Maintained Windows drawing modules

Beta.4 records a maintenance disposition for each of 88 origins. Nine contribute source under BSA maintenance and two interfaces have local implementations. Source manifests cover the installed CAD, chart, product and family modules. The English DIALux summary reader was independently written from native report fields. [Decisions and source manifests](research/DRAWING_UPSTREAM_AUDIT.md)

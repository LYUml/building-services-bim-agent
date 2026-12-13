# Estimate reduced airflow on the reopened split circuit

Use `bsa_issue_room_air` with the project survey, brief and weather. M-501 onward give H and L loaded volume in L/s. Performance.pdf reports both L intersections with pressure, horizontal isothermal throw and visible plan fraction at the reopened supply. services.json keeps the full precision results under each room's air.low_fan. The H setting remains the basis for sizing, balancing and the annual simulation.

Keep the balancing resistance from H. At any candidate flow, sum diffuser pressure from the selected table, the duct and return losses and the H trim scaled with flow squared. Add the specified filter allowance at design flow, scaled by the same squared ratio, for the loaded case. Intersect each path with the L pressure curve within the shared diffuser and fan ranges. Outside marks a missing intersection. Check flags plan coverage below the project reference. Model means only that both predicted points meet the coverage screen. Follow the [measurement procedure](SPLIT_MEASUREMENTS.md) to verify the actual installation.

The [L samples](../../src/bsa/split_system/low_fan.json) cover 105 through 145 L/s for FDXM25 and 35 and 200 through 245 L/s for FDXM50 and 60. These are selected segments inside the plotted external static pressure envelope. Values are taken at 5 L/s intervals. Verify the controller, tap availability and losses of the installed plenum. There is no inferred medium-speed fan curve. The published SL curve is separate from the normal L setting. The [FDXM table](https://www.daikin.eu/en_us/products/product.table.html/fdxm-f9.html) and [ECPEN26-100 p.166](https://catalogues.daikin.eu/flipbooks/EN/Air_conditioning/ECPEN26-100/166/) support cubic metres per minute on 3D081329C despite the conflicting standalone label.

## Include the network in placement

A normal issue includes the L check. To use both L conditions in the placement objective set `split.low_fan_network` and `split.low_tap_reach` to true with a positive `split.setout_tolerance_m` and the cooling speed table. An optional top-level `low_fan` object must match the pinned L samples and metadata. Run `bsa coordination design-room-air building.json brief.json --out plan.json` or the equivalent MCP, then [issue](IFC_ROOM_AIR.md) the plan. Use a fresh output directory.

The reduced-flow term uses the least coverage over rated-speed throws, both L operating points and three installation offsets. The solver excludes choices without bounded L intersections in this mode. The submitted design setting must still pass. No site measurements or hourly speed schedules are inferred.

For a surveyed support grid set `split.station_pitch_mm` to 100, 50, 25 or 20 and `split.axis_step_deg` to 15, 5 or 3. Defaults are 100 and 15. The maximum rotation remains 30 degrees. Rebuild the architectural survey when these change. Station indices depend on both settings. Confirm the actual support grid, wall penetration, fall, service access and discharge direction before use. A denser grid can increase both computation and piping length.

## Retrospective replay

The [rechecks](../../benchmarks/low-speed/retrospective.json) retained the architectural models and added the network option to the [earlier work order](../../benchmarks/operating/RESULTS.md). Each row compares the original decisions rescored under this new condition with a fresh MCP design. Coverage is the mean of the per-room worst visible fractions. Pipe length is for each refrigerant service separately.

| Building | Changed rooms | Coverage before / after | Pipe m before / after | Score before / after | Checks |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1322 | 1 of 3 | 94.03% / 94.33% | 6.760 / 6.845 | 88.7297 / 88.7314 | 208 |
| 18276 | 5 of 8 | 92.65% / 92.73% | 20.675 / 20.670 | 87.1984 / 87.2137 | 960 |
| 1958 | 7 of 8 | 96.42% / 96.70% | 20.345 / 20.460 | 85.4357 / 85.4567 | 1,383 |

The changes are small. All three rated-only scores fell slightly. The window upper bounds and wind counts were unchanged. The three revised issues reopened with 190 editable items, 76 air and 114 service connections, 18 plots and 51 performance pages. All dedicated Revit processes exited. Eleven pages matched reviewed renders. We examined the other 58. The earlier annual warnings about non-convex surfaces and rated coil airflow remain. The 115 L/s loaded estimate for the selected small pairs cannot establish delivered flow or occupied-zone velocity. No comparison credit was assigned.

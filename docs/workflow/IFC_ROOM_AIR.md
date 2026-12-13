# Partitioned HVAC design from IFC

Use the host-selected project folder. The drawing installation already includes IfcOpenShell, trimesh and Shapely. The two survey calls share the same architectural file. Use a fresh output directory for each call.

1. Call `bsa_survey_ifc_air` with the relative IFC path as `model` and an output directory. Read survey.json for the original SHA256, space GUIDs, floor, room label, area, height, external window identities and unresolved objects.
2. In a copy of the [split brief](../../benchmarks/exposure/brief.json), replace the project criteria with verified conditions. Add an `ifc` object containing `ifc_sha256` from the first call, printable `building`, `source` and `credit` for the sheets and a `rooms` object mapping each selected IfcSpace GlobalId to a declared use in `kinds`. Provide the actual room use from the brief. A generic space name cannot determine occupancy.
3. Repeat the survey with the brief. Use building.json only when the response says prepared. The scope must use traceable exterior windows and a serviceable facade. A pending geometry entry prevents the survey from preparing a design. A different digest, invalid room or disagreement with the IFC external window boundaries stops preparation.
4. Run `bsa_design_room_air` or call `bsa_issue_room_air` directly with building.json, the same brief and a referenced EPW. The latter designs the system when no proposal is supplied. Review the room mapping in the performance report against the IFC, both native sheets and reopened Revit room numbers. Keep [commissioning checks](SPLIT_MEASUREMENTS.md) separate.

~~~powershell
bsa coordination survey-ifc-air building.ifc --out inventory
bsa coordination survey-ifc-air building.ifc --brief brief.json --out survey
bsa coordination design-room-air survey/building.json brief.json --out plan.json
bsa coordination issue-room-air survey/building.json brief.json --weather climate.epw --out issued --revit $revit --runner $runner --autocad $autocad
~~~

This workflow models the selected split systems in a derived architectural context. It requires explicit saved space geometry, one building, storey relationships, SI length units and a consistent true north. Sections use world coordinates rotated to north. Heights are the modelled vertical extents. The mid-height section cannot resolve a sloping roof, obstructions above the cut, split-level conditions or changes of profile. Verify suspended ceilings, actual glazing, exterior access, supports and the drainage connection on site. No automatic repair of unfilled wall openings or incomplete curtain wall assemblies is attempted. If a room label cannot fit on the sheet, its source step reference links to the full inventory.

For the split M-500 sheets, [review reduced fan delivery](LOW_FAN.md) and [compare outdoor wind exposure](OUTDOOR_WIND.md) against the original simulation. Reissue a separate option if appropriate.

## Development verification

The [KIT Institute example](https://www.ifcwiki.org/index.php?title=KIT_IFC_Examples) from the Institute for Automation and Applied Informatics (IAI) / Karlsruhe Institute of Technology (KIT) was used for development only. The four selected perimeter offices were 307, 308, 301 and 319 on 2. Obergeschoss. All 12 associated windows matched external space relationships. All 206 window positions on the five source levels were included in the simultaneous noise check. The imposed Zurich comparison weather is unrelated to the actual site.

The initial plot still named a different survey in its heading. After correcting the source path, the new issue reopened the RVT and both DWGs. Independent replay checked 167 design conditions, 40 editable items, 16 air connections and 24 service connections. All 13 report pages and both plots were visually reviewed. The report includes the original IFC digest and the room-to-GUID table. The four annual simulations completed. Two low-flow warnings remained at 122 L/s for rooms 307 and 301. They are recorded in the BCF, plans and report. This development issue is excluded from comparative scoring.

## Diffuser selection

The IFC split workflow compares TMRA and TMS20. Set `split.terminal_models` to `["TMRA"]` for a fixed specification, or `["TMRA", "TMS20"]` to enable both on other split projects. Previously frozen surveys without an IFC section still default to TMRA. An explicit `terminal` on a submitted choice must be allowed by the project and compatible with the neck and room. A supplied `tms20` block must match the [catalogue](../../src/bsa/split_system/tms20.json). The new option needs a 508 mm ceiling module, 254 mm nominal neck, at least 31.75 mm clear below the proposed ceiling in addition to the project minimum, and approved support and turn details before installation. The assumed local loss coefficient remains unchanged. The 3.625 mm dry plate gap excludes lining and hangers.

The repeat used the original building and brief SHA256 values `2fa25122a47fb9c8c6bfaaf77c1b251b2fd83b922ed67678ab9ba8f84e695cdd` and `f9b19b1999bae862d845ec805ba46b1dc0dfc66c2df9d12e3bab9046d9e1f1af`. Running the same MCP calls without a proposal changed the service bay in 301 and selected TMS20 in both larger offices.

| Room | Supply | Initial 122 L/s reach coverage | Revised coverage | Revised loaded coverage | Liquid run |
| --- | --- | ---: | ---: | ---: | ---: |
| 307 | S001 TMS20 | 78.55% | 87.98% | 96.66% | 3.12 m |
| 308 | S002 TMRA | 99.75% | 99.75% | 100% | 1.57 m |
| 301 | S003 TMS20 | 78.38% | 87.64% | 96.55% | 3.05 m |
| 319 | S004 TMRA | 96.68% | 96.68% | 100% | 1.57 m |

The independent equations returned 88.266396 compared with 87.029275 on the development baseline. All 12 fixed-flow checks passed. Modelled H-tap delivery under filter loading was 137.79 L/s for TMS20. Low and medium taps still need verified fan curves. All four rooms passed the stated annual comfort and unmet-hours checks. The original 8,136.293 kWh estimate stayed unchanged. Four rating warnings remained in that simulation. The separate near-rating case gave 8,103.222 kWh. Neither case establishes savings. Two previous BCF speed alerts cleared. All 14 report pages and both plots were inspected. Reopened RVT SHA256 was `618046f5644f3b8083d995466c61b4e5f2b601b94c9e49ba0cfd6d886a267006`. No site verification, construction approval or blind-test credit.

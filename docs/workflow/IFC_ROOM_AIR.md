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

## Development verification

The [KIT Institute example](https://www.ifcwiki.org/index.php?title=KIT_IFC_Examples) from the Institute for Automation and Applied Informatics (IAI) / Karlsruhe Institute of Technology (KIT) was used for development only. The four selected perimeter offices were 307, 308, 301 and 319 on 2. Obergeschoss. All 12 associated windows matched external space relationships. All 206 window positions on the five source levels were included in the simultaneous noise check. The imposed Zurich comparison weather is unrelated to the actual site.

The initial plot still named a different survey in its heading. After correcting the source path, the new issue reopened the RVT and both DWGs. Independent replay checked 167 design conditions, 40 editable items, 16 air connections and 24 service connections. All 13 report pages and both plots were visually reviewed. The report includes the original IFC digest and the room-to-GUID table. The four annual simulations completed. Two low-flow warnings remained at 122 L/s for rooms 307 and 301. They are recorded in the BCF, plans and report. This development issue is excluded from comparative scoring.

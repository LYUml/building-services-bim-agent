# Author a routed air network

Use `bsa coordination deliver-hvac` for a supported complete design with weather, annual simulation and a performance report. Use this command when the project has a different air layout and the designer can specify the actual devices, branches, duties and pressure allowances. No project Revit, AutoLISP or Python author is needed.

```powershell
bsa coordination author-air-network building.ifc circuits.json --out First
bsa coordination author-air-network building.ifc changed.json --out Changed
```

Use project-relative paths under the selected project. Setup supplies the host paths. The MCP equivalent is `bsa_author_air_network(model, design, out)`. Start the server with the licensed Revit, runner and AutoCAD paths. The destination must be new. Preserve the initial source and issue. Changes are a fresh compilation, so compare stable project marks and the original room GUIDs across issues. Revit instance IDs are local to each issue.

## Prepare the design

Obtain the original IFC digest, floor identifiers, storey names and room GUIDs with [survey-ifc-air](IFC_ROOM_AIR.md). Keep the IFC unchanged. Use the survey coordinate system in metres with X east, Y north and Z up. Use the project brief or calculated demand and keep its provenance in `source`. Put the object below in the project, replacing the example data. The example shows the field structure only. A real source needs matching room positions, sizes, system duties and pressure limits. The small example recirculates air and provides no outdoor air.

```json
{
  "schema": "bsa.routed-air/1",
  "ifc_sha256": "replace with original digest",
  "source": "Illustrative coordination assumptions. Replace with the project basis.",
  "rooms": {"Room1": {"guid": "replace with space GUID", "use": "Office"}},
  "clearance": {"free_m": 2.1, "clearance_m": 0.02, "opening_margin_m": 0.035, "opening_head_m": 0.05},
  "limits": {
    "rho": 1.2, "kinematic_viscosity": 0.0000151, "roughness_mm": 0.09,
    "sizes_mm": [125, 160, 200], "max_velocity_ms": 5, "max_pa_m": 1.2
  },
  "nodes": {
    "Unit": {"kind": "AHU", "xyz": [4,4,2.6], "size": [0.8,0.8,0.4], "floor": "F123", "selection": "Study envelope"},
    "East": {"kind": "terminal", "xyz": [7,4,2.6], "size": [0.4,0.4,0.4], "floor": "F123", "selection": "Supply", "room": "Room1", "duty_m3h": 170, "loss_pa": 8, "label": [6.5,4.8,2.6]},
    "West": {"kind": "terminal", "xyz": [1,4,2.6], "size": [0.4,0.4,0.4], "floor": "F123", "selection": "Return", "room": "Room1", "duty_m3h": 170, "loss_pa": 5, "label": [0.5,4.8,2.6]}
  },
  "circuits": {
    "Deliver": {"unit": "Unit", "system": "S", "fixed_pa": 0, "available_pa": 22, "ducts": {"DA": {"a": "Unit", "b": "East", "k": 0.35}}},
    "Collect": {"unit": "Unit", "system": "E", "fixed_pa": 0, "available_pa": 18, "ducts": {"DB": {"a": "West", "b": "Unit", "k": 0.4}}}
  }
}
```

* `rooms` maps local room keys to selected IfcSpace GUIDs and the design use. Use complete simple outlines and a common base elevation on each storey. Short, unique source numbers are printed on both drawing types and used on Revit rooms. The key map is in `plan.json`. Check all unresolved source items, the other rooms and any ancillary ventilation separately.
* Mark each unit, joint, heater, terminal, hood and duct uniquely. Use short ASCII marks. Device `xyz` is the envelope centre. The three `size` values are local dimensions. Optional `angle` is a rotation in radians about the vertical axis. Supply `selection` for every component. Supply `room` and a proposed Revit note position `label` for each terminal. For a change, revise the actual source positions, effective cabinet sizes, available diameters, fan allowances and affected end duties. Account for transfer or other air paths separately.
* Each circuit contains a single tree rooted at one `AHU`. Use `S` for supply, `E` for return, `X` for separate extract, `OA` for intake and `EA` for discharge. The first three end at a `terminal`, the last two at a `hood`. Intermediate roles are `joint` and `heater`. Specify `duty_m3h` and `loss_pa` at each terminal and hood. One tree per unit and service is supported. Sum inlet and outlet quantities at each unit. The author checks the tree in the physical direction of flow from `a` to `b`. Choose compatible airstreams and check mixing and room balance independently.
* Provide a straight duct between neighbouring elements. The author derives centre ports on facing surfaces. For eccentric connections specify both `start` and `end` in survey metres. Use level or vertical spools normal to the faces. Allow space for the modelled collars. Put a joint at every bend and branch. These are editable coordination fittings with defined connectors and envelopes. Confirm detailed fitting geometry and installed resistance separately.
* Each `k` is the local loss coefficient on that run. `rho` is in kg/m³ and viscosity in m²/s. Per-run `sizes_mm` overrides the general list, e.g. a single fixed neck. Supply a consistent `fixed_pa` and `available_pa` for each tree. Split the pressure basis explicitly where the same fan serves several trees. Include applicable loaded losses and reserves. Pressure budget checks alone do not establish fan capacity. Balancing coefficients need actual device data.

## Read the issue

The author derives duty from the leaves, selects sizes against velocity, friction and face limits and compares the losses on every path. Where needed it increases sizes to minimise added straight surface. The final network is checked again for clashes, new through-wall openings and clear height. Displaced and sloping runs, complex host geometry and oblique wall crossings require separate resolution. Approval of penetrations, slab and shaft coordination, access, insulation, supports and fire review remain open.

`design.json` retains the source values. `plan.json` records the derived service graph, selected geometry, opening requests, pressure changes and original IFC holds. `Air.rvt` is independently reopened. Check `NativeReview/check.json`, `physical-paths.json`, the editable Revit views and the itemized schedules. M-101 onwards show the floors. M-601 onwards give the reopened straight run quantities and circuit pressure calculations. Inspect every AutoCAD plot, room, dimension, arrow and label. A failed operation leaves diagnostics in its destination and no successful `routed-issue.json`. Reissue in a fresh directory after changing the authoritative source.

This output is an air coordination package for review. It does not establish building coverage, product performance, refrigeration or drainage design, annual energy, comfort or field performance. The [full HVAC delivery](SHARED_AIR.md) and independent acceptance gates still apply.

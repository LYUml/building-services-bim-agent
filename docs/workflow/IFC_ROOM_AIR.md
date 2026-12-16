# Partitioned HVAC design from IFC

## Trace the thermal perimeter

The survey checks a gap in the linked wall sections against vertical `IfcSurfaceOfLinearExtrusion` connections in the original space frame. A successful `connection_review` gives the relationship and surface IDs, full-height coverage, wall returns and total internal virtual length. The perimeter must close exactly to calculation precision. Physical segments need actual supporting walls. Contradictory exposure and missing support remain holds. A virtual boundary never authorizes air transfer or physical containment.

Inspect `shading_assemblies` separately. An unrepresented curtain assembly with only independently modelled shading devices can be outside the selected floor. The survey records each device and vertical extent. Selecting its storey or an overlapping height band requires further review. No glazing or shading benefit is assumed.

If the brief supports treating a virtual internal contact as adiabatic, give each affected space GUID and a reason in `ifc.adiabatic_virtual`. Without that evidence the contact cannot be used for this calculation. An optional `ifc.thermal_openings` policy records explicit glazing assumptions. The following example shows both fields inside `ifc`.

```json
{
  "adiabatic_virtual": {
    "<space GUID>": "Study case with an adjacent lobby held at the same setpoint"
  },
  "thermal_openings": {
    "basis": "assumption",
    "source": "Sensitivity using the gross opening as an upper bound on glazed area",
    "single_contact": true,
    "door_fractions": {"<exterior door GUID>": 1.0}
  }
}
```

Use `opening_contacts` in the survey to check the original links. With `single_contact`, a multiply linked window can be allocated once to the declared room that uniquely contacts the filled opening. Verify the centre, elevation, opening size and adjacent spaces. Conflicting contacts still stop allocation. Fractions apply to measured door opening areas, from greater than zero through one. The door keeps its architectural role and stays outside the window receiver list. Confirm leaf and frame areas, U values and actual glazing separately. Keep the project sources with the saved design.

## Select a storey from the task

Use the same `survey-ifc-air`, `design-room-air` or [delivery](COORDINATION_TOOLS.md#deliver-a-room-hvac-design) command. A named `ifc.scope.storey` still selects that name. When the brief calls for the greatest area of the selected uses at or above the entrance, use this object in its place.

```json
{
  "rule": "largest_selected_area"
}
```

BSA looks for one explicit EntranceLevel in Pset_BuildingStoreyCommon. If necessary, give the designated access level's IFC GlobalId as `entrance_guid` in this object and document its evidence or assumption in `ifc.scope.source`. A contradictory entrance flag requires review. Neither zero height nor AboveGround alone demonstrates access. This workflow covers a single building. It requires storeys with a common basis for elevation and usable space sections on every competing level.

Map the relevant occupied uses in `uses` and exclusions with their reasons in `exclude`. This rule ranks only rooms selected by the brief. A map limited to offices cannot establish the largest floor across all occupancies. Every candidate level must have resolved uses. Overlapping selected areas, disputed selected space geometry or missing information block the decision. Supply sufficient evidence before retrying.

Check `storey_evidence` in survey.json and `selection` in scope.json. The study recomputes areas from the room sections in square metres, compares sums at six decimal places, then uses lower elevation and IFC GlobalId to break ties. It retains the competing storeys, room decisions and reasons. The selected scope passes through the normal split or approved shared workflow. Check the Storey selection page of Performance.pdf and the original brief before accepting a design.

## Unfilled wall openings

Run `bsa coordination survey-ifc-air source.ifc --out survey` or `bsa_survey_ifc_air` with the source IFC and a fresh directory. Read `void_review` in survey.json. Match its opening GUID, wall, relation, representation, section elevation and plan envelope to the source. The counts `void_exclusions`, `void_holds` and `rooms_at_voids` refer to openings, unresolved openings and distinct affected rooms respectively. The drawing and analysis axes follow the building survey.

* A Body needs an intersection with material on its own wall. A Reference needs a clear opening core with both jambs on that wall. The geometric witness looks at up to eight wide vertical bands. A separate bounding box is ignored. Adjacent vertical prisms may form one opening when their extents match, the profiles join and no material overlaps.
* An `exclude` record reserves the full rotated envelope as a `WALL_VOID` obstacle. No second subtraction, door, glazing or airflow allowance is generated. The exclusion is conservative and may exceed the feature. A `hold` retains the source conflict and blocks thermal design until it is resolved.
* Rooms touching the exclusion or sharing its frontage on the declared wall need confirmation. Where frontage cannot be separated reliably, every overlapping room declaring that wall stays in review. Named room selection reports `unfilled_void`. The separate ventilation survey also checks extract and potential makeup rooms. Resolve the intended enclosure or infill in the architectural source before relying on that boundary for loads or transfer.

The survey does not establish free passage, fire separation or permission to reuse an opening. Keep the original survey and make any authorised correction on a new source revision.

### A wall and its opening appear on different storeys

Inspect `void_review[guid].host_review`. The full height ranges of the declared wall and closed Body are in world metres. A positive `section_contacts` row gives a candidate wall, section elevation and intersecting area at that elevation. The search uses mid-height wall outlines to shortlist candidates. A missing entry cannot prove absence of contact. BSA keeps the original host and relationship.

For [round-duct coordination](ROUTED_AIR.md) in a section without declared rooms, the disputed Body must clear both the entire declared wall and the vertically bounded cell by more than 1 mm before the cell can proceed to use confirmation. This is a model comparison tolerance. Read both gaps in `coordination.separated_openings` and `plan.json` under `room_cells`. A reference, unknown range or contact on the declared level stays on hold. At the actual elevation a direct touch or overlapping frontage on another witnessed wall also blocks selection. A closed disputed Body remains an obstacle to equipment, ducts and insulated pipes on all levels. Resolve construction tolerances and source conflicts separately.

## When the export omits room boundaries

For wall-only floors the survey resolves jambs, wall contacts, floor support and soffits in IFC world coordinates. It then rotates the completed sections to the same north frame as the rest of the survey. When a rotation is present, use the new `-P` cell identifiers from the survey and confirm them against the plate. A previous `-C` selection could address a different cell after sorting in the new frame. With no rotation the existing identifiers remain valid. Partial faces and unfilled openings still need review.

Start with `bsa coordination survey-ifc-air building.ifc --out inventory` or `bsa_survey_ifc_air`. Inspect `wall_sections` in survey.json. The counts for geometry errors, missing boundary assignments, inferred spaces and candidate footprints are separate. An empty geometry error list alone cannot clear a room.

* With explicit spaces but no boundary relationships on a storey, BSA compares **every** space section to the enclosed cells left by full wall footprints. It excludes the unbounded exterior. The test uses a one-micrometre calculation grid with no gap repair. Wall sections must be constant and cover the room height. Opposite wall faces, neighbouring spaces, external wall flags where present and individual hosted window openings must agree. A partial export keeps its existing references. A failed storey remains unresolved.
* Each recovered wall records its IFC wall identity, contact length, inferred exposure, `kind=INFERRED` and a null relationship ID. Retain the original IFC. Check the proposed classification against the architecture, including courtyards, unrepresented partitions, roof profile, slabs and actual enclosure. The normal split and shared-air entries carry this evidence into design. Both reports disclose the inference.
* If the IFC contains walls without spaces, a review-only survey uses wall body sections on the storey active at a reference 1.2 m above the storey placement. This is a screening assumption. Review the stored polygons, enclosed islands, areas, wall IDs and missing geometry. The cells may include a shaft, void or entire private dwelling. No identities, uses, heights, people, loads or equipment are assigned to them. Supply a verified spatial export or an independently checked space schedule with geometry before sizing services.

See the [controlled boundary omission experiment](../../benchmarks/independent-hvac/README.md#missing-ifc-boundaries).

## Compare room outlines and quantities

When IFC products belong to a space, the survey follows a single explicit containment and aggregation path to the storey. The relationship IDs remain in `elements[].storey_path`. A missing storey, multiple parents or a cycle cannot be resolved from the nearest elevation.

For a space with a failed horizontal cut, or a cut that cannot reproduce any of its declared gross and net floor quantities, BSA checks for an explicit IFC FootPrint. See `area_review` in the normal survey and `Footprints.pdf` with the reports profile. Use the space GUID and STEP number to find the source. Each panel overlays the plan and the mid-height body cut at one scale. The difference is their symmetric difference, including offsets even when two areas are equal. Matching compares one declared quantity per name in square metres with an allowance of one micrometre times the perimeter plus one square millimetre, expressed in SI units. This numerical check cannot define an acceptable construction tolerance.

* A valid cut stays in the model. A sloped ceiling, shaft or change of section can explain a different plan area. Check the room profile before using either value.
* A failed cut can retain an outline for review when a single horizontal plan and matching body base are available. In that case `section` is `footprint`, `section_m2` records plan area and the body extent is for identification only. Net area, gross area, extent and declared height remain separate. No clear height is inferred. Review any geometry error even when the plan area agrees with the quantity.
* A selected room with an outstanding comparison blocks both shared and split design. Other floors keep their existing eligibility, subject to geometry and boundary checks. An unselected space is never substituted for a held room. Resolve the source conflict and survey again before authoring.

The retired social services building provided 70 declared spaces. The original mid-height survey read 65 cuts. Five additional space records now carry plan geometry only. Twenty comparisons required review, including sixteen with at least one matching plan quantity and two with conflicting heights. The IFC relationships identified a storey for 77 more products. Of those, 75 had readable sections and two walls still failed geometry checks. Across the building seven wall geometry issues and 32 unfilled wall openings remained. The survey did not establish any of the 70 missing boundary assignments. No occupied area or system was approved from the comparison.

## Survey buildings exported without spaces

When the source contains no readable rooms, run the same `survey-ifc-air` command without a brief. Keep the source model unchanged. Mid-height wall footprints can leave every space open when the exporter cut the insert into the wall body itself. Inspect `enclosure_review` in `survey.json` and `Enclosures.pdf` with the reports profile. The geometry and candidate references remain available in the section profile without ReportLab.

For each analysed storey BSA takes a common cut at the wall survey elevation. It admits only filled voids with a unique wall host in that section and contact at both jambs. It never closes a gap by expanding a neighbouring wall. Each opening records the fill, void and wall GUIDs. Incidence requires a unique boundary on each side of the opening centreline. The unbounded component is identified separately. Areas are gross plan sections between cut walls. Columns, shafts, overhead obstructions and suitability for occupation still need checking. A door contact is insufficient evidence for a usable passage, escape path or air transfer route.

Cell IDs refer to one source and cut. Check the source hash and elevation before using them. The summary separates wall-only candidates, section cells, cells with door contact, unresolved section observations and actual IFC rooms. A cell without label space remains listed in the JSON. Body envelopes, unresolved fills and unfilled architectural voids stay in the evidence. No editable design or assigned room programme is released from the section survey alone.

### Check a section for air coordination

Read `vertical_review` and each cell's `vertical` evidence. BSA projects outward horizontal faces of closed IFC solids with opening subtraction enabled. It looks for the highest supporting floor below the cut and the lowest soffit above it, combining contacts at the same height. The level comparison allows 1 mm for model coordinates. That allowance does not set a site tolerance. A hole, a partial lower ceiling, a stepped floor or an intervening beam can prevent a height from being reported. Check the surface GUIDs, uncovered areas, possible intrusions and any failed geometry separately. A structural soffit alone cannot establish a suspended ceiling.

In `Enclosures.pdf`, compare the highlighted cells with the original model. Read `coordination.reason` for each held cell. A `needs_use` cell has passed the geometry screen for [routed air coordination](ROUTED_AIR.md#use-a-section-when-the-ifc-has-no-spaces). Supply its use and the source or assumption supporting that use before authoring. Unresolved sections, missing room data in an IFC that declares spaces and unverified architectural uses cannot establish whole-building coverage or design loads.

For an IFC ceiling exported as a horizontal face-based surface, inspect `vertical_review.ceiling_surfaces`. A `limited` cell needs complete supporting and overhead faces independently of the ceiling. The lowest sheet or coplanar set must cover the cell. Holes, partial coverage, overlapping sheets, ambiguous identity, obstructions extending below that limit and unresolved ceiling geometry block the selection. BSA uses the surface only to restrict overhead space. It supplies no material thickness, support details or access allowance.

Read `vertical.below_ceiling_m` for the interval to the sheet and `height_m` for the interval to the soffit. Check `overhead_bodies` for beams and roof volumes kept inside the exclusion. Recheck other services and site clearances separately. The enclosure plate counts ceiling-limited cells separately from those bounded without a surface restriction.

On a retired residential development case, the IFC had no room objects. The original wall-only survey yielded five closed components. The same-plane review found 197 enclosed regions on five levels, 182 with door contact. Each of the three upper residential storeys contained 36 door-linked regions. The section review reported 210 unhosted product envelopes, one missing jamb contact and one ambiguous incidence. The source survey separately retained 68 unfilled wall openings and the absent room register. All five A3 plates were viewed. The output remained on review. There was no verified room count, use, headroom or airflow allocation.

If the [direct split screen cannot serve every selected room](SHARED_AIR.md#when-a-direct-split-cannot-serve-the-floor), provide a permitted `shared_alternative` and project EPW to the normal room-air commands. Keep unknown uses, geometry and product capacity questions on review.

### Paired cuts through a double wall

On exports without usable space records, inspect `paired_openings` and the cell's `coordination` in survey.json. The original unfilled opening entries remain visible. The plan marks aligned cuts with an X and shades cells requiring joint selection blue. A `needs_group` cell can enter [routed air](ROUTED_AIR.md#coordinate-both-leaves-of-a-wall) only together with every cell under `select_together`. The MCP counts `cells_requiring_group` separately from `cells_awaiting_use`. A geometric alignment alone cannot clear another hold on a cell.

The check covers unfilled rectangular floor-level Body openings on different host walls with known thickness and matching jambs. BSA checks the gross and subtracted sections and rejects conflicting elements even if their assigned storey differs. The cavity must clear a 20 mm probe overrun plus the 1 mm survey allowance and cannot exceed the thinner leaf by more than that allowance. These are limits of the geometric check. The survey assigns no thermal connection, access right, fire rating or transfer airflow.

## Starting from a named storey

Use the original IFC and a project brief with the split system, equipment references, loads and simulation inputs. You can replace the GUID schedule in the `ifc` block with a storey and a project glossary. This development excerpt selects all offices called Buero on one storey. Set the exclusions and criteria from your own task. The [room programme](OCCUPIED_ROOMS.md) supplies the people, heat gains and outdoor airflow assumptions.

~~~json
{
  "ifc": {
    "building": "KIT Institute",
    "source": "KIT IFC Examples / AC20-Institute-Var-2.ifc",
    "credit": "Institute for Automation and Applied Informatics (IAI) / Karlsruhe Institute of Technology (KIT). HVAC study.",
    "scope": {
      "storey": "2. Obergeschoss",
      "source": "Development brief. Condition all offices on this floor.",
      "match": "first_word",
      "uses": {"Buero": "OFFICE"},
      "exclude": {"Flur": "Existing corridor services retained", "WC": "Separate exhaust scope"}
    }
  }
}
~~~

The storey name must resolve to a single level with spaces. Matching folds case and normalises whitespace and Unicode. Use `full` for complete room labels. Choose `first_word` only where the project glossary defines use by the leading word. The reader preserves Pset_SpaceCommon.Reference, LongName and ObjectType and checks their matches together. A missing match or conflicting assignment holds the entire storey. Room numbers are identifiers. No use is inferred from them. An optional `ifc_sha256` must match. A named scope and a GUID selection cannot be combined.

~~~powershell
bsa coordination survey-ifc-air building.ifc --brief brief.json --out inventory
bsa coordination design-room-air building.ifc brief.json --out plan.json
bsa coordination issue-room-air building.ifc brief.json --weather climate.epw --out issued --revit $revit --runner $runner --autocad $autocad
bsa coordination review-room-air building.ifc brief.json issued --out review
~~~

The issue and review commands accept the original IFC directly. The optional inventory and plan are useful for inspecting decisions. Equivalent MCP tools are `bsa_survey_ifc_air`, `bsa_design_room_air`, `bsa_issue_room_air` and `bsa_review_room_air`. Use the same IFC and brief throughout one issue. A changed brief requires a fresh scope. A successful issue snapshots the prepared model with `ifc_scope` under `inputs/building.json`. Review from the IFC recomputes the survey before comparing the issue hashes. Keep the original IFC unchanged.

On a hold, the survey and issue return `status=review` with records in survey.json and scope.json. The design command saves the review at the requested path and returns a null plan. Check the status before continuing. No partial room list is sent to Revit. The example floor has 17 offices, of which 13 lack a direct facade route. With a split-only brief this stops before issuing.

### More than six installations on a level

The survey records `sheet_capacity` for information. Model the whole scope together, including the cumulative noise at receivers. The issue command groups nearby installations into pairs of drawings with up to six rows each. M-001 links to its own M-501 sections, M-002 to M-502 and so on. The `drawing_sets` register in issue.json and the performance report give the source floor, part number and room marks. Installation plans from M-101 keep their parent references. An issue can hold up to 99 plan pairs and 99 installation plans. Check the report and each plotted pair before accepting. Use `bsa_review_room_air` to replay coverage from the original scope and read the schedule positions from AutoCAD exports.

Room loads use section areas. The report lists declared IFC net and gross areas separately where explicit SI square metres are available. Check the applicable area definition before using the occupancy calculation. Exterior wall lengths follow the room perimeter intersected with the full-height physical walls referenced by IfcRelSpaceBoundary. Unresolved, mixed, incomplete and overlapping wall assignments require review. This method assumes one exposure per referenced wall within a room and a full-height uniform wall profile. The room-duty sum precedes selection margin and lacks diversity. Nominal capacity and a surveyed straight mounting axis are preliminary screens. Retain project verification of equipment, substrate, outdoor air, exhaust, clearance, weather and actual flow.

## Screening and revising the outlet

For named-storey tasks inspect `outlet_review` in plan.json and the single-outlet table in Performance.pdf. Each horizontal or vertical line of sample points can intersect a throw circle over at most one diameter. The smaller sum of the two sets of line maxima bounds how many points one outlet could possibly cover. A bound below the required count rules out moving that model alone. Passing the bound still requires testing a real layout. The count estimate assumes an unchanged radius per jet. Multiple outlets need new branch flows, throw, pressure and connection checks.

The default named-storey search includes TMRA, TMS20, TMS24 and OMNI24. An explicit `split.terminal_models` limits the search. For a named storey with `split.low_tap_reach`, the solver checks the L fan curve with the H trim under clean and loaded conditions by default. Explicitly setting `low_fan_network` to false leaves L diagnostic only. True also includes L in the reduced-speed score. A missing intersection remains unresolved. Check low_duty in the outlet review, including the worst coverage at centre and both setting-out limits. The position tests keep the duct length fixed.

For a revision, pass the preserved issue directory as `revise_from` and a fresh destination. Among retained simultaneous options, failed fixed-flow checks take precedence over unresolved L checks, then the number of changed rooms and the number of changes involving relocation. Recheck the retained rooms, reasons and before/after duty in revision.json, and the returned physical BCF marks from `bsa_review_room_air`. The L fan curve intersections are separate from the fixed cooling flows. Inspect both conditions even if all fixed flows pass.

TMS24 uses a proposed side-entry box with a 355.6 mm inlet, 304.8 mm nominal bottom neck and a lay-in module 520 mm below the soffit. Its pressure calculation includes the project loss coefficient for the turn and transition. Validate that coefficient, the ceiling, support, access, insulation and an actual plenum before installation. Check the supply tag, service sheet, clearance and balancing allowance after a substitution. Catalogue NC, unit sound pressure and receptor estimates are separate quantities. Confirm installed throw and noise in the field.

OMNI24 has a 254 mm side inlet and nominal bottom neck. The BSA envelope uses a 520 mm supply drop with a 6.35 mm projection. Confirm the change in ceiling depth relative to any return or adjacent TMS20 panel. The manufacturer curve applies to at-ceiling isothermal operation. The coverage check cannot establish non-isothermal air motion or occupied-zone comfort.

## Comparing a change in use

For a new named IFC study the zone calculation now uses one-minute steps. Reported temperatures and relative humidity still represent hourly simulation output. The other workflows retain four steps per hour by default. A project may specify a positive integer divisor of 60 in `simulation.zone_timesteps_per_hour`. Use the same resolution for both issues. If an older study used 15-minute steps, keep its results intact. Reproduce at four steps per hour, or reissue both designs at the chosen resolution.

Change only the relevant `room_program.rooms` record using its surveyed source identity and a stated basis for the new occupancy. Pass the original issue directory as `revise_from`. Compare the room load components, ventilation provision, regenerated selections, editable duties, pipe sizes, condensate route and setting-out coordinates. Inspect revision.json for changes in retained rooms. A threshold crossing in another room deserves investigation even when a building total or a rounded percentage is unchanged. Keep the previous issue and failed comparisons.

Where the brief supplies `control_study`, the workflow evaluates the authorised setpoints on both the primary and alternate equipment assumptions. Check the temperature resolution of the proposed controller and confirm occupied-zone conditions. Time resolution, assumed air speed and actual performance are separate evidence.

## Starting from a GUID schedule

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

## Before routing in Revit

Both `bsa_issue_room_air` and `bsa_issue_plant` use this check automatically. Revit regenerates the batch of family instances before BSA measures their insertion points, applies the calculated translations and rotations, and regenerates again. BSA then matches **every planned end** to a physical family port by instance, service domain and position. Each port must have the planned nominal diameter and can serve only one end. This applies to the round ducts and, where present, liquid, gas and gravity drain pipes produced by these issuers.

Inspect `placement` in `reopened.json`. The `translations_m` vectors describe placement corrections in the internal Revit coordinate frame. The port records identify the mark, run, side, instance-local connector ID, diameter and residual distance. Position tolerances follow the native routing checks, 0.03048 mm at duct ends and 0.06096 mm at pipe ends. Diameter tolerance is 0.01 mm. These are software matching tolerances.

On a placement error Revit rolls back the service transaction before creating any run. The failure receipt keeps the list of findings. Check the level, rotation and family origin for placement errors and check the family definition and design for ambiguous or unused ports. Preserve the failed folder. Reissue from the corrected sources into a fresh folder. A successful match still requires physical connection, flow, clearance and independent checks after reopening.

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

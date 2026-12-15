# Dedicated room ventilation with ducted splits

Use this option for occupied rooms with direct exterior access on one surveyed IFC storey. Each thermal room receives one outdoor supply and one exhaust, independent of the number of indoor recirculation units. The design assumes unconditioned outdoor air, equal constant volume in both directions and no heat recovery. Wet exhaust, pressure cascades, transfer through other rooms and central air handlers require separate treatment.

## Start with the project brief

1. Select rooms through `ifc.scope`. Check the room boundaries, heights, openings and physical external walls. Enable `split.all_storeys` and `split.whole_window` for the receiver survey. Keep the source IFC intact.
2. Specify occupied and operating hours, the room programme, outdoor air rule and each fan's clean pressure and efficiency. Use the project weather file. Confirm the assumed air density, free height and split equipment criteria.
3. Include a `split.balanced_ventilation` object. The [development input](../../benchmarks/independent-hvac/direct-ventilation.json) shows the fields and units. Replace its assumptions with project criteria. Record the basis and source for the design, the equipment and the added filter resistance. Fan curves use m³/s and Pa. Sound powers are A-weighted. The fan offset runs out from the internal wall face. The hood offset continues from the fan centre. Confirm the exterior working space and support for each installation.
4. Run the normal commands in the selected project workspace. Use fresh output paths. The design command previews the selection. Delivery solves again from source, writes the native files and reopens the transferred package.

~~~powershell
bsa coordination design-room-air building.ifc brief.json --out selection.json
bsa coordination deliver-hvac building.ifc brief.json --weather climate.epw --out issued --revit $revit --runner $runner --autocad $autocad
bsa coordination review-room-air building.ifc brief.json issued --out review
~~~

The MCP tools are `bsa_design_room_air`, `bsa_deliver_hvac` and `bsa_review_room_air`. Keep the manifest digest outside the package for a [later revision](SPLIT_REVISION.md).

## Read the design and its limits

* On M-001 check the people and outdoor duty for each thermal room. M-301 onwards locates the room grilles, fans, weather hoods and penetrations. Follow VS from the outdoor intake to the room and VX from the room to the discharge. Check the wall and section against the original architecture. M-101 onwards and M-501 onwards show the split installations and pipe sections.
* For each straight route BSA tries supported bores, wall locations, fan sizes and offsets. It checks access, headroom, obstructions, other reserved systems, grille separation, intake distances and combined window sound. Only axis-aligned external wall sections are supported. The first coordinated solution is conditional on the candidates and search limits of 50,000 branch visits and 256 complete layouts. An exhausted search requires review.
* On the ventilation page of Performance.pdf, path pressure includes duct and component losses. Balancing absorbs the difference up to the specified clean fan duty. Loaded duty retains this loss and adds the stated filter penalty. Spare pressure remains after the specified reserve. The clean fan energy is already in the annual HVAC total. The loaded check is a separate operating condition.
* Inspect the original and reopened RVT, native flow cells, DWGs and plots. Each wall opening needs eleven independent geometric readings across the aperture and wall returns. Proposed penetrations remain coordination topics even after these readings pass. Host geometry represents the surveyed context. The job keeps the source IFC and proposed MEP elements separate.
* Compare the report against the physical path and check both fan powers against the hourly zone meter. For the additive outdoor air study the separate reader runs with `python benchmarks/independent-hvac/check_direct_ventilation.py issued`. It uses the stored native exports and the EnergyPlus SQL. It does not open or edit a host file.

The arrangement still needs product confirmation, supports, structure, fire stopping, weather protection, frost assessment, local draught and indoor noise checks. Window sound and separation are screening calculations. Confirm re-entry under the project wind conditions and measure the commissioned flows. Never use a development fan curve as a manufacturer rating.

## When the cooling layout blocks fresh air

The solver first uses the existing wall positions. A room with no separated path pair triggers a second pass closer to the ends of the clear wall bands. If the cooling installation still blocks a pair, BSA checks the retained cooling alternatives against both paths, then solves the whole floor again. The original footprint, air distribution, receiver and revision checks still apply. See `ventilation_reselection` in the floor result for the first choice, reason and retained candidate count. The final ventilation plan lists `refined_wall_bands` where a second pass was needed.

Re-selection can prune a room once. It stops if the options still conflict. Per-circuit screening is conservative and the search can miss feasible solutions outside the retained set. A subsequent move to reduce wind exposure also needs feasible outdoor air paths and must preserve the combined sound bound. Read the siting evidence to see a rejected move. M-501 onwards includes fans and hoods in the combined window result.

Dimension placement can consume the only readable position for a fan tag. The annotation pass can undo its own work and reserve labels first. All marks and all aligned dimensions must fit. Check the plots at the stated scale, including the sheet references when more than three rooms require ventilation.

## Allow for installation error at weather hoods

If the project specifies a maximum axial displacement, give `split.balanced_ventilation.hood_tolerance_m` in metres and cite its basis in the source. For example, 0.02 allows each hood to move up to 20 mm either way on the straight horizontal duct between fan and hood. Omitting this field checks nominal positions only. The wall opening, fan and condenser must stay fixed.

BSA reserves a larger footprint for each moving hood and spool. It subtracts two allowances from horizontal intake to exhaust separation and one from intake to condenser separation. The receiver calculation reduces the shortest three-dimensional distance from each moving source to each window by one allowance and combines all concurrent sources again. These conservative bounds allow different directions at each window. They do not predict contaminant transport.

Check M-301 onwards for nominal values and limits. The section sheets and issue comparison use the governing sound bound. See `balanced_ventilation.noise.hood_allowance` in `services.json` for each window and spool. A spool must retain at least 150 mm of straight length and enough balancing pressure to absorb the added friction. Re-trim each branch to its design flow on site and verify the installed clearances, filter condition, fan operating point and sound. Changes to the direction, fittings, duct size or stationary equipment require another design check.

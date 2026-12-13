# Revise a native split issue

Use the host-selected project workspace. Keep the issued directory intact. The model and brief for the new run are the current design sources. BSA writes the new issue in a fresh directory. The previous issue remains available for comparison or rollback.

~~~powershell
bsa coordination design-room-air changed/building.json changed/brief.json --revise-from original --out proposal.json
bsa coordination issue-room-air changed/building.json changed/brief.json --weather climate.epw --revise-from original --out revised --revit $revit --runner $runner --autocad $autocad
~~~

The optional design command previews the decision. The issue command replans from the inputs. Pass `revise_from` to `bsa_design_room_air` or `bsa_issue_room_air` over MCP. Keep this mode separate from `proposal` and `refine_from`. Solar-control refinement compares unchanged inputs.

* The issue stores a private copy of the survey and brief under `inputs`. For earlier issues, the original building.json and brief.json may also be found beside the issued folder. All referenced files must still match the previous issue manifest. The hashes check internal consistency. They do not authenticate the publisher.
* Use the same building, reference frame, weather, room IDs and storey mapping. Submit an updated survey from the architectural source when geometry changes. A stale station table or room inventory stops the run. A changed survey may renumber occupied positions.
* The solver checks each previous installation against the current design and reintroduces valid layouts into the simultaneous search. It minimises changes under the joint sound and clearance limits, then applies the existing score to ties. A minimum is conditional on the generated candidates. The solver can change a previously feasible station to resolve a joint constraint.
* The new RVT is a fresh model. Compare physical positions, sizes, flows, identities by mark and operating conditions. Revit element identifiers can change between files. Inspect `revision.json`, `issue.json`, the before/after page of Performance.pdf and both native plots. A hold blocks acceptance. Awaiting visual review still requires inspection, project approvals and field checks. An earlier issue may no longer fit the current building.
* Results cover the requested split retrofit, including all surveyed exterior receptors when enabled. No structural or discharge approval follows. This mode cannot carry forward conditional glazing amendments, change the room list or adjudicate compliance for an entire building.

## Reading and checking the installation plans

When the floor plan scale denominator exceeds 50, `bsa_issue_room_air` adds enlarged plans from M-101. Find the detail numbers on the overview, in the Performance.pdf installation plan index and in `issue.json` under `installation_plans`. A detail keeps the survey coordinates in model-space millimetres. Adjacent architecture is clipped at the view edge. The service overview currently covers at most six rooms per floor. Each enlargement groups up to three rooms, keeping each installation together.

Use the aligned dimension for the supply-to-return centre spacing and the schedule for equipment setting out. Check the family origins and nominal envelopes against actual submittals. Pipe lines are plan projections. Use the service sections from M-501 for falls and lengths. Verify support, access, structure and drainage at the site.

Retain all native files, reopened exports and plots. Run `bsa_review_room_air` against the issued folder to check the detail index, measurements, label placement, service endpoints and equipment positions against the saved Revit evidence. A changed design needs a new issue. Review the native plots visually, including reading direction, clarity of leader endpoints and correspondence with the floor plan.

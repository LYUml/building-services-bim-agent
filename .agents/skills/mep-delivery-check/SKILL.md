---
name: mep-delivery-check
description: Audit building services models, drawings, calculations, CFD evidence and reports before delivery. Check room and terminal duties, physical supply paths, service clearance, native critical pressure loss and changed connections.
---

# mep-delivery-check

For IFC, DXF, Blender, Rhino, MOOSAS, gbXML or a coordination sheet,
follow [model exchange and sheet replay](../mep-ifc-authoring/references/model-exchange.md).
Report conversion fidelity and engineering findings separately.

For a supply-air design review, start with the source room schedule, ordered terminal
marks, named supply and discharge ports, and project service dimensions. Use
`bsa_capture_air_design` on the saved mechanical model and link, then
`bsa_review_air_design` on one or more independent captures. Read each terminal
duty and reciprocal path even when the room total agrees. Review the physical
break point, ceiling top, clearance basis and native critical sections. The
[air design review reference](references/air-design.md) covers inputs, evidence,
comparison boundaries and CLI replay.

Use `bsa_admit_air_case` to put an authorised capture through the review gate
for later reuse. Require `published=true` before treating its scoped rooms as
reviewed. Check `bsa_audit_model_case` and inspect the `exceptions` section
for unresolved room associations. A geometry-only IFC match does not establish
design flow, service access or a continuous physical supply path.

For supply-air plan labels, use `bsa_verify_duct_flow_labels` when a reopened
DXF, an independently sourced airflow tree and the drawing layers are available.
Pass centreline layers, label layers and justified endpoint and label tolerances
in metres directly as `binding`, or supply an existing binding file. Inspect the
section and leader target when the unit total appears on a branch. An ambiguous
target stays pending. See the connections reference for manual checks and CLI replay.

When reusing a report or drawing from another assignment as a style reference,
check the current brief independently for deliverables and acceptance criteria.
Carry over layout, typography and section structure where applicable. Bind
every engineering value and claim in the new deliverable to its own sources.
If the user has retained a main solution, keep comparison cases in the
agreed appendix and identify whether each case was adopted.

## Review an existing MEP drawing

For a scoped repair, match the issued record to the affected plan callouts and
schedule cells, including their units. Reopen the saved DWG and compare those
entities and their neighbours. If conversion changes unrelated records, round-trip
an untouched copy through the same engine to distinguish conversion effects from edits.

Use the configured native plot capability for visual acceptance. A service that
only saves and reopens DWGs leaves the native plot review pending. Record that
limit alongside the completed entity checks when the host cannot plot.

Read the reference that matches the requested decision. Local links are relative
to this skill. MCP clients can read the same files under
`bsa://skills/mep-delivery-check/references/{topic}` using the topic in each link.

- [Connections and placement](references/connections.md) covers changed routes, duct and terminal labels, saved schedules, electrical contacts and IFC joints.
- [CFD evidence](references/cfd.md) covers simulation inputs, convergence and smoke-layer results.
- [Release review](references/release.md) covers handovers, native reopening, scale, sheet reviews and dependency checks.
- [Domain checks](references/domain-checks.md) covers calculation, BIM, HVAC, water, electrical and energy evidence for supported workflows.


## Check a native HVAC handoff

When starting from supported [room HVAC inputs](../../../docs/workflow/COORDINATION_TOOLS.md#deliver-a-room-hvac-design), use `bsa_deliver_hvac`. Check the separate readback, the saved manifest digest and outstanding reviews. A withheld transfer must stay in the working directory. Recheck after any subsequent move.

For supported shared-air and ducted split issues use [the local review package](../../../docs/workflow/COORDINATION_TOOLS.md#local-hvac-review-package). Verify the delivered folder with `bsa_verify_hvac_package` against the producer's separately recorded digest. Review `review_items`, then reopen the actual package model and drawings into a different folder with `bsa_reopen_hvac`. Compare their hashes against the issue. Read every plot and inspect the coordinated sheets, terminal schedules, native services and report. Preserve the earlier issue for a separate revision check. File integrity alone cannot confirm an engineering result.

For [routed annual packages](../../../docs/workflow/ROUTED_AIR.md#deliver-a-simulated-layout) check both receipts and the separate native capture with `check_routed_package.py`. Check missing plant and ventilation paths and occupied capacity limits even if both thermal cases passed. Keep the issue digest for simulation replay.

## Review partitioned residential HVAC

For a normalized metric building, project brief and matching EPW, use `bsa_design_room_air` to prepare a plan and `bsa_issue_room_air` to issue it. The issuer can also plan automatically. It verifies native connections before annual comparison, marks extra review items on the drawing and writes `Coordination/Coordination.bcf`. Inspect every plotted sheet. A passing room-average comfort result still needs local air speed and product evidence.

For a separate conditional solar-control option, supply the original issue directory as `refine_from` with a new output directory. Keep the original building, brief and weather. Omit `proposal`. Verify the four annual runs, the affected window assignments and the notes on the reopened rooms and plotted sheets. Keep the original score. Require glazing, daylight and buildability evidence before recommending a change.

To audit an existing unchanged issue without launching the hosts again, use `bsa_review_room_air` with the original model, brief, issue directory and a fresh output path. Read the BCF with `bsa_read_bcf` and the issue's `reopened.json` receipt or the corresponding IFC. Check unresolved selections. Treat tolerance-dependent or incomplete room enclosures, reservation intersections and sensitivity failures as open issues. Source methods and limits are in `docs/REUSE_SURVEY.md`.

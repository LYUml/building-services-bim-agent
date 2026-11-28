---
name: mep-regulations
description: Select source-pinned jurisdiction rule packs and bind supported MEP calculations to scoped regulatory checks. Use for local-code applicability, Hong Kong electrical, lighting and supported HVAC/water-pipe checks, and regulatory workflow gates.
---

# MEP jurisdiction checks

For the optional source-pinned electrical gate in the water/pump/electrical
handoff, read docs/power/COUPLED_HK_ELECTRICAL.md. Check the unchanged original baseline
project, whole declared origin-to-equipment paths, explicit 2025 edition and
applicability facts. Missing scope or an exceeded deemed-to-satisfy path blocks
coupled revision/drawing; it is not automatically statutory noncompliance.
Use independent phase radials only with explicit dedicated returns; preserve
actual phase labels and reject shared-neutral/multiphase coupling assumptions.
Do not apply the HVAC water-pipe pack to domestic water or infer full HK compliance.

For a verified common saved-native water result,bsa.module_water_rules is a
CLI/API and workflow consumer of the existing HVAC water-piping rule method.
Resolve its exact derived-input/report refs;do not supply replacement speed or
friction. Require explicit density/fluid,code-diameter,control,edition and scope
bases for every pipe. This is BEC air-conditioning water scope,not domestic-water
compliance. Known breaches stay fail;unknown/missing official sources stay pending.
Run its verifier and preserve regulatory_compliance:not_established. Automatic
workflow dispatch now uses module_water_rules depending on the exact passing
native water module. Use requires_pass for intended downstream tasks;unknown or
missing sources remain pending,and upstream failure produces no rule report.
Delivery verifies actual producer/basis/pack/source identities. Supported saved-
view gates require the same authoring producer;legacy replacement inputs reject.
Use examples/modular/build_water_rules_inputs.py for a source-only public trial.
Typed common rule output and full conformity remain unfinished;see docs/platform/MODULES.md.

For office LPD using completed neutral module spaces,use spatial_lighting_rules
with depends_on on the exact module_exchange task. Read docs/platform/MODULES.md. Basis
must cover every neutral GUID and omit replacement area;full-output fixture W,
edition and statutory internal-area applicability stay sourced assertions.
The adapter reuses the existing pinned office rule method;missing facts/sources
stay pending and exceeded criterion stays fail. Gate intended downstream tasks
with requires_pass. No circuit,photometry,controls or full conformity is inferred.

For flexible-duct main-distribution,fire-boundary and direct-damper restrictions,
select regulations/hk/flex-routing-2026.11.11/pack.json and read
docs/air/HK_FLEX_ROUTING.md. The existing regulations adapter derives counts from
individual sourced connection declarations;unknown endpoints,crossings or
completeness stay pending. Known forbidden conditions stay visible even with an
incomplete inventory. This is sourced-assertion checking,not native/installed
classification. Keep the separate length/product/edition requirements and full
fire/HVAC scope;intended downstream tasks require this check explicitly.

For Hong Kong building sanitary stacks, read docs/water/HK_DRAINAGE.md and the pinned BD APP-164 evidence. Review November2023 edition and paragraphs3/4 works applicability explicitly; do not infer them from today's date. Workflow drainage_connections checks declared individual fixtures under 2(d)/(e), using total building storeys or explicit podium-only/basement-only counts, not stack served-floor counts. Offsets are relative to the stack's manhole-discharge floor, not an assumed ground floor. Use drainage_stack_demand with depends_on on that exact producer for source-bound DU aggregation, and requires_pass for intended downstream work. The limited floor check can pass while full-stack routing/inventory stays pending. These are scoped source-facts adapters, not a complete drainage rule pack or saved-model compliance check; preserve offset, ventilation, trap, capacity and remaining statutory requirements.

For ordinary flexible air-duct connection length, select `regulations/hk/flex-length-2026.11.10/pack.json` with the existing `regulations` task and read docs/air/HK_FLEX_LENGTH.md. Require sourced complete installed-length inventory, applicability and edition decisions; a plan-distance result must not populate the installed-length metric. Keep the prior Director-agreement exception path, product testing and fire-boundary/damper restrictions separate. Gate intended final delivery with `requires_pass` on this check when applicable; a numerical duct/throw pass does not override pending regulatory evidence. Coursework criteria and additional jurisdiction checks remain distinct requirements.

For combined rectangular scoped delivery, require rectangular_drawing gates on both same-producer ifc_clash and rectangular_fan_regulations. scripts/run_rectangular_hk_fan_delivery.py is an executed synthetic composition showing native positive release and exceeded/unknown-source blocking; use it as a wiring example, not as a substitute for an actual brief or complete HVAC acceptance. The --elbow mode also executes fixed-section curved chains with these gates; synthetic velocity/K/power values are not product evidence. Read docs/air/HK_FAN_POWER.md; context fan boxes do not authenticate the electrical inventory.

For a native rectangular supply-flow denominator use rectangular_fan_regulations depending on the exact rectangular_model_design or rectangular_network_binding producer. Omit supply_design_airflow from basis; it is freshly derived after saved geometry/port/report checks. Require sourced whole-supply design-flow correspondence and independent drawn electrical motor/inventory evidence. Wrong-producer drawing gates and replacement flow/model inputs reject. Read docs/air/HK_FAN_POWER.md; this binds flow only, not fan selection, operating point or full conformity.

For conditioned-space CAV/VAV base fan power, select fan-power-2026.11.10 and read docs/air/HK_FAN_POWER.md. Require sourced complete supply/return clean-condition drawn electrical motor W, supply design L/s, scope/exemption and BEC/TG edition decisions. Never substitute nameplate output, thermal power, duct pressure or Q*pressure. Only the unadjusted <=250 Pa clean-treatment base path is implemented; deductions remain unsupported, unknown data stay pending and exemptions are not whole-HVAC passes. Both official documents must match hashes. This is a sourced-facts check, not native fan/network binding or fan selection; coverage-2026.11.10-fan-power.json preserves remaining gaps.

For separate cable construction/product documents, bind native ClassificationSourceSHA256 to the classification basis and retain SourceSHA256 for the product-limit document, with the same ProductReference. Only absence of the classification key permits legacy shared-source use; explicit empty evidence stays pending and mismatch is rejected. The combined runner --separate-hk-evidence exercises synthetic distinct documents; authenticated extraction and engineering acceptance remain separate.

For a cable physical-route release with the HK table, preserve three separate same-model prerequisites: declared product bend limits, represented-model coordination and three_phase_cable_regulations. A table pass must not override a failed product limit, and a product-limit pass must not clear unknown code applicability/classification. The synthetic continuous runner --hk-sources option composes these gates with one source-linked selection record; --hk-unknown-construction is a retained block control. See docs/power/HK_CABLE_BENDS.md; real vendor evidence, no-damage and full acceptance remain separate.

For saved cable internal-radius checks select hk-cable-bends-2026.11.10 explicitly and read docs/power/HK_CABLE_BENDS.md. The official CoP 2025 25C(1)(h) table is scoped to sourced LV/PVC-insulated/stranded-copper classifications and actual overall diameter/armour; do not apply it to every cable or substitute centreline radius. Unknown class, nominal/unknown envelope association or absent native product/source metadata stays pending. bsa.cable_bend_regulations binds checked IFC radius; workflow three_phase_cable_regulations inherits the exact numerical producer/model and gates downstream drawings through requires_pass. Manufacturer/no-damage/HV routes and full conformity remain separate. Use the explicit coverage-2026.11.10-cable-bends.json catalog; a scheduled check is not execution or complete compliance.

For the scoped three-phase current-balance check, read docs/power/HK_PHASE_BALANCE.md and select hk-phase-balance-2026.11.10 explicitly. `bsa.three_phase_regulations` binds actual study currents to the source-pinned BEC 2024 pack with a separate protective-device rating and sourced circuit/normal-service RMS/sinusoidal-model prerequisites. Never use a study current target as breaker rating, infer RMS completeness from fundamental phasors, or clear a failed numerical target with a regulatory pass. Unknown basis stays pending; source assertions are not independently verified statutory or physical facts. Use workflow kind three_phase_regulations with depends_on on the exact three_phase producer, plus basis/pack/sources; gate drawings with requires_pass. Select coverage-2026.11.10-phase-balance.json explicitly. Unrelated producer gates and changed rule/study artifacts are rejected; preserve every remaining scope gap.

For combined scope including emergency lighting, select regulations/hk/coverage-2026.11.09-emergency.json explicitly. Require a separate sourced emergency_lighting topic decision; keep broader fire gaps visible. scripts/run_hk_emergency_demo.py exercises the official-source-backed assertion workflow and downstream gates, not native emergency simulation or engineering acceptance.

For Hong Kong emergency lighting, read docs/lighting/HK_EMERGENCY_LIGHTING.md and its source inventory before selecting requirements. The hk-emergency-accommodation-2026.11.09 pack supports one accommodation's sourced assertions through bsa.regulations; native photometric binding remains pending. Keep building-plan and licensed-premises application dates distinct; do not reuse ordinary-lighting LPD or workplane illuminance as emergency floor performance. Require distinct fixture identities and whole-floor/entire-rated-duration emergency assessment evidence. Rated-duration degradation, applicable base standards and outstanding circular review remain explicit prerequisites; sourced assertions do not authenticate the evidence or establish full conformity.

For fresh EPANET graph or circulation pipe results, use `bsa.epanet_pipe_regulations` as documented in docs/water/EPANET_PIPE_RULES.md. Require exact per-pipe bases, separately sourced density/fluid applicability and code-diameter classifications. Actual speed and distributed friction are derived; preserve hydraulic failures and regulatory reviews. Use workflow kind epanet_pipe_regulations and requires_pass gates. Chained circulation duty and water graph tasks must use identical hydraulic input bytes. Fluid/thermal assumption consistency and IFC correspondence remain separate review items.

At intake and before delivery, read docs/networks/REGULATORY_COVERAGE.md and run `bsa.regulation_coverage` with the selected jurisdiction catalog, sourced per-topic decisions and optional workflow plan. The Hong Kong catalog regulations/hk/coverage-2026.11.09.json adds HVAC water piping; retain the older snapshot for existing evidence. Resolve every missing applicability decision; retain unimplemented and unscheduled checks in the requirement matrix. A scheduled module is not an executed or complete check. The catalog is a planning aid, not an exhaustive legal determination; exclusions require project evidence and rationale.

Read repository-relative docs/networks/REGULATION_PACKS.md. Establish the project's jurisdiction, building/works scope, relevant dates and required disciplines from the brief and official sources. Select explicit pack IDs and edition decisions; do not choose the latest edition merely from today's date. Distinguish legislation, codes, utility conditions, guidance and contract specifications. Missing statutory/application facts remain pending. The current Hong Kong modules cover selected electrical voltage-drop, office LPD, HVAC load-design condition and air-conditioning water-piping paths, not full conformity.

Use the pack's official index/publication links to review amendments and transition provisions for the actual project. Fetch the required cached sources with scripts/fetch_regulation_sources.py; a hash mismatch needs source/version review and a new deliberately pinned pack rather than rewriting old evidence. Preserve source attribution and keep original official PDFs in the local ignored cache. A source catalog is not an executable rule set.

Choose the binding matching the available project evidence:

- For air-conditioning water piping, read docs/water/HK_WATER_PIPING.md and use `bsa.water_pipe_regulations` with the original circular-tree network and exact per-segment bases. Derive velocity and distributed friction through the solver; separately source code-diameter classification and flow/pump-control mode. Preserve hydraulic failures even when scoped rules pass. This is not domestic-water compliance, a loop solver, or installed control verification; Use workflow kind `water_pipe_regulations` and downstream `requires_pass` gates; direct `network` consumers must use identical input bytes. For saved circular IFC routes, use `depends_on` on an earlier `network_coordination` producer and omit `project`; native artifacts and geometry are rechecked before rules. Further CAD/plotting, optimization and changed downstream models still need separate source correspondence.

- For sourced facts only, use `bsa.regulations` or workflow kind `regulations`. Facts and edition decisions require evidence references; their strings do not authenticate the underlying documents.
- For electrical origin-to-equipment voltage drop, read docs/power/ELECTRICAL_PATHS.md and use `electrical_regulations` with original project, topology, basis, pack and sources. It recalculates supported single-phase radial paths and preserves branch failures. Never substitute a branch-only drop, starting transient or unsupported three-phase calculation. Topology completeness, feeder protection and coefficient applicability remain separate.
- For office lighting, read docs/lighting/HK_LIGHTING_RULES.md. Use `lighting_regulations` with shared electrical and geometry inputs plus exact per-space bases. This derives full fixture watts and rectangular source-space areas; it does not verify saved IFC geometry or statutory internal area. Do not reduce LPD with demand/dimming factors, infer driver losses, pool separate rooms or invent exclusions. Non-light classes and unresolved scope remain visible.
- For HVAC design-basis checks read docs/air/HK_HVAC_RULES.md and docs/energy/HVAC_IDF_RULES.md. Use `bsa.hvac_idf_rules` for supported saved native static sizing controls and design days, with exact zone basis coverage. It derives native numeric values, checks the whole RH band conservatively and includes winter daily-range minima. For an executed design-day workflow use `hvac_regulations` with `depends_on` on its earlier `energy` producer: both native variants and SQL/completion artifact hashes are verified. Add downstream `requires_pass` gates. Standalone use still needs manual run correspondence; arbitrary controls and other energy kinds remain unsupported. Separate JSON facts cannot prove model correspondence. Keep maintained-state performance, load-method, equipment and remaining HVAC clauses pending.
- When lighting performance is required, also use ../mep-lighting-analysis/SKILL.md. LPD and actual IES/Radiance illuminance are distinct checks. scripts/run_hk_lighting_demo.py is a synthetic integration demonstration, not an actual project's target/photometry source.

In a source-linked workflow, declare `requires_pass` for relevant downstream authoring tasks using docs/workflow/WORKFLOWS.md. Bind the checks to the same project/geometry as their consumers; known electrical/lighting consumers validate identical project/geometry bytes, including inherited producer inputs. Other cross-domain correspondences and mandatory-check discovery remain manual. Include outstanding statutory/control/domain requirements in the requirement matrix even when no executable rule supports them.

Inspect per-circuit/per-space findings, input/source hashes and coverage, then use `python -m bsa.workflow verify` and `python -m bsa.workflow_status` for recorded integrity and blockers. Preserve `pending`, `review_required`, `not_applicable` and branch failures. An exception to one rule is not whole-project approval. Even a passing supported task leaves `regulatory_compliance: not_established` and complete engineering acceptance unresolved; use ../mep-delivery-check/SKILL.md for the full deliverable review.

For finite water-pipe selection use `bsa.water_pipe_design` as documented in docs/water/HK_WATER_PIPING.md. Require sourced code-diameter classifications for every catalogue option. Preserve all hydraulic and rule rejections; never choose a merely hydraulic pass. For supported straight-route selected IFC authoring use `bsa.regulated_water_model`: it reopens revised geometry, checks stable identities and repeats hydraulic/rule checks. Clash, products, plotted drawings and full engineering acceptance remain separate.

Workflow kind `regulated_water_model` exposes its selected IFC/network to downstream tasks. Use `ifc_clash` with an explicitly sourced policy, then gate drawing tasks on the clash result. A generated DXF is not native DWG or inspected-plot acceptance. See docs/water/HK_WATER_PIPING.md for the full task contract.

For a reproducible synthetic combined thermal/HK-pipe workflow, use scripts/run_hk_circulation_demo.py with a new repository-local output directory and the hash-pinned official BEC PDF. Read docs/water/EPANET_PIPE_RULES.md. It runs positive, regulatory-review and insufficient-duty cases; demonstration success does not mean engineering acceptance.

For thermal and pipe-rule checks on a saved water_binding circulation producer, use bsa.ifc_circulation_checks with its original template/binding, thermal/rule bases and pinned pack/source cache. Read docs/water/WATER_BINDING.md. It rechecks native artifact hashes and saved geometry, rejects replacement hydraulic input and preserves both check results. Use workflow kind ifc_circulation_checks with depends_on on earlier water_coordination or selected_pump_ifc, plus thermal_basis, rule_basis, pack and sources. The selected-pump mode checks its rebound producer and revised template, so it does not reuse baseline hydraulic results. Producer geometry/template/binding are inherited; replacement inputs are forbidden. Gate downstream tasks with requires_pass. This does not establish complete compliance or physical fitting/visual acceptance.


For WSD sump-and-pump requirements, read docs/water/HK_PLUMBING_PUMPS.md and use the existing regulations adapter with hk-plumbing-pumps-2026.11.09. This is a sourced-facts check of duplicate-set provision and capacity versus supplied-tank design outflow, not native pump/IFC verification. Require explicit duty/configuration/tank identity and source-backed applicability. Do not substitute zero-head flow or sum standby capacity without a justified operating basis. Use coverage-2026.11.09-plumbing.json when this partial module is relevant; retain all other plumbing gaps. Do not invent a 60 m limit from WSD 6.5.1.


When a sourced single-line pump curve and fixed-terminal system are available, use plumbing_pump_regulations / bsa.plumbing_pump_binding from docs/water/HK_PLUMBING_PUMPS.md to derive capacity from a fresh operating-point solve. Bind terminal and tank identity, require equal terminal design demand/tank outflow and exclude standby capacity. Omit computed capacity/duty fields. Keep failed hydraulics and absent intersections failed even if other facts pass; duplicate-set controls, product applicability and IFC correspondence remain separate evidence requirements.


For capacity checks tied to saved IFC pipe geometry, use plumbing_pump_regulations with depends_on on a passing network_coordination or ifc_network and omit project/model/binding/ifc replacements. See the saved-route section in docs/water/HK_PLUMBING_PUMPS.md. Original sources are reconstructed and saved geometry reconciled before/after the solve. Known downstream pump tasks must inherit the same route and use requires_pass. This binds pipe route geometry only; physical pump/tank identity, duplicate-set controls and clash checks are still separate.


For a reproducible plumbing integration exercise, run scripts/run_hk_plumbing_demo.py with the hash-pinned WSD PDF and a new repository-local output. It retains positive, insufficient-capacity and missing-duplication cases with dependency diagnosis and integrity evidence. Read docs/water/HK_PLUMBING_PUMPS.md. demonstration_checks_pass describes expected software behavior only; failed/pending scenarios and design_accepted: false remain intact. Actual assignments require their own sourced brief/plan.

For revised saved IFC routes, ifc_network retains original source reconstruction and native profile/port checks before plumbing_pump_regulations inherits it. Use the same-model downstream gates and the positive/weak-curve runner in docs/water/HK_PLUMBING_PUMPS.md; a passing prescribed-flow pressure budget cannot substitute for a pump operating-capacity check.

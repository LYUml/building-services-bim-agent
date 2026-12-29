---
name: mep-lighting-analysis
description: Check measured daylight models and ray or grid sensitivity, run scoped IES-backed Radiance calculations and reconcile saved native lighting results with task-area, uniformity and glare claims.
---

# Lighting analysis

For a single-room overcast study, follow
`../mep-ifc-authoring/references/model-exchange.md` and
`docs/simulation/DAYLIGHT_REVIEW.md`. Check the native optical mesh,
sensor coverage and numerical sensitivity before comparing windows.
Use `bsa_review_moosas_daylight` and `bsa_verify_moosas_daylight`.
Keep HOLD reasons even after a successful replay. Electric lighting
and annual daylight require their own inputs and checks.

For fixed-state annual daylight, follow `docs/simulation/DAYLIGHT_YEAR.md`.
Use `bsa_run_moosas_annual_daylight` and `bsa_verify_moosas_annual_daylight`
with the same observed sources, local weather, occupancy and settings.
Review both grids, optional higher sampling, weather diagnostics and
threshold crossings. Preserve holds and identify the synthetic calendar.
Keep autonomous daylight, direct exposure, electric use and glare separate.

For a saved native lighting study, reconcile report claims to named evaluation
surfaces, their geometry and exclusion rules, and the actual exported tables.
Retain whole-room, task, surrounding and background results with their own
scope. Check average, minimum and uniformity for each applicable surface and
directional glare for the specified observer positions and view directions.
Trace reported extrema to the point or observer ID and native report locator.
An aggregate glare result does not establish individual luminaire contributions.
If separate native projects supply different criteria, verify common luminaire,
room and adopted layout inputs. Label sensitivity runs by the changed inputs
and keep the adopted case explicit.

Read docs/lighting/LIGHTING.md. Use `python -m bsa.lighting <project.json> --out <new-run> --radiance-bin <bin>` or the lighting workflow adapter. Install the pinned engine with scripts/setup_radiance.py on Windows. Discover actual engine/tool availability; missing binaries are pending, not simulated success.

Require source-linked IES files, room geometry/reflectances, fixture positions/orientation, maintenance factors, sensor grid and targets. Do not derive candela or lumens from electrical watts. The repository IES example is synthetic and must never be presented as measured or manufacturer data. Current adapter supports Type C LM-63-2002 TILT=NONE, rectangular diffuse rooms and untilted downward luminaires only; unknown scene inputs are rejected.

Trace both direct and reflected light with the real engine. Review the verification run at increased bounces/divisions and preserve a failed stability/target check. Recorded parameter stability does not prove a room's geometric fidelity or a regulatory sampling method. The reported mean is over supplied sensors; do not call it task-area average unless coverage/weighting is justified.

For shared electrical/CAD/IFC projects, read docs/lighting/LIGHTING_BINDING.md and use `bsa.lighting_binding` or the `electrical_lighting` workflow adapter. Keep IDs/XY/power in electrical data, envelope heights in geometry and explicit world-axis photometric offsets in optical input. Never infer the emitting origin from an envelope without a source. Require nominal IES/electrical watts reconciliation and preserve original photometry bytes.

For Hong Kong office power-density checks use ../mep-regulations/SKILL.md and docs/lighting/HK_LIGHTING_RULES.md. `lighting_regulations` shares electrical watts and source-room geometry with this optical pipeline; it does not convert watts to photometry. Keep LPD, illuminance and numerical-stability outcomes separate. A passing power-density check cannot clear failed illuminance, omitted controls, glare or daylight. The runnable HK demonstration uses synthetic IES and sensor targets; replace them with actual project evidence rather than treating them as code values.

Inspect original room, obstruction and luminaire details, numerical outputs and source hashes. Preserve unresolved daylight, glare, emergency lighting, furniture, spectral colour and code checks. The binder supports one rectangular selected space; IFC envelopes do not automatically become optical obstructions. Never claim full lighting acceptance from a passing synthetic point-grid test.

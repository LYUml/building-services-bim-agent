# Terminal lookup, pressure and ADPI

## Verify the catalogue and flow basis

For HVAC diffuser lookup and equivalent-round section schedules, use the registered
`terminal_throw` and `duct_schedule` workflow tasks with `project` inputs. Read
`docs/air/TERMINAL_THROW.md` or `docs/air/DUCT_SCHEDULE.md` for the relevant input
contract. These adapters reuse pinned fluids. Prefer them over private interpolation or
friction scripts. Keep the two methods distinct from hydraulic-diameter rectangular
network analysis. A passing task establishes bounded lookup or supplied-section criteria
only, not topology, fan duty, source applicability or complete design acceptance.

For terminal selection, review the original catalogue configuration and conditions
before transcribing and hash-pinning rows. Keep maximum and minimum flow, characteristic
length and diffuser classification explicit. Product naming alone does not establish its
ADPI pattern category. Resolve the manufacturer's classification and applicable room
sensible load. Do not automatically use coil cooling allowance times SHF as the room
load. Out-of-range lookups remain failures, not clamped endpoint values. A catalogue
JSON hash verifies bytes, not the accuracy of transcription or engineering
applicability.

For `terminal_throw` source lookup, optionally bind the catalogue original PDF using
relative `source_document` and `source_sha256`. Workflow pins the PDF and rejects
outside-plan sources. Read `docs/air/TERMINAL_THROW.md`. Still inspect actual source
rows, throw column, conditions, units and less-than NC values. PDF identity alone does
not accept transcription, installation or ADPI.

When a lecture or design guide gives a typical VAV turndown or a worked
room/supply-temperature example, compare it with the actual brief before using it. An
explicit project minimum-flow requirement takes precedence over a generic typical value.
Treat example temperatures/properties as assumed sensitivity inputs unless project
applicability is established. Use fresh inherited allocation/lookup/schedule runs and
`hvac_compare` to retain flow changes and infeasible sections. Do not enlarge a
catalogue or select the scenario merely to erase a failure. Preserve
maximum/minimum-flow checks and unresolved room/ADPI conditions together.

## Compare static and total pressure at the right stations

For catalogue pressure operating points after a passing `terminal_throw` workflow, use
`bsa.terminal_performance` and `docs/air/TERMINAL_PERFORMANCE.md`. Bind the original
document/table/product and inherit exact maximum/minimum flow, without replacement
values. Inspect published Pt/Ps columns and installation notes. Keep static and total
pressures separate. Never sum parallel terminals or both pressure columns. NC stays at
exact published flows or as adjacent reference rows, without numeric interpolation or
assumed room-noise bounds. This does not complete fan, room acoustic,
product/installation or ADPI acceptance.

For source-bound terminal pressure comparisons, see
`docs/air/TERMINAL_PRESSURE_BUDGET.md`. Keep squared-flow interpolation and
display-rounding assumptions explicit. CataloguePt is a separate conditional boundary
load. Do not add Ps/neckVP again or convert native display agreement into installed
pressure/ADPI acceptance.

For declared static-to-total reference-station studies, see
`docs/air/VAV_CANDIDATE_STATION_PRESSURE.md`. Use signed deltaPs+`Pv_in`-`Pv_out`,
retain negative results and label candidate area/test-station correspondence. A
fully-open source baseline is not the controlled-device operating loss. Do not overwrite
manufacturer-unknown areas or claim a published K.

## Screen ADPI applicability and keep separate studies

Before ADPI criterion selection read `docs/air/ADPI_BASIS.md`. Pin edition and exact
product/category correspondence alongside room-load and installation conditions. Do not
silently combine older manufacturer pattern terminology with newer handbook categories
or substitute a favourable table for unresolved applicability. The terminal adapter
checks throw and ratios within its stated bounds. ADPI approval requires a separate
review.

ADPI settings support optional `fact_evidence` document/hash/locator/note records
(`docs/air/ADPI_BASIS.md`). Use them to retain independent sources behind a scoped
interpretation, such as a course's explicit product/table mapping. Evidence never sets a
fact automatically. Keep that mapping within its selected criterion and edition. Room
load, L, installation and actual ADPI remain separate. Package and saved-project inputs
must include every supporting document.

For source-scoped ADPI ratio screening, follow `docs/air/ADPI_BASIS.md` and
`python -m bsa.adpi_review <workflow> <settings> --out <new-review.json>`. It inherits
one passing terminal lookup and hashes the actual criterion document. Supply explicit
verified/unknown facts for room load, product category, lengths, installation and
edition. Unknown facts stay pending and rejected applicability stays inapplicable.
`all_ratios_within_scope` is not an ADPI prediction. Keep `ADPI_verified=false`. Use
package `--adpi-settings` to collect the review automatically, without inventing
source/installation evidence to populate facts.

For an explicitly separate manufacturer ADPI study, use `docs/air/MANUFACTURER_ADPI.md`.
Preserve the classroom basis and original designs. Source-native chart extraction and
bounded grid/neck comparisons cannot prove measured ADPI or global infeasibility. Do not
interpolate between load curves or manufacture a native layout when the sampled family
has no feasible candidate. K-Select static inspection is not execution.

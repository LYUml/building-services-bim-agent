# Scoped Hong Kong cable bend table

Supplemental current-source regression now executes all nine previously
source-gated controls with the existing hash-matching official cache. All pass
without skips, and independent test-receipt verification passes. The original
cached PDF is unchanged. This includes expected scoped pass/fail/unknown/HV
behavior and rejection of changed classifications, diameter/product mismatches
and invalid source associations. Synthetic assumptions remain synthetic; edition
applicability and full project conformity are not authenticated by these tests.
Original full-suite skip records remain unchanged. See
../evidence/hk-cable-regression-source-check.json.

To reproduce, explicitly set the host environment BSA_TEST_HK_CABLE_SOURCES to
the existing selected cache directory, then run tests.test_cable_bend_regulations
through bsa.check_runner. The directory must contain the filename and exact bytes
required by the selected rule pack. Do not change source hashes or thresholds to
turn a source-gated test into an executed result.

Select `regulations/hk/cable-bends-2026.11.10/pack.json` explicitly. Its official basis is [EMSD Wiring CoP 2025](https://www.emsd.gov.hk/filemanager/en/content_443/COP_E_2025.pdf#page=190), 25C(1)(h), printed page 189 / PDF page 190. The heading is on PDF 189. The table page was text-inspected and rendered; a fresh official download matches SHA256 d69ae0c53972cc583de64b8e83ca7428460419b7f06ffa2f4f3db79e7b165c3b.

For the selected LV PVC-insulated stranded-copper path, the internal-radius factors for non-armoured cable are 3D at D≤10 mm, 4D at 10<D≤25 mm and 6D above 25 mm. Armoured cable uses 6D. D is overall cable diameter, and the radius is internal, not centreline. Adjacent 25C(1)(i) refers HV installation to manufacturer recommendations, so this implementation does not clear HV cables. The [official edition notice](https://www.emsd.gov.hk/en/electricity_safety/new_edition_cop/new_edition_cop_electricity_wiring_regulations/index.html) has a qualified 2020 transition route through 2026-12-31; project edition selection remains explicit. The selected table does not replace 15G(c)'s no-damage requirement or manufacturer instructions.

## Reused rule engine and source contract

`bsa.cable_bend_rules` extends the existing versioned `bsa.regulations` evaluator through method pvc_stranded_copper_bend. It uses the existing official-source hash, edition, jurisdiction, applicability and review/pending mechanisms; no new engine/dependency is introduced. Unknown classification or units stay pending. Explicitly unsupported construction/HV is outside this selected path and cannot produce a passing gate. A short-radius numeric result is review_required, not an assertion of whole-project statutory noncompliance.

The static evaluator takes sourced Boolean facts wiring_scope_confirmed, low_voltage, pvc_insulated, stranded_copper and armoured, plus overall_diameter and internal_bend_radius quantities in mm. Test boundaries include exactly 10 and 25 mm, armoured sizes, just-below-limit values, changed source bytes, missing edition and unknown classifications. The 1e-9 mm comparison allowance is floating-point roundoff only; it is not a construction or measurement tolerance.

`bsa.cable_bend_regulations` binds saved geometry through the existing native IfcOpenShell/Manifold electrical reader. It derives internal radius from checked centreline radius minus circular envelope radius. The basis requires explicit actual-overall-diameter correspondence, not an assumed interpretation of a nominal or generic envelope. The declared actual diameter must match the saved parameter within numerical roundoff; inconsistent geometry fails. Native BSA_CableSelection ProductReference and SourceSHA256 must match the selected classification source. Missing metadata remains pending. These are source-association checks, not independent authentication of product documents or electrical ratings.

The basis JSON has exact top-level fields version, sources, jurisdiction, rule_pack, edition_decision and bends. Sources use relative path, sha256, locator and kind; edition_decision has edition and a known source. Each bend row has source, product_reference, overall_diameter_mm, overall_diameter_is_actual, wiring_scope_confirmed, low_voltage, pvc_insulated, stranded_copper and armoured. Unknown values use null, not guessed defaults. Every saved bend requires a row. All provenance, geometry, pack and official inputs are hashed and rechecked; old rule packs remain unchanged.

Fetch the selected source with `.venv/Scripts/python scripts/fetch_regulation_sources.py regulations/hk/cable-bends-2026.11.10/pack.json --out runs/new-hk-cable-sources`. Run standalone using `.venv/Scripts/python -m bsa.cable_bend_regulations <project.json> --ifc <saved.ifc> --binding <binding.json> --basis <basis.json> --pack <pack.json> --sources <cache-directory> --out <new-run>`. Result status pass means this supported scoped comparison passed; regulatory_compliance remains not_established and design_accepted remains false.

## Same-model workflow and executed controls

Workflow kind `three_phase_cable_regulations` takes depends_on on an electrical study, explicit ifc/binding, basis, pack and a contained sources directory. It inherits the producer's actual project and verified study context. Exact IFC plus geometry-binding bytes must match an IFC-derived producer; rule and drawing must share the numerical producer. Inventory prerequisites use the explicit native model. Numerical/check artifact pins are revalidated before drawing; use requires_pass to require this rule. Physical route delivery still requires its own declared bend and coordination gates—this table does not silently replace them.

`scripts/run_hk_cable_bend_demo.py --out <new-run> --sources <pinned-cache>` stages four explicitly synthetic classification/model scenarios. Actual `runs/hk-cable-bend-native-v2` passes all expected controls: 20 mm non-armoured cable with 290 mm internal radius passes its selected 80 mm threshold; 50 mm internal radius requires review; unknown construction and declared HV scope remain pending. These fixtures are assumptions, not actual selected products. Wrong diameter/product identity, changed classification text and missing native metadata are separately tested.

For full execution use `.venv/Scripts/python scripts/run_hk_cable_bend_workflow.py --out <new-run> --sources <pinned-cache> --python tools/pandapower-runtime/Scripts/python.exe --graphviz <pinned-dot.exe> --autocad <accoreconsole.exe>`. Actual `runs/hk-cable-bend-native-workflow-v1` freshly solved all four numerical cases. Only the scoped positive rule case reaches native calculation-schematic drawing; short-radius, unknown-construction and HV controls have no drawing adapter directory. Positive DWG reopen/identity checks and the printed 50 mm reference pass. The actual PDF was rendered and inspected: readable source/terminal values, 0.47 m route length and pending full-engineering notes. This is a calculation schematic, not a physical cable installation sheet.

The new explicit catalog `coverage-2026.11.10-cable-bends.json` adds this module to electrical review while preserving all existing topic gaps. A catalog run with the actual plan recognises four scheduled native rule tasks but leaves execution not_assessed and coverage incomplete; scheduling is not acceptance. Use the matching synthetic scope example only as a format reference.

Eight table/unit tests, six official-source-backed native binding tests, four new workflow identity tests, eight existing generic-rule tests, seven coverage tests and seven existing physical-route binding tests pass (40 distinct tests). Full actual workflow input/output integrity and current delivery context pass. Exact hashes and separate scoped visual observations are in `../evidence/hk-cable-bends/workflow.json`. Duplicate PDF PageMode warning remains; PDF conformance is not asserted.

Pending: authenticated real project applicability/edition/product classifications, manufacturer/pulling and no-damage assessments, other cable constructions and HV methods, supports/terminations/protection/neutral/harmonics, real building completeness and full engineering/Hong Kong acceptance. Numerical targets and source-association success never establish those requirements.

## Combined physical-route release

The existing continuous route runner now accepts `--hk-sources <pinned-cache>`. It preserves the declared product-limit and full represented-model coordination prerequisites, adding the selected HK table as a third independent same-model release check. Its synthetic selection document explicitly contains both the assumed product limit and classification/edition facts, with one matching native ProductReference/SourceSHA256. This demonstrates coherent source association, not authentication of a real manufacturer's data or general multi-document extraction.

For the executed three-piece case use `.venv/Scripts/python scripts/run_continuous_cable_workflow.py --out <new-run> --python tools/pandapower-runtime/Scripts/python.exe --route --include-obstacles --lead 1.2 --hk-sources runs/hk-cable-bend-sources-v1 --autocad "C:/Program Files/Autodesk/AutoCAD 2027/accoreconsole.exe"`. The same IFC/binding and derived study feed all three checks and the physical route drawing. A rule pass cannot replace the existing product-limit gate; different model or study prerequisites are rejected.

Actual runs:

| Run | Declared product limit | HK table | Coordination | Physical route |
|---|---|---|---|---|
| hk-combined-route-positive-v1 | pass | pass | pass | native pass; engineering review pending |
| hk-combined-route-product-fail-v1 | fail | pass | pass | blocked by bend; adapter not executed |
| hk-combined-route-unknown-v1 | pass | pending | pass | blocked by hk-bend; adapter not executed |

The second case uses `--inside-limit .295`: its explicitly assumed product requirement is stricter than the supported official table and fails against the 0.29 m actual inside radius. The third uses `--hk-unknown-construction`: the product-limit comparison can pass while missing PVC classification keeps the separate table check pending. Negative drawing scopes identify the failed/unresolved prerequisites, not an unavailable CAD runtime; no drawing directories were created.

The positive actually reopened native DWG and printed A4 sheet were checked. Source and native-export independent geometry/text audits pass; the actual PDF shows the complete 1.2 m lead, quarter, 2 m tail, OD outlines, separated dimensions and source-box depth notes. The physical 2 m tail reference passes at 1:20. All three workflow integrities, source correspondence and current delivery contexts pass. Nine route model/gate tests, including new non-substitution and combined-model controls, plus four HK workflow binding tests pass (13 distinct tests). Evidence is `../evidence/hk-cable-bends/combined-route.json`.

Actual products, multi-document evidence association, no-damage/pulling, full building and complete statutory/engineering acceptance remain pending. All scenario product/classification facts are labelled assumptions; these examples do not establish manufacturer selection.

## Separate product and classification documents

The native selection now supports `ClassificationSourceSHA256` independently of the existing product-limit `SourceSHA256`, with a common ProductReference. Classification uses the legacy shared document only when the explicit classification property is absent. An explicitly empty classification property stays pending; an incorrect explicit hash is rejected even if the legacy product hash matches. Product-limit evaluation continues to require its own source hash. The report records both associations; neither hash authenticates document contents.

Add `--separate-hk-evidence` to the combined runner to exercise distinct assumed limit and construction documents. Actual `runs/separate-cable-evidence-native-v1` passes the numerical study, product bend, coordination, HK table and native route drawing; final engineering review remains pending. The DWG was reopened/exported and the PDF rendered and visually inspected: the 1.2 m lead, quarter, 2 m tail, dimensions and source-box notes are readable. This remains a synthetic example, not automated vendor-document extraction or a complete installation design.

Nine official-source-backed native binding tests, four evidence-slot tests and four workflow binding tests pass (17 distinct tests). Native controls verify independent classification association, explicit empty pending and wrong explicit hash rejection despite valid legacy source. Evidence: `../evidence/hk-cable-bends/separate-documents.json`.

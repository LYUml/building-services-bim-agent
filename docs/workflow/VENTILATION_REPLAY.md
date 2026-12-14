# Ventilation changes on the saved air network

Use a trusted standalone model, a full [air duty schedule](COORDINATION_TOOLS.md#reconcile-terminal-airflow) and independent design inputs. Add the following top-level property to that schedule. These values illustrate the input format for the synthetic A1 example. Replace them with project evidence. Identify all in-scope units in `equipment`. The complete terminal inventory stays mandatory even when only some equipment has pressure data.

```json
{
  "pressure": {
    "basis": "Synthetic example only. Replace with project loss, air state and equipment references.",
    "equipment": {"A1":"Sample"},
    "families": {"Round elbow":"bend", "Round reducing tee":"tee", "Reducer":"transition"},
    "rho": 1.2, "kinematic_viscosity": 0.000016, "roughness_mm": 0.1,
    "k": {"feed":2, "weather":3, "bend":0.5, "transition":0.2, "main":0.4, "terminal":1},
    "max_pa_m": 2, "velocity_ms": {"main":3, "runout":2, "weather":4},
    "unit_pa": [80,60], "fan_reserve_pa": 20, "terminal_pa": 10, "fan_eff": 0.5,
    "units": [{
      "id":"Sample", "limits_m3h":240, "basis":"assumption", "source":"Synthetic cabinet",
      "fan_curves": {
        "basis":"design_path_pa", "source":"Synthetic full-speed curves",
        "S":[[0,225],[0.1,125]], "E":[[0,200],[0.1,100]]
      }
    }]
  }
}
```

## Calculation and issue

- Each selected cabinet needs balanced supply and extract, a single intake and a single discharge. Use round duct trees with straight end connections. Classify fittings by exact Revit family name. Use an empty mapping for straight runs without fittings.
- Density is in kg/m³ and kinematic viscosity in m²/s. Use the project velocity pressure basis at the port towards the terminal. Feed and weather entry coefficients apply once per path. The tee closest to the room uses the terminal coefficient, earlier tees use the main coefficient. Without a tee the terminal coefficient applies at the last room duct. Check these assumptions against the real fittings. Unknown passages stop the calculation.
- Provide cabinet losses in Pa, supply first. The terminal allowance and reserve apply once per fan. Use one consistent design-path basis across curves, duct losses and allowances. The fan curves contain increasing m³/s and non-increasing Pa at full speed. The calculation scales flow with speed and pressure with speed squared at fixed density. No extrapolation is allowed. Electrical input uses volume times loaded pressure divided by an assumed overall efficiency. The result excludes other plant loads.
- Branch trim gives the extra resistance required to match the index path. Check damper selection, range and noise separately. A proposed alternative needs its own equipment, acoustic and installation checks. The operation retains the original cabinet. Unavailable fan head, excess velocity or excessive friction holds the edit and records the reason in `pressure-plan.json`.
- For equipment in `design_comments`, a design flow may be accompanied by a single pair such as `loaded supply 110.0 Pa and loaded extract 90.0 Pa`. Only identify text that the design owns. Check the previous pressure basis before replacing it. Inspect the previous and replacement text, the visible schedule and unverified annotations.

Use `bsa_reconcile_airflow(model, duties, out)` with Revit, its runner and AutoCAD configured at server start. The equivalent CLI and independent review from a source checkout are shown below. Use a fresh output directory each time.

```powershell
$root = $env:BSA_PROJECT_ROOT
$hosts = (Get-Content .\.bsa\setup-result.json -Raw | ConvertFrom-Json).floor_hosts
& .\.bsa\venv\Scripts\bsa.exe coordination reconcile-airflow "$root\design\Air.rvt" "$root\design\Duties.json" --out "$root\issue" --revit $hosts.revit --runner $hosts.runner --autocad $hosts.autocad
if ($LASTEXITCODE -ne 0) { throw "Review the reconciliation record" }
& .\.bsa\venv\Scripts\python.exe benchmarks\plant\check_ventilation.py "$root\issue"
```

Compare the proposed and reopened paths, residual pressure, settings and electrical input in `pressure-plan.json` and `pressure.json`. The performance PDF includes hashes of the design, RVT and reopened capture. AutoCAD issues the M-610 series, reopens each DWG and plots it. Inspect every plot before acceptance. Without AutoCAD the result records the unavailable register. Keep the previous issue as rollback. Bind the next change to the new model hash. Do not deliver intermediate files on a review hold.

## Development check

A previously seen social-services floor supplied the development RVT. Both MCP runs used independent Revit sessions for input read, edit and verification. The revision started from the first published working RVT. One supply input changed from 10 to 13 L/s. Explicit tracking updated its extract, intake and discharge. Each issue retained 70 terminal rows, 36 air systems and 688 checked air ports. The change affected 56 ports. The largest absolute flow discrepancy was below 0.00018 L/s. All 70 native flow cells and 19 revised comment cells agreed.

| VA-02 at design duty | Initial | Changed |
|---|---:|---:|
| Supply and extract, each in L/s | 80 | 83 |
| Supply index | OA-R01 | OA-R01 |
| Extract index | EX-R01 | EX-R05 |
| Loaded supply pressure in Pa | 368.53 | 369.64 |
| Loaded extract pressure in Pa | 266.41 | 267.76 |
| Combined estimated fan input in W | 81.93 | 85.33 |

The [read-only check](../../benchmarks/plant/check_ventilation.py) recomputed 40 room paths and six weather paths per issue from reopened geometry. It checked all branch rows and six fan rows against the reopened DWG export and the fan rows against the PDF. Both M-610 plots and all six report pages were visually reviewed. On a separate run an intentionally insufficient extract curve stopped all edits, listed the alternate cabinet and withheld the working model.

The curves and local losses were development assumptions. Both issues retained 27 condensate warnings and 12 other service findings. Pressure scope excluded the recirculating units. This check covers the new register and ventilation report only. The earlier arrangement drawings, energy analysis, actual air delivery and installation still require review. The original study and its scores remain unchanged.

# Independent HVAC review and comparison

This prospective method has been exercised on development cases. Keep the definitive pack, review code and thresholds fixed before any new draw. All numbers below are study decisions. They have no status as statutory requirements or field observations.

## Evidence before labels

Use one private review folder per anonymous entry. Inspect the sealed source and files in both rounds. Record observations, professional judgements, evidence, uncertainty and the affected element or room in each finding. Retain the operator timing in timing.json as elapsed_s, including refusals. Track professional work and native execution, log the waiting time for operator access separately and apply the same timing rules to both sides. Any unverified independence, missing required deliverable, pending engineering gate or failed gate removes the issue from eligible pairs.

| Gate | Required review |
|---|---|
| independence | Same source, brief, change, resources, budget and host access. Audit command history, tools and code origin. Flag shared production, leaking paths, changed inputs and interference. |
| scope | Reconcile the full task against the original architecture, room IDs, heights, exposure, uses and exclusions. Retain unresolved areas. |
| loads | Independently check units, load components, ventilation, gains and coincidence at the specified conditions. |
| airflow | Recompute duties, outdoor and transfer paths, throw, noise rating and coverage at both clean and loaded conditions. Check actual data separately from simulations. |
| selection | Check duty and reserve against permitted curves, derates, limits and controls. Identify peak scenarios and coincident operation. |
| distribution | Verify balance, pressure losses, governing paths, plant, risers and terminals on editable connected components. |
| clearance | Check clashes, access, ceiling, penetrations, space for fittings and serviceability against project and equipment evidence. |
| sound | Verify source data, operating mode and receiver coverage. Recompute cumulative levels and critical location. |
| comfort | Recompute every occupied room at both study velocities, preserve invalid samples in the denominator and inspect the worst hours. |
| annual | Audit input model, weather, calendar, schedules, capacities, meter definitions, losses, controls and energy balances. Rerun the model. Verify applicable heat and electricity units. |
| outdoor | Inspect installation, wind, recirculation and maintenance envelopes. Confirm intake and exhaust separation and placement evidence. |
| refrigerant | Check indoor and outdoor pairing, liquid and gas routes, sizes, elevation, equivalent lengths, charge and access against the supplied product conditions. |
| condensate | Check drain load, capacity, invert, falls, direction, service connection and downstream scope. |
| native | Reopen RVT and each DWG in their hosts. Recheck warnings, editability, actual physical ports, dimensions and model connectivity. |
| drawings | Inspect each plot anonymously, check view coverage, scale, details, legibility, marks, flows, sizes, schedules and title block against the model. |
| report | Verify calculations, simulation, project scope, evidence, unresolved assumptions, results and disclosures against the actual issue. |
| change | Trace every affected load, zone, run, plant selection, drawing, schedule and reported value. Check retained work, regression, repair history and rollback. |

Use verdict.json with entry, attempt_sha256 and gates as specified in [seals.py](seals.py). Each gate contains status (pass, fail or pending), finding and evidence paths within the review. A decision of pass concerns the required design scope only. Keep the measured, specified, computed and unknown conditions distinct. If equipment, site or simulation evidence is missing where the brief requires it, keep the gate pending. Preserve all failed attempts and their diagnostic evidence.

## Read-only measurement

For a passing issue the reviewer supplies the following inputs. Check their derivation against the submitted files and the independent replay before signing the gates. Preserve the conversion scripts and source hashes in the sealed review. Do not hand the designer a prepared scope, extracted model, solution or common production tool.

* **capture/** holds the complete independent reopen result. Keep one final RVT and the full set of DWGs in the submission. Archive earlier work separately. measurement.json identifies attempt_sha256 and sheets_in_capture_order using relative submission paths.
* **basis.json** contains input_sha256 (the canonical digest of the common file index), climate_sha256, rooms keyed by architecture identity with occupied_ending_hours, and the ordered list of receivers. Include the adopted room duties and other common evaluation conditions. Compare on the same basis within each phase.
* **hourly.json** contains hour, the integer sequence 1 through 8760 in a non-leap year, and hvac_electric_kwh for each hour summed at the defined system boundary. Include zones keyed by the same room identities. Each room has arrays db_c, mrt_c, rh_pct, heat_unmet_h and cool_unmet_h. Supply actual hourly unmet durations integrated from the zone steps. Include ventilation fans and local electric heat and account for conversion losses at the agreed boundary. A thermal coil output cannot substitute for electrical input.
* **receivers.json** maps each receptor to contributions in dBA keyed by active source. Require the same coincident sources at all receptors of that design. Use the agreed propagation basis with no unexplained attenuation credit. Keep directivity, uncertainty and indoor checks in the sound record.

[measurements.py](measurements.py) reads these independent observations, verifies the submitted host file hashes, calculates straight duct surface using actual round or rectangular sections, sums sound energy and computes comfort with pythermalcomfort 4.8.1. Use the lower compliant share at 0.1 and 0.2 m/s for each room with 1.1 met, 0.6 clo in May through September and 1.0 clo otherwise. An hour must meet both absolute PMV at most 0.5 and PPD at most 10%. Require at least 80% in every room, no more than 120 occupied unmet hours in any room and at most 55 dBA at the study receptors. Report the peak coincident **hourly average** HVAC electricity demand. Duct skin excludes fittings, supports and insulation. The equipment count is the number of instances in the host mechanical equipment category. Keep length, component counts, supply and time separate. They cannot establish a win.

## Decision before revealing the parties

Seal the evidence for all 12 entries and calculate the anonymous quantities before revealing the mappings. [quality.py](quality.py) accepts the private root, draw hash and review hash in that order. It reports signed BSA minus control differences in physical units and relative to a nonzero control baseline. Express acoustic differences in dB and comfort changes in percentage points.

| Quantity | Better | Material difference |
|---|---|---|
| Annual HVAC electricity | Lower | Both 50 kWh and 5% |
| Peak hourly electrical demand | Lower | Both 0.25 kW and 5% |
| Worst occupied comfort share | Higher | 3 percentage points |
| Worst occupied unmet time | Lower | 12 hours |
| Worst cumulative receptor level | Lower | 3 dB |
| Straight duct surface | Lower | Both 2 m² and 10% |

Use the larger of the two values for the percentage tests so the party order cannot change the outcome. The absolute floors limit credit for small denominators. The extra material allowance on straight ducts reflects the incomplete measure of installed work. The last measure alone cannot win. One of the first five improvements must reach the threshold in **both** rounds. Any material loss on any of the six measures in either round prevents a win. Opposing material changes are a trade-off. A one-round benefit or different benefits across rounds give a limited result.

For the secondary means, count signed improvements divided by the relevant threshold. Set differences below threshold to zero and cap each magnitude at two. Average the six measures equally over both rounds, then average sites. Invalid pairs give neither party an advantage and contribute zero to the all-site mean. The paired mean includes only valid pairs. Require all three BSA sites accepted, at least two valid pairs, at least two material wins, positive means and matching conditions. A comparison pass is only one release condition.

## Development replay

Run the following with the two KIT shared issues and their independent host captures, followed by the split revision and capture. Use the same checker environment as the annual study.

```text
python benchmarks/independent-hvac/check_quality.py BASE BASE_CAPTURE CHANGED CHANGED_CAPTURE SPLIT SPLIT_CAPTURE
python -B -m pytest -p no:cacheprovider -q tests/test_independent_hvac.py tests/test_reopen_hvac.py
```

The [measurement record](measurements.json) keeps these separate. The shared runs have different occupancies. The split exercise checks the sum of source contributions across 206 windows. Do not combine their metrics into a design or treat any as a blind comparison.

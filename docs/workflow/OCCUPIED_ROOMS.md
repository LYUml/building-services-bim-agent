# Occupancy and a separate balanced ventilation system

For a room-air design, include `room_program` in the project brief. Supply the project sources for all inputs. This example uses development assumptions. Obtain the actual design rates and survey the existing outdoor supply and exhaust system before applying the calculation.

```json
{
  "room_program": {
    "basis": "assumption",
    "source": "Development scenario only. Existing balanced ventilation assumed.",
    "uses": {
      "OFFICE_SPACE": {
        "m2_person": 12,
        "sensible_w_person": 70,
        "latent_w_person": 45,
        "outdoor": {
          "method": "Sum",
          "lps_person": 5,
          "lps_m2": 0.3,
          "fixed_lps": 0,
          "ach": 0,
          "fan_pa": 100,
          "fan_efficiency": 0.5
        }
      }
    },
    "rooms": {}
  }
}
```

1. Set `basis` to `brief`, `survey` or `assumption`. Define a profile for each use. By default the use comes from the surveyed room kind. Each room takes the ceiling of its net area divided by the specified area per person. To change one room, add an entry under `rooms` keyed by its original room ID, for example `{"use":"OFFICE_SPACE","people":5,"source":"Revised seating plan, room 14"}`. Use a positive integer count. Keep the actual reference with each override.
2. Set `loads.internal_w_m2` to the sum of the lighting and equipment densities in `simulation`. Set `loads.latent_w_m2` to zero. The calculation adds explicit occupant gains and outdoor-air duty. The sum or maximum of the four flow terms applies per room. Fan pressure and total efficiency are per fan. Supply fan heat enters the sensible cooling duty. Heating sizing takes no credit for people or fan heat.
3. Run [design and issue](SPLIT_REVISION.md) with the project weather. The simulation applies the full occupied duty during the specified occupied hours and turns people and ventilation off otherwise. Read the source, counts and fan kWh in Performance.pdf. Check room comments in the reopened RVT and L/s on M-001. The two ventilation fans are included in the annual meter. The split unit recirculates room air.
4. Keep the first issue and run with `revise_from` after a change. Verify changes in equipment size, capacity, operating point, physical routing and schedules individually. Adjacent zones can show small numerical or physical changes. Check the review issues and hourly outputs before accepting a revision.

This mode does not size outdoor-air ducts or approve an existing installation. Field flows, controls, intake quality, balance, operating hours, pressure and fan performance all need evidence. A missing use profile stops the run. Omitting the entire block retains the earlier aggregate load model.

## Automatic control review

When the task allows specific alternative heating setpoints, add the following block at the top level of the split brief. Replace the example with project values, including a source and an electricity allowance for the entire model. Check the controller and permitted deadband. Without this input, the original heating setting remains fixed.

```json
{
  "control_study": {
    "source": "Development assumption. Verify controller increments and operating limits.",
    "heating_c": [23.1, 23.2, 23.5],
    "max_extra_kwh": 30
  }
}
```

Use `bsa_issue_room_air` over MCP or run the commands below. The design-only command produces the initial proposal. The issue command simulates, checks and amends the authoritative plan before creating native components. Supply `--revise-from issued` and a fresh output path on a later issue. Issue glazing refinements separately.

~~~powershell
bsa coordination issue-room-air building.json brief.json --weather climate.epw --out issued --revit $revit --runner $runner --autocad $autocad
bsa coordination review-room-air building.json brief.json issued --out reviewed
~~~

* The control study checks primary and near-rating cooling assumptions with the same proposed split equipment, fan pressure and site weather. It tries each permitted alternative once across the rooms that fail at either speed in either calculation. All other rooms retain the task's heating setpoint. Up to six alternatives are supported, with precision up to 0.01 C. No field capability is inferred from the permitted precision.
* The search stops immediately when there is no comfort issue. Each trial checks equipment duty first. A required equipment change disqualifies the control-only option. Completed trials must meet both comfort tests with complete data in every room, preserve in-band hours and avoid additional heating or cooling unmet hours, new simulation warnings or exceeding either annual allowance. Choose the lowest total electricity in the primary calculation, then in the rating sensitivity. If none qualify, keep the original settings and review the outstanding issues.
* Inspect `Control/original.json`, `Control/<index>/annual.json`, the associated EnergyPlus inputs and SQL outputs, `plan.json` and `issue.json`. Each attempted setting records its own reasons. Preserve the full folder. To roll back, remove the optional control study in a fresh brief and reissue from the original source model. The original proposal remains bound to its original brief hash.
* Compare room comments on the reopened model, heating duty and proposed temperature on M-001 and the control decision in Performance.pdf. The heating setting is a proposed operating condition in the room properties. Verify actual thermostats and commissioning separately. The reopened simulation must reproduce the selected comparison. The independent `bsa_review_room_air` command rechecks saved trials, hourly setpoints, primary and rating results and service evidence without authoring.

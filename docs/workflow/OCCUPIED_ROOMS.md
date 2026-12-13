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

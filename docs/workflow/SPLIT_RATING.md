# Split cooling capacity and airflow

The selection table and the simulation use different rating conventions. The system selects the pair against the brief's total, sensible and latent criteria. That selection remains fixed throughout the comparison.

## Read a delivery

Use `bsa_issue_room_air` with the survey, split brief, weather and an unused output directory. Omit the optional proposal for automatic design. Review the original warning lines in `energy/base/eplusout.err` and the cooling capacity page in Performance.pdf. The report shows selection inputs, fan heat, a second cooling capacity, the corresponding sensible heat ratio and the effect on facility and HVAC electricity. Positive changes mean higher modelled consumption.

The [pinned equipment points](../../src/bsa/split_system/rating.py) cover FDXM25F9 and FDXM35F9 with their matching RXM-R9 units and FDXM50F9 and FDXM60F9 with the specified RXM-R units. A different suffix, duty, source or fan setting leaves the comparison pending. No partial group is substituted. Airflow remains at the issued operating point. The larger models use the rounded L/s values in the UK sheet, with the source m³/min retained in the record.

* `energy/annual.json` holds `cooling_basis`, including source pages and digests, applicability, all room inputs and review flags. The original runs remain `base`, `reference`, `alternative` and, for a targeted glazing comparison, `initial`.
* `energy/near_rating` contains a separate 8,760-hour EnergyPlus run for matching equipment. It shares the proposed controls, envelope, solar targets, weather, flow, fan, heating, COP and generic performance curves. Only the cooling coil's gross capacity and sensible heat ratio change. The checker compares the two expanded model files and reopens the native sizing and meter tables. A mismatched fan heat basis or another changed field stops the comparison.
* The [Daikin UK selection sheet](https://my.daikin.eu/content/dam/dauk/document-library/data-sheet/ac/R32/Split_SkyAir/FDXM-F9_RXM-R_Datasheet_1022B.pdf#page=2) distinguishes the UK cooling duty from nominal cooling. [EEDEN21B](https://e2e.si/wp-content/uploads/2023/04/RXM-R9_tehnicno-1.pdf#page=29) pp. 29 and 33 and [EEDEN21A](https://api.klimakosar.hu/storage/3600/daikin_perfera_ftxmr_datasheet_eng.pdf#page=47) pp. 47 and 53 give net cooling at 27 °C DB and 19 °C WB indoors, 35 °C DB outdoors, 5 m of piping and zero lift.
* [EnergyPlus 25.2 DX cooling inputs](https://bigladdersoftware.com/epx/docs/25-2/input-output-reference/group-heating-and-cooling-coils.html) use gross capacity at 26.7 °C DB and 19.4 °C WB indoors. BSA adds estimated indoor fan heat to the published net total and sensible outputs. The [fan model](https://bigladdersoftware.com/epx/docs/25-2/engineering-reference/air-system-fans.html) puts the motor fully in the airstream. At full speed the assumed heat input in W equals volume flow in m³/s times the total pressure rise in Pa divided by total efficiency.

## Example from a reopened installation

For the 25 pair, 0.145 m³/s × 95.04 Pa ÷ 0.45 gives 30.624 W of modelled fan heat. Adding this to 2,400 W net cooling gives 2,430.624 W gross for the sensitivity. The gross sensible fraction is (2,000 + 30.624) / 2,430.624. The comparison changes the airflow ratio from 61.70 to 59.66 L/s per kW of thermal capacity. The single-speed non-DOAS range is 40.27 to 60.41 in those units.

The two entering conditions differ. Pressure, efficiency and fan heat are model inputs. Passing a ratio check does not establish gross performance, refrigerant route corrections or a field operating point. Keep the review flag until appropriate product data are obtained. Treat [field measurements](SPLIT_MEASUREMENTS.md) separately.

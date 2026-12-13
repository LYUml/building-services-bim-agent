# Field readings for a ducted split issue

A fan chart predicts an operating point. An anemometer records local speed. Volume flow needs a flow instrument or a separate, justified area traverse. BSA keeps these quantities distinct.

## Link the log to the installation

1. Keep the issued folder intact. Copy `logger-map.json` to a working file. It identifies the issued `field-template.json` by SHA-256. Confirm every target against the reopened IDs, XYZ coordinates and operating conditions. Traverse numbers start at 1 in the order of the template.
2. Map the original UTF-8 CSV column names. Use one ISO 8601 timestamp column and a common sampling rate. Set `interval_s`, `tolerance_s`, `instruments` and `calibration_due` from the test record. Use equal-duration samples for dBA. Each source column and target must be unique. Remove unmapped channels and leave their readings pending. Preserve the original CSV and record all supporting instrument and calibration evidence.
3. Run `bsa_review_air_log` or its CLI equivalent. Inspect the summary, missing readings, unused columns, extrema, gaps and averages. Check sensor locations and controls on site. Use a copy of the generated measurements to enter only the drain and receptor observations, with evidence. The program never infers them.
4. Run `bsa_check_split_measurements` with the original export and the same map. The check recalculates channel averages and compares them with the submitted values. It rejects a changed UID, map for another template, edited reading or unmatched export. A timing exception, date change, individual excursion or unavailable reading requires review. A failure of the project criteria takes precedence. Manual records require comparison against the original. The issue and its design report remain unchanged.

~~~powershell
bsa coordination review-air-log raw.csv map.json --issued issued --out reduced
bsa coordination check-split-measurements building.json brief.json issued observations.json --record raw.csv --mapping map.json --out checked
~~~

Run in the selected project with the installed CLI. Use project-relative paths with MCP. The result in `checked/field-review.json` links the record and map digests, station values and original issue. No software result certifies field authenticity, commissioning or construction.

| Target suffix | Input units | Output |
| --- | --- | --- |
| supply_lps, return_lps | L/s, m3/h, m3/s, cfm | L/s |
| speed_ms | m/s, ft/min | m/s |
| temperature_c, control_c | degC, degF | degC |
| static_pa | Pa, kPa | Pa |
| dba | dBA | Equal-duration energy mean in dBA |

## Replay a public instrument log

Download `AAU_air_speed_50_percent_load_period.csv` from [the AAU data release](https://zenodo.org/records/21262042) into a project folder. From a repository checkout with the development interpreter, run the command below with the host-selected project root. Choose a fresh output directory. The check validates the exact file and independently recomputes all 16 channels.

~~~powershell
python benchmarks/split-system/check_air_log.py "$env:BSA_PROJECT_ROOT/AAU_air_speed_50_percent_load_period.csv" "$env:BSA_PROJECT_ROOT/air-test"
~~~

This independent measurement set has no connection to an issued model. Its outcome stays at review. A new survey must use its own log and mapping.

To check volume flow and pressure, use `dataset__2023_09_02__2023_10_04.csv` from [Melgaard et al., AAU office data v3](https://zenodo.org/records/10673763). This BMS export uses semicolons. The checker verifies the original digest, copies three columns into a comma-delimited file and includes both operating and idle intervals. The result describes the supply fan over the full recording period. It cannot be assigned to an individual terminal.

~~~powershell
python benchmarks/split-system/check_office_flow.py "$env:BSA_PROJECT_ROOT/dataset__2023_09_02__2023_10_04.csv" "$env:BSA_PROJECT_ROOT/fan-test"
~~~

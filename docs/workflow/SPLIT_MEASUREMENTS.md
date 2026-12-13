# Field readings for a ducted split issue

A fan chart predicts an operating point. An anemometer records local speed. Volume flow needs a flow instrument or a separate, justified area traverse. BSA keeps these quantities distinct.

## Take the test locations to site

With the HVAC installation, run the existing MCP tool `bsa_check_split_measurements` with the issued blank template before a visit. The equivalent command is

~~~powershell
bsa coordination check-split-measurements building.json brief.json issued issued/field-template.json --out stations
~~~

Open `stations/Field-checks.pdf` alongside `stations/field-review.json`. The PDF has the SHA256 of that review and the reopened RVT. The tool returns the PDF's path, digest and page count. A minimal installation without the reports profile can still run the JSON checks. Empty forms give a review result.

* Locate S and R using the reopened terminal IDs. The room plan uses shared XY metres and positive Y up. Follow the leaders to the dots. The diagram is for location only. Use the table for setting out. Test IDs follow the original logger order. Indoor heights are relative to the finished floor.
* Record temperature and speed at each position and the corresponding control temperature. Check supply and return against design and against each other. The twelve-point project test uses effective draft temperature (EDT) and point speed. It does not certify whole-room performance. Check the drain and downstream receptor separately.
* Window positions use survey XYZ, including absolute survey elevation. Compare measured total sound including background to the project limit. The source-only centre prediction and the optional whole-window bound have distinct columns. Where source maxima occur at different positions the bound need not be attained.
* Use a fresh output directory after testing. A Flag can appear even where the mean meets the criterion. It indicates an individual logged excursion. Check missing intervals, paired readings, instrument records and the full list of failures and pending items in the JSON. Do not fill missing observations with predictions.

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

## Read simultaneous checks

For each channel pair named `<id>/supply_lps` and `<id>/return_lps`, read `simultaneous.flow` in air-log.json or `air_log.simultaneous.flow` in field-review.json. BSA converts both to L/s before taking supply minus return. The mean signed difference can conceal opposite excursions. The mean absolute difference and the largest absolute departure retain those events. The peak record keeps its sign, both readings and the first time the peak occurred. A row with either reading absent contributes to the incomplete count only.

The issued cooling check applies the project imbalance tolerance to each pair. The simultaneous distribution screen needs the control temperature and all twelve temperature and speed pairs at the same instant. It records complete and incomplete rows separately, the count below the project fraction and the worst timestamp with one-based point numbers. The same point equation is used for both the averaged and instantaneous screens. Sequential handheld readings do not establish a simultaneous traverse. Check the sampling method, clock alignment and calibration before interpreting these results.

An isolated excursion changes a passing average to review. A failed average remains a failure. A system-level supply and return difference by itself cannot establish leakage or fan failure. Outside air, exhaust, pressure control and the instrument locations matter. Without the issued project the tool reports the differences with no acceptance limit.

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

For simultaneous flows, use [Ghalamsiah, Figshare v3](https://doi.org/10.6084/m9.figshare.29297999.v3). In `Public_ScientificData_AHUFaults/01_RBC-ASHRAE1312/Real/Summer/20070823`, keep the original baseline.csv and RetFan_Fail.csv together. The checker takes the intervals when the supply fan is on in both logs and recalculates the signed and absolute means and signed peak independently.

~~~powershell
python benchmarks/split-system/check_ers_flow.py "$env:BSA_PROJECT_ROOT/20070823" "$env:BSA_PROJECT_ROOT/ers-test"
~~~

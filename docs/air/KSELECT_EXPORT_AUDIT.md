# SD-01 maximum flow export

The review used the existing K-Select report and Krueger 2012, page B1-12.
The SD-01 design flow of 132.207946 L/s converts to 280.132774 CFM.
The native export rounds to 280 CFM.

| Check | Observation | Interpretation |
| --- | --- | --- |
| Pressure | Interpolation gives 22.780658 Pa total and 12.844740 Pa static. | The displayed 0.09 in H₂O agrees with total pressure at two decimals. The generic label leaves the convention open. |
| Throw | The table gives 14 ft (4.2672 m). The summary on the same page gives 14.0 m. | The converted table value agrees with the archival result. Retain both labels and exclude the metric summary from design inputs. |
| Acoustics | At 279 CFM, NC 20 agrees and octave band 5 differs by 1 dB. | No acoustic tolerance was established. |

The calculation used `terminal_performance` and independent Decimal interpolation.
This check used saved outputs. The original report and review files remain private.
Minimum-flow selection, ADPI, room loads, fan duty and installation require separate checks.

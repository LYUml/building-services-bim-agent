# Existing K-Select MCP consumption

`bsa coordination terminal-product` and `bsa_verify_terminal_product` now check one
to ten scheduled marks through the pinned 0.1.1 upstream report verifier and generate
an editable product schedule. The BSA package contains the Apache-2.0 request validator and PDF verifier from the pinned toolkit. Both CLI and MCP use the installed BSA interpreter. Supply `--autocad` for DWG creation, independent reopening and a fixed-scale plot.

The input schema is `bsa.terminal-product/1`. Each entry in `terminals` supplies a
unique `mark`, project PDF path and `request` with model, neck_in, module, border,
airflow and airflow_unit. The upstream verifier checks all seven selection conditions.

The two public 8-inch regression PDFs produced CAT-112 at 52.86 L/s, 2.49 Pa and
2.44 m throw, and CAT-300 at 141.58 L/s, 27.40 Pa and 4.27 m throw. Their numeric
NC entries are unavailable and 22 respectively. AutoCAD reopened all 35 editable
entities on the A4 schedule. A 20 mm reference measured 20.024 mm. The plotted
marks, border, units, duties, pressure, throw and NC were visually checked. A
wrong neck and a wrong airflow were both rejected. The public floor uses a different
152.4 mm neck. Its schedule retains the values from its own native families.

BSA maintains the portable verifier from commit `3eecd3710e976927c4b7c639900e833d12150453` under `src/bsa/_air/kselect`. Its Apache-2.0 licence, upstream NOTICE and file hashes ship with both wheel and ZIP. Users supply their native selection PDFs. [Source manifest](../../src/bsa/_air/kselect/upstream.json)

### Earlier live-toolkit trial

Actual initialize/get_capabilities/get_status/verify_result calls execute using
the toolkit's isolated installed runtime. The live session is blocked by an
existing report window; its guard is retained and no arbitrary dialog is closed.
Instead, the user's already saved 112CFM native result is verified against the
project's actual SD-01 minimum52.8831785L/s request, rounded by the toolkit to
112CFM (52.8581136L/s). All seven identity/flow/condition checks pass. The original
PDF hash matches its original saved result; a private copy is rendered and
actually inspected. This is reuse of an existing native run, not a new GUI run.

The adapter preserves raw NC10 and table dash but returns usable NC=null with a
warning. It also checks the summary's mislabelled throw against the feet table:
8ft converts to2.4384m, never8m. Those existing upstream guards are reused intact.

## Engineering findings

Native total pressure displays0.01inch water. Under an explicitly assumed
nearest0.01 display rule, its interval is1.24544455..3.73633365Pa. Existing archival
catalogue linear interpolation at the same effective flow gives3.98757238Pa,
independently checked with Decimal. The intervals do not match. The displayed
2.4908891Pa conversion is not a measurement with that precision. No pressure
method is silently replaced or new fitting correlation adopted.

At nominal8ft, all four inherited SD-01 diagnostic characteristic lengths meet
the existing paired20/40Btuh/ft2 manufacturer curve screen for the conditional
minimum-load scenario. With an assumed nearest-foot interval, north/south no
longer pass the whole-interval screen. Source-stroke margins and all internal
curve knots are retained. Maximum14ft stays outside paired40/60 source domains.
No actual load interpolation, accepted characteristic length or measured/native
ADPI result follows. The toolkit explicitly does not automate ADPI.

The original rigid network still has 30 conditional fitting paths and 33 numerical gaps.
Fan duty, acoustics and installation remain open.

See the [maximum flow export audit](KSELECT_EXPORT_AUDIT.md) for the
conflicting throw units and pressure convention.

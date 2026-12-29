# Local and whole-network pressure evidence

## Reconcile a local duct chain

For the saved source-bound local duct chain, use `duct_chain_analysis` depending on
`duct_fitting_chain`. Read `docs/air/DUCT_CHAIN_ANALYSIS.md`. Inherit every port flow
and air condition from the exact source schedule, and read saved native cross-sections
and separate straight length. Keep actual-port velocities separate from the
equivalent-round friction velocity. The actual 16-port case conserves flow and computes
a straight contribution, but eight fitting paths still require applicable rectangular
loss/reference-velocity/friction-inclusion data. Missing coefficients are null, full
pressure is unavailable and pressure-gated outputs remain pending. Do not substitute
circular pipe coefficients, original full centreline length, zero losses or a finite
straight subtotal for complete pressure/fan acceptance.

Inspect `boundary_paths` from `bsa.duct_chain_analysis` before using local pressure
results. Keep inlet-to-outlet paths separate. Shared straight contributions must not be
added across parallel outlets. Full pressure and `critical_path` stay null until fitting
applicability, losses and boundary conditions are established. The reviewed
hvac-pressure 0.1.1 wheel is an executed research candidate only. Silent bounds clamping
and rounded-tee/two-parallel-side requirements prevent direct use for the current sharp
tee and two-dimension-changing taper case. See `docs/air/DUCT_CHAIN_ANALYSIS.md`. Do not
install it as an accepted solver.

## Trace the complete source network and its boundaries

For the verified source compound network, use `source_network_analysis` per
`docs/air/SOURCE_NETWORK_ANALYSIS.md`. Inherit exact schedule air/flows, bind every
native port, independently accumulate actual saved downstream demands and retain
absorbed-section flow obligations. Read native cap sizes/straight lengths and trace all
outlet paths. Missing fitting/joint/terminal/equipment losses stay explicit. Neither
whole-model straight subtotal nor a known straight-only path is complete fan duty.
Require fresh source/native/path replay.

For source-positioned VAV/plenum logical closure, see
`docs/air/LOGICAL_SUPPLY_NETWORK.md`. Preserve unknown internal areas and physical-cap
status. `boundary_paths` propagates `interface_basis`/`physical_cap_verified`. Logical
joins cannot certify material caps. Use fresh annotated ledger outputs after method
changes. One logical tree does not prove open device airways, pressure balance or
complete pressure.

For source-linked coefficient tables on the complete native source network, use
`source_fitting_data` per `docs/air/SOURCE_FITTING_DATA.md`. Reuse the existing bounded
sparse-table engine and native transition guards. Canonical profile dimensions must
match actual material caps. Never round ratios or widen source bounds. Preserve signed
partial values, null cells, unsupplied paths and all original requirements.
Physical/friction/interaction review and complete fan pressure remain pending even when
a numerical table query succeeds.

## Read the ledger and prioritise missing data

For independently reconciled outlet pressure evidence and shared missing-data coverage,
use `source_pressure_ledger` per `docs/air/SOURCE_PRESSURE_LEDGER.md`. Keep signed
partial sums, null values and excluded end-straight studies. Coverage ordering
prioritizes source research, not hydraulic criticality. No complete pressure/fan duty or
physical acceptance follows from numerical coverage.

AI clients can run/inspect the pressure evidence ledger, page numerical gaps and read
exact outlet evidence per `docs/workflow/MCP_PRESSURE_LEDGER.md`. Use the inspected
record SHA256 for bounded reads. Reads do not repeat source/native verification.
Preserve signed partials, nulls and global engineering gaps. Outlet-coverage order is
research priority, never critical-path or fan-duty acceptance. Current ledger joins
require unique, fully represented straights and relative-only subtotal correspondence.
Generate fresh outputs after method changes. Do not rehash old manifests or treat
boolean values as missing-path counts. The ledger also reconstructs the cached paths
from the existing complete port/interface/span/boundary graph. Missing graph fields
cannot skip this gate. Divergent-tree continuity is not physical joint or installation
acceptance.

# Native OpenFOAM mesh import

The existing main mesh now imports through the official blueCFD-Core 2024-1
OpenFOAM 12 native gmshToFoam utility, build 12-8e8552546d20. Runtime files were
extracted in an isolated directory using innoextract 1.9; no installer scripts,
system MPI, file associations or context menus were applied. Child-process
environment selects serial dummy Pstream. OpenFOAM is GPL-3.0-or-later;
innoextract is zlib/libpng licensed. No runtime binaries are redistributed.

Default ASCII output rounded source coordinates by up to 0.00005 m, exceeding
the approximately 0.00001 m minimum edge. Native checkMesh then detected 14043
negative-volume cells and 41 open cells before a floating-point exception.
The failed case is preserved privately. A separate import of the identical
source with controlDict `writePrecision 17;` preserves all 126183 source points
exactly, all 265741 cells and the six expected patch face counts. No remeshing,
threshold relaxation or geometry change was used. Face areas and cell volumes
are positive; topology and face-pyramid checks pass.

The high-precision mesh still **fails three native quality checks**: high aspect
ratio, small cell determinant and small face interpolation weight. Maximum
non-orthogonality is 74.459 degrees (five faces above 70); these warnings also
remain explicit. No pressure solve or engineering acceptance follows.

checkMesh returns zero despite its `Failed 3 mesh checks.` conclusion. The thin
standard-library `bsa.openfoam_mesh_review.assess_check_mesh` reader therefore
requires an unambiguous `Mesh OK.` and completed `End`, a zero exit code, and no
failure or fatal markers. It changes no native thresholds. Three targeted tests
cover zero-exit failures, terminal success and incomplete/conflicting/crashed
logs; both actual main-case logs replay as not passed. This reader is scoped to
a single serial OpenFOAM 12 checkMesh invocation, not arbitrary log aggregation.

Executed values are in [the sanitized receipt](../evidence/openfoam-import-precision.json).
Private meshes, logs and workstation paths remain excluded from public snapshots.
Both existing plenum families also import without remeshing: 823552 and 869970
cells, respectively. Their 340380 and 359493 points exactly match their source
coordinates. Both native checkMesh runs complete but each reports the same three
quality-check categories failed, despite exit code zero. Their positive volumes,
face checks and remaining quality statistics are retained in the receipt.
Next: diagnose the retained layered-cell quality and establish a source-backed
solver benchmark before accepting project pressure results.


## Executed native solver and defect locations

The packaged official pitzDailySteady case now completes native blockMesh,
checkMesh and foamRun under the same isolated serial environment. All copied
case inputs remain byte-identical to the packaged tutorial. The local mesh
dictionary differs from the Allrun shared resource only by its copy comment
and whitespace. An initial absolute Windows -dict path failed native path
resolution; the packaged local dictionary succeeds. Mesh OK and native SIMPLE
convergence at iteration286 are recorded, using unchanged tutorial residual
controls. This is an executed backend smoke check, not physical validation or
project pressure acceptance. See [runtime receipt](../evidence/openfoam-native-tutorial.json).

Native -writeSets on the existing first plenum provides actual failed-cell and
face IDs. Cell classification independently counts owner/neighbour face
incidence:256436four-face tetrahedra and567116five-face prisms, agreeing with
native stats. All5552high-aspect cells are prisms. Of250706small-determinant
cells,250702are prisms and4are tetrahedra. All6low-weight internal faces join
tetrahedra. Their vertex-average locations are recorded (not volume centroids).
Thus thin layers explain much of the failure but do not explain all defects;
local tetrahedral quality also needs correction. No threshold was relaxed.
See [location receipt](../evidence/openfoam-plenum-quality-location.json).


## Constrained core and prescribed outlet flow

Extracting the original256436tetrahedra with38234explicit boundary triangles
and reclassifying nodes lets pinned Gmsh4.15.2 operate on the core while fixing
the prism interface. Relocate3D changes22843internal nodes only; source surface
and all volume connectivity are unchanged. Native minimum interpolation weight
improves0.0245058to0.0306360, but six failing faces remain. A separate default
tetrahedral optimizer with threshold0.8 (an optimization target, not a native
check relaxation) yields246504tetrahedra with all567116prisms and core boundary
faces preserved. Native low-weight failures decrease6to4 and small-determinant
cells250706to250705. Three failed check categories remain. All volumes remain
positive and total volume matches source within1.4e-15m3. Netgen changes core
boundary connectivity and is rejected before export. No pressure acceptance.
[Executed candidate receipt](../evidence/openfoam-constrained-core.json).

A separate adaptation of the already-executed official pitzDailySteady case now
executes flowRateOutletVelocity at0.000254m3/s (positive outward). All pressure
patches use zeroGradient with pRefCell0/pRefValue0. Native surfaceFieldValue
signed phi sums over200consecutive iterations290..489 give maximum relative
outlet error and global imbalance1.0672e-15. Independent polygon-area integration
of saved400U yields0.00025399999999999994m3/s. The1e-10 comparison target checks
boundary algebra, not physical accuracy. Native initial convergence occurs289;
its original loose residual stopping is then removed solely to collect a fixed
200step observation window. No pressure-stability or physical-validation claim.
OpenFOAM12 reads system/functions ahead of controlDict/functions; the initially
ignored observer is preserved and corrected. End489fields were not written under
the inherited100step cadence, so independent checking uses saved400within the
window. Multi-outlet operation and actual project physics remain unverified.
[Executed flow receipt](../evidence/openfoam-prescribed-flow.json).


## Two independently prescribed outlet patches

The same official tutorial mesh has its57outlet faces partitioned into30and27
faces without changing points, faces, owner or neighbour arrays. Targets are
one-third and two-thirds of0.000254m3/s; these are explicit numerical test values,
not project design inputs. Mesh OK and600native steady steps complete. Over
steps401..600 each target is met within6.403e-16relative and signed global
imbalance within5.870e-16. Independent600U polygon-area integration agrees for
both patches. This tests two independently controlled boundary partitions on
ONE outlet, not actual separate duct branches or physical pressure accuracy.
[Executed two-patch receipt](../evidence/openfoam-two-outlet-patches.json).

The stdlib bsa.cfd_flux_window.assess_flux_window requires conservative signed
targets, exact finite named fluxes and a complete consecutive integer-step
window. It checks each branch and signed total, without absolute-value masking.
Four targeted tests include wrong split despite exact total balance, reversal,
missing/nonfinite data and duplicate steps. Actual200native samples pass with
an explicit1e-10boundary-algebra target. Pressure and engineering acceptance
always remain false. Caller must separately bind patch names, steps and units.


## Analytic laminar pressure and units

The existing synthetic channel benchmark parameters are reused in a native
OpenFOAM planar Poiseuille case: L1m,H0.1m,Umean1m/s,nu0.01m2/s,48x32cells and
explicit0.01mempty-direction depth. These are benchmark values, not project air
properties. This is a native blockMesh case, not byte-identical to the SU2 mesh.
The inlet parabola is sampled at actual native face centres. Mesh OK and1000
steady steps complete with no turbulence model. The1%relative target is written
before execution. Actual1536cell centres are independently reconstructed from
owner/neighbour face vertices;896cells within0.2<x<0.8m are compared.

The analytic solution u=6Umean(y/H)(1-y/H) gives
 d(p/rho)/dx=-12nuUmean/H^2=-12m/s2.
Native slope is-11.98246208, relative error0.14615%; native velocity-profile L2
error is0.05954%. Both pass the declared1%synthetic check. Native saved p has
dimensions[0 2 -2 0 0 0 0], so it is kinematic pressure, not Pa. Multiplying by
an explicit test density1.2kg/m3 gives-14.37895450Pa/m against-14.4Pa/m.
This checks laminar pressure handling and conversion only; turbulent fittings,
actual branch pressure, station correspondence and project acceptance remain
unverified. [Executed analytic receipt](../evidence/openfoam-analytic-channel.json).


## Actual first-family startup, rejected pressure

The existing optimized first-family813620cell mesh executes a bounded10step
native kOmegaSST startup. Inheriting old uniform inlet speed over the native
inlet area changes Q by0.0052923%relative to source design; this first trial is
retained and not adopted. A separate trial directly binds flowRateInletVelocity
and all four flowRateOutletVelocity targets to the current family-review VAV-01
maximum flow0.5756751425686069m3/s and its four source fractions. Density1.2,
mu1.81e-5 and inletI0.05/viscosity-ratio10 are inherited explicit assumptions.
The previous10field is numerical initialization only. Bounded first-order
upwind replaces higher-order convection for diagnosis. Ten steps preserve all
five signed source targets within1.221e-14relative; negative-k bounding events
fall from5to0. This is neither a200step window nor pressure convergence.

A single additional step verifies native pressure output. The packaged pressure
function creates Pt in Pa, and surfaceFieldValue average with weightField phi
computes signed flux-weighted averages (not areaAverage or an unsupported
weightedAverage operation). Independent saved11U/p/phi reconstruction checks
all24556port faces; zeroGradient p comes from native owner-cell internal values
because the saved boundary does not serialize values. Native Pt agrees with
rho*(p+|U|^2/2) within7.276e-12Pa and averages within7.276e-12Pa.

Crucially outlet_1 has maximum local speed357.880m/s, while other ports are
approximately3.6--4.3m/s. The unconverged pressure field is REJECTED; successful
flow control and exact observer algebra do not make it usable. No pressure
component is filled in the project ledger. Next: localize this spike before
further iteration. Native smooth low-Re nut0/k0/omegaWallFunction equivalence to
previous SU2 settings, SST applicability and three mesh-quality checks all remain
unverified. [Actual startup receipt](../evidence/openfoam-actual-plenum-startup.json).


## Source-preserving history adapter

bsa.openfoam_history reads pinned two-column surfaceFieldValue sum(phi) and
average(Pt) records for steady deltaT1cases. It requires exact column headers,
finite values, consecutive integer times and complete newline-terminated rows.
It rejects duplicate restart times, missing rows and misaligned patch histories;
it does not silently merge or trim segments. Caller binds phi=m3/s, verified
Pt=Pa, actual weighting and an explicit source density. Conversion uses
inward-positive mass=-rho*phi and leaves Pt unchanged, then reuses the existing
cfd_convergence numerical assessor without changing its thresholds. Three tests
cover sign/density/pressure handling, incomplete/nonfinite/duplicate rows and
cross-channel misalignment. Actual frozen first-family startup0segment replay
passes flow/mass but correctly FAILS pressure stability across20samples. This
is deliberately not a200step assessment. [Executed adapter receipt](../evidence/openfoam-history-adapter.json).

Cold-start source-flow diagnostics reduce global peak speed205.290at saved10
to39.151at20,18.386at30 and7.031at50. The60step run completes normally but its
latest saved field is50, because native time indices inherited an offset from
copied initialization metadata. A bounded200step continuation therefore resumes
from actual saved50, retaining old51..60observations separately instead of
counting overlap twice. This live continuation has no acceptance result yet.


## First actual complete numerical window

The bounded continuation finishes250normally and writes the complete250field.
The adapter uses only native postProcessing50times51..250 (200consecutive
samples), without stitching the overlapping older51..60segment. All signed
source flows and global conservation pass. All four total-pressure differences
are positive, but their range/mean is39.3%--59.6%, exceeding the unchanged0.5%
numerical target. The complete window FAILS; no design pressure is adopted.

Final250global peak speed is6.697m/s with no negative-k bounding events. Last50
pressure ranges are0.941%,1.354%,1.449%,0.394% for outlets0..3: substantial
settling versus the full early window, but not a200step acceptance. This supports
a further bounded source-identical continuation with only equation relaxation
0.5to0.7. It starts from actual saved250, caps at650, expects fields430/650 and
will assess only451..650. Source physics, grid, exact flow targets and numerical
acceptance thresholds are unchanged. Mesh, model, higher-order and physical
validation remain open. [Executed failed window](../evidence/openfoam-plenum-window.json).


## Project command

Run `python -m bsa.openfoam_history --manifest <project-relative.json>
--output <new-project-relative.json>` with host BSA_PROJECT_ROOT explicitly set.
The manifest uses schema bsa.openfoam-history.v1, units {phi:m3/s,Pt:Pa},
time_basis steady_deltaT_1, positive density_kg_m3, inlet name,
outward_volume_targets_m3_s, basis_files mapping and patches mapping. Each patch
supplies flux and total_pressure project-relative native file paths from ONE
explicitly selected segment. Basis files bind source and observer records by
hash; their presence is not independent engineering approval. All paths resolve
inside the host project; documents cannot select the workspace. Changed inputs,
wrong units, path escape and existing outputs are rejected. Default window200;
smaller explicitly requested windows are flagged complete_200_step_window=false.

The command reuses the same parser and convergence assessor. Five targeted tests
now cover parser controls, source-unit sign conversion, project path containment,
small-window scope and preserved existing output. Actual CLI execution against
the frozen native51..250segment reproduces all previous numerical values and
correctly returns complete200=true,numerical=false,engineering=false. Provenance
binds manifest, all10native files, four basis files and both method hashes.
[Actual CLI receipt](../evidence/openfoam-history-cli.json).


## Bound observation window and startup figure

An optional manifest expected_window binds exact integer endpoints and count.
A complete but different200step segment is rejected before output. Actual CLI
replay with expected51..250 matches the frozen dataset; an explicit wrong451..650
control using the same frozen data rejects and creates no review. Six targeted
tests pass. The pending native650manifest requires451..650; earlier observations
cannot be mistaken for that final window. [Bound-window receipt](../evidence/openfoam-bound-window.json).

The frozen first-window pressure curves and saved-field velocity checkpoints
are plotted below. Velocity uses a logarithmic scale and only actual saved-field
checkpoints; dashed joins do not assert intermediate values. The plotted stage
fails pressure stability. Actual PNG visual inspection corrected initial title,
legend and annotation overlap; identical clean figure bytes are copied to the
course calculation figures. [Figure source hashes](../evidence/openfoam-startup-figure.json).

![Unaccepted plenum numerical startup](../figures/openfoam-plenum-startup.png)


## Later complete numerical window

The next bounded run finishes650normally with a saved650field. The native CLI
requires and assesses exactly451..650. Flow and mass pass, all four differences
remain positive, but relative pressure ranges are0.776%,2.627%,1.521%,1.971%:
still above the unchanged0.5%target. This remains a FAILED numerical window.

All six saved fields contain813620finite cell values; k,omega,nut are nonnegative.
Native p and Pt dimensions are respectively kinematic pressure and Pa. Global
speed maximum6.714m/s and no negative-k bounding events confirm the earlier
high-speed startup anomaly has decayed in the saved fields. Initial residuals
are retained separately, including all pressure nonorthogonal correctors;
this receipt does not assign a new residual acceptance threshold. First-order
accuracy, three mesh-quality checks and physical/model/station applicability
remain open. No pressure is transferred into the design ledger.

Because pressure variation fell from39--60% to0.78--2.63% and residuals continue
to fall, an explicitly bounded source-identical continuation resumes saved650
(index660) to1050, with expected fields785/1050 and required window851..1050.
No numerical or physical parameters or acceptance thresholds change in this
continuation. [Executed later window](../evidence/openfoam-plenum-window-650.json).


## First passing actual plenum numerical window

The unchanged continuation finishes1050normally. The exact required851..1050
window passes signed flow, global conservation and all four positive pressure
range/mean targets. Relative ranges are0.00877%,0.00590%,0.15223%,0.02196%, all
below0.5%. Conditional window means are5.83018,6.01069,3.28856,3.75718Pa for
outlets0..3. These are ONE representative first-family maximum-flow case under
smooth-wall, first-order assumptions, not accepted component or network losses.

All six saved1050fields contain813620finite cell values. k,omega,nut remain
nonnegative; speed maximum6.71436m/s; no negative-k bounding events. Residual
ranges are reported separately, including all pressure nonorthogonal correctors;
the numerical-window assessor does not independently grant residual/model/mesh
or physical accuracy approval. The original374conditional/84gap ledger is not
filled from this result. Mesh-quality exceptions, source stations, roughness,
product correspondence and higher-order accuracy remain open.

A separate20step higher-order comparison copies the actual1050state without
resetting time/index or changing geometry/flow/model. It restores the executed
official tutorial linearUpwind grad(U) and limitedLinear turbulence convection.
The stable first-order case is preserved; no higher-order acceptance follows
from merely starting this trial. [Actual passing numerical receipt](../evidence/openfoam-plenum-stable-window.json).


Higher-order screen outcome: native1070finishes normally after20new steps, but
19steps require negative-k bounding (minimum prebounding-0.20734), saved speed
maximum20.161m/s and pressure stability fails. This is a rejected startup screen,
not a complete200step higher-order assessment. Exact flow/conservation alone
cannot validate accuracy. The passing first-order1050case remains preserved and
unadopted. Next: inspect the existing wall-layer/core transition mesh and actual
y-plus before another higher-order run, rather than extending this unstable
trial. [Rejected higher-order screen](../evidence/openfoam-plenum-high-order-screen.json).


## Measured wall resolution and same-geometry mesh candidate

Native foamPostProcess with incompressibleFluid/yPlus reads the preserved1050
field: wall y-plus min0.004127,max0.237563,mean0.091672. All pre-existing saved
field hashes remain unchanged. This is measured output of the numerical model,
not an installation measurement or validation of smooth-wall applicability.

The same pinned Gmsh4.15.2/BRep workflow generates a separate mesh with40micrometre
first layer and17layers instead of10micrometre/22layers. Growth1.2933369509
preserves total wall-layer depth0.01067279626m. A same-shear scaling suggests
max y-plus0.9503, but the new model must reverify it. Tangential mesh controls
and source BRep remain unchanged. Five generation warnings were observed;
full generation warning text was not persisted, so this is not a clean-generation
acceptance claim. Independent coordinate/connectivity/exterior/orientation checks
pass for the exchange; exactly1156proven internal wall marker faces are removed.
The old22layer1496count check is preserved as an initial failed verifier attempt,
then replaced with the actual17layer1156expectation, without changing geometry.

The existing constrained tetra-core optimizer preserves all prism/interface and
surface connectivity, moving23047unprotected internal nodes. Native optimized
mesh has684730cells (438226prisms,246504tetrahedra), positive volumes and identical
five native port areas. Maximum aspect ratio drops2493to623and passes. Remaining
native failures are117366small-determinant cells and4low-weight faces; maximum
nonorthogonality84.255degrees remains. The same two quality categories remain
unaccepted. [Executed wall-resolution receipt](../evidence/openfoam-wall-resolution.json).

A separate new case is being initialized from the preserved first-order1050field.
The packaged mapFields rejects cellVolumeWeight; its actual source exposes
interpolate/inverse-distance mapping. That corrected mapping is initialization
only and does not claim conservative transfer or accepted pressure.


## Native mapping and controlled scalar-transport diagnosis

The corrected native interpolate mapping finishes successfully. A failed earlier
attempt had an old-size target nut boundary array; its target fields and log are
preserved. Rebuilding that calculated initialization boundary and checking all
serialized patch sizes precedes the successful retry. Original six source field
hashes remain unchanged. All six mapped fields have684730finite cell values;
k,omega,nut are nonnegative. Inverse-distance mapping is an initializer, not a
conservative transfer or a solved pressure result. Mapped Pt and yPlus are not
trusted as new derived fields: native postprocessing regenerates them while
preserving the five basic field hashes. Initial new-grid max y-plus0.84405.

The same full-order20step screen on the improved grid still produces19negative-k
bounding events and fails; the mesh change alone does not resolve this behavior.
A controlled counterpart copies all five initial fields byte-identically and
changes ONLY k/omega convection to bounded upwind, retaining higher-order U.
It finishes20steps without negative-k bounding, all five signed flows and mass
pass, all six fields are finite, turbulence fields nonnegative and speed maximum
8.981m/s. Native solved20y-plus max0.97345meets the declared numerical target1.
Pressure stability still fails and this is NOT a complete200step window or fully
higher-order solution. [Executed mapping and diagnosis](../evidence/openfoam-resolution-initialization.json).

The mixed case now has a bounded unchanged-parameter continuation from saved20
to420, expected fields210/420 and required window221..420. No design-ledger
pressure is adopted and both native mesh-quality failure categories remain open.


## Controlled wall-normal resolution outcome

New-grid first-order420 finishes normally and its221..420 native200-sample
window passes unchanged flow, mass and0.5%pressure-range criteria. All six
684730cell fields are finite, turbulence fields nonnegative, no negative-k
bounding is recorded. Native yPlus max0.968818 meets the predeclared target1;
postprocessing preserves all six saved field hashes. Qualified first-order
mean pressure changes versus old-grid851..1050 are -0.4522%, -0.3987%,
-0.5468%, -0.6410%. This compares wall-normal distribution only, not full
grid independence or physical validation.

Same-grid mixed convection420 also finishes normally with finite fields and
no negative-k bounding, but pressure ranges5.44�21.17%fail the unchanged
0.5%criterion. Last50-step outlet2/3 ranges worsen, residuals remain around
1e-3, and final max yPlus1.18165 exceeds target1. Do not blindly extend or
adopt these pressures. This demonstrates scheme sensitivity, not its unique
physical cause. Both native mesh-quality failures remain open.

A separate official OpenFOAM12 cellLimited Gauss linear1 grad(U) trial keeps
all other methods and initial fields unchanged. Startup20 is finite, has no
negative-k bounding and max yPlus0.962587; its bounded21..220 window is pending.
It is not a higher-order acceptance. See the
[executed comparison](../evidence/openfoam-controlled-resolution.json) and
[official numerical schemes](https://doc.cfd.direct/openfoam/user-guide-v12/fvschemes).

## Completed limited-gradient and limited-vector trials

The limited-gradient21..220 window is now confirmed failed: four relative pressure ranges11.828%,6.422%,43.833%,49.330%; native maximum yPlus1.08966 also exceeds target1. A separate limitedLinearV1 velocity-convection counterpart retains the exact same five initial fields, native mesh, gradient, turbulence convection, relaxation, model and observers. Its continuation from saved20 to220 ends normally; all six684730cell fields are finite with nonnegative turbulence, and no negative-k bounding is recorded. Flow and mass checks pass, but the full21..220 pressure ranges7.436%,5.592%,27.923%,27.639% exceed the unchanged0.5%target. Native maximum yPlus1.25667 fails target1; postprocessing preserves all six primary field hashes. Four independently reconstructed200sample pressure mean/range checks match. No new pressure is adopted and neither failed case is extended.

Read-only native mesh localization separates two existing failure classes:117366small-determinant cells comprise117363five-face cells and3four-face cells; all four low-weight faces lie between tetrahedra, adjacent to7distinct cells including the3small-determinant tetrahedra. This identifies where to investigate, not the unique cause of pressure instability. The earlier Netgen trial already changed protected core-boundary faces and was rejected; do not repeat it as an untried remedy. Original mesh and geometry remain unchanged. Source data/test-plane correspondence, native mesh quality, method sensitivity and physical validation remain open. [Executed outcome](../evidence/openfoam-limited-vector-outcome.json). Coursework Plenum Numerical Study contains the complete200row pressure/flow history and check JSON; no private raw fields are published.

## Actual native hex-dominant feasibility

A constrained Relocate3D5pass trial on the existing684730cell resolution-core-optimized grid moves20734internal nodes while preserving core connectivity, all protected prism/surface coordinates and core-interface faces. Native import retains unique coordinate correspondence within3.553e-15m and five areas within1.194e-15m²; the same117366small-determinant cells and4low-weight faces remain. This is not a successful mesh repair or reason for another pressure solve.

The pre-existing native surface exchange is independently reconciled:29019vertices,48134source polygons and58034native triangles partition every source face with identical group/orientation and zero area-vector error. A rigid numerical origin[68.245932,18.590709,0]m makes local/world inverse coordinates exact; the existing world geometry is unchanged. Native17digit surface roundtrip preserves every vertex, triangle and group. Native surfaceCheck confirms a closed single connected consistently oriented zone. The old reported world bounding box containing0is not evidence of an actual0vertex: none exists in either source/native serialized surface; no claim about its internal cause is made.

Official bundled OpenFOAM12 blockMesh/snappyHexMesh templates now actually execute, with explicit500000cell scale target and no wall layers. The actual62995cell/77584point hex-dominant candidate passes determinant and interpolation-weight checks previously failed by the layered mesh:minimum determinant0.54099, minimum weight0.24829, max aspect4.0903 and max nonorthogonality33.7087degrees. Native allGeometry still fails2004concave cells. Volume changes-0.020777%relative to the prior reference mesh; outlet areas change up to0.016644%, with port-plane drift up to0.133975mm. These are measured differences, not newly invented acceptance tolerances. Wall layers/yPlus, geometry fidelity, mesh sensitivity, pressure convergence and physical applicability remain open; no pressure solver or CAD regeneration executes. [Native mesh and source correspondence](../evidence/plenum-native-hex-feasibility.json).

## Native feature-aware uniform mesh quality milestone

Source inspection confirms the Foundation12 concave-cell routine also flags planar face-centre relationships; the often-suggested nSmoothInternal key belongs to another fork and is absent from the inspected12snapParameters constructor. No unsupported key or relaxed check is used. Increasing only interior refinement1to2 to match the existing surface2level produces142480cells and reduces the native concave count2004to4. This is evidence of sensitivity to refinement transitions, not proof every removed flag was spurious. All four remaining cells are independently localized on the wall near reentrant connections; their vertex convex-hull/fan-volume diagnostics differ by about38%, so they are not dismissed as harmless planar flags. A separate exact cap-plane projection moves390vertices but introduces17low-quality/negative decomposition faces and is rejected; original candidates are preserved.

The official bundled150degree surfaceFeatures template now extracts source edges and region boundaries. Explicit feature snapping replaces implicit snapping while preserving source surface, background, uniform refinement,500000cell scale target and quality criteria. Native surfaceFeatures/blockMesh/snappyHexMesh/checkMesh all finish normally. The actual142480cell/151473point candidate passes full -allTopology -allGeometry with Mesh OK: max aspect3.34579, max nonorthogonality31.32371degrees, max skewness0.604113, min determinant0.545349 and min interpolation weight0.273357. Five port planes now have zero measured distance and outward normal alignment1, without manual projection. Relative outlet area changes remain up to-0.154809%, and volume differs-0.022278%from the prior reference mesh; these remain measured discretization effects, not accepted product tolerances.

This closes native mesh-quality failure for this unlayered representative plenum only. Wall treatment/layers, yPlus, geometry/mesh sensitivity, boundary/test-station correspondence, pressure convergence and physical validation remain open. No pressure solver, CAD edit or new generic engine/MCP runs. [Actual feature-mesh receipt](../evidence/plenum-native-feature-mesh.json); course Hex Feature Mesh Check.json and Hex Feature Port Geometry.csv accompany the existing studies. The numerical source surface and physical IFC remain unchanged.

## Actual layer coverage is a separate gate

An18layer/30micrometre trial on the passing source-feature mesh finishes with Mesh OK but its final wall nSurfaceLayers is uniform0:15438wall faces have no layers. The intermediate Added277884outof277884(100%)message is not final coverage. The pinned native foamDictionary actually reads boundaryField/air_wall/value and returns uniform0; on this Windows build a case working directory and relative field path are needed. Original passing mesh hashes remain unchanged.

The reusable assess_layer_coverage helper in openfoam_mesh_review consumes caller-bound patch face counts and native layer values, and independently rejects this real result. It rejects malformed counts/types, cannot let an average count hide missing faces, and keeps wall-area coverage, actual first height, yPlus and engineering acceptance separate even if all declared face counts are sufficient. Five new controls and fourteen related tests pass. No new dictionary parser, solver, mesher, MCP or native-field writer is added. [Actual zero-layer gate](../evidence/plenum-layer-coverage-gate.json).

Source-derived generation diagnosis: for an ideal orthogonal rectangular cell with thickness/tangent ratio r, the generator determinant is27r²/(1+2r)³. At30micrometres/10mm it is0.000238678, below the unchanged0.001criterion; an ideal maximum tangential size is4.839225mm. This is an ideal-cell numerical bound, not actual mesh/near-wall/pressure acceptance. A separate4mm-target refinement trial reaches2271248cells but still fails28genuine wall concavities, independently localized with positive fan volumes and16.75–35.23%convex-hull excess. It is not adopted or layered. Original source and passing coarse mesh are preserved.

A source-region follow-up restores nine actual Gmsh wall entities from the existing pinned source mesh. Every25778wall triangle binds uniquely to an original entity; all29019vertex records and58034ordered oriented triangle records remain byte-identical, and the five source port regions are unchanged. The same fine density/quality criteria with geometricTestOnly false and multiRegionFeatureSnap true actually execute. Native meshing finishes but full checkMesh still fails:84concave cells versus28in the single-wall fine case. Source relabeling is verified; its proposed mesh repair is rejected. The passing coarse feature mesh is preserved and no pressure/layer/CAD run follows this failure. [Executed source-region comparison](../evidence/plenum-source-wall-regions.json).

## Separate physical-time k-epsilon startup

A new bounded 20-step transient case reuses the preserved native-quality-passed 142480-cell source-feature mesh. It is a separate standard k-epsilon wall-function scenario; previous failed steady SST, low-Re yPlus and zero-layer results are unchanged. The official [DOE 2013 report](https://www1.eere.energy.gov/buildings/publications/pdfs/building_america/fluid_dynamics_flexduct.pdf) by Beach, Prahl and Lange motivates investigation of oscillatory plenum flow and documents a standard k-epsilon approach, with limited qualitative validation. It does not validate this geometry or numerical configuration.

Pinned OpenFOAM12 runs incompressibleFluid/PIMPLE with physical deltaT0.00025s, Euler/upwind startup schemes and endTime0.005s in28.547s. All20native time labels match exactly. Saved U/p/k/epsilon/nut each contain142480finite cell values and turbulence quantities are nonnegative. Native integrated five-port fluxes match prescribed flows to1.35e-15relative; net outward volume flow is7.49e-16m3/s. Mesh and all six primary field hashes remain unchanged through native postprocessing. Maximum reported Courant is0.570661. Startup yPlus is17.172..347.114, average44.404; no wall-treatment acceptance follows.

Physical duration covers only0.020513of the estimated0.243753s residence time. No stationary pressure statistics, mesh/time-step independence, roughness calibration, developed inlet, test-station or physical-design acceptance is claimed. This is optional agent research, not a new HVAC project submission prerequisite. Original source model, course report and CAD remain unchanged. The existing steady_deltaT_1 history adapter is not applied to physical-time observations. Course Plenum Numerical Study now contains20-row Transient Startup History.csv and a scoped check. See [receipt](../evidence/plenum-transient-startup.json).


### Same-time step sensitivity and potential initialization

The preserved cold-start case now has an executed 40-step comparison at half deltaT,
with the same physical end time 0.005 s. Fine-reference, unweighted cell/component
L2 changes are U 0.605%, kinematic p 1.756%, k 9.435%, epsilon 16.110% and nut
5.787%. These two early-time samples do not establish temporal independence or
convergence order. The native time-zero flux row is retained separately from the
40 advanced states. See [comparison receipt](../evidence/plenum-startup-time-step.json).

A separate copy now reuses native OpenFOAM12 potentialFoam, GPL-3.0-or-later,
to initialize U and phi. The first all-fixed-flux attempt fails adjustPhi on
roundoff against the zero internal-flux normalization; its log remains private.
The executed alternative uses an auxiliary pPotential outlet reference only for
initialization, then retains the original transient p and all flow-rate boundaries.
No potential pressure is written or adopted. The actual source mesh is unchanged.
The initialized five-port flux maximum relative difference is 1.72e-10. A subsequent
20-step transient exits zero; all five final volume fields have 142480 finite cell
values and nonnegative turbulence fields. Native histories retain 21 samples,
including the initialized time zero. Maximum Courant is 0.603. See
[initialized startup receipt](../evidence/plenum-initialized-startup.json).

This establishes an executable nonzero initialization path, not an improved
pressure prediction. The 0.005 s duration remains about 2.05% of one reference
residence time. Stationary statistics, temporal/mesh sensitivity, inlet profile,
roughness and near-wall physical applicability remain open. No coursework drawing,
load, ADPI conclusion, pressure ledger or fan duty changes.


### One-reference-residence continuation

The same initialized state now continues from 0.005 to 0.25 s in 980 native steps,
exit zero (1166.9 s wall time). All 981 physical-time samples, including restart,
are preserved; five flux histories match prescribed flows to 3.38e-15 relative.
Five final volume fields have 142480 finite cell values, with nonnegative turbulence
fields. Source and calculated meshes retain identical hashes. Independent saved
p/U/phi reconstruction agrees with all five native flux-weighted total-pressure
observers at the final time (maximum absolute difference 6.22e-15 Pa).

The final 0.20-0.25 s means are approximately 7.510, 7.533, 3.643 and 4.205 Pa.
Changes from 0.15-0.20 s are approximately 0.125%, 0.127%, 2.115% and 1.880%,
respectively. These are transient diagnostics, not accepted fitting losses.
The total duration is only 1.026 reference residence times; stationary statistics,
mesh/time independence, inlet profile, roughness and wall treatment remain open.
Maximum Courant is 0.453. No source geometry, coursework report, pressure ledger,
ADPI result or fan duty changes. See [executed receipt](../evidence/plenum-residence-evolution.json).


### Outlet boundary diagnosis and retained-core computational extension

Actual saved0.25s port-face/owner-cell reconstruction finds normal-velocity CV
0.416/0.417/0.330/0.326. Four adjacent internal cell layers have reverse normal
velocity over4.635/4.635/1.592/1.273% of port area. Foundation12's prescribed
flowRateOutletVelocity clamps extrapolated reverse velocity; zero reverse flux at
the imposed boundary is therefore not independent evidence of no recirculation.
This motivates boundary-domain sensitivity before another unchanged extension in time.

An isolated native extrudeMesh mesh-mode trial now appends25uniform layers over
0.25m to each of four computational outlets:142480 ->190880cells. This length is
an explicit numerical parameter, not an installed duct dimension. All151473original
points,436228original faces, owner cells and original internal neighbours are
independently preserved exactly. Each original484face outlet becomes an internal
faceZone with retained coordinates/orientation for original-station comparisons.
Native full geometry/topology check passes Mesh OK; a subsequent native read with
the four faceZones also passes. No criteria are relaxed. The extended mesh has
not yet executed a pressure solver or established domain independence. The existing
course design and pressure ledger are unchanged. See [receipt](../evidence/plenum-outlet-extension.json).


### Executed paired outlet-boundary comparison

Native mapFields mapNearest in a separate nonconsistent-domain copy preserves
all five142480original cell fields exactly; new extension cells retain explicit
initial seeds. The faceZone header is corrected to faceZoneList in the mapped
copy. Direct volume-Pt averaging on internal faces is rejected by native
surfaceFieldValue. A preserved failed startup is followed by executed native
surfaceInterpolate(Pt)->Ptf and flux-weighted faceZone averages; no copied engine.

Both paired continuations now reach0.50s with exit zero (baseline1318.3s,
extended1693.6s). Complete native histories match1000/980additional steps and
1001/981samples including each restart. Five imposed flux histories, four extended
internal flux histories, both final fields and source preservation checks pass.
Saved final native field reconstructions match all original-station pressure
observers and extended internal flux sums. The shared physical-time adapter
executes the predeclared0.45-0.50s comparison and0.40-0.45s drift diagnostic.

Original-station means change from7.513/7.537/3.834/4.382Pa to
6.061/6.072/3.732/4.270Pa after outlet extension: approximately
-19.33/-19.44/-2.65/-2.54percent. This is observed domain sensitivity, not an
experimental error estimate or accepted component pressure. Small within-run
late-window drift does not erase cross-domain differences. Wall/inlet, mesh/time
and longer-domain validation remain open. Neither case fills a project pressure
gap. No new CFD jobs are launched from this result; coursework ADPI basis remains
the user-selected acceptance priority. See [paired receipt](../evidence/plenum-boundary-comparison.json).

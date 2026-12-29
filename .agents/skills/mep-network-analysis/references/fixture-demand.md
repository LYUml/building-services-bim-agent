# Cold water, fixture demand and stack discharge

## Size from a reviewed Revit Hydro inventory

For residential cold-water sizing from a reviewed Revit Hydro fixture inventory, run the
installed BSA Python with
`-m bsa.cli hydro-cold-water INVENTORY CONFIG --catalogue CATALOGUE --basis PROJECT_REFERENCE`
for fixture-weight flow, room branches, storage and meter selection. See
`docs/water/HYDRO_COLD_WATER.md` for the input fields and static-head limitation.

## Distinguish supply demand from discharge

For fixture demand read `docs/water/PLUMBING_DEMAND.md` before choosing a method.
Workflow `plumbing_demand` supports only explicit independent identical-appliance
binomial inputs through pinned SciPy. `discharge_demand` computes supplied
`K*sqrt(sum DU)`. Keep supply loading units, discharge units and thermal/volumetric
quantities distinct. No automatic mixed-fixture table selection or assumed use
probability is implemented. Source-bound scope facts can be true/false/unknown. Unknown
facts prevent calculation and rejected applicability blocks downstream tasks.

## Check a Hong Kong stack against its inventory

For a Hong Kong stack, read `docs/water/HK_DRAINAGE.md` and use `drainage_connections`
followed by `drainage_stack_demand` with `depends_on` referencing that producer and a
pinned basis. Individual IDs/counts come from the original connection inventory. DU
rates and K come from the basis. Do not supply a replacement project or hand-copied
aggregate floor multiplier. Require explicit full-stack inventory confirmation
separately from the restricted-floor survey. Direct-manhole fixtures are excluded only
from this stack total, not from building demand. Unknown/contradictory upper routes
remain pending. For applicability and official-source scope use
[mep-regulations](../../mep-regulations/SKILL.md). Capacity/venting, other inflows, real
fixture tables and saved-model correspondence still need separate
implementation/evidence.

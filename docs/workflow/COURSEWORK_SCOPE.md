# Reviewing preliminary load and airflow calculations

For a brief that explicitly requests rule-of-thumb cooling and total supply
airflow,review the given load area,the course allowance and approximate sensible
fraction. Distinguish adopted density/heat capacity and room/supply temperatures
from supplied or measured conditions. Independently check the thermal balance:

```
total cooling W = load area m2 * allowance W/m2
approximate sensible W = total cooling W * prescribed approximate sensible fraction
volume flow m3/s = approximate sensible W / (density kg/m3 * heat capacity J/(kg K) * temperature difference K)
```

Keep thermal cooling/sensible power distinct from electrical input or kVA.
Document the uncertainty introduced by approximate sensible fraction and the
selected temperature difference. An unverified detailed room sensible load does
not alone prevent the explicitly requested preliminary calculation. It remains
unverified for ADPI applicability or another method that needs it.

The same source passage can contain load,layout,product,throw and ADPI obligations.
Retain their separate requirement IDs and exact original source quotes. A scoped
load review cannot accept the other obligations merely because their quote is
identical. A single-line drawing request also retains its own actual geometry,
connection,length,scale and visual checks. Broader BIM,physical fittings,complete
network pressure,installation and jurisdiction capabilities stay in the agent's
development scope and must be verified before claiming them.

## Evidence-backed resolution with existing tools

1. Preserve the original plan,run and unresolved-input record.
2. Pin actual brief/reference bytes and rendered-page observations. Record why a
   missing item can be a declared assumption for this exact preliminary task,
   and which other tasks still need it as a verified fact.
3. Derive a new plan with unchanged requirement texts,IDs and deliverables. Store
   the resolution and original issue in a source-linked `planning_records` file.
   Remove only the specifically resolved blocker. Retain all unrelated gaps and
   declare the actual numerical producer as a `requires_pass` prerequisite.
4. Validate and execute the new plan into a new directory. Recompute the result
   independently and inspect source/classification/units. Do not edit old statuses.
5. Use the separate delivery template/audit in DELIVERY_REVIEW.md. Record only
   the examined subrequirements with source-bound artifact hashes and substantive
   observations. Preserve every other requirement as pending or failed according
   to its evidence.

This uses existing plan validation,input discovery,workflow execution and delivery
review. No new requirements parser or engineering solver is introduced. A written
resolution remains a reviewer assertion;neither `planning_records` nor hash
consistency independently proves its engineering interpretation.

For each terminal, multiply its maximum flow by its source-specified minimum fraction. Reconcile the maximum and minimum totals independently and record the units and terminal IDs.

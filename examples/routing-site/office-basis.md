# Three-office distribution study

This synthetic case starts from the three saved [thermal rooms](../../docs/evidence/thermal-binding/model.ifc).
The [space binding](../thermal-ifc/binding.json) identifies Office, East and Annex.
The rooms share open boundaries at X = 8 m and X = 13 m. No walls, beams or
hidden services are inferred from the thermal surfaces. Use the following
additional coordination reservations to exercise a constrained layout.
All coordinates are project metres. They are study inputs.

| Reservation | Lower corner X, Y, Z | Size X, Y, Z | Purpose |
| --- | --- | --- | --- |
| west-bank | 5.50, 1.25, 2.35 | 0.70, 3.50, 0.50 | Interrupt the central path and leave a choice of sides |
| east-bank | 11.25, 2.50, 2.30 | 0.70, 3.50, 0.55 | Leave a southern passage |
| low-counter | 14.25, 1.50, 0.00 | 1.00, 2.50, 1.10 | Occupy floor area below the route |

Compare supply at the design intensity of 0.5 L/s per m² used in the
[annual scenario](../optimization/annual-config.json). Allow feeds within
the first office. Study 0.20 m maximum outside diameter at 2.65 m elevation
with a 0.025 m clear margin in a single horizontal plane. Treat the 0.30 by
0.30 by 0.24 m vertical connection boxes as coordination allowances. Fan
selection, fire compartments, partitions, air distribution, support,
plant access and installation require separate engineering decisions.

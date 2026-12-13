# Residential HVAC paired field study

The [frozen protocol](https://github.com/LYUml/building-services-bim-agent/tree/26da0ac9b44ea316314b45addaeaac7a634d3db9/benchmarks/field)
and [machine-readable record](../../docs/evidence/dwelling-field.json) cover three independent
residential sites, eight storeys and fourteen apartments. No statutory compliance, site
approval or whole-plant design is established by these scores.

## Results at the design handoff

| Building | Apartments | Stock Codex | Codex with BSA | Stock seconds | With BSA seconds | Stock m | With BSA m |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 963 | 3 | 130/130 | 130/130 | 956.89 | 704.56 | 172.46 | 198.25 |
| 17042 | 4 | 153/162 | 162/162 | 978.98 | 408.02 | 79.48 | 85.31 |
| 2085 | 7 | 210/211 | 211/211 | 769.94 | 625.56 | 114.25 | 124.81 |
| Total | 14 | 493/503 | 503/503 | 2705.81 | 1738.14 | 366.19 | 408.37 |

BSA-assisted runs used 35.8% less cumulative design time and 30.6% fewer output
tokens. They used 42.18 m more route length and 16 turns compared with 26.
Length sums every radial air run and both water legs. Count the additional 11.5%
of length when weighing the result. Neither material cost nor whole-life energy
was measured. In 17042 the stock submission missed four room peaks, four water
duties and the building profile. In 2085 it missed one room peak. Both groups
passed room air duties. The near agreement of total flows alone hides these differences.

| Runtime counters | Stock Codex | Codex with BSA |
| --- | ---: | ---: |
| Input including cache | 6,664,053 | 5,665,552 |
| Cached input | 6,456,576 | 5,438,336 |
| Output | 102,863 | 71,343 |
| Tool calls | 68 | 72 |
| Operator feedback or manual plan edits | 0 | 0 |

All six ephemeral Codex sessions completed with exit code zero. All had identical
prompt bytes, identical paired inputs, the same model and reasoning effort, and
identical base Python and numeric libraries. Only the BSA group could invoke the
installed command. Its sessions invoked the command and continued working on the
proposals. The anonymous reviewer ran before unmasking. Randomization happened
to put stock first for all three pairs. Three concurrently running pairs on one PC,
order effects, model variability and correlated room checks limit generalization.

### What the installed command did on its own

A separate untimed replay of the frozen command scored **495/503**. It scored
125/130, 162/162 and 208/211 respectively. In apartment 60678 it reported a
missing flow path for room 4125-561221. Geometric containment and clearance also
need work. The command reused 39 screened seeds and 20 architectural seeds, with
four fresh placements. The final Codex submissions did not retain those reference
IDs. The trial cannot attribute the assistance effect to retrieval alone.

## Drawing and model evidence

A SHA-256 checked source ZIP from the freeze ran one default Setup.cmd under
empty Windows dependency profiles. No prior Python, py, Git, pip, Node or bsa was on
PATH. The installed Autodesk hosts were reused. The MCP catalogue check covered
104 tools. The separate Golden Nugget installation example saved and reopened
an RVT, 47 schedule members, eight rooms and two DWGs. Dedicated Revit exited
with code zero. The two plots were reviewed. The new buildings use real
[Swiss Dwellings v3](https://zenodo.org/records/7788422) architectural geometry
and heights, including defaults, converted to metric polygons. No native RVT
was issued for these three buildings.

The common issuer initially completed two buildings in each arm. It rejected the
BSA-assisted 963 input digest dictionary despite correct values. It stopped on a
missing optional residual transfer quantity in stock 2085. Keep those initial
failures in the denominator. An [issuer-only repair](https://github.com/LYUml/building-services-bim-agent/commit/3b86ce3bd08d6cc9bbdbecb68a8a29afd195c4fa)
checked filenames and hashes and retained missing evidence as pending.
A separate replay used all six original plan hashes with no design or score changes.

* Six IFC4 models reopened with 294 runs, 588 reciprocal port connections and no
  reported schema errors. An independent MCP port inventory checked 1,176 ports
  and found no separated pair at 0.1 mm tolerance.
* AutoCAD reopened 28 DWGs. Readback matched 7,268 editable entities including 112
  dimensions. All plots passed reference scale checks. Printed tag, room, diameter
  and duty token counts matched 1,050 expected entries. This is a text multiset
  check and cannot establish correct label association alone. A visual review checked
  the sheet layouts and schedules. All 18 first-pass plots had identical re-rendered
  pixels in replay. Review the denser leader groups at the narrow service points.
* The [report presentation revision](https://github.com/LYUml/building-services-bim-agent/commit/86ee547a0a4cc5703a1a914e7a2bce6401ddf447)
  presented optional pressure and comparison data, wrapped long notes and exposed
  unconfirmed transfer assumptions. Six refreshed PDFs reopened with 40 pages.
  The record keeps both the replay PDF hash and the final reading copy hash.
* The independent numerical checks did not include actual installation permissions.
  The supplementary wall register found 153 run/wall contacts for BSA and 162 for
  stock. A contact needs review and does not constitute an approved opening.

**Engineering disposition remains open.** In 2085, even crediting the proposed open
passages, the BSA-assisted designs for apartments 28720 and 159432 have outstanding
transfer capacity of 7.14 and 39.69 m³/h respectively. Apartment door conditions in
963 need survey. Proposed extra openings in 17042 require approval. Confirm fire and
acoustic boundaries, ceiling space, simultaneous load control, product curves,
turndown and service access. Common risers, plant, facade intake and discharge,
annual energy and procurement are outside this test.

## Evidence handling

Reproduce the design and anonymous scores with the frozen [instructions](README.md).
The separately versioned [operator](operator_issue.py) takes a clean installation
directory and the sealed study folder. It invokes the same issuer for A and B,
checks the submitted plan hash and runs an additional port inspection. A replay
uses a fresh directory containing only frozen.json and each case's inputs, two
sealed plan files and submission receipts. Select the separately tested issuer
with `--local`. The [wall register](contacts.py) works from saved IFC axes and
source wall polygons. It does not edit the model. The original text traces and
host paths stay private. The results are summarized by file digest and check type.

Credit Matthias Standfest et al., Archilyse AG, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Thermal implementation credit goes to the Department of Architecture and Building
Systems, ETH Zürich and the PsychroLib contributors. See the
[reuse record](../../docs/REUSE_SURVEY.md) for licenses and source hashes.

# Provenance: `prism_salinas_2019_2020.csv`

**Kind:** input data. It holds no expected values. Its purpose is to let one published DDRP number
— 823 Celsius degree days at Salinas, California — be checked against this library's arithmetic on
the weather DDRP itself uses.

**This is the fixture that closes the gap `ddrp_lbam_2026.md` records as open.** That note says no
DDRP phenology could be checked, because reproducing a published DDRP prediction needs the PRISM
grid cell it ran on. This is that grid cell.

## What the file holds

150 days of daily minimum and maximum temperature in °C, for **nine PRISM cells** — the cell
containing Salinas and its eight neighbours — from **18 October 2019 to 15 March 2020** inclusive.
One row per cell per day, 1,350 rows.

| column | meaning |
| --- | --- |
| `date` | the PRISM data date |
| `lat`, `lon` | the cell centre, EPSG:4326 |
| `offset_y`, `offset_x` | position relative to the Salinas cell, so `0,0` is it |
| `tmin`, `tmax` | °C, to three decimals, as PRISM serves them |

The centre cell is **36.666667 N, −121.666667 W**. Neither value is missing anywhere in the file.

## Source, and the terms that allow it to be here

PRISM Group, Oregon State University, `https://prism.oregonstate.edu`, **accessed 7 September
2026** — which is the citation their terms of use ask for, verbatim in the form they give.

Fetched with the sibling package `prism-climate` at commit `9d562e7`
(version string `0.0.1.dev54+unknown.g9d562e75e`), from the daily `an` dataset at **4 km**
resolution, region `us`, elements `tmin` and `tmax`. Every grid in the window carries
`prism_release_date` **2024-12-17**, `prism_grid_count` **8** and `provisional` **False** — so all
150 days are final rather than provisional, which is what makes the window worth using.

**The terms of use permit this**, read from `https://prism.oregonstate.edu/terms/` on the same day.
The relevant sentences, quoted rather than paraphrased:

> **Data.** All data (gridded, polygon, tabular, graphical) retrieved from this website or
> otherwise provided on the website may be freely reproduced and distributed.

> **References to the Data.** When the data are used, any description should clearly and
> prominently state, at a minimum, our name, URL, and the date of data access.

So redistribution is allowed outright and the only obligation is the citation above, which is why
the extract is checked in rather than fetched at test time. The terms also carry a disclaimer worth
knowing: *"It is not recommended that PRISM data be used to calculate very long-term trends."*
Nothing here does.

**Nine cells and 150 days is the smallest extract that makes the point.** One cell would be
smaller, and it would leave the dominant uncertainty — which cell DDRP used — invisible in the
repository. The eight neighbours are what let a reader see that the cell choice moves the answer by
far more than the disagreement does.

## The published number this checks

Barker, Coop, Wepprich, Grevstad & Cook. 2020. *DDRP: real-time phenology and climatic suitability
modeling of invasive insects.* **PLoS ONE** 15(12): e0244005. **S3 Table**, read 7 September 2026.

The table is headed *"DDRP predictions of the number of degree-days Celsius (DDC) that accumulated
between peaks in last fall flight and first spring flight of Epiphyas postvittana in California."*
Its last row:

| Years | Data set | Region | Fall peak | Spring peak | DDC |
| --- | --- | --- | --- | --- | --- |
| 2019–2020 | 3 | Salinas | 10/18 | 3/15 | **823** |

The parameters are the light brown apple moth ones recorded in `ddrp_lbam_params.csv`: base
**7.2 °C**, cap **31.1 °C**, **single triangle** with a **horizontal** cutoff. The paper states the
method in words — *"The single triangle method was used to calculate degree-days"* — and states the
weather: *"daily Tmin and Tmax data at a 4 km spatial resolution from the PRISM database"*.

**The cell is identified only by a map.** S2 Appendix says *"We extracted DDRP model predictions
for a single grid cell that overlapped with the location of the study (Fig. 1)"*, and Fig. 1 marks
it as a blue triangle. So the exact cell cannot be read off the paper, and the centre cell here is
the one containing Salinas's town centre. That is the largest source of doubt in the comparison and
the reason the neighbours are in the file.

## The result

Accumulating the centre cell over the stated window, at the stated thresholds, with the stated
method and cutoff:

| | degree days | against the published 823 |
| --- | --- | --- |
| **Salinas cell, 18 Oct – 15 Mar inclusive** | **819.0** | **−4.0, or −0.48%** |

Across the nine cells the same calculation gives 784.9 to 844.6, and the published 823 sits inside
that range. **So the disagreement is 4 degree days against a cell-choice uncertainty of 60.**

Three further comparisons, each of which discriminates a choice rather than measuring an error:

| what varies | degree days | against 823 |
| --- | --- | --- |
| base **7.2 °C**, from the parameter file | 819.0 | −4.0 |
| base **7.1 °C**, as the paper's text prints it | 832.3 | +9.3 |
| method **single triangle**, as both the file and the paper say | 819.0 | −4.0 |
| method **average**, DDRP's only other option | 791.7 | −31.3 |
| window **18 Oct – 15 Mar** inclusive, 150 days | 819.0 | −4.0 |
| window **19 Oct – 15 Mar**, 149 days | 812.0 | −11.0 |
| window **18 Oct – 14 Mar**, 149 days | 813.0 | −10.0 |
| window **19 Oct – 14 Mar**, 148 days | 806.0 | −17.0 |

**Each row is the parameter DDRP's own files name, winning.** The parameter file's 7.2 beats the
paper's 7.1; the triangle beats the average; counting both endpoints beats the three alternatives.
None of those was chosen to make a number fit — each was fixed by reading DDRP before the
comparison was run, and the alternatives are shown to make that checkable.

**The 7.1 row settles a contradiction between two DDRP sources.** `LBAM.params` says 7.2 and the
paper's text says 7.1, and 45 °F is 7.222 °C — so 7.1 looked like a rounding of the Fahrenheit
value. The accumulation confirms it: the parameter file's number is the one that reproduces the
published total, and the paper's is 13 degree days worse.

## What the residual four degree days could be, and what it is not

**It is not the method**, the base, the cap or the window, all of which are settled above and each
of which would cost ten to thirty.

Three candidates remain, and none of them can be closed from here:

- **The cell.** The neighbours span 60 degree days, so any of them being the study's cell would
  explain a four-day gap several times over.
- **The PRISM release.** These grids were released **2024-12-17**; DDRP produced the published
  figure around 2020, from whatever release was current then. PRISM revises its record, and a
  four-year-old run is not reading the same numbers.
- **Rounding.** 823 is printed as a whole degree day.

**No attempt was made to close it**, and that is deliberate. Choosing the neighbour that matches
best, or the release that matches best, would turn a validation into a curve fit — and there are
nine cells to choose from, which is more than enough freedom to hit any target within the spread.

## What this establishes, and what it does not

**Establishes:** this library's `daily_gdd` and `accumulate`, at one published parameter set, over
150 days of the real gridded weather DDRP runs on, reproduce a published DDRP total to within half
a per cent. That is the first end-to-end check here against anything but a calculator, and it
exercises the whole path a real caller takes — fetch, `daily_gdd`, `accumulate` — rather than the
kernel alone.

**Does not establish anything about the ladder, the cohorts or the events.** The 823 is a plain
accumulation between two dates. It involves no life stage, no cohort and no event threshold, which
is exactly why it is the cleanest target in the paper and also why it leaves the rest untouched.

**Does not establish that our cell is their cell.** It cannot be, from a figure.

**What would strengthen it.** The paper's S2 Table gives DDRP's predicted date of first spring egg
laying at the same Salinas cell — 3/23 in 2019 and 3/15 in 2020 — and reproducing one of those
would exercise the cohorts and the ladder as well as the accumulation. It needs two more things
this fixture does not have: the weather back to 1 January of each year, and a decision about which
of DDRP's two across-cohort outputs — the average date or the earliest — the authors extracted. The
second is a question for the authors rather than a reading.

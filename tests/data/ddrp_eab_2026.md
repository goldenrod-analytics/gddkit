# Provenance: `ddrp_eab_params.csv` and `ddrp_eab_validation.csv`

**Kind:** cited external reference values, from the authors of the model being compared against.

These two files prepare a comparison that `ddrp_lbam_2026.md` records as impossible for light brown
apple moth: reproducing a **predicted date** rather than an accumulated total. Nothing here is
compared yet. This note is the translation and the reading, written before any test, so that the
judgement calls are on the record rather than embedded in code.

## Sources

| what | where |
| --- | --- |
| the species parameter file | `github.com/bbarker505/ddrp_v3`, `spp_params/EAB.params`, read 7 September 2026 |
| the validation table | Barker, Coop, Duan & Petrice (2023), *Frontiers in Insect Science* 3: 1239173, Supplementary Table S4 |
| the reduction convention | the same paper, Methods |

The supplementary table came through Europe PMC (`PMC10926479`, `DataSheet_1.docx`) rather than the
publisher's site, whose file API returns nothing for this article. It is the fourth table in that
document.

## Why this species is the better target

Three things are true here that were not true at Salinas.

**The cell is pinned.** Every row carries latitude and longitude to three decimal places. The
Salinas comparison could not say which of nine candidate 4 km cells the authors used, and those
nine spanned 59.7 degree days — an ambiguity fifteen times larger than the disagreement being
measured. Here there is no such term.

**The reduction is stated.** The 2020 paper produces both an earliest and a weighted-average
across-cohort output and never says which its table reports. This paper says, in Methods: "DOYs for
first pupation, first adult emergence, and first egg hatch were calculated as the earliest DOY for
pupal development, adult emergence, and egg hatch across cohorts, respectively. DOYs for peak adult
activity were calculated as the weighted average of DOYs for oviposition across cohorts."

**The ladder genuinely does not cycle.** `obligate_diapause <- 1` — one generation a year. The
light brown apple moth translation had to note that DDRP cycles its ladder and this library does
not, so every prediction past the first larval stage was outside what could be checked. That
limitation does not exist for this species: one generation is the whole model.

## The trap in the table, and it is the first thing to notice

**Twenty-eight of the eighty-eight rows are calibration, not validation.** The `Set` column says
`cal` or `val`, and the paper's own text describes "60 observations" — the `val` count.

**A calibration row cannot validate anything.** The model's parameters were fitted to those
observations, so reproducing them tests the fit rather than the model. The `Set` column is
preserved in the fixture for exactly this reason, and any test must filter on it.

This matters more than it sounds, because the calibration rows are not spread evenly:

| year | validation rows |
| --- | --- |
| 2011 | **0** — all ten rows are calibration |
| 2012 | **0** — all twelve rows are calibration |
| 2016 | 12 |
| 2017 | 11 |
| 2018 | 6 |
| 2019 | 7 |
| 2020 | 4 |
| 2021 | 4 |

The two richest years in the table are entirely calibration. A plan that picked years by row count
without reading the `Set` column would have spent an hour fetching weather for twenty-two rows that
prove nothing.

## The parameter translation

`stgorder <- c("OL","P","A","E","L")` — overwintering larvae, pupa, adult, egg, larva — with
requirements 135, 145, 172 and 700 after the overwintering stage. Thresholds are 12.2 °C and
36 °C for every stage, and `calctype <- "triangle"`, which is this library's `single_triangle` with
a horizontal cutoff (established in `ddrp_lbam_2026.md`, and the same function to 7e-15).

**The overwintering requirement is per cohort, and this library will not mutate a requirement.**
Identical to the light brown apple moth case and resolved the same way: `OWlarvaeDD <- 100` is
marked in the file as used "only if ncohort = 1", and with cohorts DDRP replaces it with each
cohort's own value. Here a canonical requirement of 350 (`xdist2`, the distribution's upper bound)
is used and each cohort banks the difference. Exact, and it changes no prediction, because the
offset and the boundary move together.

**Four of the five events sit exactly on stage boundaries.** `eggEventDD` equals `eggDD`,
`larvaeEventDD` equals `larvaeDD`, `pupaeEventDD` equals `pupDD`, and `OWEventP` is 1.0 — the end of
the overwintering stage. This library refuses an event that lands on its stage's boundary, and the
refusal is right: `crossings` already reports that day. So four of these come from `crossings` and
only `adultEventDD <- 72` — egg laying, 72 degree days into the adult stage — is a genuine interior
event for `event_crossings`.

**What each published event needs, for a cohort whose overwintering requirement is `m`:**

| paper's event | PEM | degree days | comes from |
| --- | --- | --- | --- |
| first pupation | `l0` | `m` | `crossings`, boundary 1 |
| first / peak adult emergence | `p0` | `m + 135` | `crossings`, boundary 2 |
| peak adult activity (egg laying) | `a0` | `m + 207` | `event_crossings` |
| first egg hatch | `e1` | `m + 452` | `crossings`, boundary 4 |
| first J-larval development | `l1` | `m + 1152` | `crossings`, boundary 5 |

**The cohorts are already checked.** `EAB.params` gives a lognormal distribution with mean 200,
variance 15000 and bounds 60 to 350 — exactly the `EAB2` rows in `ddrp_cohort_tables.csv`, whose
seven emergence times and population shares this repository already reproduces against DDRP's
published table. So cohort construction for this species needs no new work; only the advancement
through the ladder is untested.

## What the authors state, and what they do not

The `reduction_stated_by_authors` column records the Methods sentence quoted above, per event:

| event | rows (validation) | reduction |
| --- | --- | --- |
| first adult emerg. | 30 | earliest |
| peak adult activity | 16 | weighted average |
| first pupation | 3 | earliest |
| first egg hatch | 3 | earliest |
| **peak adult emerg.** | **8** | **not stated** |

Fifty-two of the sixty validation rows have a stated reduction. The eight "peak adult emergence"
rows do not: the sentence covers *first* adult emergence and *peak adult activity*, and says
nothing about a peak of emergence. **Those eight should be excluded rather than guessed at**, and
the column exists so a test can do that by reading the fixture rather than by hard-coding a list.

## What is actually usable: forty-seven rows, not eighty-eight

Two more filters emerged from writing the tests rather than from reading the table, which is the
argument for writing them first.

**Two validation rows are outside PRISM's reach.** The set includes one location in European Russia
— Moscow, observed in 2013 and 2014. PRISM covers the United States and stops at the border, so
those two cannot be reproduced from weather this repository can obtain. Not a disagreement: an
absence of grid. Worth stating explicitly because "Moscow" also names a town in Idaho, and the
`Country` column, the Moscow Oblast state code and a **positive** longitude of 37.167 all say which
one this is.

**Eight rows carry no coordinates at all** — every one a Michigan site from 2003 or 2004. That
removes precisely the advantage this species was chosen for. A row without a coordinate inherits
the same cell ambiguity as the Salinas comparison, where nine candidate cells spanned fifteen times
the disagreement being measured, so such a row cannot carry a conclusion about whether the cell
explains a difference.

The filters compose:

| | rows |
| --- | --- |
| published | 88 |
| less calibration, which the model was fitted to | −28 → 60 |
| less beyond PRISM's coverage | −2 → 58 |
| less no stated across-cohort reduction | −8 → 50 |
| less no coordinate | −3 → **47** |

The last row removes three rather than eight because five of the coordinate-less rows are already
gone as "peak adult emergence", which is the event whose reduction the authors never state.

**Ten of the forty-seven fall in 2019 and 2020**, which is what the weather currently being fetched
covers. Small, and deliberately so: enough to find a gross error in the ladder or the events without
four hours of downloading, and every one pinned to a real cell so a disagreement cannot be waved
away as cell choice.

## What is not established here

- **No comparison has been run.** These are inputs and a reading.
- **The weather is not fetched for most years.** At the time of writing, 2019 and 2020 are being
  fetched at CONUS extent, which covers eleven validation rows across four states. The rest is
  costed but not downloaded.
- **The 2023 paper's convention is not DDRP's default.** It is what these authors did for this
  paper. The light brown apple moth comparison must not borrow it.
- **The daily method is shared with the light brown apple moth work** and was validated there, so a
  disagreement here would point at the ladder, the events, the cohorts or the cell — which is the
  whole reason this is worth doing.

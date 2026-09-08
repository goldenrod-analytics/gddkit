# Provenance: `prism_salinas_spring_2019_2020.csv`

**Kind:** input data. It holds no expected values. It exists so that two **predicted dates** DDRP
published can be checked — the first thing in this directory to test cohort advancement rather than
accumulation.

## What the file holds

241 days of daily minimum and maximum temperature in °C, for **nine PRISM cells** — the cell
containing Salinas, California and its eight neighbours — over two windows:

- 1 January to 30 April **2019**
- 1 January to 30 April **2020**

One row per cell per day, 2,169 rows. The centre cell is **36.666667 N, −121.666667 W**, the same
cell as `prism_salinas_2019_2020.csv`. Nothing is missing.

**`offset_y` counts southward**, as a raster's rows do: `offset_y = -1` is the cell to the north.
This matches the winter fixture beside it, and it is written down because it was wrong first. The
two files initially disagreed by up to 2.277 °C on their overlapping days, entirely because this one
was written counting northward. The centre cell and every `offset_x` agreed, so only a comparison
across the two files revealed it — which is now a test.

## Source, and the terms that allow it to be here

PRISM Group, Oregon State University, `https://prism.oregonstate.edu`, **accessed 7 September
2026**. The AN81d daily dataset at 4 km, which is the product DDRP runs on. The citation PRISM's
terms ask for, and the reasoning about redistribution, are recorded in full in
`prism_salinas_2019_2020.md`; the same terms cover this extract.

Fetched once with the sibling package `prism-climate`, at **continental extent** rather than cropped
to Salinas, and the nine cells extracted afterwards. Fetching the whole grid costs the same download
as fetching one cell — each request pulls a national grid and crops it on landing — so the archive
that produced this file can also serve other locations without downloading anything again. The
archive itself is not in this repository: it is about a gigabyte, it is an input rather than a
result, and this library must never fetch.

## What it is for

DDRP's 2020 paper, S2 Table, publishes predicted dates of **first spring egg laying** at this cell:
23 March 2019 and 15 March 2020. Those are model output, not observations — the observed column
beside them holds peak adult flight, which is a different event compared as a proxy.

Reproducing them needs 1 January onward, because DDRP starts on day of year 1, and needs the season
to run far enough for every cohort to lay. Both windows do.

## What was found

The seven published cohorts lay across four to five weeks, and DDRP saves two ways of reducing that
spread to one date — a mean weighted by population share, and a minimum. The 2020 paper never says
which its table reports.

| year | published | weighted mean | earliest cohort |
| --- | --- | --- | --- |
| 2019 | 23 March | 24 March (**+1**) | 7 March (−16) |
| 2020 | 15 March | 18 March (**+3**) | 1 March (−14) |

**Two years is what makes that readable.** One year would let either reduction be argued for, and
choosing the one that agreed would be fitting. Across two, the weighted mean lands within days twice
and the minimum is a fortnight early twice.

It also settles something that could have been got badly wrong: the 2023 emerald ash borer paper
states that its *first* events use the earliest cohort. This quantity is called "first spring egg
laying", and the data says the 2020 paper used the weighted mean for it. Conventions are per paper,
not per library.

## Why the answer is slightly late, as far as it can be told

The residual is small in heat and large only in days:

- 2019: +1 day is **4.2 degree days**, 1.2% of the 357 accumulated.
- 2020: +3 days is **7.7 degree days**, 2.1% of the 362 accumulated.

Early spring at Salinas accumulates 2.6 to 4.2 degree days a day, so a two per cent difference in
heat becomes three days on the calendar. Days are a very sensitive unit here.

**It is not the cell.** Across the nine, the median is +2 (2019) and +3 (2020), and only one cell in
each year reaches the published date. So a small systematic sits on top of the cell noise.

**The base temperature would account for most of it** — roughly a day per 0.1 °C:

| | base 7.2 | base 7.1 | base 7.0 |
| --- | --- | --- | --- |
| 2019 | +1 | 0 | −1 |
| 2020 | +3 | +2 | +1 |

**This is recorded, not acted on.** Switching to 7.1 because it fits these dates better would be the
circularity `ddrp_lbam_2026.md` already had to undo once. The evidence for 7.2 is independent: the
paper's own appendix says they rounded 44.6 °F to 45 °F and derived the stage durations at that
threshold, arriving at exactly the parameter file's values. And 7.2 fits the published *winter
accumulation* better — 819 against 823, where 7.1 gives 832. The accumulation favours one and the
dates favour the other, and that cannot be resolved from what is published.

A uniform +0.2 °C would also close it, which is the size of a PRISM revision. These grids were
re-released in December 2024, after the paper.

**For scale:** the disagreement with DDRP's model is 1 to 3 days. DDRP's own disagreement with
observation at this site is −5 and +2 days. The reimplementation is closer to the model than the
model is to nature, which is the right ordering.

## What this fixture cannot establish

- **Not the cell.** The paper marks its cell on a map, so nine remain candidates. The tests read the
  centre cell from this file and never choose among the nine by comparing answers.
- **Not the cohort weighting.** Light brown apple moth's distribution is near-symmetric, so the
  weighted and unweighted means fall within a day of each other and no comparison against a date
  printed to the day can separate them. A mutation replacing the published shares with equal weights
  survives, deliberately and on the record. The weights are established elsewhere, against DDRP's
  published population shares for five species.
- **Not anything past one generation.** The translated ladder describes one, and DDRP cycles.

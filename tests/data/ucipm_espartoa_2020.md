# Provenance: `espartoa_weather_2020.csv` and `ucipm_espartoa_2020_low50_high70.csv`

**Kind:** cited external reference values. **This is the strongest fixture here** and should be the
one a new method is checked against first.

## Source

The **Degree Day Validation Challenge**, UC ANR IGIS —
`github.com/UCANR-IGIS/degree-day-challenge`, read 4 September 2026. MIT licensed, so the two files
are vendored here with attribution rather than fetched at test time. The license requires its
notice to travel with copies; it is in `LICENSE-degree-day-challenge`, beside this file, copied
unchanged from the challenge's `LICENSE`.

Its purpose is exactly ours: *"Make sure your degree day formulas are working properly by taking
the degree day validation challenge."* Implementations submit their results and are checked against
UC IPM's. The project already lists a passing R submission (`degday`) and a Python one
(`HeatUnits`).

- `espartoa_weather_2020.csv` — 366 days of daily minimum and maximum temperature in °F from the
  Esparto-A CIMIS weather station, California, for 2020. Copied unchanged from the challenge's
  `data/espartoa-weather-2020.csv`.
- `ucipm_espartoa_2020_low50_high70.csv` — the degree days **UC IPM's own website returns** for that
  weather, which the challenge treats as the answers. Copied unchanged from
  `data/ucipm_results/ucipm_low50_high70_all.csv`.

## Parameters

Lower threshold **50 °F**, upper threshold **70 °F**, so the results are Fahrenheit degree days.

Twelve result columns: four methods (`sngsine`, `dblsine`, `sngtri`, `dbltri`) crossed with three
cutoffs (`horiz`, `vert`, `intrmd`). Values are printed to two decimal places, so the whole
allowance is 0.005 — see the note below on why the test adds an epsilon to that and why the
epsilon is not slack.

**The narrow window is the point.** Twenty degrees between the thresholds means the cap is engaged
on most warm days — the daily mean exceeds 70 °F through much of the year — so the cutoff logic is
exercised hard rather than incidentally. A wider window would leave most of it untested.

`tmin` and `tmax` are the day's own. The double methods take the **following** day's minimum, so
the last row has no double-method answer.

## What was checked against it, before anything was implemented

Every method-and-cutoff pair, over all 366 days:

| | horizontal | vertical | intermediate |
| --- | --- | --- | --- |
| single sine | agrees, one cell excepted | agrees | **disagrees** |
| double sine | agrees | agrees | **disagrees** |
| single triangle | agrees | agrees | agrees |
| double triangle | agrees | agrees | agrees |

"Agrees" means the largest difference over the year is the rounding half-width, so each of those is
a tie in the last printed place rather than a disagreement. That is 2,921 of 2,922 values
reproducing across the eight supported combinations; the one exception has its own section below.

**This closes the gap this directory previously recorded as unclosable.** The note here used to say
the vertical cutoff shipped with a definition from Baskerville and Emin and no published value
behind it. That is no longer true: there are now 366 vertical-cutoff values for each of four
methods, from UC IPM.

## One cell of the 2,922 disagrees beyond rounding

Single sine, horizontal cutoff, 24 February 2020, a day of 38 to 75 °F. This library gives
8.714977 and UC IPM prints 8.72 — which means UC IPM's own internal value was at least 8.715, since
8.714977 would print as 8.71. The two differ by at least 2.3 × 10⁻⁵.

Every other cell agrees, and the neighbouring days that land near a rounding boundary agree too:
8.695015 prints as 8.70 and 15.235018 prints as 15.24, both correctly. So this is not a systematic
difference in how the boundary is handled.

**Two programs implementing the same published formula differing in the fifth decimal is a
difference in constants or in intermediate rounding**, inside a calculator whose source nobody here
can read. It sits four orders of magnitude below the precision of the weather driving it. That
cell is excluded from the test by name, the way the bad cells in the other two fixtures are, rather
than by widening the tolerance for the whole year — which would have admitted an error a hundred
times larger everywhere else.

**The tolerance carries a small epsilon, and it is not slack.** The published values are rounded to
two decimals, so the whole allowance is 0.005 — and 0.005 is not representable in binary. A value
sitting exactly on it, 0.375 printed as 0.38, compares as 0.005000000000000004 and would fail an
exact bound. Three of the eight columns contain such a tie.

## The intermediate cutoff disagrees, and that is a finding rather than a defect

The two sine methods disagree with UC IPM's intermediate column on hot days — up to 0.61 for the
single sine and 1.11 for the double, the worst being 15 August 2020 at 68–107 °F. The two triangle
methods agree with it exactly.

The definition used here is the published one: the area above the upper threshold subtracted twice,
which is how UC IPM states it in prose and how Roltsch states it. **UC IPM's calculator applies that
to its triangle methods and something else to its sine methods.**

That is one more reason to leave this cutoff out. It has no primary publication, Roltsch says so
outright, its definition drives daily values negative, and the reference implementation does not
implement it consistently across its own methods. Chasing the discrepancy would mean reverse
engineering an unpublished method — work with no destination, since the requirements defer it.

**So a test over this fixture covers the horizontal and vertical columns and skips the intermediate
ones**, citing this section. The columns stay in the file: they are what the source published, and
if the cutoff is ever picked up this is where the work starts.

## What it cannot establish

Both sides are computer programs. This shows agreement with UC IPM's calculator, which is the
authority practitioners actually compare against — not agreement with an observed insect.

It also says nothing about the averaging method, which UC IPM's calculator does not offer here.

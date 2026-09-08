# Provenance: `ddrp_lbam_params.csv` and `ddrp_cohort_tables.csv`

**Kind:** cited external reference values, taken from the published parameters and the published
output of DDRP, the platform this library's cohort design was borrowed from.

**These two files cover the cohort machinery and the parameter translation.** No published number
in either is a predicted date or an accumulated total. One accumulated total *is* checked against
DDRP, on the real PRISM grid cell it was produced for, and it lives next door in
`prism_salinas_2019_2020.md` — separately, because its weather comes from a different source with
its own terms of use. The section "What is still unvalidated" says what the pair leaves open, and
it is the most important part of this note.

## Sources

DDRP is Degree-Day, establishment Risk and Phenological event mapping, from the Oregon IPM Center
at Oregon State. All four sources read **7 September 2026**.

| What | Where |
| --- | --- |
| the species parameter file | `github.com/bbarker505/ddrp_v3`, `spp_params/LBAM.params` |
| the daily methods, the cohort binning, the daily loop | same repository, `DDRP_v3_funcs.R` and `DDRP_v3.R` |
| the published run metadata, including the cohort table | `uspest.org/CAPS/<SPP>_cohorts/Logs_metadata/metadata.txt` |
| the platform paper | Barker, Coop, Wepprich, Grevstad & Cook. 2020. *PLoS ONE* 15(12): e0244005 |

**The metadata file is the find that made this fixture possible.** DDRP writes one per run,
recording the species parameters, the run options and — the part nothing else publishes — the
per-cohort table of stage durations and population weights. The live forecast runs at `uspest.org`
leave those files in a directory listing anyone can read, so the cohort table below is DDRP's own
output rather than anybody's reconstruction of it. The LBAM file read here was written by the run
of **04 September 2026 01:05** for **start year 2026**, CONUS, seven cohorts.

The pest is *Epiphyas postvittana*, light brown apple moth, DDRP's abbreviation `LBAM`.

## `ddrp_lbam_params.csv` — the parameter set

Every row is copied from `LBAM.params`, and every row that the run metadata also carries agrees
with it. Degree days are Celsius degree days throughout; DDRP's file says so in its own header
(`in Degs Celsius (C)`).

The five stage requirements are **per stage, not cumulative**. That is settled by the loop rather
than by the comments: `DDRP_v3_funcs.R:680` advances on `DDaccum >= ls_dd` where `ls_dd` is the
current stage's own number, and line 744 then does `DDaccum <- DDaccum - (progress * ls_dd)`. So
the accumulator is reduced by the stage that just finished and the remainder carries into the next
one — the same behaviour this library calls banked age being live state. The comment above line
744 says the cells are "reset to zero"; the code subtracts. **The subtraction is what runs.**

`cited_adult_flight_total` is not a field of the file. It is the number the file's own comment
derives the overwintering requirement from:

```r
  OWlarvaeDD  <- 147    # 275 (published estim. for adult flight) - 128pupae = 147 DD "post diapause"
```

That makes it a cumulative threshold from a published source, and 147 and 128 are what somebody
differenced out of it. Adding them back is the round trip this library's rule about storing
per-stage requirements asks for, and it is a check on the direction of the conversion rather than
on our arithmetic.

## `ddrp_cohort_tables.csv` — the cohort tables

Five species rather than one. LBAM is the pest this fixture is about; the other four are here
because each puts a different part of the discretisation under load, and they cost nothing.

| species | shape | what it exercises |
| --- | --- | --- |
| `LBAM` | normal | the case this note is about; bounds symmetric about the mean |
| `EAB2` | lognormal | the only shipped lognormal model, so the only external check on that branch |
| `SLF` | normal | bounds far off-centre, so the weights come out lopsided |
| `JPB` | normal | bounds well outside the 99% span, so the trimming does the cutting |
| `ALB` | normal | a 1220-wide evaluation range, so the density grid is coarse |

`ow_stage_dd` is the overwintering stage's requirement for that cohort, printed by DDRP to whole
degree days. `relpopsize` is that cohort's share of the population, printed to three decimals.

**The weights sum to about 0.99, not to 1.** DDRP trims the outer 1% of the density before binning
and never renormalises (`DDRP_v3.R:436-437`, `perc = .99`). The published sums are 0.990, 0.988,
0.989, 0.990 and 0.987. This library renormalises, because its weights are proportions of the
population being modelled and the trimmed tails are not being modelled — so a comparison has to
rescale by the published sum, and the test does.

## The parameter translation, and every judgement call in it

### Accumulation

`calctype <- "triangle"` selects `TriDD` (`DDRP_v3_funcs.R:1048`), which is the single triangle
method with an upper threshold and a **horizontal** cutoff. The cutoff is not a field in DDRP: it
is welded into the method name, and `TriDD` shows its hand in the branch for a day lying entirely
above the cap, which returns the full `UDT - LDT` rather than zero. So:

```python
AccumulationParams(
    base_temp=7.2,
    upper_temp=31.1,
    method="single_triangle",
    cutoff="horizontal",
    biofix=FixedDate(month=1, day=1),
)
```

**Nothing is inferred here.** The base and the cap are stated in the parameter file, the method is
stated, and the cutoff is read off the code rather than guessed.

**The biofix is a judgement call, and a small one.** DDRP has no biofix concept — the string does
not appear anywhere in either script or in any of the twenty parameter files. It starts on a
day of year given at the command line, defaulting to 1 (`DDRP_v3.R:137`), with every cell of the
grid holding a zero accumulator in stage one on that day (`DDRP_v3_funcs.R:238-242`). The live LBAM
run's metadata records `Start day-of-year: 1`. A fixed calendar date is the rule this library has
for that, so `FixedDate(month=1, day=1)` says what DDRP does. It adds a concept DDRP does not have;
it does not change a number.

### The ladder

`stgorder <- c("OL","P","A","E","L")` with requirements 147, 128, 71, 127, 408. Five requirements
need six names, and **the sixth goes at the end here**, which is the less common of the two cases:
DDRP starts every cell in the overwintering stage with nothing banked, so the span from the origin
to the first boundary *is* the overwintering stage and the first name is already spoken for. The
name at the end covers what happens after the first generation's larval stage.

That trailing stage absorbs. DDRP does not absorb — it increments a generation counter and cycles
the ladder (`DDRP_v3_funcs.R:686-693`). This library does not cycle, and a caller who wants a
second generation lists its stages again. **So a translated LBAM ladder describes one generation
and then stops**, and every prediction after the first larval stage is outside what the fixture
covers.

### The cohorts, and the one real conflict

DDRP spreads its population by **replacing the overwintering stage's requirement per cohort**
(`DDRP_v3.R:440-449`): column one of its parameter matrix is the cohort's own requirement and the
rest are the shared stage numbers repeated. This library forbids that — species parameters are
immutable and variation lives in banked age.

The two are the same model written twice, and the conversion is exact. Fix one canonical
overwintering requirement `R`, and give cohort *i* a banked age of `R − mᵢ`, where `mᵢ` is DDRP's
requirement for that cohort. Cohort *i* then still needs `mᵢ` more degree days, so it leaves the
overwintering stage on the same day, and every later boundary shifts with it. The published
`ow_stage_dd` column is exactly the `mᵢ`, which is why this library's `quantity="emergence_time"`
is the right spelling and `"banked_age"` is not — DDRP's own comment calls the vector "emergence
times (in degree-days) for each cohort" (`DDRP_v3_funcs.R:140`), and the code puts it where a
requirement goes.

**`R` is a choice, and the choice changes no prediction.** Any `R` at or above the largest `mᵢ`
gives the same crossing days, because the offset and the boundary move together. This fixture uses
`R = xdist2`, the published upper bound of the emergence distribution — 320 for LBAM. Two reasons:
it is a published number rather than one derived from the cohort table, and it keeps every banked
age strictly inside the stage, which is what this library requires. Recorded because a reader
comparing our `stage_requirements` against `LBAM.params` will find 320 where the file says 147 and
should not conclude somebody mistyped it.

**The 147 in the parameter file is unused in a seven-cohort run.** DDRP reads it only when
`ncohort == 1` (`DDRP_v3.R:441-443`). It still matters here, because it is the number the
single-cohort ladder is built from and the one whose round trip to 275 is checked.

### The events, of which three of five translate

DDRP's pest event thresholds are degree days into a stage, on the same accumulator that resets at
each boundary, which is exactly this library's `IntoStage`.

| DDRP field | value | translates to |
| --- | --- | --- |
| `eggEventDD` "egg hatch" | 126 into egg (127) | `IntoStage("egg hatch", stage="egg", degree_days=126.0)` |
| `larvaeEventDD` "larval development" | 203 into larva (408) | `IntoStage(..., stage="larva", degree_days=203.0)` |
| `adultEventDD` "egg laying" | 22 into adult (71) | `IntoStage(..., stage="adult", degree_days=22.0)` |
| `pupaeEventDD` "adult emergence" | 128 into pupa (128) | **refused** |
| `OWEventP` "larval development" | 0.5 of the overwintering stage | **not expressible** |

**The pupal event equals the pupal requirement, and the refusal is right.** This library refuses an
event at or beyond its stage's requirement, because the requirement *is* the next stage's boundary
and that boundary is already reported as a crossing. DDRP reaches the same answer by a different
route: its event test runs earlier in the day's work than its stage advance, so on the day the
accumulator reaches 128 the cell is still a pupa, the event fires, and the cell then advances. The
two agree on the date. So nothing is lost — the answer is the pupa-to-adult crossing, and a caller
reads it from `crossings` rather than from `event_crossings`.

**The parameter file contradicts itself here**, and it is worth recording rather than repairing:

```r
  pupaeEventDD     <- 128  # PEMs for mid pupal stage is 64 DDs into stage
```

The comment says 64, half the stage; the value says 128, all of it. The run metadata publishes
`Pupae Event DDs and Label: 128 (adult emergence)`, so 128 is what runs, and the label "adult
emergence" fits the end of the pupal stage rather than the middle of it. The comment looks like a
leftover from an earlier parameterisation. **The fixture records 128, as published.**

**The overwintering event cannot be expressed at all, and this is the one genuine loss.** DDRP
computes it as `stage_dd_cohort[1] * OWEventP` (`DDRP_v3_funcs.R:514`) — half of the cohort's *own*
overwintering requirement, so it sits at 60.5 degree days for the first cohort and 149.5 for the
seventh. This library takes one event list for the whole population, so a fraction of a stage is
one position for every cohort. Under the translation above, cohort *i*'s event sits at
`R − mᵢ/2` on the shared axis, which differs per cohort, and there is no way to say that here.
For a single-cohort run it translates without loss, as `FractionOfStage(..., fraction=0.5)`.

A smaller thing in the same row: `OWEventLabel` and `larvaeEventLabel` are both
`"larval development"`, and this library requires event names to be unique. Since the
overwintering event cannot be carried anyway the collision never arises, but a caller translating a
different DDRP model may meet it.

## What this fixture establishes

Checked before any of it was written down, and recorded here so a reviewer can repeat it:

- **This library's `single_triangle` under a horizontal cutoff is DDRP's `TriDD`, and under a
  vertical cutoff is its `TriDDvert`.** Not "close to" — the same function. Compared over the 366
  days of real weather already in this directory, at two threshold windows, the largest difference
  is 7 × 10⁻¹⁵ degree days, which is floating-point dust. The test carries a transcription of both
  R functions with line numbers, so the claim is checkable without leaving the file.
- **`CohortSet.from_distribution` reproduces DDRP's published cohort tables**, on 35 published
  emergence times and 35 published weights across five species and both distribution shapes.
- **The per-stage requirements sum back to the cumulative total the parameter file was built
  from**: 147 + 128 = 275, the published adult-flight estimate its own comment names.

## Where the two disagree, and by how much

Three disagreements, all measured, none accommodated by a widened tolerance.

**Emergence times differ by up to 0.94 degree days, and the size tracks DDRP's grid.** DDRP
evaluates its density at 1000 points across the evaluation range and finds the trimmed endpoints by
taking the first grid point whose cumulative distribution exceeds the target
(`DDRP_v3_funcs.R:136-145`). This library interpolates between grid points instead. So DDRP's
endpoints sit up to one grid step high, and every bin midpoint inherits some of that. The observed
differences per species, against a grid step of `(xdist2 − xdist1) / 999`:

| species | grid step | largest difference |
| --- | --- | --- |
| LBAM | 0.220 | 0.43 |
| EAB2 | 0.290 | 0.43 |
| SLF | 0.225 | 0.51 |
| JPB | 0.400 | 0.44 |
| ALB | 1.221 | 0.94 |

The test's allowance is half a printed unit plus one grid step, which is where the discretisation
can put it and not a number chosen to make anything pass. ALB is the case that shows the mechanism:
its evaluation range is 1220 degree days wide, so its grid is five times coarser than LBAM's, and
its disagreement is twice as large.

**Weights differ by up to 0.0026 in proportion, and the difference is DDRP's own asymmetry.**
DDRP builds its cumulative distribution as a running sum of densities (`cumsum(y/sum(y))`,
`DDRP_v3.R:435`), which is a left-hand rule and therefore lopsided; this library uses the
trapezoidal rule and reads back by interpolation. The evidence that the residual is theirs sits in
their own published numbers: the Japanese beetle distribution is exactly symmetric about the centre
of its bounds, and its published weights are not — 0.104 against 0.101, and 0.222 against 0.219.
**Three thousandths of asymmetry in a table that should be symmetric, which is the size of the
whole disagreement.** The test asserts that asymmetry directly, so the allowance it then uses is
read off the fixture rather than fitted to our output.

**This library can advance a cohort several stages in a day; DDRP advances at most one.** Its
`progress` term is zero or one (`DDRP_v3_funcs.R:680`), so a cell with a short stage and a hot day
catches up on later days. Ours does the whole jump at once and warns. Expect the two to differ on a
ladder finer than the daily resolution of the weather. Nothing in this fixture exercises it — the
LBAM requirements are all large enough that a single day cannot clear one — but a translated model
with a short stage would.

## Methods: what DDRP has, what we have, what can be compared

DDRP v3 dispatches on `calctype` and accepts exactly three names (`DDRP_v3_funcs.R:434-441`). DDRP
v2 accepts two; `triangle_vert` is new in v3. **There is no sine method in either.** The 2020 paper
says the same for its era, and `TriDD`'s own comment calls the single triangle "a good substitution
for the single sine method".

| DDRP `calctype` | what it is | our equivalent | example available | agrees |
| --- | --- | --- | --- | --- |
| `triangle` | single triangle, horizontal cutoff | `single_triangle` + `horizontal` | yes — 16 of 20 shipped models, LBAM among them | yes, to 7 × 10⁻¹⁵ over 366 days |
| `triangle_vert` | single triangle, vertical cutoff | `single_triangle` + `vertical` | **no shipped model selects it** | yes, to 7 × 10⁻¹⁵ over 366 days |
| `average` | see below | **none** | yes — ALB, FCM, FCM2, SLYM | **no**, and not close |
| — | | `single_sine`, `double_sine`, `double_triangle`, `baskerville_emin` | DDRP has no such method | not comparable |

**Where a method exists on both sides, the comparison is against that same method.** No
substitution was made anywhere, and in particular our single sine was never compared against
DDRP's triangle. The four methods DDRP does not have are simply not compared.

**DDRP's `average` is not the method this library calls `average`, under either cutoff.**
`AvgDD` (`DDRP_v3_funcs.R:1039`) substitutes the cap for the day's *maximum* and then averages,
and returns zero for a day lying entirely above the cap. Ours caps the *mean*, and returns the full
thermal window for such a day. The two agree exactly on any day whose maximum stays at or below the
cap, and part company otherwise. Measured over the same 366 days:

| thresholds | days differing | largest daily difference | season, ours vs DDRP |
| --- | --- | --- | --- |
| 7.2 / 31.1 °C, LBAM's own | 128 of 366 | 5.28 | 3771.8 vs 3545.5 |
| 50 / 70 °F, a narrow window | 226 of 366 | 20.0 | 4260.5 vs 3049.5 |

**Those two rows are a frozen measurement rather than a cited value**, and the test that carries
them says so. They came from running both implementations over the weather above, so they establish
nothing about which method is right — only how far apart the two sit, so that the gap cannot move
without somebody noticing.

This is not news to this directory. `method_definitions_read.md` already records USpest's averaging
convention, which DDRP follows, as one of three answers in circulation, and records that its
whole-day-above rule is neither the horizontal cutoff nor the vertical one as Baskerville and Emin
define them. The numbers above are what that costs on a real year. **A comparison against a DDRP
model whose `calctype` is `average` would be measuring that difference and nothing else**, so the
four models that use it — ALB, FCM, FCM2, SLYM — are outside what can be checked here. ALB appears
in the cohort table because its cohort binning is method-independent.

## What is still unvalidated

**Revised 7 September 2026, in the same sitting.** This section said no DDRP number could be
checked, because reproducing one needs the PRISM grid cell DDRP ran on. That grid cell was then
fetched, and one number does reproduce. What follows is what is left.

**One accumulated total now reproduces, and it is the only one.** DDRP's 2020 paper publishes
823 Celsius degree days at Salinas, California, between 18 October 2019 and 15 March 2020, for a
single grid cell. Accumulating the real 4 km PRISM series for that cell, at this parameter set,
gives **819.0** — four degree days, half a per cent. The weather, the terms that permit it to be
checked in, the cell, and the full sensitivity table are in `prism_salinas_2019_2020.md`.

**That total involves no life stage, no cohort and no event**, which is exactly why it was the
tractable target and exactly what limits it. It checks the daily method and the accumulation on
real gridded weather, and nothing above them.

**Still unvalidated: every predicted date.** DDRP publishes plenty of them — the emerald ash borer
paper (Barker, Coop, Duan & Petrice, 2023, *Frontiers in Insect Science* 3: 1239173) carries 88
rows of site, coordinates, year, observed day of year and predicted day of year; the spotted
lanternfly paper (Barker, Beyer & Coop, 2025, *Insects* 16(8): 790) carries two similar tables; and
the 2020 paper's S2 Table gives predicted first spring egg laying at the same Salinas cell, 23
March 2019 and 15 March 2020 -- both confirmed below as model output rather than observation. Each of those is a whole model run — cohorts, ladder and events —
and reproducing one needs the weather back to 1 January of the year, and a decision about which of
DDRP's across-cohort outputs the authors extracted.

**Both of those are now answered, on 2026-09-07, and this section previously said one of them was
not.** It said the reduction was "a question for the authors rather than a reading". It is a
reading: DDRP is open source, and the reduction is in `DDRP_v3.R`.

**DDRP writes two across-cohort outputs and names them.** Read from
`github.com/bbarker505/ddrp_v3`, `DDRP_v3.R`, around lines 2150-2167 — line numbers approximate,
the file is the citation:

```r
avg_PEM <- weighted.mean(PEM_r, relpopsize, na.rm = TRUE)
names(avg_PEM) <- "Avg"
...
min_PEM <- min(PEM_r, na.rm = TRUE)
names(min_PEM) <- "Earliest"
```

So a pest event date is reduced across cohorts **two ways, both saved**: a mean weighted by
`relpopsize`, which is the same relative population size this directory's cohort table records, and
a plain minimum. The output files are named `Avg_*` and `Earliest_*`, so a published figure or table
can be attributed by which of the two it came from rather than guessed at.

**Both are reproducible here**, and neither needs anything the library lacks. `crossings` returns
one row per cohort and carries `cohort_weights` in row order, so the weighted mean is those weights
against that column, and the earliest is its minimum. That the weights travel with the array is what
makes this a calculation rather than a bookkeeping exercise.

**Two further things worth recording from the same reading**, because both are modelling decisions
rather than implementation details:

- The stage-count output is **not** reduced across cohorts at all. DDRP takes the middle cohort —
  `middle_cohort <- ceiling(ncohort/2)` — on the stated grounds that "most of the population will be
  in the middle". That is a different claim from a weighted average and would not agree with one on
  a skewed distribution.
- The per-cohort rasters are **deleted after aggregation**. So the per-cohort intermediate results
  are not recoverable from a DDRP run's output, which is why the metadata tables this directory
  cites are the only per-cohort numbers they publish.

**And the weather is no longer missing.** DDRP starts on day of year 1 by default, so reproducing
the 15 March 2020 first-spring-egg-laying prediction at this cell needs 1 January to 15 March 2020 —
75 days, all of them already inside `prism_salinas_2019_2020.csv`, which runs to 15 March 2020.
Nothing further has to be fetched to attempt it.

**What that leaves.** Attempting it is still work rather than a formality, and it must not be done
by computing both reductions and keeping whichever matches — that is the circularity this file
already warns about over the base temperature. The honest shape is to report both numbers against
the published date and say which agrees, treating a match as consistency rather than as
confirmation, unless the paper or the figure names the output it came from.

**Also unvalidated:** the overwintering event, which cannot be expressed; anything past the first
generation, because this ladder does not cycle; and the multi-stage advance, which DDRP cannot do
at all.

**One contradiction between DDRP's sources is settled by their own appendix, not by our output.**
The 2020 paper's text prints a lower threshold of 7.1 °C where `LBAM.params` says 7.2.

An earlier version of this note settled it by measurement -- accumulating the Salinas window on
each and keeping whichever landed closer to the published total. **That was circular**, and it is
the same fault this note warns about elsewhere: an input chosen by looking at the answer cannot
then be evidence for the answer.

It does not need to be. The paper's own S1 Appendix says what happened, in words: to stay
consistent with USPEST.ORG they "rounded the lower developmental temperature threshold presented by
Geier and Briese (1980) from 44.6°F to 45°F", applied an empirical conversion factor of 97.1% to
the stage durations, and arrived at "229, 734, 231, and 128 degree-days Fahrenheit ... equal to
127, 408, 128, and 71 DDC". Those four Celsius values are exactly the ones in `LBAM.params`.

So 7.2 is right on the paper's own arithmetic -- 45 °F is 7.222 °C -- and the 7.1 in the main text
is a slip in converting it back. The accumulation agreeing is then a consequence rather than the
reason.

## What the supplementary tables actually say

Read on 2026-09-07, from the PLOS supplementary files rather than from the article page.

**S3 Table is where 823 comes from, and it is a DDRP output.** Its caption: "DDRP predictions of
the number of degree-days Celsius (DDC) that accumulated between peaks in last fall flight and
first spring flight of *Epiphyas postvittana* in California." The last row reads
`2019-2020 | data set 3 | Salinas | 10/18 | 3/15 | 823`. So the comparison in this directory is
like for like: their accumulation over a stated window at a stated place, against ours.

**The Salinas row is a single cell, and the region rows are not.** The same caption says "For
monitoring data set 2, predictions for each region are averages of four DDRP grid cells". Salinas
is data set 3, and unlike the region rows it carries no minimum or maximum columns. So the
four-cell averaging does not apply to it, and comparing one cell against it is the right shape --
which is worth stating because the cell ambiguity is the largest term in that comparison and it
would have been easy to assume the published figure was already an average.

**S2 Table is a real prediction target, and there are two of them.** Its caption: "Comparison of
DDRP predictions for the dates of first spring egg laying ("Predicted") to the month (data set 1)
or dates (data sets 2 and 3) of peak spring adult flight ... ("Observed")". The Salinas rows:

| year | observed peak spring flight | DDRP predicted first spring egg laying |
| --- | --- | --- |
| 2019 | 3/28 | **3/23** |
| 2020 | 3/13 | **3/15** |

The Predicted column is model output and is the thing to reproduce. Note that the observed
quantity is adult *flight* and the predicted one is *egg laying* -- different events, compared as a
proxy, which is the authors' choice and not something to carry into a test.

**Which cohort reduction S2 Table used is not stated.** The paper says only that "the earliest and
average day of year that an event occurs across cohorts is calculated" -- both are produced, and
neither the caption nor the text says which one the table reports. The 2023 emerald ash borer paper
does state a convention for its own tables (first events by the earliest cohort, peak events by a
weighted average), **but that is those authors' choice for that paper and must not be assumed
here.** Two published years is what makes this decidable without fitting: a reduction that matches
both 3/23 and 3/15 is a pattern, where one that matches a single year is a coincidence waiting to
be believed.

**One inconsistency inside the paper, recorded so nobody re-derives it.** S3 Table gives the
2019-2020 spring flight peak as 3/15; S2 Table gives the 2020 observed peak spring flight as 3/13.
The same event, two dates. The accumulation checked here uses their stated 3/15 window, so it is
unaffected, but a reader comparing the two tables will meet this.

## Two things a reader should not conclude

**Not that DDRP is wrong where we differ.** Every disagreement above is a place where two
defensible constructions were chosen, and in two of the three this library is the one that departed
deliberately and wrote down why.

**Not that this is an external validation of the cohort engine.** It validates the discretisation —
where the cohorts sit and how much of the population each carries. What happens to them afterwards
is checked here only against itself.

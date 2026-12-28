# Getting started with gddkit

`gddkit` turns daily minimum and maximum temperatures into degree days,
accumulates them across a season, and advances a modelled population through its
life stages. It works on plain NumPy arrays and on `xarray` objects, and treats a
grid and a single point the same way.

**Every number in this guide is made up.** They are chosen to make the arithmetic
easy to follow, not because they describe any insect. `gddkit` ships no species
parameters, and a copy-pasteable parameter set would be a recommendation about an
insect in a stranger's field. Get your numbers from a published source for your
own species, and keep the citation.

Every output below was produced by running the code shown.

---

## Install

`gddkit` is not on PyPI yet. Install a release from GitHub:

```
pip install "gddkit @ git+https://github.com/goldenrod-analytics/gddkit@v0.1.0"
```

## The mental model

Three steps, and two parameter objects that stay apart because they change for
different reasons.

```
temperatures ──daily_gdd──▶ degree days ──accumulate──▶ running total ──▶ life stages
                    ▲                          ▲                   ▲
             AccumulationParams         AccumulationParams     StageParams
             base, upper, method,       (same object)          requirements,
             cutoff, biofix                                    names, events
```

**`AccumulationParams` turns weather into development.** A base temperature,
optionally an upper one, which method fits a curve to the day, which cutoff
applies above the upper threshold, and where the season starts counting.

**`StageParams` turns development into life stages.** How much heat each stage
needs, what each is called, any named events inside them, and — bound in — which
accumulation parameters those numbers were measured under.

The two are **bound**: a requirement of 300 degree days means nothing apart from
the base, method, cutoff and anchor that produced it. Pair a ladder measured
above 48 °F with accumulation above 50 °F and you get a plausible, wrong answer.
`gddkit` refuses that pair rather than computing it.

---

## The whole thing, once

```python
import numpy as np
import xarray as xr
import gddkit

days = np.arange("2026-03-01", "2026-03-09", dtype="datetime64[D]")
attrs = {"units": "degC", "day_definition": "local midnight"}

tmin = xr.DataArray([4., 6., 9., 12., 15., 18., 17., 14.],
                    dims=("time",), coords={"time": days}, attrs=attrs)
tmax = xr.DataArray([14., 17., 21., 26., 29., 32., 30., 25.],
                    dims=("time",), coords={"time": days}, attrs=attrs)

accumulation = gddkit.AccumulationParams(
    base_temp=10.0,
    upper_temp=30.0,
    cutoff="horizontal",
    method="single_sine",
)

stage_params = gddkit.StageParams.derived_from(
    accumulation,
    stage_requirements=(20.0, 15.0, 25.0),
    stage_names=("egg", "larva", "pupa", "adult"),
)

daily = gddkit.daily_gdd(tmin, tmax, accumulation=accumulation, carry_attrs=[])
cumulative_gdd = gddkit.accumulate(daily, accumulation=accumulation,
                                   start=gddkit.FIRST_DAY, carry_attrs=[])

gddkit.stage_index(cumulative_gdd, stage_params=stage_params, carry_attrs=[])
```

```
daily            [ 1.12  2.57  5.12  9.    12.    14.67  13.5   9.5 ]
cumulative_gdd   [ 1.1   3.7   8.8  17.8   29.8   44.5   58.0  67.5]
stage_index      [0 0 0 0 1 2 2 3]
```

Read the last line against the ladder: the population is in the **egg** stage for
four days, reaches **larva** on day 4, **pupa** on day 5, and **adult** on day 7.

---

## The ladder: requirements, not running totals

`stage_requirements` are **per stage**. Each number is how much heat *that stage*
needs, not the total since the season started.

```python
stage_params.boundaries     # (20.0, 35.0, 60.0)
```

```
 0            20            35              60
 |    egg      |    larva    |     pupa      |  adult →
```

Three requirements cut the axis into **four** intervals, which is why there is
one more name than requirement. That trips people up: a table transcribed from a
published model usually leaves the *leading* interval unnamed, so the missing
name is most often at the front rather than the end. `gddkit` refuses the wrong
count and says so.

The final stage absorbs — no amount of heat takes a cohort out of it — so it has
no requirement:

```python
stage_params.requirement_of("egg")     # 20.0
stage_params.requirement_of("adult")   # None
```

**Do not convert these to running totals.** Published tables are usually written
cumulatively and differencing them is trivial, but the conversion is lossy in one
direction only. Per-stage is the direction that survives an edit — correct one
requirement and the boundaries follow, where absolute totals would silently move
which stage everything after it falls in.

---

## Events: named positions inside a stage

An event is something that happens *partway through* a stage — egg hatch, peak
flight — rather than at a stage boundary. Published models express the position
three ways, and one widely used parameter file uses two of them in a single file,
so `gddkit` accepts all three and converts them at construction.

```python
stage_params = gddkit.StageParams.derived_from(
    accumulation,
    stage_requirements=(20.0, 15.0, 25.0),
    stage_names=("egg", "larva", "pupa", "adult"),
    events=(
        gddkit.IntoStage("hatch", stage="egg", degree_days=16.0),
        gddkit.FractionOfStage("mid_larva", stage="larva", fraction=0.5),
        gddkit.CumulativeFromBiofix("flight", total=52.0),
    ),
)
```

| write it as | when your source says | stored as |
|---|---|---|
| `IntoStage("hatch", stage="egg", degree_days=16.0)` | "hatch is 16 degree days into the egg stage" | 16.0 into `egg` |
| `FractionOfStage("mid_larva", stage="larva", fraction=0.5)` | "halfway through the larval stage" | 7.5 into `larva` |
| `CumulativeFromBiofix("flight", total=52.0)` | "flight at 52 degree days from the biofix" | 17.0 into `pupa` |

All three become the same stored form — a name, the stage it falls in, and the
degree days into that stage:

```python
[(e.name, e.stage, e.offset) for e in stage_params.events]
# [('hatch', 'egg', 16.0), ('mid_larva', 'larva', 7.5), ('flight', 'pupa', 17.0)]
```

**Anchored to a stage rather than stored as an absolute total**, because an
absolute total drifts when the ladder is edited: correct an earlier requirement
and "egg hatch" quietly leaves the egg stage with nobody touching it.

Two rules, both checked when you build the object:

- **An event sits strictly inside its stage.** Zero is that stage's own boundary
  and the requirement itself is the next one — both are already reported as
  crossings, so an event there would be a duplicate under another name.
- **A cumulative total landing exactly on a boundary is refused.** It belongs to
  two stages at once, and picking one silently would move your number into a
  stage you did not write.

---

## Asking when things happened

Stage boundaries and events come back as **separate answers**:

```python
gddkit.crossings(cumulative_gdd, stage_params=stage_params, carry_attrs=[])
# [[4 5 7]]      one row per cohort, one column per boundary

gddkit.event_crossings(cumulative_gdd, stage_params=stage_params, carry_attrs=[])
# [[3 4 6]]      one row per cohort, one column per event
```

**The rows are cohorts.** There is one here because no cohorts were passed, which
means a single fresh one — and the axis is there even so, because an answer whose
shape depends on how many things you asked for puts the one-item case in the
branch nobody exercises. Pass several cohorts and you get several rows, in the
order your `CohortSet` holds them. The output carries `cohort_offsets` and
`cohort_weights` in that same order, so you can read the rows without keeping the
`CohortSet` beside the array.

**The values are days counted from where accumulation started**, not dates and
not ordinals: `0` is the first day and `3` is the fourth. Add the count to your
start date to get a calendar date — `4` above is four days after the start.

They stay separate because they carry different guarantees. Stage boundaries are
ordered and complete, so differencing consecutive crossings gives how long each
stage lasted — always valid. Events are neither: several can sit inside one
stage and nothing orders them, so differencing a merged list would look like
stage durations and would not be.

**Two values are reserved, and neither can collide with a real answer** since a
day number is never negative:

| value | means |
|---|---|
| `-1` | never crossed — this stage does not occur here this year |
| `-2` | unknown — the input was absent, so there is no answer |

Those are three different things and worth keeping apart. "This stage does not
occur here" is not "it occurs in December", and a rule that fires on a fabricated
date is wrong.

---

## Cohorts: a population that is not all the same age

Everything above assumes one cohort starting from zero. A real population is
spread out — some individuals overwintered further along than others.

A cohort is **a stage, how much heat it has already banked in that stage, and its
share of the population**:

```python
cohorts = gddkit.CohortSet(
    (
        gddkit.Cohort(stage="egg", banked_age=0.0, weight=0.5),
        gddkit.Cohort(stage="larva", banked_age=5.0, weight=0.5),
    ),
    stage_params=stage_params,
)

cohorts.offsets    # (0.0, 25.0)
cohorts.weights    # (0.5, 0.5)
```

The second cohort starts at 25 — the egg stage's 20, plus the 5 it has banked
into larva. Both then advance by the same amount each day, because they are in
the same place feeling the same weather.

With more than one cohort, ask what fraction is in each stage:

```python
gddkit.stage_distribution(cumulative_gdd, stage_params=stage_params,
                          cohorts=cohorts, carry_attrs=[])[4]
# [0.  0.5 0.5 0. ]     on day 4: half larva, half pupa
```

That is usually the more useful answer. "Egg hatch on 12 March" is a poor summary
of what a mixed-age population does in a field; "roughly this fraction is in the
first two instars now" is what a scout can act on.

**Weights are proportions, not counts, and they must sum to one.** There is no
fecundity here and no mortality — this is a phenology engine, not a population
model.

### Building cohorts from a distribution

If you have a described spread of emergence times rather than a list, `gddkit`
will discretise it:

```python
cohorts = gddkit.CohortSet.from_distribution(
    stage_params=stage_params,
    stage="egg",
    quantity="emergence_time",   # or "banked_age" -- you must say which
    shape="normal",              # or "lognormal"
    mean=10.0,
    variance=9.0,
    bounds=(1.0, 19.0),
    count=5,
)

[round(c.banked_age, 2) for c in cohorts.cohorts]   # [15.98, 12.99, 10.0, 7.01, 4.02]
[round(w, 3) for w in cohorts.weights]              # [0.062, 0.245, 0.387, 0.245, 0.062]
```

**`quantity` has no default and you must state it.** An emergence time of 10 in a
stage requiring 20 is a cohort that is halfway *finished*; a banked age of 10 is
one that is halfway *started*. In this example they happen to coincide; with a
different mean they would put your population at opposite ends of the stage, and
nothing would report the mistake.

**Keep the count small.** The work is boundaries × cohorts × days, so it
multiplies — and the ladder is a step function, so a finer discretisation
converges rather than improving. Past a handful you are buying decimal places on
a distribution nobody can parameterise that precisely. Above twelve, `gddkit`
warns. To check what is enough for your own numbers, run with N and with 2N and
compare the crossing days; stop when they stop moving.

---

## Where the season starts

A **biofix** is where counting begins. It is a *rule* rather than a date, because
a bare date cannot express "first observed occurrence":

```python
gddkit.FixedDate(month=3, day=1)              # a calendar convention
gddkit.ObservedEvent("first adult catch")     # you supply the observation
gddkit.PrecedingStage("overwintering")        # a crossing date from an earlier run
```

The rule lives in `AccumulationParams`, because *which convention produced your
numbers* is part of what they mean. The date it resolves to arrives per run,
because it differs every season and every place:

```python
accumulation = gddkit.AccumulationParams(
    base_temp=10.0, upper_temp=30.0, cutoff="horizontal", method="single_sine",
    biofix=gddkit.FixedDate(month=3, day=2),
)

# Adding the biofix made a *different* set of accumulation parameters, so the
# ladder has to be derived against them again. Reusing the old one is refused.
stage_params = gddkit.StageParams.derived_from(
    accumulation,
    stage_requirements=(20.0, 15.0, 25.0),
    stage_names=("egg", "larva", "pupa", "adult"),
    events=(
        gddkit.IntoStage("hatch", stage="egg", degree_days=16.0),
        gddkit.FractionOfStage("mid_larva", stage="larva", fraction=0.5),
        gddkit.CumulativeFromBiofix("flight", total=52.0),
    ),
)

start = gddkit.resolve_biofix(accumulation, time=tmin)          # 1
cumulative_gdd = gddkit.accumulate(daily, accumulation=accumulation, start=start)
```

**That re-derivation is the point of the binding, not a chore.** A ladder records
which accumulation parameters its numbers were measured against, and every call
checks it. Hand a total accumulated above 10 °C to a ladder derived above 8 °C
and you get a refusal rather than a plausible answer — which is the failure this
guards against, because degree-day totals on different base temperatures are not
comparable and nothing about the wrong answer looks wrong.

Here the two differ only by a biofix rule, so the numbers would have coincided
and the mistake would have gone unnoticed. That is exactly why the check is on
the identity of the parameters rather than on whether the answer looks odd.

`start` **slices**, so the result begins at the biofix and earlier days are
absent from the answer — not zero, and not missing. A day before the season was
anchored is not a day on which no heat accumulated; it is a day the model does
not describe.

**If your parameters carry a biofix rule, you must pass `start`.** Omitting it
raises, because accumulating from whatever day your array happens to begin is a
wrong answer with nothing about it to notice. To accumulate the whole input
deliberately, say so:

```python
gddkit.accumulate(daily, accumulation=accumulation, start=gddkit.FIRST_DAY)
```

---

## One call, when you only want stages

```python
gddkit.phenology(tmin, tmax, accumulation=accumulation,
                 stage_params=stage_params, start=gddkit.FIRST_DAY)
# [0 0 0 0 1 2 2 3]
```

It runs the three steps and computes nothing of its own. **It assumes one cohort
with zero banked age**, which is the published-model case — if that is wrong for
your species, run the steps and pass your own cohorts.

It also throws the cumulative array away, so if you want more than one answer
from a season, run the steps and keep it. One call for one question, three for
several.

---

## Labelled or plain, and what you give up

Both work. They do not promise the same things.

**A labelled input is checked.** `gddkit` reads `units` and the day definition,
and refuses input missing either or where the two disagree — mixing Celsius and
Fahrenheit is the most likely way to get a confidently wrong number. It also
refuses a time axis that is not consecutive daily dates.

**A plain array cannot be checked, and says so.** `np.array([2.0, 3.0, 5.0])`
could be three consecutive days or days 1, 2 and 47 — nothing distinguishes them,
and a skipped week accumulates as though the days ran on. So accumulation warns:

```
UncheckedTimeAxisWarning: this input carries no dates, so its time axis was not
checked. Accumulation assumes consecutive daily values, in order, with none
skipped or duplicated -- a skipped week accumulates as though the days ran on.
Pass a labelled array to have that checked.
```

That is not a fault in your call. Passing plain arrays is fine; it moves the
guarantee to you.

**Mixing them raises.** One plain array and one labelled array is a caller error,
never something to coerce.

---

## What comes back on a labelled array

Output describes itself, and the description is **built from what the operation
did** rather than inherited from the input. That matters: degree days are not a
temperature, and an array that kept `units: degC` would carry a confident, false
claim.

```
units                'degC day'
units_metadata       'temperature: difference'
long_name            'accumulated degree days'
gdd_method           'single_sine'
base_temp            10.0
threshold_units      'degC'
upper_temp           30.0
cutoff               'horizontal'
parameter_version    'b425cb27e48632ef...'
accumulation_start   '1'
gddkit_version       '0.0.1.dev20+...'
day_definition       'local midnight'
time_span            '2026-03-02/2026-03-08'
day_count            7
```

Fahrenheit in gives `degF day` out — `gddkit` never converts between scales, so
whichever you accumulated on survives.

### Provenance from your source

Real temperatures arrive carrying more than the two attributes `gddkit` reads.
Say yours came from PRISM:

```python
source = {"units": "degC",
          "day_definition": "24h ending 1200Z on the labeled date",
          "prism_element": "tmin", "prism_region": "us"}
from_prism = xr.DataArray([4., 6., 9., 12., 15., 18., 17., 14.],
                          dims=("time",), coords={"time": days}, attrs=source)
```

`gddkit` **carries none of those unless you name them**, and warns about what it
dropped:

```python
gddkit.daily_gdd(from_prism, from_prism, accumulation=accumulation)
# ProvenanceWarning: 2 attributes on the input were not carried onto the result:
# 'prism_element', 'prism_region'. This library cannot tell which of them stay
# true of a derived array, so it carries none unless asked. Pass carry_attrs=[...]
# with the ones to keep, or carry_attrs=[] to accept dropping them all and
# silence this.
```

It cannot decide for you because it does not read any source's field names — a
PRISM `tmin` says `prism_element: tmin`, and carried onto degree days that is
simply false, while `prism_region: us` stays true. You chose the source and know
its vocabulary:

```python
gddkit.daily_gdd(from_prism, from_prism, accumulation=accumulation,
                 carry_attrs=["prism_region"])
```

Naming an attribute the input does not have raises, rather than carrying nothing
and looking like it worked.

`carry_attrs=[]` means "I have considered this and want none", and is silent.
Omitting it means you have not, and warns. To tie a result back to its inputs,
pass your own identifier — `gddkit` stamps it verbatim:

```python
gddkit.daily_gdd(tmin, tmax, accumulation=accumulation, input_id="run-7")
```

---

## Choosing a method and a cutoff

Six methods, dispatched by name: `"average"`, `"single_triangle"`,
`"single_sine"`, `"double_triangle"`, `"double_sine"`, and
`"baskerville_emin"` — which is the single sine under the name of the 1969 paper
that introduced it.

Two cutoffs say what happens above the upper threshold. **Horizontal** assumes
development continues at a constant rate; **vertical** assumes it stops for the
period the day spends above.

**Neither the method nor the cutoff has a default, and that is deliberate.** A
default is the answer most people accept without examining it, and both of these
are claims about an organism. The rule is short:

> **Use the method and cutoff that the source of your thresholds used.**

A stage requirement is only meaningful under the arithmetic that produced it.
Where a source is silent, the field's convention is the single sine with a
horizontal cutoff — UC IPM's models overwhelmingly use it, and the `degday`
package advises "use the same method that was used to build the reference table.
When in doubt, use the single-sine method."

Two things to know:

- **The double methods read the following day's minimum**, which you pass as
  `tmin_next`. On a labelled array that is one shift along time:

  ```python
  doubled = gddkit.AccumulationParams(
      base_temp=10.0, upper_temp=30.0, cutoff="horizontal", method="double_sine",
  )
  gddkit.daily_gdd(tmin, tmax, accumulation=doubled,
                   tmin_next=tmin.shift(time=-1), carry_attrs=[])
  ```

  The last day of a series has no successor and comes back missing, which is
  why a boundary the totals never reach still reports "never crossed" rather
  than "unknown" — the library knows that one day is undescribable and does not
  mistake it for a gap in the weather record. `tmin_next` is never filled in
  from the day's own minimum, because that would compute the single-curve method
  and report it under this one's name.
- **The averaging method takes cutoffs differently**, because it fits no curve
  and knows only the day's mean. With no upper threshold it is the method as
  published. With `"horizontal"` the mean is capped at the upper threshold. It
  refuses `"vertical"` — a mean carries no information about how long a day spent
  above anything.

---

## When something is refused

Errors are typed so a program can act on them, not only a person:

| type | means | what to do |
|---|---|---|
| `DataError` — `UnitsError`, `TimeAxisError`, … | the input is wrong | repair it and run again |
| `CallError` — `ParameterError`, `ParameterMismatch`, … | the call is wrong | fix the code |
| `Unanswerable` — `BiofixUnresolved` | neither is wrong, and there is still no answer | supply what is missing |

A scheduled job that cannot tell these apart either retries a bug forever or
abandons a season over a typo. `except gddkit.GddkitError` catches all of them,
and each also inherits the built-in you would reach for anyway, so code that has
never heard of `gddkit` still catches what it expects.

---

## What gddkit will not do

- **Fetch data.** Temperature arrives as an argument. Its sibling
  [`prism-climate`](https://github.com/goldenrod-analytics/prism-climate) fetches
  gridded climate data; the two never import each other.
- **Ship species parameters.** Base temperatures, requirements and emergence
  distributions are claims about biology in a particular place.
- **Aggregate over space.** Degree days are a nonlinear function of temperature,
  so averaging across a field then computing gives a different answer from
  computing per cell then averaging. Which order you used should be visible in
  your code.
- **Fill gaps.** A missing value propagates: `NaN` in, `NaN` out. How much
  absence your answer can tolerate is a property of what you are using it for.

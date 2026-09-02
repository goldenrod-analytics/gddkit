# gddkit — Requirements

**Status:** Draft for review. This is the unified requirements document; it
supersedes both handoff notes, which are kept out of the repository.
**Last updated:** 2026-09-02

This document says what `gddkit` must do and what it must never do. `CLAUDE.md`
says how code gets written here. Where they disagree, this document wins for
behaviour and `CLAUDE.md` wins for practice — and the disagreement is a bug
worth fixing.

---

## 1. What This Library Is

`gddkit` computes growing degree days from temperature arrays, and steps a
population of cohorts through a stage ladder using them.

It is deliberately **source-agnostic**. It takes arrays and knows nothing about
where they came from. A separate package, `prism-climate`, fetches PRISM data;
the two are coupled through a written data contract and never through an import.

**That contract has two halves, and the difference is load-bearing.** A small
*core* — the units, the day definition, and the time axis — must be present, and
`gddkit` reads and enforces it, because a degree-day sum computed on °F is a
different number from one computed on °C, and a sum accumulated under a
12Z-ending day is a different number from one under local midnight. Everything
else is *pass-through provenance*: it travels with the data into this library's
output and **is never interpreted**. Its absence can never make an array
unusable, so a metadata gap upstream cannot block an analysis here.
(`prism-climate` `docs/requirements.md` §3 owns the split.)

**The line that defines the library: `gddkit` supplies mechanism, and the
application that consumes it owns every biological number.** No base
temperature, no threshold ladder, no cohort distribution, and no species
parameter set ships here.

This is the deliberate difference from **DDRP** — Degree-Day, establishment Risk
and Phenological event mapping, a platform from the Oregon IPM Center at Oregon
State that produces real-time phenology maps for invasive insects. The cohort
structure in §4 is borrowed from it. What is not borrowed is its parameter
catalogue and its precomputed raster products: DDRP ships both, and this library
ships neither. Published models appear here only as cited test fixtures, and a
fixture is not a recommendation.

The first consumer is the New Mexico alfalfa weevil application, but nothing
weevil-shaped belongs in the library.

---

## 2. Non-Goals

Permanent exclusions, not "later" items.

- **No network access.** No HTTP, no fetching, no caching of remote data.
- **No data-source-specific code.** No PRISM, gridMET, Daymet, HRRR, or station
  readers. No file I/O beyond what tests need.
- **No spatial aggregation.** Zonal statistics, polygon masking, reprojection.
  The order of aggregation and calculation changes the answer, and that decision
  belongs in visible client code rather than buried in a library.
- **No plotting.**
- **No configuration system, no plugin registry, no abstract base class per
  method.** Methods are functions; dispatch is a string.
- **No shipped species parameters and no precomputed layers.** See §1.
- **No runtime dependency beyond `numpy` and `xarray`.** If a third seems
  necessary, stop and raise it.
- **No per-stage base temperatures** in the first release. Every stage shares
  one base. The per-stage *storage* in §4.3 stays, because it costs nothing and
  is what keeps the door open; walking through it is a redesign, recorded in
  `docs/future-work.md`.
- **No CLI** in the first release.

---

## 3. Daily Degree Days

### 3.1 Methods

Six, dispatched on a string, implemented in this order:

1. `"average"` — `max(0, (tmin + tmax) / 2 − base)`
2. `"single_triangle"`
3. `"single_sine"`
4. `"double_triangle"`
5. `"double_sine"`
6. `"baskerville_emin"`

**The double methods read the following day's minimum.** That is what "double"
names: the second curve is fitted from today's maximum down to tomorrow's
minimum. `gddkit` works on whole series, so the value is in hand, and the
library supports these methods. A caller computing only the newest observed day
has no successor to supply and should choose from the single-curve family — that
is a caller's decision, and the alfalfa weevil application has made it that way.

The last element of a series emits `NaN`. It must never fall back silently to
the single-curve variant.

**Baskerville-Emin is unresolved.** Its relationship to single sine is commonly
asserted to be equivalence, or near-equivalence under a horizontal cutoff. That
must be confirmed against Baskerville & Emin (1969) and the UC IPM
documentation before either is implemented. If they are equivalent, implement
one and alias the other with a note. If not, implement both and document the
difference. See §9.

### 3.2 Cutoffs

`cutoff` is a parameter of its own, never implied by the presence of an upper
threshold:

- `None` — no upper threshold (requires `upper is None`)
- `"horizontal"` — development continues at a constant rate above `upper`
- `"vertical"` — no development above `upper`
- `"intermediate"` — degree days above `upper` are subtracted from the total

The three give materially different accumulations wherever temperatures spend
time above the upper threshold. Getting horizontal and vertical
backwards is an easy and consequential error, so these definitions are confirmed
against the primary source before implementation, not asserted from a summary.

### 3.3 Numerical cases that must be handled explicitly

Both occur in real gridded data and both fail quietly.

- **`arcsin` domain.** The sine methods evaluate something of the form
  `arcsin((base − mean) / amplitude)`, whose argument is inside `[-1, 1]` only
  when `base` falls between the day's minimum and maximum. Outside that range
  the day is entirely above or entirely below the threshold, and floating-point
  error at the boundaries pushes the argument marginally out, giving `NaN` and a
  `RuntimeWarning`. **Clip the argument to `[-1, 1]` before the call.**

  Clipping also avoids a branch that cannot be written. The obvious handling is
  a test — *if `base` is between `tmin` and `tmax`, do this, else that* — but
  `if` on an array raises, and the element-wise form needs `np.where`, which §7
  excludes. Clipping reaches the same answer without deciding anything:
  `arcsin` saturates at ±π/2 outside the range, which is exactly the
  entirely-above and entirely-below cases. One expression covers all three,
  composed only of ufuncs, allocating no mask.
- **Zero amplitude.** When `tmax == tmin` the divisor is zero. This happens at
  flat and fill-valued cells. The correct limit is the simple-average result;
  guard the divisor and fall through to it.

Neither warning is ever suppressed. They are guarded at the source.

---

## 4. Accumulation And Cohorts

### 4.1 One engine

**Simple accumulation is this engine with one cohort.** It is not a separate
function, a fast path, or a simpler sibling. A library with two implementations
of the same arithmetic has one that is exercised constantly and one that drifts,
and the drift shows up as a number rather than an exception.

The single-cohort case must reproduce a published model exactly, which is how it
gets validated.

### 4.2 Cohort state

A cohort is `(stage, banked age, weight)`: which stage it is in, how many degree
days it has accumulated toward that stage's requirement, and what fraction of
the population it represents.

**Species parameters are immutable; all variation lives in state.** There are two
mathematically equivalent ways to express banked physiological age — offset the
accumulator, or shorten the stage requirement. DDRP does the second. We do the
first, because the second mutates a parameter per cohort: one cohort's larval
duration is 280 and another's is 320, for the same insect, and the shortened
value applies only to the stage the cohort started in. That needs a persistent
"is this still the initial stage" flag and a conditional lookup, and it destroys
the property in §5 that a parameter set is the thing a citation is attached to.

**There is no separate "initial degree days" field.** It duplicates banked age.
Initialising a cohort means giving it a non-zero age; there is no second
concept.

**Banked age is live state, not an initialisation-only value.** A cohort that
completes a stage partway through a day carries the excess into the next stage.
Discarding remainders introduces a systematic lag that compounds across a
season's transitions.

### 4.3 Per-stage requirements

Each stage's requirement is stored independently. A cohort advances when its age
exceeds the current stage's requirement, carrying the remainder forward.

Published tables are written cumulatively and converting is trivial differencing.
The reason to store per-stage anyway: **if stages ever get their own base
temperatures, a single accumulator stops being meaningful**, because degree days
then accrue at different rates in different stages and the boundaries cannot be
differenced. Levi-Mourão et al. (2021) measured an egg threshold of 3–4 °C in
alfalfa weevil (*Hypera postica*), against the 9–10 °C usually quoted for its
later stages — so the possibility is live rather than hypothetical. Acting on it
is out of scope for the first release (§2); keeping the storage able to express
it is not.

The conversion is lossy in one direction only. Do not "simplify" per-stage
requirements back into cumulative thresholds.

### 4.4 Initial state is an argument

The engine receives its initial cohort state; it never derives, fetches, or
defaults it. Physiological age at the start of a season cannot be computed from
the model — doing so requires the previous season's starting condition, and so
on with no anchor. Only an observation breaks that circle, and observations are
the consuming application's business.

A caller that supplies one cohort at age zero gets today's published-model
behaviour. A caller that supplies a distribution gets a population with
structure. The library does not know which is more appropriate, and must not
guess.

### 4.5 The simple case gets its own front door

**Many callers have one cohort and should not have to say so.** Requiring
someone who wants ordinary degree-day phenology to write "one cohort, offset
zero, weight one" is asking them to learn a concept in order to opt out of it.
The library supplies a plain entry point that takes temperatures, a parameter
set, and nothing about cohorts.

**This is not a second code path, and the distinction is worth stating
precisely.** §4.1 forbids a second implementation of the same arithmetic; it
does not forbid a narrower way of calling the one implementation. The simple
entry point is bound by two rules:

1. **It computes nothing.** It builds the single-cohort state, calls the engine,
   and projects the result. Any line of arithmetic in it is the bug §4.1
   exists to prevent.
2. **Its output is a projection of the engine's**, and a test asserts exactly
   that — the simple result must equal the documented projection of the full
   result for the same inputs. If that test cannot be written, the wrapper has
   grown behaviour and has to lose it.

**What the projection is.** With one cohort the weighted stage distribution has
all its weight in one stage per cell, so the simple entry point returns the
stage itself, and crossing dates rather than weighted crossing distributions.
That is the real ergonomic win — not hiding an argument, but returning a
simpler type.

**On the zero offset and §4.4.** Defaulting the initial state to age zero looks
like the kind of default §5 warns about. It is not: zero is the absence of a
biological claim rather than a quiet one. The full entry point still refuses to
default it, and the documentation for the simple one says in as many words that
it assumes every individual begins the accumulation window at zero
physiological age — so a caller who knows that is wrong for their species can
see it and move up.

**The simple entry point takes the same parameter set object as the full one.**
Not because callers often move between them — going from one cohort to several
is mostly the work of deriving the distribution, not of changing the call — but
because a parameter type that exists only for the simple path is how a second
code path arrives without anyone deciding to add one.

### 4.6 Output is a weighted stage distribution

The engine reports the fraction of the population in each stage. Crossing dates
remain available as a derived output, and for a single cohort they fall out
unchanged.

The useful answer for a scout is not "egg hatch on March 12" but "roughly this
fraction is in the first two instars now" — the first sentence is a poor summary
of what a mixed-age population does in a field.

### 4.7 What cohort weights are not

Proportions, not counts, fixed at initialisation. No fecundity, no density
dependence, no differential mortality between cohorts. This is a phenology
engine, not a population model, and the boundary is worth defending.

---

## 5. The Parameter Set

**Two parameter objects, bound to each other.** One holds what turns weather
into development — base temperature, upper threshold, method, cutoff, biofix
rule. The other holds what turns development into life stages — the per-stage
requirements, the event thresholds, and a source citation. Fitted values are
unreachable except through them.

**Two rather than one, because they change for different reasons.** The first
consumer separates them deliberately, and its `params.py` records why: its trend
model is fit against temperature rather than degree days *precisely so that
re-tuning phenology cannot silently invalidate it*. Merging them here would ask
that application to undo a decision it made on purpose.

**Bound, because the numbers are not independent.** Event thresholds mean
nothing apart from the base temperature, method and cutoff that produced them.
Left free, someone eventually accumulates at base 50 °F and compares against a
base-48 °F threshold, and the result looks entirely plausible — that exact error
is already circulating in the secondary literature. So the stage parameters
record the version of the accumulation parameters they were derived against, and
construction refuses a mismatched pair. The safety property survives the split.

**Biofix is a rule, not a date.** A fixed calendar date, an observed event, or
completion of a preceding stage. A bare date cannot express "first observed
occurrence", which is a fact about the representation rather than about any
particular species.

**Nothing prevents an accumulation window from spanning a year boundary.** A
window is defined by its start and end dates; if a species' window opens in
October it runs into January, and that is ordinary rather than special. It is
worth saying only because it is easy to build in an implicit within-one-year
assumption. It is *not* a mechanism for previous-autumn initialisation — under
§4.2 the banked age already summarises the previous autumn, and accumulating
through it as well would count the same heat twice.

---

## 6. Units, Missing Data, Provenance

**Units are enforced, never inferred.** In the array layer, `base` and `upper`
are assumed to be in the same units as `tmin` and `tmax`, with no conversion,
documented loudly. In the labeled layer, the `units` attribute is read from both
inputs; if it is absent, or if the two disagree, **raise**. Accept the
CF-conventional spellings case-insensitively.

Silently mixing Celsius and Fahrenheit is the most likely way this library
produces confidently wrong numbers in a client deliverable. It is a correctness
feature, not a convenience.

**The day definition is enforced the same way.** A sum accumulated over days
ending at 12Z and one accumulated over days ending at local midnight are
different numbers with nothing in the array to tell them apart — the same class
of error as mixing degree scales, and harder to spot. So the labeled layer reads
the day-definition attribute, raises when it is absent or when two inputs
disagree, and records it on the output. It is never inferred and never
defaulted.

**Everything else that arrives on the input is carried, not read.** Fetch dates,
dataset versions, content hashes and the rest travel into the output untouched
(§1). This library never branches on them, and their absence is never an
error.

**Missing data propagates.** `NaN` in, `NaN` out. Never treat missing as zero,
never interpolate, never fill. Gap handling belongs upstream.

**Provenance travels.** A returned `DataArray` carries `units`, `long_name`,
`gdd_method`, `gdd_base`, `gdd_upper`, `gdd_cutoff`, and `gddkit_version`, and
passes through any source-provenance attributes already on the input — fetch
date, dataset version, content hash. This is what makes "why don't these numbers
match last year's run" answerable by reading the file.

---

## 7. Structure And Dispatch

```
src/gddkit/
  __init__.py    # public API
  _kernels.py    # the math: array-generic, elementwise
  _cutoffs.py    # upper-threshold cutoff logic
  _engine.py     # cohorts, stage ladder, accumulation
  _validate.py   # argument and unit checking
  _labeled.py    # xarray only: unit attrs, output provenance
```

**The kernels are array-generic.** Compose them exclusively from true ufuncs —
arithmetic operators, `maximum`, `minimum`, `clip`, `arcsin`, `sqrt` — with no
Python branching on array values and no indexing that assumes an ndarray.
Written that way they work unchanged on numpy arrays, dask arrays, and
DataArrays, because both xarray and dask implement `__array_ufunc__`.

**What that buys, stated plainly.** A *ufunc* is a numpy function applied
element by element under a standard protocol — `arcsin`, `maximum`, the
arithmetic operators. NEP 13 lets another library intercept those calls, so
`np.arcsin(some_dataarray)` returns a DataArray with its dimensions,
coordinates and chunking intact, computed by xarray rather than by numpy, with
this library writing nothing to arrange it. A dask-backed input stays lazy for
the same reason. That is what lets one implementation serve all three input
types with no wrapper and no type branch.

**`np.where` is not a ufunc.** It dispatches through a different and less
uniformly supported protocol. Reach for `maximum`, `minimum`, and `clip`
instead. Where a genuine three-way select is unavoidable, use `xarray.where` in
the labeled layer, where the input type is already known.

**Do not use `apply_ufunc` for the daily methods.** It exists to bridge
functions that are not already array-generic. An elementwise ufunc composition
has none of those properties, so using it buys nothing and costs a second code
path plus a hand-maintained `output_dtypes`. It *is* correct for an operation
with a genuine core dimension — threshold-crossing detection is a reduction over
time with no native xarray equivalent, and should use it with
`input_core_dims=[["time"]]`. Cumulative sum should not; `DataArray.cumsum`
handles it.

**One entry point, routing on input type.** The same kernel call serves both
paths; everything type-specific is metadata work. A separate numpy-only entry
point would silently accept a DataArray, compute a correct-looking answer, and
skip unit validation and provenance — same shape, same dtype, wrong number, and
the error surfaces at the conclusion rather than at the call. The fix is to not
offer the second door.

Mixed input types raise. One ndarray and one DataArray is a caller error, not
something to coerce.

---

## 8. Testing

Two independent strategies. Both are required and neither alone is sufficient.

**Property-based invariants**, with Hypothesis, covering: monotonicity in
temperature; zero below the base; agreement between methods where they must
agree; `NaN` propagation; the zero-amplitude and `arcsin`-boundary cases; the
cutoff orderings; and, for the engine, that weights sum to one, that a
remainder carried across a transition equals the remainder discarded plus the
lag, and that one cohort at age zero reproduces a bare accumulator.

**External reference values**, as cited fixtures. Each fixture records the
source, the parameters it was produced under, and the date it was read. A
reference value with no citation is not a test, and a value produced by this
library and then frozen is a regression test wearing a test's clothes — useful,
but it verifies nothing about correctness. Both kinds are labelled for what they
are.

**Reference values are never manufactured.** If a published value cannot be
located, the test stays unwritten and the gap is recorded in §9 rather than
filled with a number that looks right.

---

## 9. What We Will Not Assert From Memory

These block the code that depends on them. Each needs a primary source read
before implementation.

| Item | What must be confirmed | Blocks |
| --- | --- | --- |
| Baskerville-Emin | Its exact relationship to single sine | §3.1, methods 3 and 6 |
| Cutoff definitions | Horizontal, vertical, intermediate, against UC IPM | §3.2 |
| Sine and triangle formulae | The published forms, not a blog restatement | §3.1 |
| Reference fixtures | Published values with parameters and citation | §8 |
| `prism-climate` attribute names | The core and pass-through names, read from that implementation rather than from its requirements document | §1, §6 |

---

## 10. Packaging And Release

**Nothing is published yet.** Repository status and release sequencing are
`docs/context/shared/packaging-handoff.md` §8's to state, for both packages; this
document does not restate them, so there is one copy to keep true rather than
three. What holds regardless of that timing: this history is published
eventually and there is no cleanup pass before it, so a commit written now is
one a stranger reads later.

Packaging is hatchling with hatch-vcs, a src layout, Apache-2.0, and — when
publishing does begin — Trusted Publishing through OIDC rather than a stored
token.

**A change that can alter numerical output is never a patch release.** In
scientific code a patch release is the one people apply without reading, and a
number that moves under it is a number nobody checked.

**Stay on 0.x longer than feels comfortable.** Every interface here should be
used by a real consumer before it is frozen.

### 10.1 One release, carrying both halves

**Decided by Melanie.** The first release carries §3 and §4 together — the
per-day degree-day calculation *and* the season accumulation with its cohort
engine. They are not split across two releases.

The August handoff assumed the opposite: a 0.1 of per-day calculation with
accumulation following at 0.2. That ordering predates §4.1's decision that there
is one engine and that ordinary single-cohort accumulation *is* that engine, so
it was worth reopening rather than inheriting.

**Why together.** Computing degree days for a day is not the job anyone has.
The job is knowing where a population has got to, and that needs the season and
the ladder as well as the day. A release with only §3 would ship the half that
§4.5 says most callers will not call directly, and would invite reading the two
halves as separable products when §4.1 says they are one engine. Shipping them
together also means the interface is judged whole, by someone doing the actual
task, which is what §10's "stay on 0.x" is waiting for.

**What it costs, stated plainly.** The release now waits on the cohort question
being settled in the first consumer, because §4 cannot be finished before its
shape is agreed. Nothing ships in the meantime.

Two things that make that cost smaller than it looks. §9's unverified items —
the Baskerville-Emin relationship, the cutoff definitions, the published forms
of the sine and triangle methods — block §3 as much as anything blocks §4, so a
per-day-only release was never as unblocked as it appeared. And the packaging
and CI risk that a small first release would have flushed out can be flushed out
by a pre-release against the real workflow instead, without committing a public
interface to do it.

---

## 11. Sources

- Baskerville & Emin. 1969. Rapid estimation of heat accumulation from maximum
  and minimum temperatures. *Ecology* 50(3): 514–517.
- Harcourt. 1981. A thermal summation model for predicting seasonal occurrence
  of the alfalfa weevil in southern Ontario. *Can. Entomol.* 113(7): 601–605.
- Levi-Mourão, Madeira, Meseguer, García & Pons. 2021. Effects of temperature
  and relative humidity on the embryonic development of *Hypera postica*.
  *Insects* 12(3): 250.
- Barker, Coop, Wepprich, Grevstad & Cook. 2020. DDRP: real-time phenology and
  climatic suitability modeling of invasive insects. *PLoS ONE* 15(12):
  e0244005.
- UC IPM. Degree-day calculation methods and cutoffs. To be read directly before
  §3.2 is implemented.

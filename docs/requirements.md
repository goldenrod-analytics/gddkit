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
else is *pass-through provenance*: it is **never interpreted**, and it reaches
this library's output only when the caller names it (§6). Its absence can never make an array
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

They give materially different accumulations wherever temperatures spend time
above the upper threshold, and getting the two backwards is an easy and
consequential error. *(Read from UC IPM on 2026-09-04, which closes the §9 row.
Verbatim: horizontal "assumes that development continues at a constant rate at
temperatures in excess of the upper threshold", and mathematically "the area
above the upper threshold is subtracted from the area above the lower
threshold"; vertical "assumes that no development occurs when a temperature is
above the upper threshold".)*

**The intermediate cutoff is out of scope for the first release**, revised
2026-09-04. It was listed here as a third option, defined as subtracting the
heat above `upper` from the total. UC IPM's definition subtracts it **twice**,
which is the same statement as a development rate that peaks at `upper` and then
falls linearly — and that rate passes below zero. So the intermediate cutoff is
the one method-and-cutoff pair that produces **negative daily values**, whenever
a day's mean temperature exceeds `2 × upper − lower`. For a wide thermal window
that needs an impossible temperature; for a narrow one, 25 °C to 30 °C say, it
needs 35 °C, which is an ordinary summer day.

A negative day means an accumulated total can fall, which costs §4 two
properties it currently relies on. Deferring the cutoff keeps them true for
everything shipped. DDRP implements horizontal and vertical and has no
intermediate cutoff at all, so the platform this design is measured against has
gone without it for years. `docs/future-work.md` records what it would take.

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
**reaches** the current stage's requirement, carrying the remainder forward. A
cohort landing exactly on the requirement has completed the stage.

*(Revised 2026-09-03; this said "exceeds", which is strict.)*

Settled by reading DDRP rather than by argument. It compares with `>=` in both
published versions, so a cell landing exactly on a boundary advances — and the
comment heading that block says "is accumulation > Lifestage
requirement", strict, in the same file. The published paper never states the
condition at all. So "exceeds" is loose English rather than a convention anyone
settled, and matching the reference implementation is what stops a cell on a
boundary from disagreeing with the model our own fixtures are checked against.

Exact landings are rare in floating point and not negligible: published
thresholds are whole numbers, and a cold spell contributes daily values of
exactly zero, so a total that lands on a boundary sits there unchanged for days.
Under the strict reading such a cell stays a stage behind for the whole cold
spell.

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

### 4.5 The simple case gets its own entry point

**A caller with one cohort must not have to say so.** The library supplies a
plain entry point taking temperatures and a parameter set, with no mention of
cohorts, because requiring "one cohort, offset zero, weight one" makes someone
learn a concept in order to opt out of it.

Four constraints on it:

1. **It computes nothing.** It builds the single-cohort state, calls the engine,
   and projects the result. Arithmetic in it is the second code path §4.1
   forbids, arriving without anyone deciding to add one.
2. **Its output is a projection of the engine's**, asserted by a test. With one
   cohort the weighted stage distribution has all its weight in one stage per
   cell, so this entry point returns the stage itself and crossing dates rather
   than distributions. If that test cannot be written, it has grown behaviour.
3. **It takes the same parameter set objects as the full entry point.** A
   parameter type existing only for the simple path is the same failure as
   arithmetic in it.
4. **It documents that it assumes zero banked age**, so a caller who knows that
   is wrong for their species can see it. §4.4's refusal to default the initial
   state applies to the full entry point; zero is the absence of a biological
   claim rather than a quiet one.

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

**Those two are the whole of what is read.** `prism-climate`'s
implementation defines its contract core as exactly those two attributes and
refuses to produce an array missing either; everything else it stamps is
pass-through provenance. *(Read from that implementation on 2026-09-03, which
closes the matching row in the list of things we will not assert from memory,
§9. Settled 2026-09-03: this library reads a neutral `day_definition`, falling
back to the source-prefixed spelling until the sibling package stamps the neutral
one — see the design document's section on what is read on the way in.)*
Anything else that arrives is neither read nor required. This library never
branches on it, its absence is never an error, and what becomes of it is the
subject of the paragraph on source provenance below.

**Missing data propagates.** `NaN` in, `NaN` out. Never treat missing as zero,
never interpolate, never fill. Gap handling belongs upstream.

**A returned array describes itself.** It carries `units`, `long_name`, the
method, the thresholds, the cutoff and the package version — all **built from
what the operation did**, never read off the input and adjusted. Inherited
metadata is not merely stale, it is wrong: a degree-day array that keeps its
input's `units` claims to be a temperature.

**Source provenance travels only when the caller asks.** *(Revised 2026-09-03;
this paragraph previously said any source-provenance attribute on the input
passes through automatically.)* Two things forced the change. The library may not
read a source's field names — that is the data-source-specific code §2 excludes
permanently — and without reading them it cannot tell which of them stay true of
a derived array. A PRISM `tmin` says `prism_element: tmin`; carried onto degree
days that is simply false. So the caller, who chose the source and knows its
vocabulary, names the attributes to carry. The default carries none, and the
library **warns**, listing what it dropped and how to keep it, because losing
provenance silently is the failure this requirement exists to prevent.

**Per-date provenance is not carried at all.** Where a source records a fact per
date — a content hash, a release date — it arrives as a coordinate on the time
axis, and this library drops it. Such a fact changes meaning when the time axis
is reduced away: on an input a content hash is *that value's* provenance, while
on a crossing date computed from a whole season it would be provenance of some of
the inputs to that value, which is a different claim. Transforming it correctly
would require interpreting it, which is forbidden.

**What keeps a result traceable instead** is an identifier the caller supplies
and this library stamps verbatim, together with the time span and day count of
the input. Those mean the same thing after a reduction as before. A caller
wanting per-date provenance beside derived layers adds those layers to the
container that already holds the temperatures, where the provenance already is.

The property this protects is unchanged: "why don't these numbers match last
year's run" stays answerable. What changed is that the answer is a reference the
caller controls rather than a copy this library makes.

---

## 7. What The Interface Must Guarantee

Three properties. *How* they are arranged — module layout, routing, signatures —
is `docs/design.md`'s.

**The same computation serves every supported input type.** A numpy array, a
dask array and an xarray `DataArray` must all work, and a dask-backed input must
stay lazy. One implementation covers all three; there is no per-type variant to
keep in agreement.

**A caller cannot reach the unvalidated path by accident.** Whatever the public
surface looks like, there must be no second door that accepts a labeled input,
computes a plausible answer, and skips the unit checks of §6 and the provenance
of §1. Such an answer has the right shape and dtype and the wrong number, and
the error surfaces at the conclusion rather than at the call.

**Mixed input types raise.** One ndarray and one `DataArray` is a caller error,
never something to coerce.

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
| Sine and triangle formulae | The published forms, not a blog restatement | §3.1 |
| Reference fixtures | Published values with parameters and citation | §8 |

**Partly answered 2026-09-03, from USpest.org (Oregon State IPPC).** Read while
settling the stage-advance comparison, so recorded here rather than lost. It
states that "the sine methods come from Baskerville & Emin 1969" and lists single
sine as a method in its own right, with no separate Baskerville-Emin entry — which
suggests the sixth method in §3.1 is a name for the single sine rather than a
method of its own. It also defines the three cutoffs: horizontal treats
temperatures above the upper threshold as equal to it, so the development rate
stays constant; vertical stops development completely above it; intermediate lets
development continue but slow, peaking at the threshold and then falling linearly.

**The cutoff row has since closed against UC IPM itself** (below), and the two
sources agree: "peaking at the threshold and then falling linearly" and
"subtracted twice" describe the same rate curve. The Baskerville-Emin row stays
open, because this is a third party restating a 1969 paper nobody here has read,
and "the sine methods" is plural — whether the double sine is also theirs is
unanswered. It is enough to write a test list against and not enough to
implement from.

**Closed 2026-09-04: the cutoff definitions.** Read from UC IPM directly and
recorded verbatim in §3.2. The reading also established that the intermediate
cutoff produces negative daily values, which is why §3.2 now defers it.

**Closed 2026-09-03: `prism-climate`'s attribute names.** They were read from
that package's implementation rather than from its requirements document, and
what they are is recorded in §6. The row is kept as a closed line rather than
deleted, because a blocking item that simply disappears looks like one nobody
did.

---

## 10. Packaging And Release

**Repository status and release timing are
`docs/context/shared/packaging-handoff.md` §8's to state**, for both packages,
and are not restated here.

Packaging is hatchling with hatch-vcs, a src layout, Apache-2.0, and — when
publishing does begin — Trusted Publishing through OIDC rather than a stored
token.

**A change that can alter numerical output is never a patch release.** In
scientific code a patch release is the one people apply without reading, and a
number that moves under it is a number nobody checked.

**Stay on 0.x longer than feels comfortable.** Every interface here should be
used by a real consumer before it is frozen.

**Per-day calculation and season accumulation ship in one release.** They are
not split across two, so a change that finishes one half and not the other is
not shippable on its own. The August handoff assumed the opposite ordering; that
predates §4.1, and §4.5 means a release without the engine would omit the
entry point most callers use.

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
- DDRP source, versions 2 and 3: `github.com/bbarker505/ddrp_v2` and
  `ddrp_v3`. Read 2026-09-03 for the stage-advance comparison, which the paper
  above does not state. `DDRP_v2_funcs.R` line 656 and `DDRP_v3_funcs.R` line
  680.
- UC IPM. Degree-day calculation methods and cutoffs. To be read directly before
  §3.2 is implemented.
- USpest.org (Oregon State IPPC). Degree-day calculation methods.
  `uspest.org/CalcMethods.html`, read 2026-09-03. Cutoff definitions and the
  attribution of the sine methods; a restatement rather than a primary source.

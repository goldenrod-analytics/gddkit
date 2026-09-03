# gddkit — Design

**Status:** Written against decisions taken in review on 2026-09-02 and 2026-09-03. The daily
calculation, the engine, accumulation, the output contract and the error taxonomy are settled.
Seven decisions remain open, listed in §12 and marked **OPEN** where they appear, so silence is
never mistaken for agreement.

**What this document is.** `requirements.md` says what the library must do and why. This says
how the code is organised to do it — the layers, the modules, their signatures, what each
deliberately does not do, and how each is tested. Where the two disagree, requirements wins for
behaviour and this document is the bug.

Reasoning that is not needed in order to *use* the design lives in Appendix A, which holds the
measurements behind the rules that look arbitrary. Anything surprising here has a number
attached there.

---

## 1. Architecture at a glance

One split organises the whole library: **arithmetic that does not know what a label is**, kept
apart from **metadata handling that does no arithmetic**. The first works identically on a plain
array, a chunked array, and a labelled array. The second reads and writes the attributes and
coordinates that only a labelled array has.

```
  daily_gdd(...) / accumulate(...) / stages(...) / crossings(...)   ← public API (__init__)
        │
        ▼
  route on input type ─── labelled? ──yes──▶ _labeled: read units and day definition,
        │                                              refuse a bad time axis
        │  no                                          (and, on the way out, build the
        ▼                                               output's metadata from scratch)
  _validate: arguments, parameter pairing, cohort state
        │
        ▼
  _kernels   per-day degree days, composed only of universal functions   [pure]
  _cutoffs   what happens above the upper threshold                      [pure]
  _engine    accumulate, place cohorts on the ladder, find crossings     [pure]
        │
        ▼
  same values whatever came in; labels and metadata reattached only on the labelled path
```

**The kernel call is identical on both paths.** Everything type-specific is metadata work rather
than arithmetic. A second kernel call, or a type branch inside `_kernels`, means something has
gone wrong.

| Module | Layer | Job |
| --- | --- | --- |
| `__init__` | public | the API surface, and routing on input type |
| `_kernels` | pure | the per-day methods |
| `_cutoffs` | pure | upper-threshold behaviour |
| `_engine` | pure | accumulation, the stage ladder, cohorts, crossings |
| `_params` | pure | the two parameter objects and the check that binds them |
| `_validate` | pure | argument and state checking that needs no labels |
| `_labeled` | labelled | attributes, coordinates, the time axis; no arithmetic |
| `py.typed` | — | the marker that makes the annotations reach a consumer |

Everything except `__init__` is private. Requirements keeps the library on 0.x until a real
consumer has used it, and a small public surface is what makes that promise cheap to keep — a
caller who wants the unchecked arithmetic can reach into `_kernels` and owns the consequences.

**`py.typed` must be checked in the installed copy, not the source tree.** A marker that exists
in the repository and does not ship is the failure nobody notices, because everything looks
right locally.

---

## 2. Module by module

### `_kernels.py` — the per-day methods (pure)

**Job.** Turn one day's `tmin` and `tmax` into that day's degree days, for each of the six
methods, under each cutoff.

**Signature shape.** `f(tmin, tmax, tmin_next, base, upper, cutoff)`, dispatched by a string
(§4.3). `tmin_next` is the following day's minimum, needed only by the double-curve methods:
supplied by the caller on the unlabelled path, derived by `_labeled` on the labelled one.

**Composed only of universal functions** — the arithmetic operators, `maximum`, `minimum`,
`arcsin`, `sqrt` — with no Python branching on array values and no indexing that assumes a plain
array. That is the whole mechanism behind supporting three input types with one implementation
(§4.1).

**What it does not do.** It does not know what an attribute is, never looks at a date, and
decides nothing about missing values beyond letting them propagate.

**How it is tested.** Property-based invariants, the four-form input matrix (§10.2), and
published reference values where they exist.

### `_cutoffs.py` — above the upper threshold (pure)

**Job.** Apply `None`, `"horizontal"`, `"vertical"` or `"intermediate"` to a day's value.

**What it does not do.** It does not infer a cutoff from the presence of an upper threshold.
`cutoff` is a parameter of its own, and `None` requires `upper is None`.

**Blocked.** The three definitions are read from the primary source before implementation
(requirements §9), and that reading must confirm one further thing: that no method-and-cutoff
pair can produce a negative daily value (§4.5). If one can, raise it rather than flooring it
quietly.

### `_engine.py` — accumulation, ladder, cohorts, crossings (pure)

**Job.** Sum daily values along time, place each cohort on the stage ladder, and find the first
day each boundary is crossed.

**What it does not do.** It does not step day by day (§5.1), hold per-cohort state, know a
calendar date, or change a cohort's weight.

**How it is tested.** Against a deliberately naive stepping loop kept in the test suite (§10.3),
plus properties that hold for any input.

### `_params.py` — the two parameter objects (pure)

**Job.** Define the accumulation parameters and the stage parameters, validate each, and refuse
a mismatched pair (§8).

### `_validate.py` — checking that needs no labels (pure)

**Job.** Argument checks, cohort state checks, and the ladder rules of §5.4.

**What it does not do.** It does not touch the numerical guards, which live inside the arithmetic
and cannot move here without costing the property in §4.1 — see §4.4.

### `_labeled.py` — everything label-specific

**Job.** On the way in: read and validate `units` and the day definition, and refuse a time axis
that is not consecutive daily dates. On the way out: build the output's metadata from scratch and
attach whatever the caller asked to carry.

**What it does not do.** No arithmetic, and it never re-implements or wraps a kernel.

Import xarray inside this module as `import xarray`, not `as xr`, so a reader cannot mistake
library code for the conventional alias in a consumer's script.

---

## 3. The public surface

Four entry points, each returning the type it was given.

```python
daily_gdd(tmin, tmax, *, params, tmin_next=None, carry_attrs=None, input_id=None)
accumulate(daily, *, carry_attrs=None, input_id=None)
stages(cumulative, *, params, cohorts=None, carry_attrs=None, input_id=None)
crossings(cumulative, *, params, cohorts=None, carry_attrs=None, input_id=None)
```

**One door per job, and no second door to the unchecked path.** A separate plain-array function
would silently accept a labelled array, compute a correct-looking answer, and skip the unit
checks and the metadata — same shape, same dtype, wrong number, with the error surfacing at the
conclusion rather than at the call. Routing on input type inside one function is the fix.

**Mixed input types raise** before any computation. One plain array and one labelled array is a
caller error, never something to coerce.

**A caller with one cohort does not have to say so.** `cohorts=None` means a single cohort at
zero banked age, which is the published-model case. That path computes nothing of its own: it
builds the single-cohort state, calls the engine, and projects the result. Arithmetic in it would
be the second code path §5.1 forbids, arriving without anyone deciding to add one. It documents
that it assumes zero banked age, so a caller who knows that is wrong for their species can see
it.

**Overloaded signatures, one per input type.** A single function annotated as taking and
returning a union gives every consumer a union return, and strict type checking then forces a
cast at every call site — which makes shipping types nearly worthless. Three declarations over
one implementation.

---

## 4. The daily calculation

### 4.1 One implementation, three input types

Compose the kernels exclusively from **true universal functions**. Both xarray and dask intercept
those calls through a documented protocol, so `np.arcsin(labelled_array)` comes back labelled,
with its dimensions, coordinates and chunking intact, computed by xarray rather than by numpy,
with this library arranging nothing. A chunked input stays unevaluated for the same reason.

**`np.clip` is not one of them, and neither is `np.where`.** This is the rule's sharpest edge,
because `np.clip` looks like the obvious tool and reads as safe. On a chunked labelled array it
returns the right numbers with the right labels, silently evaluates the whole graph, and strips
every attribute. Use `np.minimum(np.maximum(x, lo), hi)`; the array method `x.clip(lo, hi)` is an
acceptable second choice because all three types provide it. Measurements in A.1.

**Being a universal function is a one-way test.** `isinstance(np.f, np.ufunc)` returning true
proves `f` is safe. Returning false proves nothing — `np.cumsum` is not one and behaves perfectly
well. So the check clears the easy cases and the test in §10.2 answers for everything else.

### 4.2 `apply_ufunc` is the wrong tool for the per-day methods

It exists to bridge functions that are not already array-generic — ones needing raw arrays, core
dimensions, or parallel evaluation. An elementwise composition has none of those properties, so
using it buys nothing and costs a second code path plus a hand-maintained output dtype.

It **is** correct for an operation with a genuine core dimension. Crossing detection is a
reduction over time with no native equivalent and should use it with the time dimension declared.
Cumulative sum should not.

If a per-day method appears to need it, the kernel is not elementwise. Fix the kernel.

### 4.3 Method dispatch

Six methods, dispatched on a string, implemented in this order: `"average"`,
`"single_triangle"`, `"single_sine"`, `"double_triangle"`, `"double_sine"`,
`"baskerville_emin"`. An unknown name raises, naming the valid ones.

Methods are functions and dispatch is a string, per requirements' refusal of a plugin registry or
a class per method. The whole per-day set is on the order of 150 lines; the machinery should match
that scale.

The double-curve methods read the following day's minimum. The last element of a series emits a
missing value and must never fall back silently to the single-curve variant.

**Baskerville-Emin is blocked** on reading the primary source (requirements §9). If it proves
equivalent to single sine, implement one and alias the other with a note; if not, implement both
and document the difference.

### 4.4 Where the numerical guards live

Two degenerate cases occur in real gridded data and both fail quietly. Both are guarded inside the
arithmetic, at the point of the expression.

**The `arcsin` domain.** The sine methods evaluate `arcsin((base − mean) / amplitude)`, whose
argument lies inside `[-1, 1]` only when the base falls between the day's minimum and maximum.
Outside that range the day is entirely above or entirely below the threshold, and rounding pushes
the argument marginally out at the boundaries.

Clipping the argument is not merely a defence against a bad value — **it is what removes a branch
that cannot be written.** The three situations are a three-way choice; `if` on an array raises,
and the elementwise substitute is excluded by §4.1. Outside `[-1, 1]` the function saturates, and
those two saturation values are exactly the entirely-above and entirely-below answers. One
expression covers all three, composed only of universal functions, allocating no mask.

**Zero amplitude.** When `tmax == tmin` the divisor vanishes, which happens at flat and
fill-valued cells. Guard the divisor and fall through to the simple-average result, which is the
correct limit.

**Neither guard may move into validation.** Identifying which cells are degenerate produces a
mask, and applying different treatment per cell is the construct §4.1 excludes — so guarding at
the entry point does not remove the problem, it relocates it somewhere the loss is harder to see.
The realistic future failure is someone tidying the kernels, moving the guards into `_validate`,
every test still passing on plain arrays, and chunked evaluation breaking quietly. This is also
why warnings are never suppressed: there is no other place to fix them.

### 4.5 Daily values are never negative

A day's degree days have a lower bound of zero, so an accumulated total never decreases. The
reason is biological rather than numerical: an insect does not undevelop, so a model whose
accumulated physiological age can fall is modelling something that does not happen.

Two consequences carry through the whole design. The engine in §5 is unconditionally correct, and
"the first day it passed the boundary" and "is it past the boundary now" are the same question —
which would not be true on a total that can fall.

---

## 5. The engine

### 5.1 Development is one running total, and a cohort is a constant added to it

Every stage shares one base temperature, so one accumulator serves the whole ladder. Per-stage
requirements add up to boundaries on that accumulator: requirements of 100, 50, 75 and 120 give
boundaries at 0, 100, 150, 225 and 345. A stage is then a range on one number rather than
something to track.

A cohort that overwintered partly developed starts partway along. One already in the second stage
with 30 degree days banked sits at 100 + 30 = 130 before the season begins; a fresh egg sits at 0.
Both then advance by the same amount each day, because they are in the same cell feeling the same
weather. So **a cohort is a starting position — one number, its offset.**

```
0                   100       150            225                     345
|                   |         |              |                       |
 stage 1             stage 2   stage 3        stage 4

[=============================>                        offset   0, +150 → stage 3
                          [=============================>   offset 130, +150 → stage 4
```

Equal advance, different starting points, different finishes.

Three properties follow, and they are why this shape was chosen:

- **Carrying a remainder across a transition is the representation, not code.** Requirements
  insists a cohort finishing a stage partway through a day carries the excess forward. Nothing is
  ever subtracted, so nothing can be discarded, and the compounding lag requirements warns about
  cannot occur.
- **One cohort and fifty run the same code.** The general case is a weighted sum over cohorts and
  the simple case is that sum with one term, so "one engine, never two code paths" holds because
  there is no second path to write.
- **The engine is array-generic for the same reason the kernels are.** Comparison, addition and
  summation are universal functions, so a chunked input stays unevaluated through the engine too.

**Internally the boundaries move, not the data.** Asking whether `offset + total` has passed a
boundary is the same question as asking whether `total` has passed `boundary − offset`, and the
second never copies the cumulative array. The first allocates one copy per cohort, which at
production extent is a memory fault rather than an inefficiency (A.4).

**That optimisation never surfaces.** A stage boundary is a fixed biological quantity, and the way
a caller thinks about it — *has this cohort's accumulated heat plus its offset passed 150?* — is
the correct way to think about it. The library takes **one stage ladder**, never a per-cohort
variant of it: asking a caller for shifted copies would expose an optimisation as a modelling
concept and break the property that a parameter set is what a citation attaches to.

### 5.2 What would break this

Give different stages different base temperatures and there is no longer one ruler: heat would
accrue at different rates depending on which stage a cohort is in, so the stages cannot be laid
end to end and the running sums mean nothing. Cohorts in different stages would stop advancing by
the same amount, which is the premise the whole scheme rests on.

That is exactly the change `future-work.md` records as a redesign rather than a parameter change,
and this is what the redesign is: the stepping loop comes back.

### 5.3 Cohort storage

The concept a caller sees is what requirements says — stage, banked age, weight. Internally, two
parallel one-dimensional arrays of offsets and weights, because the engine stays vectorised that
way and a list of objects would not.

**The reduction is faithful on the interior of a stage and normalises a boundary state to the
later stage.** It is not reversible in general: `(stage 2, age 10)` and `(stage 3, age 0)` give
the same offset and cannot be told apart. A caller who supplies a banked age at or beyond its own
stage's requirement is therefore **refused at construction** rather than silently renormalised.
Requirements permits such a state, and quietly moving somebody's field observation to a different
stage is the kind of thing discovered a season later.

It handles the case that drove the architecture: cohorts differing in *which stage they are in*,
not only in age within one stage. A cohort that overwintered as a larva rather than an egg is one
with a larger offset, and nothing special is needed.

### 5.4 Ladder rules

**One more stage name than there are requirements.** The last stage absorbs — no heat takes a
cohort out of it — so every reachable position is named and the weights always sum to one. The
alternative, a requirement for the final stage, existed only to wrap round into a next generation,
and §5.5 removes the need.

**Every requirement is greater than zero**, checked at construction. A stage every cohort passes
through instantly is not biologically possible, so it is a mistake in a parameter file rather than
a claim about an insect.

**A cohort advancing more than one stage in a day warns, and never raises.** A short stage and a
hot day can do this honestly; whether it is wrong depends on how finely the caller divided their
species' development, which is their business. What it indicates is a ladder whose stages are
finer than the daily resolution of the weather. Detection is one difference along time and a
comparison, on an array the caller already asked for. **The message reports what was observed and
does not name a cause** — that a cohort advanced three stages between two given days, and how
short the shortest stage is relative to the largest daily value. Not that the ladder is wrong.

**OPEN (§12.1): does a cohort exactly at a boundary count as having crossed it?** Requirements
says a cohort advances when its age *exceeds* the requirement, which is strict. The first
consumer's code says the opposite in as many words. The difference is a whole stage for any cell
landing exactly on a boundary, and no test between two of our own implementations can settle it,
because both inherit whichever operator the author picked.

### 5.5 Several generations are several sets of stages

A caller with a multivoltine species lists the later generations' stages in the ladder, in order,
with whatever names and requirements each has. The library needs no new concept, the output keeps
its shape, each generation may differ, and the model stops where the caller said it stops.

Making the ladder cycle is **declined**, with the reasoning in `future-work.md`. The short
version: the arithmetic is nearly free, which is why it will be proposed again, and the objections
are that it would have this library assert that a life cycle repeats, force every generation to be
identical, and add a generation axis to every answer.

**The ladder parameter's own documentation carries the sentence that makes this discoverable:**
this library advances a population through a sequence of stages and does not know that a life
cycle repeats. A run-time warning was considered and rejected — a species with one generation a
year correctly sits in its final stage for months, so the warning would be wrong on nearly every
run that matters, and would be filtered out before the one time it was right.

### 5.6 Missing values through the engine

A missing value propagates through arithmetic and **stops at the ladder**, because the ladder asks
a question rather than computing something. A missing value compares false against every boundary
— and false against every boundary in the other direction too, which is the tell: no real number
is neither above nor below a threshold. A boolean has no missing value, so counting boundaries
passed returns zero, a perfectly valid stage index, and the cell arrives as the first stage. A
masked cell is reported as the first life stage, confidently.

The repair stays inside the universal-function rule:

```python
stage = sum((total >= b).astype(float) for b in boundaries) + (total - total)
#   totals    [5.0, missing, 35.0]
#   naive     [0,   0,       3]        ← absent became the first stage
#   repaired  [0.0, missing, 3.0]      ← absent stays absent
```

Adding `total - total` puts the missing value back by arithmetic, which is the only operation that
carries one.

This is needed at exactly one place in the pipeline — where floats being added become integers
being counted — and everywhere else propagation is free. **Any operation added later that tests a
value rather than computing with it needs the same treatment.** Crossing detection is the other
one, and §7.2 handles it.

**Absent cells are not gaps.** Every real gridded product is absent outside its domain — ocean,
beyond a boundary, outside a mask the caller applied — permanently and correctly. Those cells must
survive; only holes in time are refused (§6.3).

---

## 6. Accumulation

### 6.1 A cumulative sum, with the missing-value behaviour stated

Use the array's own cumulative sum along time, not `apply_ufunc`. **Pass the option that
propagates missing values explicitly**, because the labelled default does the opposite: it skips
them, which means treating a missing day as zero. Three things break silently otherwise —
requirements says never treat missing as zero; it chooses a gap policy for the caller through a
keyword nobody wrote; and it breaks the guarantee that one computation serves every input type,
since the plain-array path propagates and the labelled path does not. Same code, two answers,
chosen by input type. Measurements in A.3.

### 6.2 Accumulate in double precision

Even when the input is single precision. The reason is reproducibility rather than tidiness: a
chunked scan sums in a different order, so in single precision the answer depends on chunk layout
and in double precision it does not (A.5). A stage boundary landing within a rounding error of a
cell's total would otherwise flip on a rechunk — and a rechunk is not even a change to this
library, while the release policy says a change that moves numbers is never a patch.

### 6.3 Gaps are refused; filling belongs to the caller

Repairing a weather record is neither this library's job nor the fetching library's. It belongs to
the application that consumes both, because how much absence is tolerable is a property of what
the answer will be used for. So there is no gap policy and no argument — there is a check, and
input that fails it is refused.

**Check the time axis; propagate the values.** The two halves have very different costs and only
one needs paying.

*The time axis* is checked always: consecutive daily dates, in order, none duplicated, none
skipped. It reads a few hundred dates and never the grid, so a chunked input stays unevaluated.
This is the only gap that needs finding in advance, because nothing is missing from the values to
give it away — a skipped week simply accumulates as though the days were consecutive.

*The values* are not checked. Finding a cell present on some days and absent on others would mean
reading every value, which evaluates a chunked input and gives up the property §4.1 protects. It
is also unnecessary: a missing value propagates, so a hole makes that cell's answer missing from
the hole onward, visible in the output rather than hidden in it.

### 6.4 The input is daily, and that is a correctness rule

Degree days computed from a month's average temperatures are not the sum of that month's daily
degree days, and near the base temperature the error is total (A.2). It vanishes only once a month
is clearly warm — so the regime in which monthly input is harmless is the regime in which nobody
needs it, and a month near the base is the start of the season, where a phenology model is
anchored and where every later prediction inherits its error.

This is the rule `CLAUDE.md` already states about space, on a different axis: degree days are a
nonlinear function of temperature, so aggregating first and computing second differs from
computing first and aggregating second.

The time-axis check of §6.3 is what enforces this, and **its message should say so**, because the
sibling package serves monthly grids from the same interface as daily ones. A caller who hits it
deserves to know it is a correctness rule rather than a missing feature.

### 6.5 Chunking is documented, not managed

The daily calculation is elementwise, so chunk layout barely matters. Accumulation is a scan along
time, so an array chunked along time is slow and one that is contiguous is not. Say so; never
rechunk on the caller's behalf. §6.2 is what keeps that advice from changing anyone's numbers.

### 6.6 Biofix resolves outside the engine

Requirements says biofix is a rule rather than a date — a fixed calendar date, an observed event,
or the completion of a preceding stage — and that the parameter object carries it, so the numbers
stay bound to the convention they were derived under. Requirements also says the computation is
unaware of dates, and only an observation can anchor a season, which this library does not have
and must never invent.

So the parameter object **carries** the rule and a separate step **resolves** it to a position on
the time axis, taking whatever observation the rule needs and raising when the rule needs one and
none was supplied. **The resolver is not a computation path**: it returns a position and cannot
reach the kernels.

---

## 7. Outputs

### 7.1 What is dense, and what is derived

A per-stage distribution held densely over the whole time axis adds a stage dimension: for a
season of 240 days over 688 by 750 cells in single precision, five stage planes are 2.5 GB against
a 495 MB input. So the engine returns **the cohort offsets and the cumulative axis**, and the
distribution is a derived view over whichever times are asked for — including all of them. The
dense case is expensive rather than unavailable, which keeps requirements' primary output primary.

| output | shape | notes |
| --- | --- | --- |
| stage index | dense over time | meaningful for one cohort; §12.2 covers how it says "unknown" |
| crossing time per boundary | reduced over time | the phenology question people actually ask |
| weighted stage distribution | derived, at whichever times are asked for | requirements' primary output |

### 7.2 Crossing times have three answers, not two

"Never crossed", "crossed on this date" and "cannot say" are different. The first consumer learned
the first distinction and wrote it down: *this stage does not occur here this year* is not *it
occurs in December*, and a rule that fires on the second is wrong. §5.6 adds the third: a cell
whose input was absent has not failed to cross, it is unknown.

Use a missing date for "never", since that is what it means, and a distinct answer for "unknown".
No sentinel integer, and never the final day standing in for anything.

**The output always carries a boundary dimension**, even when one boundary was asked for. Never
let the shape of an answer depend on how many things were requested, because the single-item
branch is the one nobody exercises.

### 7.3 The output contract, in code

Descriptive metadata is **constructed, never inherited** (§9.1). Source provenance is carried only
if the caller asks (§9.2).

| output | what it is | `units` | also carries |
| --- | --- | --- | --- |
| daily degree days | a temperature excess over one day | §12.3 | method, base, base units, upper, cutoff |
| accumulated degree days | the same, summed | the same as daily — summing does not change what the numbers are | plus the accumulation start |
| stage index | which stage a cell is in | none; a category, not a measurement | the stage names, and what any reserved value means |
| weighted distribution | a fraction of the population | `"1"` | the stage each entry refers to |
| crossing time | a date | none; a date carries its own | the boundary each entry refers to |

Every output also carries the package version, the caller's `input_id` verbatim, and the time span
and day count of the input.

**A stage index carries names rather than units.** It is a category wearing an integer, and the
conventions have a mechanism for exactly that — the values the array can take and what each one
means. That makes the array self-describing, so a reader can tell that a 2 means the second instar
without holding the parameter set alongside, and it gives any reserved "unknown" value a
documented home rather than folklore.

**A distribution carries its stage names as a coordinate.** The fractions are meaningless without
them, and a bare integer axis forces the caller to keep the ladder beside the array, which is the
kind of pairing that comes apart.

---

## 8. The two parameter objects

One holds what turns weather into development — base temperature, upper threshold, method, cutoff,
biofix rule. The other holds what turns development into life stages — the per-stage requirements,
the event thresholds, and a citation.

**Two rather than one, because they change for different reasons.** The first consumer separates
them deliberately: its trend model is fit against temperature rather than degree days precisely so
that re-tuning phenology cannot silently invalidate it. Merging them here would ask that
application to undo a decision it made on purpose.

**Bound, because the numbers are not independent.** Event thresholds mean nothing apart from the
base temperature, method and cutoff that produced them. Left free, someone accumulates on one base
and compares against a threshold derived on another, and the result looks entirely plausible — an
error already circulating in the secondary literature.

Design decisions this needs:

- **The version identifier is a content hash over the accumulation object's fitted values**, not a
  hand-written string, which drifts the first time somebody edits a threshold without bumping it.
  The stage object records the hash it was derived against.
- **The refusal happens when the stage object is constructed**, since that is the one making the
  claim. It cannot wait until first use: a mismatch found mid-season is found too late.
- **Both objects are frozen**, and fitted values are unreachable except through them, which is
  what makes the citation mean anything.
- **The pairing check is not a units check.** Both can be right about units and still be the wrong
  pair. Two failures, two exception types.
- **Ladder rules from §5.4 are enforced here**: every requirement greater than zero, and one more
  stage name than requirements.

The library defines both types and validates the pairing. **It ships no instances**, and
documentation examples use deliberately generic numbers, because a copy-pasteable parameter set is
a recommendation about an insect in a stranger's field.

---

## 9. Metadata

### 9.1 Construct, never inherit

xarray keeps attributes through arithmetic and reductions, dropping only those the operands
disagree on (A.6). So the danger is not that output metadata is missing — it is that a degree-day
array **inherits `units: "degC"`** and carries a confident, false claim to be a temperature.

The rule is not "overwrite what no longer applies", which describes the output's metadata as the
input's with corrections and fails open: whatever nobody thought to correct survives, still
looking authoritative. The rule is:

- **Anything describing the values** — units, long name, method, thresholds, cutoff, package
  version — is **built from what the operation did**, starting from nothing.
- **Source provenance** is **carried**, under §9.2, and never interpreted.

Two categories, opposite defaults. Nothing is inherited by accident because nothing is inherited
at all.

**The derived unit is sometimes the same as the input's, and that is not an exception.**
Accumulating degree days does not change what the numbers are, so a cumulative array carries the
same units as a daily one — simply what the construction returns. The test asserts each output's
metadata is **right for what was computed**, never that it *differs* from the input's; that second
version would pass a function which set the unit to something wrong, and fail on accumulation.

### 9.2 Carry nothing unless asked, and say what was dropped

The library **names no source's fields**. An earlier sketch listed the attributes to carry, which
was a set of source-prefixed strings inside a library whose non-goals exclude source-specific code
permanently, and which would carry nothing at all from anywhere else.

**The default carries nothing.** Not "carry what the two inputs agree on", which is free and
usually right: an attribute whose value differs between `tmin` and `tmax` cannot describe
something they share, and on real arrays that removes exactly the wrong one. It is still a
heuristic and it fails in both directions — two variables fetched at different moments disagree on
the fetch time, so real provenance is dropped; two inputs agreeing on something untrue of the
output keep it. A default that is usually right is worse than one that is never wrong, because
nobody checks it.

Carrying nothing cannot state a falsehood. What it can do is lose provenance quietly, so:

**Warn, naming the fields and how to keep them**, as a `ProvenanceWarning` — the name the sibling
package already uses, so the pair stays consistent:

```
ProvenanceWarning: 5 attributes on the input were not carried onto the result:
'prism_climate_version', 'prism_day_definition', 'prism_element', 'prism_region',
'prism_resolution'. This library cannot tell which of them stay true of a derived
array, so it carries none unless asked. Pass carry_attrs=[...] with the ones to
keep, or carry_attrs=[] to accept dropping them all and silence this.
```

It names the fields so they can be pasted rather than hunted for, says why so the behaviour reads
as a decision rather than a limitation, and fires only when something was actually dropped.

**"Did not say" and "said none" are different.** Omitting the argument means the caller has not
considered it and gets the warning; passing an empty list means they have, and gets silence. That
is the discipline `pitfalls.md` demands of return values, applied to an argument, and it gives a
caller a way to be quiet that is a recorded decision in their own code rather than a suppressed
warning.

**OPEN (§12.4):** the argument name — not `keep_attrs`, which xarray already uses for something
else — and whether an explicit empty list is silent.

### 9.3 No per-date provenance

Provenance that varies per date arrives as coordinates on the time axis rather than as attributes.
**This library carries none of it.**

Provenance crossing a transformation must be either interpreted, so it can be transformed
correctly, or opaque and unchanged. Per-date coordinates through a reduction over time are
neither: requirements forbids interpreting them, and their meaning shifts anyway. On an input, a
content hash is *this value's* provenance; attached to a crossing date computed from 240 days it
becomes provenance of some of the inputs to that value, which is a different claim the array
cannot make.

The machinery would also be shaped like one particular data source — a prefixing rule and a
variable-naming convention belonging to the sibling package — which requirements excludes
permanently.

**What happens instead.** The caller's own identifier for its inputs is stamped verbatim as
`input_id`, meaning the same thing after a reduction as before. The time span and day count are
recorded, both interpretable and both surviving a reduction. And a caller who wants per-date
provenance beside derived layers **adds those layers to the `Dataset` that already holds the
temperatures** — one set of coordinates shared by every variable, already there, with no code of
ours involved.

**The library does not compute the identifier.** Hashing the values evaluates a chunked input,
destroying the property §4.1 protects; hashing the source's own per-date hashes puts us back into
reading source-specific fields; hashing shape and time span alone is weaker than it looks, and a
weak identifier presented as a strong one is the failure `pitfalls.md` names. The caller knows
what identifies its inputs and supplies it.

### 9.4 What is read on the way in

Two attributes must be present and are read: `units`, because a sum computed on Fahrenheit is a
different number, and the day definition, because a sum accumulated over days ending at 12Z and
one over local midnight are different numbers with nothing in the array to tell them apart.
Missing, or disagreeing between the two inputs, either one **raises**. Accept the conventional
spellings case-insensitively. The day-definition value is opaque: compare the two inputs for
equality and require it present, but never parse it.

Everything else that arrives is neither read nor required. Three of the sibling package's
provenance fields are **omitted** when its metadata service is unreachable at fetch time, so the
absence of pass-through provenance can never make an array unusable.

**OPEN (§12.5): the day-definition attribute name.** The sibling package stamps
`prism_day_definition` and has deliberately not renamed it. Reading a source-prefixed name for a
field requirements calls generic is source-specific code. The recommendation is to read a neutral
`day_definition` when present and fall back to the prefixed name as a documented temporary bridge,
with the neutral name added next door.

---

## 10. Testing strategy

This section is the strategy and the fixtures. **The detailed list of tests for a module is a
conversation held when that module is built** — the primary review gate in `CLAUDE.md`.

### 10.1 Two independent kinds, labelled for what they are

**Property-based invariants**, depending on no reference implementation: monotonicity in
temperature, zero below the base, agreement between methods where they must agree, missing-value
propagation, the zero-amplitude and `arcsin` boundary cases, the cutoff orderings, and — for the
engine — that weights sum to one and that one cohort at zero reproduces a bare accumulator.

Constrain the search space to physically plausible values, or the generator will produce
subnormals and infinities and the tolerance-based invariants will fail for reasons having nothing
to do with degree days. **Never loosen a tolerance to make a property test pass**: a widened
tolerance has usually destroyed the test's ability to detect the bug it just found.

**External reference values**, as cited fixtures, each recording its source, the parameters it was
produced under, and the date it was read. A value produced by this library and then frozen is a
regression test wearing a test's clothes — useful, and verifying nothing about correctness. Both
kinds are labelled for which they are.

**Reference values are never manufactured.** If a published value cannot be located the test stays
unwritten and the gap is recorded.

### 10.2 The input-form matrix

Every public function is exercised over four input forms, because each catches something the
others cannot:

| form | type preserved | still unevaluated | metadata |
| --- | --- | --- | --- |
| plain array | assert | — | — |
| chunked array | assert | assert | — |
| labelled over plain | assert | — | assert |
| labelled over chunked | assert | assert | assert |

**The risk lives in the combinations, not the types.** `np.clip` stays unevaluated on a bare
chunked array and evaluates under a labelled one — neither component alone shows it.

**A fifth assertion runs across the forms**: all four produce equal values on the same input, and
**the shared fixture contains a missing value**. That single assertion is worth more than the four
above together, because it catches divergence nobody predicted — it already catches the
cumulative-sum default of §6.1 without anyone having to know about it.

This is one fixture parametrised over the public surface, and the enumeration should come from the
public namespace rather than a hand-kept list, so a new entry point cannot forget to join.

### 10.3 A naive stepping loop is kept deliberately

A day-by-day loop — the literal reading of requirements — lives in the test suite to be compared
against. That is a design decision rather than a test detail: it means maintaining a second
implementation of the same arithmetic on purpose, which §5.1's rule otherwise forbids. The
exemption is that it is never shipped, never called by anything but the tests, and its whole job is
to disagree if the fast form drifts.

It has been checked against the engine over 4,000 randomised trials, including values landing
exactly on boundaries. Both implementations are ours, so this shows they agree, not that either is
right.

### 10.4 What cannot be established

**No external reference exists for multi-cohort behaviour.** DDRP publishes cohort parameters but
not the per-cell outputs that would let anyone reproduce a result. So validation against published
values happens **at one cohort**, and multi-cohort behaviour is established by internal consistency
alone.

**The cohort path will ship without a user.** The first consumer is served by a single cohort at
zero banked age. Tests check behaviour against our understanding of it; they cannot show the
interface is one anybody wants, so the cohort entry point stays explicitly unsettled and its
documentation says so.

### 10.5 What stays out of the suite

Anything measuring performance. A timing assertion fails on somebody else's machine and teaches
nothing. The memory and speed figures in Appendix A are measurements taken once, not tests.

---

## 11. Build order

1. `_kernels` and `_cutoffs` for the simple average, with the property tests and the input-form
   matrix. This settles the shape before six methods depend on it.
2. The primary-source reading that unblocks the cutoffs, the sine and triangle forms, and
   Baskerville-Emin (requirements §9). Nothing further in `_kernels` proceeds without it.
3. The remaining methods.
4. `_params`, with the pairing check and the ladder rules.
5. `_engine`: accumulation, then the ladder, then cohorts, then crossings — with the naive loop
   written first, as the thing to compare against.
6. `_labeled`, last, because it is the only layer that cannot be written without knowing exactly
   what the others return.

The daily calculation and the engine ship in one release. They are not split, so a change that
finishes one half and not the other is not shippable on its own.

---

## 12. Open decisions

Named so silence is not mistaken for a decision. Each is marked **OPEN** where it appears above.

1. **Boundary comparison: strict or inclusive** (§5.4). Requirements and the first consumer's code
   disagree today, and no test can settle it.
2. **How the stage output says "unknown"** (§7.3). The repair in §5.6 produces a floating-point
   array; an integer output needs a reserved value, and a stage index is never negative, so a
   negative value is available at no cost. Also blocks one engine test.
3. **The units string for degree days** (§7.3). A degree day is a temperature difference times a
   time, and Celsius has an origin, so the obvious spelling is formally ambiguous and unit
   libraries reject it. Candidates: the kelvin form, the ambiguous-but-readable form, or an openly
   informal one with the base and its unit in neighbouring attributes.
4. **The carried-attribute argument name, and whether an explicit empty list is silent** (§9.2).
5. **The day-definition attribute name** (§9.4). Needs the sibling package's maintainer.
6. **Whether shipping the cohort path with no user is acceptable**, and what its documentation
   should say about the confidence behind it (§10.4).
7. **Whether the supported xarray floor still describes what is tested.** The attribute behaviour
   in A.6 changed at some point inside the supported range. Either test the floor in the version
   matrix, or raise it to a version whose behaviour has been checked.

Also still undesigned, deliberately: the concrete argument names and their ordering, which should
be fixed once a real consumer has called the library.

---

## Appendix A — measurements behind the rules

Each of these justifies a rule that looks arbitrary without it. Measured on xarray 2026.7.0, dask
2026.8.0, numpy 2.5.2 — which is what §12.7 is about.

### A.1 `np.clip` on a chunked labelled array

`isinstance(np.clip, np.ufunc)` is `False`; so is `np.where`. `np.maximum`, `np.minimum`,
`np.arcsin` and `np.sqrt` are `True`.

| expression | result | attributes |
| --- | --- | --- |
| `np.clip(x, lo, hi)` | labelled array wrapping a **plain** array — evaluated | **all dropped** |
| `np.minimum(np.maximum(x, lo), hi)` | labelled array wrapping a chunked array | kept |
| `x.clip(lo, hi)` | labelled array wrapping a chunked array | kept |
| `np.where(cond, x, y)` | a bare plain array — labels gone too | gone |
| `np.arcsin(x)` | labelled array wrapping a chunked array | kept |

On a bare chunked array with no labels, `np.clip` stays unevaluated. Only the combination fails,
and the combination is what a consumer uses — so a test over chunked arrays alone would pass.

### A.2 Degree days from monthly rather than daily temperatures

Thirty days, base 10, the month's mean varied:

| month's mean | sum of daily | from monthly means | error |
| --- | --- | --- | --- |
| 9 | 61.1 | 0.0 | −100% |
| 10 | 79.9 | 8.3 | −90% |
| 12 | 121.4 | 88.5 | −27% |
| 16 | 219.0 | 209.3 | −4% |
| 24 | 449.4 | 449.4 | −0% |

### A.3 The cumulative sum's default treatment of missing values

```
input                        [1, 2, missing, 4, 5]
  labelled, as it comes   -> [1, 3, 3, 7, 12]        missing treated as zero
  labelled, propagating   -> [1, 3, missing, missing, missing]
  plain array             -> [1, 3, missing, missing, missing]
```

### A.4 Moving the boundaries rather than the data

Five cohorts over one cumulative array: moving the data allocates five copies of it, moving the
boundaries allocates none, for identical answers. The two spellings agreed on 200,000 randomly
generated exact-boundary landings.

### A.5 Chunked single-precision accumulation is not reproducible

365 single-precision daily values, cumulative:

| chunk size along time | total |
| --- | --- |
| whole | 5837.5825 (matches the plain-array result exactly) |
| 128 days | 5837.5830 |
| 32 days | 5837.5840 |

In double precision every chunk size agrees exactly.

### A.6 Attributes through arithmetic and reductions

| operation | result |
| --- | --- |
| `a + b`, attributes agree | kept |
| `a + b`, one attribute differs | the agreeing ones kept, the differing one **silently dropped** |
| `a * 2`, `np.arcsin(a)`, `a.cumsum("time")` | kept |
| `a.sum()`, `a.argmax("time")` | kept |

A reduction along time drops the coordinates indexed along time and keeps the others.

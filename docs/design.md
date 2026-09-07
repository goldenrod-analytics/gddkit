# gddkit — Design

**Status:** Written against decisions taken in review between 2026-09-02 and 2026-09-04. The
daily calculation, the engine, accumulation, the output contract and the error taxonomy are
settled, and no decision in this document is open.

What remains before code is written is reading, not deciding: the published forms of the sine and
triangle methods, whether Baskerville-Emin is the single sine method under another name, and
reference values with citations (requirements §9). Those are read when the code that uses them is
written, so that what is read is what is typed.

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
  daily_gdd(...)  accumulate(...)  stages(...)              ← public API (__init__)
  crossings(...)  event_crossings(...)  resolve_biofix(...)
        │
        ▼
  route on input type ─── labelled? ──yes──▶ _labeled: read units and day definition,
        │                                              refuse a bad time axis, turn a
        │  no                                          calendar date into a position
        │                                                          │
        │  ◀───────────────────────────────────────────────────────┘  both paths continue
        ▼
  _params / _cohorts / _cutoffs: each type checks itself on construction
        │
        ▼
  _kernels   per-day degree days, composed only of universal functions   [pure]
  _cutoffs   what happens above the upper threshold                      [pure]
  _biofix    what a biofix rule means, and where it lands                [pure]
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
| `_biofix` | pure | the biofix rule types, and resolving one to a position |
| `_cohorts` | pure | cohort state, and building it from a distribution |
| `_labeled` | labelled | attributes, coordinates, the time axis; no arithmetic |
| `_errors` | pure | the exception hierarchy and the warnings, imported by everything |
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
supplied by the caller on both paths.

**Corrected 2026-09-07.** This used to say `_labeled` derived it on the labelled path. It
never did, and the getting-started guide correctly said the caller passes it, so the two
documents contradicted each other. Deriving it is one shift along time and would be easy;
the reason not to is that it would make the two input paths behave differently, and a
caller who forgot it on a plain array would get an error while the same mistake on a
labelled one silently succeeded. The guide now shows the shift.

**Composed only of universal functions** — the arithmetic operators, `maximum`, `minimum`,
`arcsin`, `sqrt` — with no Python branching on array values and no indexing that assumes a plain
array. That is the whole mechanism behind supporting three input types with one implementation
(§4.1).

**What it does not do.** It does not know what an attribute is, never looks at a date, and
decides nothing about missing values beyond letting them propagate.

**How it is tested.** Property-based invariants, the four-form input matrix (§11.2), and
published reference values where they exist.

### `_cutoffs.py` — above the upper threshold (pure)

**Job.** Apply `None`, `"horizontal"` or `"vertical"` to a day's value.

**What it does not do.** It does not infer a cutoff from the presence of an upper threshold.
`cutoff` is a parameter of its own, and `None` requires `upper is None`. It does not implement
the intermediate cutoff, which requirements defers.

**Unblocked 2026-09-04.** The definitions were read from UC IPM and are recorded in requirements
§3.2. That reading was also asked to confirm no method-and-cutoff pair can produce a negative
daily value, and to raise it rather than floor it quietly if one could. **One could**: the
intermediate cutoff subtracts the heat above the upper threshold *twice*, so a day whose mean
exceeds `2 × upper − lower` comes out negative. It is raised, and requirements' answer was to
defer that cutoff rather than alter a published method or give up §4.5.

### `_engine.py` — accumulation, ladder, cohorts, crossings (pure)

**Job.** Sum daily values along time, place each cohort on the stage ladder, and find the first
day each boundary is crossed.

**What it does not do.** It does not step day by day (§5.1), hold per-cohort state, know a
calendar date, or change a cohort's weight.

**How it is tested.** Against a deliberately naive stepping loop kept in the test suite (§11.4),
plus properties that hold for any input.

### `_params.py` — the two parameter objects (pure)

**Job.** Define the accumulation parameters and the stage parameters, validate each, and refuse
a mismatched pair (§8).

### `_biofix.py` — the biofix rule (pure)

**Job.** Define the rule kinds, validate them, and turn a resolved position into the form
accumulation takes (§6.6).

**What it does not do.** It touches no values, reads no dates, and cannot reach the kernels. A
calendar date becomes a position in `_labeled`, which owns the time axis; what arrives here is
already a position.

**How it is tested.** Each rule kind resolved against a known axis, and the two refusals — a rule
needing an observation that was not supplied, and a position outside the axis.

### `_cohorts.py` — cohort state, and building it from a distribution (pure)

**Job.** Hold a cohort's stage, banked age and weight; check a set of them against the ladder; and
turn a described distribution of emergence times or banked ages into weighted cohorts.

**What it does not do.** It computes no degree days and holds no per-cohort code path. A cohort
collapses to one offset on the ladder, which is what lets one cohort and fifty run the same code.

**There is no `_validate.py`, and this document described one until 2026-09-07.** The plan was a
single module for argument, pairing and cohort-state checking. What was built validates each thing
where its type lives instead: `_params` checks the two parameter objects and the binding between
them, `_cohorts` checks cohort state against the ladder, and `_cutoffs` checks the method and the
cutoff against each other. That is the better shape — a check sitting next to the type it
constrains cannot be forgotten when the type gains a field — but the document went on describing
the module that was never built.

### `_errors.py` — the exception hierarchy (pure)

**Job.** Hold the exception hierarchy and the warnings, and nothing else (§10). It imports
nothing of ours, so every other module can import it without a cycle.

**What it does not do.** It raises nothing itself, and it holds no logic deciding which error
applies — that belongs where the failure is detected, next to what it saw.

### `_labeled.py` — everything label-specific

**Job.** On the way in: read and validate `units` and the day definition, refuse a time axis that
is not consecutive daily dates, and turn a calendar date into a position on that axis — which is
what resolving a biofix needs and what a plain array cannot offer, having no dates (§6.6). On the
way out: build the output's metadata from scratch and attach whatever the caller asked to carry.

**What it does not do.** No arithmetic, and it never re-implements or wraps a kernel.

Where xarray is imported at all, import it as `import xarray`, not `as xr`, so a reader cannot
mistake library code for the conventional alias in a consumer's script. This module does not
currently import it: reading attributes, dimension names and coordinates needs no reference to the
type. The import lives in `_engine`, inside the two helpers that assemble an axis the input did not
have, which is the one place a labelled object has to be constructed rather than operated on.

---

## 3. The public surface

Seven entry points, each returning the type it was given.

```python
daily_gdd(tmin, tmax, *, accumulation, tmin_next=None, carry_attrs=None, input_id=None)
accumulate(daily, *, accumulation, start=None, carry_attrs=None, input_id=None)
stage_index(cumulative_gdd, *, stage_params, cohorts=None, carry_attrs=None, input_id=None)
stage_distribution(cumulative_gdd, *, stage_params, cohorts=None, carry_attrs=None, input_id=None)
crossings(cumulative_gdd, *, stage_params, cohorts=None, carry_attrs=None, input_id=None)
event_crossings(cumulative_gdd, *, stage_params, cohorts=None, carry_attrs=None, input_id=None)
resolve_biofix(accumulation, *, time, observed=None)
phenology(tmin, tmax, *, accumulation, stage_params, start=None, carry_attrs=None, input_id=None)
```

**`stages` became `stage_index` and `stage_distribution`, and there are eight entry points
rather than seven.** Corrected 2026-09-07. This list named one function while the output table
in the section on what is dense and what is derived named two outputs, and the gap between them
confused a reader in review — and then confused the writer, who used `stages()` in one place and
the two names in another as though they were interchangeable. They are not: one answers "which
stage is this cell in", which is meaningful for a single cohort, and the other answers "what
fraction of the population is in each stage", which is the primary output. Naming each for what
it returns removes the question.

**The argument names also changed**, settled against the first consumer's own vocabulary rather
than left open until it had called the library. Both parameter objects arriving as `params` said
nothing about which of the two a call wanted, and passing the wrong one would have failed deep
rather than at the call site.

**`accumulate` takes the accumulation parameters, and would need them with no biofix in the
design at all.** The output contract has an accumulated array carrying the method, the base, the
thresholds and the cutoff (§7.4). With nothing passed, the only place those could come from is the
daily array's own attributes — which is inheriting, and the metadata rule forbids exactly that
(§9.1). The signature was wrong before the biofix work and is corrected here on its own merits.

**`resolve_biofix` returns a position, and the type follows the input.** A labelled time axis
gives back a position, and so does every other path.

**Corrected 2026-09-07: it always returns an index, and a plain array is refused.** The
sentence here used to promise a date on the labelled path. A position is what
`accumulate(start=...)` takes, so returning a date would make every caller convert one back
for no gain. And a plain array cannot be resolved against at all — a calendar date has
nothing to match when the axis holds integers — so that path raises rather than, as it did,
reaching for `.dims` on a numpy array and failing with an untyped `AttributeError`.
That is the rule every other entry point follows, and it falls on the seam the whole library is
built along: the arithmetic of a rule knows nothing about labels, and only turning a date into a
position needs them (§6.6).

**`phenology` is the plain entry point requirements §4.5 asks for, and it computes nothing of its
own.** It takes temperatures and parameters, mentions no cohorts, and returns stages — the shape a
caller with one published model expects. Inside, it calls `daily_gdd`, then `accumulate`, then
`stages`, in that order, and does nothing else. **Arithmetic in it would be the second code path
§5.1 forbids**, arriving because a convenience function looked harmless.

It is a convenience rather than the primary shape, and its documentation says which: a caller who
wants more than one answer from a season should run the steps and keep the cumulative array,
because `phenology` discards it and a second question would recompute everything. One call for one
question, three for several. Both resolve their argument to a list
of named positions on the development axis and hand it to the same engine reduction; a stage
boundary and an event threshold are the same kind of thing to the code that finds them. They are
separate functions because the two answers carry different guarantees — see §7.3 — not because
they are computed differently.

The caller reaches both through the same prefix, `daily_gdd` then `accumulate`, so that work
happens once and the caller holds the cumulative array before either is called. What repeats is
the reduction over time. Both are linear in the input and neither has been measured, so the claim
is that the prefix is shared, not that the remainder is cheap. A caller who wants both from a chunked input
should evaluate the cumulative array once first; the note on chunking (§6.5) is where that advice
lives, and this library still never rechunks on anyone's behalf.

**One public function per job, with no unchecked variant beside it.** The tempting extra is a
second entry point for callers who have plain arrays and no labels to validate. It would accept a
labelled array too, because the arithmetic underneath does not care what it is given, and it would
return the right shape and the right dtype — having checked no units, since that check lives only
on the labelled path, and constructed no metadata, so the answer inherits `units: "degC"` and
claims to be a temperature (§9.1). A wrong number that looks entirely correct, found when somebody
questions a predicted date rather than when the call was made.

So there is one function per job and it routes on what it was given. A caller who wants the
arithmetic without the checks reaches into `_kernels` and owns the consequences (§1).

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

**`time` is the only input dimension this library names, and it is found by that name.** Until
2026-09-07 this was true of the design and false of the code, which read `dims[0]` throughout and
named `time` nowhere. A grid held as `(y, x, time)` — the ordering half of all gridded products
use, and what any `transpose` or `stack` produces — was refused with a message about the time axis
not being in ascending order, which was a statement about the `y` coordinate. A plain array laid
out `(cell, time)` accumulated across cells and said nothing at all.

The labelled layer now finds the dimension by name and puts it first before anything else runs, so
the layers below keep their positional assumption and are right about it. A labelled array with no
dimension named `time` is refused, naming the dimensions it does have. A plain array cannot be
helped — there is nothing to consult — so the warning that already fires there says that the first
axis must be time.

Every other dimension is carried through
untouched: the arithmetic is elementwise, so a dimension comes out with the shape it went in with,
and no code here mentions `y`, `x`, `point` or `member` or asks how many of them there are. A grid,
one point, fifty points and an ensemble take the same path, because nothing was written that could
tell them apart.

`time` is named only where an operation genuinely runs along it — the cumulative sum (§6.1), the
check that the dates are consecutive and daily (§6.3), the reduction that finds a crossing (§4.2),
and the following day's minimum that the double-curve methods read (§4.3).

That is worth stating as a rule because `pitfalls.md` predicts the opposite failure and is right
to. The sibling package returns one shape for a single extracted point and another for several, so
a consumer that branches on how many points it happened to ask for is a branch waiting to be
written, landing in the path nobody exercises. Naming only `time` means it never gets written here.

**The dimensions this library adds are its own to name.** An output may carry a boundary, stage or
cohort axis that no input had (§7), and those are named here because this library created them.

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
well. So the check clears the easy cases and the test in §11.2 answers for everything else.

### 4.2 `apply_ufunc` is the wrong tool for the per-day methods

It exists to bridge functions that are not already array-generic — ones needing raw arrays, core
dimensions, or parallel evaluation. An elementwise composition has none of those properties, so
using it buys nothing and costs a second code path plus a hand-maintained output dtype.

It **is** correct for an operation with a genuine core dimension. Crossing detection is a
reduction over time. Crossing detection is **not** such a case: `(cumulative >= boundary).argmax("time")`
and `.idxmax("time")` are native, stay chunked, and keep their attributes, and the appendix measures
`argmax` itself (A.6). Use the native reduction and post-process the never-crossed cell, which
`argmax` reports as position zero (§7.2). Reaching for the wrapper here would buy the second code
path this section exists to refuse.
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
and the elementwise substitute is excluded by §4.1. Outside `[-1, 1]` `arcsin` is undefined and returns a missing value, so it is the *clipped
argument* that saturates at the two ends, and
those two saturation values are exactly the entirely-above and entirely-below answers. One
expression covers all three, composed only of universal functions, allocating no mask.

**Zero amplitude.** When `tmax == tmin` the divisor vanishes, which happens at flat and
fill-valued cells. Guard the divisor and fall through to the simple-average result, which is the
correct limit.

**Neither guard may move into validation.** Identifying which cells are degenerate produces a
mask, and applying different treatment per cell is the construct §4.1 excludes — so guarding at
the entry point does not remove the problem, it relocates it somewhere the loss is harder to see.
The realistic future failure is someone tidying the kernels, moving the guards into a shared validation module,
every test still passing on plain arrays, and chunked evaluation breaking quietly. This is also
why warnings are never suppressed: there is no other place to fix them.

### 4.5 Daily values are never negative

A day's degree days have a lower bound of zero, so an accumulated total never decreases. The
reason is biological rather than numerical: an insect does not undevelop, so a model whose
accumulated physiological age can fall is modelling something that does not happen.

**True for everything the first release ships, and that took a source reading to establish.**
The intermediate cutoff subtracts the heat above the upper threshold twice, which goes negative
once a day's mean exceeds `2 × upper − lower` — 60 °C for a wide thermal window, but 35 °C for a
narrow one, which is an ordinary summer day. Requirements defers that cutoff for exactly this
reason (§3.2), so horizontal and vertical are what ship and both are floored at zero by
construction. Should the intermediate cutoff ever arrive, the two consequences below stop holding
and the crossing logic is a redesign, not a parameter change — `future-work.md` says so.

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
boundary is nearly the same question as asking whether `total` has passed `boundary − offset`,
and the second never copies the cumulative array. The first allocates one copy per cohort, which
at production extent is a memory fault rather than an inefficiency (A.4).

**Nearly, not exactly, and the difference is a decision rather than a detail.** Floating-point
addition does not distribute over the comparison: `offset + total >= boundary` and
`total >= boundary − offset` disagree for totals within a few units in the last place of a
boundary, in *both* directions, because each spelling rounds at a different point (A.4). The
disagreement moves a cell's crossing by one day, and the engine has no way to prefer either
answer — both are the correct rounding of a different expression, and the exact one is
representable in neither.

**What the library promises, settled 2026-09-03: a crossing may fall one day either side of where
infinite precision would put it, when a cell's total lands within a few units in the last place of
a boundary.** No tolerance is set, and that is the decision rather than an omission. A tolerance
would have to be justified now, because §11.1 forbids loosening one later, and any value chosen
would be a numerical artifact dressed as a biological threshold — there is no observation of an
insect that turns on a billionth of a degree day. The weather driving this is precise to a tenth
of a degree at best, so the disagreement sits far below the noise floor of the input. Callers
comparing two runs of the same season should expect a cell to differ occasionally, and that is
what this paragraph exists to tell them.

**The caller never sees that optimisation.** A stage boundary is a fixed biological quantity, and
the way a caller thinks about it — *has this cohort's accumulated heat plus its offset passed
150?* — is the correct way to think about it. The library takes **one stage ladder**, never a
per-cohort variant of it: asking a caller for shifted copies would expose an optimisation as a
modelling concept and break the property that a parameter set is what a citation attaches to.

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

**Turning a stage and a banked age into a single offset loses nothing while a cohort is partway
through its stage.** A cohort sitting exactly on a boundary is the exception: a banked age equal to
stage 2's own requirement puts it at the same offset as a fresh arrival in stage 3, and after the
conversion nothing can tell the two apart — both read as stage 3. So a caller who supplies a banked
age at or beyond its own stage's requirement is **refused at construction** rather than silently
renormalised.
Requirements permits such a state, and quietly moving somebody's field observation to a different
stage is the kind of thing discovered a season later.

It handles the case that drove the architecture: cohorts differing in *which stage they are in*,
not only in age within one stage. A cohort that overwintered as a larva rather than an egg is one
with a larger offset, and nothing special is needed.

### 5.4 Ladder rules

**One more stage name than there are requirements.** N requirements cut the axis into N+1
intervals, so N+1 names leaves every reachable position named and the weights summing to one. The
last stage absorbs — no heat takes a cohort out of it — and the alternative, a requirement for the
final stage, existed only to wrap round into a next generation, which §5.5 removes the need for.

**The extra name goes at the front as often as the back, and that is the part callers get wrong.**
The *first* name covers from the accumulation origin to the first boundary. Published models name
that span when their first threshold happens to fall at a stage boundary, and leave it implicit
when it does not — so a caller transcribing a table will supply one name too few and will guess
the missing one belongs on the end.

A published alfalfa weevil model gives six requirements — egg 300, four instars at 71, 67, 66 and
91, pupa 219 — accumulating from 1 January on a base of 48 °F. Those become boundaries at 300,
371, 438, 504, 595 and 814, and seven names: the six from the table plus one for after pupation.
Here the leading span is the egg stage, exactly as published.

Now take a caller who only models larvae and supplies the four instar requirements. Their first
interval is not the first instar — it runs from the biofix to first hatch, and they have to call it
something. DDRP faces the same thing and always names it, sometimes by subtraction: one of its
parameter files derives an overwintering requirement as a published flight threshold of 275 minus
the 128 it already models. **The error raised for a count mismatch says which end is missing and
why**, because "one more name than requirements" does not tell a reader that the first name is the
one they forgot.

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

**A cohort exactly on a boundary has crossed it.** The comparison is `>=`, settled 2026-09-03 by
reading DDRP rather than by choosing: it compares `DDaccum >= ls_dd` in both published versions,
while the comment heading that whole block says "is accumulation > Lifestage requirement"
(`DDRP_v3_funcs.R:657`, twenty-three lines above, with four further comparisons between). The
strict-against-inclusive disagreement this repository had between its requirements and its first
consumer exists inside the reference implementation too, in adjacent lines, and the published paper
never states the condition at all. So the strict reading was loose English rather than a convention
anybody settled. Requirements §4.3 carries the decision and the rest of the reasoning.

**DDRP advances at most one stage per day**, because its `progress` term is zero or one. Ours can
advance several and warns instead. That is a real difference rather than a bug in either: theirs
falls out of stepping day by day, and a cell with a short stage and a hot day catches up later.
Expect the two to diverge on a ladder finer than the daily resolution of the weather, and do not
read that divergence as our error when comparing against published DDRP output.

### 5.5 Several generations are several sets of stages

A caller with a multivoltine species lists the later generations' stages in the ladder, in order,
with whatever names and requirements each has. The library needs no new concept, the output keeps
its shape, each generation may differ, and the model stops where the caller said it stops.

Making the ladder cycle is **declined**, with the reasoning in `future-work.md`. The short
version: the arithmetic is nearly free, which is why it will be proposed again, and the objections
are that it would have this library assert that a life cycle repeats, force every generation to be
identical, and add a generation axis to every answer.

**One sentence in the ladder parameter's own documentation is the whole discoverability
mechanism:**
this library advances a population through a sequence of stages and does not know that a life
cycle repeats. A run-time warning was considered and rejected — a species with one generation a
year correctly sits in its final stage for months, so the warning would be wrong on nearly every
run that matters, and would be filtered out before the one time it was right.

### 5.6 Missing values through the engine

A missing value propagates through arithmetic and **stops at the ladder**, because the ladder asks
a question rather than computing something. A missing value compares false against every boundary,
and reversing the comparison does not help: `missing >= 150` is false, and so is `missing < 150`.
For a real number exactly one of those is true, so a false here does not mean "below the
boundary" — it means "no answer". A boolean cannot carry that distinction, so counting boundaries
passed returns zero, a perfectly valid stage index, and the cell arrives as the first stage. A
masked cell is reported as the first life stage, confidently.

The repair stays inside the universal-function rule:

```python
stage = sum((total >= b).astype(float) for b in boundaries) + (total - total)
#   totals    [5.0, missing, 35.0]
#   naive     [0,   0,       3]        ← absent became the first stage
#   repaired  [0.0, missing, 3.0]      ← absent stays absent
```

`total - total` is zero wherever the total is a real number and missing wherever it is not, so
adding it leaves every real answer alone and turns each masked cell back into a missing value.
Arithmetic is the only kind of operation that carries a missing value through, and the comparison
above discarded it by returning a boolean. `np.where` would do the same job and is excluded by
§4.1.

**Both stage outputs use this same spelling, and for a while only one of them did.** The weighted
distribution multiplied each share by whether the cell was known, which sends an absent cell to
zero rather than to missing — and zero is a number a caller will believe. On a gridded product it
is also the ordinary state of most of the array, since every cell outside the domain is absent, so
"do the weights sum to one" answered False for the sea. Corrected 2026-09-07. A test now asserts
that the distribution and the stage index agree about which days have no answer, because two
spellings of one repair is how they drifted apart in the first place.

**The cell comes back missing, not held at its last known stage.** Carrying a stage forward would
be a fill, which requirements refuses, and it would keep asserting a stage for months on the
strength of no data.

**This is a NumPy problem rather than a phenology problem, which is why a reader coming from DDRP
will not expect it.** R's missing value propagates through a comparison — `NA >= x` is `NA`, not
`FALSE` — so DDRP gets this behaviour from the language and has no repair to notice. Anyone who
reads that code and concludes the term above is unnecessary has read a true fact about a different
language.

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
and in double precision the difference shrinks by about seven orders of magnitude without
vanishing (A.5). A stage boundary landing within a rounding error of a cell's total can still flip
on a rechunk, so this reduces the exposure rather than removing it; in single precision it would
otherwise flip — and a rechunk is not even a change to this
library, while the release policy says a change that moves numbers is never a patch.

### 6.3 Gaps are refused; filling belongs to the caller

Repairing a weather record is neither this library's job nor the fetching library's. It belongs to
the application that consumes both, because how much absence is tolerable is a property of what
the answer will be used for. So there is no gap policy and no argument — there is a check, and
input that fails it is refused.

**Check the time axis; propagate the values.** The two halves have very different costs and only
one needs paying.

*The time axis* is checked wherever there is one: consecutive daily dates, in order, none
duplicated, none skipped. It reads a few hundred dates and never the grid, so a chunked input stays
unevaluated. This is the only gap that needs finding in advance, because nothing is missing from
the values to give it away — a skipped week simply accumulates as though the days were consecutive.

**"Wherever there is one" is a correction, made 2026-09-07. This said "checked always", and that
cannot be true.** A plain array carries no dates. Given `array([2.0, 3.0, 5.0])` there is no way to
tell three consecutive days from days 1, 2 and 47, so on the unlabelled path there is nothing to
check and no amount of care makes one possible.

So the protection is asymmetric and permanently so: **a labelled input is checked and a plain one
cannot be.** That is not a gap to be closed later, it is a property of what the two inputs carry.
What it means for a caller is that passing plain arrays trades the check away, and they take on
guaranteeing the input is consecutive daily days themselves.

**Because it cannot be checked, it is warned about instead** (`UncheckedTimeAxisWarning`, raised
where accumulation begins). A warning is the weakest of the three responses this library uses and
it is the strongest available here: refusing plain arrays would contradict the requirement that
one computation serves every supported input type, and saying nothing would leave the difference
between the two paths invisible at exactly the point where it changes a number.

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

**What each kind of rule needs.** A fixed calendar date needs only the time axis, so it resolves
with nothing else supplied. An observed event needs the caller to hand over the observation, and
the resolver refuses when one is required and absent. Completion of a preceding stage mostly
dissolves: under one base temperature and one ladder laid end to end it is a boundary the cohort
crosses rather than a new anchor, because the heat before it is exactly what carried the cohort
there. It stays a real anchor only when the preceding stage is not in the ladder at all, and then
the caller runs the engine once and hands a crossing date back in as the biofix of a second run.
That is composition a caller can already do, so the resolver takes such a value rather than
computing it.

**Why a stage would be absent from the ladder that anchors it**, which this section used to leave
unsaid and which nobody could reconstruct from it: the two runs are under **different base
temperatures**. Note before reading on that this composition works at a single point only — a first
run yields a crossing date per cell and `accumulate` takes one start for the whole array — so it is
a narrow escape hatch rather than per-stage base temperatures, which remain unimplemented. A parameter set carries one base, so a species whose early stage develops on a
different threshold from its later ones is two parameter sets rather than one, and the first run's
stage belongs to the first ladder. Requirements §5 carries the full argument, including why the
handoff being a date rather than a banked age is what makes it work at all.

That gives the rule a check the other two kinds have no equivalent of. **If the stage a
preceding-stage rule names is present in the ladder it is paired with, construction raises**, since
the design above says that case is a boundary rather than an anchor. Anchoring there as well would
start accumulation after heat the ladder's requirements assume is present, pulling every later date
earlier by the whole of that stage — an error in one direction that nothing downstream would
question. The check lives where the stage parameters are constructed, because that is where the
ladder and the accumulation parameters first meet.

**Accumulation begins at the biofix by starting there, not by zeroing what came before.**
`accumulate` takes a `start` and slices to it internally, so the result begins at the biofix and
the earlier days are absent from the answer. That is the correct reading rather than a
convenience: a day before the season was anchored is not a day on which no heat accumulated, it is
a day the model does not describe. Calling it zero would put a flat run at the head of every
cumulative curve that a reader has to know to ignore, and calling it missing would say the value
could not be computed, which is untrue in a different direction.

**The numbers are identical to the caller slicing the array first**, which is what makes this an
argument worth having rather than a matter of taste. What it adds is a guard: `accumulate` holds
the accumulation parameters, so it can see a biofix rule arrive with no `start` and refuse. Under
caller-side slicing nothing can — a caller who forgets to resolve accumulates from whatever day
their array happens to begin, and that is a wrong answer with nothing about it to notice. No
exception, no missing values, no change of shape, only a predicted date that comes out early.

**A caller who means the whole array says so with a value, not by omission.** `start=None` is the
default, so omitting the argument and passing `None` are the same call and cannot mean different
things — the carried-attribute analogy works only because `None` and `[]` are distinguishable, and
`start` has no second spelling of its own. So the module exports a value meaning *the first day of
the input*, and passing it is the explicit answer. Omitting `start` is not how to ask for
that; it is how the guard knows the caller has not considered it. The discipline is the one the
carried-attribute argument already uses, where leaving an argument out and passing an explicit
"none" are answers to different questions (§9.2).

**One position for the whole array**, not one per cell. A grid anchored by observation would want
a start per cell, and `future-work.md` records why that is deferred: with a per-cell start the
library cannot slice, so it would accumulate from the array's first day and subtract each cell's
total at its own start — arithmetic the engine already does for cohorts — and the subtraction
leaves a negative run before each cell's season. Negative sits below every boundary, so such a
cell reports the first life stage for the weeks before it began, which is §5.6's failure by
another route. What has to be decided there is what a cell reports before its own season starts,
not how to compute it.

**Where the pieces live.** The rule kinds and their validation are a module of their own,
`_biofix`, which touches no values. Turning a calendar date into a position is in `_labeled`,
because that module owns the time axis and already refuses one that is not consecutive daily
dates; a plain array has no dates to turn, only positions. `resolve_biofix` is the public door
(§3), and the resolver still cannot reach the kernels.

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
| stage index | dense over time | meaningful for one cohort; §13.1 covers how it says "unknown" |
| crossing time per boundary | reduced over time | the phenology question people actually ask |
| crossing time per event | reduced over time | the same reduction over a different list of positions |
| weighted stage distribution | derived, at whichever times are asked for | requirements' primary output |

### 7.2 Crossing times have three answers, not two

"Never crossed", "crossed on this date" and "cannot say" are different. The first consumer learned
the first distinction and wrote it down: *this stage does not occur here this year* is not *it
occurs in December*, and a rule that fires on the second is wrong. §5.6 adds the third: a cell
whose input was absent has not failed to cross, it is unknown.

**A crossing is reported as a day number, not a date.** Settled 2026-09-03. The count is days
since the start of accumulation, with **−1 for "never crossed"** and **−2 for "unknown"**, each
meaning recorded in the array beside the day numbers as the stage index records its own (§7.4). A
caller wanting a calendar date adds the count to the accumulation start, which the output already
carries.

**A date array cannot hold three answers.** It has exactly one empty value, and we need two that
are not dates. The alternatives were a date array with a companion boolean mask — two arrays that
must travel together, where losing one leaves the other quietly wrong — or an object array, which
gives up the efficient date type and the laziness with it.

**And a date array does not exist on two of the three input types.** A plain or chunked array
carries no dates at all, so the labelled path would answer in dates and the others in numbers:
same function, two shapes of answer, chosen by input type. Day numbers are the only representation
that is the same on every path, which is the property §4.1 exists to protect.

The count is never a sentinel in the sense `pitfalls.md` warns about: a day number cannot be
negative, so neither reserved value reuses anything the data could produce. **The final day never
stands in for anything.**

**The output always carries a cohort dimension and a boundary dimension**, both of them even at
length one. Never let the shape of an answer depend on how many things were requested, because the
single-item branch is the one nobody exercises.

**The cohort axis was added on 2026-09-07, correcting a bug rather than adding a feature.** Both
crossing functions read `positions(...)[0]` and answered for the first cohort alone, discarding the
rest of the population silently. That line is correct in `stage_index`, where a refusal runs ahead
of it and guarantees there is only one; copied here with nothing ahead of it, it meant "first"
rather than "only". Refusing several cohorts, as `stage_index` does, was considered and rejected:
`stage_index` refuses because a population spread across stages has no single stage, whereas a
crossing day per cohort is perfectly well defined. Refusing would have declined a question the
library can answer.

The rows are in the order the `CohortSet` holds them, and the output carries `cohort_offsets` and
`cohort_weights` in that same order, so the rows can be interpreted without keeping the `CohortSet`
beside the array.

**A boundary a double-curve method never reaches says "never crossed", not "unknown".** Such a
method reads the following day's minimum, so the last day of any series has no successor and its
value is missing by construction; the cumulative sum carries that to the last total. Testing the
whole series for a gap therefore found one every time, and "never crossed" was unreachable for
half the supported methods. The exclusion is structural — the library knows the method, so it knows
exactly one day is undescribable — and deliberately not observational. Ignoring a trailing run of
missing values would also work on the obvious example and would report "this stage does not occur
here" for a season still in progress, which is the error the three answers exist to prevent.

### 7.3 Event crossings are a separate answer, not a separate computation

A stage boundary and an event are the same thing to the engine: a named position, and the first
day a cell's total passed it. They come back as two outputs anyway, because the two carry
different guarantees and merging them would destroy one.

**Stage boundaries are ordered and complete.** They partition the axis, every position falls in
exactly one stage, and the crossing dates are monotone — boundary three is reached no later than
boundary four. The obvious thing to do with that is difference consecutive dates to get how long
each stage lasted, and it is always valid.

**Events are neither ordered nor complete.** Several can sit inside one stage, they interleave arbitrarily, and nothing
orders them. Difference a merged axis without filtering and the result looks like stage durations
and is not — an invariant that stopped being a property of the array and became a property of a
subset the array does not mark. That breaks quietly rather than failing, which is the shape
`pitfalls.md` keeps recording.

A merged axis would also make names the identity across two lists that different sources wrote, so
a ladder naming a stage "adult" and an event set naming an event "adult" would collide. Kept
apart, that costs nothing.

**Both outputs always exist**, with an empty axis when a parameter set defines no events. An
output that disappears when nothing was asked for is a shape that depends on how many things were
requested, which §7.2 already refuses.

### 7.4 The output contract, in code

Descriptive metadata is **constructed, never inherited** (§9.1). Source provenance is carried only
if the caller asks (§9.2).

| output | what it is | `units` | also carries |
| --- | --- | --- | --- |
| daily degree days | a temperature excess over one day | the input's temperature unit times a day | method, base, base units, upper, cutoff |
| accumulated degree days | the same, summed | the same as daily — summing does not change what the numbers are | plus the accumulation start |
| stage index | which stage a cell is in | none; a category, not a measurement | the stage names, and what any reserved value means |
| weighted distribution | a fraction of the population | `"1"` | the stage each entry refers to |
| stage crossing time | days since the accumulation start | `"day"` | the boundary each entry refers to, and what −1 and −2 mean |
| event crossing time | the same | the same | the event each entry refers to, the stage it is anchored in, and what −1 and −2 mean |

Every output also carries the package version, the caller's `input_id` verbatim, the time span
and day count of the input, and **the day definition the inputs were read under**.

**The day definition is constructed metadata, not carried provenance**, which is why it is here
rather than among the attributes §9.2 leaves behind. Requirements is explicit that the labelled
layer records it on the output, and the reason is the one that makes it worth reading in the first
place: a total summed over days ending at 12Z and one summed over local midnight are different
numbers with nothing in the array to tell them apart. An array that leaves this library without
saying which convention produced it has the failure requirements calls the same class as mixing
degree scales, and harder to spot.

**The units string is the obvious one, made unambiguous rather than avoided.** Settled
2026-09-03. A degree day is a temperature *difference* times a time, and a Celsius degree used as
a difference is not the same thing as a Celsius reading — converting one as if it were the other
turns 1 into 33.8 rather than 1.8. The conventions added an attribute for exactly this in version
1.11: alongside `units`, a second attribute declares whether the values are on a scale or are
differences, and a reader told nothing must assume it does not know.

So the output carries the spelling everyone means — the input's own temperature unit times a day,
so Fahrenheit input yields Fahrenheit degree days — together with that declaration. **An earlier
draft said unit libraries reject this spelling. They do not**: `pint` parses it and resolves it to
a difference unit on its own, and the same is true for Fahrenheit. The kelvin form was the
alternative; it is unambiguous without the extra attribute and throws away which scale the caller
accumulated on, which this library never converts.

**A dense stage index reserves −2 for "unknown", and says so in the array.** Settled 2026-09-03;
**the value changed from −1 to −2 on 2026-09-06** and the reason is consistency rather than
anything about a stage index. Crossing times need two reserved values and had taken −1 for "never
crossed" and −2 for "unknown", so −1 meant two different things in two outputs a caller reads side
by side. A stage index needs only one reserved value and the choice between them was arbitrary, so
it takes the one that already means "unknown" everywhere else. Nothing else about the reasoning
below changes.
An integer array has no missing value, and making it floating point to gain one costs four times
the memory for what is a category rather than a measurement. A stage index counts positions up a
ladder, so it can never be negative — −1 reuses nothing the data could legitimately produce, which
is the property `pitfalls.md` finds missing in the sentinels that go wrong. Its meaning is recorded
beside the stage names in the same mechanism, so a reader looks up −1 exactly as they look up 2.

**"Unknown" is the ordinary state of much of a real grid, not an error path.** Every gridded
product is absent outside its domain — ocean, beyond a boundary, outside a mask the caller applied
— permanently and correctly (§5.6), and those cells have no stage all season. A mid-season hole in
one cell is the second source, unknown from the hole onward. Neither is a fault to be repaired
here, which is why the representation has to be cheap: on a continental grid the ocean alone is a
large fraction of the cells.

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
- **The method and the cutoff are required, and requirements §3.4 says why.** Neither is
  defaulted, because a default is the answer most callers accept without examining it, and both
  answers are claims about an organism. `cutoff` may be absent only when `upper` is absent; an
  `upper` with no `cutoff` raises a `ParameterError` naming the two supported cutoffs and what each
  assumes about development above the threshold. The check belongs here rather than at call time
  for the reason the pairing check does — a mismatch found mid-season is found too late.
- **Ladder rules from §5.4 are enforced here**: every requirement greater than zero, and one more
  stage name than requirements.

**An event threshold is anchored to a stage, never stored as an absolute total.** It is a name,
the stage it falls in, and the degree days into that stage — "hatch, 220 into egg". Published
models express events three ways and DDRP's parameter files use two of them in one file, so all
three are accepted at construction and converted immediately: an amount into a stage is stored as
given, a fraction of a stage is multiplied by that stage's requirement, and a cumulative total
from the biofix has the preceding boundary subtracted. A cumulative total landing exactly on a
boundary is **refused**, for the reason §5.3 refuses the matching cohort state — it belongs to two
stages and choosing one silently moves somebody's number.

**Anchored rather than absolute, because an absolute total drifts when the ladder is edited.**
Correct an earlier stage's requirement and every absolute event after it silently changes which
stage it falls in, so "egg hatch" leaves the egg stage with nobody touching it. This is the
argument requirements §4.3 already makes for storing per-stage requirements rather than cumulative
thresholds, applied to events: the conversion is lossy in one direction only, so store the
direction that survives.

**Subdividing the ladder remains legitimate and is not the same thing.** A practitioner can split
a 240 degree-day egg stage into rungs of 220 and 20 and read the event off the stage boundary, and
entomologists do. That is the right choice when the event genuinely splits the stage and comes
from the same source as the requirements. It is the wrong one otherwise, for three reasons:
it edits a cited parameter set, so the result matches neither source; it makes the caller maintain
20 as a remainder by hand, with nothing checking that the parts still sum to the published
duration; and it only works for events that partition. Three events inside the adult stage become
four fragments named adult-1 to adult-4, and "is this cell an adult" stops being answerable.

**The two forms must agree numerically**, which is a test rather than a hope (§11.1).

**Event rules, checked at construction**: the offset is strictly between zero and its stage's
requirement. Zero is the boundary already reported, the requirement itself is the *next* stage's
boundary and equally already reported, and beyond it the event is really in a later stage. The
bound is strict at both ends so that the three input forms cannot disagree — a cumulative total
landing on a boundary is refused above, and an offset equal to the requirement or a fraction of
1.0 names the same position, so accepting those would refuse one spelling of an event and accept
another; the final stage absorbs and has no requirement, so any
positive offset is allowed there; and names are unique within the event list. A name shared with a
stage is harmless, because the two never share an axis (§7.3).

The library defines both types and validates the pairing. **It ships no instances**, and
documentation examples use deliberately generic numbers, because a copy-pasteable parameter set is
a recommendation about an insect in a stranger's field.

---

## 9. Metadata

### 9.1 Construct, never inherit

xarray keeps attributes through arithmetic and reductions, dropping only those the operands
disagree on — from version 2025.11.0, and not before it (A.6). So the danger is not that output metadata is missing — it is that a degree-day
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

**Settled 2026-09-03: the argument is `carry_attrs`, and an explicit empty list is silent while
omitting it warns.** Not `keep_attrs`, which xarray already uses for something else, so a caller
who has met theirs would reasonably expect ours to behave the same way. The two ways of getting no
attributes are deliberate: omitting the argument means the caller has not considered it, passing
an empty list means they have.

### 9.3 No per-date provenance

Provenance that varies per date arrives as coordinates on the time axis rather than as attributes.
**This library carries no per-date provenance at all.**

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
spellings case-insensitively — folded to one name per unit, so `degC`, `degree_Celsius` and
`Degrees C` are the same unit and only a real difference is refused. The spelling is not
ours to choose: the sibling package sets `units` from the raster's own metadata. Nothing is
ever converted. The day-definition value is opaque: compare the two inputs for
equality and require it present, but never parse it.

Everything else that arrives is neither read nor required. Three of the sibling package's
provenance fields are **omitted** when its metadata service is unreachable at fetch time, so the
absence of pass-through provenance can never make an array unusable.

**The day-definition attribute is read under a neutral name, with a bridge to the prefixed one.**
Settled 2026-09-03. Read `day_definition` when it is present; fall back to `prism_day_definition`
when it is not. Requirements calls this field generic, so reading only a source-prefixed name
would be the data-source-specific code the non-goals exclude permanently — this library takes
temperatures from anywhere.

**The fallback is temporary and should be removed.** The sibling package will stamp the neutral
name alongside the prefixed one; once a release doing so is the oldest one this library supports,
the fallback has nothing left to bridge and goes. Until then it is what keeps existing output
readable. A reader finding this paragraph after that has happened should delete the fallback
rather than assume it is load-bearing.

---

## 10. Errors

Every failure raises a typed error that names what it was given and what it expected. **A missing
value in an output is an answer — "unknown" — and is never a stand-in for a failure the library
declined to report.** No all-missing array in place of something that could not be computed, no
sentinel integer, no final day of the season standing in for a date.

```
GddkitError
├── DataError                 # the input is wrong: repair it and run again
│   ├── UnitsError            # units absent on an input, or the two inputs disagree
│   ├── ContractAttributeMissing   # a required contract attribute is absent (§9.4)
│   └── TimeAxisError         # not consecutive daily dates: skipped, duplicated, out of
│                             #   order, or not daily at all (§6.3, §6.4)
├── CallError                 # the call is wrong: fix the code
│   ├── UnknownMethod         # an unrecognised method or cutoff name, listing the valid ones
│   ├── ParameterError        # one parameter object invalid on its own — a requirement not
│   │                         #   greater than zero, the wrong count of stage names, an event
│   │                         #   outside its stage (§5.4, §8)
│   ├── CohortStateError      # invalid cohort state — weights not summing to one, a negative
│   │                         #   weight, a cohort above the ladder or with a banked age at or
│   │                         #   beyond its own stage's requirement (§5.3)
│   ├── ParameterMismatch     # the two objects were not derived against each other (§8)
│   ├── BiofixNotSupplied     # the parameters carry a biofix rule and no start was given (§6.6)
│   └── MixedInputTypes       # one plain array and one labelled array (§3)
└── Unanswerable              # the call is well formed, the data is sound, and the question
    └── BiofixUnresolved      #   cannot be answered as posed: the rule needs an observation
                              #   and none was supplied (§6.6)
```

**The split is for callers that are programs rather than people.** A scheduled job that hits a
failure has two sensible responses — repair the input and run again, or stop and tell somebody —
and which one is right depends on whether the data was wrong or the call was. A job that cannot
tell them apart either retries a bug forever or abandons a season over a typo. So the difference
is carried in the type rather than in the message text, where nothing can act on it. The sibling
package splits on the same question in different words, transient against permanent, because its
failures are network failures; none of ours are, since this library does not fetch.

**The third branch exists because "whose fault" has a third answer.** Neither the data nor the call
is wrong, and the question still cannot be answered. It has one member today, and it is a branch
rather than a member of one of the other two because flattening it is exactly the mistake
`pitfalls.md` records: reporting "cannot answer" as though it were one of the definite answers.

**The two biofix failures sit in different branches, deliberately.** Omitting `start` when the
parameters carry a rule is a `CallError`: the code is wrong and a person has to change it. A rule
that needs an observation when none was supplied is `BiofixUnresolved` in the third branch,
because the call is well formed, the data is sound, and the season simply cannot be anchored with
what exists (§6.6).

**A units failure and a pairing failure are different types**, which the section on the two
parameter objects (§8) requires. Both objects can be right about units and still be the wrong pair,
so a caller that means to catch one must not catch the other by accident.

**Each leaf also inherits the built-in a caller would reach for** — mostly `ValueError`, and
`TypeError` for `MixedInputTypes`. So `except GddkitError` is precise, and code that has never
heard of this library still catches what it would expect to. The root inherits `Exception` and
nothing else. These names are part of the public surface, so they carry the same freedom to change
before 1.0 as the rest of it.

**Five warnings, which are not failures.** `ProvenanceWarning` when attributes were dropped
(§9.2), sharing the sibling package's name deliberately so the pair reads the same way.
`StageAdvanceWarning` when a cohort clears more than one stage in a day (§5.4), which can happen
honestly and is the caller's business rather than an error. `UncheckedTimeAxisWarning` when a plain
array is accumulated, because that path cannot check what the labelled one checks and the two
should not appear to promise the same thing. `CohortCountWarning` when a set holds more cohorts
than the work justifies. And `InvertedDayWarning` when a day's maximum is below its minimum, which
is swapped or quality-flagged station data — worth saying out loud because the methods disagree
about such a day rather than all failing, so what comes back is a plausible number rather than a
meaningful one.

**Two of the five are raised only where the values are already in memory**, and this is a deviation
from what §5.4 assumed rather than an oversight. `StageAdvanceWarning` and `InvertedDayWarning` both
need to read values, and reading a chunked array evaluates it — which would cost the laziness the
whole design is arranged around, in order to raise something the caller may not have wanted. So
they fire where the data is at hand and are skipped where it is not.

This document said "two" until 2026-09-07, having gained the rest without being updated.

**What a message says.** It reports what was observed and does not name a cause — that a cohort
advanced three stages between two dates, not that the ladder is too fine; that an attribute was
absent, not that the fetching service was down. Both of those inferences were wrong the first time
somebody made them next door. A message names what it was given and what would have been valid, so
it can be acted on without reading our source.

**What is never done.** No exception is caught and replaced by a guessed value; where a result can
fail, the reason travels out with it. No lookup falls back to a default that cannot fire — the
impossible case raises, naming what it got. And no numerical warning is suppressed (§4.4).

---

## 11. Testing strategy

This section is the strategy and the fixtures. **The detailed list of tests for a module is a
conversation held when that module is built** — the primary review gate in `CLAUDE.md`.

### 11.1 Two independent kinds, labelled for what they are

**Property-based invariants**, depending on no reference implementation: monotonicity in
temperature, zero below the base, agreement between methods where they must agree, missing-value
propagation, the zero-amplitude and `arcsin` boundary cases, the cutoff orderings, and — for the
engine — that weights sum to one and that one cohort at zero reproduces a bare accumulator.

**One invariant is worth naming separately, because it checks a modelling claim rather than a
calculation.** An event anchored at 220 degree days into a 240 degree-day egg stage must produce
the same crossing date, on every cell, as a ladder that splits the egg stage into rungs of 220 and
20 and reports the boundary between them (§8). Those are two ways of saying one thing, and the
test is that saying it the convenient way did not change the model. This is not the stepping loop
comparing our code against itself (§11.4): the two paths differ in what the parameter object holds
and in which output answers, so a divergence means one of the two representations is wrong.

Constrain the search space to physically plausible values, or the generator will produce
subnormals and infinities and the tolerance-based invariants will fail for reasons having nothing
to do with degree days. **Never loosen a tolerance to make a property test pass**: a widened
tolerance has usually destroyed the test's ability to detect the bug it just found.

**External reference values**, as cited fixtures, each recording its source, the parameters it was
produced under, and the date it was read. A value produced by this library and then frozen records
what the code did on the day it was frozen: worth having, because it catches an unintended change,
and no evidence at all that the number was ever right. Both kinds are labelled for which they
are.

**Reference values are never manufactured.** If a published value cannot be located the test stays
unwritten and the gap is recorded.

### 11.2 The input-form matrix

Every public function is exercised over four input forms, because each catches something the
others cannot:

| form | type preserved | still unevaluated | metadata |
| --- | --- | --- | --- |
| plain array | assert | — | — |
| chunked array | assert | assert | — |
| labelled over plain | assert | — | assert |
| labelled over chunked | assert | assert | assert |

**The supported floor is `xarray>=2024.6.0`, raised 2026-09-03 for a reason unrelated to
metadata.** The old floor of 2023.1.0 combined with the declared `numpy>=1.24` admitted pairs that
cannot import at all: xarray 2023.1.0 references `np.unicode_`, removed in NumPy 2.0, and a
resolver is free to choose that pair. 2024.6.0 is the tested version that installs and runs
correctly under NumPy 2. The attribute change at 2025.11.0 did **not** drive this, because
constructing metadata rather than inheriting it makes our output identical on both sides — which
is the point worth keeping: **tests assert our own constructed output, never xarray's propagation
behaviour.** A test that asserted the latter would pass on one half of the supported range and
fail on the other.

**The risk lives in the combinations, not the types.** `np.clip` stays unevaluated on a bare
chunked array and evaluates under a labelled one — neither component alone shows it.

**A fifth assertion runs across the forms**: all four produce equal values on the same input, and
**the shared fixture contains a missing value**.

**Exactly equal for the daily methods, equal to 1e-9 for anything that accumulates.** Settled
2026-09-06. The daily calculation is elementwise, so chunk layout cannot change a result and the
tolerance there is zero. A cumulative scan sums in a different order per chunk, and A.5 measured
that even in double precision this still moves some value in every one of 300 series, by up to
4.6e-12. So an exact assertion on accumulated output would fail on a rechunk, and a rechunk is not
even a change to this library.

1e-9 is about three orders above the largest difference measured and some nine below anything a
degree-day total means — the weather driving it is precise to a tenth of a degree at best. It is
set here rather than discovered later because the release policy forbids loosening a tolerance
after the fact, so the number has to be justified while there is nothing riding on it. That single assertion is worth more than the four
above together, because it catches divergence nobody predicted — it already catches the
cumulative-sum default of §6.1 without anyone having to know about it.

This is one fixture parametrised over the public surface, and the enumeration should come from the
public namespace rather than a hand-kept list, so a new entry point cannot forget to join.

### 11.3 One walkthrough at the public boundary

Per-function tests ask whether a piece works in isolation, called the way its implementer thinks
about it. Bugs then live in the seam between the public surface and the sequence somebody actually
types. So one test calls the library the way the documentation shows it, in order, with the argument
forms the documentation uses — temperatures in, degree days, accumulation, stages, crossings out.
**It has nothing to anchor to yet**, because the README carries no usage sequence; this test and
the first worked example arrive together or not at all.

It is one test rather than a suite, and its job is the seam rather than the arithmetic. When the
documented sequence changes, this is the test that fails.

### 11.4 A naive stepping loop is kept deliberately

A day-by-day loop — the literal reading of requirements — lives in the test suite to be compared
against. That is a design decision rather than a test detail: it means maintaining a second
implementation of the same arithmetic on purpose, which §5.1's rule otherwise forbids. The
exemption is that it is never shipped, never called by anything but the tests, and its whole job is
to disagree if the fast form drifts.

It will be checked against the engine over several thousand randomised trials, including totals
placed a few units in the last place either side of a boundary rather than exactly on one — A.4 is
the reason that distinction matters. Both implementations are ours, so this can show they agree,
never that either is right. **Nothing has been run: there is no engine yet.**

### 11.5 What a comparison against DDRP can and cannot show

DDRP is the reference implementation this design was audited against on 2026-09-03, and two of its
behaviours mean a naive comparison would report our correct answers as failures.

**Only two methods are comparable at all.** DDRP implements the simple average and the single
triangle, and no sine form, so four of our six have no counterpart there.

**Its average method applies two different cutoffs in adjacent branches** (`DDRP_v2_funcs.R:881`).
A day straddling the upper threshold substitutes the threshold for the maximum, which is the
horizontal cutoff; a day entirely above it returns zero, which is the vertical cutoff. The
function's own comment says horizontal. Under the horizontal definition a day entirely above should
yield the full width of the thermal window, so the two disagree by that whole amount — 25 degree
days on a base of 10 and a cap of 35. The single triangle handles the same case correctly, so the
inconsistency is between DDRP's two methods as well as within one of them.

**Both were reported upstream on 2026-09-03** as `bbarker505/ddrp_v3` issue 1, so check whether
the version under comparison still has them before building a fixture around them.

**Its zero-amplitude guard perturbs the input** rather than evaluating the limit
(`DDRP_v2_funcs.R:891`): a day with no diurnal range has its maximum raised by 0.01 before the
division. Ours guards the divisor and falls through to the simple average, which is the exact limit
(§4.4). So the two differ slightly at every flat cell, and flat cells are where fill values sit.

**What follows for a fixture.** Exclude days entirely above the upper threshold, or expect
disagreement for reasons that are not our error. The perturbation guard needs excluding only if the
fixture uses the triangle method — it lives in `TriDD`, and the parameter set recommended below
selects the average. A species whose stages
share one threshold pair is also required, since we carry a single base and DDRP carries one per
stage; its Asian longhorned beetle parameters qualify, at 10 °C and 35 °C throughout.

**And what a comparison would still not establish.** Both implementations would be ours to run.
DDRP publishes parameters rather than per-cell output, so this shows agreement between two programs
rather than agreement with an observed insect.

### 11.6 What cannot be established

**No external reference exists for multi-cohort behaviour.** DDRP publishes cohort parameters but
not the per-cell outputs that would let anyone reproduce a result. So validation against published
values happens **at one cohort**, and multi-cohort behaviour is established by internal consistency
alone.

**The cohort path ships without a user, decided 2026-09-03.** The first consumer is served by a
single cohort at zero banked age. Tests check behaviour against our understanding of it; they
cannot show the interface is one anybody wants. It ships anyway, because building the general
structure first is what makes the hard case possible at all and retrofitting cohorts onto a scalar
accumulator is the redesign this whole engine exists to avoid. **Its docstring says plainly that
the multi-cohort path has no published reference behind it and no consumer yet**, so a caller
reaching for it knows what it rests on.

### 11.7 What stays out of the suite

Anything measuring performance. A timing assertion fails on somebody else's machine and teaches
nothing. The memory and speed figures in Appendix A are measurements taken once, not tests.

---

## 12. Build order

1. `_errors`, first and briefly, because every module below raises from it and adding types to it
   later means revisiting each one.
2. `_kernels` and `_cutoffs` for the simple average, with the property tests and the input-form
   matrix. This settles the shape before six methods depend on it.
3. The primary-source reading that unblocks the cutoffs, the sine and triangle forms, and
   Baskerville-Emin (requirements §9). Nothing further in `_kernels` proceeds without it.
4. The remaining methods.
5. `_biofix`, the rule types alone. It comes first because the accumulation parameter object
   carries a biofix rule and cannot validate one before the rule types exist.
6. `_params`, with the pairing check and the ladder rules.
7. `_engine`: accumulation, then the ladder, then cohorts, then crossings — with the naive loop
   written first, as the thing to compare against.
8. `_labeled`, last, because it is the only layer that cannot be written without knowing exactly
   what the others return.

The daily calculation and the engine ship in one release. They are not split, so a change that
finishes one half and not the other is not shippable on its own.

---

## 13. Open decisions

**None.** Every decision this document raised has been settled and recorded where it belongs
rather than in a list here, between 2026-09-02 and 2026-09-04. The section stays so that the next
one has an obvious home, and so a reader can tell an empty list from a missing one.

Also still undesigned, deliberately: the concrete argument names, which should be fixed once a real
consumer has called the library — their *ordering* is already settled by every argument after the
data being keyword-only, so it is the words rather than the shape that stay open. And whether
accumulation and crossing detection split out of `_engine` into modules of their own, which needs
an argument nobody has yet — a module growing long is not one.

---

## Appendix A — measurements behind the rules

Each of these justifies a rule that looks arbitrary without it. Measured on xarray 2026.7.0, dask
2026.8.0, numpy 2.5.2 — which is what §13.6 is about.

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
boundaries allocates no copy of the cumulative array, though still one boolean array per cohort
per boundary.

**The two spellings are not equivalent, and an earlier version of this appendix said they were.**
Corrected 2026-09-03. `offset + total >= boundary` and `total >= boundary − offset` round at
different points, so they disagree for totals within a few units in the last place of a boundary:

| offset | boundary | total | `offset + total` | move the data | move the boundary |
| --- | --- | --- | --- | --- | --- |
| 130 | 150 | 19.999999999999996 | 150.0 | crossed | not crossed |
| 130 | 225 | 94.99999999999999 | 225.0 | crossed | not crossed |
| 100 | 345 | 244.99999999999997 | 345.0 | crossed | not crossed |

It disagrees in the other direction too: over 200,000 pairs with `total` set to `boundary − offset`
— landings meant to be exact — the two spellings differed 15,058 times, there with the shifted form
reporting the crossing and the unshifted one not.

**The earlier experiment could not have found this.** It generated landings where `total` was
computed as `boundary − offset` and then compared against `boundary − offset`, which is trivially
true, so one side of the comparison was guaranteed. That is `pitfalls.md`'s rule about writing the
test that fails when the feature is missing, and it passed for the wrong reason.

### A.5 Chunked single-precision accumulation is not reproducible

365 single-precision daily values, cumulative:

| chunk size along time | total |
| --- | --- |
| whole | 5837.5825 (matches the plain-array result exactly) |
| 128 days | 5837.5830 |
| 32 days | 5837.5840 |

In double precision the same experiment still disagrees, by far less. Over 300 randomly generated
365-day float64 series, chunking at 32 days changed some value in **300 of 300** series and the
final total in **189 of 300**, by up to 4.6e-12. So double precision reduces the chunk-layout
difference from roughly 1e-3 to roughly 1e-12; it does not remove it. An earlier version of this
appendix said every chunk size agreed exactly, and that was wrong (corrected 2026-09-03).

### A.6 Attributes through arithmetic and reductions

**True from xarray 2025.11.0 onward, and false before it.** Every version from the old floor
through 2025.10.0 dropped attributes on all of these, and did so inconsistently — `np.maximum`
kept them while `a * 2` and `a + b` did not, so survival depended on which spelling was used.
Measured across eleven versions; `probes/findings.md` has the table. Constructing output metadata
rather than inheriting it (§9.1) is correct under both behaviours, which is what lets the library
span the change without noticing it.

| operation | result |
| --- | --- |
| `a + b`, attributes agree | kept |
| `a + b`, one attribute differs | the agreeing ones kept, the differing one **silently dropped** |
| `a * 2`, `np.arcsin(a)`, `a.cumsum("time")` | kept |
| `a.sum()`, `a.argmax("time")` | kept |

A reduction along time drops the coordinates indexed along time and keeps the others.

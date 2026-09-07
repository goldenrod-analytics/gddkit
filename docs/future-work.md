# Future Work

Things deliberately left out of the first release, with enough of the reasoning
to make each one cheap to pick up later.

**This is not a backlog and nothing here is scheduled.** An item earns a place
by being a decision we have already thought about and chosen not to act on —
which is different from something nobody has got to yet. If a reader has to
reconstruct why it was deferred, the entry has failed.

The rule for adding one: say what it is, why it is out now, and what it would
cost — including whether anything in the current design has to change to admit
it.

**Two kinds of entry live here, and the difference is worth reading for.** Most
are *deferred*: worth having, not yet built, and the entry exists to make them
cheap to pick up. A few are *declined alternatives*: a mechanism we considered
for a job that is already done another way, written down because the reasoning
is not obvious and someone will otherwise propose it again. A declined entry is
not an invitation. Each says which kind it is on its status line.

---

## Per-stage base temperatures

**Status:** out of scope for the first release (`requirements.md` §2). The
structure that would admit it is already in place.

**What it is.** Every stage currently shares one base temperature, so one
accumulator serves the whole ladder. Per-stage bases would let the egg stage
accrue degree days on one threshold and the larval stages on another.

**Why it is live rather than hypothetical.** Levi-Mourão et al. (2021) measured
an egg development threshold of 3–4 °C in alfalfa weevil (*Hypera postica*),
against the 9–10 °C usually quoted for its later stages. Whether that difference
is large enough to matter over a season, and whether it generalises to other
species, is unsettled — we have not found a source that settles it.

**Why it is deferred.** It is a redesign rather than a parameter change. With
different bases in different stages, degree days accrue at different rates
depending on which stage an individual is in, so a single accumulator stops
being meaningful and the stage boundaries can no longer be differenced or
shifted. Everything in §4 that treats the ladder as one monotonic axis — the
cohort offset, the crossing arithmetic, the remainder carried across a
transition — rests on the single-base assumption.

**What already accommodates it, at no cost.** §4.3 stores each stage's
requirement independently rather than as cumulative-from-biofix thresholds.
That conversion is lossy in one direction only, so storing per-stage keeps the
door open for free. Do not "simplify" it back to cumulative thresholds; that is
the change that would make this expensive later.

**What it would take.** One accumulator per base temperature, and a rule for how
a cohort's banked age converts when it crosses into a stage on a different base
— which is the part with no obvious right answer, since banked age is denominated
in the units of the base it was accumulated on.

**A narrow piece of this is reachable today by composing two runs**, and
`requirements.md` §5 says how — but only at a single point, so this entry stays
open and the status line above still reads out of scope. Chaining sidesteps the
hard part: nothing but a calendar date crosses between the runs, and a date means
the same thing under any base, so no banked age is ever converted. What it does
not give is a grid, a single answer spanning both runs, or anything a caller does
not assemble themselves.

**And the grid case is blocked by the entry below rather than by this one.** A
first run produces a crossing date per cell, and `accumulate` takes one start
for the whole array, so chaining across a grid needs the spatially varying
biofix. **These are one obstacle, not two**: closing the per-cell start would
deliver per-stage bases on grids with no further work here, which is worth
knowing before anyone estimates either in isolation.

---

## Reference values for methods we cannot currently verify

**Status:** blocked on sources, not on effort (`requirements.md` §9).

`requirements.md` §9 lists four things we will not assert from memory — the
relationship between Baskerville-Emin and single sine, the three cutoff
definitions, the published forms of the sine and triangle methods, and any
reference value without a citation. Each blocks the code that depends on it.

The rule that makes this future work rather than a gap: **a reference value is
never manufactured.** If a published value cannot be located, the test stays
unwritten and the absence is recorded, rather than filled with a number that
looks right. Picking this up means finding primary sources, not deciding the
formulas are probably fine.

---

## A spatially varying biofix

**Status:** out of scope for the first release. Deferred on an obstacle that is
easy to mistake for a small one.

**What it is.** The biofix anchors a season, and `accumulate` takes a `start`
saying where counting begins (`design.md` §6.6). Today that is one position for
the whole array. A grid whose seasons are anchored by observation would want one
per cell — first capture happens on different dates in different places — so
`start` would take a date per cell rather than a single date.

**Why the signature is not the problem.** A date-per-cell `start` is the same
argument with a different shape, and this library names no dimension but time,
so an extra dimension on the start is one more thing it never asks about. The
public surface would not change at all. That is exactly what makes this look
cheaper than it is.

**How it would be computed.** A per-cell start cannot be served by a slice — a
slice is one contiguous range over the whole array, and cells anchored on
different dates have no single range between them. Arrays cannot be ragged. So
the implementation would change strategy: accumulate from the array's first day
as usual, then subtract each cell's cumulative total **at its own start**.
Development since the biofix is `C - C_at_start`, and a cell has passed boundary
`b` when `C >= b + C_at_start`.

**That is arithmetic the engine already does.** The rule that boundaries move
rather than data exists because a cohort is the running total plus a constant
(`design.md` §5.1), and a per-cell biofix is exactly a per-cell constant. It is
comparison and addition, it broadcasts, and a chunked input stays lazy. Nothing
has to be masked out, because subtraction removes the pre-biofix heat without
anything being zeroed. *(An earlier draft of this entry claimed the opposite —
that excluding those days needed a `where` the array-generic rule forbids, and
so the work was blocked on an operation we cannot write. That was wrong, and
the correction is why the entry reads as it does.)*

**Why it is deferred anyway.** Three costs, none of them the signature.

*A data gap before a cell's start still ruins that cell's season.* The
cumulative sum carries a missing value forward, so a hole on a day that should
not have counted for that cell leaves `C_at_start` missing and the whole season
with it. That is the same thing a hole does anywhere else, which the design
already accepts as correct, and it errs toward reporting unknown rather than a
wrong number — but it is more conservative than the model requires, and worth
knowing before somebody debugs it.

*The subtraction leaves a negative prefix, and negatives are dangerous here.*
Today accumulation begins at the biofix, so every day in the output is part of
the answer. With per-cell starts the array spans every cell's season at once, and
for a date before a given cell's start the subtraction returns
`C(that date) - C(its start)`, which is negative because the cumulative curve
only climbs. Nothing is chosen there; that is what the arithmetic produces in
slots a dense array must have.

A negative total sits below every stage boundary, so counting boundaries passed
returns zero — a valid stage index. The cell would report the first life stage
for the weeks before its season began, confidently, which is the failure the
missing-value repair exists to prevent (`design.md` §5.6) arriving by another
route. Clamping to zero does not fix it: the cell still reads as the first stage,
and now the value is indistinguishable from a genuine cold start. Setting those
entries missing is the honest answer, and it makes missing carry a second meaning
— "not started here yet" beside "unknown" — which is the same several-states
problem the crossing output already has to be careful about (`design.md` §7.2).

*Resolution and the guard both grow a shape.* `resolve_biofix` would have to
return a grid, which is free for a fixed date, the caller's problem for an
observed one, and already a grid for a stage completion since that is a crossing
date. And `accumulate`'s refusal when a rule arrives without a start would have
to accept both shapes without becoming a switch on which one it got.

**What would have to be decided first**, then, is what a cell reports before its
own season starts — not how to compute it.

---

## The intermediate cutoff

**Status:** out of scope for the first release (`requirements.md` §3.2), decided
2026-09-04 after reading the definition rather than before.

**What it is.** The third of UC IPM's three upper-threshold cutoffs. Horizontal
assumes development continues at a constant rate above the upper threshold;
vertical assumes it stops; intermediate assumes it slows without stopping.

**Why it is deferred, and it is not effort.** UC IPM's definition is that the
area above the upper threshold is subtracted **twice** from the area above the
lower threshold — the same statement as a development rate that peaks at the
upper threshold and then falls linearly, which passes below zero. So this is the
one method-and-cutoff pair that yields a **negative daily value**, whenever a
day's mean temperature exceeds `2 × upper − lower`.

That threshold is out of reach for a wide thermal window: 10 °C to 35 °C would
need a daily mean above 60 °C. It is entirely reachable for a narrow one, where
25 °C to 30 °C needs only 35 °C. Measured by integrating single sine days: a
32–42 °C day on thresholds of 25 and 30 gives −2.00 degree days, and a 44–54 °C
day on 12 and 30 gives −1.00.

**What it would cost.** A negative day means an accumulated total can fall, and
two properties in `design.md` §4.5 rest on it never doing so — the engine being
unconditionally correct, and "the first day it passed the boundary" being the
same question as "is it past the boundary now". The second is what the crossing
outputs are built on, so admitting this cutoff is a redesign of the crossing
logic rather than a parameter change.

**Why now is a safe time not to have it.** DDRP offers `average`, `triangle` and
`triangle_vert` and has no intermediate cutoff anywhere in its source, so the
platform this design is measured against has run for years without one. UC IPM
recommends the single sine method with a horizontal cutoff when a model does not
say which to use. No consumer has asked for it.

**What to do instead of quietly flooring it.** Nothing — floor it and the
library reports a different number from the published method under the same
name, which is the failure the whole citation discipline exists to prevent. A
caller who names this cutoff gets a refusal listing the two that are supported.

**What it would take.** Implementing the arithmetic is easy; that is the trap.
The work is deciding what an accumulated total that can fall means for every
output derived from it, and re-deriving the crossing logic without the property
that made it a single comparison.

---

## A command-line interface

**Status:** out of scope for the first release (`requirements.md` §2).

Deferred rather than refused. It is worth having only once the library's shape
has been used by something real — a CLI freezes an interface into a
user-visible contract, and this one has not been used yet. §10's "stay on 0.x
longer than feels comfortable" is the same instinct.

---

## Making the stage ladder cycle, to model several generations

**Status:** declined, 2026-09-03. Not deferred — the job it would do is already
done another way, and this entry exists so the idea is not proposed a third
time.

**What it is.** A species with more than one generation a year completes its
ladder and begins again. The obvious mechanism is to let the ladder wrap: give
the final stage a requirement that leads back to the first, and read a position
as a generation count plus a position within the generation.

**Why it looks attractive.** The arithmetic is nearly free. Development is
tracked as one running total that only climbs, so if a full generation needs `G`
degree days, a position's generation is `position // G` and its stage comes from
`position % G`. Integer division and a remainder — no loop, no per-cohort state,
and it still works on a whole grid at once. **That cheapness is exactly why this
entry exists.** Anyone who notices it will notice it is easy.

**Why it is declined.** Three reasons, none about cost.

*It would make this library assert something about an insect.* A ladder that
cycles says the life cycle repeats for as long as there is heat. Nothing stops
it, so a warm autumn produces a further generation on paper that did not happen
in the field — because what actually stops it is diapause, and diapause usually
turns on day length rather than temperature. DDRP's authors name the absence of
a diapause trigger as a known gap in their own platform, so this is a known trap
rather than a hypothetical one. The line this library holds is that it supplies
mechanism and the caller owns every biological claim; "this insect keeps going"
is a biological claim.

*It would force every generation to be identical.* A cycle repeats one set of
numbers. Real species differ between generations, and a generation that
overwinters is not a summer one.

*It would change the shape of every answer.* "Forty per cent are larvae" stops
being a sentence once generations exist — larvae of which one? The output would
gain a generation axis and every consumer would have to read it.

**What is done instead.** The caller lists the later generations' stages in the
ladder, in order, with whatever names and requirements each one has. The library
needs no new concept, the output keeps its shape, each generation may differ, and
the model stops where the caller said it stops rather than running on
indefinitely. The cost is repetition, and a small one: the ladder is an ordinary
list, so repeating a generation is a comprehension rather than retyped numbers.

**What would have to change to admit it later**, if diapause were ever modelled
and the case for cycling returned: the ladder would need to say whether it wraps,
the stage output would need a generation axis, and the rule that a ladder carries
one more stage name than it has requirements would have to become conditional on
that. None of it is hard, and all of it is a redesign of the output contract
rather than a parameter change.

**The related thing not to do**, recorded because it is the obvious fix and it is
wrong: do not warn when cohorts reach the final stage and stay there. A species
with one generation a year does exactly that, correctly, for months. A warning
that fires on nearly every correct run is filtered out before the one time it
matters, and the library cannot tell "finished" from "should have gone round
again" without knowing the species. The place to tell a reader is the ladder
parameter's own documentation, which says that this library advances a population
through a sequence of stages and does not know that a life cycle repeats.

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

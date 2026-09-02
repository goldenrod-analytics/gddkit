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

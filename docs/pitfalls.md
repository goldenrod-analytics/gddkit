# Pitfalls this package is positioned to repeat

Mistakes found in `prism-climate` during its first integration review (2026-09-02) that are not
about PRISM. Each one is a shape of bug rather than a bug, and `gddkit` has the same shapes coming.

They are recorded here because they were expensive to find and cheap to avoid. Each is a thing
to notice while writing.

---

## The pitfalls

### Never report "unknown" as a definite answer

`is_provisional(grid_count, timestep)` returned `False` when the count was `None`. But `None` meant
the metadata service was unreachable, so stability was *unknown* — and `False` is the same answer a
genuinely settled grid gets. A consumer deciding whether a day might still be revised would skip it.

`gddkit` has this coming in at least two places: a degree-day sum accumulated over days whose
vintage is unknown, and any "is this result final?" flag. Three states are three states. If a
function can be asked something it cannot answer, the return type has to admit that.

**The trap survives the fix.** After the return type became `bool | None`, a filter written
`not is_provisional(...)` counted unknown as *stable*, because `not None` is `True` — the same
conflation, one line from where it was removed. Where a tri-state feeds a boolean test, write
`is False` and pin it with a test.

### Do not make the shape of an answer depend on how many things were asked for

`prism-climate` stored per-date provenance as a scalar attribute for one date and as a coordinate
for many. Both were lossless, but *where a consumer looked* depended on how many dates it happened
to request, so every consumer branched — and the defensive branch had no date to check against, so
asking a single-date cube about a different date returned the wrong day's provenance instead of
failing.

The branch always lands in the least-exercised path. The single-item case is the repair pass, the
one-off, the thing nobody tests.

**This is live in the contract already.** `extract_points` returns `(time,)` for one point and
`(time, point)` for several. That is dimensionality rather than fact-location, and it may well be
right — but it is the same shape, so a consumer of `gddkit` will branch on how many points it asked
for. Worth deciding deliberately rather than inheriting.

The same argument settled the error type for a fetch with gaps: one exception for every call,
single-date included, with a one-element list rather than a different type.

### A message reports what was observed; it does not name a cause

A warning said `"PRISM's metadata service was unavailable"`. That was an inference from one field
being `None`, and at least three things produce that: an outage, a parse failure, or a bug in the
code doing the lookup. It was wrong in the first case anyone hit, and it sent the reader to test a
healthy network for ten minutes.

Say what was observed and let the reader infer why. The same message also named three fields with
an "and/or" whether or not each was missing, which tells a reader nothing about which one to chase.

### Never swallow an exception and replace it with a guess

The above was possible because the lookup caught four exception types and returned `None`,
discarding the message. The exception it threw away said exactly what had gone wrong. Carry the
reason out with the failure — an optional result can be `(value, reason)`.

### A default that can never fire is a trap, not a safety net

`_MAX_GRID_COUNT.get(timestep, 8)` looked defensive. The caller only ever produced two timestep
values, both in the table, so the default could not fire — but had it ever fired, it would have
silently answered for a timestep it knew nothing about. A lookup that cannot fail should raise on
the impossible case, naming what it was given and what is valid.

### Write the test that fails when the feature is missing

A test asserted that a destination fetched with a flag still verified and still decoded. Both were
true whether or not the flag did anything — and it did nothing, because the flag was never passed
through to either call site. The test passed for the wrong reason and hid the bug it was written
for.

Before writing an assertion, ask what it would look like if the feature were absent. If the answer
is "the same", it is not a test yet.

---

## Where these came from

Pull requests #5, #8, #11, #12, #13, #14 and #15 in [`prism-climate`](https://github.com/goldenrod-analytics/prism-climate), and the review
comments on its #4.

# Pitfalls this package is positioned to repeat

Mistakes found in `prism-climate` during its first integration review (2026-09-02) that are not
about PRISM. Each one is a shape of bug rather than a bug, and `gddkit` has the same shapes coming.

They are recorded here because they were expensive to find and cheap to avoid. Two are concrete
things to do now; the rest are things to notice while writing.

When `CLAUDE.md` lands, the conventions below belong in it — this file is where they wait.

---

## Do now

### Ship `py.typed`

`gddkit` annotates throughout and will run `mypy --strict` in CI. None of that reaches a consumer
without the PEP 561 marker: a type checker treats every import from an installed package as `Any`,
so a signature change cannot be caught downstream, and the types are maintained for nobody.

The fix is an empty `src/gddkit/py.typed`. Hatchling includes non-Python files under a packaged
directory by default, so no `pyproject.toml` change is needed — but **test that the marker is in
the installed copy, not the repo**. A marker that exists in the source tree and does not ship is
the failure that goes unnoticed, because everything looks right locally.

This one bit twice next door: it also made accepting `datetime.date` pointless, since the whole
reason for taking a `date` rather than a string is that a wrong one fails at type-check time.

### Add a `.gitattributes`

An editor on Windows can rewrite a whole file to CRLF, turning a three-line change into a
three-hundred-line diff. In `prism-climate` a two-line wording fix arrived as 354 changed lines,
and two files added the same week went in as CRLF while the rest of the repo was LF.

It matters more than usual for these repos because the history is published unedited eventually: a
reviewer reading it later cannot tell a real change from a line-ending rewrite, and there is no
cleanup pass in between. `gddkit` has no `.gitattributes` and is currently all LF — which is the
easiest possible moment to fix it.

```
* text=auto eol=lf

*.png binary
*.jpg binary
*.zip binary
*.pdf binary
```

Mark binaries explicitly: image files contain `\r` bytes as data, and git must not translate them.

---

## Notice while writing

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

`prism-climate` PRs #5, #8, #11, #12, #13, #14 and #15, and the review comments on its #4.

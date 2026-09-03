# A proposal for what `docs/design.md` should contain

**Status:** Part proposal, part record of decisions. Nine of the questions in Part 5 are
settled and marked so, and the sections they touch are written as decisions. The rest are
open — see "Waiting on review" below.
**Written:** 2026-09-02. Revised after a fresh-eyes review, then through a review
conversation on 2026-09-02 and 2026-09-03 that settled the nine.
**Fate:** this file goes away. Whatever survives review moves into `docs/design.md`;
whatever is rejected moves into `docs/future-work.md` with its reasoning; the file is
then deleted. It is not a fifth standing document.

**Why it sits in `docs/` and not `docs/context/`.** That directory is gitignored in
full, on purpose, so that research notes carrying client context cannot be swept into a
history that goes public later. A proposal put there could not be reviewed in a pull
request and would be absent from a fresh clone. This document carries no client context,
so it belongs where it can be read and argued with.

---

## Waiting on review

Read this first. Nine questions in Part 5 are settled and marked so; the rest are not, and
this is what they are.

| | what it needs | where |
| --- | --- | --- |
| Shipping the cohort path with no user | Whether that is acceptable, and what the documentation should say about the confidence behind it. **Not** a request to approve a list of tests — that conversation happens when the code is written | 3.9a, question 7 |
| Boundary comparison | Strict or inclusive? Requirements and the first consumer's code disagree today, and no test can settle it | question 3 |
| What a masked cell's stage distribution is | Missing in every stage, or zero in every stage? It blocks a test, not the other way round | question 6, 3.9a item 6 |
| The day-definition attribute name | Needs the sibling package's maintainer | question 5 |
| The carried-attribute argument name, and whether an explicit empty list is silent | | question 9a |
| Output units for degree days | `"degC day"` does not parse; three candidates | question 12 |
| The `xarray` floor | Test it, or raise it | question 13 |
| When to restructure `design.md` | Now, or after the above | question 14 |

**None of these blocks reading the rest.** The one that most changes the shape of the
library is the boundary comparison, because requirements and the first consumer's code
currently disagree and no test can settle it.

---

**The move into `design.md` is a rewrite, not a copy.** This document is written in the
first person, because a proposal argues and a person is doing the arguing. `design.md`
is impersonal and states decisions. Do not paste sections across.

`docs/requirements.md` fixes the behaviour. `docs/design.md` currently covers the daily
calculation and stops — its own closing section lists four things it does not decide:
how the engine works inside, what the public functions look like, what happens to
accumulation across a gap in the data, and which exceptions get raised. This proposal
fills those four, adds several that nobody has written down yet, and corrects three
claims that the existing documents state and that I checked and found wrong.

It also compares our design document against `prism-climate`'s, which is the closest thing
this pair has to a house style, and finds a gap that none of the above would close: ours
covers only one of the eight kinds of content that one carries (Part 4).

I read this repository's requirements, design, `CLAUDE.md`, future work, pitfalls and
both context documents; `prism-climate`'s data contract in its requirements and, more
usefully, the implementation that actually stamps the metadata; and the consuming
application's parameter types, its accumulation loop, its stage classifier and its
ensemble.

**How the first consumer is used in this document, and how it is not.** The alfalfa
weevil application appears throughout as *evidence*: a measured array size, a mistake it
already made and wrote down, a choice it reached independently. That is what a real
consumer is good for, and requirements says to keep the library on 0.x until one has
exercised the interface.

It is not a decider. Where requirements has settled something, no consumer's storage
budget, schedule or deployment shape reopens it — that is the same boundary as the line
saying this library supplies mechanism while the application owns the biology, applied to
engineering constraints instead of numbers. An earlier draft of question 6 got this
wrong: it asked whether representing "unknown" was *worth it* to that application, when
requirements had already decided that a missing input must never come back as a definite
stage. The open part was only how to represent it, and that turned out to be nearly free.
Where else a consumer's constraint appears below, it is meant as an example of a general
need, and if it reads as one project's requirement leaking into a general library, say so.

**A note on the revision.** A reviewer with no shared context re-ran every measurement
here and attacked the central argument. It found two claims of mine that were false and
three that were overstated, and it found two defects that no document in this repository
had noticed — one of which would have shipped a requirements violation through a keyword
default. All of that is now folded in, and the places where I was wrong are marked
rather than quietly fixed. Sections 2.6 and 3.4 exist because of that review.

Everything measured here ran on `xarray` 2026.7.0, `dask` 2026.8.0, `numpy` 2.5.2, which
is what a fresh install resolves to today. The package floor is `xarray>=2023.1.0`, so
behaviour across that whole range is *not* established. That is one of the questions.

---

## Part 1 — Three claims in the current documents that are wrong

These come first because two of them change the design rather than correcting a
sentence, and because they are the kind of error this repository has already decided it
cares about. `CLAUDE.md` says to check a primary source rather than assert from memory.
These were asserted.

### 1.1 `np.clip` is not a universal function, and it silently un-chunks a dask array

`CLAUDE.md` and `design.md` both list `np.clip` among the "true ufuncs" the kernels may
be composed from. `design.md`'s section on the numerical guards then makes clipping the
the mechanism everything else rests on: clipping the `arcsin` argument is what turns a
three-way branch into a single arithmetic expression, and that is what keeps one piece of
code working on numpy, dask and xarray alike.

`np.clip` is not a universal function. `isinstance(np.clip, np.ufunc)` returns `False`.
It dispatches through the same protocol as `np.where` — the one the documents correctly
warn about.

What that costs, measured on a dask-backed `DataArray`:

| expression | result | attributes |
| --- | --- | --- |
| `np.clip(x, lo, hi)` | a `DataArray` wrapping a **plain numpy array** — the graph was computed | **all dropped** |
| `np.minimum(np.maximum(x, lo), hi)` | a `DataArray` wrapping a **dask array** — still lazy | kept |
| `x.clip(lo, hi)` (the method) | a `DataArray` wrapping a **dask array** — still lazy | kept |
| `np.where(cond, x, y)` | a bare **numpy array** — labels and laziness both gone | gone with the labels |
| `np.arcsin(x)` | a `DataArray` wrapping a dask array — still lazy | kept |

So `np.clip` computes the whole graph early *and* strips every attribute on the way. It
is a double violation: it costs the laziness the ufunc rule exists to protect, and it
costs the provenance the labeled layer exists to carry.

Two details make it worse than it first looks:

- **On plain dask, with no xarray involved, `np.clip` stays lazy.** I checked. Only the
  combination of xarray and dask fails, and that combination is what a consumer actually
  uses. A test written over dask arrays alone would pass.
- The numbers are identical either way. Nothing about the output is wrong except that it
  was computed too early, so no assertion about values can catch it.

**What I propose.** Write the guard as `np.minimum(np.maximum(arg, -1.0), 1.0)`. Keep
`design.md`'s argument about *why* clipping is the right move — that argument is
untouched and is the best thing in the document — and change only the spelling of the
operation.

Then add the test that would have caught this, which no document currently asks for.
My first phrasing was "pass a dask-backed input to every public function and assert the
output is still dask-backed". That is too narrow in two ways, and widening it costs
almost nothing because it is one parametrised fixture.

**Four input forms, not one.** The supported types are a numpy array, a dask array and a
`DataArray` — but a `DataArray` can wrap either of the other two, and those two behave
differently:

| form | type preserved | still lazy | attributes and coordinates |
| --- | --- | --- | --- |
| numpy array | assert | not applicable | not applicable |
| dask array | assert | assert | not applicable |
| `DataArray` wrapping numpy | assert | not applicable | assert |
| `DataArray` wrapping dask | assert | assert | assert |

Each row catches something the others cannot. The numpy-backed `DataArray` catches
metadata loss with no dask involved — `np.clip` strips attributes there too. The
dask-backed one is the only form that can catch a lost graph. And the bare dask array is
not redundant with it, because **the defect we found is a combination**: `np.clip` stays
lazy on bare dask and computes on dask underneath xarray. Neither component alone shows
it. That is the general lesson worth writing down — the risk lives in the combinations,
so the fixture enumerates combinations rather than types.

Including the plain numpy row is close to free, and its value is not universal-function
dispatch, which nothing threatens there. It pins the **return type**, which nothing else
in the suite necessarily asserts: a function handing back a `DataArray` for an array
input, or a zero-dimensional array where a scalar belongs, is a real defect with no other
guard.

**A fifth assertion, across the forms rather than within one.** Requirements says the same
computation must serve every supported input type. The executable form of that is:
**every form produces equal values on the same input, and the fixture input contains a
missing value.** That single assertion is worth more than the four above put together,
because it catches divergence nobody predicted. It already catches one:

```
input                  [1, 2, NaN, 4, 5]
  numpy array       -> [1, 3, NaN, NaN, NaN]
  dask array        -> [1, 3, NaN, NaN, NaN]
  DataArray/numpy   -> [1, 3,   3,   7,  12]     missing silently became zero
  DataArray/dask    -> [1, 3,   3,   7,  12]
```

Two answers where the requirement allows one. That is the accumulation defect in 3.4,
arriving on its own rather than waiting for somebody to read a docstring — which is what a
test is for. **Put a missing value in the shared fixture and leave it there.**

**What I do not propose, and originally did.** My first draft made
`isinstance(np.<name>, np.ufunc)` the rule. It is a useful check but it only answers in
one direction, so it cannot be the rule.

A **yes** settles the matter. Both xarray and dask intercept calls to universal functions
through a documented protocol, so a function that is one will keep labels, chunking and
laziness intact without this library arranging anything.

A **no** settles nothing. `np.cumsum` is not a universal function and behaves perfectly
well; `np.clip` is not one either and breaks. So a "no" means *go and check this one*,
never *do not use it*.

That is why the four-form fixture above is the rule and the `isinstance` check is a
shortcut: the fixture answers for every function, and the shortcut only clears the easy
ones.

### 1.2 xarray no longer drops attributes on arithmetic; it keeps the ones that agree

`CLAUDE.md`, `design.md` and the handoff all state that xarray drops attributes on
arithmetic by default, and each uses that to justify setting output metadata explicitly
in the labeled layer.

What current xarray actually does:

| operation | result |
| --- | --- |
| `a + b`, attributes agree | attributes **kept** |
| `a + b`, one attribute differs | the agreeing ones kept, the differing one **silently dropped** |
| `a * 2` | attributes **kept** |
| `np.arcsin(a / 10)` | attributes **kept** |
| `a.cumsum("time")` | attributes **kept** |
| `a.sum()`, `a.argmax("time")` | attributes **kept** |

The conclusion in the documents survives, and its reason gets stronger. If attributes
were dropped, a labeled layer that forgot to set them would return an array with no
metadata — visibly incomplete, and annoying. What actually happens is worse: a
degree-day array **inherits `units: "degC"` from the temperature it was computed from**,
and so carries a confident and false claim to be a temperature in Celsius. That is the
same shape as the mistake this library exists to prevent, one layer up.

Reductions keep attributes too, so this reaches further than the daily arithmetic. I
checked the engine: a stage-index array built by counting boundaries passed comes out as
`int8` **carrying `units: "degC"`**. A crossing-date array does the same.

**What I propose.** Keep the rule and replace its reason. The labeled layer sets output
metadata explicitly because **inherited metadata is wrong, not because it is absent** —
and state the rule over *every* output of *every* public function, not only the daily one.

**But not as "overwrite what no longer applies", which is how I first wrote it.** That
phrasing describes the output's metadata as the input's with corrections applied, and a
correction-based rule fails open: whatever nobody thought to correct survives, still
looking authoritative. It also invites the question "does this one need changing?", which
is the wrong question to be asking one attribute at a time.

The rule is **construct, never inherit**, and it splits cleanly along a line requirements
already draws:

- **Anything describing the values** — units, the long name, the method, the thresholds,
  the cutoff, the package version — is **built from what the operation did**, starting
  from nothing. It is never read off the input and adjusted.
- **Source provenance** — where the data came from, when it was fetched, what its
  content hash was — is **carried across untouched**, because carrying it is its whole
  purpose and this library never interprets it.

Two categories, opposite defaults: the first is rebuilt every time, the second is copied
every time. Nothing is inherited by accident, because nothing is inherited at all.

**And the derived value is sometimes the same as the input's, which is not a special
case.** Accumulating degree days does not change what the numbers are, so cumulative
degree days carry the same units as daily ones. Under "overwrite what no longer applies"
that reads as an exception to be remembered. Under "construct from the operation" it is
simply what the construction returns, and no one has to notice. What each output should
say is a table rather than a single answer, and 3.10 is that table.

The test that checks this is stated once, beside the table it checks against (3.10).

### 1.3 Per-date provenance is a coordinate, and arithmetic can drop it silently

This finding changes the design most, and it comes from reading `prism-climate`'s
implementation rather than its requirements — which is what this repository's list of
things not to assert from memory asks for.

`prism-climate` does **not** put per-date provenance in attributes. Its `_normalise.py`
promotes six fields — release date, grid count, provisional cutoff, dataset type,
content hash and fetch time — onto **coordinates indexed along `time`**. It does that for
a single date as well as for many, deliberately, so that a consumer never has to branch
on how many dates it asked for. Inside a `Dataset` those coordinates are prefixed with
the variable name, arriving as `tmin_content_sha256` and `tmax_content_sha256`.

`design.md` says the labeled layer passes through "the input's own" provenance, and means
attributes. Attributes are the half that mostly takes care of itself. Coordinates are the
half that needs code, because when two arrays disagree on a coordinate that is not an
index, xarray **drops it silently** — no warning, no error.

**Two corrections to my first draft, both of which narrow the problem.**

*It is only the disagreeing coordinates that go.* I originally wrote that
`(tmin + tmax) / 2` "comes back carrying `time` and nothing else". That was true of my
probe, which happened to contain one extra coordinate, and false in general. Measured:
with the content hashes differing and the release dates agreeing, the sum keeps `time`
and the release date, and drops only the hash. Of `prism-climate`'s six per-date fields,
only the content hash and the fetch time normally differ between `tmin` and `tmax` — the
rest are facts about the date and are identical for both. So the real loss is two
coordinates, not six.

*The path most consumers use is already safe.* When a caller loads through
`prism-climate`'s `to_dataset`, the coordinates arrive already prefixed by variable name.
Different names do not collide, so they survive arithmetic untouched. The silent loss
happens only when a caller assembles two single-variable arrays without going through
that path — which is a real thing to do, and worth handling.

A third correction, on what survives a reduction: I wrote that reducing along time
"returns an array with no coordinates at all". That is true only for a one-dimensional
input. Measured on a two-dimensional one, reducing along `time` keeps the spatial
coordinates and drops the ones indexed along `time`. The accurate statement is narrower:
**a reduction over time drops exactly the per-date provenance.**

**One more correction, and it is mine rather than the reviewer's.** I wrote that a caller
loading through `to_dataset` gets coordinates already prefixed by variable name, and
called that "the path most consumers use". The first half is right and I checked it: a
`Dataset` prefixes them for one date exactly as for many. The second half was an
assumption I never tested. Loading one variable at a time through `to_dataarray` — the
natural thing to do when you fetch one grid — returns the **plain, unprefixed** names, and
those are the ones that collide.

### 1.3.1 Settled: this library carries no per-date provenance

**Decided 2026-09-03: it does not.** My first two drafts proposed that this library carry
per-date provenance across its own arithmetic — capture the coordinates before computing,
rename them where the two inputs disagree, re-attach them afterwards. That is reversed, and
the reasoning is recorded here rather than quietly dropped, because requirements asks that a
reversal say what it reverses and why.

The short version, in the words it was settled in: per-date provenance does not mean much
once the numbers have been through this library, and it is far too hard to track well. The
long version is below, and it is the same conclusion reached from three directions.

**Provenance that crosses a transformation has to be one of two things.** Either the
library *interprets* it, and can therefore transform it correctly, or it is *opaque and
unchanged*, and survives precisely because nothing about it depends on what happened.
Per-date coordinates through a reduction over time are neither. Requirements says
pass-through provenance is never interpreted, so this library cannot know what any of it
means — and yet its meaning shifts underneath. On an input, a content hash is *this
value's* provenance. Attached to a crossing date computed from 240 days, it becomes
provenance of some of the inputs to that value, which is a different claim the array has
no way to make. Two hundred and forty hash strings hanging off one date per cell is not
provenance. It is freight.

**The machinery is out of proportion, and it is shaped like one data source.** Capture
before arithmetic, normalise names, resolve collisions, re-attach, then decide what every
reduction does to every field — in a library whose non-goals ask for something on the
scale of 150 lines of numpy. Worse, the shape of it is `prism-climate`'s: the prefixing
rule and the variable-name convention are that package's decisions, and requirements
excludes source-specific code permanently. A propagation subsystem built around one
source's coordinate layout is a larger violation than the attribute name in 3.9, which I
already flagged as one.

**A `Dataset` solves it better than a function can, and a real consumer found that
first.** By `Dataset` I mean xarray's one: an object holding several named arrays —
`tmin`, `tmax`, and the derived layers — that share one time axis and **one set of
coordinates between them**. That sharing is the whole point below. The alfalfa weevil application takes the plain values out of its weather cube,
computes on unlabeled arrays, and assigns the derived layers back onto the cube it already
holds — with a comment saying why: so that provenance travels with the derived layers
instead of being reattached by a caller who might forget. That arrangement beats
propagation through a function. The `Dataset` holds one set of coordinates shared by every
variable in it, so the collision this section is about **cannot arise**, and no code in
this library is needed to achieve it.

**What happens instead.**

1. **Do not carry per-date coordinates through this library's arithmetic.** Drop the
   capture-and-reattach machinery entirely.
2. **Carry nothing by default, let the caller name what to keep, and say loudly what was
   dropped.** Settled in review; the route there is worth keeping because two earlier
   answers were wrong in instructive ways.

   The first sketch listed the fields to carry — region, resolution, day definition,
   source version. That list is a set of `prism_`-prefixed strings written into a library
   whose non-goals exclude source-specific code permanently, and it would carry nothing at
   all from any other source.

   The second inverted it: name only your own attributes and carry everything else. That is
   source-agnostic, and it copies statements that stop being true. An attribute on an array
   reads as a statement about that array, and a PRISM `tmin` says `prism_element: tmin` —
   carried onto degree days, the array claims to be two different things at once, one of
   them wrong.

   **The library cannot tell which is which, and the caller can.** Deciding that
   `prism_element` is an identity claim while `prism_region` is context means understanding
   what those names mean, which is the one thing this library may not do. The caller chose
   the data source and knows its vocabulary. So this joins the input identifier and the gap
   policy as something the caller supplies rather than something the library guesses.

   **The default is to carry nothing.** Not "carry what the two inputs agree on", which was
   briefly attractive: an attribute whose value differs between `tmin` and `tmax` cannot
   describe something they share, xarray's own merge already drops exactly those, and on
   real arrays that removes `prism_element` and nothing else, for free. It is still the
   wrong default, because it is a heuristic that fails in both directions — a `tmin` and a
   `tmax` fetched at different moments disagree on the fetch time, so real provenance is
   dropped; and two inputs agreeing on something untrue of the output keep it. A default
   that is usually right is worse than one that is never wrong, because nobody checks it.

   Carrying nothing cannot state a falsehood. What it can do is lose provenance quietly,
   and that is what the warning is for.

   **Warn, listing what was dropped and how to keep it.** Something of this shape:

   ```
   ProvenanceWarning: 5 attributes on the input were not carried onto the result:
   'prism_climate_version', 'prism_day_definition', 'prism_element', 'prism_region',
   'prism_resolution'. This library cannot tell which of them stay true of a derived
   array, so it carries none unless asked. Pass carry_attrs=[...] with the ones to
   keep, or carry_attrs=[] to accept dropping them all and silence this.
   ```

   Three things that shape matters for. It **names the fields**, so the caller can paste
   the ones they want rather than go looking. It **says why**, so the behaviour reads as a
   decision rather than a limitation. And it **fires only when something was actually
   dropped**, so an input with no extra attributes is silent.

   **"Did not say" and "said none" are different, and the warning is what separates them.**
   Leaving the argument out means the caller has not thought about it, and they get the
   warning. Passing an empty list means they have, and they get silence. This is the
   tri-state discipline `docs/pitfalls.md` demands of return values, applied to an argument:
   absence is not a value. It also gives the caller a way to be quiet that is a recorded
   decision in their own code rather than a suppressed warning.

   Two details in the questions rather than settled here: what the argument is called — not
   `keep_attrs`, which is an established xarray parameter meaning something else, so
   `carry_attrs` or similar — and that the warning should be its own class so a caller can
   filter it, reusing the sibling package's `ProvenanceWarning` name for consistency across
   the pair.

3. **Accept an identifier from the caller and stamp it verbatim.** The caller knows what
   identifies its inputs — a manifest id, a destination path, a digest it already has.
   This library does not, and should not compute one; see below. One string, stamped
   without interpretation, meaning exactly the same thing after a reduction as before,
   which is the property the coordinates lack.
4. **Record the time span and the number of days.** Both are interpretable, both survive a
   reduction, and together they answer what people actually ask of an accumulated value.
5. **Write down the pattern that actually works.** To keep per-date provenance beside
   derived layers, add the layers to the `Dataset` that already holds the temperatures,
   rather than expecting a function to carry the provenance through. The provenance is
   already on that object; the new layers simply join it.

**Why this library must not compute the identifier itself.** Hashing the input's values
forces a lazily-chunked array to be computed, destroying the property section 1.1 exists
to protect. Hashing the upstream's own per-date hashes is cheap and lazy-safe and puts us
straight back into reading source-specific fields. Hashing only the shape, time span and
units is lazy-safe and weaker than it looks, and a weak identifier presented as a strong
one is the failure `docs/pitfalls.md` names. Taking it from the caller avoids all three.

**What this gives up, stated plainly.** A degree-day cube shipped somewhere its inputs are
not can no longer name the grids behind it, and cannot say how many of its days were
provisional. Both questions are answerable from the input cube, which is where they get
asked today: the consuming application decides data-quality suppression from its weather
cube, not from the degree-day layer. The caller's identifier is what keeps the two
linkable. If something turns out to genuinely need the detached answer, the thing to fix
is that the artifact was shipped without its inputs.

### 1.3.2 xarray drops a conflicting coordinate in arithmetic and refuses one in a `Dataset`

The same conflict is handled two opposite ways, which is worth knowing before relying on
either. Measured on two separately-loaded arrays whose content hashes differ:

```
(tmin + tmax) / 2                    returns, silently, without the coordinate
xr.Dataset({"tmin": ..., "tmax": ...})   raises MergeError naming content_sha256
```

The loud one is the `Dataset`. That is the right way round for the recommendation in
1.3.1 — a caller who assembles one by hand from two separately-loaded arrays finds out
immediately — but it carries a condition: **the `Dataset` has to come from the source
package's multi-variable loader, which prefixes the coordinate names.** Building one by
hand from two single-variable arrays does not work, and the error names the coordinate
rather than the cause, so it is worth documenting the path that works rather than leaving
people to find the one that does not.

---

## Part 2 — The section I think matters most: how the engine actually works

`design.md` says the engine's internals are not designed, and that they wait on the
cohort question settling in the consuming application. I think that wait is unnecessary,
because the shape falls out of what requirements already fixes.

### 2.1 The claim, built up from numbers

An earlier draft stated this as three abstract sentences and it did not carry. Here it is
from the bottom, with generic requirements — four stages needing 100, 50, 75 and 120 degree
days. They are round numbers chosen to be readable, not any species.

**The obvious model is a counter you reset.** Each day, add that day's degree days to a
counter. When the counter reaches what the current stage needs, subtract that requirement,
move to the next stage, and keep the leftover. That is a loop, and it carries state: which
stage, and how much banked.

**The observation is that you never have to subtract.** Let the counter climb and never
reset it. A stage then stops being something to track and becomes a range on that one
number:

```
     0 to 100   egg
   100 to 150   instar 1
   150 to 225   instar 2
   225 to 345   instar 3
   345 and up   past the last stage
```

Those boundaries are the running sums of the stage requirements: 0, then 0+100, then
0+100+50, and so on. So the question "which stage is this?" becomes "how many boundaries
has the running total passed?", which needs no loop and no per-cohort state.

Two things follow immediately. Requirements insists that a cohort finishing a stage partway
through a day carries the leftover heat into the next stage rather than discarding it —
here there is no subtraction to discard it, so the requirement is met by the absence of an
operation rather than by code that has to be right. And the arithmetic is a comparison,
which applies to a whole grid at once.

**Now the cohorts.** A cohort that overwintered partly developed does not start at zero.
One that is already an instar 1 with 30 degree days banked sits at 100 — where instar 1
begins — plus 30, so 130 on that same ruler. A fresh egg sits at 0.

Both then move along the **same** ruler by the **same** amount each day, because they are in
the same field feeling the same weather. Only their starting points differ.

Say the season accumulates 150 degree days. **Both cohorts advance by that same 150** —
same field, same weather — so both bars below are the same length. They start in different
places, so they finish in different places, and that is the entire mechanism:

```
0                   100       150            225                     345
|                   |         |              |                       |
 egg                 instar 1  instar 2       instar 3

[=============================>                        cohort A: 0 + 150 = 150, ends in instar 2
                          [=============================>   cohort B: 130 + 150 = 280, ends in instar 3
```

Equal length, different start, different finish. Nothing about cohort B's *rate* differs
from cohort A's — it was simply further along when the season began.

**So a cohort is not a small machine with its own state. It is a starting position — one
number**, which this document calls its offset. That is the whole claim, and everything in
the rest of Part 2 is a consequence of it.

Stated once more compactly, now that the picture is in place:

1. One base temperature for every stage means one accumulated total serves the whole ladder.
2. Per-stage requirements add up to the boundaries on that total.
3. A cohort is that total plus a constant.
4. Its stage is how many boundaries the sum has passed.

**Move the ruler, not the data — inside the library only.** One consequence is worth
stating here because the obvious reading of "a cohort is the total plus a constant" leads
to the expensive version. Asking
whether `offset + total` has passed a boundary is the same question as asking whether
`total` has passed `boundary - offset`, and the second never touches the cumulative array:
the offsets stay scalars and the boundaries move instead. The first allocates a copy of the
whole cumulative array per cohort, which at production extent is exactly the memory
blow-up the first consumer's own boundary rule exists to prevent. Measured on a stand-in
grid, five cohorts cost five copies one way and none the other, for identical answers; and
the two spellings agreed on 200,000 randomly generated exact-boundary landings, so the
cheaper form is not buying a floating-point difference.

**This never surfaces.** Settled in review, and worth writing into the document rather than
leaving to whoever implements it: a stage boundary is a fixed biological quantity, and the
way a caller thinks about it — "has this cohort's accumulated heat plus its offset passed
150?" — is the correct way to think about it. Shifting the boundaries is an internal
arithmetic convenience with no place in the public interface, the documentation, or the
examples. In particular **the library takes one stage ladder, never a per-cohort variant of
it.** Asking a caller for several shifted copies of their ladder would expose an
optimisation as a modelling concept, and it would break the property in requirements that a
parameter set is the thing a citation attaches to.

**What this buys.** Accumulate the season once, then ask each offset which boundaries it has
passed. One cohort and fifty run the same code — fifty numbers rather than one — so the
"one engine, never two code paths" rule holds because there is no second path to write. And
because comparison and addition are universal functions, a lazily-chunked input stays lazy
through the engine for the same reason it does through the daily arithmetic (1.1).

**What breaks it** is in 2.7, and it is worth seeing from here: give different stages
different base temperatures and there is no longer one ruler. Each stage would measure heat
on its own scale, so the stages cannot be laid end to end and the running sums mean nothing.

### 2.2 I checked this rather than asserting it

I wrote the literal reading of requirements — a day-by-day loop that adds the day's
degree days to a banked age, advances the stage when the age reaches the current stage's
requirement, subtracts, and repeats — and compared it against the offset form over 4,000
randomised trials: 2,000 with continuous daily values and random starting stages and
ages, and 2,000 built from values landing exactly on boundaries. **Zero mismatches.**

The review added three cases I had not tried, and all three agree: a stage whose
requirement is zero, a cohort starting in the final stage, and a cohort starting with a
large banked age.

**A correction on the first of those.** An earlier draft said a zero requirement makes the
stepping loop spin forever, and used that as an argument for the offset form. That is
wrong, and I found it wrong by running it: the loop advances the stage on every pass, so a
zero requirement is consumed once and the loop moves on. Both forms terminate and both give
the same answer. The claim was reasoned rather than tested, which is the failure
`CLAUDE.md` warns about, one paragraph after a section arguing for testing rather than
reasoning.

What the case actually raises is a parameter question rather than an engine one, and it has
been settled: **a stage requiring no development is refused when the parameters are built.**
A stage every cohort passes through instantly is not biologically possible, so it is a
mistake in a parameter file rather than a claim about an insect. Every stage requirement
must be greater than zero, checked at construction, needing no data. This is the same rule
the consuming application already applies from the other direction — its ladder must ascend
and its boundaries must be distinct, which is this rule stated on cumulative values.

**Its sibling is a warning rather than a refusal: a cohort advancing more than one stage in
a single day.** Also not biologically plausible, but not impossible to produce honestly, so
the two cases get different treatment.

Detection is cheap, and rides on an array the caller already asked for: take the difference
along time of the stage output and look for a step of two or more. Measured on a ladder
whose shortest stage needs 20 degree days, a single day delivering 110 crosses three
boundaries at once, and the step shows `3`.

Three things about the warning matter more than the check.

**It must never be an error.** A short stage and a hot day can do this with nothing wrong —
whether it is an error depends on how finely the caller divided their species' development,
which is their business. What the jump really indicates is a ladder whose stages are finer
than the daily resolution of the weather, and that is a judgement, not a fault.

**It reports what was seen, not what caused it.** `docs/pitfalls.md` records this being got
wrong next door: a message that named a cause was an inference, it was wrong the first time
anyone hit it, and it sent the reader off to test something healthy. So the message says
that a cohort advanced three stages between two days, and how short the shortest stage was
relative to the largest daily value. It does not say the ladder is wrong.

**Reducing it to a single yes-or-no costs a computation on a lazily-chunked input**, in the
same way the abandoned gap check would have (question 10). The difference is that here the
array being examined is one the caller asked for and will realise anyway, so the check is
free at the point the result is used, and expensive only if something asks for the warning
earlier. Where exactly it fires is an implementation detail worth settling when the engine
is built, not now.

I propose that comparison becomes a permanent test, with the naive loop kept in the test
suite as the thing being compared against. Two honest limits on what it proves. First,
both implementations are ours, so it shows they agree, not that either is right;
requirements already draws that distinction and demands published values as well.
Second, and less obvious: **both share my choice of comparison operator**, so no amount
of agreement between them can settle the question in 2.4.

### 2.3 Daily degree days are never negative — settled

An earlier draft made this an open architectural question, because the offset form and a
stepping loop disagree when a daily value is negative: the loop ratchets and holds its
stage, while the offset form walks a cohort back down the ladder.

**Settled in review: a day's degree days have a lower bound of zero, so the accumulated
total never decreases.** The reasoning is biological rather than numerical — an insect does
not undevelop, so a model whose accumulated physiological age can fall is modelling
something that does not happen. Whatever a formula does with a very hot day, the answer for
this library is floored at zero.

Two consequences. **The offset form is unconditionally correct**, so 2.1 needs no caveat and
the disagreement above cannot arise. And **the first-crossing search means what it says**:
on a total that only climbs, "the first day it passed the boundary" and "is it past the
boundary now" are the same question, which is not true on a total that can fall.

**What is left for the source reading is verification, not decision.** Requirements already
blocks the three cutoff definitions on reading the UC IPM documentation. That reading should
now confirm that each method-and-cutoff pair produces a non-negative daily value — the
simple average is defined with a floor at zero and plainly cannot, and the intermediate
cutoff, which subtracts what accrued above the upper threshold, is the one to check. If a
published form genuinely can go negative, **raise it rather than silently flooring it**: it
would mean the published method and this library's stated property disagree, and that is a
finding to surface, not a difference to bury in a `maximum` call.

### 2.4 Two conventions the documents disagree about, which no test can settle

The review found these and it is right that they need deciding in words.

**Does a cohort exactly at a boundary count as having crossed it?** Requirements says a
cohort advances when its age *exceeds* the requirement, which is strict. The consuming
application says the opposite in as many words: its ladder documents inclusive lower
bounds, so a pixel exactly at a boundary has crossed. Both cannot be right, and the
difference is a whole stage for any cell that lands exactly on a boundary — which, with
integer thresholds and accumulated floats, is rarer than it sounds but not rare in
fixtures and tests.

**Can a cohort advance more than one stage in a day?** Requirements' wording is
singular. A warm day against a coarse ladder can cover several stages:

```
requirements [10,10,10,10], daily [35, 5, 5]
  one advance per day  : [1, 2, 3]
  advance while able   : [3, 4, 4]
  offset form          : [3, 4, 4]
```

The offset form matches the second reading only. That is almost certainly what was meant
— a cohort cannot be held back by the calendar — but three stages of divergence is not a
rounding difference, and the document should say which reading is intended rather than
leave it to whoever writes the loop.

### 2.5 How many requirements go with how many stage names

The offset form forces a question a stepping loop can leave vague: a cohort's position can
land past the last boundary, and something has to be there. It is not hypothetical —
requirements explicitly lets a caller supply a cohort that starts there, and a warm season
puts one there anyway.

If the position past the top has no name, the population stops adding up:

```
offsets [5.0, 55.0], weights [0.5, 0.5], four stages
  stage indices -> [0, 4]              (valid range is 0..3)
  distribution  -> [0.5, 0, 0, 0]      sums to 0.5, not 1
```

That breaks the property test requirements asks for, that the weights sum to one.

**The question is how many requirements go with how many names**, and the two readings
differ in a way worth seeing.

*N requirements for N stages.* Each requirement says what it takes to leave that stage, so
completing the last one moves a cohort somewhere. Four requirements give five reachable
answers for four names, and the fifth is unnamed — the case above.

*N stages, N-1 requirements.* The last stage is terminal: no amount of heat leaves it. Four
stages, four answers, all named, and a cohort that reaches the last one stays there however
hot the rest of the season.

**They differed only over generations, and that argument has since gone.** A requirement for
the final stage is meaningful only if something follows the last stage — which, for an
insect with more than one generation a year, would be the next generation. So the first
reading existed to keep a wrap-around possible.

It is not needed. A species with several generations is described by listing the later
generations' stages in the ladder (question 8, settled), so the ladder is always a line and
never a circle, and nothing follows the last stage by construction.

**So the rule is: one more stage name than there are requirements.** The last stage
absorbs, no unnamed state can arise, and the caller decides how far the ladder goes by how
many stages they name. One invariant, checked where the parameters are built (3.5), and it
matches what the one real consumer already does — as many names as stages, one fewer
threshold than names.

An earlier draft of this section offered "a terminal absorbing state" and "an implicit final
stage" as two options. They are the same thing said twice, which review caught. It also
offered refusing an out-of-range cohort at construction, which does not work: that checks a
starting position, and a cohort can leave the top of the ladder in the middle of a season.

### 2.6 Missing values: gaps are refused, but absent cells still have to behave

Two decisions in review changed this section, and the second one does not do what it looks
like it does.

**Gaps in the input are refused rather than handled** (3.4). Filling a hole in a weather
record is neither this library's job nor the fetching library's; it belongs to the
application that consumes both and knows how much absence it can tolerate. So an input with
a hole in it is rejected at the door, and the three-way policy an earlier draft proposed —
propagate, treat as zero, or raise — collapses to the last one.

**That does not remove the missing-value problem, because not every absent value is a gap.**
Every real gridded product is absent outside its domain: ocean, beyond the state boundary,
outside a polygon the caller masked to. Those cells are absent on every day of the season,
correctly and permanently, and refusing them would refuse every real grid.

So the check has to separate the two, and it can, without interpreting anything:

> **For each cell, either every day is present or every day is absent.** Partial coverage
> along time is a gap and is refused. A cell absent throughout is a mask and is accepted.

**And a masked cell still reaches the ladder, where a missing value stops propagating.**

This is worth spelling out, because it looks like it contradicts the rule that a missing
value in gives a missing value out. It does not — the rule holds everywhere the chain is
doing arithmetic, and the ladder is the one step that is not. It asks a question:

```
missing + 5        -> missing        arithmetic carries it
missing >= 150     -> False          a comparison does not
missing <  150     -> False
```

Read those last two together. The value is reported as neither above nor below the
threshold, and no real number is both — so that `False` is not an answer. It is "unknown"
forced into a type with only two values, because a boolean has no missing. Counting how
many boundaries a value has passed then returns zero, which is a perfectly valid stage
index, and the cell arrives as the first stage. Measured: the ocean is reported as `egg`,
confidently.

So "missing in, missing out" is the rule, and the repair below is how the ladder keeps it.
It is needed at exactly one place in the pipeline — where floats being added become
integers being counted — and everywhere else propagation is free. That is also why the
repair is spelled as an addition: arithmetic is the only operation that carries a missing
value, so putting one back means doing some. Requirements says missing propagates and is never treated as a value;
`docs/pitfalls.md` says never report "unknown" as a definite answer. The obvious
implementation does both.

The repair stays inside the universal-function rule:

```python
stage = sum((total >= b).astype(float) for b in boundaries) + (total - total)
#   totals    [5.0, nan, 35.0]
#   naive     [0,   0,   3]      <- absent became the first stage
#   repaired  [0.0, nan, 3.0]    <- absent stays absent
```

Adding `total - total` propagates the missing value and forces a floating-point result,
using nothing but universal functions.

**What refusing gaps does buy** is that this is now the *only* place missing values arise,
and they arise in a shape that is uniform along time. A cell is either present for the whole
season or absent for it, so nothing needs to reason about a total that is valid up to day
90 and missing afterwards. That kills the hardest version of the problem — including the
question of what a first-crossing date means when the record stops partway.

**What still needs deciding** is how the stage output says "absent", which is question 6.
The arithmetic above produces a floating-point array; a small integer has no missing value,
so an integer output needs a reserved value. That question survives this decision unchanged.

### 2.7 The boundary that breaks the offset form, which is a useful consistency check

The offset form works because one accumulator serves the whole ladder. Give different
stages different base temperatures and it collapses: degree days then accrue at different
rates depending on which stage a cohort is in, so a cohort's progress stops being a
function of one shared total, and a daily loop becomes necessary.

That is precisely the change `future-work.md` already describes as a redesign rather than
a parameter change. The two arguments agree, which is reassuring, and the design document
can now say concretely *what* the redesign is: the loop comes back.

### 2.8 How cohorts are stored, and what the offset form really costs

The concept a caller sees stays what requirements says — stage, banked age, weight.
Internally I propose two parallel one-dimensional arrays, `offsets` and `weights`,
because the engine stays vectorised that way and a list of objects would not.

**My first draft claimed the reduction to an offset is lossless and reversible. That is
false, and the review produced counterexamples.** Two different starting states can
produce the same offset, so the offset cannot always be turned back into the state it came
from. It goes wrong at the boundaries:

```
requirements [10,10,10,10]
  (stage 3, age 25.0) -> offset 55.0 -> (stage 4, age 15.0)   not the identity
  (stage 2, age 10.0) -> offset 30.0 -> (stage 3, age  0.0)   not the identity
  (stage 1, age 10.0) and (stage 2, age 0.0) -> both offset 20.0, indistinguishable
```

The accurate claim is narrower and still worth making: **the reduction is faithful on the
interior of every stage, and it normalises a boundary state to the later stage.** A caller
who supplies a banked age at or beyond its own stage's requirement gets it silently
renormalised — and requirements permits exactly such a state, because the caller supplies
the initial condition and the library must not guess at it. So the design has a decision
to make: refuse that state at construction, or absorb it and say so. I lean to refusing,
because a silent renormalisation of someone's field observation is the kind of thing that
is discovered a season later.

What survives unchanged is the reason the representation is right at all. It handles the
case that drove the whole architecture: cohorts differing in *which stage they are in*,
not only in age within one stage. The design context notes call this the requirement that
a distribution over stage durations cannot express — a cohort that overwintered as a larva
rather than an egg is simply one with a larger offset, and nothing special is needed.

---

## Part 3 — The rest of what I propose `design.md` should contain

### 3.1 `time` is the only dimension this library names

Everything else broadcasts. A grid, a single point, several points, an ensemble — the
library never asks and never branches.

This deserves an explicit rule because `docs/pitfalls.md` predicts the opposite failure
and is right to. `prism-climate` returns `(time,)` for one extracted point and
`(time, point)` for several, and the pitfall it names is a consumer branching on how many
points it happened to ask for. If `time` is the only named dimension, that branch never
gets written and the pitfall does not reach us.

### 3.2 Which outputs are dense over time, and which are reduced

This needs deciding before signatures, because it is a memory decision, and the consuming
application has already been killed once by one.

**The arithmetic, corrected.** My first draft paired the consuming application's measured
figure with the wrong number of days. The application measured 495 MB for a season, and
that season is 240 days, not 365. Both counts, for its grid of 688 by 750 cells in single
precision:

| season | one variable | five stage planes |
| --- | --- | --- |
| 240 days | 495 MB | 2.48 GB |
| 365 days | 753 MB | 3.77 GB |

Either way a dense per-stage distribution cannot be the default output, and 2.6 makes it
worse: a stage output that must admit a missing value cannot be an 8-bit integer, so the
dense stage index costs four times what I first assumed.

**The framing was also a false choice, and the review is right about that.** A dense
distribution does not have to be materialised as one floating-point plane per stage. With
cohort counts in single digits it is reconstructible from the cohort offsets plus the
cumulative array, and per-cohort crossing rasters are two-dimensional. So the honest
statement is not "the distribution is a query rather than an output" — it is that **the
engine returns the cohort offsets and the cumulative axis, and the distribution is a
cheap derived view over any selection of times, including all of them.** The dense case is
expensive rather than unavailable.

That keeps requirements' primary output primary, which my first draft did not, and it
keeps the rule that the simple entry point's result must be a projection of the engine's
straightforwardly testable.

| output | shape | notes |
| --- | --- | --- |
| stage index | dense over time, or derived on read; see 2.6 for how it says "unknown" | meaningful for one cohort |
| crossing time per boundary | reduced over time: one value per boundary per cell | the phenology question people actually ask |
| weighted stage distribution | a derived view over whichever times are asked for | requirements' primary output; dense is allowed and costly |

### 3.3 Crossing times: three states, and a shape that does not vary

**"Never crossed", "crossed on this date" and "cannot say" are three different answers.**
The consuming application learned the first distinction and wrote it down: "this stage
does not occur here this year" is not "it occurs in December", and a rule that fires on
the second is wrong. Section 2.6 adds the third: a cell whose input was missing has not
failed to cross, it is unknown, and collapsing it into "never" is the mistake
`docs/pitfalls.md` records happening next door — twice, the second time one line from the
fix.

I propose `NaT` on the labeled path for "never", since a missing datetime is exactly what
it means, and a separate explicit answer for "unknown". No sentinel integer, and never the
final day standing in for anything.

**The output always carries a boundary dimension**, even when one boundary was asked for.
Never let the shape of an answer depend on how many things were requested, because the
single-item branch is the one nobody exercises.

### 3.4 Accumulation

This section grew after review, because two of the three problems in it were invisible to
me and one of them is a requirements violation hiding in a keyword default.

**Do not use `DataArray.cumsum` as it comes.** It defaults to skipping missing values,
which for floating-point data means treating them as zero:

```
input                              [1, 2, NaN, 4, 5]
  DataArray.cumsum("time")      -> [1, 3,   3, 7, 12]    missing treated as zero
  DataArray.cumsum(skipna=False)-> [1, 3, NaN, NaN, NaN]
  np.cumsum                     -> [1, 3, NaN, NaN, NaN]
```

Three things break at once, and all of them silently:

- Requirements says never treat missing as zero. The default does.
- It ships one of the three gap policies that I argue below must be a required choice,
  by picking it for the caller through a keyword nobody wrote.
- It breaks the guarantee that one computation serves every input type. The numpy path
  propagates and the labeled path does not — the same code, two answers, chosen by input
  type. That is exactly the property the whole ufunc discipline exists to protect.

So: pass `skipna=False` explicitly, always, and let the gap policy be the only thing that
decides what happens to a hole.

**Accumulate in double precision even when the input is single, and the reason is
reproducibility rather than tidiness.** dask sums a chunked scan in a different order than
numpy does, so in single precision the answer depends on chunk layout:

```
365 single-precision daily values, cumulative, by chunk size along time
  whole            5837.5825      matches numpy exactly
  128-day chunks   5837.5830      differs by 0.0015
  32-day chunks    5837.5840      differs by 0.0024
double precision, every chunk size          identical
```

A stage boundary landing within 0.002 of a cell's total therefore flips on a rechunk. The
release policy in `CLAUDE.md` says a change that moves numbers is never a patch — and a
rechunk is not even a change to this library. The consuming application independently
chose single-precision daily values with a double-precision running total; this is why
that was right.

**Gaps are refused, not handled.** Settled in review, and it reverses an earlier draft that
proposed a required three-way policy — propagate, treat as zero, or refuse. The reasoning:
repairing a weather record is not this library's job and not the fetching library's either.
It belongs to the application that consumes both, because how much absence is tolerable is
a property of what the answer will be used for, not of the arithmetic. Recorded as a joint
decision across both packages, and revisitable.

So there is no gap policy, no argument, and no naming question. There is a check, and
input that fails it is refused.

**The check has to tell a gap from a mask, and one rule does it.** Every real gridded
product is absent outside its domain, permanently and correctly, so "no missing values"
would reject every real grid (2.6). The rule that separates them without interpreting
anything: **for each cell, either every day is present or every day is absent.** Partial
coverage along time is a gap. Absent throughout is a mask.

**A missing row is a gap too, and a cheaper one to find.** A time axis that skips days
accumulates as though they were consecutive, and no examination of the values reveals it,
because there is no missing value to find:

```
dates 1 Mar, 2 Mar, 9 Mar, 10 Mar -> cumulative [10, 20, 30, 40]
the six-day hole contributes nothing and is never reported
```

This one is found by looking at the time coordinate rather than the data, which matters for
the cost below.

**The input is daily, and that is a rule rather than an assumption.** Raised in review, and
worth stating outright because the sibling package will happily serve monthly grids — it
reads the timestep from the shape of the date token — so a caller can produce one without
doing anything unusual.

Degree days computed from a month's average temperatures are not the sum of that month's
daily degree days, and the gap is not small. Measured against a synthetic month of thirty
days at a base of 10, with the month's mean varied:

| month's mean | sum of daily | from monthly means | error |
| --- | --- | --- | --- |
| 9 | 61.1 | 0.0 | **-100%** |
| 10 | 79.9 | 8.3 | **-90%** |
| 12 | 121.4 | 88.5 | -27% |
| 16 | 219.0 | 209.3 | -4% |
| 24 | 449.4 | 449.4 | -0% |

**The error is worst exactly where the answer matters.** It disappears once a month is
clearly warm, and it is total when the mean sits near the base — because a monthly figure
cannot see a warm spell inside a cold month, or cold days inside a mild one. A month whose
mean is near the base is the start of the season, which is where a phenology model is
anchored and where every later prediction inherits its error. So the regime in which
monthly input is harmless is the regime in which nobody needs it.

**This is a rule the repository already has, on a different axis.** `CLAUDE.md` excludes
spatial aggregation because degree days are a nonlinear function of temperature, so
averaging first and computing second differs from computing first and averaging second.
Aggregating over time is the same argument, and it carries across word for word.

Three more things break independently of accuracy: a degree *day* assumes a day, so a
monthly value silently stands for twenty-eight to thirty-one of them; the double-curve
methods need the following day's minimum, which a month does not have; and a stage crossing
inside a month cannot be dated more precisely than the month.

So the daily time-axis check below is not only a gap check — it is what enforces this — and
its message should say so, since a caller handed a rejection of monthly PRISM data deserves
to know it is a correctness rule rather than a missing feature.

**What is not being said** is that monthly data is useless for degree days. Published work
does estimate them from monthly values, by fitting a curve through the monthly means and
integrating. That is a *different method* with its own assumptions, not these methods fed
different data, and implementing one would need the same primary-source reading requirements
demands of every other method. It belongs in `docs/future-work.md` as a deferred capability
rather than here as a limitation.

**Check the time axis; propagate the values.** The two halves of "no gaps" have very
different costs, and only one of them needs paying. Examining the time coordinate is free —
a handful of dates, no data read — and it is the only way to catch a skipped day, since
nothing is missing from the values to give it away. `prism-climate`'s stacking sorts dates
but does not fill holes, so this check has to live here, and it is always on.

Examining the *values* would not be free: finding a cell that is present on some days and
absent on others means reading every one, and reading a lazily-chunked input computes it.
It is also unnecessary. A missing value propagates (2.6), so a hole makes that cell's answer
missing from the hole onward — visible in the output rather than hidden in it. There is
nothing to find in advance.

**Chunking is documented, not managed.** Daily calculation is elementwise, so chunk layout
barely matters; accumulation is a scan along time, so an array chunked along time is slow
and one that is contiguous is not. Say so, and do not silently rechunk on the caller's
behalf. The double-precision rule above is what keeps that advice from changing anyone's
numbers.

### 3.5 The two parameter objects, and how the pairing is checked

My first draft listed this section and then never wrote it, which the review caught. It is
the thing requirements is most emphatic about, so it should not have been the gap.

Requirements fixes the behaviour: one object holds what turns weather into development —
base temperature, upper threshold, method, cutoff, biofix rule — and a second holds what
turns development into life stages, the per-stage requirements and event thresholds and a
citation. They are bound, and construction refuses a mismatched pair, because event
thresholds mean nothing apart from the base temperature and method that produced them.

What the design has to decide, and what I propose:

- **What the version identifier actually is.** I propose a content hash over the
  accumulation object's fitted values, not a hand-written string, because a hand-written
  one drifts the first time somebody edits a threshold without bumping it. The stage
  object records the hash it was derived against.
- **Where the refusal happens.** At construction of the *stage* object, since that is the
  one making the claim about what it was derived against. It cannot be at first use: a
  mismatch discovered mid-season is a mismatch discovered too late.
- **Both objects are frozen, and the fitted values are unreachable except through them**,
  which is what makes the citation mean anything.
- **The pairing check is not a units check.** Both can be right about units and still be
  the wrong pair. Two failures, two exception types.
- **Every stage requirement must be greater than zero** (2.2). A stage needing no
  development is not biologically possible, so it is refused here rather than handled
  downstream. Cheap, needs no data, and catches a whole class of parameter-file mistake at
  the only point where the numbers are all in one place.

### 3.6 Biofix resolves outside the engine

Requirements says biofix is a rule rather than a date — a fixed calendar date, an observed
event, or the completion of a preceding stage — and that the parameter object carries it,
so the numbers stay bound to the convention they were derived under.

Requirements also says the pure computation is unaware of dates, and the design context
document is emphatic that only an observation can anchor a season, which this library does
not have and must never invent.

So the parameter object **carries** the rule, and a separate step **resolves** it to a
position on the time axis, taking whatever observation the rule needs and raising when the
rule needs one and none was supplied. The engine then receives an already-resolved start
and stays free of dates.

One thing to state explicitly, because requirements is wary of a second door into the
computation: **the resolver is not a computation path.** It returns a position on an axis
and cannot reach the kernels. It is a public function that does no arithmetic on
temperature.

### 3.7 Errors

A small hierarchy under one root exception, with each member also inheriting from whichever
built-in fits — so a caller who writes `except ValueError` still catches a units failure,
and a caller who wants to tell a data problem from a calling mistake can do that too.

That distinction is the one any automated consumer needs. A scheduled job that hits a
failure has two sensible responses — repair the input and retry, or stop — and which one
is right depends on whether the data was bad or the call was. A job that cannot tell them
apart either retries a bug forever or gives up on a transient gap. So the difference has
to be carried in the exception type rather than in the message text, which is a fact about
unattended callers in general rather than about any one of them. The alfalfa weevil
application is simply the instance we can point at, and `prism-climate` already works this
way, with a root error and a dozen subclasses, so the pair stays consistent.

Rough shape: a root error; then, for "the data is wrong", a failure raised when units are
missing or disagree and a failure raised when a required contract attribute is absent; and
for "the call is wrong", a failure raised for an unrecognised method name and a failure
raised when the two parameter objects were not derived against each other.

One thing to add that the review is right about: the taxonomy needs a way to say **"cannot
answer"**, not only "wrong". The same tri-state discipline `docs/pitfalls.md` demands of
return values applies here.

### 3.8 The module layout, and typing at the boundary

`design.md` lists five private modules, and its `_engine` entry already claims cohorts,
the stage ladder *and* accumulation. So the layout grows by **one** — a module for the two
parameter types and the check that binds them. Whether accumulation and crossing detection
split out of `_engine` needs an argument I do not have; splitting because a module is
getting long is not one.

Plus the empty `py.typed` marker that `docs/pitfalls.md` asks for, with its warning
attached: the marker has to be checked in the *installed* copy, because one that exists
only in the source tree looks correct locally and reaches no consumer at all.

And one consequence of shipping types that nobody has written down. A single public
function taking a numpy array, a dask array or a `DataArray` and returning "the same type"
has a union return as far as a type checker is concerned, so every consumer running strict
checking is forced into a cast at every call. That makes the marker nearly worthless in
practice. The design should commit to overloaded signatures on the public entry points —
one per input type — while saying plainly that the routing underneath is one
implementation, not three.

### 3.9 The core contract attributes, by their real names

Requirements lists "read `prism-climate`'s attribute names from its implementation" as a
blocking item. I have now done that, so it can be recorded and the item closed.

`prism-climate`'s implementation defines its contract core as exactly two attributes:
`units` and `prism_day_definition`. It refuses to produce an array missing either.
Everything else it stamps is pass-through provenance, which matches this repository's
requirements exactly.

The concrete values a consumer will see: `units` is `"degC"` for both temperature
variables, and `prism_day_definition` is the string
`"24h ending 1200Z on the labeled date"`. Treat that string as opaque — compare the two
inputs for equality and require it to be present, but never parse it.

**The name is a genuine conflict with a permanent boundary, not merely awkward.**
Requirements excludes data-source-specific code permanently, and lists PRISM by name.
A `prism_`-prefixed attribute name hardcoded in the labeled layer is data-source-specific
code, however thin. `prism-climate` says the prefix is historical, that renaming it is a
contract change, and that it deliberately did not make one.

So I propose this as a recommendation rather than a lean: **read a neutral
`day_definition` when present, fall back to the prefixed name, and document the fallback
as a temporary bridge with a stated expiry** — the neutral name being added next door.
Question 3 asks you to confirm it, because it needs the other package's maintainer.

Two more things the design must respect, both read from the implementation:

- **Three provenance fields may be absent.** When the metadata service is unreachable at
  fetch time the grid still arrives, but the release date, grid count and provisional
  cutoff are **omitted** rather than filled with a placeholder. Absence of pass-through
  provenance must never make an array unusable.
- **Absent is not a value.** `docs/pitfalls.md` records the sibling package shipping a bug
  where "unknown" was reported as a definite answer, and then a second bug one line from
  the fix, because `not None` is `True`. Anything here that can be asked a question it
  cannot answer needs a type that admits it.

### 3.9a What can and cannot be established about the cohort path

Three facts about testing the cohort machinery belong in a design document, because each
one changes a decision rather than a test. The list of assertions that follows from them
does not, and is in Appendix A for the reason given there.

**No external reference exists for multi-cohort behaviour.** DDRP publishes cohort
parameters but not the per-cell outputs that would let anyone reproduce a result, and
nothing else found publishes a multi-cohort prediction. Requirements forbids manufacturing
a reference value, so the position to state plainly is that **validation against published
values happens at one cohort**, where published models apply, and multi-cohort behaviour is
established by internal consistency alone. Those are different kinds of assurance and the
suite must label them as requirements already demands. This is a design fact because it
bears on whether the cohort path should ship at all, and on how its documentation should
describe the confidence behind it.

**A deliberately naive implementation is kept in the test suite.** A day-by-day stepping
loop — the literal reading of requirements — exists to be compared against. That is a design
decision rather than a test detail: it means maintaining a second implementation of the same
arithmetic on purpose, which the "one engine, never two code paths" rule otherwise forbids.
The distinction is that this one is never shipped and never called by anything but the tests,
and its whole job is to disagree if the fast form drifts.

**The cohort path will ship without a user.** The first consumer is served by a single
cohort at zero banked age, and its own notes say its ladder classifier may well be
permanent. Requirements keeps an interface on 0.x until something real has exercised it, so
the cohort entry point stays explicitly unsettled, and the documentation should say so.
Tests check behaviour against our understanding of it; they cannot show the interface is one
anybody wants, and no amount of them substitutes for a caller.

**One question blocks a test rather than the other way round.** A cell absent throughout
produces no stage for any cohort — but is that cell's stage distribution missing in every
stage, or zero in every stage? It must not be all the weight in the first stage (2.6). Until
that is decided the test cannot be written, and it is question 6 rather than a testing
matter.

---

### 3.10 What each output says it is

Section 1.2 says the labeled layer builds an output's descriptive metadata from what the
operation did, rather than inheriting the input's. That says where the values come from and
not what they are, and what they are is not one answer: this library returns at least six
different things and they do not share a unit.

The sibling package's design document has a table saying where every value on its output
comes from. Ours needs the same table, and this is the material for it.

| output | what it is | proposed `units` | other metadata |
| --- | --- | --- | --- |
| daily degree days | a temperature excess over one day | see below | method, base, upper, cutoff |
| cumulative degree days | the same, summed | the same as daily — summing does not change what the numbers are | plus the accumulation start and the gap policy used |
| stage index | which stage a cell is in | none — it is a category, not a measurement | the stage names, and what the reserved value means |
| weighted stage distribution | a fraction of the population | `"1"`, the conventional spelling for dimensionless | the stage each entry refers to |
| crossing time | a date | none; a datetime carries its own | the boundary each entry refers to |
| count of missing days | a count | `"1"` | the gap policy that produced it |

Three of those rows deserve an argument.

**Degree days are harder to name than they look, and the obvious answer is not valid.**
A degree day is a temperature *difference* multiplied by a time, and Celsius is a scale
with an origin rather than a plain multiplier. Multiplying it by anything is ambiguous,
and unit libraries say so:

```
degC * day        rejected: "Ambiguous operation with offset unit"
kelvin * day      accepted
delta_degC * day  accepted
```

So `"degC day"`, which I suggested earlier and which is what a person would write, is the
one spelling that does not parse. Three ways out, none free:

- `"K day"` — correct and parseable, because a difference of one degree Celsius *is* a
  difference of one kelvin. It reads as though a conversion happened when none did, and it
  has nothing sensible to say when the input was Fahrenheit.
- `"degC day"` — what everyone means, and formally ambiguous. Fine if nothing downstream
  ever parses it, and there is no way to know that.
- Something plainly not a formula, like `"degree-days"`, with the base temperature and its
  unit carried in the neighbouring attributes where they already are. Honest, unparseable
  by design rather than by accident, and it stops pretending to a precision the string does
  not have.

I lean to the third and I am not confident. Question 12 now asks this properly.

Whatever we choose, the rule underneath is mechanical and should be stated: **the output's
unit is derived from the input's unit and the operation performed, and no conversion ever
happens.** Requirements already says thresholds must be in the same units as the
temperatures, so an input in Fahrenheit gives an answer in Fahrenheit degree-days, and the
library's job is to say so accurately rather than to convert.

Note what that rule does *not* say. It does not say the units always change. Summing
degree days over a season leaves them degree days, so the accumulation step derives the
same unit it was given — correctly, and not as an exception. The test to write is that
each output's unit is **right for what was computed**, which is a different assertion from
each output's unit **differing from the input's**. The second would pass on a function that
set the unit to something wrong, and fail on accumulation, which is exactly backwards.

**A stage index should not have a unit at all — it should have names.** It is a category
wearing an integer, and the conventions have a mechanism for exactly that: a list of the
values the array can take and a matching list of what each one means. Using it makes the
array self-describing, so a reader can tell that a 2 means the second instar without
holding the parameter set alongside. It also gives the reserved "unknown" value from
question 6 somewhere to be documented rather than folklore.

Nothing in requirements asks for this and I think it should. It is the difference between
an array of small integers and an array that says what it is.

**A weighted distribution needs to say which stage each entry is.** The fractions are
meaningless without the labels, and if the stage axis is a bare integer index the caller
has to keep the ladder beside the array to read it — which is the kind of pairing that
comes apart. The stage names belong on the array as a coordinate.

---

---

## Part 4 — Proposed shape of the document, against its sibling

`prism-climate`'s `docs/design.md` is the closest thing this pair has to a house style for
a design document, and comparing the two is more useful than proposing a shape from
nothing. The comparison turns up a gap that has nothing to do with anything argued above.

### 4.1 What the sibling document covers, and what ours does

**`gddkit`'s `design.md` is, in effect, only one of that document's eight sections.**
Everything currently in it — the universal-function rule, the single entry point, method
dispatch, the labeled layer, where the numerical guards live — is *design decisions with
their rationale*, which is that document's §7. The other seven kinds of content are
absent.

| in `prism-climate/docs/design.md` | in `gddkit/docs/design.md` |
| --- | --- |
| §1 Architecture at a glance: a diagram of the path through the library, and a module map with a *layer* and a *job* column | a bare list of module names |
| §2 Module by module: each one's job, its key signatures, what it returns, **what it deliberately does not do**, and **how it is tested** | absent |
| §3 The data contract, in code: a table saying where every value in the output comes from | absent |
| §4 Version awareness and staleness | absent, and the analogue here is the parameter-set version (3.5) |
| §5 Error handling: the exception hierarchy drawn out, with what each one tells a caller | listed as not designed |
| §6 Testing strategy: the layer split, the fixture builder, a walkthrough test at the public boundary, and what stays a probe rather than a test | absent; requirements says what to test, nothing says how the suite is arranged |
| §7 Design decisions, dated, each with its rationale and its consequences | this is the whole document, undated |
| §8 Build order | absent |

Most of what I proposed in Parts 1 to 3 adds more of the one kind we already have. That is
worth saying plainly: **this proposal does not, on its own, make our design document the
same sort of document as its sibling.**

### 4.2 The four borrowings I would make

**A diagram and a module map with layers.** The sibling document's opening picture earns
its place because one split organises that whole library — network against pure. One split
organises this one too: arithmetic that does not know what an attribute is, against
metadata handling that does no arithmetic. That is already the most important sentence in
our §1 and it is currently prose. Draw it, and give the module table a *layer* column that
says which side each module is on.

**Module by module, including two columns we do not have.** "What it deliberately does not
do" is where a boundary gets recorded next to the code it constrains rather than in a
separate document nobody opens while editing. "How it is tested" is where the public
signatures would finally land — our §7 lists them as undesigned, and they have nowhere
else to go.

**A testing strategy section, distinct from the list of things to test.** Requirements
already says what must be verified: invariants under property-based testing, cited
reference values, and nothing manufactured. What no document says is how the suite is
*arranged* — which layer is tested with what, what the fixture builder makes, and which
checks are cheap enough to run everywhere. Two things from the sibling are worth taking
directly:

- **A walkthrough test at the public boundary.** Per-function tests ask "does this work in
  isolation", called the way the implementer thinks, and bugs then hide in the seam
  between the public surface and the sequence a real user types. For us that means a test
  that calls the library the way the README shows it, in order, with the argument forms
  the documentation actually uses.
- **The line between a test and a probe.** That library keeps anything needing the live
  service out of the suite entirely. Our version of the distinction is different in kind
  but the same in spirit: the four-form fixture from 1.1 belongs in the suite, and
  anything measuring *performance* does not, because a timing assertion fails on someone
  else's laptop and teaches nothing.
- **One fixture, applied to every public function.** The input-form matrix in 1.1 is not a
  test of the daily methods; it is a property every public entry point has to hold, so it
  is written once and parametrised over the public surface. A new entry point that forgets
  to join it is the gap, so the enumeration should come from the public namespace rather
  than a hand-kept list.
- **Know what the sibling package's fixture builder does not vary.** Its `build_dataarray`
  gives a `tmin` and a `tmax` built for the same dates the same content hash, so two
  variables from it are identical in that field where real grids differ. Nothing in the
  design depends on that any more — this library carries no per-date provenance (1.3.1) —
  but a test that needs two variables to disagree has to set the values apart by hand
  rather than trust the builder. Reported as `prism-climate` #32, which is where the fix
  belongs; this line exists only so a test author here is not surprised.

**Dated decisions.** The sibling stamps each resolution with the date it was settled. Ours
records reasoning beautifully and says nothing about when, so a reader cannot tell a
decision made last week from one made before the sibling package existed and reshaped the
contract. Requirements already asks that a reversal say what it reverses and why; a date
is what makes that checkable.

### 4.3 Sections, then

Amended from what is already there:

1. Scope, and how this document relates to requirements
2. **Architecture at a glance** — new: the diagram, and the module map with layers
3. Module layout, becoming **module by module** — one new module for the parameter types,
   the typing marker, overloaded public signatures, and for each module what it does not do
   and how it is tested
4. Array-generic kernels — *fix the clip finding; make the dask round-trip test the rule;
   state that the property covers the engine, not only the daily arithmetic*
5. One entry point, routing on input type — *unchanged; extend the rule to the engine*
6. Method dispatch — *unchanged*
7. The labeled layer — *rewrite: build descriptive metadata rather than inherit it, carry
   scalar provenance through untouched, carry no per-date coordinates (1.3.1), and use the
   contract attribute names read from the sibling package*
8. Where the numerical guards live — *keep the argument, change the spelling*
9. **The output contract, in code** — new: what each output is, what it says its units are,
   and where every attribute on it comes from

Then the new material argued above:

10. The cumulative axis, and what is and is not loop-free (2.1–2.3)
11. Conventions the engine must fix: boundary comparison, multi-stage advance, and what
    lies above the ladder (2.4, 2.5)
12. Missing data through the engine (2.6)
13. Cohort storage, and what the offset form normalises (2.8)
14. The two parameter objects and the pairing check (3.5)
15. Accumulation: the skipna trap, precision and reproducibility, gaps, missing rows,
    chunking, and resolving the biofix (3.4, 3.6)
16. Outputs: what is dense, what is derived, and the three states of a crossing (3.2, 3.3)
17. Errors (3.7) — **drawn as a hierarchy**, not described in prose
18. **Testing strategy** — new (4.2)
19. **Build order** — new
20. Still not designed

What honestly still belongs in "still not designed" afterwards: the concrete argument
names and their ordering, which I would rather fix once a real consumer has called the
library; whether accumulation splits out of `_engine`; and whether the library ever counts
generations.

### 4.4 One thing this comparison does not settle

The sibling has a `getting-started.md` and we have nothing like it. That is a
documentation gap rather than a design one, so it is not this document's to fix — but the
walkthrough test above is written against exactly such a guide, so the two arrive
together or not at all.

---

## Part 5 — Questions

Ordered by how much each one blocks. Three of these arrived from the review.

**1. Settled — daily degree days are floored at zero.** Kept here as a pointer because it
was the most blocking question and its answer changed 2.1 and 2.3. An insect does not
undevelop, so accumulated physiological age never falls. What remains is verification
rather than choice: when the cutoff definitions are read against the primary source
(requirements already blocks on this), confirm that each method-and-cutoff pair yields a
non-negative daily value, and **raise it rather than quietly flooring** if one does not.

**2. Settled — the offset engine is approved.** Agreed 2026-09-03, so Part 2 is the design
rather than a proposal, and the rest of Part 2's sections are consequences of an accepted
decision rather than of a suggested one.

What that approves: development is tracked as one running total that only climbs; per-stage
requirements add up to boundaries on it; a cohort is that total plus a constant; and its
stage is how many boundaries the sum has passed. No stepping loop and no per-cohort state.
The comparison against a literal stepping loop stays in the test suite as a permanent check
(2.2).

**3. Boundary comparison: strict or inclusive?**
Requirements says a cohort advances when its age *exceeds* the requirement. The consuming
application says a pixel exactly at a boundary *has* crossed it. These disagree, the
difference is a whole stage, and no test between two of our own implementations can settle
it — both would inherit whichever operator the author picked. Related: can a cohort
advance more than one stage in a single warm day? The offset form says yes, and
requirements' wording is singular.

**4. Settled — one more stage name than there are requirements.**
Kept as a pointer, because it was open until the generations question closed it.

The choice was between *N requirements for N stages*, where completing the last one moves a
cohort into a state with no name, and *N stages with N-1 requirements*, where the last stage
absorbs and everything is named. The only thing favouring the first was that its spare
requirement could wrap round into a next generation.

Deciding that a multivoltine species is described by listing its later generations as
further stages (question 8) removes that. The ladder is always a line, nothing follows the
last stage, and the spare requirement has nothing to mean. So the last stage absorbs, every
reachable position is named, the weights still sum to one, and the invariant is checked
where the parameters are built.

Two smaller things this leaves, both already covered: a cohort supplied above the top of
the ladder is refused at construction, and the earlier draft's third option — refusing
out-of-range cohorts *as the whole answer* — does not work, because a cohort can reach the
top mid-season where no construction check sees it.

**5. The day-definition attribute name.**
`prism-climate` stamps `prism_day_definition` and has deliberately not renamed it. Reading
a `prism_`-prefixed name in the labeled layer is source-specific code, which requirements
excludes permanently. I recommend reading a neutral `day_definition` when present and
falling back to the prefixed name as a documented temporary bridge, with the neutral name
added next door. It needs that package's maintainer, so I have not assumed it. Related:
what should `gddkit` stamp on its own output?

**6. How should the stage output represent "unknown"?**
Not *whether* it should. Requirements already decides that: missing propagates, is never
treated as a value, and is never reported as a definite answer. A data gap coming back as
the first stage is a defect, not a configurable trade, and no consumer's storage budget
can buy it away.

What is genuinely open is the representation, and the options are far apart: a reserved
value inside the integer costs nothing, a packed bit mask costs an eighth, a byte-wide
mask doubles it, and a floating-point array quadruples it. Cheapest of all is to store no
dense stage layer, since cumulative degree days already carry missing values natively and
the stage index derives from them.

I lean to the reserved value where a dense integer layer is wanted, and to deriving on
read otherwise. The question for you is whether a reserved value is acceptable at all —
`docs/pitfalls.md` is rightly suspicious of sentinels, and the distinction I am relying on
is that a negative number can never be a real stage index, so nothing is being asked to
mean two things at once. The sentinels that go wrong are the ones that reuse a value the
data could legitimately take — the last day of a season standing in for "never".

**7. The cohort path will ship without a user. Is that acceptable, and how should it be
said?**
Requirements keeps an interface on 0.x until something real has used it, and the cohort
machinery has nothing in sight. Tests stand in, and 3.9a says what they can and cannot
establish — in particular that no published multi-cohort prediction exists to check against,
so validation against published values happens only at one cohort.

The question is not about the tests. It is whether shipping an interface in that state is
right, and if so what the documentation should say about the confidence behind it. My view:
ship it, because building the general structure first is what makes the hard case possible
and the design context document argues that at length — but say plainly in the docstring
that the multi-cohort path has no published reference behind it and no consumer yet.

*(An earlier draft asked here for approval of a specific list of test assertions. That was
the wrong altitude for a design document and the wrong moment: the test-list conversation
`CLAUDE.md` requires happens when the code is written. The list moved to Appendix A.)*

**8. Settled — a species with several generations is described as a longer ladder.**
A caller with a multivoltine species lists the later generations' stages in the ladder, in
order, with whatever names and requirements each one has. The library needs no new concept,
the output keeps its shape, each generation may differ, and the model stops where the caller
said it stops rather than running on for as long as there is heat.

The alternative — letting the ladder wrap round — is **declined**, and the reasoning lives
in `docs/future-work.md` under "Making the stage ladder cycle" rather than being repeated
here. In short: the arithmetic is nearly free, which is exactly why it will be proposed
again, and the three objections are that it would have this library assert that a life cycle
repeats, force every generation to be identical, and add a generation axis to every answer.

Two consequences that land in this document rather than that one. It settles question 4,
because the only argument for a requirement on the final stage was that it wrapped into the
next generation. And it puts one sentence in the ladder parameter's own documentation: **this
library advances a population through a sequence of stages and does not know that a life
cycle repeats.** That sentence is the whole discoverability mechanism — a warning at run time
was considered and rejected, because a species with one generation a year correctly sits in
its final stage for months, so the warning would be wrong on nearly every run that matters.

**9. Settled — no per-date provenance.** Agreed 2026-09-03: it does not mean much once the
numbers have passed through this library, and it is too hard to track well. Both halves of
that are borne out by 1.3.1 — a per-date fact changes meaning when the time axis is reduced
away, and this library is forbidden from interpreting it well enough to transform it
correctly; and the machinery to carry it is shaped like one particular data source, which
requirements excludes permanently.

What happens instead: scalar attributes are carried under the caller's control (1.3.1 point
2, and question 9a), the caller's own identifier for its inputs is stamped verbatim, and the
time span and day count are recorded. A caller wanting per-date provenance beside derived
layers adds those layers to the `Dataset` that already holds the temperatures, where the
provenance already is and where no code of ours is involved.

**9a. Two details left over from the attribute-carrying decision.**
The decision itself is settled in 1.3.1 — carry nothing by default, the caller names what
to keep, and a warning lists what was dropped and how to keep it. Two things it leaves
open, both small and both easier to change now than later.

**What the argument is called.** Not `keep_attrs`: xarray already has a parameter of that
name meaning something else entirely, and a caller who has met theirs would reasonably
expect ours to behave the same way. `carry_attrs` reads correctly next to "carried
provenance" and does not collide. Worth a second opinion, because an argument name on a
public function is expensive to change once anyone has typed it.

**Whether an explicit empty list is silent.** I propose it is: leaving the argument out
means the caller has not considered it and should be told, while passing an empty list
means they have, and repeating the warning would train them to suppress it. That makes
absence and emptiness different, which is the discipline `docs/pitfalls.md` asks for
elsewhere — but it does mean two ways of getting no attributes, with different behaviour,
and that is worth agreeing to on purpose.

**10. Settled — a gap in the values needs no check, because it announces itself.**
Kept as a pointer, because an earlier draft asked this as a real question and the answer
removed it.

The worry was that finding a cell present on some days and absent on others means reading
every value, and reading a lazily-chunked input computes it — giving up the property 1.1
protects, at the door, in order to find something out early.

It is not needed. Once a missing value propagates (2.6), a hole in one cell makes that
cell's answer missing from the hole onward. It is visible in the output rather than hidden
in it, so there is nothing to discover in advance. Measured: daily values
`[10, 10, missing, 10, 10]` give a cumulative total that is missing from the third day on,
and the repaired stage output is missing there too — where the naive version hands back
confident stage numbers for the rest of the season.

**One gap does still need checking, and it is the cheap one.** A time axis that skips days
has nothing missing in its values, so nothing propagates: four dates spanning 1 to 10 March
accumulate as though they were consecutive, and the six absent days are silently worth
zero. That check is one look at the spacing of the time coordinate — no data read, no cost,
and no reason not to have it always on.

So the rule is: **check the time axis, propagate the values.** No expensive check, no
argument, and nothing given up.

**12. What should each output say its units are?**
I asked this badly the first time — I suggested `"degC day"` and said it "parses as a
product under the conventions". It does not. A degree day is a temperature *difference*
times a time, and Celsius has an origin, so multiplying it is ambiguous and unit libraries
reject `degC * day` outright while accepting `kelvin * day`. The three candidates are
`"K day"` (correct, parseable, reads as though a conversion happened, and says nothing
useful for Fahrenheit input), `"degC day"` (what everyone means, does not parse), and
something openly informal like `"degree-days"` with the base and its unit carried in the
attributes beside it. I lean to the third; see 3.10.

Two smaller decisions ride along. Should the stage index carry the conventional
value-and-meaning lists so the array says that a 2 is the second instar, rather than
carrying nothing? I think yes, and nothing in requirements asks for it. And should the
stage axis of a distribution carry the stage names as a coordinate, so the fractions are
readable without the parameter set beside them? Also yes, for the same reason.

**13. Does the `xarray>=2023.1.0` floor still describe what we test?**
Everything measured here ran on current versions. The attribute behaviour changed at some
point inside that supported range, and the clip behaviour may have too. Either we test the
floor in the version matrix, or we raise the floor to a version whose behaviour we have
checked. Claiming support for a three-year range of a dependency whose metadata handling
changed inside it is the weaker of the two.

**14. Restructure `design.md` now, or after these questions are answered?**
Part 4 finds that our design document covers one of the eight kinds of content its sibling
carries. Some of that gap can be closed without settling anything below — the diagram, the
module map with layers, dating the existing decisions, and pulling the testing strategy out
of requirements. The rest cannot: module-by-module signatures, the error hierarchy and the
build order all wait on answers here. So it can be done in two passes or one. I lean to one
pass after the blocking questions, because a half-restructured document is harder to review
than either end state, but the first pass is genuinely independent if you would rather see
the shape sooner.

**15. Does this proposal's home make sense?**
I first put it in `docs/context/` beside the other notes, then found that directory is
gitignored in full — so a proposal there cannot be reviewed in a pull request at all. It
now sits at `docs/design-proposal.md`, tracked, and it carries no client context. It is
still temporary: the accepted parts move into `design.md`, the rejected parts into
`future-work.md`, and the file goes away. Say if you would rather it went elsewhere.

---

## Appendix A — draft assertions for the cohort engine

**This does not move into `docs/design.md`.** The sibling package's design document draws
the line and this one follows it: a design document holds the testing *strategy*, and the
detailed list of tests for a module is a conversation held when that module is built, which
`CLAUDE.md` makes the primary review gate.

So this is raw material, not a plan awaiting approval. It was written before any code
exists, which means it should be **re-derived against the implementation that actually gets
written** rather than lifted from here — a list that predates the code will have gaps where
the code turned out to be interesting and items for things that never appeared. It is kept
only so the thinking is not repeated from nothing.

1. **Equivalence to the stepping loop.** Randomised over daily values, starting stages and
   banked ages; separately seeded with values landing exactly on boundaries, where remainder
   handling is decided.

2. **Conservation.** Weights out equal weights in and sum to one, at every step, whatever
   anyone crossed.

3. **Properties for any input.** A larger offset is never in an earlier stage. No stage
   decreases over time. The fraction past a boundary never decreases. The result does not
   depend on the order cohorts were supplied. The engine is linear in weights — two cohorts
   at one offset carrying 0.3 and 0.2 match one carrying 0.5.

4. **The single-cohort reduction**, which requirements demands by name: the simple entry
   point's output is a projection of the engine's.

5. **Cross-output consistency.** The fraction past boundary `k` at time `t` equals the
   fraction of cohorts whose crossing time for `k` is on or before `t`.

6. **Missing values.** Blocked on question 6 — a masked cell's distribution is undecided.

7. **Array-genericity.** The four-form input matrix from 1.1 applied to the cohort entry
   point, with the cross-form equality assertion.

8. **Construction failures**, each naming what was wrong: weights not summing to one, a
   negative weight, mismatched lengths, an empty collection, a stage index outside the
   ladder, a banked age at or beyond its own stage's requirement.

**Deliberately outside all of it:** mortality, fecundity and any change in weights over the
season; generations, which are ladder entries rather than engine behaviour; per-stage base
temperatures, deferred.

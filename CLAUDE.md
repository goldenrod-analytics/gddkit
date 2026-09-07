# CLAUDE.md

Guidance for Claude Code sessions working in this repository.

## What This Project Is

`gddkit` is a Python library for growing degree days and insect or plant phenology. It turns daily
minimum and maximum temperatures into degree days, accumulates them across a season, and advances a
modelled population through its life stages. It works on plain NumPy arrays and on `xarray` objects,
and it treats a grid and a single point the same way.

It is one half of a two-package pair. Its sibling `prism-climate` fetches and normalizes gridded
climate data. The two never import each other; they are coupled only by a written contract about the
shape and metadata of the arrays that pass between them. **This library must never fetch data**, and
`prism-climate` must never compute degree days.

**Status: under design; no code yet.** `docs/requirements.md` says *what* the library must do and
is the document to read first; `docs/design.md` says *how*. `docs/future-work.md` holds
what was deliberately deferred, and why. Design questions not settled in those go to the human
rather than getting settled in code. When a document and the code disagree, that disagreement is a
bug worth fixing — don't let it stand.

**The first release carries per-day calculation and season accumulation together**
(`docs/requirements.md` §10.1). They are not split across two releases, so a change that finishes
one half and not the other does not become shippable on its own.

---

## The Line That Defines This Library

**`gddkit` supplies mechanism. The application that consumes it owns every biological number.**

That sentence settles most arguments about scope, so it is worth stating at length.

The library knows *how* to accumulate heat above a threshold, *how* to advance a cohort through
stages once it has banked enough degree days, and *how* to turn a described distribution of
emergence times into weighted cohorts. It does not know what the threshold is for any species, how
much heat a weevil egg needs, or when a population starts developing in a particular valley. Those
are claims about biology in a particular place, and this library makes no such claims.

This is a deliberate departure from DDRP, which distributes species parameter files alongside its
code. Two reasons:

1. **Reuse.** `gddkit` is meant to serve many pests and many projects. A shipped parameter set reads
   as a recommendation about an insect in a stranger's field, and we are not in a position to make
   that recommendation.
2. **Release coupling.** Biology that is still unsettled would tie library releases to research
   progress. The mechanism can stabilize while the numbers stay in flux.

**Published models appear here only as cited test fixtures.** Taking one published model's
cumulative thresholds, converting them into per-stage requirements, and checking that the engine
reproduces its predictions is how the implementation gets validated. A test fixture with a citation
beside it is a claim about correctness. A shipped parameter set is advice. Do not let the first
quietly become the second — and that includes a copy-pasteable example in the README, which is a
shipped parameter set wearing a disguise. Documentation examples use deliberately generic numbers.

---

## Working Agreements

### Discuss the test list before writing tests

**This is the primary review gate.** Before writing test code for any feature or fix:

1. Present the list of test cases in prose — what will be covered, what is deliberately not
   covered, and which edge cases matter.
2. Wait for the human to approve or redirect.
3. Then write the tests, then the implementation.

Tests are the executable specification. If the suite targets the right functionality, the
implementation follows. The human does not need to review every line of implementation, but must
always have a real conversation about what the tests are aiming at — that conversation is where
disagreements about intent surface, and redirecting a list is far cheaper than redirecting a file.

A test list is not a formality. It should be specific enough to disagree with. "Handles bad input"
is useless. "Degree days computed in Fahrenheit equal 1.8 times the same day computed in Celsius,
for equivalent thresholds" is reviewable.

This gate applies to every task, including small ones. Skipping it because a change "obviously only
needs one test" is exactly the case where an unexamined assumption slips through.

### Follow TDD

Tests first, then implementation. The approved test list *is* the plan for the red phase. Do not
write implementation code before its failing test exists.

### Do not claim something works without running it

Run the tests. Show the output. "Should work" and "the change is complete" are not verification. If
a step was skipped or a test fails, say so plainly.

### Keep the documents current as decisions are made

Four documents, four jobs. A decision updates the one that owns it, in the same change that makes
the decision — not afterwards.

| Document | Owns | Update when |
| --- | --- | --- |
| `docs/requirements.md` | what the library must do and why | a capability, a constraint, or the data contract changes |
| `docs/design.md` | how the code is organized and works | module layout, function signatures, or internals change |
| `CLAUDE.md` | how code gets written here | a boundary or a convention changes |
| `README.md` | orientation for a newcomer | scope, status, or how to install and use it changes |

A decision that lives only in a review thread is lost, and the document that contradicts it becomes
actively misleading — worse than no document at all. When a decision reverses an earlier one, say so
and say why. A reversal without its reasoning reads as an inconsistency to the next person.

### Write for the reader

All prose — documentation, reviews, pull request descriptions, commit messages, **and
answers given in conversation** — follows `writing_style.md`: plain language, no long
noun strings, active voice, and concrete examples rather than narrative alone when
explaining a calculation, an output, or a choice between designs.

Conversation is included deliberately. It is the largest volume of prose here and the
only kind nobody reviews before it is read, and it is where decisions actually get
made — so an answer that is hard to follow produces a decision made on a misreading
rather than merely costing a re-read.

---

## Hard Boundaries

These exist because violating one silently dissolves a decision that was made deliberately. If one
seems wrong, raise it — do not route around it.

### One engine, never two code paths

The phenology engine holds a collection of cohorts, each carrying a life stage, the degree days it
has banked, and its share of the population. **A model with one cohort runs through that same
engine.** Simple accumulation against published thresholds is the engine with a single cohort whose
stage boundaries are the differences between those thresholds. It is not a separate, simpler
implementation living beside the real one.

The temptation is constant and reasonable-sounding, because nearly every published model uses one
cohort and a scalar accumulator is obviously less code. Give in to it and you get two
implementations that must agree numerically. They will not, and the disagreement will surface as a
wrong date rather than as a failing test.

A thin convenience function for callers who want running totals and no life stages is fine. It calls
the same engine.

### Species parameters are immutable; variation lives in cohort state

A cohort that overwintered partly developed is represented by giving it a nonzero banked age, never
by shortening its stage requirement. Stage requirements stay canonical, shared, and unmutated across
every cohort.

Mutating a requirement per cohort — one cohort's larval stage lasting 280 degree days while
another's lasts 320, for the same insect — forces a persistent "is this the stage this cohort
started in?" flag and a conditional lookup. It also destroys the property that a parameter set is
the thing a published source can be cited for.

**Do not add a separate "initial degree days" field beside the stage requirements.** It duplicates
the banked age. Initializing a cohort means setting its age nonzero; there is no second concept.

**Keep banked age as live state, not an initialization-only value.** A cohort that completes a stage
partway through a day carries the leftover heat into the next stage. Discarding those remainders
introduces a lag that compounds across a season's transitions.

### Initial cohort state arrives as an argument

`gddkit` never looks up where a population started. The caller passes it in.

This keeps the engine a pure function of the temperature series plus its arguments. That is what
lets a consumer recompute a whole season from scratch after correcting a single day's weather, and
what lets calibration run the engine hundreds of times without touching storage.

### Two parameter objects, bound to each other

One object holds what turns weather into development — base temperature, optional upper threshold,
calculation method, cutoff method, biofix rule. A second holds what turns development into life
stages — the per-stage requirements and the event thresholds. Neither is a bag of independently
settable fields; each is validated on construction.

**Two rather than one, because they change for different reasons.** The first consumer separates
them deliberately: its trend model is fit against temperature rather than degree days precisely so
that re-tuning phenology cannot silently invalidate it. Merging them here would ask that
application to undo a decision it made on purpose.

**Bound, because the numbers are not independent.** The failure this prevents is real and already
circulating in the published literature: someone accumulates heat above 50°F, compares the total
against a threshold derived above 48°F, and gets a plausible-looking answer. Degree-day totals on
different base temperatures are not comparable, and nothing about the wrong answer looks wrong. So
the stage parameters record the version of the accumulation parameters they were derived against,
and construction refuses a mismatched pair.

`gddkit` defines both types and validates the pairing. It ships no instances. See
`docs/requirements.md` §5.

### Units are enforced, never inferred

Read the `units` attribute on labeled inputs. If it is missing, or if the two inputs disagree,
**raise**. Do not guess and do not default. Silently mixing Celsius and Fahrenheit is the most
likely way this library produces confidently wrong numbers, so treat it as a correctness feature
rather than as argument validation.

Inside the kernels, thresholds are assumed to be in the same units as the temperatures and no
conversion happens. Document that loudly wherever it applies.

### Missing data propagates

A `NaN` input yields a `NaN` output. Do not treat missing as zero, do not interpolate, do not fill.
Gap handling belongs upstream, in the application that knows how much absence it can tolerate.

Accumulation is the subtle case, and the answer changed in review on 2026-09-03. This used to say
the interface must make the caller choose what happens across a gap. **It does not: a gap is
refused.** Repairing a weather record is neither this library's job nor the fetching library's,
and how much absence is tolerable is a property of what the answer will be used for, so it belongs
to the application that consumes both.

What that means in practice, and why it is two rules rather than one (`design.md` §6.3): the time
axis is checked always, because a skipped day leaves nothing missing in the values to reveal it —
it simply accumulates as though the days were consecutive. The values are not checked, because a
missing value propagates on its own, so a hole makes that cell's answer missing from the hole
onward, which is visible in the output rather than hidden in it. Checking them would also mean
reading every value, which evaluates a lazily-chunked input for no gain.

**A cell absent throughout is not a gap.** Every real gridded product is absent outside its
domain, and refusing those would refuse every real grid.

### This library computes; it does not fetch, aggregate, or draw

- **No network access.** No HTTP, no caching of remote files, no readers for any particular weather
  product. Temperature arrives as an argument.
- **No spatial aggregation.** Zonal statistics, polygon masking, and reprojection belong to the
  consumer. This matters numerically, not only architecturally: degree days are a nonlinear function
  of temperature, so averaging across a field and then computing gives a different answer from
  computing per cell and then averaging. Which order was used should be visible in the caller's
  code, not buried here.
- **No persistence and no map products.** No Zarr, no blob storage, no rendering.
- **No plotting.**
- **No configuration system, no plugin registry, no abstract base class per method.** Methods are
  functions and dispatch is a string parameter. The whole daily method set is on the order of 150
  lines of NumPy; match that scale.
- **No runtime dependency beyond `numpy` and `xarray`.** If a third seems necessary, stop and raise
  it rather than adding it.

### Do not invent a formula from memory

Where a method's definition is uncertain — the exact relationship between the Baskerville-Emin
method and the single sine method, or which of the horizontal, vertical, and intermediate cutoffs
does what — stop and check a primary source, or surface the question. Do not implement a
plausible-looking version from recollection or from a blog post. Getting two cutoff definitions
backwards is an easy error and a consequential one.

### Do not manufacture reference values

Expected values in tests come from outside this repository: a published table, a documented
calculator with its settings and access date recorded, or a worked example in a paper. **Never
generate an expected value by running the implementation.** That produces a test with full coverage
and zero validation. Record where each reference value came from in a file beside it. That
provenance note is itself a deliverable, because it is what makes "our implementation matches the
published reference" checkable by a reviewer.

Related: **do not loosen a tolerance to make a property test pass.** A widened tolerance has usually
destroyed the test's ability to detect the bug it just found. If an invariant fails, either the
implementation is wrong or the invariant is wrong. Surface it rather than tuning until green.

### Never commit secrets or client information

- No credentials, tokens, or keys anywhere in the repository, including configuration or environment
  files checked into git. Releasing to PyPI uses Trusted Publishing over OIDC, so a long-lived token
  should not exist in the first place. Secret scanning runs as a pre-commit hook, not as a
  discipline.
- No client or customer names, no client-supplied data, and no outputs derived from either. Client
  names live in `scripts/forbidden-terms.local`, which is git-ignored — the list of names must not
  itself enter git, which is the whole point. Copy it from the `.example` once per clone, and run
  `pre-commit install` in the same sitting, because neither happens on its own and this clone went
  without both. **The guard refuses to run when that file is missing** rather than checking the
  generic half and reporting a pass it has not earned. A copy listing no terms is a different
  answer and is accepted: absent means nobody considered it, empty means somebody did.

  **The right list differs between the two repositories.** Naming the pest is fine here and this
  file says so below, so the pest must not be in this clone's list — a guard that fires on correct
  work gets ignored before the one time it matters.
- **Write every commit as one a stranger will read.** This history is published eventually and
  there is no cleanup pass before that, so nothing here depends on what the repository's visibility
  happens to be today — the rule is the same either way, and it applies from the first commit.
  Repository status and release timing are `docs/context/shared/packaging-handoff.md` §8's to
  state; do not restate them here.

Naming a pest and a region is fine. Alfalfa weevil in New Mexico is published science, and that
biology drives the design. Naming the institution, the engagement, or the people paying for the work
is not.

### Do not change repository settings or push without being asked

**Never change a repository's visibility, add or remove collaborators, or push to a remote the human
has not asked you to push to.** Ask first, every time — including when a document in this repository
says the repository is or will be public. A document states an intention; only the setting states
the fact. Check the fact with `gh repo view` rather than inferring it, and let the human decide when
it changes.

This rule exists because it was broken. This repository was created public, on the strength of two
documents saying it would be, while its sibling was private.

---

## Conventions

- **Python.** Type hints throughout. `mypy --strict`.
- **Keep the math array-generic.** Compose the kernels from true universal functions — arithmetic
  operators, `np.maximum`, `np.minimum`, `np.arcsin`, `np.sqrt` — with no Python branching on array
  values and no indexing that assumes a NumPy array. Written that way, the same kernel runs
  unchanged on NumPy arrays, dask arrays, and `xarray` objects, because those types implement the
  universal-function protocol themselves. Dask-backed input stays lazy with no wrapper needed.

  **`np.clip` is not a universal function, and this file used to say it was.** Corrected
  2026-09-03 after measuring it. `isinstance(np.clip, np.ufunc)` is `False`; it dispatches through
  the same protocol as `np.where`, which is the one this file correctly warns about. On a
  dask-backed `xarray` object it returns the right numbers with the right labels, **silently
  computes the whole graph, and strips every attribute** — so it costs both the laziness this rule
  exists to protect and the provenance the labeled layer exists to carry. On a bare dask array it
  behaves perfectly, so a test that does not combine dask with xarray will not catch it.

  Write `np.minimum(np.maximum(x, lo), hi)`. The array method `x.clip(lo, hi)` is an acceptable
  second choice, because NumPy arrays, dask arrays and `xarray` objects all provide it.

  **The `isinstance` check answers in one direction only.** True proves a function is safe. False
  proves nothing — `np.cumsum` is not a universal function and behaves perfectly well. The rule
  that actually holds is the test: pass a dask-backed labeled input to every public function and
  assert the output is still dask-backed and still carries its attributes (`design.md` §11.2).
- **Keep the labeled layer thin.** Reading and validating the `units` attribute and attaching
  provenance attributes are `xarray`-specific and live in one module. That module does not
  re-implement or wrap the math.

  **Output metadata is built from scratch there, and the reason is not the one this file used to
  give.** It said `xarray` drops attributes on arithmetic. Measured on 2026-09-03, it does not: it
  keeps the ones the operands agree on and silently drops only those they disagree on, through
  reductions as well as arithmetic. So the danger is not missing metadata, which would at least
  look incomplete — it is that a degree-day array **inherits `units: "degC"`** and carries a
  confident, false claim to be a temperature. Build descriptive metadata from what the operation
  did, never from what the input said (`design.md` §9.1).
- **Do not wrap the daily methods in `apply_ufunc`.** It exists to bridge functions that are not
  already array-generic. An elementwise composition has none of the properties it solves for, and
  using it anyway buys a second code path that gets tested through only one of the two input types.
  It *is* the right tool for a genuine reduction along the time dimension. If a daily method appears
  to need it, that means the kernel is not elementwise — surface that rather than reaching for the
  wrapper.
- **Provenance travels with the data.** Output carries how it was produced — method, thresholds,
  cutoff, package version — and passes through whatever provenance attributes the input already
  carried. That is what makes "why don't these numbers match last year's run" answerable by reading
  a file.
- **Do not suppress numerical warnings.** A `RuntimeWarning` from `arcsin` or from a division marks
  a degenerate case that occurs in real gridded data — a day with no diurnal range, or a rounding
  error pushing an argument just outside a valid domain. Fix it at the source; do not silence it.

---

## Release Policy

**A change that can alter numerical output is never a patch release.** In scientific code there are
two kinds of fix: those that change behavior and those that change *numbers*. A corrected formula
shipped as a patch silently moves every downstream user's accumulated degree days — a predicted date
moves, a figure stops reproducing — and that fails quietly at the conclusion rather than loudly at
import. So: a minor bump at minimum, a dedicated `### Changed numerics` heading in `CHANGELOG.md`
stating the size of the difference and the conditions under which output differs, and the pinned
reference values updated in the same commit, deliberately.

**Stay on 0.x longer than feels comfortable.** Under semantic versioning, 0.x permits breaking
changes in minor releases, which is exactly the freedom needed before a real project has
stress-tested the interface. Reaching 1.0 is a promise; make it after the first engagement, not
before.

Permanent, and worth internalizing now: a version number can never be re-uploaded to PyPI even after
deletion, yanking hides a release from resolvers without removing it, and deleting a project does not
reliably free its name.

---

## Git

Trunk-based: feature branches and `main`.

- Commit or push only when asked. If on `main`, branch first.
- Read the boundary on repository settings above before touching anything on the remote.
- **Pull requests are squash merged by default**, by convention rather than by setting — all three
  merge methods are enabled. Each pull request becomes one commit on `main` whose message is its
  title and body, so write descriptions accordingly; they are the permanent record.

- **Rebase merge instead when the commits carry distinct decisions worth keeping.** Added
  2026-09-07. Squashing is right for a branch that is one piece of work arrived at in steps, where
  the steps are scaffolding. It is wrong for a branch where each commit records a different
  decision and the reasoning behind it, because that reasoning is exactly what the next person
  needs and squashing collapses it into whatever the description found room for.

  Judge it by asking whether a reader six months out would want the commits separately. If the
  answer is yes, rebase merge: the history stays linear, and nothing is lost.

  **There is a second reason, and it is the one that bites.** The stacked-branch problem below
  exists *because* of squashing — a squash replaces a branch's commits with one new commit, so a
  branch stacked on it still carries the originals and conflicts on every one of them. Rebase
  merging the lower branch makes that disappear entirely: `git rebase main` on the upper branch
  replays only the upper branch's own commits, cleanly.

  **The reason is patch-ids, not commit ids, and this file used to say otherwise.** Corrected
  2026-09-07 after measuring it. It said the commits landing on `main` "are the same commits the
  upper branch already has". They are not — GitHub's rebase merge rewrites every SHA, even when
  the base has not moved. What survives is the *patch*: each commit's diff is unchanged, so
  `git rebase` recognizes it as already upstream and drops it. Squashing is what destroys that,
  because one combined commit's patch matches none of the originals individually.

  Getting the reason wrong mattered in the direction that costs work rather than correctness: the
  SHAs visibly differ, so the conclusion looks false and the manual `--onto` replay below gets run
  when it is not needed. It is harmless there, and it is still required after a squash.

### Repository settings, for reference

- **`main` is protected, with no bypass actors.** A direct push fails for everyone, admins
  included. "Branch first" is now enforced rather than remembered.
- **A pull request is required. Approvals are not**, deliberately: the review gate here is the
  test-list conversation, which happens before code exists. Requiring a second human on a
  two-person repository would block on availability rather than improve review.
- **No required status checks**, because there are no workflows yet. Add them to the protection
  rule when CI exists, or the rule guards less than it appears to.
- **Branches are not required to be up to date with `main`**, so a branch created before another
  pull request merged is not blocked. That rule costs a full cycle to discover and buys little at
  this traffic.
- **Unresolved review threads block merge.**
- **Merged branches are deleted.**

### A stacked pull request needs a manual rebase after a squash merge

**After a rebase merge it does not** — `git rebase main` is clean, for the patch-id reason above.
The rest of this section is about the squash case only.

Deleting merged branches means GitHub retargets a stacked pull request to `main` on its own, so it
no longer sits pointing at a branch that is going nowhere. **That fixes noticing the problem, not
the problem.**

The upper branch still carries the lower branch's pre-squash commits, and squashing replaced those
with a single new commit on `main`. So `git rebase main` still tries to replay content that has
already landed and still conflicts on every commit of it.

Replay only your own commits instead, naming the old base explicitly:

```bash
git fetch origin
git rebase --onto origin/main <old-base-branch> <your-branch>
git push --force-with-lease origin <your-branch>
```

Check the resulting diff before merging: it should list only the files your branch actually
touched. If the lower branch's files are in it, the replay picked up commits that already landed.

This is written down because it happened, merging #7 onto #6.

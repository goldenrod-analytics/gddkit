# CLAUDE.md

Guidance for Claude Code sessions working in this repository.

The working agreements and writing style shared by every Goldenrod repository come first. Both are
copies from Goldenrod's shared style repository, `goldenrod-analytics/house-style`, which is
private; change them there, not here.

@working_agreements.md
@writing_style.md

---

## What This Project Is

`gddkit` is a Python library for growing degree days and insect or plant phenology. It turns daily
minimum and maximum temperatures into degree days, accumulates them across a season, and advances a
modelled population through its life stages. It works on plain NumPy arrays and on `xarray` objects,
and it treats a grid and a single point the same way.

It is one half of a two-package pair. Its sibling `prism-climate` fetches and normalizes gridded
climate data. The two never import each other; they are coupled only by a written contract about the
shape and metadata of the arrays that pass between them. **This library must never fetch data**, and
`prism-climate` must never compute degree days.

**Status: implemented and tested; the public interface is not frozen.** `docs/requirements.md`
says *what* the library must do and is the document to read first; `docs/design.md` says *how*.
`docs/future-work.md` holds what was deliberately deferred, and why. Design questions not settled in
those go to the human rather than getting settled in code.

**Release planning lives outside the repository.** Maintainers keep it in git-ignored notes under
`docs/context/`. If that folder exists, read it before release work; if it does not, nothing in this
repository depends on it.

**The first release carries per-day calculation and season accumulation together**
(`docs/requirements.md` §10.1). They are not split across two releases, so a change that finishes
one half and not the other does not become shippable on its own.

### The documents, and what each owns

A decision updates the document that owns it, in the same change that makes the decision.

| Document | Owns | Update when |
| --- | --- | --- |
| `docs/requirements.md` | what the library must do and why | a capability, a constraint, or the data contract changes |
| `docs/design.md` | how the code is organized and works | module layout, function signatures, or internals change |
| `CLAUDE.md` | how code gets written here | a boundary or a convention changes |
| `README.md` | orientation for a newcomer | scope, status, or how to install and use it changes |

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

## Hard Boundaries

These add to the shared boundaries in `working_agreements.md`, and some of them sharpen a shared rule
for this library. They exist because violating one silently dissolves a decision that was made
deliberately. If one seems wrong, raise it — do not route around it.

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

**Two rather than one, because they change for different reasons.** A consumer may deliberately
fit other models against temperature rather than degree days, precisely so that re-tuning
phenology cannot silently invalidate them. Merging the two objects here would ask such an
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

### Commit checks, and secrets

These add to "Never commit secrets or client information" in `working_agreements.md`.

- **This repository has no check for client names or personal information of its own.** That
  protection lives on the maintainers' machines: a machine-wide git hook (`machine_commit_check.md`
  in `house-style`) checks every commit, message included, in every repository, then runs the
  repository's own checks. Its list of names stays on the machine, so it never has to be in a clone.
  An outside contributor has nothing to set up and nothing that blocks them.

  **This replaced a per-repository guard on 2026-12-17.** That guard read its names from a
  git-ignored file in each clone, and making it refuse without that file — which this file used to
  require — would have blocked every outside contributor once the repository is public, because they
  cannot have the list. Clones made before then may still hold `scripts/forbidden-terms.local`; it
  stays git-ignored, and can be deleted.
- **`.pre-commit-config.yaml` runs the checks every contributor needs**: ruff, gitleaks
  (credentials), and the whitespace and file-size checks. On a machine with the machine-wide hook,
  install them with the global setting hidden: `GIT_CONFIG_GLOBAL=/dev/null uv run pre-commit
  install`. The machine hook works through git's global `core.hooksPath`, and plain `pre-commit
  install` refuses to run while that is set. Once installed, both run on every commit: the machine's
  check first, then these.
- **Nothing checks a pull request title, body, or comment.** Those never pass through git, so
  `/audit-diff` and care are what cover them.
- **No long-lived tokens.** Releasing to PyPI will use Trusted Publishing over OIDC. The Zenodo token
  that archives releases is the one deliberate exception, because Zenodo offers no equivalent. It
  lives in GitHub's encrypted settings, never in a file.
- **Naming a pest and a region is fine**, as `working_agreements.md` says. Alfalfa weevil in New
  Mexico is published science, and that biology drives the design.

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
- **Provenance here means** method, thresholds, cutoff and package version, attached to every
  output and passed through from the input (the shared rule is in `working_agreements.md`).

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

The shared Git practice, including when to rebase merge and how to merge a stack of pull requests,
is in `working_agreements.md`. What follows is specific to this repository.

### Repository settings, for reference

- **`main` is protected, with no bypass actors.** A direct push fails for everyone, admins
  included. "Branch first" is now enforced rather than remembered.
- **A pull request is required. Approvals are not**, deliberately: the review gate here is the
  test-list conversation, which happens before code exists. Requiring a second human on a
  two-person repository would block on availability rather than improve review.
- **Five status checks are required**, all from `.github/workflows/ci.yml`: `lint`,
  `test (3.12)`, `test (3.13)`, `test (3.14)` and `sdist-roundtrip`. Rename a check and the rule
  must be updated in the same change, or pull requests block on a check that never runs.
- **Branches are not required to be up to date with `main`**, so a branch created before another
  pull request merged is not blocked. That rule costs a full cycle to discover and buys little at
  this traffic.
- **Unresolved review threads block merge.**
- **Merged branches are deleted.**
- **All three merge methods are enabled.** Squash is the default by convention, and rebase merge is
  for branches whose commits record separate decisions — as #10 and #11 were, on 2026-12-17.

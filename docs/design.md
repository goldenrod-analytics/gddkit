# gddkit — Design

**Status:** First draft. Covers only what has actually been decided; §7 lists
what has not.

`docs/requirements.md` says what the library must do and why. This document says
how the code is arranged to do it. Where the two disagree, requirements wins for
behaviour and this document is the bug.

Most of what is here arrived by migration: it was written into requirements §7
before this document existed, which was the wrong home for module layout and
routing.

---

## 1. Module Layout

```
src/gddkit/
  __init__.py    # public API
  _kernels.py    # the math: array-generic, elementwise
  _cutoffs.py    # upper-threshold cutoff logic
  _engine.py     # cohorts, stage ladder, accumulation
  _validate.py   # argument and unit checking
  _labeled.py    # xarray only: unit attrs, output provenance
```

Everything except `__init__.py` is private. Requirements §10 keeps the library
on 0.x until a real consumer has used it, and a small public surface is what
makes that promise cheap to keep — a caller who wants the unchecked math can
reach into `_kernels`, and owns the consequences.

The split that matters is `_kernels` against `_labeled`. The first holds
arithmetic that does not know what an attribute is; the second holds everything
that reads or writes metadata and no arithmetic at all. `_labeled` never
re-implements or wraps a kernel.

---

## 2. Array-Generic Kernels

Requirements §7 says one computation must serve numpy arrays, dask arrays and
`DataArray`s, with dask staying lazy. This is how.

**Compose kernels exclusively from true ufuncs** — the arithmetic operators,
`maximum`, `minimum`, `clip`, `arcsin`, `sqrt` — with no Python branching on
array values and no indexing that assumes an ndarray.

A *ufunc* is a numpy function applied element by element under a standard
protocol. NEP 13 lets another library intercept those calls by defining
`__array_ufunc__`, and both xarray and dask do. So `np.arcsin(some_dataarray)`
returns a `DataArray` with its dimensions, coordinates and chunking intact,
computed by xarray rather than by numpy, with this library writing nothing to
arrange it. A dask-backed input stays lazy for the same reason.

That is the whole mechanism behind the guarantee: no wrapper, no type branch,
no per-type variant to keep in agreement.

### 2.1 `np.where` is not a ufunc

It dispatches through NEP 18, a different and less uniformly supported protocol.
Reach for `maximum`, `minimum` and `clip` instead. Where a genuine three-way
select is unavoidable, use `xarray.where` inside `_labeled`, where the input
type is already known.

This is not pedantry about protocols. Requirements §3.3 requires the `arcsin`
domain and the zero-amplitude case to be handled without a branch, and clipping
is what makes that possible — reaching for `np.where` instead would silently
cost the property in §1 while looking like ordinary numpy.

### 2.2 `apply_ufunc` is the wrong tool for the per-day methods

It exists to bridge functions that are not already array-generic — ones needing
raw ndarrays, core dimensions, or `dask="parallelized"`. An elementwise ufunc
composition has none of those properties, so using it buys nothing and costs a
second code path plus a hand-maintained `output_dtypes`.

It **is** correct for an operation with a genuine core dimension.
Threshold-crossing detection is a reduction over time with no native xarray
equivalent, and should use it with `input_core_dims=[["time"]]`. Cumulative sum
should not; `DataArray.cumsum` handles it.

If a per-day method appears to need `apply_ufunc`, the kernel is not elementwise.
Fix the kernel.

---

## 3. One Entry Point, Routing On Input Type

Requirements §7 requires that no second door reaches the unvalidated path. The
arrangement is a single public function that inspects its input and routes:

- Labeled input — validate units and the day definition (§6), call the kernel,
  attach provenance.
- Unlabeled input — call the kernel.

**The kernel call is identical on both paths.** Everything type-specific is
metadata work rather than arithmetic. If a second kernel call or a type branch
appears inside `_kernels`, something has gone wrong.

The rejected alternative was two public functions, one per input type. Because
the kernels dispatch on their own, the numpy-only one would have silently
accepted a `DataArray`, computed a correct-looking answer, and skipped unit
validation and provenance — same shape, same dtype, wrong number. The fix is to
not offer the second door.

Mixed input types raise before any computation.

---

## 4. Method Dispatch

Methods are functions; dispatch is a string parameter, per requirements §2's
refusal of a plugin registry or a class per method. The whole per-day method set
is on the order of 150 lines of numpy, and the machinery should match that
scale.

An unknown method name raises, naming the valid ones.

---

## 5. The Labeled Layer

`_labeled` holds only what is xarray-specific:

- Reading and validating the `units` and day-definition attributes (§6).
- Attaching output provenance, and passing through the input's own.

xarray drops attributes on arithmetic by default, so output metadata is set
explicitly here rather than relied upon to survive.

Import xarray inside this module as `import xarray`, not `as xr`, so a reader
cannot mistake library code for the conventional alias in a consumer's script.

---

## 6. Where The Numerical Guards Live

Requirements §3.3 names two degenerate cases that occur in real gridded data,
and requires both to be handled explicitly. Both are guarded inside `_kernels`,
at the point of the expression rather than at the entry point.

That placement is a decision with a reason, and the reason is the same one
behind §2's ufunc rule. They are not two rules that happen to sit near each
other.

### 6.1 Clipping is not a defence against `NaN`; it is what removes a branch

Consider what the `arcsin` case actually is. The sine methods evaluate something
of the form `arcsin((base − mean) / amplitude)`, and there are three situations:
the base falls between the day's minimum and maximum, the whole day is above the
base, or the whole day is below it. That is a **three-way select** — exactly the
construct §2 says cannot be written, because `if` on an array raises and the
elementwise substitute is `np.where`.

Clipping the argument to `[-1, 1]` dissolves the select rather than working
around it. Outside that interval `arcsin` saturates at ±π/2, and **those two
saturation values are the entirely-above and entirely-below answers.** Drive the
argument to +1 and the computed above-threshold portion of the day goes to zero;
drive it to −1 and the result is the whole day's excess over the base. One
expression covers all three situations, composed only of ufuncs, allocating no
mask.

Requirements §3.3 presents clipping as handling a floating-point edge, which it
also does — rounding pushes the argument marginally out of range at the
boundaries. But that is the smaller half. The larger half is that clipping is
how a three-way branch becomes one arithmetic expression, and therefore how the
guarantee in requirements §7 survives contact with a formula that wants a
conditional.

The zero-amplitude case has the same shape. When `tmax == tmin` the divisor
vanishes; guarding it and falling through to the simple-average result — the
correct limit — keeps one expression where a test for "is this day flat" would
have needed a mask.

### 6.2 Why the guards cannot move to validation

The tidying instinct is to check inputs up front: find the degenerate cells,
handle them separately, leave the math clean. **That cannot work here.**

Identifying which cells are degenerate produces a boolean mask. Applying
different treatment per cell is `np.where`. So guarding at the entry point
reintroduces precisely the construct that costs the array-generic property in
§2 — it does not remove the problem, it relocates it somewhere the loss is
harder to see. The guard belongs inside the arithmetic because it *is* the
arithmetic.

This is the realistic future failure, so it is worth naming: someone tidies the
kernels, moves the guards into `_validate`, every test still passes on numpy
fixtures, and dask laziness or xarray passthrough breaks quietly. Tests over
numpy arrays cannot catch it, because on numpy the two arrangements agree.

It also explains a rule in `CLAUDE.md` that otherwise reads as fussiness — *do
not suppress numerical warnings; fix them at the source.* There is no other
place to fix them.

### 6.3 What still needs checking against a source

The argument above reasons from the *shape* of the sine formula rather than from
a published statement of it. That the saturation values coincide with the
entirely-above and entirely-below cases is exactly the sort of claim
requirements §9 says must be confirmed against the primary source before
implementation.

It is a strong argument for this design. It is not a substitute for reading
Baskerville & Emin and the UC IPM definitions.

---

## 7. Not Designed Yet

Named so that silence is not mistaken for a decision.

**The engine's internals.** How cohort state is represented, how a stage
transition carries its remainder, and what `_engine`'s functions take and
return. Requirements §4 fixes the behaviour; nothing here fixes the shape. This
waits on the cohort question settling in the first consumer.

**Public signatures.** The entry points' argument names, ordering and defaults,
and what the simple entry point of §4.5 returns concretely.

**The accumulation gap policy.** Requirements §6 says missing data propagates
and that accumulation must make the caller choose what happens across a gap. The
mechanism for that choice — a parameter, a separate function, a returned count —
is undecided.

**Error types.** Whether the unit and pairing failures raise built-ins or a
library exception hierarchy.

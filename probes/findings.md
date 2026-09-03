# Probe findings

What we learned by measuring the array stack rather than reasoning about it. This is the durable
record — the scripts are the means, these findings are the point.

**How to use this file.** Each probe gets a section. Until it runs, the section states the question
and stays marked *Open*. When it runs, record the date, the environment, what was observed, and the
conclusion — then fold the conclusion into the document that owns it in the same change, and note
here which section it updated.

A finding is a snapshot of what a dependency did on a date, at a version. If a later symptom
suggests it changed again, re-run the probe and add a new dated entry below the old one rather than
editing the old one away.

---

## 1. Which of Appendix A's behaviours hold across the supported xarray range

**Question.** `docs/design.md` Appendix A records measurements taken on one version — xarray
2026.7.0, dask 2026.8.0, numpy 2.5.2. The package floor is `xarray>=2023.1.0`, three years below
that, and the design's open decisions ask whether the floor still describes what has been checked.
Which behaviours are stable across the range, and where does any of them change?

**Run 2026-09-03**, with `probe_xarray_versions.py` under `uv`-built Python 3.11 environments, one
per xarray version, dask and pandas resolved freely.

### Stable across every version tested, 2023.1.0 through 2026.7.0

These are the load-bearing rules, and none of them depends on the version:

- `np.clip` is not a universal function; on a chunked labelled array it evaluates the graph and
  returns zero attributes. `np.where` returns a bare `ndarray`. Both hold at every version.
- `np.minimum(np.maximum(x, lo), hi)` and the `x.clip(lo, hi)` method both stay chunked and keep
  their attributes, at every version.
- `np.maximum`, `np.minimum`, `np.arcsin`, `np.sqrt` and `np.fmax` are universal functions;
  `np.clip`, `np.where` and `np.cumsum` are not. Unchanged throughout.
- The labelled cumulative sum **skips missing values by default**, which means treating a missing
  day as zero; `skipna=False` propagates, and plain numpy propagates. Unchanged throughout, so the
  trap the accumulation section warns about is real at the floor as well as at the head.
- The stage repair works everywhere: counting boundaries naively gives `0.0` at a masked cell,
  and adding `total - total` puts the missing value back.

### One behaviour changed, at xarray 2025.11.0

Attribute retention through arithmetic and reductions.

| xarray | `a + b` | `a * 2` | `a.cumsum("time")` | `a.sum()` |
| --- | --- | --- | --- | --- |
| 2023.1.0 – 2025.10.0 | dropped | dropped | dropped | dropped |
| 2025.11.0 – 2026.7.0 | kept (agreeing only) | kept | kept | kept |

Confirmed at 2023.1.0, 2023.8.0, 2024.1.1, 2024.6.0, 2024.10.0, 2025.1.1 and 2025.10.0 (all
dropped) and at 2025.11.0, 2025.12.0, 2026.1.0 and 2026.7.0 (all kept).

On the older versions the behaviour is worse than uniform dropping: **survival depended on which
spelling was used.** `np.maximum(x, lo)` kept attributes while `x * 2` and `a + b` dropped them —
the universal-function path and the operator path disagreed.

### What this settles

**The design is insulated from that change, and the rule that insulates it is the one adopted for
a different reason.** Because output metadata is constructed from what the operation did and never
inherited from the input, our results are identical under both behaviours. The rule exists to stop
a degree-day array claiming `units: "degC"`; it also happens to make the library indifferent to a
change that splits the supported range in half.

Two consequences for the documents:

1. Appendix A.6 needs a version qualifier. It is true from 2025.11.0 and false before.
2. The metadata section's *reasoning* needs one sentence: the inheritance hazard exists only from
   2025.11.0, while constructing from scratch is correct on both sides. The conclusion is unchanged.

### A separate defect the probe found

**The declared dependency range admits combinations that cannot import.** `pyproject.toml` has
`numpy>=1.24` and `xarray>=2023.1.0` with no upper bounds. xarray 2023.1.0 fails at import under
NumPy 2:

```
File "xarray/core/dtypes.py", line 43, in <module>
    {np.bytes_, np.unicode_},
AttributeError: `np.unicode_` was removed in the NumPy 2.0 release. Use `np.str_` instead.
```

A resolver is free to choose that pair. xarray 2024.6.0 installs and runs correctly with NumPy
2.4.6, so a floor at or above 2024.6.0 removes the broken region.

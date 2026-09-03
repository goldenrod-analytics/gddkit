"""Measure the xarray behaviours design.md Appendix A depends on, across versions.

Not a test. This is the probe behind the open decision about whether the supported xarray floor
still describes what has been checked (design.md, open decisions). Run it under several xarray
versions and compare the one-line signatures.

Each check prints KEY=VALUE. A change in any value between two versions is a change in behaviour
the design would have to survive.
"""

from __future__ import annotations

import warnings

import numpy as np
import xarray as xr

warnings.simplefilter("ignore")

out: dict[str, str] = {}
out["xarray"] = xr.__version__
out["numpy"] = np.__version__

try:
    import dask
    import dask.array as da

    out["dask"] = dask.__version__
    HAVE_DASK = True
except Exception:
    out["dask"] = "none"
    HAVE_DASK = False


def da_build(values, attrs=None, chunk=False):
    arr = xr.DataArray(
        np.asarray(values, dtype="float64"),
        dims=("time",),
        coords={"time": np.arange(len(values))},
        attrs=attrs or {},
    )
    if chunk and HAVE_DASK:
        arr = arr.chunk({"time": 2})
    return arr


def is_lazy(obj) -> bool:
    return HAVE_DASK and isinstance(getattr(obj, "data", None), da.Array)


# --- A.1: which callables are true universal functions -----------------------------------------
for name in ("clip", "where", "maximum", "minimum", "arcsin", "sqrt", "cumsum", "fmax"):
    out[f"ufunc.{name}"] = str(isinstance(getattr(np, name), np.ufunc))

# --- A.1: behaviour on a chunked, labelled array -----------------------------------------------
if HAVE_DASK:
    x = da_build([1.0, 2.0, 3.0, 4.0], attrs={"units": "degC", "src": "probe"}, chunk=True)

    r = np.clip(x, 1.5, 3.5)
    out["clip.lazy"] = str(is_lazy(r))
    out["clip.attrs"] = str(len(getattr(r, "attrs", {})))

    r = np.minimum(np.maximum(x, 1.5), 3.5)
    out["minmax.lazy"] = str(is_lazy(r))
    out["minmax.attrs"] = str(len(r.attrs))

    r = x.clip(1.5, 3.5)
    out["method_clip.lazy"] = str(is_lazy(r))
    out["method_clip.attrs"] = str(len(r.attrs))

    r = np.arcsin(x / 10.0)
    out["arcsin.lazy"] = str(is_lazy(r))
    out["arcsin.attrs"] = str(len(r.attrs))

    r = np.where(x > 2, x, 0.0)
    out["where.type"] = type(r).__name__

# --- A.3: cumulative sum and missing values ----------------------------------------------------
vals = [1.0, 2.0, np.nan, 4.0, 5.0]
lab = da_build(vals)
out["cumsum.default"] = "propagates" if np.isnan(lab.cumsum("time").values[-1]) else "skips"
out["cumsum.skipna_false"] = (
    "propagates" if np.isnan(lab.cumsum("time", skipna=False).values[-1]) else "skips"
)
out["cumsum.numpy"] = "propagates" if np.isnan(np.cumsum(np.array(vals))[-1]) else "skips"

# --- A.6: attributes through arithmetic and reductions -----------------------------------------
a = da_build([1.0, 2.0, 3.0], attrs={"units": "degC", "shared": "yes", "differs": "a"})
b = da_build([1.0, 1.0, 1.0], attrs={"units": "degC", "shared": "yes", "differs": "b"})

s = a + b
out["add.attrs"] = str(len(s.attrs))
out["add.kept_shared"] = str("shared" in s.attrs)
out["add.kept_differing"] = str("differs" in s.attrs)

out["mul.attrs"] = str(len((a * 2).attrs))
out["ufunc_on_da.attrs"] = str(len(np.arcsin(a / 10.0).attrs))
out["cumsum.attrs"] = str(len(a.cumsum("time").attrs))
out["sum.attrs"] = str(len(a.sum().attrs))
out["argmax.attrs"] = str(len(a.argmax("time").attrs))

# --- the comparison-and-repair trick in the engine ---------------------------------------------
total = da_build([5.0, np.nan, 35.0])
boundaries = [0.0, 10.0, 20.0, 30.0]
naive = sum((total >= bnd).astype(float) for bnd in boundaries)
repaired = naive + (total - total)
out["stage.naive_at_missing"] = repr(float(naive.values[1]))
out["stage.repaired_missing"] = str(bool(np.isnan(repaired.values[1])))

print(" ".join(f"{k}={v}" for k, v in out.items()))

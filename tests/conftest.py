"""Shared fixtures for the daily-calculation tests.

The four input forms of the design's input matrix are built here, because every
test that cares about them needs the same four and they must be built the same
way each time.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import numpy as np
import pytest

DATA = Path(__file__).parent / "data"


def read_csv(name: str) -> list[dict[str, str]]:
    """Read a fixture file. Provenance for each one lives in the .md beside it."""
    with (DATA / name).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


# --------------------------------------------------------------- input forms
#
# "labelled" means xarray, "chunked" means dask. The design's matrix is the
# cross of those two, and the risk lives in the combination rather than in
# either one: np.clip stays lazy on a bare chunked array and evaluates under a
# labelled one, so a test over chunked arrays alone would pass.


def as_plain(values: np.ndarray) -> np.ndarray:
    return np.asarray(values, dtype=float)


def as_chunked(values: np.ndarray) -> Any:
    dask_array = pytest.importorskip("dask.array")
    return dask_array.from_array(as_plain(values), chunks=3)


def as_labeled(values: np.ndarray) -> Any:
    xarray = pytest.importorskip("xarray")
    return xarray.DataArray(
        as_plain(values),
        dims=("time",),
        attrs={"units": "degF", "day_definition": "local midnight"},
    )


def as_labeled_chunked(values: np.ndarray) -> Any:
    return as_labeled(values).chunk({"time": 3})


INPUT_FORMS = {
    "plain": as_plain,
    "chunked": as_chunked,
    "labeled": as_labeled,
    "labeled_chunked": as_labeled_chunked,
}


@pytest.fixture(params=sorted(INPUT_FORMS))
def input_form(request: pytest.FixtureRequest) -> Any:
    """Parametrises a test over all four forms, naming the form in the test id."""
    return INPUT_FORMS[request.param]


def to_numpy(result: Any) -> np.ndarray:
    """Pull plain values out of whichever form came back, for comparison only."""
    if hasattr(result, "compute"):
        result = result.compute()
    if hasattr(result, "values"):
        result = result.values
    return np.asarray(result, dtype=float)


def is_chunked(result: Any) -> bool:
    """True when the result is still backed by an unevaluated dask graph."""
    underlying = getattr(result, "data", result)
    return type(underlying).__module__.startswith("dask.")


class ComputeSpy:
    """Records whether dask evaluated anything while the block ran.

    **Checking the type of the result is not enough, and finding that out cost
    a mutation test.** np.clip on a chunked labelled array evaluates its own
    sub-expression and returns something numpy-backed -- but the kernel then
    combines that with operands which are still chunked, so the final result is
    dask-backed again and an output-type assertion passes. The laziness was
    already lost in the middle.

    This watches the scheduler instead, so it sees an evaluation wherever in
    the expression it happens. It is also independent of which xarray version
    is installed, which the attribute-based alternative would not be.
    """

    def __init__(self) -> None:
        self.evaluated = False

    def __enter__(self) -> ComputeSpy:
        from dask.callbacks import Callback

        spy = self

        class _Watcher(Callback):  # type: ignore[misc]
            def _start(self, dsk: Any) -> None:
                spy.evaluated = True

        self._watcher = _Watcher()
        self._watcher.__enter__()
        return self

    def __exit__(self, *exc: Any) -> None:
        self._watcher.__exit__(*exc)


# ------------------------------------------------------------ shared fixtures
#
# One series used across the input-form matrix. It contains a missing value on
# purpose: the design calls the cross-form agreement assertion worth more than
# the per-form ones together, and it is the missing value that makes it so.

SHARED_TMIN = np.array([40.0, 55.0, np.nan, 62.0, 71.0, 58.0, 49.0], dtype=float)
SHARED_TMAX = np.array([68.0, 79.0, 84.0, 91.0, 103.0, 77.0, 66.0], dtype=float)


@pytest.fixture
def shared_series() -> tuple[np.ndarray, np.ndarray]:
    return SHARED_TMIN, SHARED_TMAX

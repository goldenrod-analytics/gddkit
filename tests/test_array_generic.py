"""One implementation must serve every supported input type.

The risk lives in the combinations rather than in the types. np.clip stays
unevaluated on a bare chunked array and evaluates the whole graph under a
labelled one, so a suite that never crosses the two would pass while the
property this protects was already lost.

No attribute assertions here. Output metadata is constructed in the labelled
layer, which does not exist yet, and asserting xarray's own propagation would
pass on one half of the supported version range and fail on the other.
"""

from __future__ import annotations

import numpy as np
import pytest

from conftest import INPUT_FORMS, SHARED_TMAX, SHARED_TMIN, ComputeSpy, is_chunked, to_numpy
from gddkit import _kernels

METHODS = [
    "average",
    "single_triangle",
    "single_sine",
    "double_triangle",
    "double_sine",
    "baskerville_emin",
]

BASE, UPPER = 50.0, 80.0


def compute(form, method: str, cutoff: str = "horizontal"):
    tmin_next = np.append(SHARED_TMIN[1:], np.nan)
    return _kernels.daily(
        form(SHARED_TMIN),
        form(SHARED_TMAX),
        method=method,
        base=BASE,
        upper=UPPER,
        cutoff=cutoff,
        tmin_next=form(tmin_next) if method.startswith("double") else None,
    )


@pytest.mark.parametrize("method", METHODS)
def test_the_result_keeps_the_type_it_was_given(method: str, input_form) -> None:
    got = compute(input_form, method)
    given = input_form(SHARED_TMIN)
    assert type(got) is type(given), f"got {type(got)}, input was {type(given)}"


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("form_name", ["chunked", "labeled_chunked"])
def test_a_chunked_input_comes_back_unevaluated(method: str, form_name: str) -> None:
    """The load-bearing assertion of this module.

    A function that returns the right numbers while quietly computing the graph
    has cost the laziness the whole design is arranged around, and nothing about
    the values would show it.
    """
    with ComputeSpy() as spy:
        got = compute(INPUT_FORMS[form_name], method)

    assert not spy.evaluated, (
        f"{method} evaluated part of a chunked input while building the result; "
        "something in the kernel is not a universal function"
    )
    assert is_chunked(got), f"{method} returned something no longer backed by a dask graph"


@pytest.mark.parametrize("method", METHODS)
def test_every_input_form_produces_the_same_values(method: str) -> None:
    """Worth more than the per-form assertions together, because it catches
    divergence nobody predicted rather than divergence somebody listed.

    The shared series contains a missing value on purpose: that is what makes
    this catch a default that treats absent as zero on one path and not another.
    """
    results = {name: to_numpy(compute(form, method)) for name, form in INPUT_FORMS.items()}
    reference = results["plain"]

    assert np.isnan(reference).any(), (
        "the shared fixture must contain a missing value, or this test is weaker than it looks"
    )
    for name, values in results.items():
        np.testing.assert_allclose(
            values,
            reference,
            equal_nan=True,
            rtol=0,
            atol=0,
            err_msg=f"{name} disagrees with the plain-array result for {method}",
        )


@pytest.mark.parametrize("method", METHODS)
def test_the_labelled_result_keeps_its_dimensions_and_coordinates(method: str) -> None:
    """The labelled layer builds metadata; the kernel must not lose the labels
    that let it. Dimensions and shape are structure, not attributes."""
    xarray = pytest.importorskip("xarray")
    got = compute(INPUT_FORMS["labeled"], method)
    assert isinstance(got, xarray.DataArray)
    assert got.dims == ("time",)
    assert got.shape == SHARED_TMIN.shape


def test_a_scalar_day_works_as_well_as_a_series() -> None:
    """Nothing here may assume an array. The engine treats a grid, a point and a
    single day the same way because nothing was written that could tell them
    apart."""
    got = _kernels.daily(
        np.float64(12.0),
        np.float64(28.0),
        method="single_sine",
        base=BASE,
        upper=UPPER,
        cutoff="horizontal",
    )
    assert np.isscalar(got) or np.asarray(got).ndim == 0


def test_a_two_dimensional_grid_is_not_special() -> None:
    """time is the only dimension this library names. Every other one comes out
    with the shape it went in with, and no code asks how many there are."""
    tmin = np.array([[40.0, 55.0], [np.nan, 62.0], [71.0, 58.0]])
    tmax = tmin + 20.0
    got = np.asarray(
        _kernels.daily(
            tmin, tmax, method="single_sine", base=BASE, upper=UPPER, cutoff="horizontal"
        )
    )
    assert got.shape == (3, 2)
    assert np.isnan(got[1, 0])

"""Which dimension is time, and what happens when it is not the first one.

The library identified the time axis by **position**: ``_TIME_AXIS = 0``,
``dims[0]``, ``cumsum(axis=0)``, ``argmax(axis=0)``. The design says the
opposite in as many words -- that ``time`` is the only input dimension this
library names -- and the name appeared nowhere in the source. No document stated
the positional constraint either, so a caller had no way to learn it except by
getting a wrong answer.

Two different problems live here, with two different answers.

**A labelled array can be fixed**, because it carries dimension names. Half of
all gridded products are laid out ``(y, x, time)``, and any ``transpose`` or
``stack`` produces that ordering too. Such an array used to be refused with a
message about the time axis not being in ascending order -- which was a
statement about the ``y`` coordinate.

**A plain array cannot be fixed**, because there is nothing to consult. It joins
the unchecked time axis on the list of things this library cannot know, and the
warning that already fires there has to say so.
"""

from __future__ import annotations

import warnings

import numpy as np
import pytest

import gddkit
from gddkit import _errors

xarray = pytest.importorskip("xarray")

DAYS = 12
ATTRS = {"units": "degC", "day_definition": "local midnight"}


def time_coord(length: int = DAYS) -> np.ndarray:
    return np.datetime64("2020-03-01") + np.arange(length)


def grid(values: np.ndarray, dims: tuple[str, ...]) -> xarray.DataArray:
    sizes = dict(zip(dims, values.shape, strict=True))
    coords = {"time": time_coord(sizes["time"])}
    return xarray.DataArray(values, dims=dims, coords=coords, attrs=dict(ATTRS))


def temperatures(dims: tuple[str, ...]) -> tuple[xarray.DataArray, xarray.DataArray]:
    """The same weather laid out however the caller happens to hold it."""
    rng = np.random.default_rng(20260907)
    base = rng.uniform(6.0, 26.0, size=(DAYS, 3, 4))
    tmin = base
    tmax = base + 9.0
    if dims == ("y", "x", "time"):
        tmin = np.moveaxis(tmin, 0, -1)
        tmax = np.moveaxis(tmax, 0, -1)
    return grid(tmin, dims), grid(tmax, dims)


def accumulation() -> gddkit.AccumulationParams:
    return gddkit.AccumulationParams(base_temp=10.0, method="single_sine")


def stages() -> gddkit.StageParams:
    return gddkit.StageParams.derived_from(
        accumulation(),
        stage_requirements=(20.0, 15.0, 25.0),
        stage_names=("egg", "larva", "pupa", "adult"),
    )


def canonical(result: object) -> np.ndarray:
    """Values in a fixed dimension order, so two layouts can be compared."""
    ordered = result.transpose(*sorted(result.dims))  # type: ignore[union-attr]
    return np.asarray(ordered.values, dtype=float)


# ------------------------------------------------- the answer does not depend
#                                                    on which axis time sits on


def through_daily(dims):
    tmin, tmax = temperatures(dims)
    return gddkit.daily_gdd(tmin, tmax, accumulation=accumulation(), carry_attrs=[])


def through_accumulate(dims):
    return gddkit.accumulate(through_daily(dims), accumulation=accumulation(), carry_attrs=[])


def through_stage_index(dims):
    return gddkit.stage_index(through_accumulate(dims), stage_params=stages(), carry_attrs=[])


def through_stage_distribution(dims):
    return gddkit.stage_distribution(
        through_accumulate(dims), stage_params=stages(), carry_attrs=[]
    )


def through_crossings(dims):
    return gddkit.crossings(through_accumulate(dims), stage_params=stages(), carry_attrs=[])


ENTRY_POINTS = {
    "daily_gdd": through_daily,
    "accumulate": through_accumulate,
    "stage_index": through_stage_index,
    "stage_distribution": through_stage_distribution,
    "crossings": through_crossings,
}


@pytest.mark.parametrize("entry_point", sorted(ENTRY_POINTS))
def test_a_time_last_layout_gives_the_same_answer_as_a_time_first_one(entry_point: str) -> None:
    """Stated once, over every entry point, because the property is "the answer
    does not depend on dimension order" and a new entry point should join it
    rather than be forgotten.
    """
    run = ENTRY_POINTS[entry_point]
    time_first = run(("time", "y", "x"))
    time_last = run(("y", "x", "time"))
    np.testing.assert_allclose(
        canonical(time_last),
        canonical(time_first),
        err_msg=f"{entry_point} disagrees between (time, y, x) and (y, x, time)",
    )


def test_a_time_last_array_is_not_refused() -> None:
    """It used to raise, and the message described the y coordinate: "the time
    axis is not in ascending order, or repeats a date"."""
    tmin, tmax = temperatures(("y", "x", "time"))
    gddkit.daily_gdd(tmin, tmax, accumulation=accumulation(), carry_attrs=[])


def test_an_array_with_no_time_dimension_is_refused_and_the_message_says_so() -> None:
    """Naming what is wrong. Checking whichever dimension came first and reporting
    a confusing failure about it is what happened before."""
    rng = np.random.default_rng(1)
    values = rng.uniform(5.0, 20.0, size=(DAYS, 3))
    tmin = xarray.DataArray(values, dims=("day", "site"), attrs=dict(ATTRS))
    tmax = tmin + 8.0
    tmax.attrs = dict(ATTRS)

    with pytest.raises(_errors.TimeAxisError) as raised:
        gddkit.daily_gdd(tmin, tmax, accumulation=accumulation(), carry_attrs=[])

    message = str(raised.value)
    assert "time" in message
    assert "day" in message and "site" in message, (
        f"the message should name the dimensions the array does have: {message}"
    )


def test_the_time_span_metadata_describes_time_and_not_whichever_axis_came_first() -> None:
    tmin, tmax = temperatures(("y", "x", "time"))
    got = gddkit.daily_gdd(tmin, tmax, accumulation=accumulation(), carry_attrs=[])
    assert got.attrs["day_count"] == DAYS
    assert got.attrs["time_span"].startswith("2020-03-01/")


def test_a_chunked_time_last_array_stays_chunked_and_keeps_its_attributes() -> None:
    """Dimension order and laziness meet in transpose, so they are checked
    together."""
    pytest.importorskip("dask.array")
    tmin, tmax = temperatures(("y", "x", "time"))
    got = gddkit.accumulate(
        gddkit.daily_gdd(
            tmin.chunk({"time": 4}),
            tmax.chunk({"time": 4}),
            accumulation=accumulation(),
            carry_attrs=[],
        ),
        accumulation=accumulation(),
        carry_attrs=[],
    )
    assert type(got.data).__module__.startswith("dask")
    assert got.attrs["units"] == "degC day"


# ---------------------------------------------- what a plain array cannot know


def test_the_plain_array_warning_says_time_must_be_the_first_axis() -> None:
    """A documentation test, and marked as one rather than dressed up as
    detection. Nothing in a plain array reveals which axis is time, so a
    ``(cell, time)`` layout accumulates across cells and there is no way to
    notice. The one thing the library can do is say so.
    """
    daily = np.ones((2, DAYS))
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        gddkit.accumulate(daily, accumulation=accumulation())

    unchecked = [
        warning
        for warning in caught
        if issubclass(warning.category, _errors.UncheckedTimeAxisWarning)
    ]
    assert unchecked, "a plain array should warn that its time axis was not checked"
    message = str(unchecked[0].message)
    assert "first" in message, (
        f"the warning must say which axis has to be time, since nothing else can: {message}"
    )

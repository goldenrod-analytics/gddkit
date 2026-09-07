"""The contract and metadata findings from the fresh-eyes review.

These are gathered rather than filed under each module because they are one
argument: **an output must not be able to make a claim that is not true of it**,
whoever asked. Four of them are ways a false claim could get attached -- a
carried attribute overwriting a constructed one, two sources disagreeing and the
second quietly winning, a crossing axis whose names do not say what they mark,
and parameters that were never checked against each other at the call.

The rest are refusals that were missing or wrong: units that are the same unit
spelled differently, a time axis finer than daily, and a biofix that cannot be
resolved against an array with no dates.
"""

from __future__ import annotations

import warnings

import numpy as np
import pytest

xarray = pytest.importorskip("xarray")

import gddkit  # noqa: E402
from gddkit import _errors  # noqa: E402

DAYS = np.arange("2026-03-01", "2026-03-09", dtype="datetime64[D]")
TMIN = np.array([4.0, 6.0, 9.0, 12.0, 15.0, 18.0, 17.0, 14.0])
TMAX = np.array([14.0, 17.0, 21.0, 26.0, 29.0, 32.0, 30.0, 25.0])


def acc(**overrides) -> gddkit.AccumulationParams:
    kwargs = {"base_temp": 10.0, "method": "single_sine"}
    kwargs.update(overrides)
    return gddkit.AccumulationParams(**kwargs)


def stages_of(accumulation=None) -> gddkit.StageParams:
    accumulation = accumulation or acc()
    return gddkit.StageParams.derived_from(
        accumulation,
        stage_requirements=(20.0, 15.0, 25.0),
        stage_names=("egg", "larva", "pupa", "adult"),
        events=(gddkit.IntoStage("hatch", stage="egg", degree_days=16.0),),
    )


def labelled(values, **attrs):
    carried = {"units": "degC", "day_definition": "local midnight"}
    carried.update(attrs)
    return xarray.DataArray(values, dims=("time",), coords={"time": DAYS}, attrs=carried)


def cumulative(**attrs):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        daily = gddkit.daily_gdd(
            labelled(TMIN, **attrs), labelled(TMAX, **attrs), accumulation=acc(), carry_attrs=[]
        )
        return gddkit.accumulate(daily, accumulation=acc(), carry_attrs=[])


# ------------------------------------------- a carried attribute cannot lie


def test_carrying_units_onto_degree_days_is_refused() -> None:
    """The exact falsehood the constructed-metadata rule exists to prevent was
    one keyword away: `carry_attrs=["units"]` put `units: degC` back on an array
    of degree days, because carried attributes were merged last and overwrote
    what was constructed."""
    with pytest.raises(_errors.ParameterError) as raised:
        gddkit.daily_gdd(labelled(TMIN), labelled(TMAX), accumulation=acc(), carry_attrs=["units"])
    assert "units" in str(raised.value)


def test_carrying_any_constructed_attribute_is_refused_not_only_units() -> None:
    """`long_name` is the same problem wearing different clothes: carried from a
    daily array onto an accumulated one it reads "daily degree days", which is
    false of the result and looks entirely deliberate."""
    daily = gddkit.daily_gdd(labelled(TMIN), labelled(TMAX), accumulation=acc(), carry_attrs=[])
    with pytest.raises(_errors.ParameterError):
        gddkit.accumulate(daily, accumulation=acc(), carry_attrs=["long_name"])


def test_a_source_attribute_that_collides_with_nothing_still_carries() -> None:
    """The refusal must not swallow the feature. `fetch_datetime` describes the
    input and nothing constructed shares its name."""
    got = gddkit.daily_gdd(
        labelled(TMIN, fetch_datetime="2026-03-09T01:00Z"),
        labelled(TMAX, fetch_datetime="2026-03-09T01:00Z"),
        accumulation=acc(),
        carry_attrs=["fetch_datetime"],
    )
    assert got.attrs["fetch_datetime"] == "2026-03-09T01:00Z"


def test_carrying_an_attribute_the_two_inputs_disagree_about_is_refused() -> None:
    """It used to take the second input's value silently. Two variables fetched
    at different moments disagree about the fetch time, and stamping one of them
    as though it described both is a claim nobody made."""
    with pytest.raises(_errors.ParameterError) as raised:
        gddkit.daily_gdd(
            labelled(TMIN, fetch_datetime="2026-03-09T01:00Z"),
            labelled(TMAX, fetch_datetime="2026-03-09T09:00Z"),
            accumulation=acc(),
            carry_attrs=["fetch_datetime"],
        )
    message = str(raised.value)
    assert "fetch_datetime" in message
    assert "01:00" in message and "09:00" in message, (
        f"the refusal should show both values rather than only naming the attribute: {message}"
    )


# --------------------------------- the warning is about the source, not about us


def test_the_provenance_warning_does_not_report_gddkit_s_own_attributes() -> None:
    """The ordinary three-step pipeline warned about nine attributes it had
    stamped one step earlier. None of them is source provenance, and several
    would be actively wrong if carried. Noise like that gets filtered before the
    one time it matters."""
    daily = gddkit.daily_gdd(labelled(TMIN), labelled(TMAX), accumulation=acc(), carry_attrs=[])
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        gddkit.accumulate(daily, accumulation=acc())
    provenance = [w for w in caught if issubclass(w.category, _errors.ProvenanceWarning)]
    assert not provenance, "nothing on that input was source provenance: " + "; ".join(
        str(w.message)[:200] for w in provenance
    )


def test_real_source_provenance_is_still_reported() -> None:
    """The quieting must not cost the warning its job."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        gddkit.daily_gdd(
            labelled(TMIN, prism_element="tmin"),
            labelled(TMAX, prism_element="tmax"),
            accumulation=acc(),
        )
    provenance = [w for w in caught if issubclass(w.category, _errors.ProvenanceWarning)]
    assert provenance, "a dropped source attribute should still be reported"
    assert "prism_element" in str(provenance[0].message)


# ------------------------------------------------------- units are a unit, not a string


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("degC", "degree_Celsius"),
        ("degC", "Degrees C"),
        ("celsius", "degC"),
        ("degF", "degree_Fahrenheit"),
        ("degF", "Degrees F"),
    ],
)
def test_the_same_unit_spelled_differently_is_the_same_unit(left: str, right: str) -> None:
    """Requirements says to accept the CF-conventional spellings. Only case
    folding was implemented, so `degC` against `degree_Celsius` was refused as a
    disagreement -- and the sibling package stamps `units` from the raster's own
    metadata, so the spelling is not ours to choose."""
    got = gddkit.daily_gdd(
        labelled(TMIN, units=left), labelled(TMAX, units=right), accumulation=acc(), carry_attrs=[]
    )
    assert got.attrs["units"].endswith(" day")


def test_celsius_and_fahrenheit_are_still_refused() -> None:
    """The equivalence table must not become a coercion table."""
    with pytest.raises(_errors.UnitsError):
        gddkit.daily_gdd(
            labelled(TMIN, units="degC"),
            labelled(TMAX, units="degF"),
            accumulation=acc(),
            carry_attrs=[],
        )


# --------------------------------------------------- a time axis finer than daily


def test_a_sub_daily_axis_is_refused_for_being_sub_daily() -> None:
    """It used to raise "not in ascending order, or repeats a date", neither of
    which is true of an hourly axis. The day-length arithmetic truncated every
    sub-day step to zero and fell into the wrong branch. A message reports what
    was observed."""
    hourly = np.arange("2026-03-01T00", "2026-03-01T08", dtype="datetime64[h]")
    array = xarray.DataArray(
        TMIN,
        dims=("time",),
        coords={"time": hourly},
        attrs={"units": "degC", "day_definition": "local midnight"},
    )
    with pytest.raises(_errors.TimeAxisError) as raised:
        gddkit.daily_gdd(array, array + 8.0, accumulation=acc(), carry_attrs=[])
    message = str(raised.value).lower()
    assert "ascending" not in message and "repeats" not in message, (
        f"the axis ascends and repeats nothing; the message should say it is finer "
        f"than daily: {message}"
    )
    assert "daily" in message


# ------------------------------------------------- resolving a biofix needs dates


def test_resolving_a_biofix_against_a_plain_array_is_refused_with_a_typed_error() -> None:
    """It raised AttributeError: 'numpy.ndarray' object has no attribute 'dims'.
    A calendar date cannot be resolved against integers, and saying so is the
    whole answer."""
    anchored = acc(biofix=gddkit.FixedDate(3, 4))
    with pytest.raises(_errors.GddkitError) as raised:
        gddkit.resolve_biofix(anchored, time=np.arange(8))
    assert "dates" in str(raised.value).lower()


def test_resolving_a_biofix_returns_a_position_on_the_labelled_path() -> None:
    """A position, deliberately, because that is what `accumulate(start=...)`
    takes. The design said a date; requiring every caller to convert one back
    buys nothing."""
    anchored = acc(biofix=gddkit.FixedDate(3, 4))
    assert gddkit.resolve_biofix(anchored, time=labelled(TMIN)) == 3


# ------------------------------------- the two parameter objects, checked at the call


def test_phenology_refuses_parameters_that_were_not_derived_against_each_other() -> None:
    """The failure requirements calls the reason the two objects are bound at
    all: accumulate above 50, compare against a ladder derived above 48, and
    nothing about the answer looks wrong."""
    fitted = acc(base_temp=10.0)
    ladder = stages_of(fitted)
    other = acc(base_temp=8.0)
    with pytest.raises(_errors.ParameterMismatch):
        gddkit.phenology(
            labelled(TMIN),
            labelled(TMAX),
            accumulation=other,
            stage_params=ladder,
            carry_attrs=[],
        )


def test_a_labelled_total_carries_the_parameters_it_was_built_with_and_they_are_checked() -> None:
    """The three-step path is where this actually bites: no single call sees both
    objects, so the check has to come from what the array itself records."""
    ladder = stages_of(acc(base_temp=8.0))
    with pytest.raises(_errors.ParameterMismatch):
        gddkit.stage_index(cumulative(), stage_params=ladder, carry_attrs=[])


def test_a_matched_pair_is_accepted_on_both_paths() -> None:
    ladder = stages_of()
    gddkit.stage_index(cumulative(), stage_params=ladder, carry_attrs=[])
    gddkit.phenology(
        labelled(TMIN), labelled(TMAX), accumulation=acc(), stage_params=ladder, carry_attrs=[]
    )


def test_an_array_this_library_did_not_produce_is_not_second_guessed() -> None:
    """No recorded parameters, no check. Refusing here would make the library
    unusable on a total a caller computed themselves."""
    plain = xarray.DataArray(
        np.linspace(0.0, 90.0, 8),
        dims=("time",),
        coords={"time": DAYS},
        attrs={"units": "degC day", "day_definition": "local midnight"},
    )
    gddkit.stage_index(plain, stage_params=stages_of(), carry_attrs=[])


# ------------------------------------------------- saying what a crossing name marks


def test_a_crossing_says_whether_its_names_are_stages_entered_or_completed() -> None:
    """For ("egg", "larva", "pupa", "adult") the axis is labelled
    ['egg', 'larva', 'pupa'] and each name is the stage *completed*. A caller
    zipping names to values reads `egg: 4` as "became an egg on day 4", which is
    the opposite."""
    got = gddkit.crossings(cumulative(), stage_params=stages_of(), carry_attrs=[])
    assert "crossing_names_mark" in got.attrs
    assert "complet" in got.attrs["crossing_names_mark"].lower()


def test_a_crossing_carries_the_accumulation_start_it_is_counted_from() -> None:
    """The design says a caller converts a count to a date by adding it to the
    accumulation start, "which the output already carries". It did not."""
    got = gddkit.crossings(cumulative(), stage_params=stages_of(), carry_attrs=[])
    assert "accumulation_start" in got.attrs


# ------------------------------------------------------------- the marker ships


def test_the_typing_marker_is_in_the_installed_package_not_only_the_repository() -> None:
    """A `py.typed` sitting in the source tree and missing from the wheel makes
    every annotation invisible to a consumer, and nothing in a source checkout
    would show it. pitfalls.md lists this under "do now"."""
    from importlib.resources import files

    assert (files("gddkit") / "py.typed").is_file()


# --------------------------------------------- an empty axis is still an axis


def test_event_crossings_with_no_events_returns_the_type_it_was_given() -> None:
    """Events are optional, so this is the default call. It raised
    AttributeError: 'numpy.ndarray' object has no attribute 'dims', because the
    empty axis was built as a bare numpy array whatever came in."""
    bare = gddkit.StageParams.derived_from(
        acc(),
        stage_requirements=(20.0, 15.0, 25.0),
        stage_names=("egg", "larva", "pupa", "adult"),
    )
    got = gddkit.event_crossings(cumulative(), stage_params=bare, carry_attrs=[])
    assert isinstance(got, xarray.DataArray)
    assert got.sizes["event"] == 0
    assert got.sizes["cohort"] == 1


def test_an_empty_event_axis_does_not_evaluate_a_chunked_input() -> None:
    """The old path called .compute() to learn a shape that was already known,
    which would evaluate a whole graph in order to build an array holding
    nothing."""
    pytest.importorskip("dask.array")
    from conftest import ComputeSpy

    bare = gddkit.StageParams.derived_from(
        acc(),
        stage_requirements=(20.0, 15.0, 25.0),
        stage_names=("egg", "larva", "pupa", "adult"),
    )
    chunked = cumulative().chunk({"time": 3})
    with ComputeSpy() as spy:
        gddkit.event_crossings(chunked, stage_params=bare, carry_attrs=[])
    assert not spy.evaluated


# ------------------------------------------- the distribution names its stages


def test_a_distribution_carries_its_stage_names_as_a_coordinate() -> None:
    """The fractions are meaningless without them, and a bare integer axis makes
    the caller keep the ladder beside the array. The design said so from the
    start; only the attribute was ever written."""
    got = gddkit.stage_distribution(cumulative(), stage_params=stages_of(), carry_attrs=[])
    assert "stage" in got.coords
    assert list(got.coords["stage"].values) == ["egg", "larva", "pupa", "adult"]


def test_a_distribution_can_be_selected_by_stage_name() -> None:
    """Which is the point of a coordinate over an attribute."""
    got = gddkit.stage_distribution(cumulative(), stage_params=stages_of(), carry_attrs=[])
    larva = got.sel(stage="larva")
    assert larva.shape == (got.sizes["time"],)


# ------------------------------------------------- a day that runs backwards


def test_a_day_whose_maximum_is_below_its_minimum_is_reported() -> None:
    """Swapped or quality-flagged station values are real. The methods do not
    agree about such a day -- averaging and single sine give 10.0 where the
    single triangle gives 15.0 -- so what comes back is a plausible number and
    not a meaningful one."""
    with pytest.warns(_errors.InvertedDayWarning):
        gddkit.daily_gdd(np.array([25.0]), np.array([15.0]), accumulation=acc())


def test_an_ordinary_day_does_not_warn() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error", _errors.InvertedDayWarning)
        gddkit.daily_gdd(np.array([10.0]), np.array([25.0]), accumulation=acc())


def test_an_equal_minimum_and_maximum_does_not_warn() -> None:
    """A day with no diurnal range is degenerate, not inverted, and the kernels
    handle it deliberately."""
    with warnings.catch_warnings():
        warnings.simplefilter("error", _errors.InvertedDayWarning)
        gddkit.daily_gdd(np.array([15.0]), np.array([15.0]), accumulation=acc())


def test_a_chunked_input_is_not_read_to_look_for_inverted_days() -> None:
    """The same trade the stage-advance warning makes: reading the values would
    evaluate the graph, which costs the laziness the design is arranged around
    in order to raise something the caller may not want."""
    dask_array = pytest.importorskip("dask.array")
    from conftest import ComputeSpy

    low = dask_array.from_array(np.array([25.0, 25.0]), chunks=1)
    high = dask_array.from_array(np.array([15.0, 15.0]), chunks=1)
    with ComputeSpy() as spy, warnings.catch_warnings():
        warnings.simplefilter("error", _errors.InvertedDayWarning)
        gddkit.daily_gdd(low, high, accumulation=acc())
    assert not spy.evaluated

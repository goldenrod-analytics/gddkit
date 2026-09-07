"""The public surface: one function per job, routing on what it was given.

**There is no second door.** The tempting extra is an entry point for callers
with plain arrays and no labels to validate. It would accept a labelled array
too, because the arithmetic underneath does not care, and would return the right
shape and dtype -- having checked no units, and constructed no metadata, so the
answer would inherit `units: degC` and claim to be a temperature. A wrong number
that looks entirely correct, found when somebody questions a predicted date
rather than when the call was made.

So every public function routes on its input, and the checks cannot be skipped.
"""

from __future__ import annotations

import warnings

import numpy as np
import pytest

xarray = pytest.importorskip("xarray")

import gddkit  # noqa: E402
from conftest import ComputeSpy, is_chunked, to_numpy  # noqa: E402

DAYS = np.arange("2026-03-01", "2026-03-09", dtype="datetime64[D]")
TMIN = np.array([4.0, 6.0, 9.0, 12.0, 15.0, 18.0, 17.0, 14.0])
TMAX = np.array([14.0, 17.0, 21.0, 26.0, 29.0, 32.0, 30.0, 25.0])


def acc(**overrides) -> gddkit.AccumulationParams:
    kwargs = {
        "base_temp": 10.0,
        "upper_temp": 30.0,
        "cutoff": "horizontal",
        "method": "single_sine",
    }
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


# ------------------------------------------------------- the shape of a call


def test_the_whole_sequence_runs_on_plain_arrays() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        daily = gddkit.daily_gdd(TMIN, TMAX, accumulation=acc())
        cumulative_gdd = gddkit.accumulate(daily, accumulation=acc())
        index = gddkit.stage_index(cumulative_gdd, stage_params=stages_of())
        first = gddkit.crossings(cumulative_gdd, stage_params=stages_of())

    assert len(to_numpy(daily)) == len(TMIN)
    assert list(to_numpy(index)) == [0, 0, 0, 0, 1, 2, 2, 3]
    # One cohort still gets a cohort axis, so the crossings are a row rather than
    # a bare list. The single-item case is the branch nobody exercises otherwise.
    assert to_numpy(first).shape == (1, 3)
    assert list(to_numpy(first)[0]) == [4, 5, 7]


def test_the_whole_sequence_runs_on_labelled_arrays() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        daily = gddkit.daily_gdd(labelled(TMIN), labelled(TMAX), accumulation=acc())
        cumulative_gdd = gddkit.accumulate(daily, accumulation=acc())
        index = gddkit.stage_index(cumulative_gdd, stage_params=stages_of())
    assert isinstance(daily, xarray.DataArray)
    assert list(to_numpy(index)) == [0, 0, 0, 0, 1, 2, 2, 3]


@pytest.mark.parametrize("form", ["plain", "labeled"])
def test_every_entry_point_returns_the_type_it_was_given(form: str) -> None:
    wrap = (lambda v: v) if form == "plain" else labelled
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        daily = gddkit.daily_gdd(wrap(TMIN), wrap(TMAX), accumulation=acc())
        cumulative_gdd = gddkit.accumulate(daily, accumulation=acc())
        for result in (
            daily,
            cumulative_gdd,
            gddkit.stage_index(cumulative_gdd, stage_params=stages_of()),
            gddkit.crossings(cumulative_gdd, stage_params=stages_of()),
            gddkit.event_crossings(cumulative_gdd, stage_params=stages_of()),
        ):
            assert isinstance(result, xarray.DataArray) == (form == "labeled")


def test_a_chunked_labelled_input_stays_unevaluated_through_the_whole_sequence() -> None:
    chunked_min = labelled(TMIN).chunk({"time": 3})
    chunked_max = labelled(TMAX).chunk({"time": 3})
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with ComputeSpy() as spy:
            daily = gddkit.daily_gdd(chunked_min, chunked_max, accumulation=acc())
            cumulative_gdd = gddkit.accumulate(daily, accumulation=acc())
    assert not spy.evaluated, "the sequence evaluated a chunked input"
    assert is_chunked(cumulative_gdd)


# ---------------------------------------------------- the door that must not exist


PUBLIC_CALLS = {
    "daily_gdd": lambda a, b: gddkit.daily_gdd(a, b, accumulation=acc()),
    "accumulate": lambda a, _b: gddkit.accumulate(a, accumulation=acc()),
    "stage_index": lambda a, _b: gddkit.stage_index(a, stage_params=stages_of()),
    "stage_distribution": lambda a, _b: gddkit.stage_distribution(a, stage_params=stages_of()),
    "crossings": lambda a, _b: gddkit.crossings(a, stage_params=stages_of()),
    "event_crossings": lambda a, _b: gddkit.event_crossings(a, stage_params=stages_of()),
    "phenology": lambda a, b: gddkit.phenology(a, b, accumulation=acc(), stage_params=stages_of()),
}

#: `resolve_biofix` takes parameters and a time axis rather than temperature
#: arrays, so it cannot share the call shape above. Named here so that
#: leaving it out is a decision rather than an omission.
DIFFERENT_SHAPE = {"resolve_biofix"}


def test_every_public_entry_point_is_covered_by_these_checks() -> None:
    """The enumeration comes from the public namespace rather than a
    hand-kept list, so a new entry point cannot forget to join. It had
    already forgotten: `phenology` was missing."""
    exported = {
        name
        for name in gddkit.__all__
        if callable(getattr(gddkit, name)) and not isinstance(getattr(gddkit, name), type)
    }
    missing = exported - DIFFERENT_SHAPE - set(PUBLIC_CALLS)
    assert not missing, (
        f"these entry points are exported but reach none of the checks in this "
        f"file: {sorted(missing)}"
    )


@pytest.mark.parametrize("name", sorted(PUBLIC_CALLS))
def test_no_entry_point_accepts_a_labelled_array_without_units(name: str) -> None:
    """The test that matters most in this file.

    A labelled input reaching the arithmetic with its units unchecked would
    return the right shape and the right dtype and the wrong number, and the
    error would surface when somebody questions a predicted date rather than
    when the call was made.
    """
    bare = labelled(TMIN)
    del bare.attrs["units"]
    with pytest.raises(gddkit.UnitsError):
        PUBLIC_CALLS[name](bare, labelled(TMAX))


@pytest.mark.parametrize("name", sorted(PUBLIC_CALLS))
def test_no_entry_point_accepts_a_labelled_array_with_a_bad_time_axis(name: str) -> None:
    days = np.delete(DAYS, 3)
    values = np.arange(len(days), dtype=float)
    gappy = xarray.DataArray(
        values,
        dims=("time",),
        coords={"time": days},
        attrs={"units": "degC", "day_definition": "local midnight"},
    )
    with pytest.raises(gddkit.TimeAxisError):
        PUBLIC_CALLS[name](gappy, gappy)


def test_mixed_input_types_raise_before_anything_is_computed() -> None:
    """One plain array and one labelled array is a caller error, never something
    to coerce. A TypeError as well, so code that has never heard of this library
    catches what it would expect to."""
    with pytest.raises(gddkit.MixedInputTypes) as caught:
        gddkit.daily_gdd(TMIN, labelled(TMAX), accumulation=acc())
    assert isinstance(caught.value, TypeError)

    with pytest.raises(gddkit.MixedInputTypes):
        gddkit.daily_gdd(labelled(TMIN), TMAX, accumulation=acc())


def test_a_plain_input_warns_that_its_time_axis_was_not_checked() -> None:
    """The two paths differ in what they promise, and say so. A plain array
    carries no dates, so a skipped day cannot be detected."""
    with pytest.warns(gddkit.UncheckedTimeAxisWarning):
        gddkit.accumulate(np.array([1.0, 2.0, 3.0]), accumulation=acc(biofix=None))


# ------------------------------------------------------------------ metadata


def test_a_labelled_result_says_what_it_is_rather_than_what_it_came_from() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        daily = gddkit.daily_gdd(labelled(TMIN), labelled(TMAX), accumulation=acc())
    assert daily.attrs["units"] == "degC day"
    assert daily.attrs["units_metadata"] == "temperature: difference"
    assert daily.attrs["day_definition"] == "local midnight"
    assert daily.attrs["gdd_method"] == "single_sine"
    assert daily.attrs["threshold_units"] == "degC"


def test_an_input_id_is_stamped_verbatim_on_the_result() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        daily = gddkit.daily_gdd(
            labelled(TMIN), labelled(TMAX), accumulation=acc(), input_id="run-7"
        )
    assert daily.attrs["input_id"] == "run-7"


def test_source_provenance_is_dropped_with_a_warning_unless_named() -> None:
    with pytest.warns(gddkit.ProvenanceWarning):
        daily = gddkit.daily_gdd(
            labelled(TMIN, prism_element="tmin"),
            labelled(TMAX, prism_element="tmax"),
            accumulation=acc(),
        )
    assert "prism_element" not in daily.attrs

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        kept = gddkit.daily_gdd(
            labelled(TMIN, prism_region="us"),
            labelled(TMAX, prism_region="us"),
            accumulation=acc(),
            carry_attrs=["prism_region"],
        )
    assert kept.attrs["prism_region"] == "us"


# -------------------------------------------------------------- resolve_biofix


def test_resolve_biofix_turns_a_rule_into_a_position() -> None:
    accumulation = acc(biofix=gddkit.FixedDate(month=3, day=4))
    assert gddkit.resolve_biofix(accumulation, time=labelled(TMIN)) == 3


def test_resolve_biofix_refuses_when_an_observation_is_needed_and_absent() -> None:
    accumulation = acc(biofix=gddkit.ObservedEvent("first adult catch"))
    with pytest.raises(gddkit.BiofixUnresolved):
        gddkit.resolve_biofix(accumulation, time=labelled(TMIN))


def test_accumulate_refuses_when_a_rule_is_carried_and_no_start_is_given() -> None:
    accumulation = acc(biofix=gddkit.FixedDate(month=3, day=4))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        daily = gddkit.daily_gdd(labelled(TMIN), labelled(TMAX), accumulation=accumulation)
    with pytest.raises(gddkit.BiofixNotSupplied):
        gddkit.accumulate(daily, accumulation=accumulation)


# ------------------------------------------------------------------ phenology


def test_phenology_computes_nothing_of_its_own() -> None:
    """It calls the three steps in order and does nothing else. Arithmetic in it
    would be the second code path arriving because a convenience function looked
    harmless."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        one_call = gddkit.phenology(
            TMIN,
            TMAX,
            accumulation=acc(),
            stage_params=stages_of(),
            start=gddkit.FIRST_DAY,
        )
        daily = gddkit.daily_gdd(TMIN, TMAX, accumulation=acc())
        cumulative_gdd = gddkit.accumulate(daily, accumulation=acc(), start=gddkit.FIRST_DAY)
        three_calls = gddkit.stage_index(cumulative_gdd, stage_params=stages_of())

    np.testing.assert_array_equal(to_numpy(one_call), to_numpy(three_calls))


def test_phenology_takes_the_same_parameter_objects_as_the_full_path() -> None:
    """A parameter type existing only for the simple path would be the same
    failure as arithmetic in it."""
    import inspect

    signature = inspect.signature(gddkit.phenology)
    assert "accumulation" in signature.parameters
    assert "stage_params" in signature.parameters


def test_phenology_documents_that_it_assumes_no_banked_age() -> None:
    """So a caller who knows that is wrong for their species can see it. Zero is
    the absence of a biological claim rather than a quiet one."""
    text = (gddkit.phenology.__doc__ or "").lower()
    assert "banked" in text and ("zero" in text or "no banked" in text)


def test_phenology_mentions_no_cohorts_in_its_signature() -> None:
    """A caller with one cohort must not have to say so -- requiring "one cohort,
    offset zero, weight one" makes somebody learn a concept in order to opt out
    of it."""
    import inspect

    assert "cohorts" not in inspect.signature(gddkit.phenology).parameters


def test_accumulating_does_not_derive_the_degree_day_unit_a_second_time() -> None:
    """Its input is already degree days.

    Found by running the documented sequence rather than by a unit test: every
    test of the metadata builder called it directly with temperature units, so
    none of them saw `degC day day`. This is the seam the walkthrough exists for.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        daily = gddkit.daily_gdd(labelled(TMIN), labelled(TMAX), accumulation=acc())
        cumulative_gdd = gddkit.accumulate(daily, accumulation=acc())

    assert cumulative_gdd.attrs["units"] == "degC day"
    assert cumulative_gdd.attrs["threshold_units"] == "degC"


def test_the_span_describes_the_result_rather_than_the_input() -> None:
    """`start` slices, so an accumulated array covers fewer days than the
    temperatures it came from. Reporting the input's span would claim days the
    answer does not describe."""
    accumulation = acc(biofix=gddkit.FixedDate(month=3, day=4))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        daily = gddkit.daily_gdd(labelled(TMIN), labelled(TMAX), accumulation=accumulation)
        start = gddkit.resolve_biofix(accumulation, time=labelled(TMIN))
        cumulative_gdd = gddkit.accumulate(daily, accumulation=accumulation, start=start)

    assert len(cumulative_gdd) == len(TMIN) - start
    assert cumulative_gdd.attrs["day_count"] == len(TMIN) - start
    assert cumulative_gdd.attrs["time_span"].startswith("2026-03-04")


# ------------------------------------------- the cohort axis, and reading it


def two_cohort_set(stage_params):
    return gddkit.CohortSet(
        (
            gddkit.Cohort(stage="larva", banked_age=6.0, weight=0.4),
            gddkit.Cohort(stage="egg", banked_age=0.0, weight=0.6),
        ),
        stage_params=stage_params,
    )


def labelled_cumulative(stage_params):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        daily = gddkit.daily_gdd(labelled(TMIN), labelled(TMAX), accumulation=acc(), carry_attrs=[])
        return gddkit.accumulate(daily, accumulation=acc(), carry_attrs=[])


def test_a_labelled_crossing_names_its_cohort_and_boundary_dimensions() -> None:
    """Named, so a caller selects by name rather than counting axes -- which is
    the whole reason the labelled path exists."""
    stage_params = stages_of()
    got = gddkit.crossings(
        labelled_cumulative(stage_params),
        stage_params=stage_params,
        cohorts=two_cohort_set(stage_params),
        carry_attrs=[],
    )
    assert got.dims[:2] == ("cohort", "boundary"), f"got {got.dims}"


def test_a_crossing_carries_the_offsets_and_weights_of_its_rows() -> None:
    """The rows are meaningless without them, and requiring the caller to keep
    the CohortSet beside the array is the thing attributes exist to avoid.

    In row order, so zipping them is correct rather than nearly correct.
    """
    stage_params = stages_of()
    cohorts = two_cohort_set(stage_params)
    got = gddkit.crossings(
        labelled_cumulative(stage_params),
        stage_params=stage_params,
        cohorts=cohorts,
        carry_attrs=[],
    )
    assert got.attrs["cohort_offsets"] == list(cohorts.offsets)
    assert got.attrs["cohort_weights"] == list(cohorts.weights)
    assert len(got.attrs["cohort_offsets"]) == got.sizes["cohort"]


def test_one_cohort_still_reports_its_offset_and_weight() -> None:
    """The single-cohort case takes the same branch, so it cannot rot."""
    stage_params = stages_of()
    got = gddkit.crossings(
        labelled_cumulative(stage_params), stage_params=stage_params, carry_attrs=[]
    )
    assert got.attrs["cohort_offsets"] == [0.0]
    assert got.attrs["cohort_weights"] == [1.0]


def test_the_event_output_carries_the_same_cohort_description() -> None:
    stage_params = stages_of()
    cohorts = two_cohort_set(stage_params)
    got = gddkit.event_crossings(
        labelled_cumulative(stage_params),
        stage_params=stage_params,
        cohorts=cohorts,
        carry_attrs=[],
    )
    assert got.dims[:2] == ("cohort", "event"), f"got {got.dims}"
    assert got.attrs["cohort_offsets"] == list(cohorts.offsets)


def test_a_crossing_does_not_claim_to_be_a_day_number() -> None:
    """It is a count from the accumulation start, so 0 is the first day and 3 is
    the fourth. "Day number" reads as an ordinal and is off by one from what the
    value means -- a misreading that happened in review.
    """
    for function in (gddkit.crossings, gddkit.event_crossings):
        # Collapsed, because the phrase is wrapped across lines in the source and
        # a test that breaks on rewrapping is a test about formatting.
        documented = " ".join((function.__doc__ or "").lower().split())
        assert "day number" not in documented, (
            f"{function.__name__} still describes its values as day numbers"
        )
        assert "days since accumulation started" in documented

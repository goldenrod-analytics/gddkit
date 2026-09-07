"""The labelled layer: attributes, the time axis, and metadata.

Everything type-specific and no arithmetic. It reads the two contract attributes
and refuses input missing either, refuses a time axis that is not consecutive
daily dates, turns a calendar date into a position, and builds the output's
metadata from scratch.

**Two attributes are read and nothing else is required.** Units, because a sum
computed on Fahrenheit is a different number. And the day definition, because a
sum over days ending at 12Z and one over local midnight are different numbers
with nothing in the array to tell them apart.
"""

from __future__ import annotations

import warnings

import numpy as np
import pytest

xarray = pytest.importorskip("xarray")

from gddkit import _biofix, _errors, _labeled  # noqa: E402

DAYS = np.arange("2026-03-01", "2026-03-09", dtype="datetime64[D]")


def labelled(values=None, *, time=DAYS, **attrs):
    """A DataArray carrying whatever attributes a test wants to try."""
    if values is None:
        values = np.arange(len(time), dtype=float)
    carried = {"units": "degC", "day_definition": "local midnight"}
    carried.update(attrs)
    return xarray.DataArray(values, dims=("time",), coords={"time": time}, attrs=carried)


# --------------------------------------------------------- A. what is read in


def test_units_are_read_from_both_inputs() -> None:
    assert _labeled.read_contract(labelled(), labelled()).units == "degC"


@pytest.mark.parametrize("spelling", ["degC", "degc", "DEGC", "DegC"])
def test_the_conventional_spelling_is_accepted_case_insensitively(spelling: str) -> None:
    contract = _labeled.read_contract(labelled(units=spelling), labelled(units=spelling))
    assert contract.units.lower() == "degc"


def test_units_missing_on_either_input_raises() -> None:
    bare = labelled()
    del bare.attrs["units"]
    with pytest.raises(_errors.UnitsError):
        _labeled.read_contract(bare, labelled())
    with pytest.raises(_errors.UnitsError):
        _labeled.read_contract(labelled(), bare)


def test_the_two_inputs_disagreeing_on_units_raises_and_names_both() -> None:
    """The failure this check exists for. Silently mixing Celsius and Fahrenheit
    is the most likely way this library produces a confidently wrong number in a
    deliverable, so it is a correctness feature rather than argument checking."""
    with pytest.raises(_errors.UnitsError) as caught:
        _labeled.read_contract(labelled(units="degC"), labelled(units="degF"))
    message = str(caught.value)
    assert "degC" in message and "degF" in message


def test_the_day_definition_is_read_and_its_absence_raises() -> None:
    bare = labelled()
    del bare.attrs["day_definition"]
    with pytest.raises(_errors.ContractAttributeMissing):
        _labeled.read_contract(bare, labelled())


def test_the_two_inputs_disagreeing_on_the_day_definition_raises() -> None:
    """Same class of error as mixing degree scales, and harder to spot: a total
    summed over days ending at 12Z and one over local midnight are different
    numbers with nothing in the array to tell them apart."""
    with pytest.raises(_errors.ContractAttributeMissing):
        _labeled.read_contract(
            labelled(day_definition="local midnight"),
            labelled(day_definition="24h ending 1200Z"),
        )


def test_the_day_definition_value_is_opaque() -> None:
    """Compared for equality and required present, never parsed. This library
    takes temperatures from anywhere and has no vocabulary of its own for how a
    source bounds a day."""
    contract = _labeled.read_contract(
        labelled(day_definition="whatever the source says"),
        labelled(day_definition="whatever the source says"),
    )
    assert contract.day_definition == "whatever the source says"


def test_the_neutral_name_is_read_first_with_a_bridge_to_the_prefixed_one() -> None:
    """Read `day_definition`; fall back to `prism_day_definition`.

    Reading only a source-prefixed name would be the data-source-specific code
    the non-goals exclude permanently. The fallback is temporary: once the
    sibling package stamps the neutral name in the oldest release supported
    here, it has nothing left to bridge and should be deleted rather than
    assumed load-bearing.
    """
    prefixed = labelled(prism_day_definition="24h ending 1200Z")
    del prefixed.attrs["day_definition"]
    contract = _labeled.read_contract(prefixed, prefixed)
    assert contract.day_definition == "24h ending 1200Z"


def test_the_neutral_name_wins_when_both_are_present() -> None:
    both = labelled(day_definition="local midnight", prism_day_definition="24h ending 1200Z")
    assert _labeled.read_contract(both, both).day_definition == "local midnight"


def test_nothing_beyond_the_two_contract_attributes_is_required() -> None:
    """Three of the sibling's provenance fields are omitted when its metadata
    service is unreachable at fetch time, so a metadata gap upstream can never
    make an array unusable here."""
    minimal = xarray.DataArray(
        np.arange(len(DAYS), dtype=float),
        dims=("time",),
        coords={"time": DAYS},
        attrs={"units": "degC", "day_definition": "local midnight"},
    )
    assert _labeled.read_contract(minimal, minimal).units == "degC"


# ------------------------------------------------------------ B. the time axis


def test_consecutive_daily_dates_pass() -> None:
    _labeled.check_time_axis(labelled())


def test_a_skipped_day_raises() -> None:
    days = np.delete(DAYS, 3)
    with pytest.raises(_errors.TimeAxisError):
        _labeled.check_time_axis(labelled(np.arange(len(days), dtype=float), time=days))


def test_a_duplicated_day_raises() -> None:
    days = np.insert(DAYS, 3, DAYS[3])
    with pytest.raises(_errors.TimeAxisError):
        _labeled.check_time_axis(labelled(np.arange(len(days), dtype=float), time=days))


def test_dates_out_of_order_raise() -> None:
    days = DAYS.copy()
    days[[2, 5]] = days[[5, 2]]
    with pytest.raises(_errors.TimeAxisError):
        _labeled.check_time_axis(labelled(np.arange(len(days), dtype=float), time=days))


def test_a_monthly_axis_raises_and_says_it_is_a_correctness_rule() -> None:
    """Degree days from a month's average are not the sum of that month's daily
    degree days, and near the base temperature the error is total. The sibling
    package serves monthly grids from the same interface as daily ones, so a
    caller will hit this and deserves to know it is not a missing feature.
    """
    months = np.array(["2026-01-01", "2026-02-01", "2026-03-01"], dtype="datetime64[D]")
    with pytest.raises(_errors.TimeAxisError) as caught:
        _labeled.check_time_axis(labelled(np.zeros(3), time=months))
    message = str(caught.value).lower()
    assert "dail" in message
    assert "aggregat" in message or "average" in message or "not the sum" in message


def test_a_single_day_axis_is_valid() -> None:
    """One date is trivially consecutive, and the single-item case is the branch
    nobody exercises."""
    one = np.array(["2026-03-01"], dtype="datetime64[D]")
    _labeled.check_time_axis(labelled(np.zeros(1), time=one))


def test_the_check_reads_dates_and_never_the_grid() -> None:
    """A few hundred dates rather than every cell, so a chunked input stays
    unevaluated while its axis is validated."""
    from conftest import ComputeSpy

    chunked = labelled().chunk({"time": 3})
    with ComputeSpy() as spy:
        _labeled.check_time_axis(chunked)
    assert not spy.evaluated


# ------------------------------------------- C. turning a date into a position


def test_a_fixed_date_resolves_to_its_index_on_the_axis() -> None:
    assert _labeled.position_of(labelled(), _biofix.FixedDate(month=3, day=4)) == 3


def test_a_fixed_date_not_on_the_axis_raises_rather_than_snapping() -> None:
    """Snapping to the nearest would anchor a season on a day the caller did not
    name, and nothing downstream would report it."""
    with pytest.raises(_errors.GddkitError):
        _labeled.position_of(labelled(), _biofix.FixedDate(month=7, day=1))


def test_an_observed_event_resolves_the_supplied_observation() -> None:
    observed = np.datetime64("2026-03-05")
    rule = _biofix.ObservedEvent("first adult catch")
    assert _labeled.position_of(labelled(), rule, observed=observed) == 4


def test_an_observed_event_with_no_observation_raises_biofix_unresolved() -> None:
    """The third branch of the hierarchy: the call is well formed, the data is
    sound, and the season simply cannot be anchored with what exists."""
    rule = _biofix.ObservedEvent("first adult catch")
    with pytest.raises(_errors.BiofixUnresolved) as caught:
        _labeled.position_of(labelled(), rule)
    assert "first adult catch" in str(caught.value), "the message names the missing observation"


def test_a_preceding_stage_rule_resolves_a_date_handed_back_in() -> None:
    """The two-base composition: the caller ran an earlier ladder under a
    different base temperature and hands its crossing date in here."""
    rule = _biofix.PrecedingStage("overwintering")
    assert _labeled.position_of(labelled(), rule, observed=np.datetime64("2026-03-02")) == 1


def test_the_same_rule_resolves_differently_in_a_leap_year() -> None:
    """Which is why the rule carries a month and a day rather than a date."""
    rule = _biofix.FixedDate(month=3, day=1)
    leap = np.arange("2024-02-26", "2024-03-05", dtype="datetime64[D]")
    common = np.arange("2026-02-26", "2026-03-05", dtype="datetime64[D]")
    leap_position = _labeled.position_of(labelled(np.zeros(len(leap)), time=leap), rule)
    common_position = _labeled.position_of(labelled(np.zeros(len(common)), time=common), rule)
    assert leap_position == 4 and common_position == 3


# ------------------------------- D. metadata is constructed, never inherited


def test_degree_days_do_not_claim_to_be_a_temperature() -> None:
    """The specific danger. xarray keeps the attributes its operands agree on, so
    an output built by arithmetic would inherit `units: degC` and carry a
    confident, false claim."""
    attrs = _labeled.daily_attrs(units="degC", accumulation=None)
    assert attrs["units"] == "degC day"
    assert attrs["units"] != "degC"


def test_fahrenheit_input_gives_fahrenheit_degree_days() -> None:
    """The scale the caller accumulated on survives, because this library never
    converts one to the other."""
    assert _labeled.daily_attrs(units="degF", accumulation=None)["units"] == "degF day"


def test_the_output_declares_that_its_values_are_differences() -> None:
    """A Celsius degree used as a difference is not a Celsius reading, and
    converting one as the other turns 1 into 33.8 rather than 1.8. The
    conventions added an attribute for exactly this; a reader told nothing must
    assume it does not know."""
    attrs = _labeled.daily_attrs(units="degC", accumulation=None)
    assert attrs.get("units_metadata") == "temperature: difference"


def test_a_stage_index_carries_names_rather_than_units() -> None:
    """A category wearing an integer. It carries the values the array can take
    and what each one means, so a reader can tell that a 2 is the second instar
    without holding the parameter set alongside."""
    attrs = _labeled.stage_index_attrs(stage_names=("egg", "larva", "adult"))
    assert "units" not in attrs
    assert "egg" in attrs["flag_meanings"]
    assert "-2" in str(attrs["flag_values"]) or -2 in attrs["flag_values"]


def test_a_distribution_is_a_fraction_of_the_population() -> None:
    assert _labeled.distribution_attrs(stage_names=("egg", "larva"))["units"] == "1"


def test_a_crossing_time_is_counted_in_days() -> None:
    attrs = _labeled.crossing_attrs(names=("egg", "larva"))
    assert attrs["units"] == "day"
    assert "-1" in attrs["flag_meanings"] or "never" in attrs["flag_meanings"]


def test_accumulated_units_equal_daily_units_and_that_is_not_an_exception() -> None:
    """Summing does not change what the numbers are.

    The assertion is that each output's metadata is right for what was computed,
    never that it differs from the input's -- the second version would pass a
    function that set the unit to something wrong, and fail on accumulation.
    """
    daily = _labeled.daily_attrs(units="degC", accumulation=None)
    accumulated = _labeled.accumulated_attrs(
        degree_day_units=daily["units"], threshold_units="degC", accumulation=None, start=0
    )
    assert accumulated["units"] == daily["units"] == "degC day"


def test_every_output_carries_the_package_version_and_the_day_definition() -> None:
    attrs = _labeled.common_attrs(
        day_definition="local midnight",
        input_id="run-7",
        time_span="2026-03-01/2026-03-08",
        day_count=8,
    )
    assert attrs["gddkit_version"]
    assert attrs["day_definition"] == "local midnight"
    assert attrs["input_id"] == "run-7"
    assert attrs["time_span"] == "2026-03-01/2026-03-08"
    assert attrs["day_count"] == 8


def test_the_input_id_is_stamped_verbatim() -> None:
    """Not parsed, not validated, not hashed. The library does not compute an
    identifier: hashing the values would evaluate a chunked input, and hashing
    shape and time span alone is weaker than it looks."""
    odd = "  Run #7 / rerun (2026)  "
    attrs = _labeled.common_attrs(day_definition="d", input_id=odd, time_span="s", day_count=1)
    assert attrs["input_id"] == odd


# ------------------------------------ E. provenance is carried only when asked


SOURCE = {
    "units": "degC",
    "day_definition": "local midnight",
    "prism_element": "tmin",
    "prism_region": "us",
    "prism_resolution": "800m",
}


def test_the_default_carries_nothing_and_warns_naming_what_it_dropped() -> None:
    """Carrying nothing cannot state a falsehood. What it can do is lose
    provenance quietly, so it says what went and how to keep it."""
    with pytest.warns(_errors.ProvenanceWarning) as recorded:
        carried = _labeled.carried(SOURCE, carry_attrs=None)
    assert carried == {}
    message = str(recorded[0].message)
    assert "prism_element" in message and "carry_attrs" in message


def test_an_explicit_empty_list_carries_nothing_and_is_silent() -> None:
    """ "Did not say" and "said none" are different questions. This gives a caller
    a way to be quiet that is a recorded decision in their own code rather than a
    suppressed warning."""
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert _labeled.carried(SOURCE, carry_attrs=[]) == {}


def test_naming_attributes_carries_those_and_stays_silent_about_the_rest() -> None:
    """Any explicit list is silent, however short.

    The distinction is between omitting the argument and answering it -- "did not
    say" against "said none" -- not between how much was named. A caller who
    deliberately keeps two of six attributes has considered the question, and
    warning about the other four would be noise they could silence only by
    listing all six and discarding four.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        carried = _labeled.carried(SOURCE, carry_attrs=["prism_region"])
    assert carried == {"prism_region": "us"}


def test_naming_an_attribute_the_input_does_not_have_raises() -> None:
    """Rather than silently carrying nothing, which would look like it worked."""
    with pytest.raises(_errors.GddkitError):
        _labeled.carried(SOURCE, carry_attrs=["prism_nonesuch"])


def test_nothing_warns_when_there_was_no_source_provenance_to_drop() -> None:
    """It fires only when something was actually dropped."""
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert _labeled.carried({"units": "degC", "day_definition": "d"}, carry_attrs=None) == {}


def test_the_contract_attributes_are_not_treated_as_droppable_provenance() -> None:
    """Units and the day definition are read and reconstructed, not carried, so
    they must not appear in the warning as though the caller could ask for them."""
    with pytest.warns(_errors.ProvenanceWarning) as recorded:
        _labeled.carried(SOURCE, carry_attrs=None)
    message = str(recorded[0].message)
    assert "units" not in message and "day_definition" not in message


def test_the_library_names_no_source_fields() -> None:
    """A test on our own source. An earlier sketch listed the attributes to carry,
    which was a set of source-prefixed strings inside a library whose non-goals
    exclude source-specific code permanently -- and which would have carried
    nothing at all from anywhere else.
    """
    import pathlib

    text = pathlib.Path(_labeled.__file__).read_text(encoding="utf-8")
    code = "\n".join(line for line in text.splitlines() if not line.strip().startswith("#"))
    occurrences = code.count("prism_")
    assert occurrences <= 2, (
        f"_labeled mentions a source's field names {occurrences} times; only the "
        "documented day-definition fallback may do so"
    )


def test_the_thresholds_carry_the_units_they_are_stated_in() -> None:
    """Inside the kernels a threshold is assumed to be in the same units as the
    temperatures and nothing converts, so a reader looking at `base_temp: 10.0`
    has to be told which 10 that is."""
    from gddkit import AccumulationParams

    accumulation = AccumulationParams(base_temp=10.0, method="single_sine")
    attrs = _labeled.daily_attrs(units="degC", accumulation=accumulation)
    assert attrs["base_temp"] == 10.0
    assert attrs["threshold_units"] == "degC"
    assert (
        _labeled.daily_attrs(units="degF", accumulation=accumulation)["threshold_units"] == "degF"
    )

"""The ladder and its events: what turns development into life stages.

Requirements are stored per stage rather than as cumulative totals, because that
conversion is lossy in one direction only and per-stage is the direction that
survives an edit. Events are anchored to a stage for the same reason.

Numbers here are deliberately generic. A copy-pasteable parameter set is a
recommendation about an insect in a stranger's field, and this library makes no
such recommendation.
"""

from __future__ import annotations

import copy

import pytest

from gddkit import _biofix, _errors, _params

STAGE_REQUIREMENTS = (100.0, 50.0, 75.0, 120.0)
NAMES = ("first", "second", "third", "fourth", "fifth")


def acc(**overrides) -> _params.AccumulationParams:
    kwargs = {
        "base_temp": 10.0,
        "upper_temp": 30.0,
        "cutoff": "horizontal",
        "method": "single_sine",
        "biofix": _biofix.FixedDate(month=1, day=1),
    }
    kwargs.update(overrides)
    return _params.AccumulationParams(**kwargs)


def ladder(**overrides) -> _params.StageParams:
    accumulation = overrides.pop("accumulation", None) or acc()
    kwargs = {
        "stage_requirements": STAGE_REQUIREMENTS,
        "stage_names": NAMES,
        "accumulation": accumulation,
        "derived_against": accumulation.version,
    }
    kwargs.update(overrides)
    return _params.StageParams(**kwargs)


# --------------------------------------------------------------- the ladder


def test_boundaries_are_the_running_totals_of_the_requirements() -> None:
    assert ladder().boundaries == (100.0, 150.0, 225.0, 345.0)


def test_requirements_are_kept_per_stage_and_not_collapsed() -> None:
    """Do not "simplify" these back into cumulative thresholds. If stages ever
    get their own base temperatures a single accumulator stops being meaningful,
    and the boundaries can no longer be differenced back apart."""
    assert ladder().stage_requirements == STAGE_REQUIREMENTS


def test_it_is_frozen() -> None:
    with pytest.raises(AttributeError):
        ladder().stage_requirements = (1.0,)


def test_it_compares_by_value() -> None:
    assert ladder() == ladder()
    assert ladder() == copy.deepcopy(ladder())


@pytest.mark.parametrize("bad", [0.0, -1.0, -100.0])
def test_a_requirement_of_zero_or_less_raises(bad: float) -> None:
    """A stage every cohort passes through instantly is not biologically
    possible, so it is a mistake in a parameter file."""
    with pytest.raises(_errors.ParameterError):
        ladder(stage_requirements=(100.0, bad, 75.0), stage_names=("a", "b", "c", "d"))


def test_an_empty_ladder_raises() -> None:
    with pytest.raises(_errors.ParameterError):
        ladder(stage_requirements=(), stage_names=("only",))


@pytest.mark.parametrize(
    "names",
    [
        ("first", "second", "third", "fourth"),  # one too few
        ("first", "second", "third", "fourth", "fifth", "sixth"),  # one too many
        ("first",),
    ],
)
def test_the_wrong_number_of_stage_names_raises(names: tuple[str, ...]) -> None:
    with pytest.raises(_errors.ParameterError):
        ladder(stage_names=names)


def test_the_count_error_says_which_end_is_missing_and_why() -> None:
    """This is the thing callers get wrong, so the message has to do more than
    report a count.

    N requirements cut the axis into N+1 intervals, and the *first* name covers
    from the accumulation origin to the first boundary. A caller transcribing a
    published table supplies one name too few and assumes the gap is at the end,
    so a message saying only "expected 5, got 4" sends them to the wrong end.
    """
    with pytest.raises(_errors.ParameterError) as caught:
        ladder(stage_names=("first", "second", "third", "fourth"))
    message = str(caught.value).lower()
    assert "first" in message, "the message must point at the leading interval"
    assert "4" in message and "5" in message, "it must still report what it got and wanted"


def test_duplicate_stage_names_raise() -> None:
    """Cohorts name the stage they are in, so a duplicate makes a cohort
    ambiguous -- and quietly placing somebody's field observation in one of two
    identically named stages is discovered a season later."""
    with pytest.raises(_errors.ParameterError):
        ladder(stage_names=("first", "second", "second", "fourth", "fifth"))


def test_the_final_stage_has_no_requirement_and_absorbs() -> None:
    """N requirements, N+1 names: nothing takes a cohort out of the last one."""
    params = ladder()
    assert len(params.stage_names) == len(params.stage_requirements) + 1
    assert params.requirement_of("fifth") is None


# ------------------------------------------------------------------- events


def test_an_amount_into_a_stage_is_stored_as_given() -> None:
    events = (_params.IntoStage("hatch", stage="first", degree_days=80.0),)
    stored = ladder(events=events).events
    assert stored[0].name == "hatch"
    assert stored[0].stage == "first"
    assert stored[0].offset == pytest.approx(80.0)


def test_a_fraction_of_a_stage_is_multiplied_by_that_stages_requirement() -> None:
    events = (_params.FractionOfStage("halfway", stage="first", fraction=0.5),)
    assert ladder(events=events).events[0].offset == pytest.approx(50.0)


def test_a_cumulative_total_has_the_preceding_boundary_subtracted() -> None:
    """Published models express events three ways and one DDRP parameter file
    uses two of them at once, so all three are accepted and converted at
    construction."""
    events = (_params.CumulativeFromBiofix("hatch", total=130.0),)
    stored = ladder(events=events).events[0]
    assert stored.stage == "second"  # 130 falls between boundaries 100 and 150
    assert stored.offset == pytest.approx(30.0)


def test_the_three_forms_naming_the_same_position_store_the_same_offset() -> None:
    """The test that catches a conversion written backwards."""
    into = ladder(events=(_params.IntoStage("e", stage="second", degree_days=25.0),))
    fraction = ladder(events=(_params.FractionOfStage("e", stage="second", fraction=0.5),))
    cumulative = ladder(events=(_params.CumulativeFromBiofix("e", total=125.0),))

    assert into.events[0].stage == fraction.events[0].stage == cumulative.events[0].stage
    assert into.events[0].offset == pytest.approx(fraction.events[0].offset)
    assert into.events[0].offset == pytest.approx(cumulative.events[0].offset)


def test_a_cumulative_total_landing_exactly_on_a_boundary_raises() -> None:
    """It belongs to two stages at once -- the end of one and the start of the
    next -- and choosing silently moves somebody's number into a stage they did
    not write."""
    with pytest.raises(_errors.ParameterError):
        ladder(events=(_params.CumulativeFromBiofix("e", total=150.0),))


@pytest.mark.parametrize("offset", [0.0, 100.0, 150.0, -5.0])
def test_an_offset_outside_its_stage_raises(offset: float) -> None:
    """Strict at both ends. Zero is the boundary already reported by the stage
    before it, the requirement itself is the next stage's boundary and equally
    already reported, and beyond it the event is really in a later stage."""
    with pytest.raises(_errors.ParameterError):
        ladder(events=(_params.IntoStage("e", stage="first", degree_days=offset),))


@pytest.mark.parametrize("fraction", [0.0, 1.0, -0.1, 1.5])
def test_a_fraction_at_or_outside_the_ends_raises(fraction: float) -> None:
    """The bound is strict so the three input forms cannot disagree: a fraction
    of 1.0 and an offset equal to the requirement name the same position, so
    accepting one and refusing the other would depend on spelling."""
    with pytest.raises(_errors.ParameterError):
        ladder(events=(_params.FractionOfStage("e", stage="first", fraction=fraction),))


def test_any_positive_offset_is_allowed_in_the_final_stage() -> None:
    """It absorbs and has no requirement, so there is no upper bound to check."""
    events = (_params.IntoStage("late", stage="fifth", degree_days=9999.0),)
    assert ladder(events=events).events[0].offset == pytest.approx(9999.0)


def test_an_event_anchored_to_a_stage_not_in_the_ladder_raises() -> None:
    with pytest.raises(_errors.ParameterError):
        ladder(events=(_params.IntoStage("e", stage="pupa", degree_days=10.0),))


def test_duplicate_event_names_raise() -> None:
    events = (
        _params.IntoStage("hatch", stage="first", degree_days=10.0),
        _params.IntoStage("hatch", stage="second", degree_days=10.0),
    )
    with pytest.raises(_errors.ParameterError):
        ladder(events=events)


def test_an_event_may_share_a_name_with_a_stage() -> None:
    """Harmless, because stage boundaries and events never share an axis -- they
    come back as two outputs, so a name cannot collide across them."""
    events = (_params.IntoStage("second", stage="first", degree_days=10.0),)
    assert ladder(events=events).events[0].name == "second"


def test_a_ladder_with_no_events_is_valid() -> None:
    assert ladder().events == ()

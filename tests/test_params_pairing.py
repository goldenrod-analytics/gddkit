"""Binding the two parameter objects to each other.

Event thresholds and stage requirements mean nothing apart from the base
temperature, method, cutoff and anchor that produced them. Left free, somebody
accumulates on one base and compares against a threshold derived on another, and
the result looks entirely plausible -- an error already circulating in the
secondary literature.

So the accumulation parameters hash their own values, the stage parameters record
which hash they were derived against, and construction refuses a mismatch.
"""

from __future__ import annotations

import pytest

from gddkit import _biofix, _errors, _params

REQUIREMENTS = (100.0, 50.0, 75.0, 120.0)
NAMES = ("first", "second", "third", "fourth", "fifth")


def acc(**overrides) -> _params.AccumulationParams:
    kwargs = {
        "base": 10.0,
        "upper": 30.0,
        "cutoff": "horizontal",
        "method": "single_sine",
        "biofix": _biofix.FixedDate(month=1, day=1),
    }
    kwargs.update(overrides)
    return _params.AccumulationParams(**kwargs)


def ladder(accumulation, derived_against=None, **overrides) -> _params.StageParams:
    kwargs = {
        "requirements": REQUIREMENTS,
        "stage_names": NAMES,
        "accumulation": accumulation,
        "derived_against": accumulation.version if derived_against is None else derived_against,
    }
    kwargs.update(overrides)
    return _params.StageParams(**kwargs)


def test_a_matching_pair_constructs_and_records_the_version() -> None:
    accumulation = acc()
    stages = ladder(accumulation)
    assert stages.derived_against == accumulation.version


def test_a_mismatched_pair_raises_when_the_stage_parameters_are_constructed() -> None:
    """At construction, not at first use. A mismatch found mid-season is found
    too late, and the stage object is the one making the claim."""
    derived_under = acc(base=10.0)
    running_under = acc(base=12.0)
    with pytest.raises(_errors.ParameterMismatch):
        ladder(running_under, derived_against=derived_under.version)


def test_editing_any_accumulation_value_invalidates_a_stage_set_derived_earlier() -> None:
    """The error the hash exists to catch: somebody corrects a base temperature
    and every requirement in the file silently starts meaning something else."""
    original = acc()
    stages_version = original.version
    for change in ({"base": 11.0}, {"method": "single_triangle"}, {"cutoff": "vertical"}):
        with pytest.raises(_errors.ParameterMismatch):
            ladder(acc(**change), derived_against=stages_version)


def test_changing_the_anchor_invalidates_the_pair() -> None:
    """Counting from first catch and counting from 1 January produce different
    numbers for the same insect, so the anchor is part of what a requirement was
    derived against."""
    original = acc(biofix=_biofix.FixedDate(month=1, day=1))
    with pytest.raises(_errors.ParameterMismatch):
        ladder(acc(biofix=_biofix.ObservedEvent("first catch")), derived_against=original.version)


def test_a_pairing_failure_is_not_a_units_failure() -> None:
    """Two failures, two exception types. Both objects can be right about units
    and still be the wrong pair, so a caller meaning to catch one must not catch
    the other by accident."""
    assert not issubclass(_errors.ParameterMismatch, _errors.UnitsError)
    assert not issubclass(_errors.UnitsError, _errors.ParameterMismatch)


def test_the_refusal_names_both_versions() -> None:
    """So a caller can tell which of the two they need to go and look at."""
    derived_under = acc(base=10.0)
    running_under = acc(base=12.0)
    with pytest.raises(_errors.ParameterMismatch) as caught:
        ladder(running_under, derived_against=derived_under.version)
    message = str(caught.value)
    assert derived_under.version[:8] in message
    assert running_under.version[:8] in message


# ------------------------------------- the preceding-stage rule, checked here


def test_a_preceding_stage_rule_naming_a_stage_in_this_ladder_raises() -> None:
    """That case is a boundary the ladder already contains, not an anchor.

    Under one base temperature and one ladder laid end to end, the heat before
    that stage completes is exactly what carried the cohort there. Anchoring
    there as well would start accumulation *after* heat the requirements assume
    is present, pulling every later date earlier by the whole of that stage --
    in one direction, with nothing downstream to question it.
    """
    accumulation = acc(biofix=_biofix.PrecedingStage("second"))
    with pytest.raises(_errors.ParameterError) as caught:
        ladder(accumulation)
    assert "second" in str(caught.value)


def test_a_preceding_stage_rule_naming_a_stage_outside_this_ladder_constructs() -> None:
    """The two-base composition: the named stage belongs to a different parameter
    set under a different base temperature, so it is deliberately absent here.
    The caller runs that ladder first and hands its crossing date in as this
    run's biofix."""
    accumulation = acc(biofix=_biofix.PrecedingStage("overwintering"))
    stages = ladder(accumulation)
    assert stages.accumulation.biofix == _biofix.PrecedingStage("overwintering")


def test_the_check_happens_where_the_two_objects_meet() -> None:
    """The accumulation parameters alone cannot make it -- they carry the rule
    but have never seen a ladder. So building them is fine and pairing is what
    refuses."""
    accumulation = acc(biofix=_biofix.PrecedingStage("second"))
    assert accumulation.biofix.stage == "second"

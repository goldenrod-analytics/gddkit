"""The biofix rule kinds, and the value meaning "the whole season".

A biofix is a rule rather than a date, because a bare date cannot express "first
observed occurrence". The rule says which convention a parameter set's numbers
were derived under; the date it resolves to arrives per run, because it differs
every season and every place.

Nothing here resolves anything. Turning a rule into a position needs the time
axis, which the labelled layer owns, so `resolve_biofix` lands with that layer.
"""

from __future__ import annotations

import copy
import pickle

import pytest

from gddkit import _biofix, _errors

# --------------------------------------------------------------- the rule kinds


@pytest.mark.parametrize(
    ("rule", "field"),
    [
        (_biofix.FixedDate(month=1, day=1), "month"),
        (_biofix.ObservedEvent("first adult catch"), "label"),
        (_biofix.PrecedingStage("overwintering"), "stage"),
    ],
)
def test_the_three_rule_kinds_are_frozen_and_compare_by_value(rule, field: str) -> None:
    assert rule == copy.deepcopy(rule)
    with pytest.raises(AttributeError):
        setattr(rule, field, "changed")


def test_two_rules_of_different_kinds_are_never_equal() -> None:
    """A fixed date and an observed event describe different models even when
    they would resolve to the same day this year."""
    assert _biofix.FixedDate(month=3, day=14) != _biofix.ObservedEvent("first catch")


@pytest.mark.parametrize(("month", "day"), [(1, 1), (2, 29), (6, 30), (12, 31)])
def test_a_fixed_date_accepts_any_day_that_some_year_has(month: int, day: int) -> None:
    """29 February is accepted deliberately.

    The rule carries a month and a day rather than a full date, because it is
    reused every season. Whether 29 February exists is a property of the year the
    time axis covers, not of the rule, so refusing it here would refuse a
    convention that is correct in three years out of four.
    """
    assert _biofix.FixedDate(month=month, day=day).month == month


@pytest.mark.parametrize(("month", "day"), [(2, 30), (4, 31), (0, 1), (13, 1), (1, 0), (1, 32)])
def test_a_fixed_date_refuses_a_day_no_year_has(month: int, day: int) -> None:
    with pytest.raises(_errors.ParameterError):
        _biofix.FixedDate(month=month, day=day)


def test_an_observed_event_carries_a_label_for_what_is_observed() -> None:
    """So a later refusal can name the missing observation rather than saying
    "an observation". The caller knows what a sticky trap is; we do not."""
    rule = _biofix.ObservedEvent("first adult catch")
    assert rule.label == "first adult catch"


def test_an_observed_event_refuses_an_empty_label() -> None:
    for label in ("", "   "):
        with pytest.raises(_errors.ParameterError):
            _biofix.ObservedEvent(label)


def test_a_preceding_stage_rule_carries_the_stage_that_anchors_the_season() -> None:
    """That stage belongs to a different parameter set under a different base
    temperature -- see the two-base composition in the requirements. Naming it is
    what lets construction check it is absent from the ladder it is paired with.
    """
    assert _biofix.PrecedingStage("overwintering").stage == "overwintering"


def test_a_preceding_stage_rule_refuses_an_empty_stage_name() -> None:
    with pytest.raises(_errors.ParameterError):
        _biofix.PrecedingStage("")


def test_the_biofix_module_cannot_reach_the_arithmetic() -> None:
    """ "The resolver is not a computation path" is a promise about shape, so it
    is checked on the module rather than on a number."""
    import ast
    import pathlib

    source = pathlib.Path(_biofix.__file__).read_text(encoding="utf-8")
    imported: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
        elif isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)

    forbidden = {"gddkit._kernels", "gddkit._cutoffs", "gddkit._engine", "._kernels", "._engine"}
    assert not (imported & forbidden), f"_biofix imports {imported & forbidden}"


# ------------------------------------------------------------------- FIRST_DAY


def test_first_day_is_not_none_and_not_a_position() -> None:
    """The whole point of it is being unmistakable for a day number.

    Integer 0 was the tempting alternative and is wrong: on the unlabelled path a
    position *is* an integer, so 0 is a value the data legitimately produces, and
    a sentinel that reuses one is the shape pitfalls.md records going wrong.
    """
    assert _biofix.FIRST_DAY is not None
    assert _biofix.FIRST_DAY != 0
    assert _biofix.FIRST_DAY != -1
    assert not isinstance(_biofix.FIRST_DAY, int)


def test_first_day_reprs_as_its_own_name() -> None:
    """So an error message quoting it reads as something a caller can type."""
    assert repr(_biofix.FIRST_DAY) == "FIRST_DAY"


def test_first_day_survives_a_round_trip_as_the_same_object() -> None:
    """Callers compare it with `is`, and a parameter set crosses a process
    boundary the moment anyone uses a distributed scheduler. A sentinel that
    comes back as a different instance fails there and nowhere else.
    """
    assert pickle.loads(pickle.dumps(_biofix.FIRST_DAY)) is _biofix.FIRST_DAY
    assert copy.deepcopy(_biofix.FIRST_DAY) is _biofix.FIRST_DAY


def test_first_day_is_reachable_from_the_public_namespace() -> None:
    import gddkit

    assert gddkit.FIRST_DAY is _biofix.FIRST_DAY

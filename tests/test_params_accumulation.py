"""The accumulation parameters: what turns weather into development.

Base temperature, upper threshold, method, cutoff, and the biofix rule. Frozen,
validated on construction, and carrying a content hash of its own values so that
a stage set derived against it can refuse a mismatched pair.
"""

from __future__ import annotations

import copy
import subprocess
import sys
import textwrap

import pytest

from gddkit import _biofix, _errors, _params


def acc(**overrides) -> _params.AccumulationParams:
    """A valid set, with deliberately generic numbers."""
    kwargs = {
        "base_temp": 10.0,
        "upper_temp": 30.0,
        "cutoff": "horizontal",
        "method": "single_sine",
        "biofix": _biofix.FixedDate(month=1, day=1),
    }
    kwargs.update(overrides)
    return _params.AccumulationParams(**kwargs)


# ----------------------------------------------------------------- the object


def test_it_is_frozen() -> None:
    params = acc()
    with pytest.raises(AttributeError):
        params.base = 12.0


def test_it_compares_by_value() -> None:
    assert acc() == acc()
    assert acc() == copy.deepcopy(acc())
    assert acc() != acc(base_temp=11.0)


def test_a_biofix_rule_is_optional() -> None:
    """A model accumulating from the first day of whatever it is given carries no
    rule. That is different from carrying a rule and forgetting to resolve it,
    which is what the accumulation guard exists to catch."""
    assert acc(biofix=None).biofix is None


# ------------------------------------------------------------ method and cutoff


def test_an_unknown_method_raises_and_lists_the_valid_ones() -> None:
    with pytest.raises(_errors.UnknownMethod) as caught:
        acc(method="quadratic")
    message = str(caught.value)
    assert "quadratic" in message
    for name in ("average", "single_sine", "double_sine", "baskerville_emin"):
        assert name in message


def test_an_upper_threshold_with_no_cutoff_raises_at_construction() -> None:
    """The same refusal the kernels make, moved to the moment the parameter set
    is written down. A mismatch found mid-season is found too late, and this is
    the object a caller keeps in a file and reuses."""
    with pytest.raises(_errors.GddkitError) as caught:
        acc(cutoff=None)
    message = str(caught.value)
    assert "horizontal" in message and "vertical" in message


def test_a_cutoff_with_no_upper_threshold_raises() -> None:
    with pytest.raises(_errors.GddkitError):
        acc(upper_temp=None, cutoff="horizontal")


def test_the_averaging_method_refuses_the_vertical_cutoff() -> None:
    with pytest.raises(_errors.UnknownMethod) as caught:
        acc(method="average", cutoff="vertical")
    assert "average" in str(caught.value)


def test_no_upper_threshold_and_no_cutoff_is_a_complete_parameter_set() -> None:
    assert acc(upper_temp=None, cutoff=None).upper_temp is None


def test_an_upper_threshold_below_the_base_raises() -> None:
    """A thermal window that runs backwards is a mistake in a parameter file."""
    with pytest.raises(_errors.ParameterError):
        acc(base_temp=30.0, upper_temp=10.0)


def test_an_upper_threshold_equal_to_the_base_raises() -> None:
    """A window of zero width. Every day would be worth exactly nothing, which is
    a transcription error rather than a claim about an insect."""
    with pytest.raises(_errors.ParameterError):
        acc(base_temp=10.0, upper_temp=10.0)


# --------------------------------------------------------------- the version


def test_identical_values_give_an_identical_version() -> None:
    assert acc().version == acc().version


@pytest.mark.parametrize(
    "change",
    [
        {"base_temp": 11.0},
        {"upper_temp": 31.0},
        {"method": "single_triangle"},
        {"cutoff": "vertical"},
    ],
)
def test_changing_any_fitted_value_changes_the_version(change: dict) -> None:
    assert acc(**change).version != acc().version


def test_changing_the_biofix_rule_changes_the_version() -> None:
    """Settled 2026-09-06. A requirement of 300 degree days counted from first
    catch is a different number from 300 counted from 1 January, so the anchor is
    one of the things a stage set is derived against and has to be in the hash.
    """
    assert acc(biofix=_biofix.ObservedEvent("first catch")).version != acc().version
    assert acc(biofix=_biofix.FixedDate(month=3, day=1)).version != acc().version
    assert acc(biofix=None).version != acc().version


def test_the_version_cannot_be_supplied_by_the_caller() -> None:
    """A hand-written identifier drifts the first time somebody edits a threshold
    without bumping it, which is the failure the hash exists to remove."""
    with pytest.raises(TypeError):
        _params.AccumulationParams(
            base_temp=10.0,
            upper_temp=30.0,
            cutoff="horizontal",
            method="single_sine",
            biofix=None,
            version="whatever",
        )


def test_the_version_is_stable_across_processes() -> None:
    """The trap this exists for: Python's built-in hash() is salted per process
    for strings, so a version built from it would match within one run and differ
    between runs. A parameter set written to a file on Monday and paired on
    Tuesday would be refused, intermittently, and only in production.
    """
    program = textwrap.dedent(
        """
        from gddkit import _biofix, _params
        print(_params.AccumulationParams(
            base_temp=10.0, upper_temp=30.0, cutoff="horizontal", method="single_sine",
            biofix=_biofix.FixedDate(month=1, day=1),
        ).version)
        """
    )
    finished = subprocess.run(
        [sys.executable, "-c", program], capture_output=True, text=True, check=True
    )
    assert finished.stdout.strip() == acc().version


def test_the_version_does_not_depend_on_how_the_numbers_were_spelled() -> None:
    """10 and 10.0 are the same base temperature. A version that disagreed would
    refuse a pair over a caller writing an integer in a parameter file."""
    assert acc(base_temp=10).version == acc(base_temp=10.0).version

"""Dispatch, and the refusals.

Every refusal here exists because the alternative is a plausible wrong number
rather than a wrong shape. Each asserts the message as well as the type, since
the design makes the message content a promise: it names what it was given and
what would have been valid, so it can be acted on without reading our source.
"""

from __future__ import annotations

import numpy as np
import pytest

from gddkit import _errors, _kernels

TMIN, TMAX = np.array([10.0, 15.0]), np.array([25.0, 30.0])

VALID_METHODS = [
    "average",
    "single_triangle",
    "single_sine",
    "double_triangle",
    "double_sine",
    "baskerville_emin",
]


def test_an_unknown_method_raises_and_lists_the_valid_ones() -> None:
    with pytest.raises(_errors.UnknownMethod) as caught:
        _kernels.daily(TMIN, TMAX, method="quadratic", base=10.0, upper=None, cutoff=None)
    message = str(caught.value)
    assert "quadratic" in message, "the message must name what it was given"
    for name in VALID_METHODS:
        assert name in message, f"the message must list {name}"


def test_a_near_miss_on_a_method_name_still_raises() -> None:
    """No silent normalisation of a name a caller nearly got right."""
    for near_miss in ["Single_Sine", "singlesine", "sine", "single sine"]:
        with pytest.raises(_errors.UnknownMethod):
            _kernels.daily(TMIN, TMAX, method=near_miss, base=10.0, upper=None, cutoff=None)


def test_an_unknown_cutoff_raises_and_lists_the_supported_ones() -> None:
    with pytest.raises(_errors.UnknownMethod) as caught:
        _kernels.daily(TMIN, TMAX, method="single_sine", base=10.0, upper=30.0, cutoff="diagonal")
    message = str(caught.value)
    assert "diagonal" in message
    assert "horizontal" in message and "vertical" in message


def test_the_intermediate_cutoff_is_refused_rather_than_quietly_approximated() -> None:
    """It is deferred because it drives daily values negative, and flooring it
    would report a different number from the published method under the same
    name -- the failure the whole citation discipline exists to prevent. So a
    caller who names it gets a refusal listing the two that are supported.
    """
    with pytest.raises(_errors.UnknownMethod) as caught:
        _kernels.daily(
            TMIN, TMAX, method="single_sine", base=10.0, upper=30.0, cutoff="intermediate"
        )
    message = str(caught.value)
    assert "intermediate" in message
    assert "horizontal" in message and "vertical" in message


def test_an_upper_threshold_with_no_cutoff_raises() -> None:
    """The cutoff is a parameter of its own and is never inferred from the
    presence of an upper threshold. Defaulting it would make a claim about an
    organism for every caller who did not look."""
    with pytest.raises(_errors.GddkitError) as caught:
        _kernels.daily(TMIN, TMAX, method="single_sine", base=10.0, upper=30.0, cutoff=None)
    message = str(caught.value)
    assert "horizontal" in message and "vertical" in message


def test_a_cutoff_with_no_upper_threshold_raises() -> None:
    """There is nothing to cut off, so naming a cutoff is a caller error rather
    than a harmless extra."""
    with pytest.raises(_errors.GddkitError):
        _kernels.daily(TMIN, TMAX, method="single_sine", base=10.0, upper=None, cutoff="horizontal")


def test_the_averaging_method_refuses_the_vertical_cutoff_and_says_why() -> None:
    with pytest.raises(_errors.UnknownMethod) as caught:
        _kernels.daily(TMIN, TMAX, method="average", base=10.0, upper=30.0, cutoff="vertical")
    message = str(caught.value)
    assert "average" in message and "vertical" in message


@pytest.mark.parametrize("method", ["double_sine", "double_triangle"])
def test_a_double_method_without_the_following_minimum_raises(method: str) -> None:
    """It must never fall back to the single-curve variant. Another package
    substitutes the day's own minimum here, which produces a plausible number
    from a different method under this method's name."""
    with pytest.raises(_errors.GddkitError) as caught:
        _kernels.daily(
            TMIN, TMAX, method=method, base=10.0, upper=30.0, cutoff="horizontal", tmin_next=None
        )
    assert "tmin_next" in str(caught.value)


@pytest.mark.parametrize("method", ["double_sine", "double_triangle"])
def test_a_missing_following_minimum_gives_a_missing_value_not_a_fallback(method: str) -> None:
    """The last day of a series has no successor.

    Constructed so it fails if the fallback is ever added: the day is chosen so
    that the single-curve answer differs from a missing value, which it would
    not if the two happened to coincide.
    """
    tmin = np.array([10.0, 15.0])
    tmax = np.array([25.0, 30.0])
    tmin_next = np.array([12.0, np.nan])

    got = np.asarray(
        _kernels.daily(
            tmin,
            tmax,
            method=method,
            base=10.0,
            upper=30.0,
            cutoff="horizontal",
            tmin_next=tmin_next,
        )
    )
    single = method.replace("double", "single")
    single_answer = np.asarray(
        _kernels.daily(tmin, tmax, method=single, base=10.0, upper=30.0, cutoff="horizontal")
    )

    assert not np.isnan(single_answer[1]), (
        "the fixture must be one where the single-curve answer exists, or this "
        "test would pass whether or not the fallback was there"
    )
    assert np.isnan(got[1]), "the last day must be unanswerable, not the single-curve value"
    assert np.isfinite(got[0]), "only the day without a successor is affected"


@pytest.mark.parametrize("method", VALID_METHODS)
def test_every_documented_method_name_is_accepted(method: str) -> None:
    """The other half of the unknown-name test: the list in the error message
    and the list the dispatcher accepts must not drift apart."""
    tmin_next = TMIN if method.startswith("double") else None
    got = _kernels.daily(
        TMIN,
        TMAX,
        method=method,
        base=10.0,
        upper=30.0,
        cutoff="horizontal" if method != "average" else "horizontal",
        tmin_next=tmin_next,
    )
    assert np.isfinite(np.asarray(got)).all()

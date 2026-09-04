"""The exception hierarchy is a public promise, so it is pinned by tests.

The split between DataError and CallError exists for callers that are programs
rather than people: a scheduled job repairs its input and retries on one, and
stops and tells somebody on the other. Reparenting a leaf would silently change
what such a job does, without changing any message a human would read.
"""

from __future__ import annotations

import pytest

from gddkit import _errors


@pytest.mark.parametrize(
    ("name", "branch", "builtin"),
    [
        ("UnitsError", "DataError", ValueError),
        ("ContractAttributeMissing", "DataError", ValueError),
        ("TimeAxisError", "DataError", ValueError),
        ("UnknownMethod", "CallError", ValueError),
        ("ParameterError", "CallError", ValueError),
        ("CohortStateError", "CallError", ValueError),
        ("ParameterMismatch", "CallError", ValueError),
        ("BiofixNotSupplied", "CallError", ValueError),
        ("MixedInputTypes", "CallError", TypeError),
        ("BiofixUnresolved", "Unanswerable", ValueError),
    ],
)
def test_leaf_sits_under_its_branch_and_the_builtin_a_caller_would_reach_for(
    name: str, branch: str, builtin: type[Exception]
) -> None:
    leaf = getattr(_errors, name)
    branch_class = getattr(_errors, branch)

    assert issubclass(leaf, branch_class), f"{name} must be a {branch}"
    assert issubclass(leaf, _errors.GddkitError), f"{name} must be a GddkitError"
    assert issubclass(leaf, builtin), (
        f"{name} must also be a {builtin.__name__}, so code that has never heard "
        "of this library still catches what it would expect to"
    )


@pytest.mark.parametrize("branch", ["DataError", "CallError", "Unanswerable"])
def test_the_three_branches_are_distinct_and_all_descend_from_the_root(branch: str) -> None:
    branch_class = getattr(_errors, branch)
    assert issubclass(branch_class, _errors.GddkitError)
    others = {"DataError", "CallError", "Unanswerable"} - {branch}
    for other in others:
        assert not issubclass(branch_class, getattr(_errors, other))


def test_a_data_error_is_not_a_call_error() -> None:
    """The distinction a scheduled job acts on, asserted directly."""
    assert not issubclass(_errors.UnitsError, _errors.CallError)
    assert not issubclass(_errors.UnknownMethod, _errors.DataError)


def test_unanswerable_is_its_own_branch() -> None:
    """Flattening it into one of the other two is the mistake pitfalls.md records:
    reporting "cannot answer" as though it were one of the definite answers."""
    assert not issubclass(_errors.BiofixUnresolved, _errors.DataError)
    assert not issubclass(_errors.BiofixUnresolved, _errors.CallError)


def test_the_root_inherits_exception_and_nothing_else() -> None:
    assert _errors.GddkitError.__bases__ == (Exception,)


@pytest.mark.parametrize("name", ["ProvenanceWarning", "StageAdvanceWarning"])
def test_warnings_are_warnings_and_not_errors(name: str) -> None:
    warning = getattr(_errors, name)
    assert issubclass(warning, Warning)
    assert not issubclass(warning, _errors.GddkitError)

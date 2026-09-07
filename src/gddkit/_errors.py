"""The exception hierarchy and the warnings. Imports nothing of ours.

**The split is for callers that are programs rather than people.** A scheduled
job that hits a failure has two sensible responses -- repair the input and run
again, or stop and tell somebody -- and which is right depends on whether the
data was wrong or the call was. A job that cannot tell them apart either retries
a bug forever or abandons a season over a typo. So the difference is carried in
the type rather than in the message text, where nothing can act on it.

Each leaf also inherits the built-in a caller would reach for, so that
``except GddkitError`` is precise while code that has never heard of this
library still catches what it would expect to.

This module raises nothing itself and holds no logic deciding which error
applies. That belongs where the failure is detected, next to what it saw.
"""

from __future__ import annotations

__all__ = [
    "BiofixNotSupplied",
    "BiofixUnresolved",
    "CallError",
    "CohortCountWarning",
    "CohortStateError",
    "ContractAttributeMissing",
    "DataError",
    "GddkitError",
    "MixedInputTypes",
    "ParameterError",
    "ParameterMismatch",
    "ProvenanceWarning",
    "StageAdvanceWarning",
    "TimeAxisError",
    "UncheckedTimeAxisWarning",
    "Unanswerable",
    "UnitsError",
    "UnknownMethod",
]


class GddkitError(Exception):
    """Root of every error this library raises."""


# --------------------------------------------------------------------------
# The input is wrong: repair it and run again.


class DataError(GddkitError):
    """The input is wrong. A job should repair it and retry."""


class UnitsError(DataError, ValueError):
    """Units absent on an input, or the two inputs disagree."""


class ContractAttributeMissing(DataError, ValueError):
    """A required contract attribute is absent."""


class TimeAxisError(DataError, ValueError):
    """Not consecutive daily dates: skipped, duplicated, out of order, or not daily."""


# --------------------------------------------------------------------------
# The call is wrong: fix the code.


class CallError(GddkitError):
    """The call is wrong. A job should stop and tell somebody."""


class UnknownMethod(CallError, ValueError):
    """An unrecognised method or cutoff name. The message lists the valid ones."""


class ParameterError(CallError, ValueError):
    """One parameter object is invalid on its own."""


class CohortStateError(CallError, ValueError):
    """Invalid cohort state."""


class ParameterMismatch(CallError, ValueError):
    """The two parameter objects were not derived against each other."""


class BiofixNotSupplied(CallError, ValueError):
    """The parameters carry a biofix rule and no start was given."""


class MixedInputTypes(CallError, TypeError):
    """One plain array and one labelled array."""


# --------------------------------------------------------------------------
# The call is well formed, the data is sound, and the question cannot be
# answered as posed. A branch rather than a member of one of the other two,
# because flattening it would report "cannot answer" as though it were one of
# the definite answers.


class Unanswerable(GddkitError):
    """Neither the data nor the call is wrong, and there is still no answer."""


class BiofixUnresolved(Unanswerable, ValueError):
    """The biofix rule needs an observation and none was supplied."""


# --------------------------------------------------------------------------
# Warnings, which are not failures.


class ProvenanceWarning(UserWarning):
    """Attributes on the input were not carried onto the result.

    Shares the sibling package's name deliberately, so the pair reads the same
    way to a consumer of both.
    """


class CohortCountWarning(UserWarning):
    """More cohorts were supplied than this library expects.

    Not an error: the one good reason to ask for fifty is checking that eight was
    enough. But the work is boundaries x cohorts x days, and the ladder is a step
    function, so a finer discretisation converges rather than improving.
    """


class UncheckedTimeAxisWarning(UserWarning):
    """The input carries no dates, so its time axis could not be checked.

    A labelled input is refused when its dates are not consecutive daily ones. A
    plain array has no dates at all, so the same input cannot be distinguished
    from a correct one -- a skipped week simply accumulates as though the days
    were consecutive. Not a fault in the call: passing plain arrays is
    legitimate, and this marks where the guarantee moves to the caller.
    """


class InvertedDayWarning(UserWarning):
    """A day whose maximum temperature is below its minimum.

    Swapped or quality-flagged station values, almost always. It is a warning
    rather than a refusal because detecting it means reading the values, which
    on a chunked array would evaluate the graph -- so it is raised where the
    data is already in memory and skipped where it is not, exactly as
    StageAdvanceWarning is.

    Worth saying out loud because the methods disagree about such a day rather
    than all failing: the averaging and sine methods give one answer and the
    triangle methods another, so what comes back is a plausible number and not
    a meaningful one.
    """


class StageAdvanceWarning(UserWarning):
    """A cohort cleared more than one stage in a day.

    This can happen honestly on a ladder finer than the daily resolution of the
    weather, so it is the caller's business rather than an error.
    """

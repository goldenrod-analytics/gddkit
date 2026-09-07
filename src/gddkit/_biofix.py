"""The biofix rule kinds, and the value meaning "the whole season".

A biofix is a rule rather than a date. A bare date cannot express "first
observed occurrence", which is a fact about the representation rather than about
any species. So the rule says which convention a parameter set's numbers were
derived under, and the date it resolves to arrives per run because it differs
every season and every place.

**Nothing here resolves anything.** Turning a rule into a position needs the time
axis, which the labelled layer owns, so `resolve_biofix` lands there. This module
touches no values and cannot reach the arithmetic.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Final

from ._errors import ParameterError

__all__ = ["FIRST_DAY", "BiofixRule", "FixedDate", "ObservedEvent", "PrecedingStage"]

#: The most days each month has in any year. February allows 29 because whether
#: that day exists is a property of the year the time axis covers, not of a rule
#: that is reused every season.
_LONGEST_MONTH: Final = (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)


@dataclass(frozen=True)
class FixedDate:
    """A calendar convention: count from this day, every year, everywhere.

    Carries a month and a day rather than a full date, since the year is
    whichever one the temperatures cover.
    """

    month: int
    day: int

    def __post_init__(self) -> None:
        if not 1 <= self.month <= 12:
            raise ParameterError(f"month must be 1 to 12, got {self.month!r}")
        longest = _LONGEST_MONTH[self.month - 1]
        if not 1 <= self.day <= longest:
            raise ParameterError(
                f"month {self.month} has at most {longest} days, got day {self.day!r}"
            )


@dataclass(frozen=True)
class ObservedEvent:
    """An anchor only an observation can supply -- a first trap catch, say.

    The label says what is watched for, so a refusal can name the missing
    observation rather than saying "an observation". The caller knows what their
    field programme records; this library does not.
    """

    label: str

    def __post_init__(self) -> None:
        if not self.label.strip():
            raise ParameterError(
                "an observed-event rule needs a label saying what is observed, so "
                "that a refusal can name it"
            )


@dataclass(frozen=True)
class PrecedingStage:
    """An anchor at the completion of a stage this ladder does not contain.

    That stage belongs to a different parameter set under a different base
    temperature: a species whose early stage develops on a different threshold
    from its later ones cannot be one parameter set, so a caller runs that ladder
    first and hands its crossing date in here. Requirements has the full argument
    and, importantly, its limit -- the composition works at a single point and
    not across a grid.

    Naming the stage is what lets construction check it is absent from the ladder
    this rule is paired with. If it were present, the heat before it is already
    inside the ladder and anchoring here as well would strip degree days the
    requirements assume are there.
    """

    stage: str

    def __post_init__(self) -> None:
        if not self.stage.strip():
            raise ParameterError("a preceding-stage rule needs the name of the stage")


BiofixRule = FixedDate | ObservedEvent | PrecedingStage


class _FirstDay:
    """The type of :data:`FIRST_DAY`. Not instantiated anywhere else."""

    __slots__ = ()

    def __repr__(self) -> str:
        return "FIRST_DAY"

    def __reduce__(self) -> tuple[Any, ...]:
        # Callers compare with `is`, and a parameter set crosses a process
        # boundary the moment anyone uses a distributed scheduler.
        return (_first_day, ())

    def __copy__(self) -> _FirstDay:
        return self

    def __deepcopy__(self, memo: dict[int, Any]) -> _FirstDay:
        return self


#: Passed as ``start`` to mean the first day of the input.
#:
#: Needed because ``start=None`` is the default, so omitting the argument and
#: passing ``None`` are the same call and cannot mean different things. Omission
#: has to be an error when the parameters carry a biofix rule -- otherwise a
#: caller who forgot to resolve it accumulates from whatever day their array
#: happens to begin, which is a wrong answer with nothing about it to notice.
#:
#: So a caller who genuinely means the whole season says so with this value.
#: Integer ``0`` was the alternative and is wrong: on the unlabelled path a
#: position is an integer, so ``0`` is a value the data legitimately produces.
FIRST_DAY: Final[_FirstDay] = _FirstDay()


def _first_day() -> _FirstDay:
    """Rebuild the singleton after pickling. Module level so it is importable."""
    return FIRST_DAY

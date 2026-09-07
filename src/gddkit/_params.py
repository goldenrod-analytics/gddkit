"""The two parameter objects, and the check that binds them.

One holds what turns weather into development -- base temperature, upper
threshold, method, cutoff, biofix rule. The other holds what turns development
into life stages -- the per-stage requirements, the stage names and the events.

**Two rather than one, because they change for different reasons.** The first
consumer fits its trend model against temperature rather than degree days
precisely so that re-tuning phenology cannot silently invalidate it, and merging
these would ask it to undo that.

**Bound, because the numbers are not independent.** A requirement of 300 degree
days means nothing apart from the base, method, cutoff and anchor that produced
it. Left free, somebody accumulates on one base and compares against a threshold
derived on another, and the answer looks entirely plausible.

**This module defines both types and ships no instances**, and its documentation
uses deliberately generic numbers, because a copy-pasteable parameter set is a
recommendation about an insect in a stranger's field.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

from . import _biofix, _cutoffs
from ._errors import ParameterError, ParameterMismatch, UnknownMethod
from ._kernels import METHODS

__all__ = [
    "AccumulationParams",
    "CumulativeFromBiofix",
    "FractionOfStage",
    "IntoStage",
    "StageEvent",
    "StageParams",
]


def _canonical(value: Any) -> str:
    """A spelling-independent rendering, so 10 and 10.0 hash the same."""
    if value is None:
        return "none"
    if isinstance(value, bool):
        return repr(value)
    if isinstance(value, (int, float)):
        return format(float(value), ".17g")
    if isinstance(value, str):
        return value
    if isinstance(value, _biofix.FixedDate):
        return f"FixedDate({value.month},{value.day})"
    if isinstance(value, _biofix.ObservedEvent):
        return f"ObservedEvent({value.label})"
    if isinstance(value, _biofix.PrecedingStage):
        return f"PrecedingStage({value.stage})"
    raise ParameterError(f"cannot take a version over {type(value).__name__}")


@dataclass(frozen=True)
class AccumulationParams:
    """What turns weather into development.

    The method and the cutoff are required and neither is defaulted. A default is
    the answer most callers accept without examining it, and both answers are
    claims about an organism -- so defaulting either would make that claim for
    almost everybody, silently.
    """

    base_temp: float
    method: str
    upper_temp: float | None = None
    cutoff: str | None = None
    biofix: _biofix.BiofixRule | None = None

    def __post_init__(self) -> None:
        if self.method not in METHODS:
            raise UnknownMethod(
                f"unknown method {self.method!r}. Valid methods are "
                + ", ".join(repr(name) for name in METHODS)
                + "."
            )
        if self.upper_temp is not None and self.upper_temp <= self.base_temp:
            raise ParameterError(
                f"the upper threshold ({self.upper_temp}) must be above the base "
                f"({self.base_temp}); a thermal window of zero or negative width would "
                f"make every day worth nothing"
            )
        _cutoffs.validate(method=self.method, upper=self.upper_temp, cutoff=self.cutoff)

    @property
    def version(self) -> str:
        """A content hash over the fitted values, including the biofix rule.

        Not a hand-written string, which drifts the first time somebody edits a
        threshold without bumping it. Deliberately a cryptographic digest rather
        than :func:`hash`, whose result for a string is salted per process -- a
        version built from that would match within one run and differ between
        runs, so a parameter set written on Monday would be refused on Tuesday,
        intermittently, and only in production.

        The anchor is included because a requirement counted from first catch is
        a different number from one counted from 1 January.
        """
        parts = [
            _canonical(self.base_temp),
            _canonical(self.upper_temp),
            _canonical(self.method),
            _canonical(self.cutoff),
            _canonical(self.biofix),
        ]
        return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()


# --------------------------------------------------------------------- events
#
# An event is a name, the stage it falls in, and the degree days into that stage.
# Published models express the position three ways and one DDRP parameter file
# uses two of them at once, so all three are accepted and converted immediately.
# Anchored rather than absolute because an absolute total drifts when the ladder
# is edited: correct an earlier requirement and "egg hatch" leaves the egg stage
# with nobody touching it.


@dataclass(frozen=True)
class IntoStage:
    """ "hatch, 220 degree days into egg"."""

    name: str
    stage: str
    degree_days: float


@dataclass(frozen=True)
class FractionOfStage:
    """ "hatch, 90% of the way through egg"."""

    name: str
    stage: str
    fraction: float


@dataclass(frozen=True)
class CumulativeFromBiofix:
    """ "hatch, at 520 degree days from the biofix"."""

    name: str
    total: float


@dataclass(frozen=True)
class StageEvent:
    """The stored form every input converts to."""

    name: str
    stage: str
    offset: float


EventSpec = IntoStage | FractionOfStage | CumulativeFromBiofix


@dataclass(frozen=True)
class StageParams:
    """What turns development into life stages.

    Requirements are stored per stage rather than as cumulative totals from the
    biofix. The conversion is lossy in one direction only, and per-stage is the
    direction that survives -- if stages ever get their own base temperatures a
    single accumulator stops being meaningful and the boundaries can no longer be
    differenced back apart.
    """

    stage_requirements: tuple[float, ...]
    stage_names: tuple[str, ...]
    accumulation: AccumulationParams
    derived_against: str
    events: tuple[Any, ...] = field(default=())

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "stage_requirements", tuple(float(r) for r in self.stage_requirements)
        )
        object.__setattr__(self, "stage_names", tuple(self.stage_names))

        self._check_ladder()
        self._check_pairing()
        self._check_anchor()
        object.__setattr__(self, "events", self._converted_events())

    @classmethod
    def derived_from(
        cls,
        accumulation: AccumulationParams,
        *,
        stage_requirements: tuple[float, ...],
        stage_names: tuple[str, ...],
        events: tuple[Any, ...] = (),
        recorded_version: str | None = None,
    ) -> StageParams:
        """Build a ladder against the accumulation parameters it was measured under.

        The ordinary way to make one. The explicit constructor asks for the
        accumulation object *and* its version, which reads as ceremony when both
        come from the same place; this says the sentence that is actually true.

        ``recorded_version`` is for the case the explicit form exists to serve: a
        parameter file records which accumulation parameters its numbers were
        derived under, and the live object is built from today's configuration.
        Then the two can genuinely disagree, and this refuses. Left out, the
        version is taken from the object being paired and cannot disagree -- so
        omitting it is not a weaker check, it is no check, and a caller loading
        numbers from a file should always pass it.
        """
        return cls(
            stage_requirements=stage_requirements,
            stage_names=stage_names,
            accumulation=accumulation,
            derived_against=(
                accumulation.version if recorded_version is None else recorded_version
            ),
            events=events,
        )

    # ------------------------------------------------------------ the ladder

    def _check_ladder(self) -> None:
        if not self.stage_requirements:
            raise ParameterError("a ladder needs at least one stage requirement")

        for index, requirement in enumerate(self.stage_requirements):
            if requirement <= 0:
                raise ParameterError(
                    f"every stage requirement must be greater than zero; "
                    f"requirement {index} is {requirement}. A stage every cohort "
                    f"passes through instantly is not biologically possible, so "
                    f"this is a mistake in a parameter file."
                )

        wanted = len(self.stage_requirements) + 1
        if len(self.stage_names) != wanted:
            raise ParameterError(
                f"got {len(self.stage_names)} stage names for "
                f"{len(self.stage_requirements)} requirements; {wanted} are needed. "
                f"N requirements cut the axis into N+1 intervals, and the FIRST "
                f"name covers from the accumulation origin to the first boundary "
                f"-- it is not the stage the first requirement describes. A table "
                f"transcribed from a published model usually leaves that leading "
                f"interval unnamed, so the missing name is most often at the "
                f"front rather than the end."
            )

        if len(set(self.stage_names)) != len(self.stage_names):
            raise ParameterError(
                "stage names must be unique; cohorts name the stage they are in, "
                "so a duplicate makes a cohort ambiguous"
            )

    def _check_pairing(self) -> None:
        actual = self.accumulation.version
        if self.derived_against != actual:
            raise ParameterMismatch(
                f"these stage parameters were derived against accumulation "
                f"parameters with version {self.derived_against[:8]}..., but the "
                f"ones supplied have version {actual[:8]}.... Degree-day totals on "
                f"different bases, methods, cutoffs or anchors are not comparable, "
                f"and nothing about the wrong answer would look wrong."
            )

    def _check_anchor(self) -> None:
        rule = self.accumulation.biofix
        if isinstance(rule, _biofix.PrecedingStage) and rule.stage in self.stage_names:
            raise ParameterError(
                f"the biofix rule anchors at the completion of {rule.stage!r}, but "
                f"that stage is in this ladder. Then it is a boundary the ladder "
                f"already contains rather than an anchor: the heat before it is "
                f"exactly what carries a cohort there, so anchoring here as well "
                f"would start accumulation after heat the requirements assume is "
                f"present, pulling every later date earlier."
            )

    # -------------------------------------------------------------- geometry

    @property
    def boundaries(self) -> tuple[float, ...]:
        running = 0.0
        out = []
        for requirement in self.stage_requirements:
            running += requirement
            out.append(running)
        return tuple(out)

    def requirement_of(self, stage: str) -> float | None:
        """The stage's requirement, or ``None`` for the final stage.

        The final stage absorbs: no amount of heat takes a cohort out of it, so
        it has no requirement to state.
        """
        index = self._index_of(stage)
        if index == len(self.stage_requirements):
            return None
        return self.stage_requirements[index]

    def boundary_before(self, stage: str) -> float:
        index = self._index_of(stage)
        return 0.0 if index == 0 else self.boundaries[index - 1]

    def _index_of(self, stage: str) -> int:
        try:
            return self.stage_names.index(stage)
        except ValueError:
            raise ParameterError(
                f"{stage!r} is not a stage in this ladder. Its stages are "
                + ", ".join(repr(name) for name in self.stage_names)
                + "."
            ) from None

    # ---------------------------------------------------------------- events

    def _converted_events(self) -> tuple[StageEvent, ...]:
        converted = [self._convert(spec) for spec in self.events]
        names = [event.name for event in converted]
        if len(set(names)) != len(names):
            raise ParameterError("event names must be unique within the event list")
        return tuple(converted)

    def _convert(self, spec: Any) -> StageEvent:
        if isinstance(spec, StageEvent):
            stage, offset, name = spec.stage, spec.offset, spec.name
        elif isinstance(spec, IntoStage):
            stage, offset, name = spec.stage, float(spec.degree_days), spec.name
        elif isinstance(spec, FractionOfStage):
            requirement = self.requirement_of(spec.stage)
            if requirement is None:
                raise ParameterError(
                    f"event {spec.name!r} is a fraction of {spec.stage!r}, which is "
                    f"the final stage and has no requirement to take a fraction of"
                )
            if not 0.0 < spec.fraction < 1.0:
                raise ParameterError(
                    f"event {spec.name!r} has fraction {spec.fraction}; it must be "
                    f"strictly between 0 and 1. A fraction of 1.0 names the next "
                    f"stage's boundary, which is already reported."
                )
            stage, offset, name = spec.stage, spec.fraction * requirement, spec.name
        elif isinstance(spec, CumulativeFromBiofix):
            stage, offset = self._split_total(spec.name, float(spec.total))
            name = spec.name
        else:
            raise ParameterError(f"unknown event specification {type(spec).__name__}")

        self._check_offset(name, stage, offset)
        return StageEvent(name=name, stage=stage, offset=offset)

    def _split_total(self, name: str, total: float) -> tuple[str, float]:
        if total in self.boundaries:
            raise ParameterError(
                f"event {name!r} sits at {total}, exactly on a stage boundary. It "
                f"belongs to two stages at once -- the end of one and the start of "
                f"the next -- and choosing silently would move it into a stage "
                f"nobody wrote."
            )
        for index, boundary in enumerate(self.boundaries):
            if total < boundary:
                return self.stage_names[index], total - (
                    0.0 if index == 0 else self.boundaries[index - 1]
                )
        return self.stage_names[-1], total - self.boundaries[-1]

    def _check_offset(self, name: str, stage: str, offset: float) -> None:
        requirement = self.requirement_of(stage)
        if offset <= 0:
            raise ParameterError(
                f"event {name!r} is {offset} into {stage!r}; it must be greater "
                f"than zero. Zero is that stage's own boundary, which is already "
                f"reported."
            )
        if requirement is not None and offset >= requirement:
            raise ParameterError(
                f"event {name!r} is {offset} into {stage!r}, which requires "
                f"{requirement}. It must be strictly less: the requirement itself "
                f"is the next stage's boundary and equally already reported, and "
                f"beyond it the event is really in a later stage."
            )

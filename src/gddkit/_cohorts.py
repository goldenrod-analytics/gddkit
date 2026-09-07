"""Cohort state: supplied one by one, or generated from a described distribution.

**Species parameters are immutable and all variation lives in state.** A cohort
that overwintered partly developed is one with a non-zero banked age, never one
whose stage requirement was shortened. That is where this parts company with
DDRP, whose emergence distribution replaces a stage's requirement per cohort:
that mutates a parameter per cohort, so one insect's larval duration is 280 for
one cohort and 320 for another, and a parameter set stops being the thing a
citation attaches to.

**The user-facing specification is DDRP's**, because that is what practitioners
already write -- a shape, a mean, a variance, an evaluation range, a count and a
stage. What it produces here is banked ages.
"""

from __future__ import annotations

import math
import warnings
from dataclasses import dataclass
from typing import Final

from ._errors import CohortCountWarning, CohortStateError, ParameterError
from ._params import StageParams

__all__ = ["MAX_UNWARNED_COHORTS", "Cohort", "CohortSet"]

#: Above this many cohorts, building a set warns.
#:
#: The work is boundaries x cohorts x days, so it multiplies -- one review found
#: that fifty bins would stop a job finishing. And the stage_params is a step function,
#: so a finer discretisation converges: past a handful, more cohorts buy decimal
#: places on a distribution nobody can parameterise that precisely.
#:
#: A warning rather than a limit, because the one good reason to ask for fifty is
#: checking that eight was enough. DDRP's own default is seven.
MAX_UNWARNED_COHORTS: Final = 12

_SHAPES: Final = ("normal", "lognormal")
_QUANTITIES: Final = ("banked_age", "emergence_time")

#: Points at which the density is evaluated before it is turned into a cumulative
#: distribution. DDRP uses the same number and its own comment marks it as
#: something to revisit.
_GRID_POINTS: Final = 1000

_WEIGHT_TOLERANCE: Final = 1e-9


@dataclass(frozen=True)
class Cohort:
    """A share of the population, its stage, and how far into that stage it is."""

    stage: str
    banked_age: float
    weight: float


class CohortSet:
    """A validated population, and the offsets the engine actually uses.

    A stage and a banked age collapse to one offset on the axis the stage_params lays
    out, so every cohort advances by the same amount each day and nothing needs a
    per-cohort code path. The conversion loses nothing while a cohort is partway
    through its stage, which is why a banked age at or beyond its own stage's
    requirement is refused rather than renormalised: at the boundary it would be
    indistinguishable from a fresh arrival in the next stage.
    """

    def __init__(
        self,
        cohorts: tuple[Cohort, ...] | list[Cohort],
        *,
        stage_params: StageParams,
        keep: float | None = None,
    ) -> None:
        cohorts = tuple(cohorts)
        if not cohorts:
            raise CohortStateError("a cohort set needs at least one cohort")

        for cohort in cohorts:
            self._check(cohort, stage_params)

        total = math.fsum(cohort.weight for cohort in cohorts)
        if abs(total - 1.0) > _WEIGHT_TOLERANCE:
            raise CohortStateError(
                f"cohort weights must sum to one; these sum to {total:g}. They are "
                f"proportions of the population, not counts."
            )

        if len(cohorts) > MAX_UNWARNED_COHORTS:
            warnings.warn(
                f"{len(cohorts)} cohorts is more than the {MAX_UNWARNED_COHORTS} "
                f"this library expects. The work is boundaries x cohorts x days, so "
                f"it multiplies. And the stage_params is a step function, so a finer "
                f"discretisation converges -- past a handful, more cohorts buy "
                f"precision the input distribution cannot justify. To check that "
                f"for your own parameters, run with N and with 2N and compare the "
                f"crossing days; stop when they stop moving.",
                CohortCountWarning,
                stacklevel=2,
            )

        self.cohorts: Final = cohorts
        self.stage_params: Final = stage_params
        self.keep: Final = keep
        self.weights: Final = tuple(cohort.weight for cohort in cohorts)
        self.offsets: Final = tuple(
            stage_params.boundary_before(cohort.stage) + cohort.banked_age for cohort in cohorts
        )

    @staticmethod
    def _check(cohort: Cohort, stage_params: StageParams) -> None:
        if cohort.stage not in stage_params.stage_names:
            raise CohortStateError(
                f"cohort stage {cohort.stage!r} is not in this stage_params. Its stages "
                "are " + ", ".join(repr(name) for name in stage_params.stage_names) + "."
            )
        if cohort.weight < 0:
            raise CohortStateError(f"cohort weight must not be negative, got {cohort.weight}")
        if cohort.banked_age < 0:
            raise CohortStateError(
                f"cohort banked age must not be negative, got {cohort.banked_age}"
            )
        requirement = stage_params.requirement_of(cohort.stage)
        if requirement is not None and cohort.banked_age >= requirement:
            raise CohortStateError(
                f"a cohort in {cohort.stage!r} has banked {cohort.banked_age}, which "
                f"reaches that stage's requirement of {requirement}. At or beyond it "
                f"the cohort sits at the same offset as a fresh arrival in the next "
                f"stage and nothing can tell the two apart, so this is refused "
                f"rather than quietly moved."
            )

    # ------------------------------------------------------ from a distribution

    @classmethod
    def from_distribution(
        cls,
        *,
        stage_params: StageParams,
        stage: str,
        quantity: str,
        shape: str,
        mean: float,
        variance: float,
        bounds: tuple[float, float],
        count: int,
        keep: float = 0.99,
    ) -> CohortSet:
        """Build cohorts from a described distribution, the way DDRP's users do.

        ``quantity`` says what the distribution describes and has no default,
        because the two readings are opposite ends of the stage: an emergence
        time of 10 in a stage requiring 100 is a cohort nearly finished, while a
        banked age of 10 is one that has barely started.

        ``keep`` trims the tails before the range is cut into bins, so cohorts sit
        where the population mass is rather than far out where it is negligible.
        DDRP hardcodes 0.99 and never rescales, so its weights sum to about that;
        ours are renormalised, because they are proportions of the population
        being modelled and the trimmed tails are not being modelled.
        """
        if shape not in _SHAPES:
            raise ParameterError(
                f"unknown distribution shape {shape!r}. Supported shapes are "
                + " and ".join(repr(name) for name in _SHAPES)
                + "."
            )
        if quantity not in _QUANTITIES:
            raise ParameterError(
                f"unknown quantity {quantity!r}. The distribution must describe "
                + " or ".join(repr(name) for name in _QUANTITIES)
                + "; there is no default because the two are opposite ends of the stage."
            )
        if count < 1:
            raise ParameterError(f"count must be at least one, got {count}")
        if not 0.0 < keep < 1.0:
            raise ParameterError(f"keep must be strictly between 0 and 1, got {keep}")
        if variance <= 0:
            raise ParameterError(f"variance must be greater than zero, got {variance}")
        low, high = bounds
        if not high > low:
            raise ParameterError(f"bounds must be increasing, got {bounds!r}")

        midpoints, weights = _discretise(shape, mean, variance, low, high, count, keep)

        requirement = stage_params.requirement_of(stage)
        cohorts = tuple(
            Cohort(
                stage=stage,
                banked_age=_to_banked_age(value, quantity, requirement, stage),
                weight=weight,
            )
            for value, weight in zip(midpoints, weights, strict=True)
        )
        return cls(cohorts, stage_params=stage_params, keep=keep)


def _to_banked_age(value: float, quantity: str, requirement: float | None, stage: str) -> float:
    """Convert a described value into a banked age, and refuse one out of range.

    The two spellings bound the same interval from opposite ends, so the
    inclusive end swaps. A banked age satisfies ``0 <= b < R``: zero means "has
    not started". An emergence time satisfies ``0 < e <= R``: the requirement
    itself means "has not started", and zero means "already finished", which is
    the boundary case a cohort cannot be distinguished at.
    """
    if quantity == "banked_age":
        if value < 0 or (requirement is not None and value >= requirement):
            raise ParameterError(
                f"the distribution produces a banked age of {value:g} for stage "
                f"{stage!r}, which is outside 0 <= age < {requirement}. Narrow the "
                f"bounds or the variance rather than letting it be clipped."
            )
        return value

    if requirement is None:
        raise ParameterError(
            f"stage {stage!r} is the final stage and has no requirement, so an "
            f"emergence time cannot be converted; describe banked ages instead"
        )
    if value <= 0 or value > requirement:
        raise ParameterError(
            f"the distribution produces an emergence time of {value:g} for stage "
            f"{stage!r}, which is outside 0 < time <= {requirement}. Narrow the "
            f"bounds or the variance rather than letting it be clipped."
        )
    return requirement - value


def _discretise(
    shape: str, mean: float, variance: float, low: float, high: float, count: int, keep: float
) -> tuple[list[float], list[float]]:
    """Equal-width bins over the trimmed range; midpoints and normalised mass.

    The construction is DDRP's: evaluate the density on a grid, accumulate it,
    trim to the central fraction, cut that into equal bins, take each bin's
    midpoint as its representative value and the mass across it as its weight.
    """
    step = (high - low) / (_GRID_POINTS - 1)
    grid = [low + index * step for index in range(_GRID_POINTS)]
    density = [_density(shape, x, mean, variance) for x in grid]

    # Trapezoidal rather than a running sum of densities, and read back by
    # interpolation rather than by snapping to the nearest grid point. Both of
    # the simpler forms are asymmetric, so a symmetric density came out with
    # asymmetric weights -- small, and exactly the kind of bias that would never
    # be noticed in a stage distribution.
    cumulative = [0.0]
    for index in range(1, len(density)):
        cumulative.append(cumulative[-1] + (density[index - 1] + density[index]) / 2.0 * step)
    total = cumulative[-1]
    if total <= 0:
        raise ParameterError(
            "the distribution has no mass inside the given bounds; widen them or move the mean"
        )
    cumulative = [value / total for value in cumulative]

    tail = (1.0 - keep) / 2.0
    lower = _quantile(grid, cumulative, tail)
    upper = _quantile(grid, cumulative, 1.0 - tail)

    edges = [lower + (upper - lower) * index / count for index in range(count + 1)]
    midpoints = [(edges[i] + edges[i + 1]) / 2.0 for i in range(count)]

    mass = [
        _cdf_at(grid, cumulative, edges[i + 1]) - _cdf_at(grid, cumulative, edges[i])
        for i in range(count)
    ]
    retained = math.fsum(mass)
    if retained <= 0:
        raise ParameterError("the trimmed range carries no mass; widen keep or the bounds")
    return midpoints, [value / retained for value in mass]


def _density(shape: str, x: float, mean: float, variance: float) -> float:
    sigma = math.sqrt(variance)
    if shape == "normal":
        z = (x - mean) / sigma
        return math.exp(-0.5 * z * z) / (sigma * math.sqrt(2.0 * math.pi))

    # Lognormal, parameterised by the mean and variance of the values themselves
    # rather than of their logarithms, which is the conversion DDRP also makes so
    # that a caller states both distributions the same way.
    if x <= 0 or mean <= 0:
        return 0.0
    sigma_log = math.sqrt(math.log(1.0 + variance / (mean * mean)))
    mu_log = math.log(mean * mean / math.sqrt(mean * mean + variance))
    z = (math.log(x) - mu_log) / sigma_log
    return math.exp(-0.5 * z * z) / (x * sigma_log * math.sqrt(2.0 * math.pi))


def _quantile(grid: list[float], cumulative: list[float], target: float) -> float:
    """The value at which the cumulative distribution reaches ``target``."""
    for index in range(1, len(cumulative)):
        if cumulative[index] >= target:
            span = cumulative[index] - cumulative[index - 1]
            if span <= 0:
                return grid[index]
            fraction = (target - cumulative[index - 1]) / span
            return grid[index - 1] + fraction * (grid[index] - grid[index - 1])
    return grid[-1]


def _cdf_at(grid: list[float], cumulative: list[float], x: float) -> float:
    """The cumulative distribution at ``x``, interpolated between grid points."""
    if x <= grid[0]:
        return 0.0
    if x >= grid[-1]:
        return 1.0
    step = grid[1] - grid[0]
    index = int((x - grid[0]) / step)
    index = min(max(index, 0), len(grid) - 2)
    fraction = (x - grid[index]) / step
    return cumulative[index] + fraction * (cumulative[index + 1] - cumulative[index])

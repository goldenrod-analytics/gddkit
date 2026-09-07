"""Growing degree days and phenology for gridded and point temperature data.

`gddkit` supplies mechanism. The application that consumes it owns every
biological number: no base temperature, no threshold ladder and no species
parameter set ships here.

The public surface is still being built. Only the error types are exported so
far; the daily calculation lives in the private ``_kernels`` module until the
labelled layer that validates its inputs exists, because a door that computes a
plausible answer while skipping the unit checks is worse than no door.
"""

from ._api import (
    accumulate,
    crossings,
    daily_gdd,
    event_crossings,
    phenology,
    resolve_biofix,
    stage_distribution,
    stage_index,
)
from ._biofix import FIRST_DAY, FixedDate, ObservedEvent, PrecedingStage
from ._cohorts import MAX_UNWARNED_COHORTS, Cohort, CohortSet
from ._errors import (
    BiofixNotSupplied,
    BiofixUnresolved,
    CallError,
    CohortCountWarning,
    CohortStateError,
    ContractAttributeMissing,
    DataError,
    GddkitError,
    MixedInputTypes,
    ParameterError,
    ParameterMismatch,
    ProvenanceWarning,
    StageAdvanceWarning,
    TimeAxisError,
    Unanswerable,
    UncheckedTimeAxisWarning,
    UnitsError,
    UnknownMethod,
)
from ._params import (
    AccumulationParams,
    CumulativeFromBiofix,
    FractionOfStage,
    IntoStage,
    StageEvent,
    StageParams,
)

__all__ = [
    "FIRST_DAY",
    "accumulate",
    "crossings",
    "daily_gdd",
    "event_crossings",
    "phenology",
    "resolve_biofix",
    "stage_distribution",
    "stage_index",
    "MAX_UNWARNED_COHORTS",
    "AccumulationParams",
    "Cohort",
    "CohortCountWarning",
    "CohortSet",
    "CumulativeFromBiofix",
    "FixedDate",
    "FractionOfStage",
    "IntoStage",
    "ObservedEvent",
    "PrecedingStage",
    "StageEvent",
    "StageParams",
    "UncheckedTimeAxisWarning",
    "BiofixNotSupplied",
    "BiofixUnresolved",
    "CallError",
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
    "Unanswerable",
    "UnitsError",
    "UnknownMethod",
]

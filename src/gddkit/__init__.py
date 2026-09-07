"""Growing degree days and phenology for gridded and point temperature data.

`gddkit` supplies mechanism. The application that consumes it owns every
biological number: no base temperature, no threshold ladder and no species
parameter set ships here.

Eight entry points are exported, and every one of them routes on what it was
given: a plain array takes the arithmetic alone, a labelled one has its units and
its time axis checked first and gets constructed metadata back. There is no
unchecked variant beside them, because a door that computes a plausible answer
while skipping the unit checks is worse than no door.

Everything else is private. That is what keeps the promise cheap to hold while
the library is on 0.x.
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

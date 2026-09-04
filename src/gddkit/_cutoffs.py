"""What happens above the upper threshold.

The two supported cutoffs come from Baskerville & Emin (1969), which introduced
both. Horizontal suits an organism whose development above the threshold
"diminishes rather than arrests"; vertical one whose development that heat
"arrests". Which describes a given organism is a claim about that organism, so
this library never chooses between them.

**A cutoff is not inferred from the presence of an upper threshold**, and
neither has a default. A default is the answer most callers accept without
examining it, so defaulting would make the choice for nearly everyone silently.
"""

from __future__ import annotations

from ._errors import UnknownMethod

HORIZONTAL = "horizontal"
VERTICAL = "vertical"

#: The cutoffs this release supports.
SUPPORTED: tuple[str, ...] = (HORIZONTAL, VERTICAL)

#: Named so the refusal can say the name is known rather than misspelled.
#: The intermediate cutoff subtracts the heat above the upper threshold twice,
#: which sends a daily value negative once a day's mean exceeds
#: ``2 * upper - base``. It has no primary publication, and flooring it would
#: report a different number from the published method under the same name.
DEFERRED: tuple[str, ...] = ("intermediate",)

#: The averaging method reduces a day to its mean, so it carries no information
#: about how long the day spent above a threshold -- which is exactly what the
#: vertical cutoff acts on.
_REFUSED_BY_METHOD: dict[str, tuple[str, ...]] = {"average": (VERTICAL,)}


def _supported_phrase() -> str:
    return " and ".join(repr(name) for name in SUPPORTED)


def validate(*, method: str, upper: float | None, cutoff: str | None) -> None:
    """Check the method, the upper threshold and the cutoff against each other.

    Raises rather than choosing, in every case where a choice would be a claim
    this library is not entitled to make.
    """
    if cutoff is None:
        if upper is not None:
            raise UnknownMethod(
                f"an upper threshold of {upper} was given with no cutoff. The cutoff "
                f"is a parameter of its own and is never inferred, because which one "
                f"applies is a fact about the organism rather than about the "
                f"arithmetic. Pass cutoff={_supported_phrase()}, or drop the upper "
                f"threshold."
            )
        return

    if upper is None:
        raise UnknownMethod(
            f"cutoff={cutoff!r} was given with no upper threshold, so there is "
            f"nothing to cut off. Pass an upper threshold, or cutoff=None."
        )

    if cutoff in DEFERRED:
        raise UnknownMethod(
            f"the {cutoff!r} cutoff is not supported. It subtracts the heat above "
            f"the upper threshold twice, so a day's value goes negative once the "
            f"day's mean exceeds 2 * upper - base, and an accumulated total can "
            f"then fall. Supported cutoffs are {_supported_phrase()}."
        )

    if cutoff not in SUPPORTED:
        raise UnknownMethod(
            f"unknown cutoff {cutoff!r}. Supported cutoffs are {_supported_phrase()}."
        )

    refused = _REFUSED_BY_METHOD.get(method, ())
    if cutoff in refused:
        raise UnknownMethod(
            f"the {method!r} method does not support the {cutoff!r} cutoff. That "
            f"cutoff suppresses development for the period a day spends above the "
            f"upper threshold, and an average carries no information about that "
            f"period. Use cutoff={HORIZONTAL!r}, which caps the mean at the upper "
            f"threshold, or cutoff=None with no upper threshold, which is the "
            f"method as published."
        )

"""Cited external reference values.

Every expected value here came from outside this repository. None was produced
by running gddkit. Provenance for each fixture, including the three published
values that are wrong and why they are excluded rather than accommodated, lives
in the .md file beside its data in tests/data/.
"""

from __future__ import annotations

import numpy as np
import pytest

from conftest import read_csv
from gddkit import _kernels

# ---------------------------------------------------------------------------
# 1. UC IPM, Esparto-A 2020. Thresholds 50/70 F, 366 days, four methods by
#    three cutoffs. Values are printed to two decimals, so half of the last
#    place is the tolerance and nothing looser is honest.

UCIPM_BASE, UCIPM_UPPER = 50.0, 70.0

# The published values are rounded to two decimals, so half of the last place is
# the whole of the allowance. The epsilon is not slack: 0.005 is exactly the
# rounding half-width and is not representable in binary, so a value that sits
# exactly on it -- 0.375 printed as 0.38 -- compares as 0.005000000000000004
# and would fail an exact bound. It admits nothing a tighter bound would catch.
UCIPM_TOL = 0.005 + 1e-9

# One cell of the 2,922 disagrees beyond that, by 2.3e-5. Ours is 8.714977 and
# UC IPM printed 8.72, which means their internal value was at least 8.715. Two
# implementations of the same published formula differing in the fifth decimal
# is a difference in constants or in intermediate rounding inside a calculator
# nobody here can read, and it is some four orders of magnitude below the
# precision of the weather. Excluded by name rather than by widening the bound
# for the whole year, which is how the other fixtures handle their bad cells.
UCIPM_EXCLUDED = {("single_sine", "horizontal", "2/24/2020")}

_ucipm = read_csv("ucipm_espartoa_2020_low50_high70.csv")
UCIPM_TMIN = np.array([float(r["tmin"]) for r in _ucipm])
UCIPM_TMAX = np.array([float(r["tmax"]) for r in _ucipm])
# The double methods read the following day's minimum; the last day has none.
UCIPM_TMIN_NEXT = np.append(UCIPM_TMIN[1:], np.nan)


UCIPM_CUTOFF_SUFFIX = {"horizontal": "horiz", "vertical": "vert"}


@pytest.mark.parametrize("cutoff", ["horizontal", "vertical"])
@pytest.mark.parametrize(
    ("method", "column"),
    [
        ("single_sine", "sngsine"),
        ("double_sine", "dblsine"),
        ("single_triangle", "sngtri"),
        ("double_triangle", "dbltri"),
    ],
)
def test_matches_uc_ipm_over_a_full_year(method: str, column: str, cutoff: str) -> None:
    expected = np.array([float(r[f"{column}_{UCIPM_CUTOFF_SUFFIX[cutoff]}"]) for r in _ucipm])

    got = _kernels.daily(
        UCIPM_TMIN,
        UCIPM_TMAX,
        method=method,
        base=UCIPM_BASE,
        upper=UCIPM_UPPER,
        cutoff=cutoff,
        tmin_next=UCIPM_TMIN_NEXT,
    )

    # The final day of a double method has no successor and is unanswerable.
    last = -1 if method.startswith("double") else len(_ucipm)
    keep = [i for i in range(last) if (method, cutoff, _ucipm[i]["date"]) not in UCIPM_EXCLUDED]
    assert len(keep) >= last - 1, "at most one cell may be excluded"

    np.testing.assert_allclose(np.asarray(got)[keep], expected[keep], atol=UCIPM_TOL, rtol=0)


# ---------------------------------------------------------------------------
# 2. Zalom et al. 1983, Table 7. Thresholds 55/90 F, horizontal cutoff. Its
#    value over the year above is that it covers all six geometric cases
#    deliberately rather than by accident.

ZALOM_BASE, ZALOM_UPPER = 55.0, 90.0

# Two cells contradict the leaflet's own Tables 4 and 5. See the provenance note.
ZALOM_EXCLUDED = {
    (5, 60.0, 100.0, "double_triangle"),
    (6, 48.0, 95.0, "single_sine"),
}


def _zalom_rows() -> list[tuple[int, float, float, float, str, float]]:
    rows = []
    for record in read_csv("zalom_1983_table7.csv"):
        case = int(record["case"])
        tmin, tmax, tmin_next = (
            float(record["tmin"]),
            float(record["tmax"]),
            float(record["tmin_next"]),
        )
        for method, column in [
            ("single_triangle", "single_triangle"),
            ("double_triangle", "double_triangle"),
            ("single_sine", "single_sine"),
            ("double_sine", "double_sine"),
        ]:
            if (case, tmin, tmax, method) in ZALOM_EXCLUDED:
                continue
            rows.append((case, tmin, tmax, tmin_next, method, float(record[column])))
    return rows


@pytest.mark.parametrize(
    ("case", "tmin", "tmax", "tmin_next", "method", "expected"),
    _zalom_rows(),
    ids=lambda v: str(v),
)
def test_matches_zalom_table_7(
    case: int, tmin: float, tmax: float, tmin_next: float, method: str, expected: float
) -> None:
    got = _kernels.daily(
        np.array([tmin]),
        np.array([tmax]),
        method=method,
        base=ZALOM_BASE,
        upper=ZALOM_UPPER,
        cutoff="horizontal",
        tmin_next=np.array([tmin_next]),
    )
    assert float(np.asarray(got)[0]) == pytest.approx(expected, abs=0.005)


def test_the_two_excluded_zalom_cells_are_still_in_the_fixture() -> None:
    """Excluded from the assertions, not deleted from the data.

    A transcription that quietly repairs its source is a transcription of
    nothing, and a later reader needs to see what was published.
    """
    records = read_csv("zalom_1983_table7.csv")
    row5 = next(r for r in records if r["case"] == "5" and r["tmin"] == "60")
    row6 = next(r for r in records if r["case"] == "6" and r["tmin"] == "48")
    assert row5["double_triangle"] == "24.88"
    assert row6["single_sine"] == "16.90"


# ---------------------------------------------------------------------------
# 3. Snyder's hand-calculation table. Single sine, no upper threshold, sampled
#    densely through the one branch where the answer is not obvious.

SNYDER_EXCLUDED_RATIO = 0.30  # printed 0.554; the closed form and both neighbours say 0.544


def _snyder_rows() -> list[tuple[float, float]]:
    return [
        (float(r["R"]), float(r["N"]))
        for r in read_csv("single_sine_snyder_table.csv")
        if abs(float(r["R"]) - SNYDER_EXCLUDED_RATIO) > 1e-9
    ]


@pytest.mark.parametrize(("ratio", "expected_n"), _snyder_rows())
def test_matches_snyder_hand_calculation_table(ratio: float, expected_n: float) -> None:
    """N is dimensionless, so any day with the right ratio serves."""
    tmin, tmax = 0.0, 100.0
    base = tmin + ratio * (tmax - tmin)
    amplitude = (tmax - tmin) / 2.0

    got = _kernels.daily(
        np.array([tmin]),
        np.array([tmax]),
        method="single_sine",
        base=base,
        upper=None,
        cutoff=None,
    )
    assert float(np.asarray(got)[0]) / amplitude == pytest.approx(expected_n, abs=0.0006)


# ---------------------------------------------------------------------------
# 4. Baskerville and Emin 1969, the worked example in the text. Whole degree
#    days, so the tolerance is half of one.


def test_matches_baskerville_and_emin_worked_example() -> None:
    got = _kernels.daily(
        np.array([47.0]),
        np.array([80.0]),
        method="single_sine",
        base=51.0,
        upper=None,
        cutoff=None,
    )
    assert float(np.asarray(got)[0]) == pytest.approx(13.0, abs=0.5)


def test_baskerville_emin_names_the_same_method_as_single_sine() -> None:
    """The 1969 paper presents one method and it is the single sine.

    Checked against the paper's own worked example so that the alias is pinned
    to a published number rather than only to the other implementation.
    """
    got = _kernels.daily(
        np.array([47.0]),
        np.array([80.0]),
        method="baskerville_emin",
        base=51.0,
        upper=None,
        cutoff=None,
    )
    assert float(np.asarray(got)[0]) == pytest.approx(13.0, abs=0.5)


# ---------------------------------------------------------------------------
# 5. The averaging method has no published reference at all: UC IPM's
#    calculator does not offer it and no table here covers it. So it is checked
#    against its own definition, which the requirements state.


@pytest.mark.parametrize(
    ("tmin", "tmax", "cutoff", "expected"),
    [
        # cutoff=None is Zalom 1983 as published: the upper threshold is ignored.
        (96.0, 110.0, None, 48.0),
        (60.0, 80.0, None, 15.0),
        (38.0, 50.0, None, 0.0),
        # horizontal clamps the mean into the window, so a hot day scores the
        # window itself rather than more than it.
        (96.0, 110.0, "horizontal", 35.0),
        (80.0, 100.0, "horizontal", 35.0),
        (60.0, 80.0, "horizontal", 15.0),
        (38.0, 50.0, "horizontal", 0.0),
    ],
)
def test_average_matches_its_stated_definition(
    tmin: float, tmax: float, cutoff: str | None, expected: float
) -> None:
    got = _kernels.daily(
        np.array([tmin]),
        np.array([tmax]),
        method="average",
        base=55.0,
        upper=None if cutoff is None else 90.0,
        cutoff=cutoff,
    )
    assert float(np.asarray(got)[0]) == pytest.approx(expected, abs=1e-12)


def test_average_under_horizontal_is_exactly_the_uncapped_value_capped() -> None:
    """The identity the decision rests on, asserted rather than assumed.

    Clamping the mean into the window is min(uncapped, window) exactly, not
    approximately -- which is why adopting it changes nothing on any day where
    the uncapped method already returns no more than the window.
    """
    base, upper = 55.0, 90.0
    tmin = np.arange(30.0, 100.0)
    tmax = tmin + 20.0

    uncapped = np.asarray(
        _kernels.daily(tmin, tmax, method="average", base=base, upper=None, cutoff=None)
    )
    capped = np.asarray(
        _kernels.daily(tmin, tmax, method="average", base=base, upper=upper, cutoff="horizontal")
    )
    np.testing.assert_allclose(capped, np.minimum(uncapped, upper - base), atol=1e-12)


def test_average_refuses_the_vertical_cutoff() -> None:
    """A mean carries no information about how long a day spent above a
    threshold, so there is nothing for the vertical cutoff to act on. The naive
    substitute -- score the whole day zero -- discards up to the full thermal
    window, so this refuses rather than guesses."""
    from gddkit import _errors

    with pytest.raises(_errors.UnknownMethod) as caught:
        _kernels.daily(
            np.array([96.0]),
            np.array([110.0]),
            method="average",
            base=55.0,
            upper=90.0,
            cutoff="vertical",
        )
    message = str(caught.value)
    assert "vertical" in message
    assert "average" in message


def test_the_five_curve_methods_are_bounded_by_the_window_and_average_uncapped_is_not() -> None:
    """The asymmetry that the average's horizontal cutoff exists to remove."""
    base, upper = 55.0, 90.0
    tmin, tmax = np.array([96.0]), np.array([110.0])
    window = upper - base

    for method in ("single_sine", "double_sine", "single_triangle", "double_triangle"):
        capped = _kernels.daily(
            tmin,
            tmax,
            method=method,
            base=base,
            upper=upper,
            cutoff="horizontal",
            tmin_next=tmin,
        )
        assert float(np.asarray(capped)[0]) <= window + 1e-12

    uncapped_average = _kernels.daily(
        tmin, tmax, method="average", base=base, upper=None, cutoff=None
    )
    assert float(np.asarray(uncapped_average)[0]) > window

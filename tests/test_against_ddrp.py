"""Against DDRP: the platform this library's cohort design was borrowed from.

Provenance for both fixtures, the whole parameter translation, and — most
importantly — what these tests do *not* establish is in
``tests/data/ddrp_lbam_2026.md``. Read that before trusting anything here.

**Four kinds of evidence live in this file and each says which it is.**

*Cited external.* DDRP's published cohort tables and its published parameter
set for light brown apple moth. Nothing in either was produced by running
gddkit.

*Reference implementation.* Two of DDRP's daily methods, transcribed from their
published R source with line numbers, and compared against ours over a year of
real weather already cited in this directory. That is weaker than a published
table — a reviewer has to check the transcription — and stronger than nothing,
because the reference is somebody else's code rather than ours.

*Frozen measurement.* How far our averaging method sits from DDRP's, which is
a method we do not have. Produced by running both, so it verifies nothing about
correctness; it exists so that the gap cannot move without somebody noticing.

*Internal consistency.* One end-to-end run of the translated model. It has no
external expectation and is marked as such where it appears. DDRP publishes
predicted dates for real locations, but reproducing one needs the PRISM grid
cell it ran on, which this library cannot fetch and nobody here has.
"""

from __future__ import annotations

import csv
import warnings
from pathlib import Path
from typing import Any

import numpy as np
import pytest

import gddkit
from conftest import read_csv

# ---------------------------------------------------------------------------
# The parameter set, read from ddrp_lbam_params.csv so the numbers live beside
# their provenance rather than in this file.

_LBAM = {row["field"]: row["value"] for row in read_csv("ddrp_lbam_params.csv")}

BASE = float(_LBAM["lower_developmental_threshold"])  # 7.2 degC
UPPER = float(_LBAM["upper_developmental_threshold"])  # 31.1 degC
OW_REQ = float(_LBAM["OWlarvae_requirement"])  # 147
PUPA_REQ = float(_LBAM["pupa_requirement"])  # 128
ADULT_REQ = float(_LBAM["adult_requirement"])  # 71
EGG_REQ = float(_LBAM["egg_requirement"])  # 127
LARVA_REQ = float(_LBAM["larva_requirement"])  # 408
ADULT_FLIGHT = float(_LBAM["cited_adult_flight_total"])  # 275

# The distribution's upper bound stands in for the overwintering requirement in
# a multi-cohort run, because DDRP replaces that requirement per cohort and this
# library will not. Any value at or above the largest cohort requirement gives
# the same crossing days; this one is published. See the note.
OW_SPREAD_HIGH = 320.0

STAGE_NAMES = ("OWlarvae", "pupa", "adult", "egg", "larva", "second_generation")

# Degree days are Celsius here, and the cited weather is Fahrenheit, so the
# series is converted before use. gddkit never converts between scales.
_weather = read_csv("espartoa_weather_2020.csv")
TMIN_C = (np.array([float(r["tmin"]) for r in _weather]) - 32.0) * 5.0 / 9.0
TMAX_C = (np.array([float(r["tmax"]) for r in _weather]) - 32.0) * 5.0 / 9.0
DATES = np.array([np.datetime64(r["date"]) for r in _weather])
TMIN_F = np.array([float(r["tmin"]) for r in _weather])
TMAX_F = np.array([float(r["tmax"]) for r in _weather])


def accumulation(**changes: Any) -> gddkit.AccumulationParams:
    """LBAM's accumulation parameters, as DDRP publishes them."""
    fields: dict[str, Any] = {
        "base_temp": BASE,
        "upper_temp": UPPER,
        "method": "single_triangle",
        "cutoff": "horizontal",
        "biofix": gddkit.FixedDate(month=1, day=1),
    }
    fields.update(changes)
    return gddkit.AccumulationParams(**fields)


# ===========================================================================
# 1. The daily method. Reference implementation, transcribed from DDRP.
# ===========================================================================
#
# DDRP dispatches on a string and offers exactly three methods
# (DDRP_v3_funcs.R:434-441). Two of them are the single triangle under the two
# cutoffs, and both are transcribed below branch for branch. `Cond` is DDRP's
# own elementwise if-then-else (DDRP_v3_funcs.R:172), written as arithmetic so
# that it works on a raster; the same trick this library's kernels use.


def _cond(condition: Any, when_true: Any, when_false: Any) -> Any:
    """DDRP_v3_funcs.R:172 -- ``condition * trueValue + (!condition) * falseValue``."""
    mask = np.asarray(condition)
    return mask * when_true + (~mask) * when_false


def ddrp_tri_dd(tmax: Any, tmin: Any, ldt: float, udt: float) -> Any:
    """DDRP_v3_funcs.R:1048 -- single triangle, upper threshold, horizontal cutoff.

    Its own comment: "Single triangle with upper threshold (Sevachurian et al.
    1977) - also a good substitution for the single sine method". The horizontal
    cutoff shows in the second branch, which credits a day lying entirely above
    the cap with the full thermal window rather than with nothing.
    """
    tmax = _cond(tmax == tmin, tmax + 0.01, tmax)
    tmp1 = 6 * ((tmax - ldt) * (tmax - ldt)) / (tmax - tmin)
    tmp2 = 6 * ((tmax - udt) * (tmax - udt)) / (tmax - tmin)
    both_inside = 6 * (tmax + tmin - 2 * ldt) / 12

    # The R is six nested `Cond` calls. Written flat and bottom-up, so the last
    # line here is the outermost test there and the first is the innermost.
    value = _cond((tmin > ldt) & (tmax < udt), both_inside, 0)
    value = _cond((tmin > ldt) & (tmax >= udt), both_inside - (tmp2 / 12), value)
    value = _cond((tmin <= ldt) & (tmax >= udt), (tmp1 - tmp2) / 12, value)
    value = _cond((tmax < udt) & (tmin <= ldt), tmp1 / 12, value)
    value = _cond(tmin >= udt, udt - ldt, value)
    return _cond(tmax < ldt, 0, value)


def ddrp_tri_dd_vert(tmax: Any, tmin: Any, ldt: float, udt: float) -> Any:
    """DDRP_v3_funcs.R:1064 -- the same triangle under a vertical cutoff.

    New in version 3, and no shipped parameter file selects it, so this branch
    of DDRP is unexercised by the platform's own models.
    """
    tmax = _cond(tmax == tmin, tmax + 0.01, tmax)
    tmp1 = 6 * ((tmax - ldt) * (tmax - ldt)) / (tmax - tmin)
    tmp2 = 6 * ((tmax - udt) * (tmax - udt)) / (tmax - tmin)
    cut = (tmax - udt) * (udt - ldt) / (tmax - tmin)
    both_inside = 6 * (tmax + tmin - 2 * ldt) / 12

    value = _cond((tmin > ldt) & (tmax < udt), both_inside, 0)
    value = _cond((tmin > ldt) & (tmax >= udt), both_inside - (tmp2 / 12) - cut, value)
    value = _cond((tmin <= ldt) & (tmax >= udt), (tmp1 - tmp2) / 12 - cut, value)
    value = _cond((tmax < udt) & (tmin <= ldt), tmp1 / 12, value)
    value = _cond(tmin >= udt, 0, value)
    return _cond(tmax < ldt, 0, value)


def ddrp_avg_dd(tmax: Any, tmin: Any, ldt: float, udt: float) -> Any:
    """DDRP_v3_funcs.R:1039 -- the method DDRP calls "average".

    Here to measure the gap rather than to be matched. It substitutes the cap
    for the day's *maximum* and then averages, and it credits a day lying
    entirely above the cap with nothing. This library's ``average`` caps the
    *mean* and credits such a day with the whole window.
    """
    mean = (tmax + tmin) / 2

    value = _cond(mean - ldt < 0, 0, mean - ldt)
    value = _cond(tmax > udt, (udt + tmin) / 2 - ldt, value)
    value = _cond(tmin > udt, 0, value)
    return _cond(tmax < ldt, 0, value)


# The two implementations are the same arithmetic written twice, so the only
# difference that may survive is the order the operations happen in. A day's
# degree days here run to a few tens, so anything above a millionth is a real
# disagreement rather than rounding.
SAME_FUNCTION = 1e-6


@pytest.mark.parametrize(
    ("cutoff", "reference"),
    [("horizontal", ddrp_tri_dd), ("vertical", ddrp_tri_dd_vert)],
)
@pytest.mark.parametrize(
    ("window", "tmin", "tmax", "base", "upper"),
    [
        ("lbam_degC", TMIN_C, TMAX_C, BASE, UPPER),
        ("narrow_degF", TMIN_F, TMAX_F, 50.0, 70.0),
    ],
)
def test_single_triangle_is_the_method_ddrp_runs(
    cutoff: str, reference: Any, window: str, tmin: Any, tmax: Any, base: float, upper: float
) -> None:
    """Ours and DDRP's are the same function, over 366 days of real weather.

    Two windows: LBAM's own thresholds, and a narrow one that puts the cap in
    play on most warm days so the branches that handle it are actually reached.
    """
    ours = np.asarray(
        gddkit.daily_gdd(
            tmin, tmax, accumulation=accumulation(base_temp=base, upper_temp=upper, cutoff=cutoff)
        )
    )
    theirs = np.asarray(reference(tmax, tmin, base, upper), dtype=float)

    np.testing.assert_allclose(ours, theirs, atol=SAME_FUNCTION, rtol=0)


def test_ddrp_average_is_a_method_this_library_does_not_have() -> None:
    """Recorded as a gap, with its size, rather than papered over.

    Neither of our two spellings of the averaging method is DDRP's, and the
    difference is large enough that comparing a DDRP model whose ``calctype``
    is ``average`` against ours would measure this and nothing else. Four of
    DDRP's twenty shipped models select it, so the gap is not hypothetical.

    **The three numbers below are a frozen measurement, not a cited value.**
    They came from running both implementations over the cited weather, so they
    say nothing about which is right — only how far apart the two sit today.
    Two of them are structural and one is not: 20.0 is the width of the thermal
    window, which is what DDRP forfeits on a day lying wholly above the cap, and
    37.0 is how far the uncapped published method can run past it. The count of
    226 days is the one that is particular to this year's weather. A failure
    here means the gap moved, and the note beside the fixture is what to correct.
    """
    theirs = np.asarray(ddrp_avg_dd(TMAX_F, TMIN_F, 50.0, 70.0), dtype=float)

    capped = np.asarray(
        gddkit.daily_gdd(
            TMIN_F,
            TMAX_F,
            accumulation=accumulation(
                base_temp=50.0, upper_temp=70.0, method="average", cutoff="horizontal"
            ),
        )
    )
    uncapped = np.asarray(
        gddkit.daily_gdd(
            TMIN_F,
            TMAX_F,
            accumulation=accumulation(
                base_temp=50.0, upper_temp=None, method="average", cutoff=None
            ),
        )
    )

    # A day whose maximum stays at or below the cap is the case all three agree
    # on, and it is the only one.
    below_cap = TMAX_F <= 70.0
    np.testing.assert_allclose(capped[below_cap], theirs[below_cap], atol=SAME_FUNCTION, rtol=0)

    assert int((np.abs(capped - theirs) > SAME_FUNCTION).sum()) == 226
    assert np.abs(capped - theirs).max() == pytest.approx(20.0)
    assert np.abs(uncapped - theirs).max() == pytest.approx(37.0)


# ===========================================================================
# 2. The ladder and the events. Cited external.
# ===========================================================================


def test_per_stage_requirements_sum_back_to_the_published_cumulative_total() -> None:
    """147 + 128 = 275, the adult-flight estimate LBAM.params derives 147 from.

    The parameter file's own comment on ``OWlarvaeDD`` reads
    "275 (published estim. for adult flight) - 128pupae = 147 DD". So 275 is a
    cumulative threshold from outside DDRP, and 147 is what somebody
    differenced out of it. Adding it back is the round trip this library's rule
    about storing per-stage requirements asks for.
    """
    ladder = gddkit.StageParams.derived_from(
        accumulation(),
        stage_requirements=(OW_REQ, PUPA_REQ, ADULT_REQ, EGG_REQ, LARVA_REQ),
        stage_names=STAGE_NAMES,
    )

    assert ladder.boundaries[1] == ADULT_FLIGHT


def test_the_three_expressible_events_land_where_ddrp_puts_them() -> None:
    """DDRP's event thresholds are degree days into a stage, which is IntoStage.

    Three of LBAM's five carry over unchanged. The other two have their own
    tests below, because failing to carry them is the finding rather than an
    inconvenience.
    """
    ladder = _multi_cohort_ladder()

    assert [(event.name, event.stage, event.offset) for event in ladder.events] == [
        ("egg hatch", "egg", 126.0),
        ("larval development", "larva", 203.0),
        ("egg laying", "adult", 22.0),
    ]


def test_the_pupal_event_is_refused_because_it_is_a_stage_boundary() -> None:
    """DDRP's pupal event sits at 128 into a stage requiring 128.

    The refusal is right and nothing is lost: DDRP tests its events before it
    advances a stage, so the event fires on the same day the cell leaves the
    pupal stage, and that day is already reported as a crossing.
    """
    with pytest.raises(gddkit.ParameterError, match="strictly less"):
        gddkit.StageParams.derived_from(
            accumulation(),
            stage_requirements=(OW_SPREAD_HIGH, PUPA_REQ, ADULT_REQ, EGG_REQ, LARVA_REQ),
            stage_names=STAGE_NAMES,
            events=(gddkit.IntoStage("adult emergence", stage="pupa", degree_days=PUPA_REQ),),
        )


def test_the_overwintering_event_translates_only_for_one_cohort() -> None:
    """DDRP takes a fraction of the cohort's *own* overwintering requirement.

    With one cohort that requirement is the parameter file's 147 and the
    translation is exact. With seven it is the cohort's own number, so DDRP's
    event sits at a different place for each of them, and this library takes one
    event list for the whole population. That case has no translation, which is
    the one real loss in this parameter set.
    """
    single = gddkit.StageParams.derived_from(
        accumulation(),
        stage_requirements=(OW_REQ, PUPA_REQ, ADULT_REQ, EGG_REQ, LARVA_REQ),
        stage_names=STAGE_NAMES,
        events=(gddkit.FractionOfStage("larval development", stage="OWlarvae", fraction=0.5),),
    )

    assert single.events[0].offset == pytest.approx(OW_REQ / 2.0)

    published = _cohort_rows("LBAM")
    ddrp_positions = {row["ow_stage_dd"] * 0.5 for row in published}
    assert len(ddrp_positions) == len(published), "DDRP puts this event in seven different places"


# ===========================================================================
# 3. The cohort tables. Cited external, and the strongest thing in this file.
# ===========================================================================
#
# DDRP writes a metadata file per run recording the per-cohort overwintering
# requirement and each cohort's share of the population. The live forecast runs
# publish it. That table is DDRP's own output rather than anyone's
# reconstruction of it, which is what makes this a validation rather than a
# comparison of two readings of one algorithm.

# DDRP prints these to whole degree days, so half a unit is the print rounding.
PRINTED_HALF_UNIT = 0.5


# DDRP evaluates its density at 1000 points and snaps each trimmed endpoint up
# to a grid point (DDRP_v3_funcs.R:136-145); this library interpolates. So its
# endpoints sit up to one grid step high and the bin midpoints inherit it. The
# allowance is where that discretisation can put the answer, derived from their
# source before the comparison was run, not fitted to it.
def _grid_step(row: dict[str, float]) -> float:
    return (row["xdist2"] - row["xdist1"]) / 999.0


# DDRP prints weights to three decimals, so half a thousandth is the print
# rounding. The rest of the allowance is DDRP's own asymmetry, and the test
# below measures that from the published table rather than assuming it.
PRINTED_HALF_WEIGHT = 0.0005
DDRP_WEIGHT_ASYMMETRY = 0.003


def _cohort_rows(species: str) -> list[dict[str, float]]:
    rows = [r for r in read_csv("ddrp_cohort_tables.csv") if r["species"] == species]
    assert rows, f"no published cohort table for {species}"
    return [
        {
            "shape": r["shape"],
            "distro_mean": float(r["distro_mean"]),
            "distro_var": float(r["distro_var"]),
            "xdist1": float(r["xdist1"]),
            "xdist2": float(r["xdist2"]),
            "ncohort": int(r["ncohort"]),
            "cohort": int(r["cohort"]),
            "ow_stage_dd": float(r["ow_stage_dd"]),
            "relpopsize": float(r["relpopsize"]),
        }
        for r in rows
    ]


SPECIES = ["LBAM", "EAB2", "SLF", "JPB", "ALB"]


def _cohorts_for(species: str) -> tuple[gddkit.CohortSet, list[dict[str, float]], float]:
    rows = _cohort_rows(species)
    first = rows[0]
    requirement = first["xdist2"]
    ladder = gddkit.StageParams.derived_from(
        accumulation(),
        # Only the overwintering stage matters here; the second requirement is
        # a placeholder so the ladder is well formed.
        stage_requirements=(requirement, 100.0),
        stage_names=("OWstage", "next", "after"),
    )
    cohorts = gddkit.CohortSet.from_distribution(
        stage_params=ladder,
        stage="OWstage",
        # DDRP's own comment calls this vector "emergence times (in
        # degree-days) for each cohort", and its code puts the values where a
        # stage requirement goes -- so it is how much heat the stage still
        # needs, not how much the cohort has banked.
        quantity="emergence_time",
        shape=first["shape"],
        mean=first["distro_mean"],
        variance=first["distro_var"],
        bounds=(first["xdist1"], first["xdist2"]),
        count=first["ncohort"],
        keep=0.99,
    )
    return cohorts, rows, requirement


@pytest.mark.parametrize("species", SPECIES)
def test_matches_ddrp_published_cohort_emergence_times(species: str) -> None:
    cohorts, rows, requirement = _cohorts_for(species)
    tolerance = PRINTED_HALF_UNIT + _grid_step(rows[0])

    ours = [requirement - cohort.banked_age for cohort in cohorts.cohorts]
    published = [row["ow_stage_dd"] for row in rows]

    np.testing.assert_allclose(ours, published, atol=tolerance, rtol=0)


@pytest.mark.parametrize("species", SPECIES)
def test_matches_ddrp_published_cohort_weights(species: str) -> None:
    """Rescaled by the published sum, because DDRP does not renormalise.

    It trims the outer one per cent of the density and keeps the trimmed
    weights, so its published shares sum to about 0.99. Ours are proportions of
    the population being modelled, and the trimmed tails are not being modelled.
    """
    cohorts, rows, _ = _cohorts_for(species)
    published = [row["relpopsize"] for row in rows]
    retained = sum(published)

    assert 0.98 < retained < 1.0, "DDRP keeps the central 99% and does not rescale"

    rescaled = [weight * retained for weight in cohorts.weights]
    np.testing.assert_allclose(
        rescaled, published, atol=PRINTED_HALF_WEIGHT + DDRP_WEIGHT_ASYMMETRY, rtol=0
    )


def test_the_weight_allowance_is_ddrps_own_asymmetry() -> None:
    """Read off the published table rather than fitted to our output.

    The Japanese beetle distribution is exactly symmetric about the centre of
    its bounds -- mean 535, bounds 335 and 735 -- so a symmetric binning would
    give a palindromic weight vector. DDRP's published one is not palindromic,
    because it sums densities left to right instead of trapezoidally. The size
    of that lopsidedness is the size of the allowance the test above uses.
    """
    rows = _cohort_rows("JPB")
    assert rows[0]["distro_mean"] - rows[0]["xdist1"] == rows[0]["xdist2"] - rows[0]["distro_mean"]

    weights = [row["relpopsize"] for row in rows]
    mismatch = max(abs(a - b) for a, b in zip(weights, reversed(weights), strict=True))

    assert mismatch > PRINTED_HALF_WEIGHT, "a symmetric input gave DDRP an asymmetric answer"
    assert mismatch == pytest.approx(DDRP_WEIGHT_ASYMMETRY, abs=1e-9)


# ===========================================================================
# 4. The whole model, end to end. Internal consistency only.
# ===========================================================================


def _multi_cohort_ladder() -> gddkit.StageParams:
    return gddkit.StageParams.derived_from(
        accumulation(),
        stage_requirements=(OW_SPREAD_HIGH, PUPA_REQ, ADULT_REQ, EGG_REQ, LARVA_REQ),
        stage_names=STAGE_NAMES,
        events=(
            gddkit.IntoStage("egg hatch", stage="egg", degree_days=126.0),
            gddkit.IntoStage("larval development", stage="larva", degree_days=203.0),
            gddkit.IntoStage("egg laying", stage="adult", degree_days=22.0),
        ),
    )


def test_the_translated_model_runs_end_to_end_through_the_public_api() -> None:
    """**Not a validation.** The weather is not the weather DDRP ran on.

    DDRP's published predictions come from PRISM grid cells this library cannot
    fetch, so nothing about the dates below is checked against anything. What
    this does establish is that the translated parameter set is accepted, that
    the seven cohorts reach the output, and that the population is conserved.
    """
    xarray = pytest.importorskip("xarray")
    attrs = {"units": "degC", "day_definition": "local midnight"}
    tmin = xarray.DataArray(TMIN_C, dims=("time",), coords={"time": DATES}, attrs=attrs)
    tmax = xarray.DataArray(TMAX_C, dims=("time",), coords={"time": DATES}, attrs=attrs)

    params = accumulation()
    ladder = _multi_cohort_ladder()
    rows = _cohort_rows("LBAM")
    cohorts = gddkit.CohortSet.from_distribution(
        stage_params=ladder,
        stage="OWlarvae",
        quantity="emergence_time",
        shape=rows[0]["shape"],
        mean=rows[0]["distro_mean"],
        variance=rows[0]["distro_var"],
        bounds=(rows[0]["xdist1"], rows[0]["xdist2"]),
        count=rows[0]["ncohort"],
        keep=0.99,
    )

    daily = gddkit.daily_gdd(tmin, tmax, accumulation=params, carry_attrs=[])
    cumulative = gddkit.accumulate(
        daily, accumulation=params, start=gddkit.FIRST_DAY, carry_attrs=[]
    )
    spread = gddkit.stage_distribution(
        cumulative, stage_params=ladder, cohorts=cohorts, carry_attrs=[]
    )

    assert spread.shape == (len(DATES), len(STAGE_NAMES))
    np.testing.assert_allclose(spread.sum(dim="stage").values, 1.0, atol=1e-12, rtol=0)

    # Every cohort starts in the overwintering stage on 1 January, and the
    # population is spread across more than one stage at some point after that.
    np.testing.assert_allclose(spread.values[0], [1.0, 0.0, 0.0, 0.0, 0.0, 0.0])
    occupied = (spread.values > 0).sum(axis=1)
    assert occupied.max() >= 3, "seven cohorts should put the population in several stages at once"


def test_the_cohort_offsets_place_each_cohort_where_ddrp_would() -> None:
    """The translation's whole claim, stated as arithmetic.

    DDRP gives cohort *i* an overwintering requirement of ``m_i`` and starts it
    at zero. This library gives every cohort a shared requirement ``R`` and a
    banked age of ``R - m_i``. Both leave the stage after ``m_i`` degree days,
    which is what makes the two the same model written twice.
    """
    ladder = _multi_cohort_ladder()
    rows = _cohort_rows("LBAM")
    cohorts = gddkit.CohortSet.from_distribution(
        stage_params=ladder,
        stage="OWlarvae",
        quantity="emergence_time",
        shape=rows[0]["shape"],
        mean=rows[0]["distro_mean"],
        variance=rows[0]["distro_var"],
        bounds=(rows[0]["xdist1"], rows[0]["xdist2"]),
        count=rows[0]["ncohort"],
        keep=0.99,
    )

    first_boundary = ladder.boundaries[0]
    still_needed = [first_boundary - offset for offset in cohorts.offsets]
    published = [row["ow_stage_dd"] for row in rows]

    np.testing.assert_allclose(
        still_needed, published, atol=PRINTED_HALF_UNIT + _grid_step(rows[0]), rtol=0
    )


def test_every_cohort_leaves_the_overwintering_stage_at_its_published_requirement() -> None:
    """One call to ``crossings``, seven rows, each checked against a published number.

    DDRP's table says cohort *i* needs ``m_i`` degree days to finish the
    overwintering stage. So on the cumulative curve, that cohort's first
    boundary is crossed on the first day the running total reaches ``m_i`` --
    a day found here by searching the total for the published value, which
    involves the ladder and the cohort offsets not at all.

    **This is the multi-cohort path, not seven single-cohort runs.** The
    function answers for every cohort in one call, rows in the order of the
    cohort set, and the rows have to differ: a version that answered for the
    first cohort and repeated it would give seven identical days and fail on
    six of them.
    """
    xarray = pytest.importorskip("xarray")
    attrs = {"units": "degC", "day_definition": "local midnight"}
    tmin = xarray.DataArray(TMIN_C, dims=("time",), coords={"time": DATES}, attrs=attrs)
    tmax = xarray.DataArray(TMAX_C, dims=("time",), coords={"time": DATES}, attrs=attrs)

    params = accumulation()
    ladder = _multi_cohort_ladder()
    rows = _cohort_rows("LBAM")
    cohorts = gddkit.CohortSet.from_distribution(
        stage_params=ladder,
        stage="OWlarvae",
        quantity="emergence_time",
        shape=rows[0]["shape"],
        mean=rows[0]["distro_mean"],
        variance=rows[0]["distro_var"],
        bounds=(rows[0]["xdist1"], rows[0]["xdist2"]),
        count=rows[0]["ncohort"],
        keep=0.99,
    )

    daily = gddkit.daily_gdd(tmin, tmax, accumulation=params, carry_attrs=[])
    cumulative = gddkit.accumulate(
        daily, accumulation=params, start=gddkit.FIRST_DAY, carry_attrs=[]
    )
    total = cumulative.values

    got = gddkit.crossings(cumulative, stage_params=ladder, cohorts=cohorts, carry_attrs=[])
    assert got.dims == ("cohort", "boundary")
    assert got.shape == (len(rows), len(ladder.boundaries))

    # The day the running total first reaches each published requirement, found
    # without reference to the ladder, the offsets, or gddkit's own answer.
    expected = [int(np.argmax(total >= row["ow_stage_dd"])) for row in rows]

    np.testing.assert_array_equal(got.values[:, 0], expected)
    assert len(set(expected)) > 1, "the cohorts must not all leave on the same day"


# ===========================================================================
# 5. One published DDRP total, on the real PRISM grid DDRP runs on.
# ===========================================================================
#
# Everything above checks parameters and cohorts. This checks a number DDRP
# published for a place and a season: 823 Celsius degree days at Salinas,
# California, between 18 October 2019 and 15 March 2020. The weather is the 4 km
# PRISM grid DDRP itself uses, fetched once with the sibling package and saved as
# a fixture -- gddkit never fetches, and a test that reached the network would not
# be repeatable either. Provenance, the PRISM terms of use that allow the extract
# to be checked in, and the full sensitivity table are in
# data/prism_salinas_2019_2020.md.

SALINAS_PUBLISHED_DDC = 823.0
SALINAS_START, SALINAS_END = "2019-10-18", "2020-03-15"


def _salinas_cells() -> dict[tuple[int, int], tuple[np.ndarray, np.ndarray]]:
    """The nine cells, each as its own pair of series, in date order."""
    grouped: dict[tuple[int, int], list[dict[str, str]]] = {}
    for row in read_csv("prism_salinas_2019_2020.csv"):
        grouped.setdefault((int(row["offset_y"]), int(row["offset_x"])), []).append(row)
    out = {}
    for key, rows in grouped.items():
        rows.sort(key=lambda r: r["date"])
        assert rows[0]["date"] == SALINAS_START and rows[-1]["date"] == SALINAS_END
        out[key] = (
            np.array([float(r["tmin"]) for r in rows]),
            np.array([float(r["tmax"]) for r in rows]),
        )
    return out


def _accumulated(tmin: np.ndarray, tmax: np.ndarray, params: gddkit.AccumulationParams) -> float:
    """The window total, through the public surface, on plain arrays.

    Plain rather than labelled because the fixture is a CSV; the labelled path is
    what test_prism_contract.py exercises, on the envelope a fetch really
    delivers. Accumulation warns that it cannot check a time axis it has no dates
    for, which is correct and is what the fixture's own date check above covers.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", gddkit.UncheckedTimeAxisWarning)
        daily = gddkit.daily_gdd(tmin, tmax, accumulation=params)
        cumulative = gddkit.accumulate(daily, accumulation=params, start=gddkit.FIRST_DAY)
    return float(cumulative[-1])


def test_the_published_total_lies_inside_the_cells_the_study_could_have_used() -> None:
    """The check with no free parameter in it.

    DDRP's paper identifies the Salinas cell only as a triangle on a map, so
    which of the neighbouring cells it used cannot be read. What can be said is
    that the published 823 falls inside the range this library produces across
    the cell and its eight neighbours -- which it would not if the arithmetic
    were wrong by a few per cent, since that range is 60 degree days wide on a
    total of 800.
    """
    params = accumulation()
    totals = {key: _accumulated(*series, params) for key, series in _salinas_cells().items()}

    assert len(totals) == 9
    assert min(totals.values()) < SALINAS_PUBLISHED_DDC < max(totals.values())


def test_the_salinas_cell_reproduces_the_published_total() -> None:
    """819.0 against DDRP's published 823 -- four degree days, half a per cent.

    **The bound is derived, not chosen.** It is the spread across the nine cells
    the study could have used, because not knowing which cell DDRP took is the
    dominant uncertainty here and there is no honest way to make the tolerance
    smaller than it. The measured difference is fifteen times smaller than the
    bound, and the note beside the fixture records it as a number rather than
    leaving it inside a tolerance.

    What could account for four degree days: the cell, the PRISM release (these
    grids were re-released in December 2024, and the published figure predates
    that), and the rounding of 823 to a whole number. No attempt was made to
    close it -- with nine cells to choose from, closing it would be a curve fit.
    """
    cells = _salinas_cells()
    params = accumulation()
    totals = {key: _accumulated(*series, params) for key, series in cells.items()}
    spread = max(totals.values()) - min(totals.values())

    here = totals[(0, 0)]

    assert abs(here - SALINAS_PUBLISHED_DDC) < spread
    assert abs(here - SALINAS_PUBLISHED_DDC) / SALINAS_PUBLISHED_DDC < 0.01


@pytest.mark.parametrize(
    ("what", "chosen", "alternative"),
    [
        # The parameter file says 7.2; the paper's text prints 7.1. 45 degF is
        # 7.222 degC, so 7.1 looked like a rounding of the Fahrenheit value --
        # and the accumulation says so.
        ("base temperature", {"base_temp": 7.2}, {"base_temp": 7.1}),
        # calctype "triangle" against DDRP's only other option.
        ("method", {"method": "single_triangle"}, {"method": "average"}),
    ],
)
def test_the_parameter_ddrp_names_beats_the_alternative(
    what: str, chosen: dict[str, Any], alternative: dict[str, Any]
) -> None:
    """Each choice was fixed by reading DDRP, and the published total agrees with it.

    This discriminates rather than measures: it says the published number is
    consistent with the parameters DDRP's own files name and not with the
    plausible alternative beside each one. That is worth asserting because both
    alternatives are live -- one is printed in DDRP's own paper, and the other is
    the method four of its twenty shipped models use.
    """
    tmin, tmax = _salinas_cells()[(0, 0)]

    ours = abs(_accumulated(tmin, tmax, accumulation(**chosen)) - SALINAS_PUBLISHED_DDC)
    theirs = abs(_accumulated(tmin, tmax, accumulation(**alternative)) - SALINAS_PUBLISHED_DDC)

    assert ours < theirs, f"{what}: the value DDRP names should be the closer one"


def test_both_endpoint_days_are_counted() -> None:
    """ "Between 10/18 and 3/15" turns out to include both, and this is how we know.

    The table states the window and not the convention, so all four readings were
    computed. Counting both endpoints -- 150 days -- is the closest by ten degree
    days, and it is also the reading that makes the window a whole number of
    days. Recorded because a reader reproducing this will otherwise have to guess.
    """
    tmin, tmax = _salinas_cells()[(0, 0)]
    params = accumulation()
    assert len(tmin) == 150

    both = abs(_accumulated(tmin, tmax, params) - SALINAS_PUBLISHED_DDC)
    for sl in (slice(1, None), slice(None, -1), slice(1, -1)):
        trimmed = abs(_accumulated(tmin[sl], tmax[sl], params) - SALINAS_PUBLISHED_DDC)
        assert both < trimmed


def test_the_fixture_is_read_from_disk_rather_than_written_here() -> None:
    """A cheap guard: the published tables must stay in the CSV.

    Somebody tidying this file could inline the numbers, and the provenance note
    beside the data is what makes them checkable.
    """
    data = Path(__file__).parent / "data"
    with (data / "ddrp_cohort_tables.csv").open(newline="", encoding="utf-8") as handle:
        assert len(list(csv.DictReader(handle))) == 35


# ===========================================================================
# 6. A published predicted DATE, on the grid DDRP runs on.
# ===========================================================================
#
# Everything above this line checks parameters, cohorts, or an accumulated
# total. This is the first thing here that runs seven cohorts through the ladder
# to an interior event and compares the day against one DDRP published.
#
# **The cell is fixed by the fixture, not chosen by the answer.** The centre
# cell is the 4 km cell containing Salinas town centre, picked before anything
# was run and recorded as offset (0, 0). The eight neighbours are computed only
# to report how wide the ambiguity is; no test may select among them, because
# picking the cell that agrees is the same fault as picking the base temperature
# that agrees.
#
# **Which across-cohort reduction is decided by two years, not by one.** DDRP
# writes both a weighted mean and a minimum, and the 2020 paper never says which
# its table reports. One year would let either be argued for. Two years separate
# them: the weighted mean lands +1 and +3 days, the minimum -16 and -14.

SPRING_FIXTURE = "prism_salinas_spring_2019_2020.csv"

#: DDRP's `adultEventDD`: egg laying is 22 degree days into the adult stage, so
#: a cohort needing `m` to finish overwintering lays at `m + 128 + 22`.
EGG_LAYING_BEYOND_OVERWINTERING = 128.0 + 22.0

#: 2020 paper, S2 Table, the two Salinas rows. Model output, not observation.
PUBLISHED_EGG_LAYING = {
    2019: np.datetime64("2019-03-23"),
    2020: np.datetime64("2020-03-15"),
}


def _spring_cell(offset_y: int, offset_x: int, year: int):
    rows = [
        row
        for row in read_csv(SPRING_FIXTURE)
        if int(row["offset_y"]) == offset_y
        and int(row["offset_x"]) == offset_x
        and row["date"].startswith(str(year))
    ]
    rows.sort(key=lambda row: row["date"])
    dates = np.array([np.datetime64(row["date"]) for row in rows])
    tmin = np.array([float(row["tmin"]) for row in rows])
    tmax = np.array([float(row["tmax"]) for row in rows])
    return dates, tmin, tmax


def _laying_days(offset_y: int, offset_x: int, year: int) -> list[np.datetime64]:
    """The day each cohort first reaches its own egg-laying target."""
    dates, tmin, tmax = _spring_cell(offset_y, offset_x, year)
    total = np.cumsum(np.asarray(gddkit.daily_gdd(tmin, tmax, accumulation=accumulation())))
    days = []
    for row in _cohort_rows("LBAM"):
        target = row["ow_stage_dd"] + EGG_LAYING_BEYOND_OVERWINTERING
        assert total[-1] >= target, (
            f"cohort needing {row['ow_stage_dd']} does not lay before the fixture ends"
        )
        days.append(dates[int(np.argmax(total >= target))])
    return days


def _weighted_average(days: list[np.datetime64], year: int) -> np.datetime64:
    """DDRP's `weighted.mean(PEM_r, relpopsize)`, on this library's crossing days."""
    weights = np.array([row["relpopsize"] for row in _cohort_rows("LBAM")], dtype=float)
    origin = np.datetime64(f"{year}-01-01")
    offsets = np.array([(day - origin) / np.timedelta64(1, "D") for day in days], dtype=float)
    mean = float((offsets * weights).sum() / weights.sum())
    return origin + np.timedelta64(int(round(mean)), "D")


def _days_from_published(value: np.datetime64, year: int) -> int:
    return int((value - PUBLISHED_EGG_LAYING[year]) / np.timedelta64(1, "D"))


def _neighbourhood_spread(year: int) -> int:
    """How many days the answer moves across the nine candidate cells.

    Measured, not chosen. The paper identifies its cell only as a marker on a
    map, so this is the width of what the comparison cannot resolve.
    """
    averages = [
        _weighted_average(_laying_days(dy, dx, year), year)
        for dy in (1, 0, -1)
        for dx in (-1, 0, 1)
    ]
    offsets = [int((value - min(averages)) / np.timedelta64(1, "D")) for value in averages]
    return max(offsets)


@pytest.mark.parametrize("year", [2019, 2020])
def test_the_weighted_average_reproduces_the_published_egg_laying_date(year: int) -> None:
    """On the town-centre cell, which the fixture names and this test does not choose.

    The bound is the spread across the nine candidate cells -- the width of the
    ambiguity the paper leaves -- rather than a number picked to pass. It is a
    weak bound, and the sharp claim is the one below it.
    """
    got = _weighted_average(_laying_days(0, 0, year), year)
    difference = abs(_days_from_published(got, year))
    spread = _neighbourhood_spread(year)
    assert difference <= spread, (
        f"{year}: the weighted average is {got}, {difference} days from DDRP's published "
        f"{PUBLISHED_EGG_LAYING[year]}, which is outside the {spread}-day spread across the "
        f"nine cells the paper could have used"
    )


@pytest.mark.parametrize("year", [2019, 2020])
def test_the_weighted_average_beats_the_earliest_cohort_by_over_a_week(year: int) -> None:
    """**The claim that decides the reduction, and it involves no cell choice.**

    DDRP saves both reductions and the 2020 paper does not say which its table
    reports. If the answer were the earliest cohort, this library would look a
    fortnight wrong; it is the weighted mean, and the margin is large enough
    that no tolerance is being tuned. Asserted in both years, because one year
    would be a coincidence and two are a pattern.
    """
    days = _laying_days(0, 0, year)
    average = abs(_days_from_published(_weighted_average(days, year), year))
    earliest = abs(_days_from_published(min(days), year))
    assert earliest - average > 7, (
        f"{year}: weighted average is {average} days out and the earliest cohort is "
        f"{earliest}; the gap between them is what identifies which reduction DDRP "
        f"published, and it has narrowed to {earliest - average} days"
    )


@pytest.mark.parametrize("year", [2019, 2020])
def test_the_cohorts_lay_in_the_order_their_requirements_imply(year: int) -> None:
    """A cohort needing more heat cannot lay earlier. Cheap, and it would catch a
    cohort axis that returned rows in the wrong order -- which is the bug this
    branch's sibling fixed in `crossings`."""
    days = _laying_days(0, 0, year)
    assert days == sorted(days)
    assert len(set(days)) > 1, "the cohorts must not all lay on the same day"


def test_the_two_years_do_not_disagree_about_which_reduction_is_published() -> None:
    """Stated once, across both years, because a reduction identified from a
    single year is a number that happened to match."""
    for year in (2019, 2020):
        days = _laying_days(0, 0, year)
        assert abs(_days_from_published(_weighted_average(days, year), year)) < abs(
            _days_from_published(min(days), year)
        )


def test_the_two_salinas_fixtures_agree_wherever_they_overlap() -> None:
    """The spring windows and the winter window share 675 (date, cell) pairs.

    **This is what makes the date comparison above trustworthy**, and it was
    added because a mutation survived without it: warming the spring fixture by
    a whole degree still passed, since the tolerance there is the spread across
    the nine cells and a uniform shift moves the answer and the spread together.
    A bound derived from the data under test cannot detect a change to all of it.
    This can, because the winter fixture was extracted separately, from a
    differently-cropped download, months of dates apart.

    It also caught a real defect. The two files disagreed by up to 2.277 degC
    because they used opposite signs for ``offset_y`` -- the winter fixture
    counts rows southward, as a raster does, and the spring one was written
    counting northward. The centre cell and every x offset agreed, so nothing
    else here would have noticed, and a later reader comparing neighbours across
    the two files would have got a silently wrong cell.
    """

    def indexed(name: str) -> dict[tuple[str, int, int], tuple[float, float]]:
        return {
            (row["date"], int(row["offset_y"]), int(row["offset_x"])): (
                float(row["tmin"]),
                float(row["tmax"]),
            )
            for row in read_csv(name)
        }

    winter = indexed("prism_salinas_2019_2020.csv")

    # Through `_spring_cell`, the same reader the date comparison uses, so that a
    # fault in the reading is caught here and not only a fault in the file.
    spring: dict[tuple[str, int, int], tuple[float, float]] = {}
    for offset_y in (-1, 0, 1):
        for offset_x in (-1, 0, 1):
            for year in (2019, 2020):
                dates, tmin, tmax = _spring_cell(offset_y, offset_x, year)
                for day, low, high in zip(dates, tmin, tmax, strict=True):
                    spring[(str(day), offset_y, offset_x)] = (float(low), float(high))

    shared = set(winter) & set(spring)
    assert len(shared) == 675, (
        "the two fixtures should share the 2020 days from 1 January to 15 March "
        "across all nine cells; if this count moves, one of them was re-extracted "
        "and the agreement below is no longer checking what it thinks"
    )
    for key in shared:
        assert winter[key] == pytest.approx(spring[key], abs=1e-6), (
            f"the two fixtures disagree at {key}: {winter[key]} against {spring[key]}"
        )


def test_this_comparison_cannot_tell_weighted_from_unweighted_cohorts() -> None:
    """Recorded as a limitation rather than left for somebody to discover.

    A mutation that replaced the published population shares with equal weights
    survived every test above. It is not a gap in the assertions: light brown
    apple moth's distribution is close to symmetric about its middle cohort, so
    the weighted and unweighted means land within a day of each other and no
    comparison against a date printed to the day can separate them.

    The weights are checked, properly and elsewhere, against DDRP's own
    published population shares -- five species, both distribution shapes. This
    test exists so that the next person to read the date comparison knows it is
    not where weighting is established, and does not add a tolerance here in the
    belief that it is.
    """
    days = _laying_days(0, 0, 2020)
    weights = np.array([row["relpopsize"] for row in _cohort_rows("LBAM")], dtype=float)
    origin = np.datetime64("2020-01-01")
    offsets = np.array([(day - origin) / np.timedelta64(1, "D") for day in days], dtype=float)

    weighted = float((offsets * weights).sum() / weights.sum())
    unweighted = float(offsets.mean())
    assert abs(weighted - unweighted) < 1.5, (
        "if these ever separate by more than a day, the date comparison becomes able "
        "to discriminate weighting and this note is out of date"
    )

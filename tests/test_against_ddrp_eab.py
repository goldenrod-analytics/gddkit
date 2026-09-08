"""DDRP's emerald ash borer model, translated -- and nothing compared yet.

Every test here runs on the parameter file and the published validation table
alone. **No weather, and no predicted date is checked**, because the grids that
would allow it are still being fetched. What these establish is that the
translation in ``data/ddrp_eab_2026.md`` says what DDRP's own files say, and
that the comparison to come cannot quietly use rows it must not.

The one that matters most is the calibration filter. Twenty-eight of the
eighty-eight published rows are the observations the model's parameters were
fitted to, so reproducing them would test the fit rather than the model -- and
the two years with the most rows are entirely calibration, which is exactly the
mistake a plan sorted by row count would make.
"""

from __future__ import annotations

import collections
import csv
import statistics

import numpy as np
import pytest

xarray = pytest.importorskip("xarray")

import gddkit  # noqa: E402
from conftest import read_csv  # noqa: E402

_PARAMS = {row["field"]: row["value"] for row in read_csv("ddrp_eab_params.csv")}

BASE = float(_PARAMS["lower_developmental_threshold"])  # 12.2 degC
UPPER = float(_PARAMS["upper_developmental_threshold"])  # 36 degC
OW_DEFAULT = float(_PARAMS["OWlarvae_requirement"])  # 100, single-cohort only
PUPA = float(_PARAMS["pupa_requirement"])  # 135
ADULT = float(_PARAMS["adult_requirement"])  # 145
EGG = float(_PARAMS["egg_requirement"])  # 172
LARVA = float(_PARAMS["larva_requirement"])  # 700

EVENT_EGG_LAYING = float(_PARAMS["event_egg_laying_into_adult"])  # 72
EVENT_ADULT_EMERGENCE = float(_PARAMS["event_adult_emergence_into_pupa"])  # 135
EVENT_EGG_HATCH = float(_PARAMS["event_egg_hatch_into_egg"])  # 172
EVENT_J_LARVAL = float(_PARAMS["event_J_larval_development_into_larva"])  # 700
EVENT_OW_FRACTION = float(_PARAMS["event_pupal_development_fraction_of_OWlarvae"])  # 1.0

#: The distribution's upper bound stands in for the overwintering requirement,
#: because DDRP replaces that requirement per cohort and this library will not
#: mutate one. Any value at or above the largest cohort requirement gives the
#: same days; this one is published.
OW_CANONICAL = float(_PARAMS["xdist2"])  # 350

STAGE_NAMES = ("OWlarvae", "pupa", "adult", "egg", "larva", "second_generation")


def accumulation() -> gddkit.AccumulationParams:
    return gddkit.AccumulationParams(
        base_temp=BASE, upper_temp=UPPER, method="single_triangle", cutoff="horizontal"
    )


def ladder(events: tuple = ()) -> gddkit.StageParams:
    return gddkit.StageParams.derived_from(
        accumulation(),
        stage_requirements=(OW_CANONICAL, PUPA, ADULT, EGG, LARVA),
        stage_names=STAGE_NAMES,
        events=events,
    )


def cohort_rows() -> list[dict]:
    return [row for row in read_csv("ddrp_cohort_tables.csv") if row["species"] == "EAB2"]


def validation_rows() -> list[dict]:
    return list(read_csv("ddrp_eab_validation.csv"))


# ===========================================================================
# 1. The translation says what DDRP's file says.
# ===========================================================================


def test_the_parameter_file_matches_the_distribution_the_cohort_table_was_built_from() -> None:
    """The cohort fixture's EAB2 rows and this parameter file describe one model.

    That link is what lets this species reuse work already done: those seven
    emergence times and population shares are already checked against DDRP's
    published table, so cohort *construction* needs nothing new here and only
    advancement through the ladder is untested.
    """
    rows = cohort_rows()
    assert rows, "the cohort fixture has no EAB2 rows"
    first = rows[0]
    assert first["shape"] == _PARAMS["distro_shape"]
    assert float(first["distro_mean"]) == float(_PARAMS["distro_mean"])
    assert float(first["distro_var"]) == float(_PARAMS["distro_var"])
    assert float(first["xdist1"]) == float(_PARAMS["xdist1"])
    assert float(first["xdist2"]) == float(_PARAMS["xdist2"])


@pytest.mark.parametrize(
    ("event_value", "stage_requirement", "which"),
    [
        (EVENT_ADULT_EMERGENCE, PUPA, "adult emergence sits at the end of the pupal stage"),
        (EVENT_EGG_HATCH, EGG, "egg hatch sits at the end of the egg stage"),
        (EVENT_J_LARVAL, LARVA, "J-larval development sits at the end of the larval stage"),
    ],
)
def test_four_of_the_five_events_are_stage_boundaries(
    event_value: float, stage_requirement: float, which: str
) -> None:
    """Read off the file rather than asserted from the note.

    Three of them equal their stage's requirement outright, and the fourth is
    the overwintering event at a fraction of 1.0 -- the end of that stage. So
    four of DDRP's five events are boundaries this library already reports, and
    only egg laying is an event in this library's sense.
    """
    assert event_value == stage_requirement, which


def test_the_overwintering_event_is_the_whole_stage() -> None:
    assert EVENT_OW_FRACTION == 1.0, (
        "OWEventP is a fraction of the overwintering stage; 1.0 makes it that stage's boundary"
    )


def test_only_egg_laying_is_an_interior_event() -> None:
    assert EVENT_EGG_LAYING < ADULT, (
        f"egg laying at {EVENT_EGG_LAYING} into an adult stage requiring {ADULT} is the one "
        f"event that lands inside a stage rather than on its boundary"
    )


def test_the_cumulative_target_of_every_published_event_is_what_the_note_records() -> None:
    """Computed from the parameter file, compared against the table in the note.

    A cohort whose overwintering requirement is ``m`` reaches each event at
    ``m`` plus the stages between. If the note and the file ever disagree, this
    is where it shows.
    """
    beyond_overwintering = {
        "first pupation": 0.0,
        "adult emergence": PUPA,
        "egg laying": PUPA + EVENT_EGG_LAYING,
        "egg hatch": PUPA + ADULT + EGG,
        "J-larval development": PUPA + ADULT + EGG + LARVA,
    }
    assert beyond_overwintering == {
        "first pupation": 0.0,
        "adult emergence": 135.0,
        "egg laying": 207.0,
        "egg hatch": 452.0,
        "J-larval development": 1152.0,
    }


# ===========================================================================
# 2. The ladder refuses what it should, and accepts what it should.
# ===========================================================================


@pytest.mark.parametrize(
    ("name", "stage", "degree_days"),
    [
        ("adult_emergence", "pupa", EVENT_ADULT_EMERGENCE),
        ("egg_hatch", "egg", EVENT_EGG_HATCH),
        ("J_larval_development", "larva", EVENT_J_LARVAL),
    ],
)
def test_an_event_on_a_stage_boundary_is_refused(name: str, stage: str, degree_days: float) -> None:
    """And the refusal is right rather than an obstacle to work around.

    DDRP tests its events before advancing a stage, so its event fires on the
    same day as the boundary. `crossings` already reports that day, so nothing
    is lost by refusing to express it twice -- and expressing it twice would put
    the same day on two axes that carry different guarantees.
    """
    with pytest.raises(gddkit.ParameterError) as raised:
        ladder(events=(gddkit.IntoStage(name, stage=stage, degree_days=degree_days),))
    message = str(raised.value)
    assert stage in message and "boundary" in message


def test_the_egg_laying_event_translates_and_lands_where_the_file_puts_it() -> None:
    params = ladder(
        events=(gddkit.IntoStage("egg_laying", stage="adult", degree_days=EVENT_EGG_LAYING),)
    )
    (event,) = params.events
    assert event.stage == "adult"
    assert event.offset == EVENT_EGG_LAYING
    assert params.boundary_before("adult") + event.offset == OW_CANONICAL + PUPA + EVENT_EGG_LAYING


def test_the_ladder_describes_one_generation_because_the_species_has_one() -> None:
    """`obligate_diapause <- 1`. For light brown apple moth the non-cycling ladder
    was a limitation to write down; here it is the whole model."""
    assert _PARAMS["obligate_diapause"] == "1"
    assert len(ladder().stage_requirements) == 5


# ===========================================================================
# 3. Cohorts land on their own published requirements.
# ===========================================================================


def cohort_set() -> gddkit.CohortSet:
    """Each cohort banked forward from the canonical overwintering requirement.

    DDRP replaces the requirement per cohort; this library keeps requirements
    canonical and moves the cohort instead. The two are the same arithmetic --
    offset and boundary move together -- and this is where that is checked.
    """
    rows = cohort_rows()
    total = sum(float(row["relpopsize"]) for row in rows)
    return gddkit.CohortSet(
        tuple(
            gddkit.Cohort(
                stage="OWlarvae",
                banked_age=OW_CANONICAL - float(row["ow_stage_dd"]),
                weight=float(row["relpopsize"]) / total,
            )
            for row in rows
        ),
        stage_params=ladder(),
    )


def test_every_cohort_sits_at_its_own_published_overwintering_requirement() -> None:
    """A cohort needing `m` degree days must finish overwintering when the total
    reaches `m`, whatever this library does internally with offsets."""
    cohorts = cohort_set()
    boundary = ladder().boundaries[0]
    for row, offset in zip(cohort_rows(), cohorts.offsets, strict=True):
        published = float(row["ow_stage_dd"])
        assert boundary - offset == pytest.approx(published), (
            f"a cohort needing {published} finishes overwintering when the total reaches "
            f"{boundary - offset}"
        )


def test_the_cohort_weights_are_the_published_shares_renormalised() -> None:
    """DDRP trims the outer tail and never renormalises, so its shares sum below
    one; this library's weights are proportions of the population being
    modelled. The comparison is against the published shares rescaled by their
    own sum, which is what the light brown apple moth work established."""
    rows = cohort_rows()
    total = sum(float(row["relpopsize"]) for row in rows)
    assert total < 1.0, "DDRP's published shares sum below one"
    for row, weight in zip(rows, cohort_set().weights, strict=True):
        assert weight == pytest.approx(float(row["relpopsize"]) / total, abs=1e-9)


# ===========================================================================
# 4. The published table cannot be used wrongly.
# ===========================================================================


def test_the_calibration_rows_are_marked_and_are_not_validation() -> None:
    """**The most important test in this file.**

    Twenty-eight of the eighty-eight rows are the observations the model was
    fitted to. Reproducing one tests the fit, not the model. The paper's own
    text describes sixty observations, which is the validation count.
    """
    rows = validation_rows()
    assert len(rows) == 88
    usable = [row for row in rows if row["Set"] == "val"]
    assert len(usable) == 60, (
        "the paper describes sixty validation observations; if this number moves, the "
        "Set column has changed meaning and every comparison built on it is suspect"
    )


def test_the_two_richest_years_are_entirely_calibration() -> None:
    """Recorded as a test because it is the trap, not a curiosity: a fetch plan
    sorted by row count would spend an hour on 2011 and 2012 and prove nothing.
    """
    rows = validation_rows()
    for year in ("2011", "2012"):
        present = [row for row in rows if row["Year"] == year]
        assert present, f"no rows at all for {year}"
        assert all(row["Set"] == "cal" for row in present), (
            f"{year} is no longer entirely calibration, so the fetch plan should be revisited"
        )


def test_rows_whose_reduction_the_authors_never_stated_are_marked() -> None:
    """The Methods sentence covers first adult emergence, first pupation, first
    egg hatch and peak adult activity. It says nothing about a peak of
    *emergence*, so those rows carry no reduction and must be excluded rather
    than guessed at."""
    usable = [row for row in validation_rows() if row["Set"] == "val"]
    stated = [row for row in usable if row["reduction_stated_by_authors"] != "not_stated"]
    assert len(stated) == 52
    unstated = [row for row in usable if row["reduction_stated_by_authors"] == "not_stated"]
    assert {row["Event"] for row in unstated} == {"peak adult emerg."}


@pytest.mark.parametrize("reduction", ["earliest", "weighted_average"])
def test_each_stated_reduction_is_one_this_library_can_compute(reduction: str) -> None:
    """Both are reachable from one call to `crossings`, which returns a row per
    cohort and carries the weights alongside. Neither needs a new output."""
    usable = [
        row
        for row in validation_rows()
        if row["Set"] == "val" and row["reduction_stated_by_authors"] == reduction
    ]
    assert usable, f"no validation rows use the {reduction} reduction"


def test_two_validation_rows_are_outside_the_reach_of_prism() -> None:
    """Found by the coordinate check below rather than by reading the table.

    The paper's validation set includes one location in European Russia,
    observed in two years. PRISM covers the United States and nothing else, so
    those two rows cannot be reproduced from the weather this repository can
    obtain -- not because the model disagrees but because the grid stops at the
    border. They are excluded by country, and counted here so that a fixture
    which quietly gained or lost a foreign row would fail rather than shift the
    comparison.
    """
    outside = [
        row
        for row in validation_rows()
        if row["Set"] == "val" and row["Country"] != "United States"
    ]
    assert len(outside) == 2
    assert {row["City"] for row in outside} == {"Moscow"}


def test_eight_published_rows_carry_no_coordinates() -> None:
    """Which removes the very thing that makes this dataset better than Salinas.

    All eight are Michigan sites from 2003 and 2004. Without a coordinate the
    cell cannot be pinned, so those rows inherit exactly the ambiguity the
    Salinas comparison suffers from -- and there the nine candidate cells spanned
    fifteen times the disagreement being measured. A row that cannot name its
    cell cannot carry this comparison.
    """
    blank = [row for row in validation_rows() if not row["Lat"].strip() or not row["Lon"].strip()]
    assert len(blank) == 8
    assert {row["State"] for row in blank} == {"MI"}
    assert {row["Year"] for row in blank} == {"2003", "2004"}


def usable_rows() -> list[dict]:
    """The rows a comparison may actually use, and every reason a row is not one.

    Four filters, four different reasons:

    - ``Set == "val"`` -- the model was fitted to the calibration rows, so
      reproducing one tests the fit.
    - ``Country == "United States"`` -- PRISM stops at the border.
    - a stated reduction -- the authors say how they combined cohorts for some
      events and not others, and guessing is how a comparison becomes a fit.
    - a coordinate -- without one the cell is unpinned, which is the ambiguity
      this species was chosen to avoid.
    """
    return [
        row
        for row in validation_rows()
        if row["Set"] == "val"
        and row["Country"] == "United States"
        and row["reduction_stated_by_authors"] != "not_stated"
        and row["Lat"].strip()
        and row["Lon"].strip()
    ]


def test_the_usable_set_is_what_survives_all_four_filters() -> None:
    """Stated as one number because it is what a comparison will run on, and
    each filter is a separate reason a row cannot carry it. If any of them
    changes this fails, and somebody re-reads the note before trusting a
    result."""
    assert len(validation_rows()) == 88
    assert len(usable_rows()) == 47, (
        "88 published rows, less 28 the model was fitted to, less 2 beyond PRISM's "
        "coverage, less 8 whose across-cohort reduction the authors never stated, "
        "less 3 more that carry no coordinate"
    )


def test_the_years_already_being_fetched_cover_ten_usable_rows() -> None:
    """Small, and that is the point: enough to find a gross error in the ladder
    or the events without four hours of downloading, and pinned to real cells so
    a disagreement cannot be blamed on the cell."""
    reachable = [row for row in usable_rows() if row["Year"] in {"2019", "2020"}]
    assert len(reachable) == 10
    assert {row["State"] for row in reachable} <= {"MI", "WI", "DE", "NC", "OH", "IN", "IL", "PA"}


def test_every_row_prism_can_reach_has_a_coordinate_inside_the_grid() -> None:
    """A sign error in the longitude would quietly select a cell in the Pacific,
    and the answer would look like a modelling failure rather than a parsing
    one."""
    for row in usable_rows():
        latitude, longitude = float(row["Lat"]), float(row["Lon"])
        assert 24.0 <= latitude <= 50.0, f"{row['City']}: latitude {latitude}"
        assert -95.0 <= longitude <= -66.0, f"{row['City']}: longitude {longitude}"


def test_every_usable_row_carries_a_published_prediction_to_reproduce() -> None:
    for row in validation_rows():
        if row["Set"] != "val":
            continue
        assert row["DOYpred"].strip(), f"{row['City']} {row['Year']} has no predicted day"
        assert 1 <= int(row["DOYpred"]) <= 366


def test_the_fixture_is_read_from_disk_rather_than_written_here() -> None:
    """The published numbers live beside their provenance note. A test that
    inlined them would drift from the source without anything noticing."""
    with (__import__("pathlib").Path(__file__).parent / "data" / "ddrp_eab_validation.csv").open(
        encoding="utf-8"
    ) as handle:
        assert len(list(csv.DictReader(handle))) == 88


# ===========================================================================
# 5. Published predicted dates, on pinned cells.
# ===========================================================================
#
# Everything above runs on the parameter file and the published table. This runs
# seven cohorts through the ladder at seven real sites and compares the day
# against the day DDRP published.
#
# **This is the comparison the Salinas work could not make cleanly.** There the
# paper marked its cell on a map, so nine remained candidates and they spanned
# fifteen times the disagreement being measured. Here every row carries
# coordinates to three decimals, so the cell is pinned and the neighbourhood
# spread is a day or two rather than a fortnight.

SITE_FIXTURE = "prism_eab_sites_2019_2020.csv"
CELL_FIXTURE = "prism_eab_cells_2019_2020.csv"


def _cell_table() -> list[dict]:
    """Which real 4 km cell each short site code and offset refers to.

    Split out because the coordinates are a property of the site and the
    offset, not of the day, and repeating them on eleven thousand rows put
    the weather fixture over the repository's large-file guard.
    """
    return list(read_csv(CELL_FIXTURE))


def _site_code(row: dict) -> str:
    """The short code the weather fixture uses for this row's site-year."""
    wanted = f"{row['State']}_{row['City'].replace(' ', '_')}_{row['Year']}"
    for entry in _cell_table():
        if entry["site_id"] == wanted:
            return entry["site"]
    raise AssertionError(f"no weather for {wanted}")


#: Degree days beyond a cohort's own overwintering requirement, by DDRP's own
#: PEM code. Read off `EAB.params`; the arithmetic is asserted further up.
BEYOND_OVERWINTERING = {
    "l0": 0.0,  # first pupation -- the end of the overwintering stage
    "p0": PUPA,  # adult emergence -- the end of the pupal stage
    "a0": PUPA + EVENT_EGG_LAYING,  # egg laying, inside the adult stage
}


def reachable_rows() -> list[dict]:
    """The usable rows whose weather is in the fixture."""
    return [row for row in usable_rows() if row["Year"] in {"2019", "2020"}]


def _site_id(row: dict) -> str:
    return f"{row['State']}_{row['City'].replace(' ', '_')}_{row['Year']}"


def _site_weather(site: str, offset_y: int, offset_x: int):
    picked = [
        row
        for row in read_csv(SITE_FIXTURE)
        if row["site"] == site
        and int(row["offset_y"]) == offset_y
        and int(row["offset_x"]) == offset_x
    ]
    picked.sort(key=lambda row: row["date"])
    dates = np.array([np.datetime64(row["date"]) for row in picked])
    tmin = np.array([float(row["tmin"]) for row in picked])
    tmax = np.array([float(row["tmax"]) for row in picked])
    return dates, tmin, tmax


def _cohort_offsets(row: dict, offset_y: int = 0, offset_x: int = 0) -> np.ndarray:
    """Days from 1 January on which each cohort reaches this row's event."""
    dates, tmin, tmax = _site_weather(_site_code(row), offset_y, offset_x)
    total = np.cumsum(np.asarray(gddkit.daily_gdd(tmin, tmax, accumulation=accumulation())))
    origin = np.datetime64(f"{row['Year']}-01-01")
    beyond = BEYOND_OVERWINTERING[row["PEM"]]
    days = []
    for cohort in cohort_rows():
        target = float(cohort["ow_stage_dd"]) + beyond
        assert total[-1] >= target, (
            f"{_site_id(row)}: the fixture ends before a cohort reaches {target:g} degree days"
        )
        days.append(
            float((dates[int(np.argmax(total >= target))] - origin) / np.timedelta64(1, "D"))
        )
    return np.array(days)


def _reduce(offsets: np.ndarray, how: str) -> int:
    """DDRP's two across-cohort reductions, as a day of year.

    `earliest` is `min(PEM_r)` and `weighted_average` is
    `weighted.mean(PEM_r, relpopsize)`. Day of year counts from one.
    """
    if how == "earliest":
        return int(round(float(offsets.min()))) + 1
    weights = np.array([row["relpopsize"] for row in cohort_rows()], dtype=float)
    return int(round(float((offsets * weights).sum() / weights.sum()))) + 1


def _predicted(row: dict, offset_y: int = 0, offset_x: int = 0) -> int:
    return _reduce(_cohort_offsets(row, offset_y, offset_x), row["reduction_stated_by_authors"])


def _identify(row: dict) -> str:
    return f"{row['City']} {row['Year']} {row['Event']}"


def test_the_fixture_covers_every_reachable_row() -> None:
    sites = {row["site"] for row in read_csv(SITE_FIXTURE)}
    assert len(reachable_rows()) == 10
    for row in reachable_rows():
        assert _site_code(row) in sites, f"no weather for {_identify(row)}"


@pytest.mark.parametrize("row", reachable_rows(), ids=_identify)
def test_each_published_prediction_reproduces_within_a_day(row: dict) -> None:
    """**The strongest claim in this repository.**

    Seven cohorts, a ladder, an interior event for three of the rows, the
    reduction the authors stated, and the 4 km cell their coordinates name. The
    bound is one day because that is what the data shows, on all ten rows -- not
    a tolerance widened until it passed. A crossing is recorded on a day
    boundary, so a sub-day difference in when the total is tested is worth
    exactly this much and no more.
    """
    published = int(row["DOYpred"])
    ours = _predicted(row)
    assert abs(ours - published) <= 1, (
        f"{_identify(row)}: DDRP predicts day {published}, this library gives {ours}"
    )


@pytest.mark.parametrize("row", reachable_rows(), ids=_identify)
def test_the_reduction_the_authors_stated_beats_the_other_one(row: dict) -> None:
    """The claim that shows the agreement is not luck.

    DDRP saves both a weighted mean and a minimum. Using the wrong one is 6 to
    24 days out on these rows, so a comparison that happened to agree under
    either would tell us nothing -- and this one does not.
    """
    published = int(row["DOYpred"])
    offsets = _cohort_offsets(row)
    stated = row["reduction_stated_by_authors"]
    other = "weighted_average" if stated == "earliest" else "earliest"
    ours = abs(_reduce(offsets, stated) - published)
    theirs = abs(_reduce(offsets, other) - published)
    assert theirs - ours > 5, (
        f"{_identify(row)}: the stated reduction is {ours} days out and the other is "
        f"{theirs}; the gap between them is what makes the agreement meaningful"
    )


def test_both_stated_reductions_are_exercised() -> None:
    """Seven rows use the earliest cohort and three the weighted mean. A fixture
    that lost one kind would still pass every test above while checking half of
    what it claims."""
    used = collections.Counter(row["reduction_stated_by_authors"] for row in reachable_rows())
    assert used["earliest"] == 7
    assert used["weighted_average"] == 3


def test_all_three_event_kinds_are_exercised() -> None:
    """A stage boundary at the end of overwintering, a boundary two stages
    later, and an event *inside* the adult stage. The last is the one that
    exercises `event_crossings` arithmetic rather than `crossings`."""
    assert {row["PEM"] for row in reachable_rows()} == {"l0", "p0", "a0"}


def test_pinned_coordinates_make_the_cell_almost_irrelevant() -> None:
    """The contrast with Salinas, asserted rather than described.

    There the answer moved 7 to 10 days across the nine candidate cells, because
    the paper named no coordinate. Here it moves a day or two, because it does --
    which is why these rows can say something about the library that the Salinas
    rows cannot.
    """
    spreads = []
    for row in reachable_rows():
        got = [_predicted(row, dy, dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1)]
        spreads.append(max(got) - min(got))
    assert max(spreads) <= 7
    assert statistics.median(spreads) <= 2, (
        f"the median spread across nine cells is {statistics.median(spreads)} days; if this "
        f"grows, the cell is doing more of the work than the coordinates should allow"
    )


def test_the_two_lansing_rows_are_the_same_cell_and_agree() -> None:
    """The published table lists Lansing twice, 0.003 degrees apart, which is
    well inside one 4 km cell. DDRP gives both the same day; so must we. It is a
    free consistency check on both sides, and it would catch a fixture that
    silently mapped the two to different cells."""
    for event in ("first adult emerg.", "peak adult activity"):
        pair = [
            row for row in reachable_rows() if row["City"] == "Lansing" and row["Event"] == event
        ]
        assert len(pair) == 2, f"expected two Lansing rows for {event}"
        assert pair[0]["DOYpred"] == pair[1]["DOYpred"], "DDRP gives them the same day"
        assert _predicted(pair[0]) == _predicted(pair[1])


def test_the_centre_cell_is_the_one_the_published_coordinates_name() -> None:
    """Asserted directly, because the comparison cannot check it indirectly.

    A mutation that ran the whole comparison on a neighbouring cell survives
    every test above -- and that is the finding rather than a gap: with the cell
    pinned to a coordinate, the neighbours agree to within a day, which is
    exactly why these rows are worth more than the Salinas ones. It does mean
    nothing above would notice a fixture built at the wrong place, so this looks
    at the coordinates themselves.
    """
    half = 1.0 / 48.0  # half a 4 km cell
    for row in reachable_rows():
        centre = [
            entry
            for entry in _cell_table()
            if entry["site"] == _site_code(row)
            and int(entry["offset_y"]) == 0
            and int(entry["offset_x"]) == 0
        ]
        assert centre, f"no centre cell for {_identify(row)}"
        assert abs(float(centre[0]["lat"]) - float(row["Lat"])) <= half, (
            f"{_identify(row)}: the fixture's centre cell is at latitude "
            f"{centre[0]['lat']}, more than half a cell from the published {row['Lat']}"
        )
        assert abs(float(centre[0]["lon"]) - float(row["Lon"])) <= half, (
            f"{_identify(row)}: the fixture's centre cell is at longitude "
            f"{centre[0]['lon']}, more than half a cell from the published {row['Lon']}"
        )


# ===========================================================================
# 6. Every usable published prediction, across eight years.
# ===========================================================================
#
# Section 5 checks ten rows from two adjacent years at seven sites. This checks
# all forty-seven, across eight years, four event kinds and about twenty sites.
#
# **It is here because the smaller sample misled once.** On those ten rows every
# difference was +0 or +1, which read as a fixed sub-day offset. Over forty-seven
# the mode is zero, one row is early and one is two days late -- so it is
# rounding either side of a day boundary rather than a constant, and three of the
# original ten happened to come from the single year with the highest median.
#
# The fixture holds **only the cell each row's coordinates name**. Cell
# sensitivity is measured in section 5, on nine cells across four states; adding
# neighbours for twenty-seven more sites would repeat that claim rather than
# strengthen it, and would put the file over the repository's size guard.

ALL_FIXTURE = "prism_eab_sites_all.csv"
ALL_CELLS = "prism_eab_cells_all.csv"

#: Degree days past a cohort's own overwintering requirement, by DDRP's PEM code.
#: The two beyond section 5's three appear only in the wider sample.
BEYOND_ALL = {
    "l0": 0.0,  # first pupation -- the end of the overwintering stage
    "p0": PUPA,  # adult emergence -- the end of the pupal stage
    "a0": PUPA + EVENT_EGG_LAYING,  # egg laying, inside the adult stage
    "e1": PUPA + ADULT + EGG,  # egg hatch -- the end of the egg stage
    "l1": PUPA + ADULT + EGG + LARVA,  # J-larval development -- end of the larval stage
}


def _all_cells() -> dict[str, str]:
    """Site name to the short code the weather fixture uses."""
    return {entry["site_id"]: entry["site"] for entry in read_csv(ALL_CELLS)}


def _all_series() -> dict[str, list[dict]]:
    series: dict[str, list[dict]] = {}
    for row in read_csv(ALL_FIXTURE):
        series.setdefault(row["site"], []).append(row)
    for entries in series.values():
        entries.sort(key=lambda row: row["date"])
    return series


def _predicted_day(row: dict, how: str | None = None) -> int:
    """The day of year this library gives for one published row.

    `how` overrides the reduction, which the discrimination test needs and
    nothing else should use.
    """
    entries = _all_series()[_all_cells()[_site_id(row)]]
    dates = np.array([np.datetime64(entry["date"]) for entry in entries])
    total = np.cumsum(
        np.asarray(
            gddkit.daily_gdd(
                np.array([float(entry["tmin"]) for entry in entries]),
                np.array([float(entry["tmax"]) for entry in entries]),
                accumulation=accumulation(),
            )
        )
    )
    origin = np.datetime64(f"{row['Year']}-01-01")
    beyond = BEYOND_ALL[row["PEM"]]
    offsets = []
    for cohort in cohort_rows():
        target = float(cohort["ow_stage_dd"]) + beyond
        assert total[-1] >= target, (
            f"{_identify(row)}: the fixture ends before a cohort reaches {target:g} degree days"
        )
        offsets.append(
            float((dates[int(np.argmax(total >= target))] - origin) / np.timedelta64(1, "D"))
        )
    return _reduce(np.array(offsets), how or row["reduction_stated_by_authors"])


def _difference(row: dict) -> int:
    return _predicted_day(row) - int(row["DOYpred"])


def test_the_wider_fixture_covers_every_usable_row() -> None:
    known = _all_cells()
    assert len(usable_rows()) == 47
    for row in usable_rows():
        assert _site_id(row) in known, f"no weather for {_identify(row)}"


@pytest.mark.parametrize("row", usable_rows(), ids=_identify)
def test_every_published_prediction_reproduces_within_two_days(row: dict) -> None:
    """Two days because that is the widest the forty-seven show, and one row
    shows it. Not a tolerance widened until it passed: forty-six are within one
    and twenty-eight are exact."""
    difference = _difference(row)
    assert abs(difference) <= 2, (
        f"{_identify(row)}: DDRP predicts day {row['DOYpred']}, this library gives "
        f"{_predicted_day(row)}"
    )


def test_the_differences_are_centred_on_zero_rather_than_offset() -> None:
    """**The claim the ten-row sample could not make, and got wrong.**

    There every difference was +0 or +1, which reads as a fixed convention. Over
    forty-seven the median is zero, one row is a day early and one two days late
    -- rounding either side of a day boundary, which is what a crossing recorded
    on a whole day looks like when it happens partway through one.
    """
    differences = [_difference(row) for row in usable_rows()]
    assert statistics.median(differences) == 0
    assert min(differences) < 0, "a fixed positive offset would have no early row"
    assert sum(1 for d in differences if abs(d) <= 1) >= 45


def test_no_event_kind_is_systematically_worse_than_the_others() -> None:
    """Four kinds: three stage boundaries at different depths in the ladder, and
    one inside a stage. A ladder wrong at one depth would show here as one event
    drifting while the others hold."""
    by_event: dict[str, list[int]] = {}
    for row in usable_rows():
        by_event.setdefault(row["Event"], []).append(_difference(row))
    assert len(by_event) == 4
    for event, differences in by_event.items():
        assert abs(statistics.median(differences)) <= 1, (
            f"{event}: median difference {statistics.median(differences)}"
        )


@pytest.mark.parametrize("row", usable_rows(), ids=_identify)
def test_the_stated_reduction_still_beats_the_other_across_every_year(row: dict) -> None:
    published = int(row["DOYpred"])
    stated = row["reduction_stated_by_authors"]
    other = "weighted_average" if stated == "earliest" else "earliest"
    ours = abs(_predicted_day(row) - published)
    theirs = abs(_predicted_day(row, how=other) - published)
    assert theirs - ours > 5, (
        f"{_identify(row)}: the stated reduction is {ours} days out and the other {theirs}"
    )


def test_the_two_emerald_ash_borer_fixtures_agree_where_they_overlap() -> None:
    """Seven site-years appear in both, extracted separately from differently
    fetched archives -- the nine-cell one cropped to each site, the wide one
    sampled out of a continental archive. The same cell must give the same
    numbers, and a mismatch would mean one extraction picked the wrong cell.

    This is the check that caught an inverted `offset_y` between the two Salinas
    fixtures, where every other test passed.
    """
    centre_codes = {
        entry["site"]: entry["site_id"]
        for entry in read_csv(CELL_FIXTURE)
        if int(entry["offset_y"]) == 0 and int(entry["offset_x"]) == 0
    }
    narrow = {
        (centre_codes[row["site"]], row["date"]): (row["tmin"], row["tmax"])
        for row in read_csv(SITE_FIXTURE)
        # The nine-cell fixture carries every offset; only the centre is the cell
        # the wide fixture holds, and forgetting this filter silently compared a
        # neighbour against it.
        if int(row["offset_y"]) == 0 and int(row["offset_x"]) == 0
    }
    codes = _all_cells()
    wide = {
        (site_id, row["date"]): (row["tmin"], row["tmax"])
        for site_id, code in codes.items()
        for row in _all_series().get(code, [])
    }
    shared = set(narrow) & set(wide)
    assert len(shared) > 1000, f"only {len(shared)} overlapping site-days; expected thousands"
    for key in shared:
        assert narrow[key] == wide[key], (
            f"the two fixtures disagree at {key}: {narrow[key]} against {wide[key]}"
        )

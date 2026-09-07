"""The contract with the sibling package, checked against what a real fetch produced.

`gddkit` and `prism-climate` never import each other. They are coupled only by a
written agreement about the shape and metadata of the arrays that pass between
them, and an agreement nobody exercises is a guess. So on 7 September 2026 a real
PRISM grid was fetched with `prism-climate` and handed straight to `daily_gdd`,
and **the strings and shapes below are what actually arrived** -- transcribed
from that run, not from either package's documentation.

**No network here, and none is possible.** `gddkit` must never fetch, and a test
that reaches the internet is not repeatable anyway. What this file does is
reconstruct the exact envelope a fetched array carries -- attribute names and
values, per-date coordinates, dimension names and order -- and check that
`gddkit` accepts it with nothing done to it by hand. The values inside are made
up, because this file is about the envelope; the fixture in
`data/prism_salinas_2019_2020.csv` carries real values.

Provenance for the run these strings came from is in
`data/prism_salinas_2019_2020.md`.
"""

from __future__ import annotations

import warnings
from typing import Any

import numpy as np
import pytest

import gddkit

xarray = pytest.importorskip("xarray")

# --- what a fetched grid really carries -------------------------------------
#
# Read off `to_dataarray("tmin")` for a 4 km grid over Salinas, California,
# fetched 7 September 2026. The version string is the one that run stamped and
# is kept verbatim; nothing here reads it.

PRISM_ATTRS: dict[str, Any] = {
    "units": "degC",
    "prism_element": "tmin",
    "prism_region": "us",
    "prism_resolution": "4km",
    "prism_day_definition": "24h ending 1200Z on the labeled date",
    "prism_climate_version": "0.0.1.dev54+unknown.g9d562e75e",
}

# Facts that vary per date arrive as coordinates on the time axis rather than as
# attributes. These are the names that arrived, with one real value each.
PRISM_TIME_COORDS: dict[str, Any] = {
    "prism_release_date": "2024-12-17",
    "prism_grid_count": 8,
    "prism_provisional_cutoff": "2026-02-28",
    "prism_dataset_type": "an81/r1812",
    "content_sha256": "35b5fdd9b9bb3f2aca6230f6ef5e3000000000000000000000000000000000000"[:64],
    "fetch_datetime": "2026-09-07T22:01:19.874713+00:00",
}

DAYS = 4


def prism_like(values: np.ndarray, *, element: str) -> Any:
    """A grid shaped and labelled the way a real fetch delivers one.

    ``(time, y, x)``, a descending ``y``, a ``spatial_ref`` scalar coordinate
    from the CRS, and one coordinate per per-date provenance fact.
    """
    time = np.arange("2019-10-18", "2019-10-22", dtype="datetime64[D]")
    attrs = dict(PRISM_ATTRS, prism_element=element)
    coords: dict[str, Any] = {
        "time": time,
        "y": [36.7083, 36.6667, 36.625],
        "x": [-121.7083, -121.6667, -121.625],
        "spatial_ref": 0,
    }
    for name, value in PRISM_TIME_COORDS.items():
        coords[name] = ("time", [value] * DAYS)
    return xarray.DataArray(values, dims=("time", "y", "x"), coords=coords, attrs=attrs)


@pytest.fixture
def grids() -> tuple[Any, Any]:
    rng = np.random.default_rng(0)
    base = rng.uniform(4.0, 12.0, size=(DAYS, 3, 3))
    return prism_like(base, element="tmin"), prism_like(base + 9.0, element="tmax")


def accumulation() -> gddkit.AccumulationParams:
    return gddkit.AccumulationParams(
        base_temp=7.2, upper_temp=31.1, method="single_triangle", cutoff="horizontal"
    )


# ---------------------------------------------------------------------------


def test_a_fetched_grid_goes_straight_into_daily_gdd(grids: tuple[Any, Any]) -> None:
    """Nothing renamed, nothing reshaped, no attribute rewritten.

    This is the design objective both packages state and the one thing neither
    could confirm on its own. The call below is the whole check: if it needed a
    ``rename``, a ``transpose`` or an ``attrs`` assignment first, the contract
    would be a claim rather than a fact.
    """
    tmin, tmax = grids

    result = gddkit.daily_gdd(tmin, tmax, accumulation=accumulation(), carry_attrs=[])

    assert result.dims == ("time", "y", "x")
    assert result.shape == (DAYS, 3, 3)
    assert result.attrs["units"] == "degC day"


def test_the_units_spelling_prism_really_stamps_is_accepted(grids: tuple[Any, Any]) -> None:
    """``degC``, taken from the raster's own metadata.

    Worth a test of its own because the spelling is a fact about what PRISM's
    rasters carry rather than something either package arranged, and because a
    unit string that `gddkit` did not recognise would be refused rather than
    reconciled. This one needed no help: the fetched grid said ``degC`` and
    `gddkit` took it as it stood.
    """
    tmin, tmax = grids
    assert tmin.attrs["units"] == "degC"

    result = gddkit.daily_gdd(tmin, tmax, accumulation=accumulation(), carry_attrs=[])

    # Degree days are not a temperature, so the output says so rather than
    # inheriting the input's claim.
    assert result.attrs["units"] == "degC day"
    assert result.attrs["units_metadata"] == "temperature: difference"
    assert result.attrs["threshold_units"] == "degC"


def test_the_day_definition_bridge_fires_on_real_prism_output(grids: tuple[Any, Any]) -> None:
    """The temporary fallback is load-bearing today, and this is the proof.

    `prism-climate` stamps ``prism_day_definition`` and does not yet stamp the
    neutral ``day_definition``. `gddkit` reads the neutral name and falls back to
    the prefixed one, and its design document calls that fallback temporary --
    to be deleted once the sibling stamps the neutral name in the oldest release
    this library supports. **Until then, deleting it breaks every real PRISM
    array**, which is what this test exists to say.
    """
    tmin, tmax = grids
    assert "day_definition" not in tmin.attrs
    assert tmin.attrs["prism_day_definition"] == "24h ending 1200Z on the labeled date"

    result = gddkit.daily_gdd(tmin, tmax, accumulation=accumulation(), carry_attrs=[])

    assert result.attrs["day_definition"] == "24h ending 1200Z on the labeled date"


def test_the_source_attributes_are_dropped_by_default_and_named(grids: tuple[Any, Any]) -> None:
    """Four PRISM attributes, dropped unless the caller asks, with a warning.

    This is the one thing a caller has to do by hand, and it is deliberate
    rather than an oversight in the contract: `gddkit` may not read a source's
    field names, so it cannot tell that ``prism_region`` stays true of a
    degree-day array while ``prism_element: tmin`` becomes false.
    """
    tmin, tmax = grids

    with pytest.warns(gddkit.ProvenanceWarning) as caught:
        gddkit.daily_gdd(tmin, tmax, accumulation=accumulation())

    message = str(caught[0].message)
    for name in ("prism_climate_version", "prism_element", "prism_region", "prism_resolution"):
        assert name in message

    kept = gddkit.daily_gdd(tmin, tmax, accumulation=accumulation(), carry_attrs=["prism_region"])
    assert kept.attrs["prism_region"] == "us"
    assert "prism_element" not in kept.attrs


def test_an_explicit_empty_list_is_silent(grids: tuple[Any, Any]) -> None:
    """ "I have considered this" and "I have not" are different answers."""
    tmin, tmax = grids

    with warnings.catch_warnings():
        warnings.simplefilter("error", gddkit.ProvenanceWarning)
        gddkit.daily_gdd(tmin, tmax, accumulation=accumulation(), carry_attrs=[])


def test_a_single_extracted_point_arrives_as_a_bare_time_series(grids: tuple[Any, Any]) -> None:
    """`prism-climate` returns ``(time,)`` for one point and ``(time, point)`` for several.

    A shape that depends on how many things were asked for is exactly what
    `gddkit`'s own outputs refuse to do, and it is a documented pitfall between
    the two packages. It costs `gddkit` nothing here, because the only dimension
    it names is ``time`` -- but a consumer that branches on the count is a branch
    waiting to be written, so the one-point shape is exercised rather than
    assumed.
    """
    tmin, tmax = grids
    point_min = tmin.isel(y=1, x=1, drop=True)
    point_max = tmax.isel(y=1, x=1, drop=True)
    assert point_min.dims == ("time",)

    result = gddkit.daily_gdd(point_min, point_max, accumulation=accumulation(), carry_attrs=[])

    assert result.dims == ("time",)
    assert result.shape == (DAYS,)


def test_the_time_dimension_is_found_by_name_not_by_position(grids: tuple[Any, Any]) -> None:
    """A fetch delivers ``(time, y, x)``; a caller who transposes gets the same answer.

    `prism-climate` delivers time first, so the contract does not depend on
    this. It is here because a consumer that slices, stacks or transposes for
    its own reasons is ordinary, and until recently `gddkit` refused the result.

    **The output comes back with time first either way**, and that is
    deliberate rather than an oversight: the labelled layer puts time at
    position zero once so that everything below can read it positionally, and
    the order the caller held their data in is not echoed back. Worth knowing
    before writing anything that depends on the order rather than on the names.
    """
    tmin, tmax = grids
    params = accumulation()

    delivered = gddkit.daily_gdd(tmin, tmax, accumulation=params, carry_attrs=[])
    transposed = gddkit.daily_gdd(
        tmin.transpose("y", "x", "time"),
        tmax.transpose("y", "x", "time"),
        accumulation=params,
        carry_attrs=[],
    )

    assert delivered.dims == ("time", "y", "x")
    assert transposed.dims == ("time", "y", "x")
    np.testing.assert_allclose(transposed.values, delivered.values, rtol=0, atol=0)

# gddkit

Growing degree day and phenology calculations for daily temperature data, on grids or at points.

**Status: implemented and tested; the public interface is not frozen.** The daily methods, the
accumulation engine, the stage ladder, cohorts and the labelled layer are all built and checked
against cited external references. The package stays on 0.x until a real consumer has used it, so
expect breaking changes in minor releases. Not yet published.

A step-by-step walkthrough — the three steps, events, cohorts, biofix rules, and what a labelled
result carries — is in [`docs/getting-started.md`](docs/getting-started.md).

## What it does

`gddkit` turns daily minimum and maximum temperatures into degree days, accumulates them over a
season, and advances a modelled population through life stages. It works on plain NumPy arrays and
on `xarray` objects, and it treats gridded and single-point data the same way.

## What it does not do

These are permanent exclusions, not features waiting their turn.

- **It does not fetch data.** No network access, no caching of remote files, no readers for any
  particular weather product. Temperature arrives as an argument.
- **It ships no species parameters.** Base temperatures, stage requirements, emergence
  distributions, and biofix conventions belong to the application that models a particular insect
  or plant, because those values are claims about biology in a particular place and this library
  makes no such claims. `gddkit` supplies the machinery and validates the values it is handed.
- **It produces no map products.** Spatial aggregation, zonal statistics, reprojection, and
  rendering belong to the consumer.

Published models appear in this repository only as cited test fixtures, which is how the
implementation is checked. They are not shipped, and nothing in the documentation is a
recommendation about what to use for a given species.

## Related work

`gddkit` is one half of a pair. Its sibling
[`prism-climate`](https://github.com/goldenrod-analytics/prism-climate) fetches and normalizes
gridded climate data. The two never import each other; they are coupled only by a written contract
about the shape and metadata of the arrays that pass between them. That contract is recorded
below, verbatim and identically in both READMEs.

## The data contract

`prism-climate` produces and `gddkit` consumes. The two packages never import each other; this
written contract is their only coupling, and it is reproduced identically in both READMEs.

- **Type:** `xarray.DataArray`. Dims `(time, y, x)` for grids; `(time,)` for a single extracted
  point, `(time, point)` for several points at once.
- **`units` attribute is required**, CF spelling (`degC` for temperature, `mm` for precipitation).
  `gddkit` raises on missing or mismatched units rather than guessing; `prism-climate` always
  sets it. PRISM serves °C and mm regardless of its map graphics; units are never inferred.
- **Missing data is `NaN`.** No sentinel, no fill, no interpolation — gap handling is the
  consumer's job.
- **CRS travels on the coordinates** (`rioxarray` conventions).
- **Provenance attributes pass through.** Every output array carries enough to reproduce it:

  | attribute | meaning |
  |---|---|
  | `units` | `"degC"` (or `"mm"`) |
  | `prism_element` | e.g. `"tmin"` |
  | `prism_region` | e.g. `"us"` |
  | `prism_resolution` | e.g. `"800m"` |
  | `prism_release_date` | when PRISM last reprocessed this grid |
  | `prism_grid_count` | PRISM update number, 1–8 |
  | `prism_provisional_cutoff` | the stable/provisional cutoff date when fetched (keeps the flag re-evaluable) |
  | `prism_dataset_type` | the `PRISM_DATASET_TYPE` token, verbatim (e.g. `"an91/r2112"` — a compound identifier, not an `AN`/`LT` flag) |
  | `prism_day_definition` | `"24h ending 1200Z on the labeled date"` |
  | `fetch_datetime` | UTC time this client retrieved it |
  | `content_sha256` | hash of the `.tif` as downloaded |
  | `prism_climate_version` | this package's version |

  **`gddkit` carries none of these unless the caller names them**, revised 2026-09-03. It reads
  `units` and the day definition and refuses input missing either; everything else it neither
  reads nor requires. The library may not read a source's field names, so it cannot tell which of
  them stay true of a derived array — `prism_element: tmin` carried onto degree days is simply
  false. So the caller names what to carry, and the library warns listing what it dropped. What
  keeps a result traceable instead is an identifier the caller supplies and the library stamps
  verbatim, together with the time span and day count. Per-date provenance is not carried at all.
  See `docs/requirements.md` §6.

- **Provenance that varies per date is a coordinate; the rest are attributes.**
  `prism_release_date`, `prism_grid_count`, `prism_provisional_cutoff`, `prism_dataset_type`,
  `content_sha256` and `fetch_datetime` ride the `time` axis and are read per date:
  `cube.sel(time=d)["prism_release_date"]`. This holds for **one date as for many** — a
  one-element coordinate is still a coordinate, so a consumer never branches on how many dates it
  asked for. The invariant facts (`units`, `prism_element`, `prism_region`, `prism_resolution`,
  `prism_day_definition`, `prism_climate_version`) stay attributes. In a **`Dataset` of several
  variables** the per-date coordinates are **prefixed with the variable name**
  (`tmin_prism_release_date`, …), since a `Dataset` shares one coordinate namespace.
- **A version attribute may be absent, never a silent `None`.** If PRISM's metadata service is
  unreachable at fetch time, the grid is still delivered but `prism_release_date` /
  `prism_grid_count` / `prism_provisional_cutoff` are omitted (with a loud warning). Treat these three
  as *may be absent*.

- **A generic core, and provenance that travels.** Two of the attributes above are the core a
  consumer must *read* to interpret the numbers: **`units`**, because a degree-day sum computed
  on °F is a different number, and **`prism_day_definition`**, because a sum accumulated under a
  12Z-ending day and one accumulated under local midnight are different numbers with nothing in
  the array to tell them apart. The time axis is the third, and is structural. These are always
  present — the decoder raises rather than ship an array without them.

  Everything else is **source-specific provenance**. It travels with the data, and `gddkit`
  never interprets it — nor carries it, unless you name what to keep with `carry_attrs`. That
  default was reversed on 2026-09-03 and this sentence went on saying the opposite: this library
  names no source's fields, so it cannot tell which of them stay true of a derived array. A PRISM
  `tmin` says `prism_element: tmin`, and carried onto degree days that is simply false. That is what lets the same
  consumer take a cube from a different source one day: it would carry different provenance and
  the same core. It also means the *absence* of any `prism_*` provenance field can never make an
  array unusable — which is the answer to the may-be-absent rule above.

  `prism_day_definition` is in the core by function while carrying a `prism_` prefix by name.
  The prefix is historical; it is not a signal that the field is pass-through.

## Install

Not yet published.

## License

Apache-2.0. See [LICENSE](LICENSE).

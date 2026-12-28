# gddkit

Growing degree day and phenology calculations for daily temperature data, on grids or at points.

**Status: implemented and tested; the public interface is not frozen.** The daily methods, the
accumulation engine, the stage ladder, cohorts and the labelled layer are all built and checked
against cited external references. Version 0.1.0 is released on GitHub and archived on
[Zenodo](https://zenodo.org) with a DOI; it is not on PyPI yet. The package stays on 0.x until the
interface has been tested in real use, so expect breaking changes in minor releases.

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
- **Every array `prism-climate` delivers carries enough to reproduce it:**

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
  | `day_definition` | `"24h ending 1200Z on the labeled date"` — **the name to read**; it names no source |
  | `prism_day_definition` | the same value under the older, prefixed name; kept, not deprecated |
  | `fetch_datetime` | UTC time this client retrieved it |
  | `content_sha256` | hash of the `.tif` as downloaded |
  | `prism_climate_version` | this package's version |

- **Provenance that varies per date is a coordinate; the rest are attributes.**
  `prism_release_date`, `prism_grid_count`, `prism_provisional_cutoff`, `prism_dataset_type`,
  `content_sha256` and `fetch_datetime` ride the `time` axis and are read per date:
  `cube.sel(time=d)["prism_release_date"]`. This holds for **one date as for many** — a
  one-element coordinate is still a coordinate, so a consumer never branches on how many dates it
  asked for. The invariant facts (`units`, `prism_element`, `prism_region`, `prism_resolution`,
  `day_definition`, `prism_day_definition`, `prism_climate_version`) stay attributes. In a
  **`Dataset` of several variables** the per-date coordinates are **prefixed with the variable
  name** (`tmin_prism_release_date`, …), since a `Dataset` shares one coordinate namespace.
- **A version attribute may be absent, never a silent `None`.** If PRISM's metadata service is
  unreachable at fetch time, the grid is still delivered but `prism_release_date` /
  `prism_grid_count` / `prism_provisional_cutoff` are omitted (with a loud warning). Treat these
  three as *may be absent*. The same holds for a **cube** whose grids disagree, because the
  service was reachable for some dates and not others: the field is left off the whole cube
  rather than described for some dates and not others, again with a loud warning.
  `release_info()` still reports the stored value for each grid.

- **A generic core, which `gddkit` reads.** Two attributes are what a consumer must read to
  interpret the numbers: **`units`**, because a degree-day sum computed on °F is a different
  number, and **the day definition**, because a sum accumulated under a 12Z-ending day and one
  accumulated under local midnight are different numbers with nothing in the array to tell them
  apart. The time axis is the third, and is structural. `prism-climate` always sets all three,
  and `gddkit` refuses input missing any of them.

  The day definition is stamped under **both** names, from one constant, so they cannot disagree.
  Read `day_definition`: a consumer that takes temperature from more than one source should not
  have to name PRISM in its own contract to find out where the day ends. `prism_day_definition`
  is the older name, is kept, and is not deprecated — nothing reading it has to change.

- **Everything else is source-specific provenance, and `gddkit` does not carry it unless asked.**
  `gddkit` cannot tell which of a source's fields stay true of a derived array: `prism_element:
  "tmin"` carried onto degree days would simply be false. So its output carries none of them by
  default, and it warns, listing what it dropped. A caller names the ones to keep with
  `carry_attrs=[...]`. What keeps a result traceable instead is an identifier the caller passes
  as `input_id`, which `gddkit` stamps on its output verbatim, together with the time span and
  the number of days. Because `gddkit` never reads these fields, the absence of any of them can
  never make an array unusable.

## Install

`gddkit` is not on PyPI yet. Install a release from GitHub:

```
pip install "gddkit @ git+https://github.com/goldenrod-analytics/gddkit@v0.1.0"
```

## Citing

If you use `gddkit`, please cite it. GitHub's "Cite this repository" button, in the sidebar, gives
the citation from [`CITATION.cff`](CITATION.cff); each release is archived on Zenodo with its own
DOI.

## Funding

This work was supported by USDA NIFA CPPM EIP Award 2024-70006-43539.

## License

Apache-2.0. See [LICENSE](LICENSE).

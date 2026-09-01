# gddkit

Growing degree day and phenology calculations for daily temperature data, on grids or at points.

**Status: under design. Nothing is implemented yet, and the public interface is not settled.**
Do not depend on this package.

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
about the shape and metadata of the arrays that pass between them. That contract will be recorded
here verbatim once `docs/requirements.md` lands.

## Install

Not yet published.

## License

Apache-2.0. See [LICENSE](LICENSE).

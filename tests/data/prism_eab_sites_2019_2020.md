# Provenance: `prism_eab_sites_2019_2020.csv`

**Kind:** input data. It holds no expected values. It exists so that ten **predicted days of year**
DDRP published for emerald ash borer can be checked at the cells their own coordinates name.

## Two files, because of a size guard

The weather is split in two:

- **`prism_eab_sites_2019_2020.csv`** — one row per site, day and cell offset, carrying only
  `tmin` and `tmax`.
- **`prism_eab_cells_2019_2020.csv`** — 63 rows saying which real 4 km cell each short site code
  and offset refers to, with its latitude and longitude.

Repeating the coordinates and the full site name on every one of thirteen thousand rows pushed the
weather file to 868 KB, over this repository's 500 KB large-file guard. The coordinates are a
property of the site and the offset rather than of the day, so they belong in their own table; the
guard was right and the file was wrong. Trimming the dates instead was tried first and was a
mistake — the test that shows the *other* across-cohort reduction is worse needs the slowest of the
seven cohorts, which crosses weeks after the published day.

## What the files hold

1 January to 31 July of the row's year, for seven site-years, each with its own cell and its eight
neighbours — 13,347 rows, 444 KB, nothing missing.

| site | year | centre cell |
| --- | --- | --- |
| Garner, North Carolina | 2020 | 35.625000, −78.583333 |
| Newark, Delaware | 2020 | 39.666667, −75.750000 |
| Ashley, Michigan | 2019 | 43.250000, −84.458333 |
| Ithaca, Michigan | 2019 | 43.250000, −84.458333 |
| Lansing, Michigan | 2019 | 42.708333, −84.375000 |
| Troy, Michigan | 2020 | 42.583333, −83.250000 |
| Milwaukee, Wisconsin | 2019 | 43.000000, −88.166667 |

`offset_y` counts southward, matching the two Salinas fixtures. July is far enough: the latest
predicted event among these rows is day 189.

**Ashley and Ithaca share a cell**, and so do the two published Lansing rows, whose coordinates are
0.003 degrees apart — well inside one 4 km cell. DDRP gives each pair the same day, which is a free
consistency check on both sides and is asserted.

## Source and terms

PRISM Group, Oregon State University, `https://prism.oregonstate.edu`, AN81d daily at 4 km,
**accessed 7 September 2026** — the product DDRP runs on. The citation their terms require, and the
reasoning about redistribution, are in `prism_salinas_2019_2020.md`; the same terms cover this
extract. Fetched once with `prism-climate` at continental extent and the cells taken afterwards, so
no further download is needed for any other location in these date ranges.

## What was found

All ten rows reproduce **within one day**.

| site | year | event | reduction | DDRP | ours |
| --- | --- | --- | --- | --- | --- |
| Garner | 2020 | first pupation | earliest | 68 | 69 |
| Newark | 2020 | first adult emergence | earliest | 156 | 157 |
| Ashley | 2019 | first adult emergence | earliest | 174 | 175 |
| Lansing | 2019 | first adult emergence | earliest | 171 | 171 |
| Lansing | 2019 | first adult emergence | earliest | 171 | 171 |
| Troy | 2020 | first adult emergence | earliest | 161 | 162 |
| Milwaukee | 2019 | first adult emergence | earliest | 177 | 178 |
| Ithaca | 2019 | peak adult activity | weighted mean | 189 | 189 |
| Lansing | 2019 | peak adult activity | weighted mean | 187 | 188 |
| Lansing | 2019 | peak adult activity | weighted mean | 187 | 188 |

Median +1, range 0 to +1. Seven rows exercise the earliest-cohort reduction and three the weighted
mean; three event kinds are covered, including one that sits *inside* the adult stage rather than on
a boundary.

**The agreement is not something either reduction would have produced.** Using the other one is 6 to
24 days out on every row, so the comparison discriminates sharply rather than passing whatever it is
given.

**And the cell barely matters here**, which is the whole reason this species is a better target than
light brown apple moth. Across the nine candidate cells the answer moves a median of 2 days and at
most 7, against 7 to 10 days at Salinas, because the published coordinates pin the cell instead of
marking it on a map.

## The consistent +1

Seven rows are one day late and three exact; none is early and none is out by two. That pattern is a
sub-day convention rather than a difference in the weather or the parameters — a crossing is
recorded on a day boundary, and whether a total that passes a threshold partway through a day counts
as that day or the next is worth exactly one day. A difference in the temperatures would scatter.

It is not chased further, because closing it would mean choosing a convention by whether it agrees,
which is the fault this directory has had to undo once already.

## What this fixture cannot establish

- **Not that the cell is right.** A mutation that ran the whole comparison on a neighbouring cell
  survives, because the neighbours agree to within a day. That is the finding rather than a gap, but
  it means nothing in the comparison would notice a fixture built at the wrong place — so the
  coordinates are checked directly against the published ones instead.
- **Not the eight rows whose reduction the authors never stated**, nor the two beyond PRISM, nor the
  eight with no coordinates. Thirty-seven further usable rows exist in years not fetched.
- **Not a second generation.** Emerald ash borer has an obligate diapause, so there is only one.

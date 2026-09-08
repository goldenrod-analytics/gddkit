# Provenance: `prism_eab_sites_all.csv` and `prism_eab_cells_all.csv`

**Kind:** input data. It holds no expected values. It exists so that **every** usable published
emerald ash borer prediction can be checked — forty-seven of them, across eight years.

## What the files hold

- **`prism_eab_sites_all.csv`** — 7,408 rows: one per site-year per day, carrying only `tmin` and
  `tmax` in °C. 217 KB, nothing missing.
- **`prism_eab_cells_all.csv`** — 34 rows saying which real 4 km cell each short site code refers
  to, with its latitude and longitude.

Each site-year runs from 1 January — DDRP starts on day of year 1 — through its latest published
event plus sixty days, which is what the slowest of the seven cohorts needs. That tail is not
padding: the test that shows the *other* across-cohort reduction is worse computes it, and a margin
cut to the published day removed exactly those days and failed five tests when it was first tried.

**Only the cell each row's coordinates name is here.** Its eight neighbours are not, and that is a
deliberate difference from `prism_eab_sites_2019_2020.csv`, which carries all nine for seven
site-years. Cell sensitivity is a claim about how much the answer moves when the cell is uncertain,
and it is established there — a median of two days across nine cells, in four states. Repeating it
at twenty-seven more sites would not strengthen it, and would put this file four times over the
repository's 500 KB guard. Splitting the same bytes across several files to get under that guard
would satisfy the check while changing nothing about what git holds.

## Source and terms

PRISM Group, Oregon State University, `https://prism.oregonstate.edu`, AN81d daily at 4 km,
**accessed 7–8 September 2026** — the product DDRP runs on. The citation their terms require, and
the reasoning about redistribution, are in `prism_salinas_2019_2020.md`; the same terms cover this
extract.

Fetched once with `prism-climate` at continental extent — 2,339 dates, about 8 GB, kept outside this
repository — and the cells sampled afterwards. **Reading it back needed a private method.**
`Destination.to_dataarray` decodes every stored grid and stacks them, which for an archive this size
wants roughly 16 GB of memory to hand back thirty-four cells, so the extraction decoded one grid at
a time via `Destination._decode_entry` and kept memory flat. That is acceptable in a one-off
extraction script and would not be in library code or a test; it is also reported upstream, because
reading a large archive is exactly the case that library is being asked to support.

## What was found

**All forty-seven rows land within two days. Forty-six are within one, twenty-eight are exact.**

```
n = 47   median +0.0   mean +0.38   range -1 to +2
distribution:   -1: 1     0: 28     +1: 17     +2: 1
```

| event | rows | median | range |
| --- | --- | --- | --- |
| first adult emergence | 25 | +0.0 | −1 to +2 |
| peak adult activity | 16 | +0.0 | 0 to +1 |
| first egg hatch | 3 | +0.0 | 0 to +1 |
| first pupation | 3 | +0.0 | 0 to +1 |

Four event kinds — three stage boundaries at different depths in the ladder, and one *inside* a
stage — all centred on zero. The stated reduction beats the other by 6 to 24 days on every row,
median 10, so the agreement is not something either reduction would have produced.

## The wider sample corrected a claim the smaller one supported

`prism_eab_sites_2019_2020.md` records that ten rows all landed at +0 or +1 and reads that as a
sub-day convention — a fixed offset, since a crossing is recorded on a whole day and a threshold
passed partway through one has to fall on one side or the other.

**Over forty-seven rows that is wrong as stated.** The mode is zero, one row is a day early and one
two days late. It is rounding either side of a day boundary rather than a constant. And the ten-row
sample was drawn from the two years with the highest medians:

| year | rows | median |
| --- | --- | --- |
| 2016 | 11 | +1 |
| 2017 | 11 | 0 |
| 2018 | 6 | 0 |
| 2019 | 7 | +1 |
| 2020 | 3 | +1 |
| 2021 | 4 | 0 |

Three of the original ten came from 2020 alone. The earlier note is left standing with this one
beside it rather than quietly edited, because the correction is the more useful record: a
ten-observation sample supported a confident reading of a mechanism, and forty-seven did not.

## What these files cannot establish

- **Not cell sensitivity**, which is `prism_eab_sites_2019_2020.md`'s job. Only the pinned cell is
  here.
- **Not the eight rows whose across-cohort reduction the authors never stated**, nor the two beyond
  PRISM's coverage, nor the eight carrying no coordinates. Those are excluded by the filters in
  `ddrp_eab_2026.md` and counted there.
- **Not a second generation.** Emerald ash borer has an obligate diapause, so there is only one.

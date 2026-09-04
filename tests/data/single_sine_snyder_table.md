# Provenance: `single_sine_snyder_table.csv`

**Kind:** cited external reference values.

## Source

R.L. Snyder, *Hand Calculating Degree Days*, UC Davis Biometeorology Group, created 1 November
2001. Read 4 September 2026 from
`https://biomet.ucdavis.edu/doc/HandCalculatingDegreeDays.pdf`.

The note credits the table to Snyder, R.L. 1985, "Hand calculating degree-days", *J. Agric. & For.
Meteorol.* 35:353–358, and says the results are the same as the single sine method of Zalom, F.G.,
P.B. Goodell, L.T. Wilson, W.W. Barnett and W.J. Bentley, 1983, *Degree-days: the calculation and
use of heat units in pest management*, UC DANR Leaflet 21373. Neither of those two has been read
here. This fixture rests on the 2001 restatement.

## What the table is

101 rows giving a factor `N` against a ratio `R`. To use it, the note says: compute the day's
amplitude and the ratio, look `N` up against `R`, and multiply.

```
amplitude = (Tmax - Tmin) / 2
R         = (base - Tmin) / (Tmax - Tmin)
degree days = N * amplitude
```

**It covers one branch of one method** — the single sine, with the base temperature falling
between the day's minimum and maximum, and no upper threshold. That is the branch worth having a
published check on, because it is the only one where the answer is not obvious by inspection. The
note states the other two branches directly: no degree days when the base is above the day's
maximum, and the mean minus the base when the base is below the day's minimum.

The values are dimensionless, so the table holds whatever unit the temperatures are in.

## Transcription notes

Two printing oddities were carried across as the obvious intent, and both are recorded here rather
than silently fixed:

- The row for `R = 0.65` prints its ratio as `065`. Transcribed as `0.65`.
- The row for `R = 0.55` prints `0.27` where every neighbour carries three decimals. Transcribed as
  printed. Treat it as two decimals when setting a tolerance, not three.

## One published value is wrong, and the fixture keeps it

**`R = 0.30` is printed as `N = 0.554`. It should be `0.544`.**

Its neighbours are 0.557 at `R = 0.29` and 0.532 at `R = 0.31`, so 0.554 does not sit between them
and 0.544 does. The closed form read from the sources in `method_definitions_read.md` gives
0.544132.

**The CSV keeps the printed value**, because the file is a transcription of a published table and
changing it would make it a transcription of nothing. A test using this fixture should skip that
row and cite this paragraph, rather than widen its tolerance to swallow the error — a tolerance
loose enough to accept 0.554 would be loose enough to miss a real bug, which is the trade the
requirements refuse.

## How this table was checked

The published values were compared against the closed form for the single sine method, which was
read independently from the sources recorded in `method_definitions_read.md`. **The comparison
runs in that direction on purpose**: the formula was checked against the table, not the table
against this library, and no expected value here was produced by running `gddkit`.

Of the 101 rows, 100 agree with the closed form to within 0.0006 — half a unit in the last printed
place. The single exception is `R = 0.30` above, off by 0.0099.

That agreement is the reason the formula is considered confirmed. Two independent statements of
the single sine method — this table and the arithmetic USpest.org runs — produce the same numbers
across the whole range of the ratio.

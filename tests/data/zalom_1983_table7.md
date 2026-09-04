# Provenance: `zalom_1983_table7.csv`

**Kind:** cited external reference values, from a primary source, published for exactly this
purpose.

## Source

Zalom, F.G., P.B. Goodell, L.T. Wilson, W.W. Barnett and W.J. Bentley. 1983. *Degree-days: the
calculation and use of heat units in pest management.* UC DANR Leaflet 21373, Table 7. Read
4 September 2026 from the copy in `docs/refs/`.

The table's own caption says what it is for: "Temperature data and degreeday values. These values
for each case and method can be used in validation of calculations. Developmental thresholds used
in this example are 55°F (minimum) and 90°F (maximum)."

**This is the strongest fixture in the directory.** It comes from the source that every other
reference here defers to, it covers four methods at once, and the authors published it so that
somebody else's implementation could be checked against it.

## Parameters

- Lower threshold 55 °F, upper threshold 90 °F.
- Temperatures in °F. Degree days are therefore Fahrenheit degree days.
- **Horizontal cutoff.** The table does not say so in words, but case 1 settles it: a day entirely
  above both thresholds yields 35, which is the full width of the thermal window. Under a vertical
  cutoff it would be zero.

## Columns

`tmin` and `tmax` are the day's own minimum and maximum. `tmin_next` is **the following day's
minimum**, which only the two double methods read.

The twelve rows form six pairs, and each pair is a two-day cycle: the `tmin_next` of the first row
is the `tmin` of the second, and the other way round. That is worth noticing before using them —
the rows are not independent days.

`case` is the leaflet's own numbering of the six ways a day can sit against the two thresholds:
entirely above both, entirely below both, entirely between them, cut by the lower threshold, cut by
the upper threshold, cut by both.

## Two of these values contradict the leaflet's own equations

**This is an inconsistency inside the leaflet, not a disagreement between the leaflet and us.**
That distinction was worth establishing carefully, because the first reading of it here was the
weaker claim that "two published values do not reproduce", which left open that the reading of the
formulas was at fault.

Table 7 gives validation values. Tables 3 to 6 give the equations those values are supposed to
come from. **For two cells the two disagree**, and the equations were transcribed from the
rendered pages rather than from the scan's text layer:

| row | method | Table 7 prints | the leaflet's own equation gives |
| --- | --- | --- | --- |
| case 5, `(60, 100, 75)` | double triangle | 24.88 | 27.125 (Table 4) |
| case 6, `(48, 95, 50)` | single sine | 16.90 | 16.9647 (Table 5) |

Worked by hand from Table 4, whose case 5 half-day formula is
`6(Tmax + Tmin − 2TL)/24 − [6(Tmax − TU)²/(Tmax − Tmin)] ÷ 24`: the first half day gives 11.875 and
the second 15.25, for 27.125. Table 5's case 6 is the same expression Allen 1976 prints as his
equation 13, over π rather than 2π for a whole day, and it gives 16.9647.

**The formulas were also checked against their own primary source.** Allen's Table 1 was read from
the rendered page, and his equations 13, 15 and 16 match what is implemented here character for
character. So the arithmetic has been confirmed twice from print, independently of these two cells.

**And the scan was ruled out.** Rendering Zalom's Table 7 at 400 dpi and reading the printed digits
confirmed 24.88 and 16.90 are what the leaflet prints; they are not artefacts of the text layer.

So all three of the explanations that would have made this our problem are eliminated: the reading
of Allen, the reading of Zalom's equations, and the scan.

**The CSV keeps both values as printed, and a test must exclude those two cells and cite this
section.** Do not widen a tolerance to cover them — the first would need one of 2.25 degree days,
which would swallow almost any real bug. A transcription that quietly repairs its source is a
transcription of nothing.

**One further misprint, in Table 4 rather than Table 7**, recorded so nobody types it in: its case
4 formula prints `6(Tmax + TL)²/(Tmax − Tmin) ÷ 24` with a plus sign where every other case, the
geometry, and Table 6 have a minus. Table 7's case 4 values agree with the minus form, so the two
tables correct each other here — which is the same cross-check that isolates the two cells above.

## What this fixture establishes

Checked before any of it was written into the library, and recorded here so the claim is
reviewable:

- The **single sine** and **single triangle** formulas, across all six cases, with and without the
  upper threshold in play.
- The **double sine** and **double triangle** construction: the first half day runs from the day's
  own minimum to its maximum, the second from that maximum to the following day's minimum, and each
  half contributes half of what the corresponding whole-day formula would give.
- That the **double methods read forward**, not backward. This table is where that stops being a
  matter of whose description to believe: the published double values only reproduce when
  `tmin_next` is used, and they reproduce exactly.
- The **horizontal cutoff** subtracts the area above the upper threshold once.

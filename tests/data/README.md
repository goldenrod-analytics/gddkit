# Reference fixtures

Every expected value in this directory came from outside this repository. None was produced by
running `gddkit`. That rule is what makes "our implementation matches the published reference" a
claim a reviewer can check, and the provenance note beside each file is what they check it
against.

**Two kinds of fixture live here, and each says which it is.**

A *cited external* fixture carries a published value, its source, the parameters it was produced
under, and the date it was read. It is evidence that the implementation is right.

A *frozen regression* fixture carries a value this library produced and somebody then pinned. It
catches an unintended change and says nothing at all about whether the number was ever correct.
There are none yet, and any that arrive must be labelled as such rather than left to look like the
first kind.

## What is here

| File | Kind | Covers |
| --- | --- | --- |
| `ucipm_espartoa_2020_low50_high70.csv` | cited external | four methods x three cutoffs over 366 days of real weather, from UC IPM's own calculator |
| `espartoa_weather_2020.csv` | input data | the weather those results were computed from |
| `zalom_1983_table7.csv` | cited external | all four sine and triangle methods, six cases, both thresholds — published for validation |
| `single_sine_snyder_table.csv` | cited external | single sine, base between the day's minimum and maximum, no upper threshold |
| `ddrp_cohort_tables.csv` | cited external | DDRP's own published per-cohort tables — emergence times and population weights, five species, both distribution shapes |
| `ddrp_lbam_params.csv` | cited external | DDRP's published parameter set for light brown apple moth, for the translation check |
| `prism_salinas_2019_2020.csv` | input data | 150 days of real 4 km PRISM weather for nine cells at Salinas, California, the grid DDRP runs on |
| `prism_eab_sites_2019_2020.csv` | input data | real 4 km PRISM weather for seven emerald ash borer validation sites, the cells their published coordinates name |
| `prism_eab_cells_2019_2020.csv` | input data | which real 4 km cell each site code and offset in the file above refers to |
| `prism_eab_sites_all.csv` | input data | real 4 km PRISM weather for every usable emerald ash borer row, thirty-four site-years over eight years, pinned cell only |
| `prism_eab_cells_all.csv` | input data | which real 4 km cell each site code in the file above refers to |
| `prism_salinas_spring_2019_2020.csv` | input data | real 4 km PRISM weather for the nine Salinas cells, January to April of two years |
| `method_definitions_read.md` | source reading | the formulas and cutoff definitions read from primary and secondary sources, with what each one closes and what it leaves open |

`method_definitions_read.md` holds no expected values. It records what was read, verbatim, so that
nobody has to re-derive from memory which source said what — and so the gaps are visible as gaps.

**The two DDRP files cover the cohort machinery and the parameter translation.** Their note,
`ddrp_lbam_2026.md`, says at length what that leaves open.

**`prism_salinas_2019_2020.csv` is the only real gridded weather here**, and it is the one fixture
that puts a whole calculation up against somebody else's published answer: DDRP's 823 Celsius
degree days at Salinas over a stated winter, reproduced to within half a per cent. It was fetched
once with the sibling package `prism-climate` and saved, because this library must never fetch and
a test that reached the network would not be repeatable. PRISM's terms of use permit the extract to
be here and require a citation; both are recorded in `prism_salinas_2019_2020.md`.

**Start with the UC IPM year.** It is a full season of real weather with UC IPM's own answers for
every method and cutoff — roughly 2,900 values, from the calculator practitioners actually compare
against, published by UC ANR for exactly this purpose. Zalom's table earns its place beside it as
the primary source and the only one covering all six geometric cases deliberately. Snyder's is
denser through the single branch hardest to get right, from a third lineage.

## Three published values are wrong, and all three are kept as printed

Two in Zalom's table and one in Snyder's. Each is recorded in the provenance note beside its file,
with how it was established.

**In every case the source contradicts itself, rather than contradicting us.** Zalom's two
disputed cells disagree with the equations Zalom prints four pages earlier; Snyder's row disagrees
with both of its neighbours and with the closed form. That distinction took the most work to
establish and is the only reason these can be called misprints at all — "our code disagrees with a
published number" is not evidence about which one is wrong.

**None of them may be used to set a tolerance.** A test excludes the cell and cites the note. The
requirements' rule holds: a tolerance widened until a test passes has usually lost the ability to
catch the bug it just found — and one of these would need a tolerance of over two degree days.

## What is missing, deliberately

**The intermediate cutoff is not covered**, and the requirements defer it. UC IPM publishes
intermediate columns, but its calculator applies the published definition to its triangle methods
and something else to its sine methods, so there is nothing coherent to check against. The note
beside that fixture has the detail.

**Nothing here covers the averaging method.** UC IPM's calculator does not offer it, and the three
conventions in circulation disagree by up to a factor of 1.7 over a season. Whichever this library
adopts will be checked against its own definition and against the sine, not against a published
table.

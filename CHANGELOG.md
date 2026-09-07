# Changelog

All notable changes to this project are recorded here.

This project follows semantic versioning, with one addition that matters more than the rest:
**a change that can alter numerical output is never a patch release.** Such changes get their own
`### Changed numerics` heading stating the size of the difference and the conditions under which
output differs. A corrected formula shipped as a patch would silently move every downstream user's
accumulated degree days, and that fails quietly at the conclusion rather than loudly at import.

## [Unreleased]

### Changed numerics

Four corrections found by a fresh-eyes review of the first implementation. Each moves output that
a caller could already have read, so none of them could ship as a patch release even once there is
something to patch.

- **`crossings` and `event_crossings` answered for the first cohort only.** They now return one row
  per cohort. Any caller passing more than one cohort was reading an answer for whichever cohort
  happened to be listed first, with the rest of the population silently discarded. Output shape
  changes from `(boundary, ...)` to `(cohort, boundary, ...)` for every caller, including the
  single-cohort case, and the result carries `cohort_offsets` and `cohort_weights` in row order.
- **A boundary a double-curve method never reached reported "unknown" instead of "never crossed".**
  Such a method cannot describe the last day of a series, so the gap test found a hole in every
  array and the distinction between "this stage does not occur here this year" and "it occurs in
  December" was lost for `double_sine` and `double_triangle`. Values move from `-2` to `-1` for
  boundaries that were genuinely never reached; a real gap, and a record that stops early, still
  report `-2`.
- **`stage_distribution` reported an absent cell as all-zeros rather than missing.** It now returns
  `NaN` across the stage axis wherever the total is missing, matching `stage_index`. On a gridded
  product this changes every cell outside the domain, where the row summed to `0.0` and now sums to
  `NaN`.
- **The time axis was identified by position and is now found by name.** A labelled array laid out
  `(y, x, time)` was refused with a message describing its `y` coordinate; it is now read correctly.
  A labelled array with no dimension named `time` is refused, naming the dimensions it has. Plain
  arrays are unchanged and cannot be checked — the warning there now says the first axis must be
  time.

### Added

- The two parameter objects are now checked against each other **at the call**, not only
  when `StageParams` is built. `phenology` compares the pair directly; every other entry
  point compares what the array recorded when it was accumulated, which is where the error
  actually lives, since no single call in the three-step path sees both objects. An array
  this library did not produce records nothing and is left alone.
- `InvertedDayWarning`, for a day whose maximum is below its minimum. The methods disagree
  about such a day rather than all failing — for `tmin=25, tmax=15, base=10, upper=30` the
  averaging and single-sine methods give 10.0 and the single triangle gives 15.0 — so it is
  worth saying out loud. Raised only where the values are already in memory, because
  reading a chunked array would evaluate it.
- A distribution's stage axis carries the stage names as a coordinate, so it can be selected
  by name instead of by counting. The design had said so from the start; only the attribute
  was ever written.
- A crossing output carries `accumulation_start`, which the design's own recipe for turning
  a count into a date assumed was there, and `crossing_names_mark`, which says whether a
  name is the stage entered or the stage completed. It is the stage completed, and nothing
  said so.

### Fixed

- `event_crossings` no longer raises `AttributeError` on a labelled or chunked input when no
  events are defined — the default, since events are optional. The empty axis is now built
  in the type it was given, without evaluating a chunked graph to learn a shape already
  known.
- `resolve_biofix` refuses a plain array with a typed error instead of failing with
  `AttributeError`. A calendar date cannot be resolved against an axis of integers.
- A time axis finer than daily is refused for being sub-daily. It used to report that the
  axis was "not in ascending order, or repeats a date", neither of which is true of an
  hourly axis.
- Units are compared as units rather than as strings, so `degC` and `degree_Celsius` are no
  longer refused as a disagreement. Nothing is converted, and Celsius against Fahrenheit is
  still refused.
- `carry_attrs` refuses to carry an attribute the output builds for itself. Carried
  attributes were applied last, so `carry_attrs=["units"]` put `units: degC` back onto an
  array of degree days.
- `carry_attrs` refuses an attribute the two inputs disagree about, instead of silently
  taking the second one's value.
- The `ProvenanceWarning` no longer reports attributes this library stamped itself. The
  ordinary three-step pipeline warned about nine of them, none of which was source
  provenance.
- `stage_distribution` no longer recomputes the boundary count inside the stage loop, which
  made the work a factor of the number of stages larger than both the docstring and the
  guide promise.

### Changed

- `crossings` and `event_crossings` describe their values as days counted from the accumulation
  start rather than as day numbers. The values are unchanged: `0` is the first day. "Day number"
  reads as an ordinal and is off by one from what the value holds.

- Repository scaffolded. Design in progress; nothing implemented.

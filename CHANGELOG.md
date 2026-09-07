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

### Changed

- `crossings` and `event_crossings` describe their values as days counted from the accumulation
  start rather than as day numbers. The values are unchanged: `0` is the first day. "Day number"
  reads as an ordinal and is off by one from what the value holds.

- Repository scaffolded. Design in progress; nothing implemented.

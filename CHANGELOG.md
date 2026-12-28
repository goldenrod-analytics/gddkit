# Changelog

All notable changes to this project are recorded here.

This project follows semantic versioning, with one addition that matters more than the rest:
**a change that can alter numerical output is never a patch release.** Such changes get their own
`### Changed numerics` heading stating the size of the difference and the conditions under which
output differs. A corrected formula shipped as a patch would silently move every downstream user's
accumulated degree days, and that fails quietly at the conclusion rather than loudly at import.

## [Unreleased]

## [0.1.0]

The first release. The interface is not frozen: being 0.x, a minor release may change it.

### Added

- **Daily degree days** with `daily_gdd`, by six methods: `average`, `single_triangle`,
  `single_sine`, `double_triangle`, `double_sine` and `baskerville_emin`, each with a horizontal
  or vertical cutoff at an optional upper threshold. Checked against cited published references.
- **Season accumulation** with `accumulate`, from a biofix (the date accumulation starts): a
  fixed date, an observed event, or a preceding stage (`FixedDate`, `ObservedEvent`,
  `PrecedingStage`, resolved by `resolve_biofix`).
- **Life stages** with `phenology`, `stage_index`, `stage_distribution` and `crossings`, driven
  by a ladder of per-stage requirements (`StageParams`) and, optionally, named events within it
  (`StageEvent`, `event_crossings`).
- **Cohorts** (`Cohort`, `CohortSet`): a population split into groups that start partway through
  their development, all advanced by one engine.
- **Two parameter objects bound to each other.** `AccumulationParams` holds what turns weather
  into development, and `StageParams` what turns development into stages; a stage ladder derived
  against different accumulation settings is refused.
- **NumPy arrays and `xarray` objects alike**, including dask-backed ones, which stay lazy. On a
  labelled input, `units` and the day definition are read and enforced, never guessed; source
  provenance is carried only when named with `carry_attrs`, and a caller's `input_id` is stamped
  on the output.
- **Typed errors and warnings** for every refusal, under `GddkitError`.

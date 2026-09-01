# Changelog

All notable changes to this project are recorded here.

This project follows semantic versioning, with one addition that matters more than the rest:
**a change that can alter numerical output is never a patch release.** Such changes get their own
`### Changed numerics` heading stating the size of the difference and the conditions under which
output differs. A corrected formula shipped as a patch would silently move every downstream user's
accumulated degree days, and that fails quietly at the conclusion rather than loudly at import.

## [Unreleased]

- Repository scaffolded. Design in progress; nothing implemented.

# probes/ — measurements against the libraries we build on

These scripts answer questions about how `numpy`, `xarray` and `dask` actually behave, rather
than about whether our own code is correct. They exist because `docs/design.md` rests on that
behaviour — the universal-function rule, what survives a chunked evaluation, whether attributes
propagate, how a cumulative sum treats a missing value — and every one of those is a claim about
somebody else's library that changes between releases.

This directory follows the same split `prism-climate/probes/` uses, for the same reasons. What
differs is only the subject: that package probes a live web service, this one probes the array
stack.

**A probe is not a test.** The difference decides where a file goes and how it runs:

| | Probes (this directory) | Tests (`tests/`) |
| --- | --- | --- |
| Question | What does the array stack actually do? | Does our code do what we intend? |
| Installs other library versions | Yes, into throwaway environments | No |
| Runs in CI | **Never** | Every push |
| Shipped in the sdist or wheel | No | Yes |
| Result that matters | A recorded finding in `findings.md` | Pass or fail |
| Re-run when | A dependency floor moves, or a claim is doubted | Every change to our code |

The durable output is the written finding, not the script. Record what each probe established in
`findings.md`, dated and with the numbers — then fold the conclusion into the document that owns
it, in the same change, per the working agreement in `CLAUDE.md`.

## Hard rules

- **These files never run in CI, and never ship.** The sdist include list in `pyproject.toml`
  names only `src/`, `tests/` and the top-level documents, and pytest is pinned to `tests` by
  `testpaths`. Both guards already exist. Do not undo either.
- **Never name a probe `test_*.py` or `*_test.py`.** Those names get collected by pytest.
- **A probe prints measurements; it does not assert.** A probe that fails tells you nothing about
  our code, so it must not be able to fail a build. If a measurement matters enough to be
  enforced, it belongs in `tests/` as an assertion about our own output.
- **Never fold a probe's numbers into a test as expected values.** `CLAUDE.md` forbids
  manufacturing reference values, and a number measured from a dependency is a fact about that
  dependency's version, not about degree days.

## What is here

| Probe | Question |
| --- | --- |
| `probe_xarray_versions.py` | Which behaviours in `design.md` Appendix A hold across the supported xarray range, and where do they change? |

`run_across_versions.sh` builds a throwaway environment for one xarray version with `uv`, runs the
probe in it, prints the one-line signature, and deletes the environment. Compare signatures between
versions; any field that differs is a behaviour the design has to survive.

```bash
cd probes
./run_across_versions.sh 2025.10.0 ">=1.24" auto
```

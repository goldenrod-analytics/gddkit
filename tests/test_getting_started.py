"""The getting-started guide is executable, and its printed answers are checked.

**The guide is the first thing a new reader runs, so a broken line there is worse
than a broken line almost anywhere else** -- it fails for somebody who has no way
yet to tell their mistake from ours. It has already happened once: an example
referenced provenance attributes the array did not carry, so a reader following
along hit a `ParameterError` on a step the guide presented as working.

Two things are asserted, and the second is the one that decays.

**Every block runs.** The blocks share one namespace and run in order, because
that is how a reader meets them -- a name defined in the third block is used in
the seventh.

**The stated outputs are still true.** The guide writes results as a comment
under the call, and those comments are claims about this library that no compiler
checks. When the crossing output gained a cohort axis, every one of them silently
became wrong; they were corrected by hand, which is precisely the kind of step
that gets skipped next time.

The count of compared outputs is asserted too. A checker that silently matches
nothing reports a pass it has not earned, which is the failure mode the mutation
scripts in this repository are written to avoid.
"""

from __future__ import annotations

import ast
import pathlib
import re
import textwrap
import warnings
from typing import Any

import numpy as np
import pytest

GUIDE = pathlib.Path(__file__).resolve().parents[1] / "docs" / "getting-started.md"

#: Below this, assume the extraction broke rather than that the guide shrank.
#: Chosen well under the current count so ordinary editing does not trip it.
FEWEST_BLOCKS = 12
FEWEST_CHECKED_OUTPUTS = 4


def blocks() -> list[str]:
    if not GUIDE.exists():  # pragma: no cover - the guide is part of the repository
        pytest.fail(f"the getting-started guide is missing from {GUIDE}")
    raw = re.findall(r"```python\n(.*?)```", GUIDE.read_text(encoding="utf-8"), flags=re.DOTALL)
    # A block nested inside a list item is indented in the markdown source, which
    # is correct there and not valid Python on its own.
    found = [textwrap.dedent(block) for block in raw]
    assert len(found) >= FEWEST_BLOCKS, (
        f"only {len(found)} python blocks were extracted from the guide, which is "
        f"fewer than the {FEWEST_BLOCKS} expected -- the extraction is probably broken "
        f"rather than the guide being short, and a check that finds nothing passes "
        f"without having checked anything"
    )
    return found


def stated_output(lines: list[str], after: int) -> str | None:
    """The result a guide block claims, written as a comment under the call.

    Only a comment that looks like a value is read. The guide also writes prose
    comments, and comparing one of those against an array would fail for a reason
    that has nothing to do with the library.
    """
    if after >= len(lines):
        return None
    comment = lines[after].strip()
    if not comment.startswith("#"):
        return None
    body = comment.lstrip("#").strip()
    if not body:
        return None

    if body.startswith("["):
        # Read to the matching bracket rather than splitting on runs of spaces:
        # numpy pads columns with two spaces, so splitting cuts `[0.  0.5]` in
        # half and then reports the half as a mismatch.
        depth = 0
        for position, character in enumerate(body):
            depth += (character == "[") - (character == "]")
            if depth == 0:
                return body[: position + 1]
        return None  # unbalanced: the value is wrapped over several lines

    first = body.split()[0]
    return first if re.fullmatch(r"-?[\d.]+(e-?\d+)?", first) else None


def rendered(value: Any) -> set[str]:
    """Every way the guide might reasonably have printed this value.

    A numpy array is shown the way numpy prints it; a list of tuples the way
    Python does. Accepting either is what keeps this a check on the answer rather
    than on the type the guide happened to produce.
    """
    shown = {repr(value), str(value)}
    try:
        shown.add(str(np.asarray(value)))
    except Exception:  # noqa: BLE001 - not everything is array-like
        pass
    return shown


def test_every_block_in_the_guide_runs_and_its_stated_answers_are_still_true() -> None:
    shared: dict[str, Any] = {}
    compared = 0
    mismatches: list[str] = []

    with warnings.catch_warnings():
        # Warnings are not failures, and the guide deliberately shows calls that
        # raise one. A block that stops working still raises.
        warnings.simplefilter("ignore")

        for number, block in enumerate(blocks(), start=1):
            lines = block.splitlines()
            try:
                tree = ast.parse(block)
            except SyntaxError as error:  # pragma: no cover - a malformed block
                pytest.fail(f"block {number} of the guide is not valid Python: {error}")

            try:
                exec(compile(tree, f"<getting-started block {number}>", "exec"), shared)  # noqa: S102
            except Exception as error:
                first = next((line for line in lines if line.strip()), "")
                pytest.fail(
                    f"block {number} of the getting-started guide raised "
                    f"{type(error).__name__}: {error}\n"
                    f"  the block begins: {first.strip()[:90]}\n"
                    f"  a reader following the guide would hit this."
                )

            for node in tree.body:
                if not isinstance(node, ast.Expr):
                    continue
                claim = stated_output(lines, node.end_lineno or 0)
                if claim is None:
                    continue
                value = eval(  # noqa: S307
                    compile(ast.Expression(node.value), "<guide output>", "eval"), shared
                )
                compared += 1
                if claim not in rendered(value):
                    source = ast.get_source_segment(block, node) or "<expression>"
                    mismatches.append(
                        f"block {number}: {source.strip()[:70]}\n"
                        f"    the guide says {claim}\n"
                        f"    it now gives   {str(np.asarray(value))}"
                    )

    assert not mismatches, "the guide states answers the library no longer gives:\n" + "\n".join(
        mismatches
    )
    assert compared >= FEWEST_CHECKED_OUTPUTS, (
        f"only {compared} stated outputs were compared, fewer than the "
        f"{FEWEST_CHECKED_OUTPUTS} expected. The comment format the guide uses has "
        f"probably changed, so this test is now running the blocks without checking "
        f"any of their answers."
    )

# The shared documents, and where they live

Two documents govern **both** `gddkit` and `prism-climate`. Neither package owns them, and neither
should re-derive what they say.

| Document | Owns |
| --- | --- |
| `packaging-handoff.md` | build backend, `pyproject.toml`, Trusted Publishing, CI, versioning, release policy, repository hygiene — for both packages. §8 is the authoritative release sequencing. |
| `distribution-options.md` | the options behind that sequencing, and the reasoning. Partly superseded — read it after §8, not instead of it. |

## Where

There is **one copy**, in the `prism-climate` working tree:

```
prism-climate/docs/context/shared/
```

This repository reads that same directory at `docs/context/shared/`, through a filesystem junction.
It is not a second copy — editing either path edits the same file. That is deliberate: a document
claiming authority over two packages, kept twice, is a document that will eventually say two
different things.

## Why they are not in git

Both are gitignored, in both repositories, because they carry client context and business planning
that must never enter a history that goes public later.

The consequence to be clear about: **they are absent from a fresh clone.** A reference to
`docs/context/shared/packaging-handoff.md` is not a link the repository can honour on its own — the
files are notes on a machine, and they have to be brought across by hand. If the directory is empty,
that is what has happened; it is not a broken link.

Re-creating the junction on a machine that has both repositories side by side:

```powershell
New-Item -ItemType Junction `
  -Path   "<...>\gddkit\docs\context\shared" `
  -Target "<...>\prism-climate\docs\context\shared"
```

## What they say about release timing

Nothing is repeated here. Repository status and release sequencing are `packaging-handoff.md` §8's
to state, and a second copy of an answer is a second copy to go stale — which is exactly how the
wrong answer survived in both packages' `CLAUDE.md` until somebody ran `gh repo view`.

If you want to know whether either repository is public, or when either package ships: read §8, and
check the setting rather than the document.

# utfbundle

Packs a directory of text files into a single Python script, and unpacks
it back into an identical directory tree.

## Why

Some workflows only accept a single file, or a single block of pasted
text — a chat window, a text box in a web tool, a single attachment
field. If the thing you have is actually a small directory of files —
source, config, a few modules — that's awkward: pasting each file in
separately loses the directory structure, and a zip file isn't always
usable in a text-only context.

`utfbundle` writes a directory's contents into one `.py` file, with
each original file's path and content stored as plain text inside it.
Running that file writes every file back out, unchanged, to a directory
of your choosing. Packing and unpacking are inverses — nothing is
compressed or re-encoded in between.

## What it isn't

Not a general-purpose archiver. No compression, no binary file support,
no encryption. `tar` or `zip` already cover those. This is specifically
for the case where the constraint is "one plain text file, exactly
reversible."

## Requirements

- Python 3.8+
- [`pathspec`](https://pypi.org/project/pathspec/): `pip install pathspec`

## Quick start

Pack the current directory:

```bash
[python3] utfbundle
```

This writes `<dirname>_bundle.py` in the current directory.

Reconstruct the tree later by running the bundle:

```bash
python3 <dirname>_bundle.py
```

With no arguments, it writes back into `.`. Packing `.` and running the
resulting bundle from the same location are complements. Pass a path to
extract elsewhere instead:

```bash
python3 <dirname>_bundle.py /path/to/restore/into
```

You can also pack a specific directory rather than the current one:

```bash
[python3] utfbundle path/to/project -o project_bundle.py
```

Here, since a named directory was packed rather than `.`, the bundle's
default destination is a subdirectory named after it — running
`project_bundle.py` with no arguments elsewhere recreates
`path/to/project/` as `project/`.

## Choosing what's included: `.bundlespec`

By default, packing includes everything except common junk (`.git/`,
`node_modules/`, `target/`, `__pycache__/`, `.DS_Store`, prior bundle
files). To control this directly, add a `.bundlespec` file at the root
of the directory you're packing.

The syntax is `.gitignore`'s glob syntax, inverted. A
`.gitignore` excludes by default, so a bare line excludes and `!`
re-includes. A `.bundlespec` includes by default, so a bare line
**includes**, and `!` **excludes** something an earlier line already
matched:

```
# what to bundle
src/**
assets/**
Cargo.toml

# exceptions
!target/
!node_modules/
!*.log
!secrets.rs
```

Rules apply top to bottom; the last matching rule for a given path wins.
List broad includes first, then narrow with `!`.

## Command-line reference

```
[python3] utfbundle [src_dir] [-o bundle.py] [-s SPEC] [-p PATTERN ...] [-n NAME]
```

| Flag | Meaning |
|---|---|
| `src_dir` | Directory to pack. Defaults to `.` |
| `-o, --output` | Output bundle path. Defaults to `<name>_bundle.py` |
| `-s, --spec` | Path to a patterns file. Defaults to `<src_dir>/.bundlespec` if present |
| `-p, --pattern` | An extra pattern, may be repeated; applied after the spec file |
| `-n, --project-name` | Name used for the bundle file and default extract destination |

## Limitations

- **Text only.** Binary files are skipped with a warning.
- **No secret-scanning.** It bundles whatever the patterns match. Keep
  credentials and `.env` files out via `.bundlespec`, the same way you
  would for a commit.
- **No compression.** Bundle size is roughly the sum of the included
  files' sizes.

## License

MIT

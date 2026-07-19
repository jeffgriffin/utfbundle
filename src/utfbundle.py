#!/usr/bin/env python3
"""
utfbundle   
Build a self-extracting bundle script from a source directory tree.

The bundle it produces is a drop-in sibling of tectonos_bevy_extract.py:
a FILES = [(relative_path, kind, content), ...] list plus an extract()
function, so it can be uploaded as a single plaintext file, or run with 
`python3 bundle.py [dest]` to recreate the tree. `kind` is "text" for 
UTF-8-decodable files (content stored as a readable string literal) 
or "b64" for anything else (content stored as base64, decoded losslessly 
on extract).

Requires: pip install pathspec

------------------------------------------------------------------------
USAGE
------------------------------------------------------------------------
  [python3] utfbundle [src_dir] [-o bundle.py] [-s SPEC] [-p PATTERN ...] [-n NAME]

  src_dir            Directory to pack (default: current directory)
  -o, --output       Output bundle path (default: <src_dir_name>_bundle.py)
  -s, --spec         Patterns file (default: <src_dir>/.bundlespec if present)
  -p, --pattern      Extra pattern, may be repeated; applied after the spec
  -n, --project-name Name for the bundle file/dest (default: src_dir's name)

------------------------------------------------------------------------
PATTERN SYNTAX (gitignore glob syntax, inverted)
------------------------------------------------------------------------
A .gitignore's job is to exclude, so a bare pattern there excludes and
`!` re-includes. A .bundlespec's job is the opposite — to say what to
include: a bare pattern INCLUDES, and `!` EXCLUDES a match that an 
earlier pattern already included.

  src/**              include everything under src/
  *.rs                include any .rs file anywhere
  Cargo.toml           include this file at the root
  !src/**/*.test.rs   exclude test files a broader include pulled in
  !target/            exclude a directory entirely, even if some
                       other pattern would include it

Every file starts EXCLUDED. Rules apply top to bottom — spec file first,
then --pattern flags in order — and the last match wins, so list broad
includes first and narrow them with `!` afterward.

If no .bundlespec is found and no -s is given, the default is:
  **
  !.git/
  !__pycache__/
  !*.pyc
  !target/
  !node_modules/
  !.DS_Store
  !*_bundle.py
i.e. "include everything except common junk."
"""

__version__ = "0.1.0"

import argparse
import base64
import os
import sys

from pathspec.patterns.gitwildmatch import GitIgnoreSpecPattern

DEFAULT_PATTERNS = [
    "**",
    "!.git/",
    "!__pycache__/",
    "!*.pyc",
    "!target/",
    "!node_modules/",
    "!.DS_Store",
    "!*_bundle.py",
]


class Pattern:
    """One line of a .bundlespec.

    Wraps pathspec's gitignore-glob compiler. Its `.include` flag maps
    directly onto our inversion: pathspec sets `include=True` for
    a normal (unprefixed) pattern and `False` for a `!`-prefixed one —
    exactly our own bare=include, `!`=exclude scheme — so
    `self.exclude = not compiled.include` is the entire adapter.
    """

    def __init__(self, raw):
        self.raw = raw.rstrip("\n")
        compiled = GitIgnoreSpecPattern(self.raw)
        self.exclude = not compiled.include
        self._regex = compiled.regex

    def matches(self, relpath):
        return self._regex is not None and self._regex.match(relpath) is not None


def load_patterns(spec_path, extra_patterns):
    patterns = []
    if spec_path and os.path.isfile(spec_path):
        with open(spec_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                patterns.append(Pattern(line))
    elif spec_path is None:
        patterns = [Pattern(line) for line in DEFAULT_PATTERNS]
    patterns += [Pattern(p) for p in (extra_patterns or [])]
    return patterns


def is_included(relpath, patterns):
    """Every path starts excluded; the last matching pattern decides."""
    included = False
    for pat in patterns:
        if pat.matches(relpath):
            included = not pat.exclude
    return included


def dir_is_hard_excluded(rel_dir, patterns):
    """Whether to prune a directory from the walk entirely.

    Since the default state is "excluded", we can't prune on "not
    included" — an unmatched directory may still contain files a later
    include pattern pulls in. We only prune when a pattern explicitly
    EXCLUDES the directory itself (a `!some/dir/`-style rule).
    """
    excluded = False
    for pat in patterns:
        if pat.matches(rel_dir) or pat.matches(rel_dir + "/"):
            excluded = pat.exclude
    return excluded


def collect_files(src_dir, patterns):
    """Return sorted list of relative (posix-style) file paths to include."""
    results = []
    for root, dirs, files in os.walk(src_dir):
        rel_root = os.path.relpath(root, src_dir)
        rel_root = "" if rel_root == "." else rel_root.replace(os.sep, "/")

        kept_dirs = []
        for d in dirs:
            rel_d = f"{rel_root}/{d}" if rel_root else d
            if not dir_is_hard_excluded(rel_d, patterns):
                kept_dirs.append(d)
        dirs[:] = kept_dirs

        for fname in files:
            rel_f = f"{rel_root}/{fname}" if rel_root else fname
            if is_included(rel_f, patterns):
                results.append(rel_f)
    return sorted(results)


def encode_file_literal(content):
    """Render `content` as a Python string literal for the bundle.

    Prefers a readable triple-double-quoted block (backslashes escaped so
    the extracted bytes are exact). Falls back to repr() if the content
    contains a triple-quote or ends in a bare double-quote, either of
    which would break the block form.
    """
    if '"""' in content or content.rstrip("\n").endswith('"'):
        return repr(content)
    escaped = content.replace("\\", "\\\\")
    return '"""\\\n' + escaped + '"""'


BUNDLE_HEADER = '''#!/usr/bin/env python3
"""
{bundle_name}
Self-extracting bundle for {project_name}.

Usage:
  python3 {bundle_name}            # extract into {default_dest_display}
  python3 {bundle_name} <dest>     # extract into <dest>/

Generated by utfbundle. Text files are stored as plain string literals
between delimiters. Files that aren't valid UTF-8 are stored as base64 instead ("b64"
kind) and decoded losslessly on extract, in addition to running this
script to recreate the tree on disk.
"""

import base64, os, sys

# ===========================================================================
# FILE BUNDLE
# Each entry: (relative_path, kind, content)
#   kind "text" -> content is the file's exact text, ready to write as-is
#   kind "b64"  -> content is base64; decode to bytes before writing
# ===========================================================================

FILES = [
'''

BUNDLE_FOOTER = ''']

# ===========================================================================
# EXTRACTOR
# ===========================================================================

def extract(dest={default_dest_repr}):
    for rel_path, kind, content in FILES:
        out = os.path.join(dest, rel_path)
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        if kind == "text":
            with open(out, 'w', encoding='utf-8') as f:
                f.write(content)
        else:
            with open(out, 'wb') as f:
                f.write(base64.b64decode(content))
        print(f'  wrote {{out}}')
    print(f'Done. {{len(FILES)}} files extracted to {{dest!r}}.')

if __name__ == '__main__':
    dest = sys.argv[1] if len(sys.argv) > 1 else {default_dest_repr}
    extract(dest)
'''


def write_bundle(out_path, project_name, default_dest, files_with_content):
    bundle_name = os.path.basename(out_path)
    default_dest_display = "./" if default_dest == "." else f"./{default_dest}/"
    with open(out_path, "w", encoding="utf-8") as out:
        out.write(
            BUNDLE_HEADER.format(
                bundle_name=bundle_name,
                project_name=project_name,
                default_dest_display=default_dest_display,
            )
        )
        for rel_path, kind, content in files_with_content:
            out.write("    # " + "-" * 72 + "\n")
            out.write(f"    # {rel_path} ({kind})\n")
            out.write("    # " + "-" * 72 + "\n")
            out.write("    (\n")
            out.write(f"        {rel_path!r},\n")
            out.write(f"        {kind!r},\n")
            if kind == "text":
                literal = encode_file_literal(content)
                # Only the opening marker gets indented — the rest of
                # `literal` is the literal string *value* (it may contain
                # real newlines from the line-continuation trick), so it
                # must not be reindented line-by-line or the indentation
                # would become part of the extracted file's content.
                out.write("        " + literal)
            else:  # "b64" — plain repr is fine, it's just an ascii string
                out.write("        " + repr(content))
            out.write(",\n    ),\n\n")
        out.write(BUNDLE_FOOTER.format(default_dest_repr=repr(default_dest)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src_dir", nargs="?", default=".", help="Directory to pack (default: current directory)")
    ap.add_argument("-o", "--output", help="Output bundle path (default: <src_dir_name>_bundle.py)")
    ap.add_argument("-s", "--spec", help="Patterns file (default: <src_dir>/.bundlespec if present)")
    ap.add_argument("-p", "--pattern", action="append", default=[], help="Extra pattern, may be repeated")
    ap.add_argument("-n", "--project-name", help="Name for the bundle file/dest (default: src_dir's name)")
    args = ap.parse_args()

    src_dir = os.path.abspath(args.src_dir)
    if not os.path.isdir(src_dir):
        print(f"error: not a directory: {src_dir}", file=sys.stderr)
        sys.exit(1)

    project_name = args.project_name or os.path.basename(src_dir.rstrip("/")) or "bundle"

    # Pack and extract are complements: `utfbundle` with no args packs
    # the current directory, so running the resulting bundle with no args
    # writes straight back into the current directory, not a subdirectory
    # one level deeper. Only default to a named subdirectory when a
    # *specific* directory (other than cwd) was packed.
    default_dest = "." if src_dir == os.path.abspath(".") else project_name
    out_path = args.output or f"{project_name}_bundle.py"

    spec_path = args.spec
    if spec_path is None:
        candidate = os.path.join(src_dir, ".bundlespec")
        spec_path = candidate if os.path.isfile(candidate) else None

    patterns = load_patterns(spec_path, args.pattern)
    rel_files = collect_files(src_dir, patterns)

    if not rel_files:
        print("warning: no files matched — check your patterns", file=sys.stderr)

    files_with_content = []
    for rel in rel_files:
        abs_path = os.path.join(src_dir, rel)
        try:
            with open(abs_path, "r", encoding="utf-8") as f:
                content = f.read()
            files_with_content.append((rel, "text", content))
        except UnicodeDecodeError:
            print(f"stored as binary (not valid UTF-8): {rel}", file=sys.stderr)
            with open(abs_path, "rb") as f:
                raw = f.read()
            content = base64.b64encode(raw).decode("ascii")
            files_with_content.append((rel, "b64", content))

    write_bundle(out_path, project_name, default_dest, files_with_content)
    print(f"Packed {len(files_with_content)} files from {src_dir!r} into {out_path!r}.")
    print(f"  running the bundle with no args extracts into: {default_dest!r}")
    print(f"  using spec: {spec_path}" if spec_path else "  using built-in default patterns (no .bundlespec found)")


if __name__ == "__main__":
    main()

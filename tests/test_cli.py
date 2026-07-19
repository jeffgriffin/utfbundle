"""Smoke tests for utfbundle: pack a temp tree (text + binary), run the
bundle, diff the results byte-for-byte."""

import base64
import filecmp
import subprocess
import sys
from pathlib import Path

from utfbundle import collect_files, load_patterns, write_bundle


def _make_sample_tree(root: Path):
    (root / "src").mkdir()
    (root / "src" / "main.py").write_text("print('hi')\n")
    (root / "README.md").write_text("# sample\n")
    # a genuinely non-UTF-8 binary file to exercise the "b64" path
    (root / "logo.png").write_bytes(bytes(range(256)) * 4)
    (root / ".git").mkdir()
    (root / ".git" / "config").write_text("ignored\n")


def _read_entry(path: Path):
    """Read a file the same way cli.main() does: text if possible, else b64."""
    try:
        return "text", path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return "b64", base64.b64encode(path.read_bytes()).decode("ascii")


def test_pack_and_extract_round_trip(tmp_path):
    src = tmp_path / "project"
    src.mkdir()
    _make_sample_tree(src)

    patterns = load_patterns(None, [])
    rel_files = collect_files(str(src), patterns)
    assert "src/main.py" in rel_files
    assert "README.md" in rel_files
    assert "logo.png" in rel_files
    assert not any(f.startswith(".git/") for f in rel_files)

    files_with_content = [(rel, *_read_entry(src / rel)) for rel in rel_files]
    bundle_path = tmp_path / "project_bundle.py"
    write_bundle(str(bundle_path), "project", "restored", files_with_content)

    dest = tmp_path / "restored"
    subprocess.run([sys.executable, str(bundle_path), str(dest)], check=True)

    for rel in rel_files:
        assert filecmp.cmp(src / rel, dest / rel, shallow=False)

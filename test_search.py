"""Offline tests using disposable, fictional notes."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import search


class SearchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / "notes"
        self.root.mkdir()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text if isinstance(text, bytes) else text.encode())
        return path

    def run_query(self, query, *options, root=None):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = search.main([str(self.root if root is None else root), query, *options])
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def test_nested_literal_and_lines(self):
        self.write("plans/Story.MD", "Orchard\r\nTag [A] ready")
        self.write("other.TXT", "Tag [A] and [A]")
        self.write("more.csv", "[A]")
        code, out, err = self.run_query("[a]")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out.splitlines(), ["other.TXT:1  Tag [A] and [A]",
                                            "plans/Story.MD:2  Tag [A] ready"])

    def test_casefold_and_normalization(self):
        self.write("map.txt", "\ufeffStraße\nCafe\u0301")
        self.assertIn("Straße", self.run_query("STRASSE")[1])
        self.assertIn("Café", self.run_query("CAFÉ")[1])

    def test_no_match(self):
        self.write("story.txt", "red\napple")
        self.assertEqual(self.run_query("red apple")[:2], (1, ""))

    def test_skip_hidden_and_private_names(self):
        for name in (".work/a.txt", ".note.md", "node_modules/README.md",
                     "private-key.txt", "api key.md", "secrets.txt", "passwords.md"):
            self.write(name, "orchard")
        with patch.object(search, "read_note", side_effect=AssertionError):
            self.assertEqual(self.run_query("orchard")[:2], (1, ""))

    def test_skips_symlinks_and_refuses_linked_roots(self):
        outside = self.base / "outside"
        outside.mkdir()
        (outside / "note.md").write_bytes(b"orchard")
        try:
            (self.root / "cross").symlink_to(outside, target_is_directory=True)
            (self.root / "linked.md").symlink_to(outside / "note.md")
        except OSError:
            self.skipTest("Creating symlinks requires permission on this machine")
        self.assertEqual(self.run_query("orchard")[:2], (1, ""))
        self.assertEqual(self.run_query("orchard", root=self.root / "cross")[0], 2)

    def test_windows_flags(self):
        for attr in (stat.FILE_ATTRIBUTE_SYSTEM, stat.FILE_ATTRIBUTE_HIDDEN,
                     stat.FILE_ATTRIBUTE_REPARSE_POINT):
            info = SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=attr)
            self.assertTrue(search.excluded(Path("notes"), info))

    def test_disallow_broad_or_invalid_folders(self):
        for root in ("", self.root.anchor, self.root / "..", self.root / "missing",
                     "//host/share", self.write("file.md", "notes")):
            self.assertEqual(self.run_query("notes", root=root)[0], 2)

    def test_invalid_input(self):
        for q in ("  ", "x" * 129, "a\nb"):
            self.assertEqual(self.run_query(q)[0], 2)
        for n in ("0", "-2", "101"):
            self.assertEqual(self.run_query("day", "--limit", n)[0], 2)

    def test_binary_utf8_and_oversized_files(self):
        self.write("a.txt", b"orchard\x00")
        self.write("b.txt", b"orchard\xff")
        self.write("c.txt", b"orchard" + b" " * search.MAX_FILE)
        code, out, err = self.run_query("orchard")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("Skipped 3", err)

    def test_resource_limits(self):
        self.write("notes.md", "orchard\norchard")
        self.write("nested/a.md", "orchard")
        code, out, err = self.run_query("orchard", "--limit", "1")
        self.assertEqual((code, len(out.splitlines())), (0, 1))
        self.assertIn("limit reached", err)
        for key in ("MAX_TOTAL", "MAX_ENTRIES"):
            with patch.object(search, key, 1):
                self.assertEqual(self.run_query("orchard")[0], 2)
        with patch.object(search, "MAX_DEPTH", 0):
            self.assertEqual(len(self.run_query("orchard")[1].splitlines()), 2)

    def test_bounded_clean_output_and_no_changes(self):
        path = self.write("story.md", "ß" * 500 + "orchard\x1b[2J" + "x" * 1500)
        original = path.read_bytes()
        code, out, _ = self.run_query("orchard")
        self.assertEqual(code, 0)
        self.assertIn("orchard", out)
        self.assertNotIn("\x1b", out)
        self.assertLess(len(out), 160)
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(list(self.root.iterdir()), [path])


if __name__ == "__main__":
    unittest.main()

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scrapelib.package import package, parse_r18  # noqa: E402


class PackageTests(unittest.TestCase):
    def test_parse_r18(self):
        self.assertEqual(parse_r18("1,3-5,9"), {1, 3, 4, 5, 9})
        self.assertEqual(parse_r18(""), set())

    def test_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "clean"
            out = Path(tmp) / "content"
            src.mkdir()
            (src / "chapter-001.txt").write_text("Alpha & beta.\n\nSecond <line>.\n", encoding="utf-8")
            (src / "chapter-002.txt").write_text("Gamma.\n", encoding="utf-8")
            (src / "titles.json").write_text('{"1": "The Start", "2": "Next"}', encoding="utf-8")

            res = package(
                src=str(src), out=str(out), slug="demo", title="Demo", author="A",
                book=49, summary="Summary", r18="2",
            )
            self.assertEqual(res["chapters"], 2)
            one = (out / "chapter-001.md").read_text(encoding="utf-8")
            two = (out / "chapter-002.md").read_text(encoding="utf-8")
            index = (out / "_index.md").read_text(encoding="utf-8")
            self.assertIn('title = "Chapter 1: The Start"', one)
            self.assertIn("Alpha &amp; beta.", one)
            self.assertIn("Second &lt;line&gt;.", one)
            self.assertIn('[R18]', two)
            self.assertIn("book_number = 49", index)
            self.assertIn('sort_by = "weight"', index)


if __name__ == "__main__":
    unittest.main()

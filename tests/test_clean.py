import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scrapelib.clean import clean_paragraphs, clean_text, extract_body, extract_title  # noqa: E402

ADAPTER = {
    "content_start": ['id="content"'],
    "content_end": ['<div class="box-notification'],
    "title_patterns": ['<span[^>]*class="[^"]*chapter-title[^"]*"[^>]*>(.*?)</span>'],
    "strip_tags": ["script", "style"],
    "watermark_patterns": [r"novelfire(?:\.com)?"],
}


class CleanTests(unittest.TestCase):
    def setUp(self):
        self.html = (Path(__file__).parent / "fixtures" / "chapter.html").read_text(encoding="utf-8")

    def test_title(self):
        self.assertEqual(extract_title(self.html, ADAPTER, 7), "Chapter 7: The Long Road")

    def test_extract_and_clean(self):
        paras = extract_body(self.html, ADAPTER)
        self.assertTrue(any("real first paragraph" in p for p in paras))
        self.assertFalse(any("alert('nope')" in p for p in paras))

        out, rep = clean_paragraphs(paras, 7, adapter=ADAPTER)
        joined = "\n".join(out)
        self.assertIn("real first paragraph", joined)
        self.assertIn("& a <tag>", joined)
        self.assertIn("third real paragraph", joined)
        self.assertNotIn("Chapter 7", joined.splitlines()[0])
        self.assertNotIn("Patreon", joined)
        self.assertNotIn("utm_source", joined)
        self.assertNotIn("NovelFire", joined)
        self.assertNotIn("***", joined)
        self.assertGreater(rep["removed"]["separator"] + rep["removed"]["note"], 0)

    def test_keeps_notes_when_asked(self):
        paras = extract_body(self.html, ADAPTER)
        out, _ = clean_paragraphs(paras, 7, adapter=ADAPTER, keep_notes=True)
        self.assertTrue(any("Patreon" in p for p in out))

    def test_short_flag(self):
        _, rep = clean_text("only a few words", 1)
        self.assertTrue(rep["short"])


if __name__ == "__main__":
    unittest.main()

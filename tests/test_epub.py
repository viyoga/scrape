import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scrapelib.epub import convert, read_epub  # noqa: E402

CONTAINER = """<?xml version="1.0"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>
"""

OPF = """<?xml version="1.0"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:title>Test Book</dc:title>
    <dc:creator>Author X</dc:creator>
  </metadata>
  <manifest>
    <item id="c1" href="ch1.xhtml" media-type="application/xhtml+xml"/>
    <item id="c2" href="ch2.xhtml" media-type="application/xhtml+xml"/>
    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
  </manifest>
  <spine>
    <itemref idref="c1"/>
    <itemref idref="c2"/>
  </spine>
</package>
"""

LONG = (
    "This is a sufficiently long paragraph so that the extractor treats the "
    "document as real prose rather than navigation or front matter. " * 3
)

CH1 = "<html><body><h1>Chapter 1: Start</h1><p>%s</p><p>%s</p></body></html>" % (LONG, LONG)
CH2 = (
    "<html><body><h2>Chapter 2: Middle</h2><p>%s</p>"
    "<h2>Chapter 3: End</h2><p>%s</p></body></html>" % (LONG, LONG)
)
NAV = "<html><body><nav><a href='ch1.xhtml'>1</a></nav></body></html>"


def make_epub(path):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", CONTAINER)
        z.writestr("OEBPS/content.opf", OPF)
        z.writestr("OEBPS/ch1.xhtml", CH1)
        z.writestr("OEBPS/ch2.xhtml", CH2)
        z.writestr("OEBPS/nav.xhtml", NAV)


class EpubTests(unittest.TestCase):
    def test_read_and_split(self):
        with tempfile.TemporaryDirectory() as tmp:
            epub = Path(tmp) / "book.epub"
            make_epub(epub)
            data = read_epub(epub)
            self.assertEqual(data["title"], "Test Book")
            self.assertEqual(data["author"], "Author X")
            self.assertEqual(len(data["chapters"]), 3)

    def test_convert_writes_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            epub = Path(tmp) / "book.epub"
            out = Path(tmp) / "out"
            make_epub(epub)
            title, author, n = convert(str(epub), str(out))
            self.assertEqual((title, author, n), ("Test Book", "Author X", 3))
            files = sorted(p.name for p in out.glob("chapter-*.txt"))
            self.assertEqual(files, ["chapter-001.txt", "chapter-002.txt", "chapter-003.txt"])
            self.assertIn("sufficiently long", (out / "chapter-001.txt").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

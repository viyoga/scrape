import os
import re
import zipfile
import xml.etree.ElementTree as ET

from .clean import html_to_paragraphs, strip_tags
from .util import write_json, write_text

SKIP_NAME = re.compile(r"(?:^|/)(?:nav|toc|contents|cover|titlepage|title-page|copyright)(?:[.\-_/]|$)", re.I)
HEADING = re.compile(r"<h([1-3])\b[^>]*>(.*?)</h\1>", re.S | re.I)
CHAPTERISH = re.compile(r"(?:chapter|ch\.?|part|book|volume|prologue|epilogue|interlude|\d+)", re.I)


def _ln(tag):
    return tag.rsplit("}", 1)[-1].lower()


def _first_text(root, name):
    for el in root.iter():
        if _ln(el.tag) == name and (el.text or "").strip():
            return re.sub(r"\s+", " ", el.text).strip()
    return ""


def _doc_title(raw):
    m = re.search(r"<h[12]\b[^>]*>(.*?)</h[12]>", raw, re.S | re.I)
    if not m:
        m = re.search(r"<title\b[^>]*>(.*?)</title>", raw, re.S | re.I)
    if not m:
        return ""
    return re.sub(r"\s+", " ", strip_tags(m.group(1))).strip()


def _split_doc(raw):
    heads = list(HEADING.finditer(raw))
    chapter_heads = [m for m in heads if CHAPTERISH.match(strip_tags(m.group(2)).strip())]
    if len(chapter_heads) < 2:
        return None
    segments = []
    for i, m in enumerate(chapter_heads):
        start = m.start()
        end = chapter_heads[i + 1].start() if i + 1 < len(chapter_heads) else len(raw)
        segments.append((re.sub(r"\s+", " ", strip_tags(m.group(2))).strip(), raw[start:end]))
    return segments


def read_epub(path):
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        if "META-INF/container.xml" not in names:
            raise ValueError("not an EPUB (missing container.xml): %s" % path)
        container = ET.fromstring(z.read("META-INF/container.xml"))
        rootfile = ""
        for el in container.iter():
            if _ln(el.tag) == "rootfile":
                rootfile = el.get("full-path") or ""
                break
        if not rootfile or rootfile not in names:
            raise ValueError("EPUB has no readable OPF: %s" % path)

        opf = ET.fromstring(z.read(rootfile))
        title = _first_text(opf, "title")
        author = _first_text(opf, "creator")

        manifest = {}
        nav_ids = set()
        for el in opf.iter():
            if _ln(el.tag) != "item":
                continue
            iid = el.get("id")
            href = el.get("href")
            if iid and href:
                manifest[iid] = href
                if "nav" in (el.get("properties") or "").split():
                    nav_ids.add(iid)

        spine = []
        for el in opf.iter():
            if _ln(el.tag) == "itemref":
                idref = el.get("idref")
                if idref and idref in manifest and idref not in nav_ids:
                    spine.append(manifest[idref])

        base = os.path.dirname(rootfile)
        chapters = []
        for href in spine:
            full = os.path.normpath(os.path.join(base, href)).replace("\\", "/")
            if full not in names:
                continue
            raw = z.read(full).decode("utf-8", "replace")
            raw = re.sub(r"<(?:script|style)\b.*?</(?:script|style)>", "", raw, flags=re.S | re.I)
            segments = _split_doc(raw)
            if segments:
                for htitle, segment in segments:
                    paras = html_to_paragraphs(segment)
                    text = "\n\n".join(paras)
                    if len(text) >= 150:
                        chapters.append({"title": htitle, "paras": paras, "href": full})
                continue
            paras = html_to_paragraphs(raw)
            text = "\n\n".join(paras)
            if len(text) < 150:
                continue
            if SKIP_NAME.search(full) and len(paras) < 8:
                continue
            chapters.append({"title": _doc_title(raw), "paras": paras, "href": full})

        return {"title": title, "author": author, "chapters": chapters}


def save_chapters(chapters, out_dir, start=1):
    titles = {}
    for i, ch in enumerate(chapters, start):
        body = "\n\n".join(ch["paras"]).strip()
        write_text(os.path.join(out_dir, "chapter-%03d.txt" % i), body + "\n")
        if ch.get("title"):
            titles[str(i)] = ch["title"]
    write_json(os.path.join(out_dir, "titles.json"), titles)
    return titles


def convert(path, out_dir, start=1):
    data = read_epub(path)
    titles = save_chapters(data["chapters"], out_dir, start=start)
    write_json(
        os.path.join(out_dir, "epub.json"),
        {
            "source": os.path.abspath(path),
            "title": data["title"],
            "author": data["author"],
            "chapters": len(data["chapters"]),
            "titles": titles,
        },
    )
    return data["title"], data["author"], len(data["chapters"])

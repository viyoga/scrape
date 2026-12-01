import html
import re
from html.parser import HTMLParser

BLOCK = {
    "p", "div", "br", "h1", "h2", "h3", "h4", "h5", "h6", "li",
    "blockquote", "section", "article", "tr", "td", "pre", "figure",
}
SKIP = {"script", "style", "noscript", "svg", "math", "iframe", "ins", "form"}

DEFAULT_SEPARATORS = re.compile(r"^(?:[~*=_•·]{1,}|[\u2014\u2013\-]{2,}|\.{3,})$")
URL_RE = re.compile(r"https?://|www\.|utm_[a-z]+=", re.I)

DEFAULT_NOTE_PATTERNS = [
    r"\bpatreon\b", r"\bko-?fi\b", r"\bbuymeacoffee\b", r"\bpaypal\b",
    r"\bnovel(?:fire|phoenix|bin|updates)\b", r"\broyal\s*road\b",
    r"\bscribble\s*hub\b", r"\bwebnovel\b",
    r"support\s+(?:me|the\s+author)", r"\bread\s+(?:more|latest|ahead)\b",
    r"\ball\s+rights\s+reserved\b", r"\bjoin\s+(?:my|our)\s+discord\b",
    r"\bfollow\s+(?:me|the\s+author)\b", r"\bleave\s+a\s+(?:comment|review)\b",
    r"\b(?:character|spicy|alice'?s|aliza'?s)\s+art\b",
    r"\bart\s+(?:will\s+be|is)\s+(?:released|posted|below)\b",
    r"\bcomment\s+in\s+this\s+chapter\b", r"\bprivate\s+message\s+me\b",
    r"\bmy\s+(?:other\s+)?(?:novel|website|site)\b",
    r"\blet\s+me\s+know\s+if\s+there\s+(?:are|is)\s+any",
    r"\btell\s+me\s+if\s+you\s+find\s+any",
]

DEFAULT_WATERMARKS = [
    r"novelfire(?:\.com)?", r"novelphoenix(?:\.com)?", r"novelbin(?:\.com)?",
    r"read\s+at\s+novel[^\s.,;]+", r"visit\s+novel[^\s.,;]+",
]


class ParaParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.paras = []
        self.buf = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in SKIP:
            self.skip += 1
            return
        if tag == "br":
            self.flush()
            return
        if tag in BLOCK:
            self.flush()

    def handle_startendtag(self, tag, attrs):
        if tag.lower() == "br":
            self.flush()

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in SKIP:
            if self.skip:
                self.skip -= 1
            return
        if tag in BLOCK:
            self.flush()

    def handle_data(self, data):
        if not self.skip:
            self.buf.append(data)

    def flush(self):
        text = re.sub(r"\s+", " ", "".join(self.buf)).strip()
        self.buf = []
        if text:
            self.paras.append(text)

    def close(self):
        try:
            super().close()
        finally:
            self.flush()


def html_to_paragraphs(fragment):
    p = ParaParser()
    p.feed(fragment or "")
    p.close()
    return p.paras


def strip_tags(fragment):
    return re.sub(r"<[^>]+>", "", fragment or "")


def normalize_title(raw, n, r18=False):
    raw = re.sub(r"\s+", " ", html.unescape(strip_tags(raw or ""))).strip()
    raw = re.sub(r"^0*%d\s*[:\-\u2013\u2014.)]\s*" % n, "", raw)
    raw = re.sub(r"^(?:chapter|ch\.?|episode)\s*0*%d\b\s*[:\-\u2013\u2014.)]?\s*" % n, "", raw, flags=re.I)
    raw = raw.strip(" -:\u2013\u2014")
    r18_tag = "[R18]" if re.search(r"\[\s*r\s*18\s*\]", raw, re.I) else ""
    raw = re.sub(r"\[\s*r\s*18\s*\]", "", raw, flags=re.I).strip()
    if r18 and not r18_tag:
        r18_tag = "[R18]"
    if raw:
        title = "Chapter %d: %s" % (n, raw)
    else:
        title = "Chapter %d" % n
    return (title + " " + r18_tag).strip()


def extract_title(page, adapter, n):
    for pat in adapter.get("title_patterns", []):
        m = re.search(pat, page, re.S | re.I)
        if m:
            return normalize_title(m.group(1), n)
    return "Chapter %d" % n


def _tag_start(page, marker, before):
    i = page.find(marker, before)
    if i < 0:
        return -1
    lt = page.rfind("<", 0, i)
    return lt if lt >= 0 else i


def extract_body(page, adapter):
    start = -1
    for marker in adapter.get("content_start", []):
        start = _tag_start(page, marker, 0)
        if start >= 0:
            break
    if start < 0:
        for pat in (
            r"<article\b[^>]*>",
            r"<div\b[^>]*(?:id|class)=\"[^\"]*(?:content|entry|chapter|read|story)[^\"]*\"[^>]*>",
        ):
            m = re.search(pat, page, re.I)
            if m:
                start = m.start()
                break
    if start < 0:
        start = 0

    end = len(page)
    for marker in adapter.get("content_end", []):
        i = page.find(marker, start)
        if i >= 0:
            end = min(end, i)

    frag = page[start:end]
    for tag in adapter.get("strip_tags", ["script", "ins", "iframe", "style"]):
        frag = re.sub(r"<%s\b.*?</%s>" % (tag, tag), "", frag, flags=re.S | re.I)
    return html_to_paragraphs(frag)


def _note_like(text, patterns):
    return any(re.search(p, text, re.I) for p in patterns)


def clean_paragraphs(paras, n, *, adapter=None, keep_notes=False, min_chars=300):
    adapter = adapter or {}
    notes = [] if keep_notes else (DEFAULT_NOTE_PATTERNS + adapter.get("drop_patterns", []))
    watermarks = DEFAULT_WATERMARKS + adapter.get("watermark_patterns", [])
    removed = {"heading": 0, "separator": 0, "note": 0, "url": 0, "empty": 0}
    out = []

    heading_re = re.compile(
        r"^\*{0,2}\s*(?:chapter|ch\.?)\s*0*%d\b[^\n]{0,120}$" % n, re.I
    )

    trimmed = list(paras)
    while trimmed and heading_re.match(trimmed[0]):
        trimmed.pop(0)
        removed["heading"] += 1

    for p in trimmed:
        p = re.sub(r"\s+", " ", p).strip()
        for w in watermarks:
            p = re.sub(w, "", p, flags=re.I)
        p = re.sub(r"\s+", " ", p).strip()
        if not p:
            removed["empty"] += 1
            continue
        if DEFAULT_SEPARATORS.match(p):
            removed["separator"] += 1
            continue
        if URL_RE.search(p) and len(p) < 600:
            removed["url"] += 1
            continue
        if notes and len(p) < 700 and _note_like(p, notes):
            removed["note"] += 1
            continue
        out.append(p)

    while out and (DEFAULT_SEPARATORS.match(out[-1]) or (notes and len(out[-1]) < 700 and _note_like(out[-1], notes))):
        out.pop()
        removed["separator"] += 1

    joined = "\n\n".join(out)
    report = {
        "kept": len(out),
        "chars": len(joined),
        "removed": removed,
        "short": len(joined) < min_chars,
    }
    return out, report


def clean_text(raw, n, adapter=None, keep_notes=False, min_chars=300):
    paras = [p.strip() for p in re.split(r"\n\s*\n", raw or "") if p.strip()]
    return clean_paragraphs(paras, n, adapter=adapter, keep_notes=keep_notes, min_chars=min_chars)


def clean_directory(src, out, adapter=None, keep_notes=False, min_chars=300):
    import glob
    import os

    from .util import write_json, write_text

    files = sorted(glob.glob(os.path.join(src, "chapter-*.txt")))
    if not files:
        raise SystemExit("clean: no chapter-*.txt found in %s" % src)
    report = {"source": os.path.abspath(src), "chapters": [], "short": [], "removed": {}}
    for f in files:
        m = re.search(r"chapter-(\d+)\.txt$", f)
        if not m:
            continue
        n = int(m.group(1))
        raw = open(f, encoding="utf-8", errors="replace").read()
        paras, rep = clean_text(
            raw, n, adapter=adapter, keep_notes=keep_notes, min_chars=min_chars
        )
        write_text(os.path.join(out, "chapter-%03d.txt" % n), "\n\n".join(paras) + "\n")
        report["chapters"].append({"chapter": n, **rep})
        if rep["short"]:
            report["short"].append(n)
        for k, v in rep["removed"].items():
            report["removed"][k] = report["removed"].get(k, 0) + v
    report["count"] = len(report["chapters"])
    report["removed_total"] = sum(report["removed"].values())
    write_json(os.path.join(out, "clean-report.json"), report)
    return report

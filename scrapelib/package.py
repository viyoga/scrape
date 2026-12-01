import glob
import json
import os
import re
from pathlib import Path

from .util import read_json, write_text


def parse_r18(spec):
    out = set()
    for part in (spec or "").replace(" ", "").split(","):
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            out.update(range(int(a), int(b) + 1))
        else:
            out.add(int(part))
    return out


def _toml(s):
    return json.dumps(s or "", ensure_ascii=False)


def html_escape_para(p):
    return p.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def load_titles(*candidates):
    merged = {}
    for cand in candidates:
        if not cand:
            continue
        if isinstance(cand, dict):
            merged.update({str(k): v for k, v in cand.items()})
            continue
        if os.path.isfile(cand):
            data = read_json(cand, {}) or {}
            if isinstance(data, dict) and "titles" in data and isinstance(data["titles"], dict):
                data = data["titles"]
            merged.update({str(k): v for k, v in data.items() if v})
    return merged


def _title_for(n, titles):
    t = (titles.get(str(n)) or "").strip()
    if not t:
        return "Chapter %d" % n
    t = re.sub(r"\s+", " ", t).strip()
    if re.match(r"^(?:chapter|ch\.?)\s*0*%d\b" % n, t, re.I):
        return t
    if t.lower() in ("chapter", "untitled", "unknown"):
        return "Chapter %d" % n
    return "Chapter %d: %s" % (n, t)


def package(*, src, out, slug, title, author, book, summary="", chapters=None,
            r18="", title_map=None, overwrite=False, r18_suffix=True):
    r18_set = parse_r18(r18)
    files = sorted(glob.glob(os.path.join(src, "chapter-*.txt")))
    if not files:
        raise SystemExit("package: no chapter-*.txt found in %s" % src)

    metas = []
    for f in files:
        m = re.search(r"chapter-(\d+)\.txt$", f)
        if m:
            metas.append((int(m.group(1)), f))
    metas.sort()

    titles = load_titles(title_map, os.path.join(src, "titles.json"))
    out_dir = Path(out)
    out_dir.mkdir(parents=True, exist_ok=True)

    written = 0
    skipped = 0
    for n, f in metas:
        dst = out_dir / ("chapter-%03d.md" % n)
        if dst.exists() and not overwrite:
            skipped += 1
            continue
        raw = Path(f).read_text(encoding="utf-8", errors="replace")
        paras = [p.strip() for p in re.split(r"\n\s*\n", raw) if p.strip()]
        if not paras:
            raise SystemExit("package: empty chapter %d (%s)" % (n, f))
        t = _title_for(n, titles)
        if r18_suffix and n in r18_set and "[R18]" not in t.upper():
            t = t + " [R18]"
        body = "\n".join("<p>%s</p>" % html_escape_para(p) for p in paras)
        write_text(
            dst,
            "+++\ntitle = %s\nweight = %d\n[extra]\nchapter = %d\n+++\n\n%s\n"
            % (_toml(t), n, n, body),
        )
        written += 1

    count = len(metas)
    chapters_label = chapters or ("%d ch" % count)
    index = (
        "+++\n"
        'title = %s\n'
        'sort_by = "weight"\n'
        "render = true\n"
        "[extra]\n"
        "book_number = %d\n"
        "author = %s\n"
        "chapters = %s\n"
        "summary = %s\n"
        "+++\n"
        % (_toml(title), int(book), _toml(author), _toml(chapters_label), _toml(summary))
    )
    write_text(out_dir / "_index.md", index)

    return {
        "slug": slug,
        "out": str(out_dir),
        "chapters": count,
        "written": written,
        "skipped": skipped,
        "r18": sorted(r18_set),
        "book": int(book),
    }

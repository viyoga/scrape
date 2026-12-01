import datetime as dt
import json
import os
import re
from pathlib import Path

from .util import run, safe_name


def _now():
    return dt.datetime.now().astimezone()


def _append_before(path, marker, text):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        body = p.read_text(encoding="utf-8")
    else:
        body = ""
    if marker not in body:
        body = body.rstrip() + "\n\n" + marker + "\n"
    idx = body.index(marker)
    body = body[:idx] + text.rstrip() + "\n" + body[idx:]
    p.write_text(body, encoding="utf-8")


def _ensure_moc(root):
    path = root / "README.md"
    if path.exists():
        return path
    body = """---
tags: [scrape, index]
---
# Scrape log

Records every run of the `scrape` agent. Newest entries are added at the top of
the table; source and novel pages hold the long-term history.

| Date | Novel | Chapters | Status | Commit |
|---|---|---|---|---|
<!-- log:end -->

## Pages

- `log/` — one detailed note per run
- `novels/` — per-novel history
- `sources/` — per-site adapter notes
"""
    path.write_text(body, encoding="utf-8")
    return path


def _ensure_novel(root, data):
    slug = data.get("slug") or "unknown"
    path = root / "novels" / ("%s.md" % slug)
    if path.exists():
        return path
    body = """---
tags: [scrape, novel]
slug: {slug}
title: {title}
author: {author}
source: {source}
---
# {title}

- **Author:** {author}
- **Source:** {source}
- **Slug:** `{slug}`
- **Book number:** {book}

## History

| Date | Chapters | Commit | Note |
|---|---|---|---|
<!-- history:end -->
""".format(
        slug=slug,
        title=data.get("title") or slug,
        author=data.get("author") or "Unknown",
        source=data.get("source") or "",
        book=data.get("book") or "",
    )
    path.write_text(body, encoding="utf-8")
    return path


def _ensure_source(root, data):
    domain = data.get("domain") or "unknown"
    path = root / "sources" / ("%s.md" % safe_name(domain).lower().replace(" ", "-"))
    if path.exists():
        return path
    body = """---
tags: [scrape, source]
domain: {domain}
---
# {domain}

## Adapter

- Adapter: `{adapter}`
- URL template: `{template}`
- Notes: {notes}

## Runs

<!-- runs:end -->
""".format(
        domain=domain,
        adapter=data.get("adapter") or "generic",
        template=data.get("url_template") or "",
        notes=data.get("source_notes") or "",
    )
    path.write_text(body, encoding="utf-8")
    return path


def write_run_note(vault, data, commit=True):
    vault = Path(vault)
    root = vault / "scrape"
    now = _now()
    data = dict(data)
    data.setdefault("date", now.isoformat(timespec="seconds"))
    data.setdefault("date_short", now.strftime("%Y-%m-%d %H:%M"))
    data.setdefault("status", "success" if not data.get("failures") else "partial")

    (root / "log").mkdir(parents=True, exist_ok=True)
    _ensure_moc(root)
    novel_path = _ensure_novel(root, data)

    title = data.get("title") or data.get("slug") or "Untitled"
    log_name = "%s - %s.md" % (now.strftime("%Y-%m-%d %H%M"), safe_name(title))
    log_path = root / "log" / log_name

    failures = data.get("failures") or []
    fail_lines = "\n".join(
        "- ch%s: %s" % (f.get("chapter"), f.get("error")) for f in failures
    ) or "- none"

    lines = [
        "---",
        "date: %s" % data["date"],
        "tags: [scrape, run]",
        "novel: %s" % json.dumps(title, ensure_ascii=False),
        "slug: %s" % (data.get("slug") or ""),
        "status: %s" % data["status"],
        "---",
        "",
        "# Scrape: %s" % title,
        "",
        "## Source",
        "",
        "- URL: %s" % (data.get("source") or ""),
        "- Adapter: `%s`" % (data.get("adapter") or "generic"),
        "- URL template: `%s`" % (data.get("url_template") or ""),
        "- Chapters: %s-%s" % (data.get("start", "?"), data.get("end", "?")),
        "",
        "## Fetch",
        "",
        "- Requested: %s" % data.get("chapters_requested", "?"),
        "- Fetched: %s" % data.get("chapters_fetched", "?"),
        "- Failed: %s" % len(failures),
        "",
        fail_lines,
        "",
        "## Cleaning",
        "",
        "```json",
        json.dumps(data.get("cleaning") or {}, indent=2, ensure_ascii=False),
        "```",
        "",
        "## Packaging",
        "",
        "- Book number: %s" % data.get("book", "?"),
        "- Output: `%s`" % (data.get("content_path") or ""),
        "- R18 chapters: %s" % (", ".join(str(x) for x in (data.get("r18") or [])) or "none"),
        "- Raw work dir: `%s`" % (data.get("work_dir") or ""),
        "",
        "## Register",
        "",
        "- Variables touched: %s" % (data.get("register_var") or "none"),
        "",
        "## Verification",
        "",
        "- Chapters on disk: %s" % data.get("verified_chapters", "?"),
        "- Content files: %s" % data.get("content_files", "?"),
        "- Problems: %s" % (json.dumps(data.get("problems") or [], ensure_ascii=False)),
        "- Warnings: %s" % (json.dumps(data.get("warnings") or [], ensure_ascii=False)),
        "",
        "## Publish",
        "",
        "- Commit: `%s`" % (data.get("commit") or "none"),
        "- Push: %s" % ("yes" if data.get("pushed") else "no"),
        "- Message: `%s`" % (data.get("commit_message") or ""),
        "",
        "## Live",
        "",
        "- Site: %s" % (data.get("live_url") or "https://viyoga.pages.dev"),
        "- Checks: %s" % json.dumps(data.get("live") or {}, ensure_ascii=False),
        "",
        "## Follow-ups",
        "",
        data.get("followups") or "- none",
        "",
    ]
    log_path.write_text("\n".join(lines), encoding="utf-8")

    rel = log_path.relative_to(root).as_posix()
    row = "| %s | [[%s\\|%s]] | %s | %s | `%s` |\n" % (
        data["date_short"], rel, title.replace("|", "/"),
        data.get("verified_chapters") or data.get("chapters_fetched") or "?",
        data["status"], data.get("commit") or "-",
    )
    _append_before(root / "README.md", "<!-- log:end -->", row)

    hist = "| %s | %s | `%s` | [[log/%s\\|run]] |\n" % (
        data["date_short"], data.get("verified_chapters") or data.get("chapters_fetched") or "?",
        data.get("commit") or "-", log_name[:-3],
    )
    _append_before(novel_path, "<!-- history:end -->", hist)

    if data.get("domain"):
        source_path = _ensure_source(root, data)
        bullet = "- %s — %s chapters, %s; commit `%s`; [[log/%s|note]]\n" % (
            data["date_short"], data.get("verified_chapters") or "?",
            data["status"], data.get("commit") or "-", log_name[:-3],
        )
        _append_before(source_path, "<!-- runs:end -->", bullet)

    result = {"note": str(log_path), "novel": str(novel_path), "committed": False}
    if commit:
        run(["git", "add", "scrape"], cwd=vault)
        status = run(["git", "status", "--porcelain", "--", "scrape"], cwd=vault).stdout.strip()
        if status:
            msg = "scrape: %s %s" % (title, now.strftime("%Y-%m-%d %H:%M"))
            run(["git", "commit", "-m", msg, "--", "scrape"], cwd=vault)
            result["committed"] = True
            result["commit"] = run(["git", "rev-parse", "--short", "HEAD"], cwd=vault).stdout.strip()
    return result

#!/usr/bin/env python3
"""scrape — download, clean, package, publish novels for the viyoga Zola site."""
import argparse
import json
import os
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from scrapelib import clean as cleanmod  # noqa: E402
from scrapelib import epub as epubmod  # noqa: E402
from scrapelib import fetch as fetchmod  # noqa: E402
from scrapelib import notes as notesmod  # noqa: E402
from scrapelib import package as packagemod  # noqa: E402
from scrapelib import site as sitemod  # noqa: E402
from scrapelib.util import load_adapter, manifest_titles, read_json, slugify  # noqa: E402


def _adapter(args):
    return load_adapter(getattr(args, "adapter", None)) if getattr(args, "adapter", None) else {}


def cmd_fetch(args):
    adapter = _adapter(args)
    urls = None
    if args.urls_file:
        with open(args.urls_file, encoding="utf-8") as f:
            urls = [ln.strip() for ln in f if ln.strip() and not ln.lstrip().startswith("#")]
    rc = fetchmod.fetch_chapters(
        out=args.out, adapter=adapter, base=args.base or "", slug=args.slug or "",
        start=args.start, end=args.end, url_template=args.url_template, urls=urls,
        workers=args.workers, delay=args.delay, browser=args.browser, timeout=args.timeout,
        retries=args.retries, overwrite=args.overwrite,
    )
    return rc


def cmd_clean(args):
    report = cleanmod.clean_directory(
        args.inp, args.out, adapter=_adapter(args), keep_notes=args.keep_notes,
        min_chars=args.min_chars,
    )
    if args.report:
        with open(args.report, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
    print(json.dumps({k: report[k] for k in ("count", "short", "removed_total")}, indent=2))
    return 0


def cmd_epub(args):
    title, author, n = epubmod.convert(args.inp, args.out, start=args.start)
    print(json.dumps({"title": title, "author": author, "chapters": n, "out": args.out}, indent=2))
    return 0


def cmd_package(args):
    titles = None
    if args.titles_from_manifest:
        titles = manifest_titles(read_json(args.titles_from_manifest, {}))
    result = packagemod.package(
        src=args.inp, out=args.out, slug=args.slug, title=args.title, author=args.author,
        book=args.book, summary=args.summary or "", chapters=args.chapters, r18=args.r18 or "",
        title_map=args.title_map, overwrite=args.overwrite,
    )
    if titles:
        pass
    print(json.dumps(result, indent=2))
    return 0


def cmd_register(args):
    print(json.dumps(sitemod.register(args.repo, args.slug, args.var), indent=2))
    return 0


def cmd_verify(args):
    return sitemod.verify(
        args.repo, args.slug, expected=args.expected, build=args.build, live=args.live
    )


def cmd_publish(args):
    print(json.dumps(sitemod.publish(args.repo, args.paths, args.message, push=not args.no_push), indent=2))
    return 0


def cmd_note(args):
    data = read_json(args.data, {}) if args.data else {}
    if args.title:
        data["title"] = args.title
    if args.slug:
        data["slug"] = args.slug
    result = notesmod.write_run_note(args.vault, data, commit=not args.no_commit)
    print(json.dumps(result, indent=2))
    return 0


def cmd_run(args):
    cfg = read_json(args.config, None)
    if not isinstance(cfg, dict):
        raise SystemExit("run: config must be a JSON object")
    if cfg.get("epub"):
        c = dict(cfg["epub"])
        print(json.dumps({"epub": epubmod.convert(c["in"], c["out"], start=c.get("start", 1))}, indent=2))
    if cfg.get("fetch"):
        c = cfg["fetch"]
        adapter = load_adapter(c["adapter"]) if c.get("adapter") else {}
        urls = None
        if c.get("urls_file"):
            with open(c["urls_file"], encoding="utf-8") as f:
                urls = [ln.strip() for ln in f if ln.strip() and not ln.lstrip().startswith("#")]
        rc = fetchmod.fetch_chapters(
            out=c["out"], adapter=adapter, base=c.get("base", ""), slug=c.get("slug", ""),
            start=c.get("start", 1), end=c["end"], url_template=c.get("url_template"),
            urls=urls, workers=c.get("workers", 4), delay=c.get("delay", 1.5),
            browser=c.get("browser", "auto"), timeout=c.get("timeout", 60),
            retries=c.get("retries", 4), overwrite=c.get("overwrite", False),
        )
        if rc:
            return rc
    if cfg.get("clean"):
        c = cfg["clean"]
        cleanmod.clean_directory(
            c["in"], c["out"], adapter=load_adapter(c["adapter"]) if c.get("adapter") else {},
            keep_notes=c.get("keep_notes", False), min_chars=c.get("min_chars", 300),
        )
    if cfg.get("package"):
        c = cfg["package"]
        packagemod.package(
            src=c["in"], out=c["out"], slug=c["slug"], title=c["title"], author=c["author"],
            book=c["book"], summary=c.get("summary", ""), chapters=c.get("chapters"),
            r18=c.get("r18", ""), title_map=c.get("title_map"),
            overwrite=c.get("overwrite", False),
        )
    if cfg.get("register"):
        c = cfg["register"]
        sitemod.register(c["repo"], c["slug"], c.get("var"))
    if cfg.get("verify"):
        c = cfg["verify"]
        rc = sitemod.verify(c["repo"], c["slug"], expected=c.get("expected"),
                            build=c.get("build", False), live=c.get("live"))
        if rc:
            return rc
    if cfg.get("publish"):
        c = cfg["publish"]
        sitemod.publish(c["repo"], c["paths"], c["message"], push=c.get("push", True))
    if cfg.get("note"):
        c = cfg["note"]
        notesmod.write_run_note(c["vault"], c.get("data") or {}, commit=c.get("commit", True))
    return 0


def cmd_selftest(args):
    import subprocess

    p = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", str(ROOT / "tests"), "-v"],
        cwd=str(ROOT),
    )
    return p.returncode


def build_parser():
    p = argparse.ArgumentParser(prog="scrape", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    f = sub.add_parser("fetch", help="download chapters into raw/chapter-NNN.txt")
    f.add_argument("--adapter")
    f.add_argument("--base", default="")
    f.add_argument("--slug", default="")
    f.add_argument("--start", type=int, default=1)
    f.add_argument("--end", type=int, required=True)
    f.add_argument("--url-template")
    f.add_argument("--urls-file")
    f.add_argument("--out", required=True)
    f.add_argument("--workers", type=int, default=4)
    f.add_argument("--delay", type=float, default=1.5)
    f.add_argument("--browser", choices=["auto", "http", "chromium"], default="auto")
    f.add_argument("--timeout", type=int, default=60)
    f.add_argument("--retries", type=int, default=4)
    f.add_argument("--overwrite", action="store_true")
    f.set_defaults(func=cmd_fetch)

    c = sub.add_parser("clean", help="strip ads, nav, watermarks, and author notes")
    c.add_argument("--in", dest="inp", required=True)
    c.add_argument("--out", required=True)
    c.add_argument("--adapter")
    c.add_argument("--report")
    c.add_argument("--min-chars", type=int, default=300)
    c.add_argument("--keep-notes", action="store_true")
    c.set_defaults(func=cmd_clean)

    e = sub.add_parser("epub", help="convert an EPUB into per-chapter txt files")
    e.add_argument("--in", dest="inp", required=True)
    e.add_argument("--out", required=True)
    e.add_argument("--start", type=int, default=1)
    e.set_defaults(func=cmd_epub)

    k = sub.add_parser("package", help="write Zola chapter-NNN.md + _index.md")
    k.add_argument("--in", dest="inp", required=True)
    k.add_argument("--out", required=True)
    k.add_argument("--slug", required=True)
    k.add_argument("--title", required=True)
    k.add_argument("--author", required=True)
    k.add_argument("--book", type=int, required=True)
    k.add_argument("--summary", default="")
    k.add_argument("--chapters")
    k.add_argument("--r18", default="")
    k.add_argument("--title-map")
    k.add_argument("--titles-from-manifest")
    k.add_argument("--overwrite", action="store_true")
    k.set_defaults(func=cmd_package)

    r = sub.add_parser("register", help="add a novel to v.html and index.html")
    r.add_argument("--repo", required=True)
    r.add_argument("--slug", required=True)
    r.add_argument("--var")
    r.set_defaults(func=cmd_register)

    v = sub.add_parser("verify", help="validate content, budget, build, and live pages")
    v.add_argument("--repo", required=True)
    v.add_argument("--slug", required=True)
    v.add_argument("--expected", type=int)
    v.add_argument("--build", action="store_true")
    v.add_argument("--live")
    v.set_defaults(func=cmd_verify)

    pu = sub.add_parser("publish", help="stage, commit, and push specific paths")
    pu.add_argument("--repo", required=True)
    pu.add_argument("--paths", nargs="+", required=True)
    pu.add_argument("--message", required=True)
    pu.add_argument("--no-push", action="store_true")
    pu.set_defaults(func=cmd_publish)

    n = sub.add_parser("note", help="write a dated Obsidian run note")
    n.add_argument("--vault", required=True)
    n.add_argument("--data")
    n.add_argument("--title")
    n.add_argument("--slug")
    n.add_argument("--no-commit", action="store_true")
    n.set_defaults(func=cmd_note)

    run = sub.add_parser("run", help="run phases from a JSON config")
    run.add_argument("--config", required=True)
    run.set_defaults(func=cmd_run)

    st = sub.add_parser("selftest", help="run the bundled unit tests")
    st.set_defaults(func=cmd_selftest)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args) or 0


if __name__ == "__main__":
    raise SystemExit(main())

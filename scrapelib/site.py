import glob
import json
import os
import re
import time
import tomllib
import urllib.request
from pathlib import Path

from .util import run, write_text


def _var_for(slug, var=None):
    if var:
        return var
    v = re.sub(r"[^a-zA-Z0-9]+", "_", slug).strip("_")
    if not v or v[0].isdigit():
        v = "b_" + v
    return v


def register(repo, slug, var=None):
    repo = Path(repo)
    var = _var_for(slug, var)
    set_line = '{{% set {v} = get_section(path="{s}/_index.md") %}}'.format(v=var, s=slug)
    changes = []

    vpath = repo / "templates" / "v.html"
    text = vpath.read_text(encoding="utf-8")
    if 'path="%s/_index.md"' % slug not in text:
        lines = text.splitlines()
        idx = next((i for i, l in enumerate(lines) if l.startswith("{% set shelves = [")), None)
        if idx is None:
            raise SystemExit("register: could not find shelves anchor in templates/v.html")
        lines.insert(idx, set_line)
        shelf_idx = next(i for i, l in enumerate(lines) if l.startswith("{% set shelves = ["))
        if var not in lines[shelf_idx]:
            lines[shelf_idx] = lines[shelf_idx].replace("] %}", ", %s] %%" % var, 1)
        vpath.write_text("\n".join(lines) + "\n", encoding="utf-8")
        changes.append("templates/v.html")

    ipath = repo / "templates" / "index.html"
    text = ipath.read_text(encoding="utf-8")
    if 'path="%s/_index.md"' % slug not in text:
        anchor = "    {% set ch_n = chapters.pages | length %}\n"
        if anchor not in text:
            raise SystemExit("register: could not find stats anchor in templates/index.html")
        insert = (
            "    " + set_line + "\n"
            "    {% set " + var + "_n = " + var + ".pages | length %}\n"
        )
        text = text.replace(anchor, insert + anchor, 1)
        m = re.search(r"\{% set all_n = (.*?) %\}", text, re.S)
        if not m:
            raise SystemExit("register: could not find all_n sum in templates/index.html")
        if (var + "_n") not in m.group(1):
            text = text[: m.end(1)] + " + " + var + "_n" + text[m.end(1):]
        ipath.write_text(text, encoding="utf-8")
        changes.append("templates/index.html")

    return {"slug": slug, "var": var, "changed": changes}


def _chapter_files(content_dir):
    return sorted(glob.glob(os.path.join(content_dir, "chapter-*.md")))


def _parse_frontmatter(path):
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    if not text.startswith("+++"):
        raise ValueError("missing opening +++")
    end = text.find("\n+++", 3)
    if end < 0:
        raise ValueError("missing closing +++")
    return tomllib.loads(text[3:end]), text[end + 4:]


def verify(repo, slug, expected=None, build=False, live=None):
    repo = Path(repo)
    content_dir = repo / "content" / slug
    if not content_dir.is_dir():
        raise SystemExit("verify: no content dir %s" % content_dir)
    files = _chapter_files(content_dir)
    problems = []
    warnings = []
    seen = {}
    short = []
    urls = 0

    for f in files:
        try:
            fm, body = _parse_frontmatter(f)
        except Exception as exc:  # noqa: BLE001
            problems.append("%s: invalid TOML (%s)" % (os.path.basename(f), exc))
            continue
        extra = fm.get("extra") or {}
        n = extra.get("chapter")
        if n is None:
            problems.append("%s: missing extra.chapter" % os.path.basename(f))
            continue
        if n in seen:
            problems.append("duplicate chapter %s: %s and %s" % (n, os.path.basename(seen[n]), os.path.basename(f)))
        seen[n] = f
        if not fm.get("title"):
            problems.append("%s: empty title" % os.path.basename(f))
        if "<p>" not in body:
            problems.append("%s: no <p> body" % os.path.basename(f))
        if len(body) < 300:
            short.append(n)
        if "<script" in body.lower():
            problems.append("%s: <script> left in body" % os.path.basename(f))
        urls += len(re.findall(r"https?://", body))

    if expected is not None and len(files) != int(expected):
        problems.append("chapter count %d != expected %d" % (len(files), int(expected)))
    if urls:
        warnings.append("%d http(s) URLs left in bodies" % urls)
    if short:
        warnings.append("%d chapters under 300 chars: %s" % (len(short), short[:20]))

    content_files = sum(len(fs) for _, _, fs in os.walk(repo / "content"))
    if content_files >= 20000:
        problems.append("content file count %d >= Cloudflare 20,000 deployment limit" % content_files)
    elif content_files >= 19000:
        warnings.append("content file count %d is close to the 20,000 limit" % content_files)

    diff = run(["git", "diff", "--check"], cwd=repo, check=False)
    if diff.returncode != 0:
        problems.append("git diff --check failed:\n" + (diff.stdout or ""))

    build_out = None
    if build:
        p = run(["zola", "build"], cwd=repo, check=False)
        build_out = (p.stdout or "").strip()
        if p.returncode != 0:
            problems.append("zola build failed")

    live_out = {}
    if live:
        live = live.rstrip("/")
        for path in ("/%s/" % slug, "/%s/%s" % (slug, os.path.basename(files[0])[:-3] if files else "")):
            url = live + path
            try:
                with urllib.request.urlopen(url, timeout=30) as r:
                    live_out[url] = r.status
            except Exception as exc:  # noqa: BLE001
                live_out[url] = repr(exc)

    result = {
        "slug": slug,
        "chapters": len(files),
        "content_files": content_files,
        "problems": problems,
        "warnings": warnings,
        "short_chapters": short,
        "build": build_out,
        "live": live_out,
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 1 if problems else 0


def publish(repo, paths, message, push=True):
    repo = Path(repo)
    run(["git", "add", "--"] + list(paths), cwd=repo)
    status = run(["git", "status", "--porcelain", "--"] + list(paths), cwd=repo).stdout.strip()
    if not status:
        return {"committed": False, "reason": "nothing to commit", "pushed": False}
    run(["git", "commit", "-m", message], cwd=repo)
    head = run(["git", "rev-parse", "--short", "HEAD"], cwd=repo).stdout.strip()
    pushed = False
    if push:
        run(["git", "push", "origin", "HEAD"], cwd=repo)
        pushed = True
    return {"committed": True, "commit": head, "pushed": pushed, "message": message}

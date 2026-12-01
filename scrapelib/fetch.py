import datetime as _dt
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .clean import extract_body, extract_title
from .util import eprint, read_json, write_json, write_text

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

BLOCK_MARKERS = (
    "just a moment",
    "cf-challenge",
    "attention required",
    "enable javascript",
    "checking your browser",
)


def http_get(url, ua=DEFAULT_UA, timeout=60):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
        charset = r.headers.get_content_charset() or "utf-8"
    return data.decode(charset, "replace")


def chromium_get(url, timeout=120):
    exe = shutil.which("chromium-browser") or shutil.which("chromium")
    if not exe:
        raise RuntimeError("chromium not found")
    tmp = tempfile.mkdtemp(prefix="scrape-chrome-")
    try:
        cmd = [
            exe,
            "--headless",
            "--no-sandbox",
            "--disable-gpu",
            "--disable-dev-shm-usage",
            "--hide-scrollbars",
            "--mute-audio",
            "--user-data-dir=" + tmp,
            "--virtual-time-budget=10000",
            "--run-all-compositor-stages-before-draw",
            "--dump-dom",
            url,
        ]
        p = subprocess.run(
            cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=timeout,
        )
        if p.returncode != 0 or len(p.stdout) < 200:
            raise RuntimeError("chromium returned no usable DOM")
        return p.stdout
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def looks_blocked(html):
    low = (html or "")[:20000].lower()
    return len(low) < 4000 and any(m in low for m in BLOCK_MARKERS)


def fetch_html(url, *, browser="auto", ua=DEFAULT_UA, timeout=60, retries=4):
    last = None
    for attempt in range(retries):
        try:
            if browser == "chromium":
                return chromium_get(url, timeout=timeout * 2)
            html = http_get(url, ua=ua, timeout=timeout)
            if browser == "auto" and looks_blocked(html):
                return chromium_get(url, timeout=timeout * 2)
            return html
        except Exception as exc:  # noqa: BLE001 - retried below
            last = exc
            if browser == "auto":
                try:
                    return chromium_get(url, timeout=timeout * 2)
                except Exception as exc2:  # noqa: BLE001
                    last = exc2
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError("%s: %r" % (url, last))


def _chapter_url(opts, n):
    if opts.get("urls"):
        idx = n - opts["start"]
        if 0 <= idx < len(opts["urls"]):
            return opts["urls"][idx]
        raise IndexError("no URL for chapter %d" % n)
    template = opts["url_template"]
    return template.format(base=opts["base"].rstrip("/"), slug=opts["slug"], n=n, n3="%03d" % n)


def _work(n, opts):
    url = _chapter_url(opts, n)
    html = fetch_html(
        url,
        browser=opts.get("browser", "auto"),
        ua=opts.get("ua", DEFAULT_UA),
        timeout=opts.get("timeout", 60),
        retries=opts.get("retries", 4),
    )
    adapter = opts.get("adapter") or {}
    title = extract_title(html, adapter, n)
    paras = extract_body(html, adapter)
    body = "\n\n".join(paras)
    if len(body) < opts.get("min_body", 200):
        raise ValueError("short body (%d chars) from %s" % (len(body), url))
    write_text(os.path.join(opts["out"], "raw", "chapter-%03d.txt" % n), body + "\n")
    return {
        "chapter": n,
        "url": url,
        "title": title,
        "chars": len(body),
        "status": "ok",
        "fetched_at": _dt.datetime.now().isoformat(timespec="seconds"),
    }


def fetch_chapters(*, out, adapter, base="", slug="", start=1, end, url_template=None,
                   urls=None, workers=4, delay=1.5, browser="auto", ua=DEFAULT_UA,
                   timeout=60, retries=4, overwrite=False, min_body=200):
    Path(out).mkdir(parents=True, exist_ok=True)
    if url_template is None:
        url_template = (adapter or {}).get("url_template")
    if urls is None and not url_template:
        raise SystemExit("fetch: need --url-template, --urls-file, or an adapter with url_template")

    opts = {
        "out": out, "adapter": adapter, "base": base, "slug": slug,
        "start": start, "url_template": url_template, "urls": urls,
        "browser": browser, "ua": ua, "timeout": timeout,
        "retries": retries, "min_body": min_body,
    }

    todo = []
    for n in range(start, end + 1):
        target = os.path.join(out, "raw", "chapter-%03d.txt" % n)
        if os.path.exists(target) and not overwrite:
            continue
        todo.append(n)

    manifest_path = os.path.join(out, "manifest.json")
    manifest = read_json(manifest_path, {}) or {}
    manifest.update({
        "adapter": (adapter or {}).get("name"),
        "base": base,
        "slug": slug,
        "start": start,
        "end": end,
        "generated_at": _dt.datetime.now().isoformat(timespec="seconds"),
    })
    results = {c.get("chapter"): c for c in manifest.get("chapters", []) if c.get("chapter")}
    failures = []

    eprint("fetch: %d of %d chapters to download (%d-%d)" % (len(todo), end - start + 1, start, end))
    done = 0
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {}
        for n in todo:
            futures[pool.submit(_work_with_delay, n, opts, delay)] = n
        for fut in as_completed(futures):
            n = futures[fut]
            done += 1
            try:
                rec = fut.result()
                results[n] = rec
                print("[%d/%d] ch%d ok (%d chars) %s" % (done, len(todo), n, rec["chars"], rec["title"]), flush=True)
            except Exception as exc:  # noqa: BLE001
                failures.append({"chapter": n, "error": repr(exc)})
                print("[%d/%d] ch%d FAIL %r" % (done, len(todo), n, exc), flush=True)
            if done % 20 == 0:
                _save_manifest(manifest_path, manifest, results, failures, end)

    _save_manifest(manifest_path, manifest, results, failures, end)
    eprint("fetch: done, %d failures" % len(failures))
    if failures:
        eprint("fetch: failed chapters: %s" % ", ".join(str(f["chapter"]) for f in failures))
        return 1
    return 0


def _work_with_delay(n, opts, delay):
    if delay:
        time.sleep(delay)
    return _work(n, opts)


def _save_manifest(path, manifest, results, failures, end):
    chapters = [results[k] for k in sorted(results) if k]
    manifest["chapters"] = chapters
    manifest["failures"] = failures
    manifest["complete"] = len(chapters) >= (end - manifest.get("start", 1) + 1)
    write_json(path, manifest)

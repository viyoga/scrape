import json
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path


def slugify(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()
    return s or "novel"


def safe_name(s):
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", s or "")
    s = re.sub(r"\s+", " ", s).strip().strip(".")
    return s or "Untitled"


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def write_json(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def read_text(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def write_text(path, text):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def run(cmd, cwd=None, check=True, capture=True):
    p = subprocess.run(
        cmd,
        cwd=cwd,
        text=True,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.STDOUT if capture else None,
    )
    if check and p.returncode != 0:
        raise SystemExit(
            "command failed (%d): %s\n%s" % (p.returncode, " ".join(cmd), p.stdout or "")
        )
    return p


def die(msg):
    raise SystemExit(msg)


def eprint(*a):
    print(*a, file=sys.stderr, flush=True)


def find_adapters(extra=None):
    root = Path(__file__).resolve().parent.parent / "adapters"
    found = {}
    for p in sorted(root.glob("*.json")):
        data = read_json(p)
        if data and data.get("name"):
            found[data["name"]] = data
            found.setdefault(p.stem, data)
    if extra:
        data = read_json(extra) if os.path.exists(extra) else None
        if data and data.get("name"):
            found[data["name"]] = data
            found[Path(extra).stem] = data
    return found


def load_adapter(name):
    if not name:
        return {}
    data = read_json(name) if os.path.exists(name) else None
    if data:
        return data
    found = find_adapters()
    if name not in found:
        die("unknown adapter %r (known: %s)" % (name, ", ".join(sorted(found)) or "none"))
    return found[name]


def manifest_titles(manifest):
    out = {}
    for ch in (manifest or {}).get("chapters", []):
        n = ch.get("chapter")
        t = ch.get("title")
        if n is not None and t:
            out[str(n)] = t
    return out

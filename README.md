<div align="center">

# scrape

**An opencode agent that downloads, cleans, packages, and publishes novels.**

`scrape fetch → clean → package → register → verify → publish → note`

</div>

---

`scrape` is a primary [opencode](https://opencode.ai) agent plus a small,
dependency-free Python CLI. It is built for the [viyoga](https://viyoga.pages.dev)
Zola site, but the fetch/clean/EPUB parts work for any chapter-based novel site.

It keeps a detailed, dated record of every run in
`Kabir-Obsidian/scrape/` (log, per-novel history, per-source notes).

## Features

- **Chapter-by-chapter downloads** from NovelFire/NovelPhoenix-style sites,
  with resume, retries, throttling, and a headless-Chromium fallback for
  JS/Cloudflare pages.
- **Cleaning** of ads, nav, scripts, watermarks, duplicate headings, separator
  lines, author notes, and URLs — with a per-chapter report.
- **EPUB → per-chapter text** conversion using only the Python standard library.
- **Zola packaging** with the exact `viyoga` front-matter contract.
- **Registration** into `templates/v.html` and `templates/index.html`.
- **Verification** of counts, TOML, body, file budget, `zola build`, and live URLs.
- **Publication** with narrow `git add`, repo-style commit messages, and push.
- **Obsidian notes** written and committed only under `scrape/`.

## Requirements

- Python 3.11+ (uses `tomllib`)
- `git`, and `zola` for site builds
- optional: `chromium-browser` or `chromium` for JS-rendered pages

No third-party Python packages are required.

## Install

```sh
git clone https://github.com/viyoga/scrape.git ~/scrape
~/scrape/install.sh
```

This symlinks the agent, the `/scrape` command, and the CLI into
`~/.config/opencode/` and `~/.local/bin/`. Restart opencode afterwards.

Then:

```sh
scrape selftest
```

## Quick start

```sh
# 1. download
scrape fetch --adapter novelphoenix --base https://novelphoenix.com \
  --slug my-novel --start 1 --end 120 \
  --out ~/.local/share/scrape/work/my-novel

# 2. clean
scrape clean --in ~/.local/share/scrape/work/my-novel/raw \
  --out ~/.local/share/scrape/work/my-novel/clean \
  --adapter novelphoenix --report ~/.local/share/scrape/work/my-novel/clean-report.json

# 3. package into the Zola content dir
scrape package --in ~/.local/share/scrape/work/my-novel/clean \
  --out ~/viyoga-repo/content/my-novel \
  --slug my-novel --title "My Novel" --author "Someone" --book 49 \
  --summary "One or two sentences." --chapters "120 ch" --r18 "3,14-16"

# 4. register + verify + publish
scrape register --repo ~/viyoga-repo --slug my-novel
scrape verify --repo ~/viyoga-repo --slug my-novel --expected 120 --build
scrape publish --repo ~/viyoga-repo \
  --paths content/my-novel templates/v.html templates/index.html \
  --message "Add My Novel (120 ch, Book 49)"

# 5. record it
scrape note --vault /storage/emulated/0/Kabir-Obsidian --data run.json
```

## Commands

| Command | What it does |
|---|---|
| `fetch` | Download chapters into `raw/chapter-NNN.txt` + `manifest.json` |
| `clean` | Strip ads/nav/watermarks/notes into `clean/` + report |
| `epub` | Convert an EPUB into `chapter-NNN.txt` + `titles.json` |
| `package` | Write Zola `chapter-NNN.md` and `_index.md` |
| `register` | Add the section to `v.html` shelves and `index.html` stats |
| `verify` | Validate content, budget, build, and (optionally) live pages |
| `publish` | `git add` specific paths, commit, and push |
| `note` | Write the dated Obsidian note and commit only `scrape/` |
| `run` | Execute phases from a JSON config |
| `selftest` | Run the bundled unit tests |

### fetch

```
--adapter NAME            novelphoenix | novelfire | generic | path to JSON
--base URL                site root
--slug SLUG               site slug (not the output slug)
--start N --end N         chapter range (default start 1)
--url-template TEMPLATE   {base} {slug} {n} {n3}
--urls-file FILE          one URL per line, mapped to start..end
--out DIR                 work dir
--workers 4 --delay 1.5 --retries 4 --timeout 60
--browser auto|http|chromium
--overwrite
```

### package

```
--in DIR --out DIR        clean txt dir → Zola content dir
--slug --title --author --book
--summary --chapters --r18 "1,3-5"
--title-map titles.json   optional per-chapter titles
--overwrite
```

`[R18]` is appended to the title of every chapter in `--r18`.

### verify

Checks chapter count, valid TOML, non-empty `<p>` bodies, no `<script>`,
the Cloudflare 20,000-file budget, `git diff --check`, optional `zola build`,
and optional live URLs.

## Adapters

Adapters are JSON in `adapters/`. To add a site, copy `generic.json` and set:

```json
{
  "name": "example",
  "domains": ["example.com"],
  "url_template": "{base}/novel/{slug}/chapter-{n}",
  "content_start": ["id=\"content\"", "class=\"entry-content\""],
  "content_end": ["class=\"comments", "<footer"],
  "title_patterns": ["<h1[^>]*>(.*?)</h1>"],
  "strip_tags": ["script", "ins", "iframe", "style"],
  "drop_patterns": ["example"],
  "watermark_patterns": ["example(?:\\.com)?"]
}
```

`content_start` markers are attribute snippets; extraction begins at the
enclosing tag. `content_end` markers stop the body. `title_patterns` are tried
in order. Re-run `scrape selftest` after editing.

## Obsidian record

The `note` command writes:

```
Kabir-Obsidian/scrape/
├── README.md                  # index / log table
├── log/YYYY-MM-DD HHMM - Title.md
├── novels/<slug>.md           # per-novel history
└── sources/<domain>.md        # adapter quirks and run history
```

Each log note records the source, adapter, chapter range, failures, cleaning
stats, R18 chapters, book number, commit, push, live checks, and follow-ups.
The vault is committed with `git add scrape` only — never pushed by the agent.

## Safety

- The agent never overwrites existing chapters without `--overwrite`.
- It never force-pushes or hard-resets.
- It refuses to push when the content file count approaches the Cloudflare
  20,000-file limit.
- It commits only the intended paths on the site and only `scrape/` in the
  vault.

## Layout

```
agent/scrape.md       opencode primary agent (the SOP)
command/scrape.md     /scrape command
scrape_cli.py         CLI entry point
scrapelib/            fetch, clean, epub, package, site, notes, util
adapters/             per-site JSON
templates/            (reserved for note templates)
tests/                fixture-based unit tests
install.sh            symlink agent + command + CLI
```

## Licence

MIT — see [LICENSE](LICENSE). Downloaded third-party text is not part of this
software and keeps its original terms.

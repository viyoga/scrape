---
description: Scrape and publish a novel from a chapter URL or URL template.
agent: scrape
---

Run the full scrape workflow for: $ARGUMENTS

Follow the scrape SOP phase by phase (preflight → fetch → clean → package →
register → verify → publish → note). Ask only for information that is missing
from the request (title, author, summary, chapter count, R18 ranges, book
number). Do not overwrite existing chapters. Commit and push when verification
passes, then write the dated Obsidian note and summarize the result with the
commit hash, chapter count, and live URL.

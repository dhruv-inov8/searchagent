# PROMPT FOR CLAUDE CODE

You are an elite software engineer. Build a production-ready Python CLI that, in one command, iterates a list of Goodrich Room subject URLs and performs four sequential LLM curation passes in this exact order: GPT then Claude then Perplexity then Gemini. Each engine must receive the full deduped list of URLs discovered by all earlier engines and must return only new authoritative open resources. The design avoids HTML scraping. All prior context and the skip list are provided prompt-side to each engine.

## Goals

* Input: a newline file `urls.txt` with 99 subject pages like `https://gsr.ehost.dev/gilgamesh/`
* For each URL, infer `subject_slug` from the path and `subject_name` from the slug in Title Case
* Use the subject URL itself as the only seed context
* Run engines sequentially with a skip list of already found URLs
* Minimal network validation: only check URL reachability and content type by a HEAD or lightweight GET to confirm it exists and is not an obvious redirect loop
* Write results to a single Google Sheet with one tab per subject slug
* No HTML parsing of external pages required and no DOM heuristics. The LLMs do the discovery work guided by prompt-side instructions and skip lists

## CLI

* Entrypoint: `python curate_goodrich.py --urls-file urls.txt --sheet "Goodrich Room Trusted Resources"`
* Flags:

  * `--only-first` to process only the first URL
  * `--max-per-engine` default 40
  * `--min-trust` default 80
  * `--timeout` default 12
* Deterministic, idempotent, restart safe
* No inline code comments
* Strong typing via pydantic
* Local SQLite for fingerprints, run logs, and resume state

## Environment

* `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `PERPLEXITY_API_KEY`, `GEMINI_API_KEY`
* `GOOGLE_APPLICATION_CREDENTIALS` path to service account JSON
* Optional `GOOGLE_SHEET_TITLE` default

## Data model and sheet schema

Pydantic model `CuratedResource`:

* title: str
* url: AnyUrl
* domain: str
* source_type: Literal["encyclopedia","primary_text","translation","commentary","peer_reviewed","archive","museum","library_catalog","dataset","reference"]
* trust_score: int
* access: Literal["open","paywalled","registration","unknown"]
* license: Literal["PD","CC-BY","CC-BY-SA","other","unknown"]
* ingestible: Literal["yes","no"]
* format: Literal["html","pdf","txt","epub","audio","unknown"]
* why_included: str
* found_by: Literal["seed","gpt","claude","perplexity","gemini","auditor"]
* dedupe_fingerprint: str
* status: Literal["ok","blocked","broken","needs_review"]
* first_seen_at: datetime
* last_checked_at: datetime

Sheet columns in this order:
title | url | domain | source_type | trust_score | access | license | ingestible | format | why_included | found_by | dedupe_fingerprint | status | first_seen_at | last_checked_at

## Subject handling

* subject_slug = final path segment of the URL without trailing slash
* subject_name = Title Case of slug with hyphens replaced by spaces
* The subject URL is recorded as a seed row with found_by="seed"

## Skip list approach

No heavy HTML processing. Each engine receives:

* subject_name and subject_slug
* the subject seed URL
* a compact subject brief generated from the slug and seed URL only
* a skip list of all known URLs from previous passes and seed rows
* a whitelist and rules block
* a JSON output contract

## Trust and eligibility rules

* Include only authoritative and open resources
* Prefer: .edu, .gov, national libraries, museums, university presses OA, SEP, Perseus, Internet Archive OA items, Project Gutenberg, HathiTrust OA, Library of Congress, British Library, BnF, Met, Smithsonian, DOAJ, arXiv, institutional repositories, reputable non profits
* Exclude: paywalled or partial previews, AI aggregators, SEO farms, generic blogs, forums, mirrors, shorteners
* The engine must not return any URL appearing in the skip list

## Lightweight validation

* For every returned URL do a HEAD or short GET with timeout
* Record status and content type if available
* If request fails or is a known shortener chain mark status="broken"
* No page scraping or license parsing in this version

## Deduping

* Normalize URL by lowercasing scheme and host, stripping tracking params, removing fragments, and trimming trailing slash where safe
* Compute `dedupe_fingerprint = sha256(normalized_url)`
* Do not add if fingerprint already present for the subject

## Trust scoring

* Base by domain class:

  * gov 95
  * major edu and national libraries or museums 90 to 95
  * OA publishers, SEP, Perseus, Gutenberg, reputable institutional repos 85 to 92
* Penalties for unknown or commercial domains 10 to 20 points
* Minimum keep threshold `--min-trust` default 80

## Four engines with prompt side skip list

Create adapters:

* gpt_adapter
* claude_adapter
* perplexity_adapter
* gemini_adapter

Adapter signature:
`def run_engine(subject_name, subject_slug, seed_url, skip_urls, max_items) -> list[dict]`

Each adapter builds the same system prompt and user payload. The user payload includes `skip_urls` so the engine knows not to repeat or even consider those. The adapter must return a JSON list of items in shape `{title, url, source_type, why_included}` with only novel items not in `skip_urls`.

### Shared system prompt for all engines

Use exactly this content:

System:
You curate only authoritative and open resources for a given subject. You must avoid duplicates based on the provided skip_urls. Never include paywalled or partial preview pages. Prefer primary sources, reputable translations, peer reviewed work, university or government domains, national libraries, museums, and known open access publishers. Never include AI aggregators, SEO farms, random blogs, forums, mirrors, or shortened links. Output only JSON with items each containing title, url, source_type, why_included. Do not include commentary or prose.

### Adapter user payload template

The adapter must pass a JSON payload like this as the single user message:

{
"subject_name": "<Gilgamesh>",
"subject_slug": "gilgamesh",
"seed_url": "[https://gsr.ehost.dev/gilgamesh/](https://gsr.ehost.dev/gilgamesh/)",
"brief": [
"Identify authoritative open access resources about the subject.",
"Prefer primary texts, reputable translations, scholarly reference entries, peer reviewed articles, and institutional collections.",
"Focus on sources that are free to read online."
],
"skip_urls": [
"[https://plato.stanford.edu/entries/epic-of-gilgamesh/](https://plato.stanford.edu/entries/epic-of-gilgamesh/)",
"[https://perseus.tufts.edu/](https://perseus.tufts.edu/)...",
"[https://www.loc.gov/](https://www.loc.gov/)..."
],
"allowed_source_types": ["encyclopedia","primary_text","translation","commentary","peer_reviewed","archive","museum","library_catalog","dataset","reference"],
"rules": {
"open_access_only": true,
"disallow": ["ai-generated aggregators","seo farms","forums","mirrors","shorteners","paywalled","partial_preview"]
},
"limits": {
"max_items": 40,
"min_trust_score": 80
},
"output_contract": {
"type": "json_list",
"item_shape": ["title","url","source_type","why_included"]
}
}

Each adapter should pass its own `found_by` tag when returning.

## Auditor pass

Add a simple auditor that removes items whose domains are not in preferred classes unless they are clearly authoritative. The auditor drops items below `--min-trust`.

## Persistence

SQLite tables:

* runs(run_id TEXT PRIMARY KEY, started_at DATETIME, finished_at DATETIME, only_first INT)
* subjects(slug TEXT PRIMARY KEY, name TEXT, url TEXT, created_at DATETIME, last_run_at DATETIME)
* fingerprints(slug TEXT, fingerprint TEXT, url TEXT, PRIMARY KEY(slug, fingerprint))
* logs(id INTEGER PRIMARY KEY AUTOINCREMENT, slug TEXT, level TEXT, message TEXT, ts DATETIME)

## Sheets writer

* Create or open target sheet
* Ensure a tab per subject_slug
* Append new rows
* If a fingerprint exists, update last_checked_at and status in place
* Respect quotas with backoff

## Files to generate

* curate_goodrich.py
* models.py
* engines.py
* normalize.py
* validate.py
* sheets.py
* store.py
* auditor.py
* requirements.txt
* .env.example
* urls.txt sample with 3 subjects

## Library choices

* httpx, tenacity
* pydantic
* google-api-python-client, google-auth
* sqlite3
* tldextract
* python-dotenv
* orjson

## Behavior

* `python curate_goodrich.py --urls-file urls.txt --sheet "Goodrich Room Trusted Resources"` runs all subjects
* `--only-first` runs only the first subject
* Print concise progress lines per subject with counts per engine and kept rows

Implement real API calls for each adapter using the respective SDKs. Enforce the shared system prompt and the skip_urls mechanism so that each engine only adds novel links.

# vad-handlar-du: rewrite plan

Mockups (fake data): https://claude.ai/artifact/5HHxgvBiFTzRjomqckVQve

**Status (2026-12-11):** built (`backend/`, `frontend/`, `docker-compose.yml`). No migration from v1 databases: receipts are re-imported from the PDFs. **Ollama was dropped** after the build: the rule-based parsers reconcile every known receipt, keyword rules categorise ~80% of products, and the AI path added a worker, a job queue and a multi-GB model for little gain. The AI sections below are kept for history.

## What I found

**The current code**
- Fastify + TypeScript server that renders HTML by string-replacing `<%TOKENS%>` in Bootstrap templates.
- Python parsers run as subprocesses, one script per format, chosen from the *upload URL*. Nothing detects the format.
- Money is stored as `FLOAT8`, timestamps without time zones. There are no foreign keys, no migrations and no users.
- Uploaded PDFs are stored as base64 text in Postgres. That's useful: the old DB can be re-parsed from scratch.
- `.venv` was broken (its python link was missing). I recreated it.

**Your receipts (476 PDFs) come in 4 formats, not 3**

| Format | Period | Count | Notes |
|---|---|---|---|
| Coop "TCPDF" (old v1) | 2023 – mid 2025 | 247 | `1STK * 18,86   18,86 SEK`; weighed items wrap over 3 lines |
| Coop app (v2) | mid 2025 – early 2026 | 139 | price-only lines; qty and offers on indented lines below |
| Coop new layout (v3) | Mar 2026 → | 38 | `ATT BETALA`, `1.008 x 19.95`, dashed separators. **Not handled by the current code** |
| ICA via Kivra | 2022 – 2025 | 52 | article numbers, `Pant` lines, discounts as `- 18.00` |
| ICA "Kvittokopia" (ica_v2) | Oct 2026 → | 1 | `Artikelnummer`, comma decimals, total on `Betalat`; discount line format is a guess (no sample yet) |

**Why the old parsing struggled:** `pypdf.extract_text()` throws away the layout. With `pdftotext -layout` (or pdfplumber's layout mode), **indentation carries the structure**: item lines start at the margin, and quantity and discount lines are indented under the item they belong to.

**Prototype result:** `prototype/receipt_parser.py` handles all 4 formats with layout-based rules. **476 of 476 receipts parse, and on every one the lines add up to the printed total, to the öre.** One quirk it handles: on some early-2023 Coop receipts the item price already includes the discount and the discount line is only informational. The parser tries both readings and keeps the one that matches the total.

**What's actually hard now** is identifying products, not reading receipts. There are 1,169 distinct line names, and about 87 pairs are obviously the same product written differently (`MELLANMJÖ 1,5% LF` / `MELLANMJ. 1,5% LF`, `FRYSPÅSE 2 L` / `FRYSPÅSE 2L`). Receipts also have no categories. Good stats depend on solving both.

## Principles

1. **Check every receipt against its total.** A receipt whose lines don't add up to the printed total is never silently saved. It goes into a review queue (see the Import mockup).
2. **Store money as integer öre.** No floats anywhere.
3. **Keep the raw data.** Keep the PDF, the extracted text and the parser version for every receipt. When a parser improves, re-parse everything with one click.
4. **Receipts never enter git.** Tests that need real receipts read them from `RECEIPTS_DIR` at run time. The tests committed to git use small, invented layout-text fixtures.

## Local AI in the stack (Ollama in docker-compose)

Ollama runs as its own service in the compose file and is part of how incoming receipts get parsed.

```yaml
  ollama:
    image: ollama/ollama
    volumes: [ollama-models:/root/.ollama]
    profiles: [ai]            # opt-in: docker compose --profile ai up
    # deploy.resources.reservations.devices: GPU, if the host has one
  app:
    environment:
      OLLAMA_URL: http://ollama:11434   # unset = AI off
      OLLAMA_MODEL: qwen2.5:7b-instruct # pulled automatically on first start
```

**Parsing pipeline for each uploaded PDF:**

1. Extract the layout text (`pdftotext -layout`).
2. Known format? Use the **rule-based parser**: fast, deterministic, and correct on all 476 receipts today.
3. Unknown format (a new chain, Coop changes its layout again), or the rule-based result doesn't match the total? Send the text to the **LLM** and use Ollama's structured output (`format: <JSON schema>`), so it returns items, quantities, discounts and the total as JSON.
4. Every result, from rules or AI, has to match the printed total. The app does the sums itself, never the model. If it matches, it's saved and marked "parsed by AI". If not, it goes to the review queue, with the AI result filled in for you to correct.
5. A setting to **parse everything with the AI**, with the rule-based parser as a cross-check, for anyone who prefers that.

**Same model, other jobs:** suggest a category for each new product, and suggest "same product?" pairs for you to confirm.

**Free benchmark:** the rule-based parser reconciles all 476 of your receipts, so its output is a ready-made answer key. A script (`eval-llm RECEIPTS_DIR`) runs the LLM path on the same PDFs and reports how often it matches. That number decides which model to ship as the default, and whether "AI only" is realistic.

**Risks:** on CPU only, a 7B model is likely slow (rough guess: tens of seconds per receipt; the benchmark will show), so AI parsing runs as a **background job** with progress shown in the UI. Small models are bad at arithmetic, which is why only line amounts are taken from the model and the app does all the sums. The models are several GB, which is one reason the service is opt-in.

## Target stack

- **Backend: Python (FastAPI + SQLAlchemy + Alembic).** The parsers are already Python, so the subprocess layer and the second language go away.
- **Frontend: Vue 3 + Vite + TypeScript**, Swedish UI (`sv-SE` number and date formats), charts with ECharts or plain SVG components.
- **DB: Postgres**. Docker Compose with `app` (serves the API and the built SPA), `db`, and an optional `ollama`. Use a named volume, not `./.postgres`.
- **Auth:** username + password (argon2), session cookies. The first user to register becomes admin, and the admin invites the others. All receipt data is per user.

## Data model (sketch)

```
users(id, username, password_hash, is_admin)
source_files(id, user_id, sha256 UNIQUE per user, bytes, uploaded_at)
stores(id, chain ['coop'|'ica'], name, org_nr)
receipts(id, user_id, store_id, source_file_id, external_id, purchased_at TIMESTAMPTZ,
         total_ore, format, parser_version, status ['ok'|'review'], raw_text)
receipt_lines(id, receipt_id, line_no, raw_name, product_id, qty NUMERIC, unit ['st'|'kg'],
              unit_price_ore, amount_ore, is_deposit)
line_discounts(id, line_id, label, amount_ore, informational BOOL)
receipt_adjustments(id, receipt_id, label, amount_ore)       -- e.g. "MÅNADSBONUS 40 KR"
products(id, user_id, name, category_id, category_source ['user'|'ai'|'rule'])
product_aliases(raw_name, chain, product_id)                 -- merges live here
categories(id, name_sv)
```

## Phases

1. **Parser package** (1–2 evenings). Move the prototype into `app/parsing/`, one module per format plus `detect()`. Add the CLI `parse-dir <path>`, which prints a pass/fail report. Commit fixture tests made from invented data.
2. **Backend core.** Schema + Alembic, upload with duplicate detection (sha256 + store receipt number), the review queue, re-parse all, and the auth flow.
3. **Ollama integration.** Compose service, background job queue, LLM parse path with JSON schema, `eval-llm` benchmark against the rule-based parser, model choice.
4. **Product identity.** Alias table, merge/split UI, merge suggestions, categories (rules first: `PANT`, `PAPPERSKASSE`, …; then the LLM).
5. **Stats API + frontend.** Overview, receipts, product page with price history, and the year recap. Built from the mockups.
6. **Packaging.** Multi-stage Dockerfile (poppler-utils, Node only at build time), compose file, GitHub workflow, and import from the old DB's `receipt_source_files`.
7. **Later.** ICA without Kivra, other chains, CSV export, household sharing, budgets.

## Stats the data supports

From what's on the receipts: spending per day/week/month/year, per store and per chain; visits and basket size; weekday × time-of-day heatmap; per-product count, spend and **unit price history (öre/kg or per item)**; savings from offers and member bonuses; deposit (pant) paid; new products; price increases (same product, same chain, year over year). Categories enable "where the money goes" and the snack index.

## Open questions

- Should merged products and categories be per user or shared on the instance? (Plan: per user, sharing later.)
- Keep the name `vad-handlar-du`?
- Throw away the current DB, or migrate it? Re-parsing its stored PDFs makes migrating nearly free.

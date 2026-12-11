# vad handlar du?

Self-hosted stats for your grocery shopping, built from the digital receipts (PDF) that Swedish stores give you. Year recaps, monthly spending, favourite stores, price history per product, where the money goes.

Supports:

| Receipts | Where to get them |
|---|---|
| Coop (all layouts since 2023) | Coop app → Scan & Pay section → download as PDF |
| ICA | Activate the receipt service (kvittotjänsten) in the Kivra app, then download the receipts from Kivra as PDF |

Every receipt is checked: the parsed lines must add up to the printed total, to the öre. Receipts that don't go to a review queue instead of being saved silently. Receipts in a layout the app doesn't know yet are rejected; open an issue (without attaching the receipt) if a store changes its layout.

## Run it

Requires [Docker](https://www.docker.com/).

```sh
curl -O https://raw.githubusercontent.com/lambdan/vad-handlar-du/main/docker-compose.yml
docker compose up -d
```

Open http://localhost:8000, create the first account (it becomes admin and can add more users), and drop your PDFs on the Import page. Each user only sees their own receipts.

### Settings

Environment variables for `docker compose` (put them in a `.env` file next to it):

| Variable | Default | |
|---|---|---|
| `PORT` | `8000` | Port on the host |
| `POSTGRES_PASSWORD` | `groceries` | Database password. Set it before the first start |
| `COOKIE_SECURE` | `false` | Set to `true` behind HTTPS |

## Development

```sh
docker compose -f compose.dev.yml up -d            # Postgres on localhost:5434

cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn vhd.main:app --reload --port 8000
uv run pytest                                       # tests (use a separate vhd_test database)
RECEIPTS_DIR=~/receipts uv run pytest               # + check every real receipt in a folder
uv run python -m vhd.cli parse-dir ~/receipts       # parse a folder, report what doesn't add up

cd frontend
npm install
npm run dev                                         # http://localhost:5173, proxies /api to :8000
```

Needs `pdftotext` (poppler) on the PATH: `brew install poppler` / `apt install poppler-utils`.

Layout: `backend/vhd/parsing` has the receipt parsers (one function per layout, all working on `pdftotext -layout` output), `backend/vhd/services` the import, product matching and stats, `frontend/` the Vue app.

**Never commit receipts.** `*.pdf` is gitignored. Parser tests use invented receipts in `backend/tests/fixtures`.

# Stockroom

**Merchandise stock control for live events.** A FastAPI + PostgreSQL back end, a React front end and a terminal client that all share one auditable stock ledger.

[**▶ Try the live demo**](https://devalfie.github.io/stockroom/) · read-only, runs in the browser with sample data, no sign-up needed

![Stockroom overview screen](docs/screenshot.png)

---

## Why it exists

Selling merchandise at an event means stock is constantly moving between a main stockroom and several stands. Spreadsheets drift out of sync and nobody trusts the numbers by the end of the night. Stockroom never stores a "current quantity". Instead, every opening allocation, transfer, sale, request and closing count is written to a ledger, and stock on hand is calculated from it:

```text
opening stock + received − transferred out − sold
```

So every number can be traced back to who moved what, when and where.

## Features

| Area | What it does |
| --- | --- |
| **Inventory** | Products with variants and barcodes, CSV import, stock by location, low-stock warnings |
| **Movements** | Transfers and sales are checked against available stock inside a database transaction, so stands can't oversell even under concurrent use |
| **Requests** | Stands raise stock requests; managers fulfil them with a transfer or cancel them, and the right team gets notified |
| **Reconciliation** | Append-only closing counts with variance against calculated stock |
| **Reporting** | Activity timeline, charts and downloadable CSV/PDF event reports |
| **Access control** | Admin, manager and staff roles plus team-based permission grants |
| **Scanning** | Barcode/QR scanning with the device camera, with manual entry as a fallback |
| **Event lifecycle** | Open → closed → archived, with every change recorded in event history |

## Tech stack

- **Back end:** Python 3.10+, FastAPI, psycopg 3 connection pooling, PostgreSQL 15+, ReportLab for PDFs
- **Front end:** React 18, Vite, Recharts, ZXing barcode scanner
- **CLI:** an interactive terminal menu that reuses the same service layer and ledger as the API
- **Quality:** pytest integration tests against a disposable PostgreSQL database, Vitest + Testing Library component tests, an axe-core accessibility audit, and GitHub Actions CI
- **Ops:** Docker Compose, versioned idempotent schema migrations, a health check endpoint

## Architecture

```text
 React (Vite)  ─┐
                ├──▶ FastAPI routers ──▶ services (business rules + SQL) ──▶ PostgreSQL ledger
 Terminal CLI  ─┘                         ▲
                                          └── shared by API and CLI
```

- `backend/routers/` handles HTTP routing and request validation, then delegates to services
- `backend/services/` holds the stock, request, product, reporting and auth logic
- `backend/core/` holds configuration, the connection pool and security dependencies
- `cli/` is the terminal client and a demo-data seeder
- `frontend/src/` contains the React app, split into Overview, Inventory, Activity, Requests, Setup and Reconcile views
- `tests/` contains the backend, CLI, database and frontend suites

## Security

- PBKDF2-HMAC-SHA256 password hashing
- Signed 12-hour sessions in `HttpOnly`, `SameSite=Strict`, `Secure` cookies; tokens are never exposed to JavaScript
- Origin checks on cookie-authenticated writes
- First administrator created only with a one-time, out-of-band bootstrap token
- Row-level locking on stock changes. The test suite fires 100 simultaneous stock-changing API requests and 100 concurrent CLI sales to prove stock can't go negative.

## Quick start (Docker)

```bash
git clone https://github.com/devalfie/stockroom.git
cd stockroom
cp .env.example .env        # then replace the password and token placeholders
docker compose up --build
```

Open <http://localhost:8000> and create the first administrator with the bootstrap token from `.env`.
On Windows, `.\start-docker.ps1` generates the secrets for you.

### Just want to look at the UI?

```bash
cd frontend
npm ci
npm run dev
```

Then open <http://localhost:5173/?preview=1>. The preview runs on sample data and needs no database.

## Running the tests

```bash
python tests/run_tests.py
```

The runner creates a uniquely named throwaway PostgreSQL database, seeds it with 3,000 randomised sales, transfers and requests across 10 locations, runs the backend, CLI, database and frontend suites, then drops the database again.

## More documentation

The full local development, deployment, security, capacity and CLI guide is in [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Known limitations

- Local accounts only: no SSO and no self-service password recovery
- Notifications are in-app only (no email or SMS)
- Camera scanning needs a compatible browser and HTTPS or localhost
- Closing counts report variance but don't adjust the ledger

---

All product, location and user data in this repository and the demo is fictional.

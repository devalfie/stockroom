# Development, deployment and operations guide

## Docker (recommended)

On Windows, run the first-startup helper from the project root:

```powershell
.\start-docker.ps1
```

On first startup, choose whether to generate random secrets for local development or provide your own. The helper saves them in `.env` and displays the one-time bootstrap token needed to create the first administrator. Keep that token private. On later runs, it reuses the existing `.env` without changing secrets. Compose uses the same database settings for PostgreSQL and the application, and the named volume preserves the database across restarts. Open `http://localhost:8000` and complete the initial administrator bootstrap. Sign in first, then create the event from the no-event screen after you are authenticated. After creating the administrator, you can remove the bootstrap token from `.env`; Compose will continue to run, but initial administrator setup will stay disabled.

If you prefer not to use the helper, copy `.env.example` to `.env`, replace the password and token with strong values, then run `docker compose up --build`.

## UI preview (no backend required)

To browse the front-end with read-only sample event data, start the Vite server from the `frontend` directory:

```powershell
npm run dev
```

Open `http://localhost:5173/?preview=1`. Actions are not sent to or saved in the stock system.

To build the static, read-only demo used for the hosted preview, run `VITE_DEMO=1 npm run build` (PowerShell: `$env:VITE_DEMO='1'; npm run build`). The output in `frontend/dist` can be served from any static host.

## Local development (Windows PowerShell)

Create a PostgreSQL role and database for the application. Run these statements as a PostgreSQL administrator, replacing the example password with a strong secret:

```sql
CREATE ROLE stockroom_app LOGIN PASSWORD 'replace-with-a-strong-password';
CREATE DATABASE stockroom OWNER stockroom_app;
```

From the project folder, create the Python environment and install the backend dependencies:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Configure the application database URL and, only if running the Python integration tests directly, a separate disposable `_test` database URL. URL-encode reserved characters in passwords:

```powershell
$env:DATABASE_URL = "postgresql://stockroom_app:replace-with-a-strong-password@127.0.0.1:5432/stockroom"
$env:STOCKROOM_TEST_DATABASE_URL = "postgresql://stockroom_app:replace-with-a-strong-password@127.0.0.1:5432/stockroom_test"
```

The app creates its PostgreSQL schema on first startup. It does not import or migrate SQLite databases.

### Running the full test suite

The one-command runner creates a uniquely named temporary PostgreSQL database, runs the consolidated backend, CLI, and database Python test modules plus the frontend tests, seeds it with exactly 3,000 randomized sales, transfers, and stock requests across 10 locations, and drops the temporary database afterward. API coverage includes barcode trimming, uniqueness, optional values, length limits, CSV import behavior, event scoping, and route role rules. It does not use or modify the application database.

VS Code does not provide a PostgreSQL server by itself; a VS Code PostgreSQL extension is only a database client. Make sure the PostgreSQL Windows service is running, then create a dedicated test-runner login with permission to create databases. In pgAdmin's Query Tool (connected as a PostgreSQL administrator), run:

```sql
CREATE ROLE stockroom_test_runner LOGIN CREATEDB PASSWORD 'replace-with-a-strong-password';
```

In the VS Code PowerShell terminal, configure the runner URL to connect to the local `postgres` maintenance database with that login. URL-encode reserved characters in the password:

```powershell
$env:STOCKROOM_TEST_ADMIN_URL = "postgresql://stockroom_test_runner:replace-with-a-strong-password@localhost:5432/postgres"
```

After completing the dependency installation below, run the entire suite from the project root:

```powershell
.\.venv\Scripts\python.exe .\tests\run_tests.py
```

The runner requires Python dependencies from `requirements.txt`, Node.js/npm, and the frontend dependencies. Its PostgreSQL role must be able to create databases and drop the database it owns. The disposable database name is randomized and ends in `_test`; it is removed even if a test command fails.

On Linux or macOS, create and activate the Python environment, install both backend and development dependencies, install the frontend packages, and export the test-runner URL in Bash:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
(cd frontend && npm ci)
export STOCKROOM_TEST_ADMIN_URL='postgresql://stockroom_test_runner:replace-with-a-strong-password@localhost:5432/postgres'
python tests/run_tests.py
```

The test-runner login must be able to create and drop databases. For example, create it from an administrator connection with:

```bash
psql -U postgres -d postgres -c "CREATE ROLE stockroom_test_runner LOGIN CREATEDB PASSWORD 'replace-with-a-strong-password';"
```

Install frontend dependencies from the `frontend` directory:

```powershell
Set-Location frontend
npm ci
Set-Location ..
```

In the same PowerShell window that will run the API, create a one-time bootstrap token for the first administrator. Copy the generated value from the terminal and pass it only to the trusted person completing setup:

```powershell
$env:STOCKROOM_BOOTSTRAP_TOKEN = (& .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))")
$env:STOCKROOM_BOOTSTRAP_TOKEN
.\.venv\Scripts\python.exe -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
```

Keep the API terminal open. Start the frontend in a second terminal:

```powershell
Set-Location frontend
npm run dev
```

Open `http://localhost:5173`. The first administrator setup form requires the bootstrap token. The server refuses bootstrap if the token is missing or shorter than 32 characters, and it prevents creation of another initial administrator once an account exists. Sign in first, then create the event from the no-event screen after authentication. The token is not stored in the application database. Remove it from the shell after setup:

Stop the API with `Ctrl+C`, then remove the token and restart it:

```powershell
Remove-Item Env:STOCKROOM_BOOTSTRAP_TOKEN
python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
```

For production, remove the bootstrap token from the service environment and restart the service after initial setup.

### Command-line interface

The interactive CLI connects directly to the PostgreSQL database configured by `DATABASE_URL`; the web server does not need to be running. Create an event in the web app first, then start the CLI from the project folder:

```powershell
.\.venv\Scripts\python.exe -m cli.main
```

Choose an event, then use the menu to:

- Add products and stock locations, and configure opening stock before event activity begins.
- Record stock transfers and sales. Both check available stock before writing to the ledger.
- Raise stock requests, fulfill pending requests with a transfer, or cancel pending requests.
- View calculated stock levels, movement and sales history, and stock requests.
- Export the selected event report to `event_report.csv` in the current working directory. A later export to the same path replaces that file.

Changes made by the CLI use the same event records and stock ledger as the web app and are visible there. The CLI is an operator tool, not a separately authenticated interface: it does not apply the web app's user roles and connects using the database credentials in `DATABASE_URL`. Only run it from a trusted machine and grant database credentials only to trusted operators.

For development, the optional demo-data seeder populates an existing empty event (create the event in the web app first). It refuses to seed an event that already has products or locations:

```powershell
.\.venv\Scripts\python.exe -m cli.seed_mock_data <event-id>
```

The app uses an HttpOnly, SameSite=Strict session cookie. Cookies are Secure by default; browsers treat loopback (`localhost`) as a secure context. Do not turn off cookie security for network deployments.

## Deployment and security

Do not expose Uvicorn or Vite directly to a LAN or the public internet. For network use, terminate HTTPS at a maintained reverse proxy, serve the built frontend and API from the same trusted origin, and proxy API traffic to Uvicorn bound to loopback (for example `127.0.0.1:8000`). Apply firewall/network ACLs and keep the proxy, operating system, and dependencies patched. Do not use the Vite development server as a deployment server.

For a same-origin production deployment:

1. Set `STOCKROOM_CORS_ORIGINS` to the exact browser origin, including scheme and port, for example `https://stockroom.example.com`.
2. Keep `STOCKROOM_COOKIE_SECURE` unset or set it to `true`.
3. Set `STOCKROOM_BOOTSTRAP_TOKEN` to a fresh random value of at least 32 characters before first setup; remove it after the administrator has been created.
4. Set `DATABASE_URL` to the PostgreSQL service using a restricted application role. Keep credentials in the service's secret store, require TLS when connecting over a network, and back up the database regularly.
5. Configure the reverse proxy to forward only trusted requests and preserve the public origin. Do not allow browsers to reach the backend over plain HTTP.
6. Configure Uvicorn worker count and `STOCKROOM_DB_POOL_MIN`/`STOCKROOM_DB_POOL_MAX` to fit the PostgreSQL connection budget. The pool ceiling is `worker count × STOCKROOM_DB_POOL_MAX`, plus CLI and operational connections; this arithmetic is not a user-capacity or performance guarantee.

The application uses PBKDF2-HMAC-SHA256 password hashes, 12-hour signed sessions in HttpOnly cookies, SameSite=Strict cookies, and origin checks for cookie-authenticated write requests. Login and setup responses do not expose session tokens to browser JavaScript. Initial administrator creation requires the out-of-band bootstrap token. These controls do not replace TLS, host hardening, network access controls, or operational monitoring.

This is a fresh PostgreSQL installation. Previous SQLite data is not imported; the old CLI database and web database are not supported. Configure automated PostgreSQL backups and test a restore procedure before relying on them.

On startup, the application applies versioned, idempotent PostgreSQL schema migrations under an advisory lock. Back up the database before deploying an application release that changes the schema.

The API health check verifies a database query, and the container health status reflects database readiness. A documented procedure is not evidence that an operator has completed a restore drill.

## Team access and event lifecycle

Managers and administrators can create Teams, grant event, stock, activity, report, and notification permissions, and assign existing users to a Team from Setup. Team permissions add to a user's role permissions; they do not remove role-baseline access. Only administrators can create or disable user accounts, and Team permissions cannot grant account or Team administration. Event managers can assign one notification Team per event for new stock-request notifications. If no Team is selected, notifications are available to all users with notification access. Read state is per user.

Closing an event is allowed only after pending stock requests are resolved or cancelled. Closed events remain available for viewing and report exports; managers can still record closing counts, but cannot change stock, products, locations, event settings, or requests. Reopening a closed event is allowed and recorded. Archiving is a separate, manager-only action available after closure; archived events remain available for reports and history but are read-only and cannot be reopened. Close, reopen, and archive actions are stored in event history.

## Capacity and scaling

The web application and CLI use a shared PostgreSQL database and bounded connection pools. Four Uvicorn workers with `STOCKROOM_DB_POOL_MIN=2` and `STOCKROOM_DB_POOL_MAX=25` permit at most 100 pooled web connections; this is a connection-budget example, not a validated employee capacity. The interactive CLI limits itself to two connections per process. Configure PostgreSQL for the web pools, each active CLI process, and operational clients, or reduce pool sizes to fit the database service's connection budget. For the web tier, the pool ceiling is `worker count × STOCKROOM_DB_POOL_MAX`.

PostgreSQL transactions lock the affected event/product while checking and recording stock, preventing concurrent overselling while allowing unrelated products to proceed independently. The integration suite includes 100 simultaneous stock-changing API requests and 100 concurrent CLI sales to verify the stock-correctness invariant. These tests are not throughput or latency benchmarks: measure representative event workflows on the actual host/database, and tune worker count, pool size, PostgreSQL resources, and indexes before treating any response-time target as established. Activity and report endpoints currently return complete event histories; use bounded pagination and an archive/export policy if histories grow enough to affect response time.

## Features

- Multiple events, products, locations, opening stock, transfers, sales, and stock requests.
- Transactional stock checks for transfers and sales to prevent concurrent overspending.
- Role-based administrator, manager, and staff access with Team-based permission grants; account creation and disabling.
- Calculated stock, low-stock warnings, request notifications, and timestamped activity.
- UTF-8 product CSV import (`sku`, `name`, and `variant` required; `description` and `barcode` optional); imported fields use the same length limits as products created through the API, with invalid rows reported individually.
- Barcode/QR camera scanning where supported; manual code entry remains available.
- Downloadable event CSV/PDF reports and append-only closing-count variance records.
- Responsive views for desktop, tablet, and mobile screens.

Calculated stock:

```text
opening stock + stock received - stock transferred out - units sold
```

## Frontend production build

From `frontend`, install dependencies if needed and build the production assets:

```powershell
npm run build
```

Run tests with `.\.venv\Scripts\python.exe .\tests\run_tests.py` as described above. The runner provisions and removes its own disposable PostgreSQL database. Do not point test configuration at the active stock database.

## Known limitations

- Pool and worker sizing must be coordinated with PostgreSQL's connection limit and available resources.
- Local accounts only; external identity providers and account recovery are not implemented. In-app notifications are supported, but external notification delivery (such as email/SMS) is not.
- Camera scanning requires a compatible browser and a secure context.
- Closing counts report variance but do not adjust the stock ledger.
- Event archival is soft/read-only; permanent deletion and per-event access restrictions are not implemented.

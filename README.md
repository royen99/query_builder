# PQBuilder — Visual SQL for Postgres (FastAPI + Tailwind)

Build `SELECT` queries visually against PostgreSQL: browse tables **side-by-side**, tick columns, click two fields to create a join, preview SQL, and run safely (read-only, with timeouts and row caps).

> **Stack:** FastAPI · Jinja2 · Tailwind (CDN) · psycopg2 · Docker/Compose

---

## Features

- **Schema explorer**: Allowed schemas/tables listed as horizontal cards.
- **Click to select**: Tick columns to add them to your `SELECT`.
- **Join mode**: Toggle ON → click **A.col** then **B.col** to add a join (`INNER / LEFT / RIGHT / FULL`).
- **Auto aliasing**: Output columns aliased as `table__column`.
- **Filters & params**: Add `WHERE` lines (AND-joined) with `:named` params.
- **Order + limit**: Simple sorting and configurable row cap.
- **Safe execution**: Backend accepts **SELECT only**, enforces `statement_timeout` and row limit.
- **Schema allow-list**: Hide internal schemas (e.g., `pg_toast`) with `APP_SCHEMA_ALLOW`.

---

## Project Layout

```
.
├── app
│   ├── main.py              # FastAPI app
│   ├── sql_builder.py       # SQL generation logic
│   ├── schema_introspect.py # DB introspection logic
│   ├── templates            # Jinja2 HTML templates
│   │   ├── base.html        # Base template
│   │   └── index.html       # Main page
│   └── static               # Static files (CSS, JS)
│       └── app.js           # Frontend logic
├── Dockerfile               # Container image
├── requirements.txt         # Python dependencies
├── .env.sample              # Sample env vars (copy to `.env` and edit)
└── README.md                # This file
```

---

## Quick Start (Docker Compose)

1) Copy env and configure Postgres:
```bash
cp .env.example .env
# edit .env: PGHOST, PGDATABASE, PGUSER, PGPASSWORD, APP_SCHEMA_ALLOW
```

2) Run
```bash
docker-compose up --build
```

3) Open [http://localhost:8000](http://localhost:8000) in your browser.

---

## Configuration

Set env vars in `.env` (see `.env.sample`):
| Variable             | Default  | Description                                                                 |
| -------------------- | -------- | --------------------------------------------------------------------------- |
| `PGHOST`             | —        | Postgres host                                                               |
| `PGPORT`             | `5432`   | Postgres port                                                               |
| `PGDATABASE`         | —        | Database name                                                               |
| `PGUSER`             | —        | Database user                                                               |
| `PGPASSWORD`         | —        | Database password                                                           |
| `APP_SCHEMA_ALLOW`   | `public` | **Comma-separated allow-list** of schemas to show (e.g. `public,reporting`) |
| `APP_MAX_LIMIT`      | `5000`   | Hard cap on `LIMIT`                                                         |
| `APP_DEFAULT_LIMIT`  | `200`    | Default `LIMIT` when building SQL                                           |
| `APP_SQL_TIMEOUT_MS` | `8000`   | Server-side `statement_timeout` (ms) for `/api/run`                         |

## How to Use

1) Base table: Choose the base table from the dropdown.
2) Pick columns: In the table cards, tick the columns you want.
3) Join mode (optional):
   - Toggle Join mode → ON.
   - Click the source column (A), then the target column (B).
   - Choose join type (INNER/LEFT/RIGHT/FULL).
   - The join appears in the list; remove with ✕.
4) Filters: Add one condition per line (AND-joined). Use :params (e.g. requests.created_at >= :d1).
5) Params: Enter param keys and values comma-separated (e.g. d1,s and 2024-01-01,FAILED).
6) Order & limit: Fill as needed.
7) Build SQL: Preview the generated query.
8) Run: Execute safely; results render in a table.

## Behind the Scenes

- Introspection: Reads tables, columns, PKs, FKs, and indexes via `pg_catalog`.
- Schema filtering: Only schemas in APP_SCHEMA_ALLOW are included.
- Joins:
  - Manual joins (UI): Create A.col = B.col with selectable join type.
  - FK auto-pathing (API-only option): /api/build-sql can compute FK paths (not exposed in UI by default).
- Safety:
  - /api/run rejects non-SELECT.
  - Applies SET statement_timeout = APP_SQL_TIMEOUT_MS.
  - Limits rows to APP_MAX_LIMIT.

  ## API Endpoints
- `GET /api/schema`: Returns allowed schemas, tables, columns, PKs, FKs.
- `POST /api/build-sql`: Accepts table, columns, joins, filters, order, limit; returns SQL string.
- `POST /api/run`: Accepts same as build-sql; executes and returns results (with safety checks).

## Local Development (without Docker)

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Export env or use a local .env loader of your choice
export PGHOST=localhost PGPORT=5432 PGDATABASE=mydb PGUSER=myuser PGPASSWORD=mypass APP_SCHEMA_ALLOW=public

uvicorn app.main:app --reload --port 8000
# open http://localhost:8000
```

## Troubleshooting

- Seeing pg_toast.* tables?
  - Set APP_SCHEMA_ALLOW=public (or your specific schemas) and restart.

- No FK path from X to Y in /api/build-sql
  - There’s no FK chain between those tables; create a manual join in the UI.

- Auth / connection errors
  - Verify network and credentials. Test with psql from the container:
    ```bash
    docker exec -it pqbuilder bash
    apt-get update && apt-get install -y postgresql-client
    psql -h "$PGHOST" -U "$PGUSER" -d "$PGDATABASE" -c '\dt'
    ```

## Sample docker-compose.yml (Postgres + web)

```yaml
version: "3.9"
services:
  pqbuilder:
    build: .
    container_name: pqbuilder
    env_file:
      - .env
    ports:
      - "8088:8000"
    restart: unless-stopped
```

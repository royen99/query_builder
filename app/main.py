import os
import json
import psycopg2
from fastapi import FastAPI, Request, Body
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from psycopg2.extras import RealDictCursor
from .schema_introspect import fetch_schema
from .sql_builder import build_sql

SQL_TIMEOUT_MS = int(os.getenv("APP_SQL_TIMEOUT_MS", "8000"))

def pg_conn():
    return psycopg2.connect(
        host=os.getenv("PGHOST","localhost"),
        port=int(os.getenv("PGPORT","5432")),
        dbname=os.getenv("PGDATABASE","postgres"),
        user=os.getenv("PGUSER","postgres"),
        password=os.getenv("PGPASSWORD",""),
        connect_timeout=5
    )

app = FastAPI(title="PQBuilder")

app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")

SCHEMA_CACHE = None

@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.get("/api/schema")
def api_schema():
    global SCHEMA_CACHE
    if SCHEMA_CACHE is None:
        SCHEMA_CACHE = fetch_schema()
    return SCHEMA_CACHE

@app.post("/api/build-sql")
def api_build_sql(payload: dict = Body(...)):
    global SCHEMA_CACHE
    if SCHEMA_CACHE is None:
        SCHEMA_CACHE = fetch_schema()
    try:
        return build_sql(SCHEMA_CACHE, payload)
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=400)

@app.post("/api/run")
def api_run(payload: dict = Body(...)):
    """
    payload: { sql: "...", params: {":d1":"2024-01-01"} }
    NOTE: For safety, only SELECTs are allowed.
    """
    sql = payload.get("sql","").strip()
    if not sql.lower().startswith("select"):
        return JSONResponse({"error":"Only SELECT allowed."}, status_code=400)

    params = payload.get("params") or {}
    # psycopg2 uses %(name)s style; we map :d1 -> %(d1)s
    mapping = {}
    for k,v in params.items():
        if not k.startswith(":"):
            continue
        mapping[k[1:]] = v
    sql_named = sql
    for k in mapping.keys():
        sql_named = sql_named.replace(f":{k}", f"%({k})s")

    try:
        with pg_conn() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SET statement_timeout = %s", (SQL_TIMEOUT_MS,))
                cur.execute(sql_named, mapping)
                rows = cur.fetchall()
        return {"rows": rows, "count": len(rows)}
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=400)

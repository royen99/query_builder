import os
import psycopg2
from collections import defaultdict, deque

EXCLUDE_SCHEMAS = ("pg_catalog", "information_schema")
SCHEMA_ALLOW = [s.strip() for s in os.getenv("APP_SCHEMA_ALLOW", "public").split(",") if s.strip()]

def _conn():
    return psycopg2.connect(
        host=os.getenv("PGHOST", "localhost"),
        port=int(os.getenv("PGPORT", "5432")),
        dbname=os.getenv("PGDATABASE", "postgres"),
        user=os.getenv("PGUSER", "postgres"),
        password=os.getenv("PGPASSWORD", "")
    )

COLUMNS_SQL = """
SELECT
  n.nspname        AS schema,
  c.relname        AS table,
  a.attname        AS column,
  pgd.description  AS column_comment,
  t.typname        AS data_type,
  a.attnotnull     AS not_null,
  COALESCE(pk.is_pk,false) AS is_pk,
  a.attnum         AS ord
FROM pg_attribute a
JOIN pg_class c      ON c.oid = a.attrelid AND c.relkind IN ('r','p','v','m')
JOIN pg_namespace n  ON n.oid = c.relnamespace
JOIN pg_type t       ON t.oid = a.atttypid
LEFT JOIN pg_description pgd ON pgd.objoid = a.attrelid AND pgd.objsubid = a.attnum
LEFT JOIN (
  SELECT conrelid, unnest(conkey) AS attnum, true AS is_pk
  FROM pg_constraint WHERE contype='p'
) pk ON pk.conrelid=a.attrelid AND pk.attnum=a.attnum
WHERE a.attnum > 0 AND NOT a.attisdropped
  AND n.nspname = ANY(%s)
ORDER BY 1, 2, 8;  -- schema, table, ord
"""

FKS_SQL = """
SELECT
  ns.nspname          AS src_schema,
  c.relname           AS src_table,
  a.attname           AS src_column,
  nst.nspname         AS tgt_schema,
  ct.relname          AS tgt_table,
  at.attname          AS tgt_column,
  con.conname         AS fk_name
FROM pg_constraint con
JOIN pg_class c       ON c.oid = con.conrelid
JOIN pg_namespace ns  ON ns.oid = c.relnamespace
JOIN pg_class ct      ON ct.oid = con.confrelid
JOIN pg_namespace nst ON nst.oid = ct.relnamespace
JOIN unnest(con.conkey)  WITH ORDINALITY src(attnum, ord) ON true
JOIN unnest(con.confkey) WITH ORDINALITY tgt(attnum, ord2)
     ON ord = ord2
JOIN pg_attribute a   ON a.attrelid = c.oid  AND a.attnum  = src.attnum
JOIN pg_attribute at  ON at.attrelid= ct.oid AND at.attnum = tgt.attnum
WHERE con.contype='f'
  AND ns.nspname  = ANY(%s)
  AND nst.nspname = ANY(%s)
ORDER BY 1, 2, 7, src.ord;
"""

INDEXES_SQL = """
SELECT
  n.nspname      AS schema,
  c.relname      AS table,
  i.relname      AS index,
  ix.indisunique AS is_unique,
  array_agg(a.attname ORDER BY k.i) AS columns
FROM pg_index ix
JOIN pg_class c ON c.oid = ix.indrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
JOIN pg_class i ON i.oid = ix.indexrelid
JOIN LATERAL (
  SELECT i, ix.indkey[i] AS attnum
  FROM generate_subscripts(ix.indkey,1) AS g(i)
) k ON true
LEFT JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = k.attnum
WHERE n.nspname = ANY(%s)
GROUP BY 1,2,3,4
ORDER BY 1,2,3;
"""

def fetch_schema():
    with _conn() as conn, conn.cursor() as cur:
        cur.execute(COLUMNS_SQL, (SCHEMA_ALLOW,))
        cols = cur.fetchall()
        cur.execute(FKS_SQL, (SCHEMA_ALLOW, SCHEMA_ALLOW))
        fks = cur.fetchall()
        cur.execute(INDEXES_SQL, (SCHEMA_ALLOW,))
        idx = cur.fetchall()

    tables = defaultdict(lambda: {"columns": [], "pk": set(), "indexes": []})
    for schema, table, col, comment, dtype, not_null, is_pk, ord_ in cols:
        key = f"{schema}.{table}"
        tables[key]["columns"].append({
            "name": col, "type": dtype, "notNull": bool(not_null),
            "comment": comment or ""
        })
        if is_pk:
            tables[key]["pk"].add(col)

    edges = []
    for ssch, stab, scol, tsch, ttab, tcol, fk in fks:
        edges.append({
            "from": f"{ssch}.{stab}", "fromCol": scol,
            "to":   f"{tsch}.{ttab}", "toCol":   tcol,
            "fk": fk
        })

    for schema, table, index, uniq, cols_ in idx:
        key = f"{schema}.{table}"
        tables[key]["indexes"].append({
            "name": index, "unique": bool(uniq), "columns": cols_ or []
        })

    for t in tables.values():
        t["pk"] = list(t["pk"])

    return {"tables": dict(tables), "fks": edges}

def build_graph(fks):
    g = defaultdict(list)
    for e in fks:
        g[e["from"]].append((e["to"], e))
        # add reverse for undirected traversal
        g[e["to"]].append({
            "node": e["from"],
            "edge": {"from": e["to"], "fromCol": e["toCol"], "to": e["from"], "toCol": e["fromCol"], "fk": e["fk"]}
        })
    # normalize reverse structure
    gg = defaultdict(list)
    for src, lst in g.items():
        for item in lst:
            if isinstance(item, tuple):
                gg[src].append((item[0], item[1]))
            else:
                gg[src].append((item["node"], item["edge"]))
    return gg

def shortest_join_path(fks, start_tbl, end_tbl):
    graph = build_graph(fks)
    if start_tbl == end_tbl:
        return []
    q = deque([(start_tbl, [])])
    seen = {start_tbl}
    while q:
        node, path = q.popleft()
        for nxt, edge in graph.get(node, []):
            if nxt in seen:
                continue
            newp = path + [edge]
            if nxt == end_tbl:
                return newp
            seen.add(nxt)
            q.append((nxt, newp))
    return None

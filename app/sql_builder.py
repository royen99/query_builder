import os
from typing import List, Dict
from .schema_introspect import shortest_join_path

APP_MAX_LIMIT = int(os.getenv("APP_MAX_LIMIT", "5000"))
APP_DEFAULT_LIMIT = int(os.getenv("APP_DEFAULT_LIMIT", "200"))

VALID_JOIN_TYPES = {"INNER", "LEFT", "RIGHT", "FULL"}

def ident(alias: str) -> str:
    if not alias or any(c in alias for c in "\"';"):
        raise ValueError("invalid identifier")
    return alias

def _safe_col_name(name: str) -> str:
    if any(c in name for c in "\"';"):
        raise ValueError("invalid column")
    return name

def build_sql(schema_cache: Dict, payload: Dict) -> Dict:
    fks = schema_cache["fks"]
    base = ident(payload["from"])
    select = payload.get("select", [])
    joins_req = payload.get("joins", [])  # optional FK auto-joins
    manual_joins = payload.get("manualJoins", []) or []
    filters = payload.get("filters", [])
    order_by = payload.get("orderBy", [])
    limit = int(payload.get("limit", APP_DEFAULT_LIMIT) or APP_DEFAULT_LIMIT)
    limit = min(max(1, limit), APP_MAX_LIMIT)

    # Build SELECT list (table alias is last segment)
    def safe_select_expr(t, c):
        _safe_col_name(c)
        alias = t.split(".")[-1]
        return f"{alias}.{c} AS {alias}__{c}"

    sel = ", ".join([safe_select_expr(s["table"], s["column"]) for s in select]) or "*"

    sql_parts: List[str] = []
    sql_parts.append(f"SELECT {sel}")
    sql_parts.append(f"FROM {base}")

    used_tables = {base}

    # 1) Manual joins (explicit ON)
    for j in manual_joins:
        jtype = (j.get("type") or "INNER").upper()
        if jtype not in VALID_JOIN_TYPES:
            jtype = "INNER"
        frm = ident(j["from"])
        to  = ident(j["to"])
        fc  = _safe_col_name(j["fromCol"])
        tc  = _safe_col_name(j["toCol"])
        sql_parts.append(f"{jtype} JOIN {to} ON {frm}.{fc} = {to}.{tc}")
        used_tables.add(to)

    # 2) Optional FK auto-joins (if requested)
    join_edges = []
    for j in joins_req:
        target = ident(j["to"])
        path = shortest_join_path(fks, base, target)
        if not path:
            return {"error": f"No FK path from {base} to {target}"}
        join_edges += path

    for e in join_edges:
        if e["to"] not in used_tables:
            sql_parts.append(
                f"JOIN {e['to']} ON {e['from']}.{e['fromCol']} = {e['to']}.{e['toCol']}"
            )
            used_tables.add(e["to"])

    # WHERE
    if filters:
        sql_parts.append("WHERE " + " AND ".join(f["expr"] for f in filters))

    # ORDER BY
    if order_by:
        sql_parts.append("ORDER BY " + ", ".join(o["expr"] for o in order_by))

    # LIMIT
    sql_parts.append(f"LIMIT {limit}")

    return {"sql": "\n".join(sql_parts)}

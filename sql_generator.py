"""
sql_generator.py
Converts natural-language requests into SQL. Uses a deterministic rule-based
engine by default (so the app is fully usable with zero configuration), and
transparently upgrades to an LLM-backed engine when an API key is configured
via ai_service.
"""

import re
from typing import Optional, Tuple

from ai_service import ask_ai_json, is_ai_configured, active_engine_name, number_or, text_or

# ---------------------------------------------------------------------------
# Domain knowledge: common entities -> (table, columns, default order column)
# ---------------------------------------------------------------------------

ENTITY_MAP = {
    "customer": {"table": "customers", "id": "customer_id",
                 "columns": ["customer_id", "first_name", "last_name", "email", "signup_date"],
                 "date_col": "signup_date"},
    "product": {"table": "products", "id": "product_id",
                 "columns": ["product_id", "product_name", "price", "category"],
                 "date_col": "created_at"},
    "employee": {"table": "employees", "id": "employee_id",
                 "columns": ["employee_id", "full_name", "department", "hire_date", "salary"],
                 "date_col": "hire_date"},
    "order": {"table": "orders", "id": "order_id",
              "columns": ["order_id", "customer_id", "order_date", "total_amount", "status"],
              "date_col": "order_date"},
    "sale": {"table": "sales", "id": "sale_id",
             "columns": ["sale_id", "product_id", "amount", "sale_date"],
             "date_col": "sale_date"},
    "transaction": {"table": "transactions", "id": "transaction_id",
                     "columns": ["transaction_id", "amount", "transaction_date", "account_id"],
                     "date_col": "transaction_date"},
    "user": {"table": "users", "id": "user_id",
             "columns": ["user_id", "username", "email", "created_at"],
             "date_col": "created_at"},
    "invoice": {"table": "invoices", "id": "invoice_id",
                "columns": ["invoice_id", "client_name", "amount_due", "due_date", "status"],
                "date_col": "due_date"},
    "student": {"table": "students", "id": "student_id",
                "columns": ["student_id", "student_name", "enrollment_date"],
                "date_col": "enrollment_date"},
    "patient": {"table": "patients", "id": "patient_id",
                "columns": ["patient_id", "patient_name", "date_of_birth"],
                "date_col": "date_of_birth"},
}

AGGREGATE_KEYWORDS = {
    "total": "SUM", "sum": "SUM", "revenue": "SUM", "count": "COUNT",
    "number of": "COUNT", "how many": "COUNT", "average": "AVG", "avg": "AVG",
    "mean": "AVG", "maximum": "MAX", "highest": "MAX", "max": "MAX",
    "minimum": "MIN", "lowest": "MIN", "min": "MIN",
}

MEASURE_COLUMN_HINTS = {
    "revenue": "amount", "sales": "amount", "salary": "salary",
    "price": "price", "amount": "amount", "total": "amount",
}


def _detect_entity(prompt: str) -> Tuple[str, dict]:
    prompt_lower = prompt.lower()
    for key, meta in ENTITY_MAP.items():
        if key in prompt_lower or meta["table"] in prompt_lower:
            return key, meta
    # default fallback entity
    return "record", {"table": "records", "id": "id",
                       "columns": ["id", "name", "created_at"], "date_col": "created_at"}


def _detect_top_n(prompt: str) -> Optional[int]:
    match = re.search(r"top\s+(\d+)", prompt.lower())
    if match:
        return int(match.group(1))
    if "top" in prompt.lower():
        return 10
    return None


def _detect_aggregate(prompt: str) -> Optional[str]:
    prompt_lower = prompt.lower()
    for phrase, func in AGGREGATE_KEYWORDS.items():
        if phrase in prompt_lower:
            return func
    return None


def _detect_measure_column(prompt: str, meta: dict) -> str:
    prompt_lower = prompt.lower()
    for phrase, col in MEASURE_COLUMN_HINTS.items():
        if phrase in prompt_lower:
            return col
    # fall back to a numeric-sounding column from the entity's schema, else "*"
    for col in meta["columns"]:
        if col in ("amount", "price", "salary", "total_amount", "amount_due"):
            return col
    return "*"


def _detect_date_filter(prompt: str, date_col: str) -> Optional[str]:
    prompt_lower = prompt.lower()
    if "this month" in prompt_lower:
        return f"strftime('%Y-%m', {date_col}) = strftime('%Y-%m', 'now')"
    if "this year" in prompt_lower:
        return f"strftime('%Y', {date_col}) = strftime('%Y', 'now')"
    if "last year" in prompt_lower:
        return f"strftime('%Y', {date_col}) = strftime('%Y', 'now', '-1 year')"
    if "last week" in prompt_lower:
        return f"{date_col} >= date('now', '-7 days')"
    days_match = re.search(r"last\s+(\d+)\s+days?", prompt_lower)
    if days_match:
        return f"{date_col} >= date('now', '-{days_match.group(1)} days')"
    after_match = re.search(r"after\s+(\d{4}(?:-\d{2}-\d{2})?)", prompt_lower)
    if after_match:
        return f"{date_col} > '{after_match.group(1)}'"
    before_match = re.search(r"before\s+(\d{4}(?:-\d{2}-\d{2})?)", prompt_lower)
    if before_match:
        return f"{date_col} < '{before_match.group(1)}'"
    since_match = re.search(r"since\s+(\d{4}(?:-\d{2}-\d{2})?)", prompt_lower)
    if since_match:
        return f"{date_col} >= '{since_match.group(1)}'"
    return None


def _rule_based_generate(prompt: str, dialect: str) -> Tuple[str, str, float]:
    """Deterministic generator. Returns (sql, explanation, confidence)."""
    entity_key, meta = _detect_entity(prompt)
    table = meta["table"]
    date_col = meta["date_col"]

    top_n = _detect_top_n(prompt)
    aggregate = _detect_aggregate(prompt)
    date_filter = _detect_date_filter(prompt, date_col)

    where_clauses = []
    if date_filter:
        where_clauses.append(date_filter)

    order_desc = any(w in prompt.lower() for w in ["top", "highest", "best", "most"])
    order_asc = any(w in prompt.lower() for w in ["lowest", "bottom", "least", "worst"]) and not order_desc

    if aggregate:
        measure_col = _detect_measure_column(prompt, meta)
        select_expr = f"{aggregate}({measure_col})" if measure_col != "*" else f"{aggregate}(*)"
        alias = f"{aggregate.lower()}_{measure_col if measure_col != '*' else 'count'}"

        group_by_col = None
        for candidate in ("category", "department", "status"):
            if candidate in prompt.lower():
                group_by_col = candidate
                break

        if group_by_col:
            sql_lines = [
                f"SELECT {group_by_col},",
                f"       {select_expr} AS {alias}",
                f"FROM {table}",
            ]
            if where_clauses:
                sql_lines.append("WHERE " + " AND ".join(where_clauses))
            sql_lines.append(f"GROUP BY {group_by_col}")
            sql_lines.append(f"ORDER BY {alias} {'ASC' if order_asc else 'DESC'}")
            if top_n:
                sql_lines.append(f"LIMIT {top_n};")
            else:
                sql_lines[-1] += ";"
            sql = "\n".join(sql_lines)
            explanation = (
                f"Calculates {aggregate}({measure_col}) from '{table}', grouped by {group_by_col}"
                + (f", filtered where {where_clauses[0]}" if where_clauses else "")
                + f", ordered {'ascending' if order_asc else 'descending'}"
                + (f", limited to {top_n} rows." if top_n else ".")
            )
        else:
            sql_lines = [f"SELECT {select_expr} AS {alias}", f"FROM {table}"]
            if where_clauses:
                sql_lines.append("WHERE " + " AND ".join(where_clauses) + ";")
            else:
                sql_lines[-1] += ";"
            sql = "\n".join(sql_lines)
            explanation = (
                f"Calculates {aggregate}({measure_col}) across all rows in '{table}'"
                + (f", filtered where {where_clauses[0]}." if where_clauses else ".")
            )
        return sql, explanation, 0.72

    # Non-aggregate: SELECT rows, optionally joined for "selling products" style requests
    if top_n and entity_key == "product" and ("sell" in prompt.lower() or "sold" in prompt.lower()):
        sql = (
            "SELECT p.product_name,\n"
            "       SUM(oi.quantity) AS total_sold\n"
            "FROM order_items oi\n"
            "JOIN products p ON p.product_id = oi.product_id\n"
            "GROUP BY p.product_name\n"
            "ORDER BY total_sold DESC\n"
            f"LIMIT {top_n};"
        )
        explanation = (
            f"Joins 'order_items' with 'products', sums quantity sold per product, "
            f"and returns the top {top_n} best-selling products."
        )
        return sql, explanation, 0.78

    columns = ", ".join(meta["columns"])
    sql_lines = [f"SELECT {columns}", f"FROM {table}"]
    if where_clauses:
        sql_lines.append("WHERE " + " AND ".join(where_clauses))
    if order_desc or order_asc:
        order_col = _detect_measure_column(prompt, meta)
        if order_col == "*":
            order_col = date_col
        sql_lines.append(f"ORDER BY {order_col} {'ASC' if order_asc else 'DESC'}")
    if top_n:
        sql_lines.append(f"LIMIT {top_n};")
    else:
        sql_lines[-1] += ";"

    sql = "\n".join(sql_lines)
    explanation = (
        f"Selects records from '{table}'"
        + (f", filtered where {where_clauses[0]}" if where_clauses else "")
        + (f", limited to the top {top_n} rows" if top_n else "")
        + "."
    )
    return sql, explanation, 0.65


_SYSTEM_PROMPT = (
    "You are an expert SQL engineer. Convert the user's natural language request "
    "into a single, correct, well-formatted SQL query for the given dialect. "
    "Assume a reasonably normalized schema if none is provided, and choose sensible "
    "table/column names. Respond ONLY with strict JSON matching this schema: "
    '{"sql": "<the SQL query>", "explanation": "<1-3 sentence plain-English explanation>", '
    '"confidence": <float 0-1>}. Do not include markdown fences or any other text.'
)


def generate_sql(prompt: str, dialect: str = "sqlite", schema_context: Optional[str] = None) -> dict:
    """
    Main entry point. Returns dict with keys: sql, explanation, dialect, engine_used, confidence.
    """
    if is_ai_configured():
        user_prompt = f"Request: {prompt}\nDialect: {dialect}"
        if schema_context:
            user_prompt += f"\nSchema context:\n{schema_context}"
        result = ask_ai_json(_SYSTEM_PROMPT, user_prompt)
        # The model's JSON is checked field by field; anything unusable falls
        # back to the rule-based engine instead of failing the request.
        if isinstance(result, dict) and text_or(result.get("sql"), ""):
            return {
                "sql": text_or(result["sql"], ""),
                "explanation": text_or(result.get("explanation"), "Generated by AI engine."),
                "dialect": dialect,
                "engine_used": active_engine_name(),
                "confidence": min(max(number_or(result.get("confidence"), 0.85), 0.0), 1.0),
            }
    # Fallback: deterministic rule-based engine
    sql, explanation, confidence = _rule_based_generate(prompt, dialect)
    return {
        "sql": sql,
        "explanation": explanation,
        "dialect": dialect,
        "engine_used": "rule-based",
        "confidence": confidence,
    }

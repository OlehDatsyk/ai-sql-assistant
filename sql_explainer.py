"""
sql_explainer.py
Breaks a SQL query down clause-by-clause into plain-English explanations.
Deterministic regex/tokenizer based approach with optional AI enhancement.
"""

import re
from typing import List, Dict

from ai_service import ask_ai_json, is_ai_configured, active_engine_name, list_of_dicts, text_or

CLAUSE_ORDER = [
    "WITH", "SELECT", "FROM", "JOIN", "WHERE", "GROUP BY",
    "HAVING", "WINDOW", "ORDER BY", "LIMIT",
]

CLAUSE_PATTERNS = {
    "WITH": r"\bWITH\b.*?(?=\bSELECT\b)",
    "SELECT": r"\bSELECT\b.*?(?=\bFROM\b|$)",
    "FROM": r"\bFROM\b\s+[^\s,]+(?:\s+(?:AS\s+)?(?!WHERE\b|GROUP\b|ORDER\b|LIMIT\b|HAVING\b|JOIN\b|INNER\b|LEFT\b|RIGHT\b|FULL\b|CROSS\b|WINDOW\b|UNION\b)[^\s,]+)?",
    "JOIN": r"(?:INNER\s+|LEFT\s+|RIGHT\s+|FULL\s+|CROSS\s+)?JOIN\b.*?(?=\bINNER\b|\bLEFT\b|\bRIGHT\b|\bFULL\b|\bCROSS\b|\bJOIN\b|\bWHERE\b|\bGROUP\b|\bORDER\b|\bLIMIT\b|\bHAVING\b|$)",
    "WHERE": r"\bWHERE\b.*?(?=\bGROUP BY\b|\bORDER BY\b|\bLIMIT\b|\bHAVING\b|$)",
    "GROUP BY": r"\bGROUP BY\b.*?(?=\bHAVING\b|\bORDER BY\b|\bLIMIT\b|$)",
    "HAVING": r"\bHAVING\b.*?(?=\bORDER BY\b|\bLIMIT\b|$)",
    "ORDER BY": r"\bORDER BY\b.*?(?=\bLIMIT\b|$)",
    "LIMIT": r"\bLIMIT\b\s+\d+",
}

WINDOW_FN_PATTERN = re.compile(r"\b(\w+)\s*\([^)]*\)\s*OVER\s*\(([^)]*)\)", re.IGNORECASE)
SUBQUERY_PATTERN = re.compile(r"\(\s*SELECT\b", re.IGNORECASE)
CTE_PATTERN = re.compile(r"\bWITH\s+(\w+)\s+AS\s*\(", re.IGNORECASE)


def _clean(sql: str) -> str:
    return re.sub(r"\s+", " ", sql.strip())


def _extract_clause(pattern: str, sql: str) -> str:
    match = re.search(pattern, sql, re.IGNORECASE | re.DOTALL)
    return match.group(0).strip() if match else ""


def _explain_select(clause: str) -> str:
    cols = clause[len("SELECT"):].strip()
    if cols == "*":
        return "Retrieves all columns."
    parts = [c.strip() for c in cols.split(",")]
    if len(parts) <= 4:
        return f"Retrieves the columns: {', '.join(parts)}."
    return f"Retrieves {len(parts)} columns, including {', '.join(parts[:3])}, and others."


def _explain_from(clause: str) -> str:
    table = clause[len("FROM"):].strip()
    return f"Reads data starting from the table/source: {table}."


def _explain_join(clause: str) -> str:
    join_type_match = re.match(r"(INNER|LEFT|RIGHT|FULL|CROSS)?\s*JOIN\s+([^\s]+(?:\s+\S+)?)\s+ON\s+(.*)", clause, re.IGNORECASE)
    if join_type_match:
        jtype = (join_type_match.group(1) or "INNER").upper()
        table = join_type_match.group(2)
        condition = join_type_match.group(3)
        return f"{jtype} JOINs {table}, matching rows where {condition}."
    return f"Joins additional data: {clause}."


def _explain_where(clause: str) -> str:
    condition = clause[len("WHERE"):].strip()
    return f"Filters rows so that only those matching: {condition} are included."


def _explain_group_by(clause: str) -> str:
    cols = clause[len("GROUP BY"):].strip()
    return f"Groups the result set by: {cols}, collapsing rows that share these values."


def _explain_having(clause: str) -> str:
    condition = clause[len("HAVING"):].strip()
    return f"Filters the grouped results, keeping only groups where: {condition}."


def _explain_order_by(clause: str) -> str:
    cols = clause[len("ORDER BY"):].strip()
    return f"Sorts the final results by: {cols}."


def _explain_limit(clause: str) -> str:
    n = clause[len("LIMIT"):].strip()
    return f"Restricts the output to at most {n} row(s)."


EXPLAIN_FUNCS = {
    "SELECT": _explain_select,
    "FROM": _explain_from,
    "JOIN": _explain_join,
    "WHERE": _explain_where,
    "GROUP BY": _explain_group_by,
    "HAVING": _explain_having,
    "ORDER BY": _explain_order_by,
    "LIMIT": _explain_limit,
}


def _rule_based_explain(sql: str) -> Dict:
    clean_sql = _clean(sql)
    breakdown: List[dict] = []

    cte_names = CTE_PATTERN.findall(clean_sql)
    if cte_names:
        breakdown.append({
            "clause": "WITH (CTE)",
            "sql_fragment": f"WITH {', '.join(cte_names)} AS (...)",
            "explanation": (
                f"Defines {len(cte_names)} Common Table Expression(s) named "
                f"{', '.join(cte_names)} - temporary named result sets that can be "
                f"referenced later in the query, improving readability of complex logic."
            ),
        })

    for clause_name in ["SELECT", "FROM"]:
        fragment = _extract_clause(CLAUSE_PATTERNS[clause_name], clean_sql)
        if fragment:
            breakdown.append({
                "clause": clause_name,
                "sql_fragment": fragment,
                "explanation": EXPLAIN_FUNCS[clause_name](fragment),
            })

    for join_match in re.finditer(CLAUSE_PATTERNS["JOIN"], clean_sql, re.IGNORECASE):
        fragment = join_match.group(0).strip()
        if fragment:
            breakdown.append({
                "clause": "JOIN",
                "sql_fragment": fragment,
                "explanation": _explain_join(fragment),
            })

    for clause_name in ["WHERE", "GROUP BY", "HAVING", "ORDER BY", "LIMIT"]:
        fragment = _extract_clause(CLAUSE_PATTERNS[clause_name], clean_sql)
        if fragment:
            breakdown.append({
                "clause": clause_name,
                "sql_fragment": fragment,
                "explanation": EXPLAIN_FUNCS[clause_name](fragment),
            })

    window_fns = WINDOW_FN_PATTERN.findall(clean_sql)
    for fn_name, over_clause in window_fns:
        breakdown.append({
            "clause": "WINDOW FUNCTION",
            "sql_fragment": f"{fn_name}(...) OVER ({over_clause.strip()})",
            "explanation": (
                f"Applies the window function {fn_name.upper()} across a sliding set of rows "
                f"defined by ({over_clause.strip() or 'the entire result set'}), without "
                f"collapsing rows the way GROUP BY would."
            ),
        })

    inner_selects = list(SUBQUERY_PATTERN.finditer(clean_sql))
    if len(inner_selects) > (1 if clean_sql.upper().lstrip().startswith("(SELECT") else 0):
        breakdown.append({
            "clause": "SUBQUERY",
            "sql_fragment": "(SELECT ...)",
            "explanation": (
                "Contains one or more subqueries - nested SELECT statements evaluated first, "
                "whose results feed into the outer query's filtering, joining, or selection logic."
            ),
        })

    summary = _build_summary(clean_sql, breakdown)
    return {"summary": summary, "breakdown": breakdown}


def _build_summary(clean_sql: str, breakdown: List[dict]) -> str:
    has_join = any(item["clause"] == "JOIN" for item in breakdown)
    has_group = any(item["clause"] == "GROUP BY" for item in breakdown)
    has_where = any(item["clause"] == "WHERE" for item in breakdown)
    has_window = any(item["clause"] == "WINDOW FUNCTION" for item in breakdown)
    has_cte = any(item["clause"] == "WITH (CTE)" for item in breakdown)

    parts = ["This query retrieves data"]
    if has_join:
        parts.append("by combining multiple related tables")
    if has_where:
        parts.append("after filtering rows based on specific conditions")
    if has_group:
        parts.append("and aggregating results into groups")
    if has_window:
        parts.append("while computing running/window calculations across rows")
    if has_cte:
        parts.append("using named sub-results (CTEs) to structure the logic")

    return ", ".join(parts) + "."


_SYSTEM_PROMPT = (
    "You are an expert SQL teacher. Explain the given SQL query for a learner. "
    "Respond ONLY with strict JSON matching this schema: "
    '{"summary": "<1-2 sentence high level summary>", "breakdown": '
    '[{"clause": "<clause name>", "sql_fragment": "<the fragment>", "explanation": "<plain English>"}]}. '
    "Cover every clause present (SELECT, FROM, JOIN, WHERE, GROUP BY, HAVING, ORDER BY, LIMIT, CTEs, "
    "window functions, subqueries) in the order they appear. No markdown fences, no extra text."
)


def explain_sql(sql: str, dialect: str = "sqlite") -> dict:
    if is_ai_configured():
        result = ask_ai_json(_SYSTEM_PROMPT, f"SQL ({dialect}):\n{sql}")
        if isinstance(result, dict) and list_of_dicts(result.get("breakdown")):
            return {
                "summary": text_or(result.get("summary"), ""),
                "breakdown": result["breakdown"],
                "dialect": dialect,
                "engine_used": active_engine_name(),
            }
    result = _rule_based_explain(sql)
    return {
        "summary": result["summary"],
        "breakdown": result["breakdown"],
        "dialect": dialect,
        "engine_used": "rule-based",
    }

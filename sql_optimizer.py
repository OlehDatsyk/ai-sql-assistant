"""
sql_optimizer.py
Analyzes a SQL query and produces optimization suggestions: missing indexes,
SELECT * usage, inefficient patterns, and a rewritten "optimized" query when
a safe, mechanical improvement is possible.
"""

import re
from typing import List, Dict, Tuple

from ai_service import ask_ai_json, is_ai_configured, active_engine_name, list_of_dicts, number_or, text_or


def _clean(sql: str) -> str:
    return re.sub(r"\s+", " ", sql.strip())


def _find_tables(sql: str) -> List[str]:
    tables = re.findall(r"\bFROM\s+([a-zA-Z0-9_]+)", sql, re.IGNORECASE)
    tables += re.findall(r"\bJOIN\s+([a-zA-Z0-9_]+)", sql, re.IGNORECASE)
    return list(dict.fromkeys(tables))


def _find_where_columns(sql: str) -> List[str]:
    where_match = re.search(r"\bWHERE\b(.*?)(\bGROUP BY\b|\bORDER BY\b|\bLIMIT\b|$)", sql, re.IGNORECASE | re.DOTALL)
    if not where_match:
        return []
    condition = where_match.group(1)
    cols = re.findall(r"([a-zA-Z0-9_]+\.[a-zA-Z0-9_]+|[a-zA-Z0-9_]+)\s*(?:=|>|<|>=|<=|<>|!=|LIKE|IN|BETWEEN)", condition, re.IGNORECASE)
    return list(dict.fromkeys(c.split(".")[-1] for c in cols))


def _find_join_columns(sql: str) -> List[str]:
    ons = re.findall(r"\bON\b(.*?)(?=\bJOIN\b|\bWHERE\b|\bGROUP BY\b|\bORDER BY\b|\bLIMIT\b|$)", sql, re.IGNORECASE | re.DOTALL)
    cols = []
    for on_clause in ons:
        cols += re.findall(r"([a-zA-Z0-9_]+\.[a-zA-Z0-9_]+)", on_clause)
    return list(dict.fromkeys(c.split(".")[-1] for c in cols))


def _rule_based_optimize(sql: str, dialect: str) -> Dict:
    clean_sql = _clean(sql)
    suggestions: List[dict] = []
    complexity_score = 0
    optimized_sql = sql.strip()

    tables = _find_tables(clean_sql)
    where_cols = _find_where_columns(clean_sql)
    join_cols = _find_join_columns(clean_sql)

    # 1. SELECT * detection
    if re.search(r"\bSELECT\s+\*", clean_sql, re.IGNORECASE):
        suggestions.append({
            "type": "readability_performance",
            "severity": "medium",
            "message": (
                "Avoid SELECT *. Explicitly list only the columns you need - this "
                "reduces I/O, network payload, and protects the query from breaking "
                "when the table schema changes."
            ),
        })
        complexity_score += 1

    # 2. Missing WHERE on large-looking scans (heuristic: no WHERE present at all)
    if not re.search(r"\bWHERE\b", clean_sql, re.IGNORECASE) and tables:
        suggestions.append({
            "type": "full_table_scan",
            "severity": "high",
            "message": (
                f"No WHERE clause detected on {', '.join(tables)}. Without filtering, the "
                f"database must scan every row. Add a WHERE clause if you only need a subset."
            ),
        })
        complexity_score += 2

    # 3. Suggest indexes for filtered/joined columns
    index_candidates = list(dict.fromkeys(where_cols + join_cols))
    if index_candidates and tables:
        for col in index_candidates:
            table_guess = tables[0]
            suggestions.append({
                "type": "missing_index",
                "severity": "high",
                "message": (
                    f"Consider adding an index to speed up lookups: "
                    f"CREATE INDEX idx_{table_guess}_{col} ON {table_guess}({col});"
                ),
            })
        complexity_score += len(index_candidates)

    # 4. LIKE with leading wildcard
    if re.search(r"LIKE\s+'%", clean_sql, re.IGNORECASE):
        suggestions.append({
            "type": "non_sargable_predicate",
            "severity": "medium",
            "message": (
                "A LIKE pattern starting with '%' cannot use a standard B-tree index "
                "and forces a full scan. If possible, use a full-text index or avoid "
                "leading wildcards."
            ),
        })
        complexity_score += 1

    # 5. OR conditions across different columns
    if re.search(r"\bWHERE\b.*\bOR\b", clean_sql, re.IGNORECASE):
        suggestions.append({
            "type": "or_condition",
            "severity": "low",
            "message": (
                "OR conditions can prevent efficient index usage. If both sides filter "
                "on indexed columns, consider rewriting as a UNION of two indexed queries."
            ),
        })
        complexity_score += 1

    # 6. Correlated subquery detection (very rough heuristic)
    if re.search(r"\(\s*SELECT\b.*\bWHERE\b.*=\s*[a-zA-Z0-9_]+\.[a-zA-Z0-9_]+", clean_sql, re.IGNORECASE | re.DOTALL):
        suggestions.append({
            "type": "correlated_subquery",
            "severity": "medium",
            "message": (
                "This looks like it may contain a correlated subquery, which re-executes "
                "once per outer row. Consider rewriting as a JOIN or a window function for "
                "better performance."
            ),
        })
        complexity_score += 2

    # 7. DISTINCT overuse
    if re.search(r"\bSELECT\s+DISTINCT\b", clean_sql, re.IGNORECASE):
        suggestions.append({
            "type": "distinct_usage",
            "severity": "low",
            "message": (
                "DISTINCT requires sorting/hashing the full result set to remove duplicates. "
                "Verify duplicates are actually possible; if not, removing DISTINCT avoids "
                "unnecessary overhead."
            ),
        })
        complexity_score += 1

    # 8. Function on indexed column in WHERE (breaks index usage)
    if re.search(r"WHERE\s+\w+\(\s*[a-zA-Z0-9_.]+\s*\)", clean_sql, re.IGNORECASE):
        suggestions.append({
            "type": "function_on_column",
            "severity": "medium",
            "message": (
                "Applying a function to a column inside WHERE (e.g. strftime(date_col)) "
                "prevents the database from using an index on that column. Where possible, "
                "rewrite as a sargable range condition, e.g. date_col >= '2024-01-01' AND "
                "date_col < '2025-01-01'."
            ),
        })
        complexity_score += 1

    # Mechanical rewrite: SELECT * -> explicit-ish note only (we don't know the schema),
    # so the "optimized" query mainly normalizes formatting and adds a LIMIT hint if absent
    # on an unbounded, unaggregated SELECT.
    optimized_sql = sql.strip().rstrip(";").rstrip()
    needs_limit_note = (
        not re.search(r"\bLIMIT\b", optimized_sql, re.IGNORECASE)
        and not re.search(r"\b(COUNT|SUM|AVG|MIN|MAX)\s*\(", optimized_sql, re.IGNORECASE)
        and re.match(r"\s*SELECT\b", optimized_sql, re.IGNORECASE)
    )
    optimized_sql += ";"
    if needs_limit_note:
        optimized_sql += "\n-- Consider adding LIMIT/pagination for large result sets"

    if not suggestions:
        suggestions.append({
            "type": "info",
            "severity": "info",
            "message": "No obvious performance issues detected. Query looks reasonably efficient.",
        })

    complexity_score = min(complexity_score, 10)

    return {
        "optimized_sql": optimized_sql,
        "suggestions": suggestions,
        "complexity_score": complexity_score,
    }


_SYSTEM_PROMPT = (
    "You are a senior database performance engineer. Analyze the given SQL query and "
    "produce actionable optimization advice. Respond ONLY with strict JSON: "
    '{"optimized_sql": "<rewritten/optimized query, or the original if already optimal>", '
    '"suggestions": [{"type": "<short type>", "severity": "low|medium|high|info", "message": "<advice>"}], '
    '"complexity_score": <integer 0-10, 10 = most complex/expensive>}. No markdown fences, no extra text.'
)


def optimize_sql(sql: str, dialect: str = "sqlite") -> dict:
    if is_ai_configured():
        result = ask_ai_json(_SYSTEM_PROMPT, f"Dialect: {dialect}\nSQL:\n{sql}")
        if isinstance(result, dict) and list_of_dicts(result.get("suggestions")):
            return {
                "original_sql": sql,
                "optimized_sql": text_or(result.get("optimized_sql"), sql),
                "suggestions": result["suggestions"],
                "complexity_score": int(number_or(result.get("complexity_score"), 0)),
                "dialect": dialect,
            }
    result = _rule_based_optimize(sql, dialect)
    return {
        "original_sql": sql,
        "optimized_sql": result["optimized_sql"],
        "suggestions": result["suggestions"],
        "complexity_score": result["complexity_score"],
        "dialect": dialect,
    }

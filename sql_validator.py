"""
sql_validator.py
Validates SQL for syntax errors, logic issues, and unsafe/dangerous statements.
Uses sqlite3's own parser for authoritative syntax checking (via EXPLAIN on an
in-memory connection) plus rule-based heuristics for logic/safety warnings.
"""

import re
import sqlite3
from typing import List, Dict

DANGEROUS_PATTERNS = [
    (r"\bDROP\s+DATABASE\b", "DROP DATABASE is extremely destructive and irreversible."),
    (r"\bDROP\s+TABLE\b", "DROP TABLE permanently deletes a table and all its data."),
    (r"\bTRUNCATE\b", "TRUNCATE irreversibly removes all rows from a table."),
    (r"\bDELETE\s+FROM\s+\w+\s*;?\s*$", "DELETE without a WHERE clause will remove ALL rows from the table."),
    (r"\bUPDATE\s+\w+\s+SET\b(?!.*\bWHERE\b)", "UPDATE without a WHERE clause will modify ALL rows in the table."),
    (r"\bGRANT\b", "GRANT changes database permissions and should be reviewed carefully."),
    (r"\bALTER\s+TABLE\b.*\bDROP\s+COLUMN\b", "Dropping a column permanently deletes that column's data."),
    (r"--", "Inline comment detected - verify it isn't hiding or truncating logic."),
    (r";\s*--", "Statement terminator followed by a comment; check for SQL injection patterns."),
    (r"\bxp_cmdshell\b", "xp_cmdshell can execute OS-level shell commands - extremely dangerous."),
]

SYNTAX_KEYWORDS_START = ("SELECT", "INSERT", "UPDATE", "DELETE", "CREATE", "ALTER",
                          "DROP", "WITH", "TRUNCATE", "GRANT", "REVOKE", "EXPLAIN", "PRAGMA")


def _check_balance(sql: str) -> List[dict]:
    errors = []
    if sql.count("(") != sql.count(")"):
        errors.append({
            "type": "syntax",
            "message": f"Unbalanced parentheses: {sql.count('(')} opening vs {sql.count(')')} closing.",
        })
    single_quotes = sql.count("'") - sql.count("''") * 2
    if single_quotes % 2 != 0:
        errors.append({
            "type": "syntax",
            "message": "Unbalanced single quotes detected - a string literal may not be closed.",
        })
    return errors


def _check_syntax_via_sqlite(sql: str) -> List[dict]:
    """Uses SQLite's own parser (best-effort) to catch real syntax errors for
    SELECT statements, and a lightweight prepare check for others."""
    errors = []
    conn = sqlite3.connect(":memory:")
    try:
        cursor = conn.cursor()
        statements = [s.strip() for s in sql.split(";") if s.strip()]
        for stmt in statements:
            try:
                cursor.execute(f"EXPLAIN {stmt}")
            except sqlite3.OperationalError as exc:
                message = str(exc)
                # "no such table" is expected since we have no schema loaded; ignore those.
                if "no such table" in message.lower() or "no such column" in message.lower():
                    continue
                errors.append({"type": "syntax", "message": f"SQLite parser error: {message}"})
    finally:
        conn.close()
    return errors


def _check_logic(sql: str) -> List[dict]:
    warnings = []
    upper_sql = sql.upper()

    if "GROUP BY" not in upper_sql and re.search(r"\bHAVING\b", sql, re.IGNORECASE):
        warnings.append({
            "type": "logic",
            "message": "HAVING is used without GROUP BY - HAVING normally filters grouped results.",
        })

    select_match = re.search(r"SELECT\s+(.*?)\s+FROM", sql, re.IGNORECASE | re.DOTALL)
    if select_match and "GROUP BY" in upper_sql:
        select_cols = [c.strip() for c in select_match.group(1).split(",")]
        agg_funcs = ("COUNT(", "SUM(", "AVG(", "MIN(", "MAX(")
        non_agg_cols = [c for c in select_cols if not any(f in c.upper() for f in agg_funcs) and c != "*"]
        group_by_match = re.search(r"GROUP BY\s+(.*?)(?:HAVING|ORDER BY|LIMIT|$)", sql, re.IGNORECASE | re.DOTALL)
        group_cols_raw = group_by_match.group(1).strip() if group_by_match else ""
        for col in non_agg_cols:
            base_col = col.split(" AS ")[0].strip().split(".")[-1]
            if base_col and base_col not in group_cols_raw:
                warnings.append({
                    "type": "logic",
                    "message": (
                        f"Column '{base_col}' appears in SELECT but not in GROUP BY and is not "
                        f"aggregated - this may cause ambiguous or engine-dependent results in "
                        f"strict SQL modes (e.g. PostgreSQL, MySQL with ONLY_FULL_GROUP_BY)."
                    ),
                })
                break  # avoid flooding with repeats

    if re.search(r"\bJOIN\b(?!.*\bON\b)", sql, re.IGNORECASE) and "USING" not in upper_sql and "NATURAL" not in upper_sql:
        # crude check: a JOIN keyword exists somewhere with no ON anywhere after it in the string
        join_positions = [m.start() for m in re.finditer(r"\bJOIN\b", sql, re.IGNORECASE)]
        on_positions = [m.start() for m in re.finditer(r"\bON\b", sql, re.IGNORECASE)]
        if join_positions and not any(on > jp for jp in join_positions for on in on_positions):
            warnings.append({
                "type": "logic",
                "message": "JOIN detected without an ON/USING clause - this produces a cartesian product.",
            })

    if re.search(r"=\s*NULL", sql, re.IGNORECASE) or re.search(r"!=\s*NULL", sql, re.IGNORECASE):
        warnings.append({
            "type": "logic",
            "message": "Comparing to NULL with = or != always evaluates to NULL/unknown. Use IS NULL / IS NOT NULL instead.",
        })

    return warnings


def _check_safety(sql: str) -> List[dict]:
    warnings = []
    for pattern, message in DANGEROUS_PATTERNS:
        if re.search(pattern, sql, re.IGNORECASE):
            warnings.append({"type": "safety", "message": message})
    return warnings


def validate_sql(sql: str, dialect: str = "sqlite") -> Dict:
    trimmed = sql.strip()
    errors: List[dict] = []
    warnings: List[dict] = []

    if not trimmed:
        errors.append({"type": "syntax", "message": "Query is empty."})
        return {"is_valid": False, "errors": errors, "warnings": warnings, "risk_level": "none"}

    first_word = re.match(r"^\s*([A-Za-z]+)", trimmed)
    if not first_word or first_word.group(1).upper() not in SYNTAX_KEYWORDS_START:
        errors.append({
            "type": "syntax",
            "message": f"Query does not start with a recognized SQL statement keyword "
                       f"(found '{first_word.group(1) if first_word else trimmed[:10]}').",
        })

    errors.extend(_check_balance(trimmed))
    errors.extend(_check_syntax_via_sqlite(trimmed))
    warnings.extend(_check_logic(trimmed))

    safety_warnings = _check_safety(trimmed)
    warnings.extend(safety_warnings)

    risk_level = "none"
    high_risk_terms = ["DROP DATABASE", "DROP TABLE", "TRUNCATE", "without a WHERE", "xp_cmdshell"]
    if any(any(term.lower() in w["message"].lower() for term in high_risk_terms) for w in safety_warnings):
        risk_level = "high"
    elif safety_warnings:
        risk_level = "medium"
    elif warnings:
        risk_level = "low"

    is_valid = len(errors) == 0

    return {
        "is_valid": is_valid,
        "errors": errors,
        "warnings": warnings,
        "risk_level": risk_level,
    }

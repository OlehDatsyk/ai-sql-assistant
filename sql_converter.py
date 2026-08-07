"""
sql_converter.py
Converts SQL between common dialects: SQLite, PostgreSQL, MySQL, and
Microsoft SQL Server. This performs the most common, mechanically safe
syntax substitutions (LIMIT/TOP, quoting, date functions, autoincrement,
string concatenation) and reports notes about differences that may still
require manual review.
"""

import re
from typing import List, Tuple

DIALECTS = {"sqlite", "postgresql", "mysql", "mssql"}


def _normalize(dialect: str) -> str:
    d = dialect.lower().strip()
    aliases = {
        "postgres": "postgresql", "pg": "postgresql",
        "sql server": "mssql", "sqlserver": "mssql", "tsql": "mssql",
        "mariadb": "mysql",
    }
    return aliases.get(d, d)


def _convert_limit(sql: str, target: str, notes: List[str]) -> str:
    limit_match = re.search(r"\bLIMIT\s+(\d+)\s*;?\s*$", sql, re.IGNORECASE)
    if not limit_match:
        return sql
    n = limit_match.group(1)
    if target == "mssql":
        without_limit = sql[:limit_match.start()].rstrip().rstrip(";")
        new_sql = re.sub(
            r"^\s*SELECT\b", f"SELECT TOP {n}", without_limit, count=1, flags=re.IGNORECASE
        )
        notes.append("Converted LIMIT to SQL Server's TOP clause.")
        return new_sql + ";"
    return sql


def _convert_autoincrement(sql: str, source: str, target: str, notes: List[str]) -> str:
    patterns = {
        "sqlite": r"\bINTEGER\s+PRIMARY\s+KEY\s+AUTOINCREMENT\b",
        "mysql": r"\bINT\s+AUTO_INCREMENT\b",
        "postgresql": r"\bSERIAL\b",
        "mssql": r"\bINT\s+IDENTITY\(1,1\)\b",
    }
    replacements = {
        "sqlite": "INTEGER PRIMARY KEY AUTOINCREMENT",
        "mysql": "INT AUTO_INCREMENT",
        "postgresql": "SERIAL",
        "mssql": "INT IDENTITY(1,1)",
    }
    source_pattern = patterns.get(source)
    if source_pattern and re.search(source_pattern, sql, re.IGNORECASE):
        sql = re.sub(source_pattern, replacements[target], sql, flags=re.IGNORECASE)
        notes.append(f"Converted auto-increment primary key syntax from {source} to {target}.")
    return sql


def _convert_quoting(sql: str, target: str, notes: List[str]) -> str:
    # Convert double-quoted identifiers (ANSI/SQLite/Postgres style) to backticks for MySQL
    if target == "mysql" and '"' in sql:
        sql = re.sub(r'"([A-Za-z_][A-Za-z0-9_]*)"', r"`\1`", sql)
        notes.append("Converted double-quoted identifiers to MySQL backtick quoting.")
    elif target in ("postgresql", "sqlite") and "`" in sql:
        sql = re.sub(r"`([A-Za-z_][A-Za-z0-9_]*)`", r'"\1"', sql)
        notes.append(f"Converted backtick-quoted identifiers to double-quote quoting for {target}.")
    elif target == "mssql":
        sql = re.sub(r'"([A-Za-z_][A-Za-z0-9_]*)"', r"[\1]", sql)
        sql = re.sub(r"`([A-Za-z_][A-Za-z0-9_]*)`", r"[\1]", sql)
        if "[" in sql:
            notes.append("Converted identifier quoting to SQL Server bracket syntax.")
    return sql


def _convert_string_concat(sql: str, target: str, notes: List[str]) -> str:
    if "||" in sql:
        if target == "mysql":
            def repl(match):
                parts = [p.strip() for p in match.group(0).split("||")]
                return "CONCAT(" + ", ".join(parts) + ")"
            new_sql = re.sub(r"[^\s,()]+(?:\s*\|\|\s*[^\s,()]+)+", repl, sql)
            if new_sql != sql:
                notes.append("Converted '||' string concatenation to MySQL's CONCAT().")
            sql = new_sql
        elif target == "mssql":
            sql = sql.replace("||", "+")
            notes.append("Converted '||' string concatenation to SQL Server's '+' operator.")
    return sql


def _convert_date_functions(sql: str, source: str, target: str, notes: List[str]) -> str:
    if source == "sqlite" and "strftime" in sql.lower():
        if target == "postgresql":
            sql = re.sub(
                r"strftime\(\s*'%Y-%m'\s*,\s*([^)]+?)\s*\)", r"TO_CHAR(\1, 'YYYY-MM')", sql, flags=re.IGNORECASE
            )
            sql = re.sub(
                r"strftime\(\s*'%Y'\s*,\s*([^)]+?)\s*\)", r"TO_CHAR(\1, 'YYYY')", sql, flags=re.IGNORECASE
            )
            notes.append("Converted SQLite strftime() date formatting to PostgreSQL TO_CHAR().")
        elif target == "mysql":
            sql = re.sub(
                r"strftime\(\s*'%Y-%m'\s*,\s*([^)]+?)\s*\)", r"DATE_FORMAT(\1, '%Y-%m')", sql, flags=re.IGNORECASE
            )
            sql = re.sub(
                r"strftime\(\s*'%Y'\s*,\s*([^)]+?)\s*\)", r"DATE_FORMAT(\1, '%Y')", sql, flags=re.IGNORECASE
            )
            notes.append("Converted SQLite strftime() date formatting to MySQL DATE_FORMAT().")
        elif target == "mssql":
            notes.append(
                "SQLite strftime() has no direct SQL Server equivalent - manually convert to "
                "FORMAT() or CONVERT() based on the desired output format."
            )
    if "now()" in sql.lower() and source != target:
        notes.append("Verify current-timestamp function name (NOW(), GETDATE(), CURRENT_TIMESTAMP) matches the target dialect.")
    return sql


def convert_sql(sql: str, source_dialect: str = "sqlite", target_dialect: str = "postgresql") -> Tuple[str, List[str]]:
    source = _normalize(source_dialect)
    target = _normalize(target_dialect)
    notes: List[str] = []

    if source not in DIALECTS or target not in DIALECTS:
        notes.append(f"Unrecognized dialect(s): {source_dialect} -> {target_dialect}. Supported: sqlite, postgresql, mysql, mssql.")
        return sql, notes

    if source == target:
        notes.append("Source and target dialects are the same - no conversion necessary.")
        return sql.strip(), notes

    converted = sql.strip()
    converted = _convert_autoincrement(converted, source, target, notes)
    converted = _convert_quoting(converted, target, notes)
    converted = _convert_string_concat(converted, target, notes)
    converted = _convert_date_functions(converted, source, target, notes)
    converted = _convert_limit(converted, target, notes)

    if target == "mssql" and re.search(r"\bLIMIT\b", converted, re.IGNORECASE):
        notes.append("SQL Server does not support LIMIT directly in all versions; consider OFFSET/FETCH for pagination.")

    if not notes:
        notes.append("No dialect-specific syntax differences were detected; query is likely portable as-is.")

    if not converted.rstrip().endswith(";"):
        converted = converted.rstrip() + ";"

    return converted, notes

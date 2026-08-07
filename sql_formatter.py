"""
sql_formatter.py
Beautifies SQL text: uppercases keywords, aligns major clauses onto their own
lines, and indents nested elements for readability.
"""

import re

MAJOR_KEYWORDS = [
    "SELECT", "FROM", "WHERE", "GROUP BY", "HAVING", "ORDER BY", "LIMIT",
    "OFFSET", "UNION ALL", "UNION", "INSERT INTO", "VALUES", "UPDATE", "SET",
    "DELETE FROM", "CREATE TABLE", "CREATE INDEX", "WITH",
]

JOIN_KEYWORDS = [
    "LEFT OUTER JOIN", "RIGHT OUTER JOIN", "FULL OUTER JOIN", "INNER JOIN",
    "LEFT JOIN", "RIGHT JOIN", "FULL JOIN", "CROSS JOIN", "JOIN",
]

ALL_KEYWORDS = sorted(
    set(MAJOR_KEYWORDS + JOIN_KEYWORDS + [
        "AND", "OR", "ON", "AS", "IN", "NOT", "NULL", "IS", "LIKE", "BETWEEN",
        "DISTINCT", "ASC", "DESC", "CASE", "WHEN", "THEN", "ELSE", "END",
        "EXISTS", "COUNT", "SUM", "AVG", "MIN", "MAX", "OVER", "PARTITION BY",
    ]),
    key=len, reverse=True,
)


def _uppercase_keywords(sql: str) -> str:
    def repl(match):
        return match.group(0).upper()

    result = sql
    for kw in ALL_KEYWORDS:
        pattern = r"(?<![A-Za-z0-9_])" + re.escape(kw) + r"(?![A-Za-z0-9_])"
        result = re.sub(pattern, repl, result, flags=re.IGNORECASE)
    return result


def format_sql(sql: str, dialect: str = "sqlite") -> str:
    text = re.sub(r"\s+", " ", sql.strip())
    text = _uppercase_keywords(text)

    # Break major clauses onto new lines
    for kw in sorted(MAJOR_KEYWORDS, key=len, reverse=True):
        text = re.sub(rf"(?<!^)\s*\b{re.escape(kw)}\b", f"\n{kw}", text)

    # Break JOINs onto their own lines
    for kw in JOIN_KEYWORDS:
        text = re.sub(rf"\s*\b{re.escape(kw)}\b", f"\n{kw}", text)

    # Indent AND/OR inside WHERE/HAVING/ON for readability
    lines = text.split("\n")
    formatted_lines = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.upper().startswith(("AND ", "OR ")):
            formatted_lines.append("    " + stripped)
        elif re.match(r"^(LEFT|RIGHT|FULL|INNER|CROSS)?\s*JOIN\b", stripped, re.IGNORECASE):
            formatted_lines.append(stripped)
        else:
            formatted_lines.append(stripped)

    # Split comma-separated SELECT columns onto their own indented lines
    final_lines = []
    for line in formatted_lines:
        if line.upper().startswith("SELECT ") and "," in line:
            head, cols = line.split(" ", 1)
            col_list = [c.strip() for c in _split_top_level(cols)]
            final_lines.append(head)
            for i, col in enumerate(col_list):
                suffix = "," if i < len(col_list) - 1 else ""
                final_lines.append(f"    {col}{suffix}")
        else:
            final_lines.append(line)

    result = "\n".join(final_lines).strip()
    if not result.endswith(";"):
        result += ";"
    return result


def _split_top_level(text: str):
    """Split on commas that are not nested inside parentheses (e.g. function calls)."""
    parts = []
    depth = 0
    current = ""
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(current)
            current = ""
        else:
            current += ch
    if current.strip():
        parts.append(current)
    return parts

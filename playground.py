"""
playground.py
An isolated, per-process SQLite sandbox for the Database Playground feature.
Seeded with realistic sample tables so users can experiment immediately.
Blocks destructive statements unless explicitly confirmed by the caller.
"""

import re
import sqlite3
import threading
import time
from typing import List, Tuple

_lock = threading.Lock()
_connection = None

BLOCKED_UNCONFIRMED = [
    r"\bDROP\s+DATABASE\b",
    r"\bDROP\s+TABLE\b",
    r"\bTRUNCATE\b",
    r"\bATTACH\s+DATABASE\b",
    r"\bDELETE\s+FROM\s+\w+\s*;?\s*$",   # DELETE with no WHERE
    r"\bUPDATE\s+\w+\s+SET\b(?!.*\bWHERE\b)",  # UPDATE with no WHERE
]

ALWAYS_BLOCKED = [
    r"\bPRAGMA\s+writable_schema\b",
    r"\bATTACH\s+",
    r"\bDETACH\s+",
]

SANDBOX_MESSAGE = "This statement is not permitted in the shared playground sandbox."

# The playground is one shared connection behind one lock, so a single
# runaway query would block every visitor. Keep each run bounded.
QUERY_TIME_LIMIT_SECONDS = 2.0
MAX_RESULT_ROWS = 1000
MAX_DATABASE_PAGES = 12800  # 50 MB at SQLite's default 4 KiB page size

# PRAGMAs that only describe the schema. Every other PRAGMA (writable_schema,
# temp_store_directory, max_page_count, ...) is refused by the authorizer.
INTROSPECTION_PRAGMAS = {
    "table_info", "table_xinfo", "table_list", "index_list", "index_info",
    "index_xinfo", "foreign_key_list", "foreign_key_check", "integrity_check",
    "quick_check",
}

SEED_SQL = """
CREATE TABLE customers (
    customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    signup_date TEXT NOT NULL
);

CREATE TABLE products (
    product_id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_name TEXT NOT NULL,
    category TEXT NOT NULL,
    price REAL NOT NULL
);

CREATE TABLE orders (
    order_id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL,
    order_date TEXT NOT NULL,
    status TEXT NOT NULL,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);

CREATE TABLE order_items (
    order_item_id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL,
    FOREIGN KEY (order_id) REFERENCES orders(order_id),
    FOREIGN KEY (product_id) REFERENCES products(product_id)
);

CREATE TABLE employees (
    employee_id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    department TEXT NOT NULL,
    hire_date TEXT NOT NULL,
    salary REAL NOT NULL
);

INSERT INTO customers (first_name, last_name, email, signup_date) VALUES
    ('Ava', 'Thompson', 'ava.t@example.com', '2024-01-15'),
    ('Liam', 'Garcia', 'liam.g@example.com', '2024-03-02'),
    ('Noah', 'Chen', 'noah.c@example.com', '2024-06-20'),
    ('Emma', 'Patel', 'emma.p@example.com', '2025-01-10'),
    ('Olivia', 'Novak', 'olivia.n@example.com', '2025-05-28');

INSERT INTO products (product_name, category, price) VALUES
    ('Wireless Mouse', 'Electronics', 19.99),
    ('Mechanical Keyboard', 'Electronics', 79.99),
    ('Standing Desk', 'Furniture', 349.00),
    ('Desk Lamp', 'Furniture', 24.50),
    ('USB-C Hub', 'Electronics', 34.99),
    ('Ergonomic Chair', 'Furniture', 219.00);

INSERT INTO orders (customer_id, order_date, status) VALUES
    (1, '2025-02-01', 'completed'),
    (1, '2025-04-11', 'completed'),
    (2, '2025-03-22', 'completed'),
    (3, '2025-06-30', 'cancelled'),
    (4, '2025-07-05', 'completed'),
    (5, '2025-07-19', 'pending');

INSERT INTO order_items (order_id, product_id, quantity) VALUES
    (1, 1, 2), (1, 2, 1),
    (2, 3, 1), (2, 4, 2),
    (3, 5, 3),
    (4, 6, 1),
    (5, 1, 1), (5, 5, 1),
    (6, 2, 1);

INSERT INTO employees (full_name, department, hire_date, salary) VALUES
    ('Sarah Kim', 'Engineering', '2022-04-11', 98000),
    ('James Wright', 'Sales', '2023-09-01', 61000),
    ('Priya Shah', 'Engineering', '2024-02-19', 105000),
    ('Marcus Lee', 'Marketing', '2021-11-05', 72000),
    ('Fatima Ali', 'Sales', '2025-01-20', 58000);
"""


def _authorize(action, arg1, arg2, db_name, trigger) -> int:
    """SQLite authorizer: the real sandbox boundary.

    The regexes above give friendly early messages, but SQL can be spelled in
    ways they miss (ATTACH'file'AS x, ATTACH/**/'file', VACUUM INTO 'file').
    The authorizer sees the parsed statement, whatever the spelling.
    """
    if action in (sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH):
        return sqlite3.SQLITE_DENY  # ATTACH and VACUUM INTO open files on the server
    if action == sqlite3.SQLITE_PRAGMA and (arg1 or "").lower() not in INTROSPECTION_PRAGMAS:
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def _new_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.executescript(SEED_SQL)
    conn.commit()
    conn.execute(f"PRAGMA max_page_count = {MAX_DATABASE_PAGES}")
    # Visitor SQL must never reach the file system: no attached databases at
    # all (this also stops VACUUM INTO), and the authorizer as a second guard.
    conn.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
    conn.set_authorizer(_authorize)
    return conn


def _get_connection() -> sqlite3.Connection:
    global _connection
    if _connection is None:
        _connection = _new_connection()
    return _connection


def reset_playground() -> str:
    global _connection
    with _lock:
        if _connection is not None:
            _connection.close()
        _connection = _new_connection()
    return "Playground database has been reset to its default seeded state."


def _is_blocked(sql: str, confirmed: bool) -> Tuple[bool, str]:
    for pattern in ALWAYS_BLOCKED:
        if re.search(pattern, sql, re.IGNORECASE):
            return True, SANDBOX_MESSAGE
    if not confirmed:
        for pattern in BLOCKED_UNCONFIRMED:
            if re.search(pattern, sql, re.IGNORECASE):
                return True, (
                    "This statement looks destructive (e.g. DROP, TRUNCATE, or an "
                    "unconditional DELETE/UPDATE). Add a WHERE clause, or resend with "
                    "confirmation if this is intentional."
                )
    return False, ""


def split_statements(sql: str) -> List[str]:
    """Split a script into statements on the semicolons that end them.

    A plain split(";") also cut inside string literals, comments and
    CREATE TRIGGER bodies; sqlite3.complete_statement knows the difference.
    An unterminated last statement is kept, so SQLite can report its error.
    """
    statements, current = [], ""
    for piece in sql.split(";"):
        current += piece + ";"
        if sqlite3.complete_statement(current):
            statements.append(current)
            current = ""
    statements.append(current[:-1])  # whatever follows the last terminator
    return [s.strip() for s in statements if not _only_comments(s)]


def _only_comments(statement: str) -> bool:
    """True for empty pieces such as ";;" or a trailing "-- note"."""
    text = re.sub(r"/\*.*?\*/", " ", statement, flags=re.S)
    text = re.sub(r"--[^\n]*", " ", text)
    return not text.strip(" \t\r\n;")


def run_query(sql: str, confirmed: bool = False) -> dict:
    trimmed = sql.strip()
    if not trimmed:
        return {"columns": [], "rows": [], "row_count": 0, "execution_time_ms": 0.0, "message": "Empty query."}

    blocked, reason = _is_blocked(trimmed, confirmed)
    if blocked:
        raise PermissionError(reason)

    conn = _get_connection()
    start = time.perf_counter()
    with _lock:
        deadline = time.monotonic() + QUERY_TIME_LIMIT_SECONDS
        # SQLite calls this every 10k VM steps; a true result aborts the query.
        conn.set_progress_handler(lambda: time.monotonic() > deadline, 10000)
        cursor = conn.cursor()
        truncated = False
        try:
            statements = split_statements(trimmed)
            columns: List[str] = []
            rows: List[list] = []
            for stmt in statements:
                cursor.execute(stmt)
                if cursor.description:
                    columns = [desc[0] for desc in cursor.description]
                    rows = [list(r) for r in cursor.fetchmany(MAX_RESULT_ROWS + 1)]
                    truncated = len(rows) > MAX_RESULT_ROWS
                    rows = rows[:MAX_RESULT_ROWS]
            conn.commit()
        except sqlite3.Error as exc:
            conn.rollback()
            if "interrupted" in str(exc):
                raise ValueError(
                    f"The query was stopped after {QUERY_TIME_LIMIT_SECONDS:g} seconds. Add a LIMIT, "
                    "a narrower WHERE clause, or a stopping condition to a recursive CTE."
                )
            if "database or disk is full" in str(exc):
                raise ValueError(
                    f"The playground database is full ({MAX_DATABASE_PAGES * 4 // 1024} MB). "
                    "Delete some rows or reset the playground."
                )
            if "not authorized" in str(exc) or "authorization denied" in str(exc) \
                    or "too many attached databases" in str(exc):
                raise PermissionError(SANDBOX_MESSAGE)
            raise ValueError(str(exc))
        finally:
            conn.set_progress_handler(None, 0)
    elapsed_ms = (time.perf_counter() - start) * 1000

    message = None
    if truncated:
        message = f"Showing the first {MAX_RESULT_ROWS} rows."
    if not columns:
        message = f"Statement executed successfully. {cursor.rowcount if cursor.rowcount != -1 else 0} row(s) affected."

    # Normalize row values to strings so the API response schema stays simple and safe
    safe_rows = [[("" if v is None else str(v)) for v in row] for row in rows]

    return {
        "columns": columns,
        "rows": safe_rows,
        "row_count": len(safe_rows),
        "execution_time_ms": round(elapsed_ms, 3),
        "message": message,
    }

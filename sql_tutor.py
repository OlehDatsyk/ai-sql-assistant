"""
sql_tutor.py
Generates SQL learning lessons. Ships with a complete built-in curriculum so
the Learning Center works with zero configuration, and upgrades to
AI-generated lessons when a provider is configured.
"""

from typing import Optional

from ai_service import ask_ai_json, is_ai_configured, active_engine_name, text_or

BUILTIN_LESSONS = {
    "select": {
        "title": "The SELECT Statement",
        "difficulty": "beginner",
        "content": (
            "SELECT is the foundation of reading data from a relational database. "
            "At its simplest, `SELECT column1, column2 FROM table_name;` retrieves "
            "specific columns from a table. Using `SELECT *` returns every column, "
            "which is convenient for exploration but should be avoided in production "
            "code because it is fragile and wasteful.\n\n"
            "You can transform data as you select it: `SELECT price * quantity AS total "
            "FROM order_items;` computes a new value per row. Combine SELECT with WHERE "
            "to filter rows, ORDER BY to sort them, and LIMIT to cap how many rows come "
            "back. Mastering SELECT is the first step toward every other SQL skill."
        ),
    },
    "joins": {
        "title": "JOINs - Combining Tables",
        "difficulty": "beginner",
        "content": (
            "Relational databases spread data across multiple related tables to avoid "
            "duplication. JOINs let you recombine that data at query time.\n\n"
            "An INNER JOIN returns only rows that have a match in both tables: "
            "`SELECT o.order_id, c.name FROM orders o JOIN customers c ON "
            "o.customer_id = c.customer_id;`\n\n"
            "A LEFT JOIN returns every row from the left table, filling in NULLs when "
            "there's no match on the right - useful for finding 'customers with no "
            "orders' by checking for NULL order_id values afterward.\n\n"
            "RIGHT JOIN mirrors LEFT JOIN from the other table's perspective, and FULL "
            "JOIN keeps unmatched rows from both sides. Always specify the join "
            "condition with ON to avoid an accidental cartesian product."
        ),
    },
    "group_by": {
        "title": "GROUP BY and Aggregation",
        "difficulty": "intermediate",
        "content": (
            "GROUP BY collapses multiple rows sharing the same value into a single "
            "summary row, typically paired with aggregate functions like COUNT, SUM, "
            "AVG, MIN, and MAX.\n\n"
            "`SELECT department, AVG(salary) FROM employees GROUP BY department;` "
            "returns one row per department with its average salary.\n\n"
            "Every non-aggregated column in SELECT must appear in GROUP BY, or the "
            "result becomes ambiguous. Use HAVING (not WHERE) to filter on aggregated "
            "values, since WHERE runs before aggregation and can't see the aggregate "
            "result: `... GROUP BY department HAVING AVG(salary) > 60000;`"
        ),
    },
    "indexes": {
        "title": "Indexes - Speeding Up Queries",
        "difficulty": "intermediate",
        "content": (
            "An index is a separate data structure (usually a B-tree) that lets the "
            "database find rows without scanning the entire table, much like an index "
            "at the back of a book.\n\n"
            "`CREATE INDEX idx_customers_email ON customers(email);` speeds up lookups "
            "and JOINs on the email column dramatically. Indexes are especially "
            "valuable on columns used in WHERE, JOIN...ON, and ORDER BY.\n\n"
            "The tradeoff: indexes speed up reads but slow down writes (INSERT/UPDATE/"
            "DELETE) because the index must be maintained, and they consume additional "
            "storage. Index selectively - usually on foreign keys and frequently "
            "filtered columns - rather than on every column."
        ),
    },
    "normalization": {
        "title": "Database Normalization",
        "difficulty": "intermediate",
        "content": (
            "Normalization is the process of organizing tables to reduce data "
            "redundancy and prevent update anomalies.\n\n"
            "1NF (First Normal Form): each column holds atomic, indivisible values - "
            "no comma-separated lists in a single cell.\n"
            "2NF: every non-key column depends on the entire primary key, not part of "
            "a composite key.\n"
            "3NF: no non-key column depends on another non-key column (no transitive "
            "dependencies).\n\n"
            "In practice, 3NF is a common sweet spot: a `customers` table stores "
            "customer info once, and `orders` references it by `customer_id` rather "
            "than repeating the customer's address on every order row. Sometimes "
            "systems deliberately denormalize for read performance - a tradeoff, not "
            "a mistake, when done intentionally."
        ),
    },
    "transactions": {
        "title": "Transactions and ACID",
        "difficulty": "advanced",
        "content": (
            "A transaction groups multiple statements so they succeed or fail "
            "together: `BEGIN; UPDATE accounts SET balance = balance - 100 WHERE id = 1; "
            "UPDATE accounts SET balance = balance + 100 WHERE id = 2; COMMIT;`\n\n"
            "If anything fails mid-transaction, ROLLBACK undoes every change made so "
            "far, preventing a half-completed transfer.\n\n"
            "ACID describes the guarantees: Atomicity (all-or-nothing), Consistency "
            "(the database moves between valid states), Isolation (concurrent "
            "transactions don't interfere), and Durability (committed changes survive "
            "a crash). Isolation levels (READ COMMITTED, REPEATABLE READ, "
            "SERIALIZABLE) let you tune the tradeoff between consistency and "
            "concurrency."
        ),
    },
    "views": {
        "title": "Views",
        "difficulty": "intermediate",
        "content": (
            "A view is a saved, named query that behaves like a virtual table: "
            "`CREATE VIEW active_customers AS SELECT * FROM customers WHERE "
            "status = 'active';` - afterward, `SELECT * FROM active_customers;` runs "
            "the underlying query transparently.\n\n"
            "Views are useful for encapsulating complex JOINs, enforcing a "
            "simplified/secured interface over sensitive tables, and keeping "
            "reporting queries DRY. Standard views don't store data themselves (they "
            "recompute on each use); materialized views, supported by PostgreSQL and "
            "others, do cache results and must be manually or automatically refreshed."
        ),
    },
    "stored_procedures": {
        "title": "Stored Procedures",
        "difficulty": "advanced",
        "content": (
            "A stored procedure is a saved block of SQL (and often procedural logic: "
            "loops, conditionals, variables) that lives inside the database and can be "
            "invoked by name.\n\n"
            "In PostgreSQL: `CREATE PROCEDURE apply_discount(pct NUMERIC) LANGUAGE SQL "
            "AS $$ UPDATE products SET price = price * (1 - pct); $$;` then "
            "`CALL apply_discount(0.10);`\n\n"
            "Stored procedures reduce network round-trips (logic runs where the data "
            "lives), centralize business rules, and can improve security by limiting "
            "direct table access. The tradeoff is that business logic becomes split "
            "between the application and the database, which can complicate testing "
            "and version control if not managed carefully."
        ),
    },
    "window_functions": {
        "title": "Window Functions",
        "difficulty": "advanced",
        "content": (
            "Window functions perform calculations across a set of related rows "
            "without collapsing them the way GROUP BY does.\n\n"
            "`SELECT sale_date, amount, SUM(amount) OVER (ORDER BY sale_date) AS "
            "running_total FROM sales;` computes a running total while still "
            "returning every original row.\n\n"
            "PARTITION BY resets the window per group: "
            "`RANK() OVER (PARTITION BY department ORDER BY salary DESC)` ranks "
            "employees within each department independently. Common window functions "
            "include ROW_NUMBER, RANK, DENSE_RANK, LAG, LEAD, and aggregate functions "
            "used in windowed form (SUM, AVG, etc.)."
        ),
    },
    "database_design": {
        "title": "Database Design Fundamentals",
        "difficulty": "advanced",
        "content": (
            "Good database design starts with identifying entities (customers, "
            "orders, products) and the relationships between them: one-to-many "
            "(a customer has many orders), many-to-many (products belong to many "
            "categories, categories contain many products - usually resolved with a "
            "join table), and one-to-one.\n\n"
            "Choose primary keys that are stable and never reused (surrogate integer "
            "or UUID keys are common). Enforce relationships with FOREIGN KEY "
            "constraints so the database itself prevents orphaned rows. Add "
            "constraints (NOT NULL, UNIQUE, CHECK) to encode business rules directly "
            "in the schema rather than relying solely on application code. Finally, "
            "design for the queries you'll actually run - a technically 'pure' schema "
            "that's slow for your real workload isn't necessarily the right one."
        ),
    },
}

TOPIC_ALIASES = {
    "join": "joins", "group by": "group_by", "groupby": "group_by",
    "index": "indexes", "index es": "indexes", "transaction": "transactions",
    "view": "views", "stored procedure": "stored_procedures",
    "window function": "window_functions", "window": "window_functions",
    "db design": "database_design", "design": "database_design",
    "normalisation": "normalization",
}


def _resolve_topic(topic: str) -> str:
    key = topic.strip().lower().replace("-", "_").replace(" ", "_")
    if key in BUILTIN_LESSONS:
        return key
    alt = topic.strip().lower()
    if alt in TOPIC_ALIASES:
        return TOPIC_ALIASES[alt]
    for candidate in BUILTIN_LESSONS:
        if candidate in key or key in candidate:
            return candidate
    return key


_SYSTEM_PROMPT = (
    "You are an expert SQL instructor writing a concise lesson for a learner. "
    "Respond ONLY with strict JSON: {\"title\": \"<lesson title>\", "
    "\"content\": \"<300-500 word lesson with at least one SQL code example>\", "
    "\"difficulty\": \"beginner|intermediate|advanced\"}. No markdown fences, no extra text."
)


def get_lesson(topic: str) -> dict:
    resolved = _resolve_topic(topic)

    if is_ai_configured():
        result = ask_ai_json(_SYSTEM_PROMPT, f"Topic: {topic}")
        if isinstance(result, dict) and text_or(result.get("content"), ""):
            return {
                "topic": resolved,
                "title": text_or(result.get("title"), topic.title()),
                "content": text_or(result["content"], ""),
                "difficulty": text_or(result.get("difficulty"), "intermediate"),
                "engine_used": active_engine_name(),
            }

    lesson = BUILTIN_LESSONS.get(resolved)
    if lesson is None:
        return {
            "topic": resolved,
            "title": f"{topic.title()} (Coming Soon)",
            "content": (
                f"A dedicated lesson on '{topic}' isn't in the built-in curriculum yet. "
                f"Try one of: {', '.join(sorted(BUILTIN_LESSONS.keys()))}. Configure an "
                f"AI provider in Settings to generate custom lessons on any topic on demand."
            ),
            "difficulty": "beginner",
            "engine_used": "rule-based",
        }

    return {
        "topic": resolved,
        "title": lesson["title"],
        "content": lesson["content"],
        "difficulty": lesson["difficulty"],
        "engine_used": "rule-based",
    }


def list_topics() -> list:
    return [
        {"topic": key, "title": val["title"], "difficulty": val["difficulty"]}
        for key, val in BUILTIN_LESSONS.items()
    ]

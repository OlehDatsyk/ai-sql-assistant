"""
database.py
SQLAlchemy engine/session setup and helper functions for seeding default data.
"""

import os
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from models import Base, Template, Lesson, UserPreference

DATA_DIR = os.getenv("DATA_DIR", "data")
os.makedirs(DATA_DIR, exist_ok=True)

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{os.path.join(DATA_DIR, 'app.db')}")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db() -> None:
    """Create all tables and seed default templates / preferences if empty."""
    Base.metadata.create_all(bind=engine)
    _seed_defaults()


@contextmanager
def get_session():
    """Context-manager style session (for use outside FastAPI Depends)."""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_db():
    """FastAPI dependency-injectable session generator."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _seed_defaults() -> None:
    session = SessionLocal()
    try:
        if session.query(Template).count() == 0:
            session.bulk_save_objects(_default_templates())
        if session.query(UserPreference).count() == 0:
            session.add(UserPreference(key="theme", value="dark"))
            session.add(UserPreference(key="default_dialect", value="sqlite"))
        session.commit()
    finally:
        session.close()


def _default_templates():
    templates = [
        # E-commerce
        ("Top Selling Products", "E-commerce",
         "Ranks products by total quantity sold.",
         "SELECT p.product_name,\n       SUM(oi.quantity) AS total_sold\n"
         "FROM order_items oi\nJOIN products p ON p.product_id = oi.product_id\n"
         "GROUP BY p.product_name\nORDER BY total_sold DESC\nLIMIT 10;"),
        ("Customers Who Joined This Month", "E-commerce",
         "Finds customers whose signup date falls in the current calendar month.",
         "SELECT customer_id, first_name, last_name, signup_date\n"
         "FROM customers\n"
         "WHERE strftime('%Y-%m', signup_date) = strftime('%Y-%m', 'now');"),
        ("Abandoned Carts", "E-commerce",
         "Lists carts that were created but never checked out.",
         "SELECT c.cart_id, c.customer_id, c.created_at\n"
         "FROM carts c\nLEFT JOIN orders o ON o.cart_id = c.cart_id\n"
         "WHERE o.order_id IS NULL;"),
        # HR
        ("Employees Hired After 2024", "HR",
         "Filters employee records by hire date.",
         "SELECT employee_id, full_name, department, hire_date\n"
         "FROM employees\nWHERE hire_date > '2024-01-01'\nORDER BY hire_date;"),
        ("Average Salary by Department", "HR",
         "Aggregates salary information grouped by department.",
         "SELECT department, ROUND(AVG(salary), 2) AS avg_salary\n"
         "FROM employees\nGROUP BY department\nORDER BY avg_salary DESC;"),
        ("Employee Turnover Rate", "HR",
         "Calculates how many employees left compared to total headcount.",
         "SELECT department,\n       COUNT(CASE WHEN termination_date IS NOT NULL THEN 1 END) * 1.0 / COUNT(*) AS turnover_rate\n"
         "FROM employees\nGROUP BY department;"),
        # Finance
        ("Total Revenue Last Year", "Finance",
         "Sums revenue for the previous calendar year.",
         "SELECT SUM(amount) AS total_revenue\n"
         "FROM transactions\n"
         "WHERE strftime('%Y', transaction_date) = strftime('%Y', 'now', '-1 year');"),
        ("Monthly Revenue Trend", "Finance",
         "Shows revenue grouped by month for trend analysis.",
         "SELECT strftime('%Y-%m', transaction_date) AS month,\n       SUM(amount) AS revenue\n"
         "FROM transactions\nGROUP BY month\nORDER BY month;"),
        ("Outstanding Invoices", "Finance",
         "Lists invoices that have not yet been paid.",
         "SELECT invoice_id, client_name, amount_due, due_date\n"
         "FROM invoices\nWHERE status = 'unpaid'\nORDER BY due_date;"),
        # Education
        ("Top Performing Students", "Education",
         "Ranks students by average grade.",
         "SELECT s.student_name, ROUND(AVG(g.score), 2) AS avg_score\n"
         "FROM grades g\nJOIN students s ON s.student_id = g.student_id\n"
         "GROUP BY s.student_name\nORDER BY avg_score DESC\nLIMIT 10;"),
        ("Course Enrollment Counts", "Education",
         "Counts how many students are enrolled per course.",
         "SELECT c.course_name, COUNT(e.student_id) AS enrolled\n"
         "FROM enrollments e\nJOIN courses c ON c.course_id = e.course_id\n"
         "GROUP BY c.course_name\nORDER BY enrolled DESC;"),
        # Healthcare
        ("Patients With Upcoming Appointments", "Healthcare",
         "Lists appointments scheduled in the next 7 days.",
         "SELECT p.patient_name, a.appointment_date, a.doctor_name\n"
         "FROM appointments a\nJOIN patients p ON p.patient_id = a.patient_id\n"
         "WHERE a.appointment_date BETWEEN date('now') AND date('now', '+7 days')\n"
         "ORDER BY a.appointment_date;"),
        ("Most Common Diagnoses", "Healthcare",
         "Counts frequency of each diagnosis code.",
         "SELECT diagnosis_code, COUNT(*) AS occurrences\n"
         "FROM visits\nGROUP BY diagnosis_code\nORDER BY occurrences DESC\nLIMIT 15;"),
        # Inventory
        ("Low Stock Items", "Inventory",
         "Finds inventory items below their reorder threshold.",
         "SELECT item_name, quantity_on_hand, reorder_level\n"
         "FROM inventory\nWHERE quantity_on_hand <= reorder_level;"),
        ("Inventory Valuation", "Inventory",
         "Calculates total value of current inventory.",
         "SELECT SUM(quantity_on_hand * unit_cost) AS total_value\nFROM inventory;"),
        # Sales
        ("Sales Rep Leaderboard", "Sales",
         "Ranks sales reps by total closed deal value.",
         "SELECT rep_name, SUM(deal_value) AS total_sales\n"
         "FROM deals\nWHERE status = 'closed_won'\n"
         "GROUP BY rep_name\nORDER BY total_sales DESC;"),
        ("Quarterly Sales Growth", "Sales",
         "Compares sales totals across quarters.",
         "SELECT strftime('%Y', sale_date) AS year,\n"
         "       ((strftime('%m', sale_date) - 1) / 3) + 1 AS quarter,\n"
         "       SUM(amount) AS total_sales\n"
         "FROM sales\nGROUP BY year, quarter\nORDER BY year, quarter;"),
        # Analytics
        ("Daily Active Users", "Analytics",
         "Counts unique users active per day using a window function context.",
         "SELECT event_date, COUNT(DISTINCT user_id) AS dau\n"
         "FROM events\nGROUP BY event_date\nORDER BY event_date;"),
        ("Running Total With Window Function", "Analytics",
         "Demonstrates a window function computing a running total.",
         "SELECT sale_date, amount,\n       SUM(amount) OVER (ORDER BY sale_date) AS running_total\n"
         "FROM sales\nORDER BY sale_date;"),
    ]
    return [
        Template(title=t, category=c, description=d, sql_query=q, dialect="sqlite", is_builtin=True)
        for (t, c, d, q) in templates
    ]

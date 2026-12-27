# AI SQL Assistant

> **Live demo:** [ai-sql-assistant-wlng.onrender.com](https://ai-sql-assistant-wlng.onrender.com) · **Repository:** [OlehDatsyk/ai-sql-assistant](https://github.com/OlehDatsyk/ai-sql-assistant)
>
> Hosted on Render's free plan, so the first visit after a quiet spell can take up to a minute while the service wakes up.

A professional, production-ready AI-powered SQL assistant. Generate, explain, optimize, validate, format, and convert SQL queries through a modern web dashboard, with a built-in database playground and learning center - all deployable in minutes to Render or Railway.

![Python](https://img.shields.io/badge/Python-3.13-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688)
![License](https://img.shields.io/badge/License-MIT-green)

---

## Overview

AI SQL Assistant is a full-stack SaaS-style application built for developers, students, database administrators, and data analysts who work with SQL every day. It combines a fast Python/FastAPI backend with a clean, responsive vanilla-JS dashboard.

Every core feature works out of the box using **built-in rule-based engines** - no API key required. When an `OPENAI_API_KEY` (or `ANTHROPIC_API_KEY` / `GEMINI_API_KEY`) is supplied, the same features are transparently upgraded to use a large language model for higher-quality natural-language understanding, explanations, and suggestions. The response always tells you which engine (`ai` or `rule-based`) produced the result.

## Features

- **SQL Generator** - turn natural language ("show top 10 selling products") into SQL.
- **SQL Explainer** - plain-English, clause-by-clause breakdown of any query (SELECT, FROM, JOIN, WHERE, GROUP BY, HAVING, ORDER BY, LIMIT, CTEs, window functions, subqueries).
- **SQL Optimizer** - flags `SELECT *`, missing indexes, implicit joins, missing `LIMIT`, N+1 patterns, and suggests concrete fixes with a complexity score.
- **SQL Validator** - catches syntax errors, unbalanced parentheses/quotes, missing `WHERE` on `DELETE`/`UPDATE`, and other unsafe patterns before you run anything.
- **SQL Formatter** - beautifies SQL with consistent indentation and keyword casing.
- **SQL Converter** - translates common dialect differences between SQLite, PostgreSQL, MySQL, and Microsoft SQL Server (`LIMIT`/`TOP`, quoting, `AUTOINCREMENT`, string concatenation, etc.).
- **Database Playground** - a sandboxed, isolated SQLite database preloaded with sample e-commerce/HR data. Create tables, insert data, run `SELECT` queries, and reset - destructive statements without a `WHERE` clause are blocked automatically.
- **AI Tutor / Learning Center** - ready-made lessons on SELECT, JOINs, GROUP BY, indexes, normalization, transactions, views, stored procedures, window functions, and database design.
- **Query Library** - categorized example queries across e-commerce, HR, finance, education, healthcare, inventory, sales, and analytics.
- **Query History** - every generate/explain/optimize/validate/format/convert call is logged and browsable.
- **Export** - download results as `.sql`, `.md`, `.pdf`, `.txt`, or `.csv`.
- **Dark / Light mode**, responsive layout, syntax-highlighted code panes, loading states, and toast notifications.

## Technology Stack

**Backend:** Python 3.13, FastAPI, Uvicorn, SQLAlchemy, Pydantic, python-dotenv, Jinja2, SQLite. Optional: OpenAI Responses API, Anthropic API, Google Gemini API.

**Frontend:** HTML5, CSS3, vanilla JavaScript (no build step, no framework) - a single-page dashboard with client-side view routing.

## Architecture

```
Browser (dashboard.html + app.js)
        │  fetch() -> JSON
        ▼
FastAPI app (app.py)
   ├─ Jinja2 page routes (/, /dashboard)
   ├─ REST API routes (/api/*)
   ├─ sql_generator.py (NL -> SQL, rule-based + optional AI)
   ├─ sql_explainer.py (clause-by-clause breakdown)
   ├─ sql_optimizer.py (heuristic performance analysis)
   ├─ sql_validator.py (syntax + safety checks)
   ├─ sql_formatter.py (beautifier)
   ├─ sql_converter.py (dialect translation)
   ├─ sql_tutor.py (lessons)
   ├─ playground.py (sandboxed SQLite executor)
   ├─ ai_service.py (unified OpenAI/Anthropic/Gemini client)
   └─ database.py / models.py (SQLAlchemy: history, templates, lessons, settings)
        │
        ▼
   SQLite: data/app.db (app data)  +  data/playground.db (sandbox, isolated)
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full design write-up.

## Installation

```bash
git clone https://github.com/<your-username>/ai-sql-assistant.git
cd ai-sql-assistant
python3 -m venv venv
source venv/bin/activate # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env # optional: add an API key to enable AI mode
uvicorn app:app --reload
```

Then open **http://127.0.0.1:3004**.

Or just double-click **`Start App.bat`** (Windows) or **`Start App (Mac).command`** (macOS) - both scripts create the virtual environment, install dependencies, and launch the app automatically. See [INSTRUCTION.md](INSTRUCTION.md) for a complete beginner-friendly walkthrough.

> **Dependency conflicts / installed globally by mistake?** If you ran `pip install -r requirements.txt` without activating a virtual environment first and now see pip warnings about downgraded packages, run **`fix_env.bat`** (Windows) or **`fix_env.sh`** (macOS/Linux) - it restores the affected global packages and rebuilds a clean, isolated `venv` for this project.

## Configuration / Environment Variables

All variables are optional - the app runs fully functional with none of them set. Copy `.env.example` to `.env` and fill in as needed:

| Variable | Description | Default |
|---|---|---|
| `OPENAI_API_KEY` | Enables OpenAI-powered generation/explanation/optimization/lessons | unset (rule-based mode) |
| `OPENAI_MODEL` | OpenAI model name | `gpt-4o-mini` |
| `ANTHROPIC_API_KEY` | Used if `OPENAI_API_KEY` is not set | unset |
| `GEMINI_API_KEY` | Used if neither of the above is set | unset |
| `GEMINI_MODEL` | Gemini model name | `gemini-3.8-flash` |
| `DATABASE_URL` | SQLAlchemy connection string for app data | local SQLite file |
| `DATA_DIR` | Directory for SQLite files | `data` |
| `PORT` | Server port | `3004` |
| `LOG_LEVEL` | Logging verbosity | `INFO` |
| `ALLOWED_ORIGINS` | CORS allow-list, comma-separated, or `*` | `*` |

See [API_DOCUMENTATION.md](API_DOCUMENTATION.md) for the full REST API reference.

## Deployment

### Render

1. Push this repository to GitHub.
2. In Render, choose **New -> Blueprint** and point it at the repo (it will detect `render.yaml` automatically), or create a **New -> Web Service** manually with:
   - Build command: `pip install -r requirements.txt`
   - Start command: `uvicorn app:app --host 0.0.0.0 --port $PORT`
3. Add any AI provider key(s) as environment variables (optional).
4. Deploy. Health check is available at `/api/health`.

### Railway

1. Push this repository to GitHub.
2. In Railway, choose **New Project -> Deploy from GitHub repo**. `railway.json` is detected automatically (Nixpacks builder).
3. Add environment variables under the **Variables** tab (optional AI keys).
4. Railway assigns `$PORT` automatically; the start command already uses it.

Both platforms persist the SQLite file within the container's ephemeral filesystem by default. For production durability across restarts, point `DATABASE_URL` at a managed Postgres instance instead (SQLAlchemy handles the connection transparently - no code changes required beyond the URL).

## Project Structure

```
ai-sql-assistant/
├── app.py # FastAPI application & all REST/page routes
├── database.py # SQLAlchemy engine/session setup
├── models.py # ORM models: history, templates, lessons, settings
├── ai_service.py # Unified OpenAI / Anthropic / Gemini client
├── sql_generator.py # Natural language -> SQL
├── sql_explainer.py # Plain-English query breakdown
├── sql_optimizer.py # Performance suggestions
├── sql_validator.py # Syntax & safety validation
├── sql_formatter.py # SQL beautifier
├── sql_converter.py # Dialect conversion
├── sql_tutor.py # AI Tutor lessons
├── playground.py # Sandboxed query execution
├── templates/ # Jinja2 HTML (landing + dashboard)
├── static/{css,js}/ # Styles & client-side app
├── requirements.txt
├── Dockerfile
├── render.yaml
├── railway.json
├── .env.example
├── .gitignore
├── LICENSE
├── Start App.bat / Start App (Mac).command
├── fix_env.bat / fix_env.sh # Rebuilds a clean, isolated venv if pip installed globally
├── INSTRUCTION.md # Beginner install & deploy guide
├── PROJECT_REVIEW.md # Architecture/code/security review
├── API_DOCUMENTATION.md # Full REST API reference
└── ARCHITECTURE.md # System design deep-dive
```

## License

Released under the [MIT License](LICENSE).

## Future Improvements

- Real EXPLAIN-plan integration for live query cost estimates against a user-provided connection.
- User accounts and per-user saved query collections (currently single-tenant/local).
- A proper SQL parser (e.g. `sqlglot`) to replace regex-based clause splitting for full dialect-accurate explain/format/convert.
- WebSocket-based streaming for AI-generated responses.
- Query diffing and version history for iterative query refinement.

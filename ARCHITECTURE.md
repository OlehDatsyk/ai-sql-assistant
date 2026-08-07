# Architecture

## 1. Design goals

- **Work with zero configuration.** Every feature must be usable with no API key, using deterministic rule-based engines, so the project is immediately demoable and testable.
- **Upgrade gracefully.** When an AI provider key is present, the same endpoints produce richer output without any change to the request/response contract. Every AI-capable response includes an `engine_used` field (`ai` or `rule-based`) for transparency.
- **Isolate the sandbox.** The Database Playground must never be able to touch application data (history, templates, lessons, settings), so it lives in a completely separate SQLite file and connection.
- **Small, single-purpose modules.** Each SQL capability (generate/explain/optimize/validate/format/convert/tutor) is its own module with a narrow public function, so each is independently testable and swappable.

## 2. Request lifecycle

```
Browser (app.js)
  │  fetch('/api/generate', {method:'POST', body: JSON})
  ▼
FastAPI route (app.py)
  │  Pydantic request validation
  ▼
Domain module (sql_generator.py)
  │  1. Try ai_service.ask_ai_json() if a provider key is configured
  │  2. Fall back to deterministic pattern matching / regex heuristics
  ▼
Result persisted to QueryHistory (SQLAlchemy) for the History tab
  ▼
Pydantic response model -> JSON -> browser renders result pane
```

## 3. Backend layers

| Layer | Responsibility | Files |
|---|---|---|
| **Presentation** | Serves the landing page and the single-page dashboard shell via Jinja2 | `app.py`, `templates/*.html` |
| **API** | Validates requests (Pydantic), dispatches to domain modules, persists history | `app.py` |
| **Domain logic** | The actual SQL intelligence - generation, explanation, optimization, validation, formatting, conversion, tutoring | `sql_generator.py`, `sql_explainer.py`, `sql_optimizer.py`, `sql_validator.py`, `sql_formatter.py`, `sql_converter.py`, `sql_tutor.py` |
| **AI integration** | A single abstraction over OpenAI / Anthropic / Gemini so domain modules never call a provider SDK directly | `ai_service.py` |
| **Sandbox execution** | Isolated SQLite connection with a statement allow/deny filter | `playground.py` |
| **Persistence** | SQLAlchemy engine, session factory, ORM models for app data | `database.py`, `models.py` |

## 4. Why rule-based-first, not AI-first

Natural-language-to-SQL, explanation, optimization, and validation all have a **large deterministic core**: SQL keywords are finite, common query shapes (top-N, date-range filters, joins, aggregations) are enumerable, and safety checks (missing `WHERE`, `SELECT *`, unindexed joins) are pattern-matchable with regex. Building that deterministic core first means:

1. The project has **no hard external dependency** - it runs offline, in CI, in a portfolio demo, or in a Docker container with no secrets configured.
2. AI calls become a **quality enhancement**, not a requirement - when a key is present, `ai_service.py` is tried first and its output is used if it returns a well-formed result; otherwise the deterministic path answers instead. This is a resilience pattern, not a shortcut: it also protects the app if the AI provider is down or rate-limited.
3. It keeps **cost near zero** for anyone forking the repo to learn from it.

## 5. Data model

`models.py` defines four tables in the application database (`data/app.db`):

- **`QueryHistory`** - one row per generate/explain/optimize/validate/format/convert/lesson call: operation type, input, output, dialect, which engine produced it, timestamp.
- **`Template`** - the seeded Query Library (e-commerce, HR, finance, education, healthcare, inventory, sales, analytics categories).
- **`Lesson`** - metadata backing the Learning Center topic list (the lesson bodies themselves live in `sql_tutor.py` as the built-in curriculum; AI-generated lessons for unlisted topics are not persisted here by default).
- **`UserPreference`** - simple key/value store for Settings (theme, default dialect, etc.).

The **Database Playground** intentionally does *not* use these models - it opens a raw `sqlite3` connection against `data/playground.db`, pre-seeded with sample `customers`, `products`, `orders`, `order_items`, and `employees` tables, so playground activity never pollutes or is constrained by the ORM layer.

## 6. Safety model

Two independent layers guard against destructive SQL:

1. **`sql_validator.py`** - advisory. Flags risky patterns (`DELETE`/`UPDATE` without `WHERE`, `DROP`, dangerous casts, obviously unbalanced syntax) and returns a `risk_level`, but does not block anything - it's meant to be run on any query, including ones the user only intends to read about.
2. **`playground.py`** - enforcing. Before executing anything against the live sandbox connection, it regex-matches the statement against `BLOCKED_UNCONFIRMED` (destructive without a `WHERE`, `DROP TABLE/DATABASE`, `TRUNCATE`, `ATTACH DATABASE`) and `ALWAYS_BLOCKED` (schema-tampering `PRAGMA`s, `ATTACH`/`DETACH`) and raises an HTTP error instead of executing.

## 7. AI provider abstraction

`ai_service.py` exposes three functions used by every domain module that wants AI enhancement:

- `is_ai_configured()` - true if any of `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GEMINI_API_KEY` is set.
- `active_engine_name()` - which provider is actually active (first configured wins, in that priority order), for the `engine_used` field.
- `ask_ai_json(system_prompt, user_prompt)` - sends a prompt, asks for strict JSON back, parses and returns it (or `None` on any failure), so callers never need provider-specific error handling.

This means adding a fourth provider later is a change to one file only.

## 8. Frontend

The dashboard is a single Jinja2-rendered shell (`templates/dashboard.html`) with a sidebar and a set of `<section>` panels, one per feature. `static/js/app.js` handles view switching, form submission via `fetch`, rendering results (with basic syntax highlighting), toast notifications, dark/light theme persistence, and history/template/lesson loading. No build step or framework is required, keeping the repository small and dependency-light per the portfolio size constraints.

## 9. Deployment model

The app is a single stateless-except-for-SQLite process, so it maps directly onto Render's and Railway's "web service from a Dockerfile or buildpack" model. `render.yaml` and `railway.json` both point at `uvicorn app:app --host 0.0.0.0 --port $PORT` with `/api/health` as the health check. For multi-instance or durable deployments, swap `DATABASE_URL` for a managed Postgres connection string - no application code changes are required since SQLAlchemy abstracts the dialect.

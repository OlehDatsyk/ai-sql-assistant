"""
app.py
AI SQL Assistant - FastAPI application entry point.

Run locally:
    uvicorn app:app --reload

Production:
    uvicorn app:app --host 0.0.0.0 --port $PORT
"""

import io
import csv
import logging
import os
from datetime import datetime
from urllib.parse import quote

from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from database import init_db, get_db
from models import (
    GenerateRequest, GenerateResponse,
    ExplainRequest, ExplainResponse,
    OptimizeRequest, OptimizeResponse,
    ValidateRequest, ValidateResponse,
    FormatRequest, FormatResponse,
    ConvertRequest, ConvertResponse,
    PlaygroundRunRequest, PlaygroundRunResponse, PlaygroundResetResponse,
    HistoryItem, TemplateItem,
    LessonRequest, LessonResponse,
    SettingsUpdateRequest, HealthResponse,
    QueryHistory, Template, UserPreference,
)
from sql_generator import generate_sql
from sql_explainer import explain_sql
from sql_optimizer import optimize_sql
from sql_validator import validate_sql
from sql_formatter import format_sql
from sql_converter import convert_sql
from sql_tutor import get_lesson, list_topics
import playground
from ai_service import is_ai_configured

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("ai_sql_assistant")

APP_VERSION = "1.0.0"

app = FastAPI(
    title="AI SQL Assistant",
    description="Generate, explain, optimize, validate, format, and convert SQL with AI assistance.",
    version=APP_VERSION,
)

allowed_origins = os.getenv("ALLOWED_ORIGINS", "*")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in allowed_origins.split(",")] if allowed_origins != "*" else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


@app.on_event("startup")
def on_startup():
    init_db()
    logger.info("Database initialized. AI provider configured: %s", is_ai_configured())


# ---------------------------------------------------------------------------
# Page routes
# ---------------------------------------------------------------------------

@app.get("/")
def landing_page(request: Request):
    return templates.TemplateResponse("index.html", {"request": request, "ai_configured": is_ai_configured()})


@app.get("/dashboard")
def dashboard_page(request: Request):
    return templates.TemplateResponse("dashboard.html", {"request": request, "ai_configured": is_ai_configured()})


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------

@app.get("/api/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)):
    try:
        db.query(Template).first()
        db_status = "connected"
    except Exception as exc:
        db_status = f"error: {exc}"
    return HealthResponse(
        status="ok",
        version=APP_VERSION,
        database=db_status,
        ai_configured=is_ai_configured(),
        timestamp=datetime.utcnow(),
    )


# ---------------------------------------------------------------------------
# SQL Generator
# ---------------------------------------------------------------------------

@app.post("/api/generate", response_model=GenerateResponse)
def api_generate(payload: GenerateRequest, db: Session = Depends(get_db)):
    result = generate_sql(payload.prompt, payload.dialect, payload.schema_context)
    db.add(QueryHistory(
        operation="generate",
        natural_language=payload.prompt,
        output_sql=result["sql"],
        dialect=payload.dialect,
        explanation=result["explanation"],
        engine_used=result["engine_used"],
    ))
    db.commit()
    return GenerateResponse(**result)


# ---------------------------------------------------------------------------
# SQL Explainer
# ---------------------------------------------------------------------------

@app.post("/api/explain", response_model=ExplainResponse)
def api_explain(payload: ExplainRequest, db: Session = Depends(get_db)):
    result = explain_sql(payload.sql, payload.dialect)
    db.add(QueryHistory(
        operation="explain",
        input_sql=payload.sql,
        dialect=payload.dialect,
        explanation=result["summary"],
        engine_used=result["engine_used"],
    ))
    db.commit()
    return ExplainResponse(**result)


# ---------------------------------------------------------------------------
# SQL Optimizer
# ---------------------------------------------------------------------------

@app.post("/api/optimize", response_model=OptimizeResponse)
def api_optimize(payload: OptimizeRequest, db: Session = Depends(get_db)):
    result = optimize_sql(payload.sql, payload.dialect)
    db.add(QueryHistory(
        operation="optimize",
        input_sql=payload.sql,
        output_sql=result["optimized_sql"],
        dialect=payload.dialect,
        engine_used="openai" if is_ai_configured() else "rule-based",
    ))
    db.commit()
    return OptimizeResponse(**result)


# ---------------------------------------------------------------------------
# SQL Validator
# ---------------------------------------------------------------------------

@app.post("/api/validate", response_model=ValidateResponse)
def api_validate(payload: ValidateRequest, db: Session = Depends(get_db)):
    result = validate_sql(payload.sql, payload.dialect)
    db.add(QueryHistory(
        operation="validate",
        input_sql=payload.sql,
        dialect=payload.dialect,
        engine_used="rule-based",
    ))
    db.commit()
    return ValidateResponse(**result)


# ---------------------------------------------------------------------------
# SQL Formatter
# ---------------------------------------------------------------------------

@app.post("/api/format", response_model=FormatResponse)
def api_format(payload: FormatRequest, db: Session = Depends(get_db)):
    formatted = format_sql(payload.sql, payload.dialect)
    db.add(QueryHistory(
        operation="format",
        input_sql=payload.sql,
        output_sql=formatted,
        dialect=payload.dialect,
        engine_used="rule-based",
    ))
    db.commit()
    return FormatResponse(formatted_sql=formatted)


# ---------------------------------------------------------------------------
# SQL Converter
# ---------------------------------------------------------------------------

@app.post("/api/convert", response_model=ConvertResponse)
def api_convert(payload: ConvertRequest, db: Session = Depends(get_db)):
    converted, notes = convert_sql(payload.sql, payload.source_dialect, payload.target_dialect)
    db.add(QueryHistory(
        operation="convert",
        input_sql=payload.sql,
        output_sql=converted,
        dialect=f"{payload.source_dialect}->{payload.target_dialect}",
        engine_used="rule-based",
    ))
    db.commit()
    return ConvertResponse(converted_sql=converted, notes=notes)


# ---------------------------------------------------------------------------
# Database Playground
# ---------------------------------------------------------------------------

@app.post("/api/playground/run", response_model=PlaygroundRunResponse)
def api_playground_run(payload: PlaygroundRunRequest):
    try:
        result = playground.run_query(payload.sql, confirmed=False)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return PlaygroundRunResponse(**result)


@app.post("/api/playground/run/confirmed", response_model=PlaygroundRunResponse)
def api_playground_run_confirmed(payload: PlaygroundRunRequest):
    """Same as /run but bypasses the destructive-statement guard (explicit user confirmation)."""
    try:
        result = playground.run_query(payload.sql, confirmed=True)
    except PermissionError as exc:  # sandbox limits apply even after confirmation
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return PlaygroundRunResponse(**result)


@app.post("/api/playground/reset", response_model=PlaygroundResetResponse)
def api_playground_reset():
    message = playground.reset_playground()
    return PlaygroundResetResponse(message=message)


# ---------------------------------------------------------------------------
# Query History
# ---------------------------------------------------------------------------

@app.get("/api/history", response_model=list[HistoryItem])
def api_history(limit: int = 50, operation: str | None = None, db: Session = Depends(get_db)):
    query = db.query(QueryHistory).order_by(QueryHistory.id.desc())
    if operation:
        query = query.filter(QueryHistory.operation == operation)
    return query.limit(min(limit, 200)).all()


@app.delete("/api/history/{item_id}")
def api_history_delete(item_id: int, db: Session = Depends(get_db)):
    item = db.query(QueryHistory).filter(QueryHistory.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="History item not found.")
    db.delete(item)
    db.commit()
    return {"message": "Deleted."}


@app.delete("/api/history")
def api_history_clear(db: Session = Depends(get_db)):
    db.query(QueryHistory).delete()
    db.commit()
    return {"message": "History cleared."}


# ---------------------------------------------------------------------------
# Templates / Query Library
# ---------------------------------------------------------------------------

@app.get("/api/templates", response_model=list[TemplateItem])
def api_templates(category: str | None = None, db: Session = Depends(get_db)):
    query = db.query(Template)
    if category:
        query = query.filter(Template.category.ilike(category))
    return query.order_by(Template.category, Template.title).all()


@app.get("/api/templates/categories")
def api_template_categories(db: Session = Depends(get_db)):
    rows = db.query(Template.category).distinct().all()
    return {"categories": sorted(r[0] for r in rows)}


# ---------------------------------------------------------------------------
# AI Tutor / Learning Center
# ---------------------------------------------------------------------------

@app.get("/api/lessons/topics")
def api_lesson_topics():
    return {"topics": list_topics()}


@app.post("/api/lessons", response_model=LessonResponse)
def api_lesson(payload: LessonRequest, db: Session = Depends(get_db)):
    result = get_lesson(payload.topic)
    db.add(QueryHistory(
        operation="lesson",
        natural_language=payload.topic,
        explanation=result["title"],
        engine_used=result["engine_used"],
    ))
    db.commit()
    return LessonResponse(**result)


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

@app.get("/api/settings")
def api_settings_get(db: Session = Depends(get_db)):
    prefs = db.query(UserPreference).all()
    return {p.key: p.value for p in prefs}


@app.post("/api/settings")
def api_settings_update(payload: SettingsUpdateRequest, db: Session = Depends(get_db)):
    pref = db.query(UserPreference).filter(UserPreference.key == payload.key).first()
    if pref:
        pref.value = payload.value
    else:
        pref = UserPreference(key=payload.key, value=payload.value)
        db.add(pref)
    db.commit()
    return {"message": "Setting saved.", "key": payload.key, "value": payload.value}


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------

@app.get("/api/export/{fmt}")
def api_export(fmt: str, content: str, filename: str = "query"):
    fmt = fmt.lower()
    safe_filename = "".join(c for c in filename if c.isalnum() or c in ("-", "_")) or "query"

    def disposition(extension: str) -> str:
        # Header values are Latin-1, so a name like "звіт" used to raise and
        # return 500. Send an ASCII fallback plus the UTF-8 name (RFC 6266).
        fallback = "".join(c if c.isascii() else "_" for c in safe_filename)
        if not any(c.isalnum() for c in fallback):
            fallback = "query"
        name = quote(f"{safe_filename}.{extension}", safe="")
        return f"attachment; filename=\"{fallback}.{extension}\"; filename*=UTF-8''{name}"

    if fmt == "sql":
        return StreamingResponse(
            io.BytesIO(content.encode("utf-8")),
            media_type="application/sql",
            headers={"Content-Disposition": disposition("sql")},
        )
    if fmt == "txt":
        return StreamingResponse(
            io.BytesIO(content.encode("utf-8")),
            media_type="text/plain",
            headers={"Content-Disposition": disposition("txt")},
        )
    if fmt == "md":
        md_content = f"```sql\n{content}\n```\n"
        return StreamingResponse(
            io.BytesIO(md_content.encode("utf-8")),
            media_type="text/markdown",
            headers={"Content-Disposition": disposition("md")},
        )
    if fmt == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        for line in content.splitlines():
            writer.writerow([line])
        return StreamingResponse(
            io.BytesIO(output.getvalue().encode("utf-8")),
            media_type="text/csv",
            headers={"Content-Disposition": disposition("csv")},
        )
    if fmt == "pdf":
        pdf_bytes = _render_pdf(content, safe_filename)
        return StreamingResponse(
            io.BytesIO(pdf_bytes),
            media_type="application/pdf",
            headers={"Content-Disposition": disposition("pdf")},
        )

    raise HTTPException(status_code=400, detail=f"Unsupported export format: {fmt}. Use sql, md, pdf, txt, or csv.")


# fpdf2's built-in fonts only cover Latin-1. Typographic punctuation, which AI
# explanations use a lot, has plain equivalents; anything else becomes "?".
_PDF_PUNCTUATION = str.maketrans({
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-",
    "\u2026": "...", "\u2022": "*", "\u2192": "->", "\u2264": "<=", "\u2265": ">=", "\u2260": "!=",
})


def _latin1_for_pdf(text: str) -> tuple[str, bool]:
    """Return text the built-in PDF font can draw, and whether anything was lost."""
    text = text.translate(_PDF_PUNCTUATION)
    safe = text.encode("latin-1", errors="replace").decode("latin-1")
    return safe, safe != text


def _render_pdf(content: str, title: str) -> bytes:
    from fpdf import FPDF

    text, lossy = _latin1_for_pdf(content)
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Courier", size=11)
    pdf.set_title(title)
    pdf.multi_cell(0, 6, text)
    if lossy:
        pdf.ln(4)
        pdf.set_font("Courier", style="I", size=9)
        pdf.multi_cell(0, 5, "Note: characters the PDF font cannot display are shown as '?'. "
                             "The .sql, .txt and .md exports keep them.")
    return bytes(pdf.output(dest="S"))


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------

@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error. Please try again."})

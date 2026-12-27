import json

import pytest

import playground
from tests.conftest import claude_reply, gemini_reply, openai_reply


def run(client, sql, confirmed=False):
    path = "/api/playground/run/confirmed" if confirmed else "/api/playground/run"
    return client.post(path, json={"sql": sql})


# -- pages and health ------------------------------------------------------------

@pytest.mark.parametrize("path", ["/", "/dashboard", "/static/js/app.js"])
def test_pages_render(client, path):
    assert client.get(path).status_code == 200


def test_health(client):
    body = client.get("/api/health").json()
    assert (body["status"], body["database"], body["ai_configured"]) == ("ok", "connected", False)


# -- rule-based tools -----------------------------------------------------------

def test_generate_rule_based_and_recorded(client):
    result = client.post("/api/generate", json={"prompt": "show all customers"}).json()
    assert result["engine_used"] == "rule-based"
    assert result["sql"].startswith("SELECT") and "FROM customers" in result["sql"]
    history = client.get("/api/history").json()
    assert (history[0]["operation"], history[0]["natural_language"]) == ("generate", "show all customers")


def test_generate_rejects_short_prompts(client):
    assert client.post("/api/generate", json={"prompt": "x"}).status_code == 422


def test_explain(client):
    result = client.post("/api/explain", json={"sql": "SELECT name FROM users WHERE id = 1"}).json()
    assert [part["clause"] for part in result["breakdown"]][:2] == ["SELECT", "FROM"]


def test_optimize_flags_select_star(client):
    result = client.post("/api/optimize", json={"sql": "SELECT * FROM orders"}).json()
    assert any("SELECT *" in s["message"] for s in result["suggestions"])


def test_validate(client):
    bad = client.post("/api/validate", json={"sql": "SELEC * FORM users"}).json()
    assert bad["is_valid"] is False and bad["errors"]
    risky = client.post("/api/validate", json={"sql": "DELETE FROM users"}).json()
    assert (risky["is_valid"], risky["risk_level"]) == (True, "high")


def test_format(client):
    result = client.post("/api/format", json={"sql": "select a, b from t where c = 1 order by a"}).json()
    assert result["formatted_sql"] == "SELECT\n    a,\n    b\nFROM t\nWHERE c = 1\nORDER BY a;"


def test_convert_limit_to_top(client):
    result = client.post("/api/convert", json={"sql": "SELECT * FROM t LIMIT 5", "source_dialect": "sqlite",
                                               "target_dialect": "sqlserver"}).json()
    assert result["converted_sql"] == "SELECT TOP 5 * FROM t;"


def test_lessons(client):
    topics = [t["topic"] for t in client.get("/api/lessons/topics").json()["topics"]]
    assert "joins" in topics
    lesson = client.post("/api/lessons", json={"topic": "joins"}).json()
    assert (lesson["title"], lesson["engine_used"]) == ("JOINs - Combining Tables", "rule-based")
    assert "Coming Soon" in client.post("/api/lessons", json={"topic": "quantum"}).json()["title"]


def test_templates(client):
    templates = client.get("/api/templates").json()
    categories = client.get("/api/templates/categories").json()["categories"]
    assert templates and {t["category"] for t in templates} == set(categories)


def test_settings_round_trip(client):
    assert client.get("/api/settings").json()["default_dialect"] == "sqlite"
    client.post("/api/settings", json={"key": "default_dialect", "value": "postgresql"})
    assert client.get("/api/settings").json()["default_dialect"] == "postgresql"


def test_history_delete_and_clear(client):
    client.post("/api/generate", json={"prompt": "show all customers"})
    client.post("/api/format", json={"sql": "select 1"})
    entries = client.get("/api/history").json()
    assert client.delete(f"/api/history/{entries[0]['id']}").status_code == 200
    assert client.delete("/api/history/999999").status_code == 404
    client.delete("/api/history")
    assert client.get("/api/history").json() == []


# -- export ---------------------------------------------------------------------

@pytest.mark.parametrize("fmt", ["sql", "txt", "md", "csv", "pdf"])
@pytest.mark.parametrize("filename", ["report", "звіт", "查询", ""])
def test_export_any_file_name(client, fmt, filename):
    response = client.get(f"/api/export/{fmt}", params={"content": "SELECT 1", "filename": filename})
    assert response.status_code == 200
    assert "filename*=UTF-8''" in response.headers["content-disposition"]


@pytest.mark.parametrize("content", ["SELECT 'Café'", "-- Пошук клієнтів\nSELECT 1", "This query’s join — on “id” … ✓"])
def test_pdf_export_of_non_latin_text(client, content):
    response = client.get("/api/export/pdf", params={"content": content, "filename": "q"})
    assert response.status_code == 200 and response.content.startswith(b"%PDF-")


def test_export_rejects_unknown_format(client):
    assert client.get("/api/export/exe", params={"content": "x"}).status_code == 400


# -- playground -----------------------------------------------------------------

def test_playground_select_on_seed_data(client):
    result = run(client, "SELECT first_name FROM customers ORDER BY customer_id LIMIT 2").json()
    assert (result["columns"], result["rows"]) == (["first_name"], [["Ava"], ["Liam"]])


def test_destructive_statements_need_confirmation(client):
    assert run(client, "DELETE FROM orders").status_code == 403
    assert run(client, "DELETE FROM orders", confirmed=True).status_code == 200
    assert run(client, "SELECT count(*) FROM orders").json()["rows"] == [["0"]]


@pytest.mark.parametrize("sql", [
    "ATTACH DATABASE 'a.db' AS a",
    "ATTACH'b.db'AS b",
    "ATTACH/**/'c.db'/**/AS c",
    "VACUUM INTO 'd.db'",
    "PRAGMA/**/writable_schema=1",
    "PRAGMA max_page_count = 1",
])
@pytest.mark.parametrize("confirmed", [False, True])
def test_sandbox_never_touches_the_file_system(client, tmp_path, monkeypatch, sql, confirmed):
    monkeypatch.chdir(tmp_path)
    response = run(client, sql, confirmed)
    assert response.status_code == 403
    assert list(tmp_path.iterdir()) == []


def test_sandbox_allows_schema_introspection(client):
    result = run(client, "PRAGMA table_info(customers)").json()
    assert "first_name" in [row[1] for row in result["rows"]]


def test_runaway_query_is_stopped(client, monkeypatch):
    monkeypatch.setattr(playground, "QUERY_TIME_LIMIT_SECONDS", 0.3)
    response = run(client, "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM c) SELECT count(*) FROM c")
    assert response.status_code == 400 and "stopped after" in response.json()["detail"]
    assert run(client, "SELECT 1 AS ok").json()["rows"] == [["1"]]


def test_large_results_are_capped(client):
    result = run(client, "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM c WHERE x < 5000) SELECT x FROM c").json()
    assert result["row_count"] == playground.MAX_RESULT_ROWS
    assert result["message"] == f"Showing the first {playground.MAX_RESULT_ROWS} rows."


def test_database_size_is_capped(client, monkeypatch):
    monkeypatch.setattr(playground, "MAX_DATABASE_PAGES", 100)
    playground.reset_playground()
    response = run(client, "CREATE TABLE big(b); WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM c "
                           "WHERE x < 20) INSERT INTO big SELECT randomblob(100000) FROM c")
    assert response.status_code == 400 and response.json()["detail"].startswith("The playground database is full")


@pytest.mark.parametrize(("sql", "rows"), [
    ("SELECT 'a;b' AS v", [["a;b"]]),
    ("-- pick one; any\nSELECT 2 AS v", [["2"]]),
    ("SELECT /* a; b */ 3 AS v", [["3"]]),
    (";; SELECT 4 AS v; -- done", [["4"]]),
    ("CREATE TABLE log(m); CREATE TRIGGER t AFTER INSERT ON customers BEGIN INSERT INTO log VALUES ('a'); "
     "INSERT INTO log VALUES ('b'); END; INSERT INTO customers (first_name, last_name, email, signup_date) "
     "VALUES ('T', 'R', 'tr@example.com', '2026-01-01'); SELECT count(*) FROM log", [["2"]]),
])
def test_semicolons_that_do_not_end_a_statement(client, sql, rows):
    assert run(client, sql).json()["rows"] == rows


def test_playground_reset(client):
    run(client, "DELETE FROM orders", confirmed=True)
    client.post("/api/playground/reset")
    assert run(client, "SELECT count(*) > 0 FROM orders").json()["rows"] == [["1"]]
    assert run(client, "ATTACH'x.db'AS x").status_code == 403


# -- AI providers ---------------------------------------------------------------

GENERATED = {"sql": "SELECT email FROM customers;", "explanation": "Lists emails.", "confidence": 0.9}


def test_openai_generates_sql(client, ai):
    ai.use("openai")
    ai.replies["openai"] = (200, openai_reply(json.dumps(GENERATED)))

    result = client.post("/api/generate", json={"prompt": "emails of all customers"}).json()

    assert (result["sql"], result["engine_used"], result["confidence"]) == ("SELECT email FROM customers;", "openai", 0.9)
    _, body = ai.requests[0]
    assert body["model"] == "gpt-4o-mini" and body["input"][1]["content"].startswith("Request: emails of all customers")


def test_claude_generates_sql(client, ai):
    ai.use("anthropic")
    ai.replies["anthropic"] = (200, claude_reply("```json\n" + json.dumps(GENERATED) + "\n```"))

    result = client.post("/api/generate", json={"prompt": "emails of all customers"}).json()

    assert (result["sql"], result["engine_used"]) == ("SELECT email FROM customers;", "anthropic")
    _, body = ai.requests[0]
    assert body["model"] == "claude-sonnet-4-6" and body["system"]


def test_gemini_generates_sql(client, ai):
    ai.use("gemini")
    ai.replies["gemini"] = (200, gemini_reply(json.dumps(GENERATED)))

    result = client.post("/api/generate", json={"prompt": "emails of all customers"}).json()

    assert (result["sql"], result["engine_used"]) == ("SELECT email FROM customers;", "gemini")
    _, body = ai.requests[0]
    assert body["generationConfig"]["maxOutputTokens"] == 16000
    assert body["systemInstruction"]["parts"][0]["text"]


def test_gemini_empty_reply_falls_back(client, ai):
    ai.use("gemini")
    ai.replies["gemini"] = (200, gemini_reply(""))
    assert client.post("/api/generate", json={"prompt": "show all customers"}).json()["engine_used"] == "rule-based"


def test_provider_error_falls_back(client, ai):
    ai.use("openai")
    ai.replies["openai"] = (401, {"error": {"message": "bad key", "type": "invalid_request_error"}})
    assert client.post("/api/generate", json={"prompt": "show all customers"}).json()["engine_used"] == "rule-based"


@pytest.mark.parametrize(("path", "body", "reply"), [
    ("/api/generate", {"prompt": "show all customers"}, {"sql": None}),
    ("/api/generate", {"prompt": "show all customers"}, {"sql": "SELECT 1", "confidence": "high"}),
    ("/api/explain", {"sql": "SELECT * FROM customers"}, {"summary": ["a"], "breakdown": "x"}),
    ("/api/optimize", {"sql": "SELECT * FROM customers"}, {"optimized_sql": "SELECT 1", "suggestions": "use index"}),
    ("/api/lessons", {"topic": "joins"}, {"title": "T", "content": None}),
    ("/api/explain", {"sql": "SELECT * FROM customers"}, "sql breakdown suggestions content"),
])
def test_malformed_ai_json_falls_back_instead_of_failing(client, ai, path, body, reply):
    ai.use("openai")
    ai.replies["openai"] = (200, openai_reply(json.dumps(reply)))
    assert client.post(path, json=body).status_code == 200

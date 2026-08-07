/* ==========================================================================
   AI SQL Assistant - Dashboard client logic
   ========================================================================== */

const API = {
  async post(path, body) {
    const res = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
    return data;
  },
  async get(path) {
    const res = await fetch(path);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
    return data;
  },
  async del(path) {
    const res = await fetch(path, { method: "DELETE" });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
    return data;
  },
};

// ---------------------------------------------------------------------------
// Theme
// ---------------------------------------------------------------------------
const root = document.documentElement;
const themeToggle = document.getElementById("themeToggle");
function applyTheme(t) {
  root.setAttribute("data-theme", t);
  localStorage.setItem("theme", t);
  if (themeToggle) themeToggle.textContent = t === "dark" ? "🌙" : "☀️";
  const sw = document.getElementById("settingsThemeSwitch");
  if (sw) sw.checked = t === "dark";
}
applyTheme(localStorage.getItem("theme") || "dark");
if (themeToggle) {
  themeToggle.addEventListener("click", () => {
    applyTheme(root.getAttribute("data-theme") === "dark" ? "light" : "dark");
  });
}

// ---------------------------------------------------------------------------
// Toasts
// ---------------------------------------------------------------------------
function toast(message, type = "success") {
  const stack = document.getElementById("toastStack");
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = message;
  stack.appendChild(el);
  setTimeout(() => el.remove(), 3800);
}

// ---------------------------------------------------------------------------
// Navigation
// ---------------------------------------------------------------------------
const TITLES = {
  overview: ["Dashboard", "An overview of your AI SQL Assistant workspace"],
  generator: ["SQL Generator", "Turn natural language into SQL"],
  explainer: ["SQL Explainer", "Understand any query, clause by clause"],
  optimizer: ["SQL Optimizer", "Find indexes and performance improvements"],
  validator: ["SQL Validator", "Catch syntax, logic, and safety issues"],
  formatter: ["SQL Formatter", "Beautify SQL into consistent formatting"],
  converter: ["SQL Converter", "Port queries between dialects"],
  playground: ["Database Playground", "Run real queries against seeded sample data"],
  templates: ["Query Library", "Ready-made templates across common domains"],
  learn: ["Learning Center", "On-demand SQL lessons"],
  history: ["Query History", "Everything you've run in this session"],
  settings: ["Settings", "Preferences and engine status"],
};

function showView(name) {
  document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
  document.querySelectorAll(".nav-item").forEach((n) => n.classList.remove("active"));
  const view = document.getElementById(`view-${name}`);
  const nav = document.querySelector(`.nav-item[data-view="${name}"]`);
  if (view) view.classList.add("active");
  if (nav) nav.classList.add("active");
  const [title, sub] = TITLES[name] || [name, ""];
  document.getElementById("topbarTitle").textContent = title;
  document.getElementById("topbarSubtitle").textContent = sub;
  window.location.hash = name;
  document.getElementById("sidebar").classList.remove("open");

  if (name === "overview") loadOverview();
  if (name === "templates") loadTemplates();
  if (name === "learn") loadLessonTopics();
  if (name === "history") loadHistory();
  if (name === "settings") loadSettings();
}

document.querySelectorAll(".nav-item").forEach((item) => {
  item.addEventListener("click", (e) => {
    e.preventDefault();
    showView(item.dataset.view);
  });
});
document.querySelectorAll("[data-goto]").forEach((btn) => {
  btn.addEventListener("click", () => showView(btn.dataset.goto));
});

const initialView = window.location.hash.replace("#", "") || "overview";
showView(TITLES[initialView] ? initialView : "overview");

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------
function escapeHtml(str) {
  return String(str).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

function setLoading(container, message = "Working...") {
  container.innerHTML = `<div class="loading-line"><span class="spinner"></span> ${escapeHtml(message)}</div>`;
}

function setError(container, message) {
  container.innerHTML = `<div class="output-box" style="border-color: var(--red);">⚠ ${escapeHtml(message)}</div>`;
}

function exportButtons(content, filenamePrefix) {
  const wrap = document.createElement("div");
  wrap.className = "output-actions";
  const copyBtn = document.createElement("button");
  copyBtn.className = "btn btn-sm";
  copyBtn.textContent = "Copy";
  copyBtn.onclick = () => {
    navigator.clipboard.writeText(content);
    toast("Copied to clipboard");
  };
  wrap.appendChild(copyBtn);
  ["sql", "md", "txt", "csv", "pdf"].forEach((fmt) => {
    const b = document.createElement("button");
    b.className = "btn btn-sm";
    b.textContent = `.${fmt}`;
    b.onclick = () => {
      const url = `/api/export/${fmt}?content=${encodeURIComponent(content)}&filename=${encodeURIComponent(filenamePrefix)}`;
      window.open(url, "_blank");
    };
    wrap.appendChild(b);
  });
  return wrap;
}

function badgeForEngine(engine) {
  const cls = engine === "rule-based" ? "" : "teal";
  return `<span class="badge ${cls}">${escapeHtml(engine)}</span>`;
}

// ---------------------------------------------------------------------------
// SQL Generator
// ---------------------------------------------------------------------------
document.getElementById("genRunBtn").addEventListener("click", async () => {
  const prompt = document.getElementById("genPrompt").value.trim();
  const dialect = document.getElementById("genDialect").value;
  const out = document.getElementById("genOutput");
  if (!prompt) return toast("Enter a description first", "error");
  setLoading(out, "Generating SQL...");
  try {
    const res = await API.post("/api/generate", { prompt, dialect });
    out.innerHTML = "";
    const meta = document.createElement("div");
    meta.innerHTML = `${badgeForEngine(res.engine_used)} <span class="badge">${escapeHtml(res.dialect)}</span> <span class="badge">confidence ${Math.round(res.confidence * 100)}%</span>`;
    out.appendChild(meta);
    const box = document.createElement("div");
    box.className = "output-box";
    box.textContent = res.sql;
    out.appendChild(box);
    const expl = document.createElement("p");
    expl.style.cssText = "font-size:13px;color:var(--text-dim);margin-top:10px;line-height:1.6;";
    expl.textContent = res.explanation;
    out.appendChild(expl);
    out.appendChild(exportButtons(res.sql, "generated_query"));
  } catch (e) {
    setError(out, e.message);
  }
});

// ---------------------------------------------------------------------------
// SQL Explainer
// ---------------------------------------------------------------------------
document.getElementById("explRunBtn").addEventListener("click", async () => {
  const sql = document.getElementById("explSql").value.trim();
  const dialect = document.getElementById("explDialect").value;
  const out = document.getElementById("explOutput");
  if (!sql) return toast("Paste a query first", "error");
  setLoading(out, "Explaining query...");
  try {
    const res = await API.post("/api/explain", { sql, dialect });
    out.innerHTML = "";
    const meta = document.createElement("div");
    meta.innerHTML = badgeForEngine(res.engine_used);
    out.appendChild(meta);
    const summary = document.createElement("p");
    summary.style.cssText = "font-size:14px;margin:12px 0 18px;line-height:1.6;";
    summary.textContent = res.summary;
    out.appendChild(summary);
    res.breakdown.forEach((item) => {
      const div = document.createElement("div");
      div.className = "breakdown-item";
      div.innerHTML = `
        <span class="clause-tag">${escapeHtml(item.clause)}</span>
        <div class="frag">${escapeHtml(item.sql_fragment)}</div>
        <div class="expl">${escapeHtml(item.explanation)}</div>`;
      out.appendChild(div);
    });
    if (res.breakdown.length === 0) {
      out.innerHTML += `<div class="empty-state">No recognizable clauses found - check the query syntax.</div>`;
    }
  } catch (e) {
    setError(out, e.message);
  }
});

// ---------------------------------------------------------------------------
// SQL Optimizer
// ---------------------------------------------------------------------------
document.getElementById("optRunBtn").addEventListener("click", async () => {
  const sql = document.getElementById("optSql").value.trim();
  const dialect = document.getElementById("optDialect").value;
  const out = document.getElementById("optOutput");
  if (!sql) return toast("Paste a query first", "error");
  setLoading(out, "Analyzing performance...");
  try {
    const res = await API.post("/api/optimize", { sql, dialect });
    out.innerHTML = "";
    const meta = document.createElement("div");
    meta.innerHTML = `<span class="badge amber">complexity ${res.complexity_score}/10</span>`;
    out.appendChild(meta);

    const suggBox = document.createElement("div");
    suggBox.style.marginTop = "14px";
    res.suggestions.forEach((s) => {
      const sevColor = { high: "red", medium: "amber", low: "blue", info: "teal" }[s.severity] || "";
      const row = document.createElement("div");
      row.className = "suggestion-item";
      row.innerHTML = `
        <span class="sev badge ${sevColor}">${escapeHtml(s.severity)}</span>
        <div class="msg"><span class="type">${escapeHtml(s.type)}</span>${escapeHtml(s.message)}</div>`;
      suggBox.appendChild(row);
    });
    out.appendChild(suggBox);

    const label = document.createElement("div");
    label.className = "field-label";
    label.style.marginTop = "16px";
    label.textContent = "Suggested query";
    out.appendChild(label);
    const box = document.createElement("div");
    box.className = "output-box";
    box.textContent = res.optimized_sql;
    out.appendChild(box);
    out.appendChild(exportButtons(res.optimized_sql, "optimized_query"));
  } catch (e) {
    setError(out, e.message);
  }
});

// ---------------------------------------------------------------------------
// SQL Validator
// ---------------------------------------------------------------------------
document.getElementById("valRunBtn").addEventListener("click", async () => {
  const sql = document.getElementById("valSql").value.trim();
  const dialect = document.getElementById("valDialect").value;
  const out = document.getElementById("valOutput");
  if (!sql) return toast("Paste a query first", "error");
  setLoading(out, "Validating query...");
  try {
    const res = await API.post("/api/validate", { sql, dialect });
    out.innerHTML = "";
    const status = document.createElement("div");
    status.innerHTML = `
      <span class="badge ${res.is_valid ? "teal" : "red"}">${res.is_valid ? "✓ Valid" : "✗ Invalid"}</span>
      <span class="badge risk-${res.risk_level}">risk: ${escapeHtml(res.risk_level)}</span>`;
    out.appendChild(status);

    if (res.errors.length) {
      const h = document.createElement("div");
      h.className = "field-label";
      h.style.marginTop = "16px";
      h.textContent = `Errors (${res.errors.length})`;
      out.appendChild(h);
      res.errors.forEach((err) => {
        const row = document.createElement("div");
        row.className = "suggestion-item";
        row.innerHTML = `<span class="sev badge red">error</span><div class="msg">${escapeHtml(err.message)}</div>`;
        out.appendChild(row);
      });
    }
    if (res.warnings.length) {
      const h = document.createElement("div");
      h.className = "field-label";
      h.style.marginTop = "16px";
      h.textContent = `Warnings (${res.warnings.length})`;
      out.appendChild(h);
      res.warnings.forEach((w) => {
        const row = document.createElement("div");
        row.className = "suggestion-item";
        row.innerHTML = `<span class="sev badge amber">${escapeHtml(w.type)}</span><div class="msg">${escapeHtml(w.message)}</div>`;
        out.appendChild(row);
      });
    }
    if (!res.errors.length && !res.warnings.length) {
      out.innerHTML += `<p style="margin-top:14px;color:var(--text-dim);font-size:13px;">No issues detected.</p>`;
    }
  } catch (e) {
    setError(out, e.message);
  }
});

// ---------------------------------------------------------------------------
// SQL Formatter
// ---------------------------------------------------------------------------
document.getElementById("fmtRunBtn").addEventListener("click", async () => {
  const sql = document.getElementById("fmtSql").value.trim();
  const out = document.getElementById("fmtOutput");
  if (!sql) return toast("Paste a query first", "error");
  setLoading(out, "Formatting...");
  try {
    const res = await API.post("/api/format", { sql, dialect: "sqlite" });
    out.innerHTML = "";
    const box = document.createElement("div");
    box.className = "output-box";
    box.textContent = res.formatted_sql;
    out.appendChild(box);
    out.appendChild(exportButtons(res.formatted_sql, "formatted_query"));
  } catch (e) {
    setError(out, e.message);
  }
});

// ---------------------------------------------------------------------------
// SQL Converter
// ---------------------------------------------------------------------------
document.getElementById("convRunBtn").addEventListener("click", async () => {
  const sql = document.getElementById("convSql").value.trim();
  const source_dialect = document.getElementById("convSource").value;
  const target_dialect = document.getElementById("convTarget").value;
  const out = document.getElementById("convOutput");
  if (!sql) return toast("Paste a query first", "error");
  setLoading(out, "Converting...");
  try {
    const res = await API.post("/api/convert", { sql, source_dialect, target_dialect });
    out.innerHTML = "";
    const box = document.createElement("div");
    box.className = "output-box";
    box.textContent = res.converted_sql;
    out.appendChild(box);
    const notesTitle = document.createElement("div");
    notesTitle.className = "field-label";
    notesTitle.style.marginTop = "14px";
    notesTitle.textContent = "Notes";
    out.appendChild(notesTitle);
    const ul = document.createElement("ul");
    ul.style.cssText = "margin:6px 0 0; padding-left:18px; font-size:13px; color:var(--text-dim); line-height:1.7;";
    res.notes.forEach((n) => {
      const li = document.createElement("li");
      li.textContent = n;
      ul.appendChild(li);
    });
    out.appendChild(ul);
    out.appendChild(exportButtons(res.converted_sql, "converted_query"));
  } catch (e) {
    setError(out, e.message);
  }
});

// ---------------------------------------------------------------------------
// Playground
// ---------------------------------------------------------------------------
async function runPlaygroundQuery(confirmed = false) {
  const sql = document.getElementById("pgSql").value.trim();
  const out = document.getElementById("pgOutput");
  if (!sql) return toast("Enter a query first", "error");
  setLoading(out, "Running query...");
  try {
    const path = confirmed ? "/api/playground/run/confirmed" : "/api/playground/run";
    const res = await API.post(path, { sql });
    out.innerHTML = "";
    const meta = document.createElement("div");
    meta.innerHTML = `<span class="badge teal">${res.row_count} row(s)</span><span class="badge">${res.execution_time_ms} ms</span>`;
    out.appendChild(meta);
    if (res.message) {
      const msg = document.createElement("p");
      msg.style.cssText = "font-size:13px;color:var(--text-dim);margin:10px 0;";
      msg.textContent = res.message;
      out.appendChild(msg);
    }
    if (res.columns.length) {
      const wrap = document.createElement("div");
      wrap.className = "table-wrap";
      wrap.style.marginTop = "12px";
      const table = document.createElement("table");
      table.className = "data-table";
      const thead = `<thead><tr>${res.columns.map((c) => `<th>${escapeHtml(c)}</th>`).join("")}</tr></thead>`;
      const tbody = `<tbody>${res.rows.map((r) => `<tr>${r.map((v) => `<td>${escapeHtml(v)}</td>`).join("")}</tr>`).join("")}</tbody>`;
      table.innerHTML = thead + tbody;
      wrap.appendChild(table);
      out.appendChild(wrap);

      const csv = [res.columns.join(",")].concat(res.rows.map((r) => r.join(","))).join("\n");
      out.appendChild(exportButtons(csv, "playground_results"));
    }
  } catch (e) {
    if (e.message.includes("destructive") || e.message.includes("looks destructive")) {
      const confirmRun = confirm(`${e.message}\n\nRun it anyway?`);
      if (confirmRun) return runPlaygroundQuery(true);
      toast("Query cancelled", "error");
    } else {
      setError(out, e.message);
    }
  }
}
document.getElementById("pgRunBtn").addEventListener("click", () => runPlaygroundQuery(false));
document.getElementById("pgResetBtn").addEventListener("click", async () => {
  if (!confirm("Reset the playground database to its default seeded state?")) return;
  try {
    const res = await API.post("/api/playground/reset", {});
    toast(res.message);
    document.getElementById("pgOutput").innerHTML = "";
  } catch (e) {
    toast(e.message, "error");
  }
});

// ---------------------------------------------------------------------------
// Templates / Query Library
// ---------------------------------------------------------------------------
let allTemplates = [];
async function loadTemplates() {
  const grid = document.getElementById("templateGrid");
  const pills = document.getElementById("templateCategoryPills");
  grid.innerHTML = `<div class="loading-line"><span class="spinner"></span> Loading templates...</div>`;
  try {
    const [templatesRes, catRes] = await Promise.all([
      API.get("/api/templates"),
      API.get("/api/templates/categories"),
    ]);
    allTemplates = templatesRes;
    pills.innerHTML = "";
    const allPill = document.createElement("button");
    allPill.className = "pill active";
    allPill.textContent = "All";
    allPill.onclick = () => renderTemplates(allTemplates, allPill);
    pills.appendChild(allPill);
    catRes.categories.forEach((cat) => {
      const p = document.createElement("button");
      p.className = "pill";
      p.textContent = cat;
      p.onclick = () => renderTemplates(allTemplates.filter((t) => t.category === cat), p);
      pills.appendChild(p);
    });
    renderTemplates(allTemplates);
  } catch (e) {
    grid.innerHTML = `<div class="empty-state">Could not load templates: ${escapeHtml(e.message)}</div>`;
  }
}
function renderTemplates(list, activePill) {
  document.querySelectorAll("#templateCategoryPills .pill").forEach((p) => p.classList.remove("active"));
  if (activePill) activePill.classList.add("active");
  const grid = document.getElementById("templateGrid");
  grid.innerHTML = "";
  list.forEach((t) => {
    const card = document.createElement("div");
    card.className = "template-card";
    card.innerHTML = `<span class="cat">${escapeHtml(t.category)}</span><h4>${escapeHtml(t.title)}</h4><p>${escapeHtml(t.description || "")}</p>`;
    card.onclick = () => {
      showView("playground");
      document.getElementById("pgSql").value = t.sql_query;
      toast(`Loaded "${t.title}" into the Playground`);
    };
    grid.appendChild(card);
  });
}

// ---------------------------------------------------------------------------
// Learning Center
// ---------------------------------------------------------------------------
async function loadLessonTopics() {
  const grid = document.getElementById("lessonTopicGrid");
  grid.innerHTML = `<div class="loading-line"><span class="spinner"></span> Loading topics...</div>`;
  try {
    const res = await API.get("/api/lessons/topics");
    grid.innerHTML = "";
    res.topics.forEach((t) => {
      const card = document.createElement("div");
      card.className = "topic-card";
      card.innerHTML = `<div class="diff">${escapeHtml(t.difficulty)}</div><div>${escapeHtml(t.title)}</div>`;
      card.onclick = () => loadLesson(t.topic);
      grid.appendChild(card);
    });
  } catch (e) {
    grid.innerHTML = `<div class="empty-state">Could not load topics: ${escapeHtml(e.message)}</div>`;
  }
}
async function loadLesson(topic) {
  const out = document.getElementById("lessonOutput");
  setLoading(out, "Preparing lesson...");
  try {
    const res = await API.post("/api/lessons", { topic });
    out.innerHTML = `
      <div class="panel" style="margin-top:6px;">
        <div style="display:flex;align-items:center;gap:10px;margin-bottom:10px;">
          <h3 class="panel-title" style="margin-bottom:0;">${escapeHtml(res.title)}</h3>
          <span class="badge amber">${escapeHtml(res.difficulty)}</span>
          ${badgeForEngine(res.engine_used)}
        </div>
        <div class="lesson-content">${escapeHtml(res.content)}</div>
      </div>`;
  } catch (e) {
    setError(out, e.message);
  }
}

// ---------------------------------------------------------------------------
// History
// ---------------------------------------------------------------------------
async function loadHistory() {
  const list = document.getElementById("historyList");
  list.innerHTML = `<div class="loading-line"><span class="spinner"></span> Loading history...</div>`;
  try {
    const items = await API.get("/api/history?limit=100");
    if (!items.length) {
      list.innerHTML = `<div class="empty-state"><div class="ico">◌</div>No history yet.</div>`;
      return;
    }
    list.innerHTML = "";
    items.forEach((item) => {
      const row = document.createElement("div");
      row.className = "history-row";
      const sqlPreview = item.output_sql || item.input_sql || item.natural_language || "";
      row.innerHTML = `
        <div style="flex:1;min-width:0;">
          <div class="history-meta">
            <span class="badge">${escapeHtml(item.operation)}</span>
            ${badgeForEngine(item.engine_used)}
            <span class="history-time">${new Date(item.created_at).toLocaleString()}</span>
          </div>
          <div class="history-sql">${escapeHtml(sqlPreview.slice(0, 140))}${sqlPreview.length > 140 ? "..." : ""}</div>
        </div>
        <button class="btn btn-sm" data-del="${item.id}">Delete</button>`;
      list.appendChild(row);
    });
    list.querySelectorAll("[data-del]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await API.del(`/api/history/${btn.dataset.del}`);
          loadHistory();
        } catch (e) {
          toast(e.message, "error");
        }
      });
    });
  } catch (e) {
    list.innerHTML = `<div class="empty-state">Could not load history: ${escapeHtml(e.message)}</div>`;
  }
}
document.getElementById("historyClearBtn").addEventListener("click", async () => {
  if (!confirm("Clear all query history? This cannot be undone.")) return;
  try {
    await API.del("/api/history");
    loadHistory();
    toast("History cleared");
  } catch (e) {
    toast(e.message, "error");
  }
});

// ---------------------------------------------------------------------------
// Overview
// ---------------------------------------------------------------------------
async function loadOverview() {
  try {
    const [history, templates, health] = await Promise.all([
      API.get("/api/history?limit=100"),
      API.get("/api/templates"),
      API.get("/api/health"),
    ]);
    document.getElementById("statTotal").textContent = history.length;
    document.getElementById("statGenerated").textContent = history.filter((h) => h.operation === "generate").length;
    document.getElementById("statTemplates").textContent = templates.length;
    document.getElementById("statEngine").textContent = health.ai_configured ? "AI" : "Rule-based";

    const container = document.getElementById("overviewHistory");
    if (!history.length) {
      container.innerHTML = `<div class="empty-state"><div class="ico">◌</div>Nothing yet - try a tool to get started.</div>`;
      return;
    }
    container.innerHTML = "";
    history.slice(0, 6).forEach((item) => {
      const row = document.createElement("div");
      row.className = "history-row";
      const sqlPreview = item.output_sql || item.input_sql || item.natural_language || "";
      row.innerHTML = `
        <div style="flex:1;min-width:0;">
          <div class="history-meta"><span class="badge">${escapeHtml(item.operation)}</span>
          <span class="history-time">${new Date(item.created_at).toLocaleString()}</span></div>
          <div class="history-sql">${escapeHtml(sqlPreview.slice(0, 100))}${sqlPreview.length > 100 ? "..." : ""}</div>
        </div>`;
      container.appendChild(row);
    });
  } catch (e) {
    toast("Could not load overview data", "error");
  }
}

// ---------------------------------------------------------------------------
// Settings
// ---------------------------------------------------------------------------
async function loadSettings() {
  try {
    const [settings, health] = await Promise.all([
      API.get("/api/settings"),
      API.get("/api/health"),
    ]);
    if (settings.default_dialect) {
      document.getElementById("settingsDialect").value = settings.default_dialect;
    }
    document.getElementById("settingsEngineInfo").innerHTML = `
      <div class="ai-status" style="padding-left:0;">
        <span class="dot ${health.ai_configured ? "on" : "off"}"></span>
        ${health.ai_configured ? "An external AI provider is configured and active." : "No AI provider configured - using the built-in rule-based engines."}
      </div>`;
    document.getElementById("settingsAbout").textContent =
      `AI SQL Assistant v${health.version} . Database: ${health.database} . MIT Licensed`;
  } catch (e) {
    toast("Could not load settings", "error");
  }
}
document.getElementById("settingsThemeSwitch").addEventListener("change", (e) => {
  applyTheme(e.target.checked ? "dark" : "light");
});
document.getElementById("settingsDialect").addEventListener("change", async (e) => {
  try {
    await API.post("/api/settings", { key: "default_dialect", value: e.target.value });
    toast("Default dialect saved");
  } catch (err) {
    toast(err.message, "error");
  }
});

// Initial load for whichever view is active on first paint
loadOverview();

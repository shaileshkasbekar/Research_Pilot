# ResearchPilot – Autonomous AI Research Agent

ResearchPilot turns a research question into a cited report. It plans the research, searches the web,
extracts claims, checks each claim against other sources, analyses agreements and contradictions, and writes a
report with clickable citations. Reports can be downloaded as PDF, Word (DOCX) or Markdown.

**Core rule:** every claim in a report is linked to a passage that was actually retrieved, or it is explicitly marked
unverified or uncited. The language model's confidence is never treated as evidence.

### What's new in 2.1
| Area | What it does |
|---|---|
| **Your own documents** | Upload PDF, Word (.docx), .txt or .md files (up to 5 per project, 10 MB each). Their text is extracted, checked for injected instructions, and used as sources next to the web results, with citations like any other source. Scanned (image-only) PDFs are rejected with a hint to run OCR first. |
| **Academic papers** | Optional switch: also search **arXiv, PubMed and Semantic Scholar** (free APIs, no keys). Paper abstracts become sources, with authors, year and venue. A provider that is down is skipped. |
| **Ask the report** | Ask questions about a finished report. Answers use only the project's own passages and claims, every statement is cited, invented citations are removed, and "not enough evidence" is said plainly. Questions are saved per project. |
| **Share links** | Create a read-only public link to the latest report (and its PDF) that works without an account. It shows no owner information and can be turned off at any time. |
| **Scheduled refresh** | Daily, weekly, every 2 weeks or monthly, the agents search the project's questions again for newer sources and write a new report version with a "What changed" section. Refreshes don't use up follow-up rounds. |
| **AI token usage** | Every language-model call in a run is counted (input/output tokens, per model, per follow-up round, per question). The Usage page shows totals, tokens per day and per model. |
| **Password reset + email verification** | "Forgot password?" sends a signed, single-use link that expires in 30 minutes. New accounts get a verification email. Without SMTP settings the links are written to the backend log. |
| **Faster cancellation** | A cancelled run also stops before the next AI call or retry, not only between steps. |
| **Tests + CI** | 54 backend tests, 17 frontend unit tests (Vitest + Testing Library), 5 browser tests (Playwright) and a GitHub Actions pipeline that also checks the migrations on MySQL 8.4. |

### What's new in 2.0
| Area | What it does |
|---|---|
| **Live execution (SSE)** | The workspace streams real progress, stage and logs from the server over Server-Sent Events, using a short-lived, project-scoped stream token. If the stream fails it falls back to polling. Percentages come from real pipeline stages, not timers. |
| **Multi-perspective analysis** | A new agent reviews the verified evidence from technical, business, ethical and critical angles. Every point must cite collected sources, and the "evidence level" is capped by how many cited claims were actually corroborated. |
| **Follow-up research** | Ask up to 5 new questions on a finished project (max 3 rounds). Only the new questions are searched; the report is rewritten as a new version with a "What changed" section (new claims, status changes, new sources, contradictions). |
| **Report comparison** | Compare two versions of a project, or two different projects: claims added/removed/changed status, sources, contradictions, conclusion, verification counts. |
| **Knowledge graph** | Interactive graph of topic → questions → claims → sources with support/contradiction links, filters, search, zoom and pan. |
| **Source evaluation** | Credibility is now multi-factor (domain, recency, author, primary vs secondary, evidence quality, independence), with the reasoning shown per source. |
| **Research-gap intelligence** | Per-question evidence coverage, single-source claims, contested claims and snippet-only share, computed from real data. |
| **Dashboards** | Dashboard, usage and evaluation pages built only from your own runs and real eval result files: nothing estimated. |
| **Exports** | PDF, DOCX and Markdown, all including the new sections. |
| **Engineering** | Alembic migrations (applied automatically on startup), rate limiting, in-run cancellation, JSON logs, health details, indexes, SSRF protection on every redirect, CSP headers, typed JWTs. |

---

## 1. Architecture

```
┌───────────────────────────┐   HTTPS/JSON (Axios)   ┌──────────────────────────────────────────┐
│ React + Tailwind (Vite)   │ ─────────────────────► │ FastAPI (REST, JWT auth, validation)     │
│ Dashboard · Workspace ·   │ ◄── polling (2.5 s) ── │  routes/ → services/ → database/         │
│ Report · Auth             │                        └───────────────┬──────────────────────────┘
└───────────────────────────┘                                        │ submit run (thread pool or Celery+Redis)
                                                                     ▼
                                     ┌──────────────────────────────────────────────────────────┐
                                     │ research_runner: streams the LangGraph workflow and saves │
                                     │ every node's output to the DB (live progress, resumable)  │
                                     └───────────────┬──────────────────────────────────────────┘
                                                     ▼
   ┌────────────────────────── LangGraph StateGraph (shared ResearchState) ──────────────────────────┐
   │ planner → research → extract →(enough?)→ verify →(many unverified?)→ analyze → write_report →    │
   │              ▲            └─ refine_queries ─┘        └─ gap_search ─┘          validate_citations │
   └──────────────┼───────────────────────────────────────────────────────────────────────────┬──────┘
                  │ tools                                                                     │
   Groq LLM (LangChain) · Tavily / DuckDuckGo search · httpx + Trafilatura · ChromaDB (RAG) │
                                                                                              ▼
                                           MySQL 8 (SQLite for tests): users, projects, questions, sources,
                                           evidence, verification, reports (versioned), agent_logs
```

### Folder structure

```
ResearchPilot/
├── backend/
│   ├── app/
│   │   ├── agents/        # the 6 agents + prompts + citation validator (pure functions)
│   │   ├── graph/         # LangGraph state, routing rules, depth presets, graph builder
│   │   ├── tools/         # web + academic search, page fetcher, URL utils, sanitizer, credibility
│   │   ├── rag/           # ChromaDB vector store + chunking
│   │   ├── llm/           # Groq client with validated JSON output
│   │   ├── database/      # SQLAlchemy models + session
│   │   ├── routes/        # REST endpoints (auth, research, reports, documents, public, stats, health)
│   │   ├── services/      # research runner, task runner, scheduler, Q&A, documents, email, exports
│   │   ├── worker/        # Celery app (production background tasks)
│   │   ├── core/          # security (bcrypt, JWT) + FastAPI dependencies
│   │   ├── schemas.py     # API request/response validation
│   │   └── main.py
│   ├── tests/             # unit + integration tests (fake LLM/search, no network) + e2e_server.py
│   ├── eval/              # evaluation dataset + harness with measurable metrics
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── src/{components,pages,services,context,utils}/ + App.jsx (+ *.test.jsx unit tests)
│   ├── e2e/               # Playwright browser tests
│   ├── nginx.conf
│   └── Dockerfile
├── .github/workflows/ci.yml
├── docker-compose.yml
├── DEPLOY.md
└── README.md
```

Changes from the suggested structure:
- `tests/` lives inside `backend/` so tests import the app directly.
- `llm/`, `core/` and `worker/` were added to keep LLM access, security and background jobs separate.
- `eval/` holds the quality evaluation.

---

## 2. Data flow (one research run)

1. **The user submits a topic** (`POST /api/research`). The API validates it, checks the daily usage limit, creates a
   `research_projects` row with status `queued`, hands the run to a background worker, and returns **HTTP 202**
   straight away.
2. **The runner** loads the project and streams the LangGraph workflow. After each node finishes, it saves that
   node's output (questions, sources, claims, verifications, logs) and updates `current_stage`.
3. **The frontend polls** `GET /api/research/{id}` every 2.5 seconds. It shows live progress, sources, evidence and
   agent logs.
4. **When the run finishes**, a versioned `reports` row is saved. The Report page renders it, and
   `/report/pdf` and `/report/markdown` generate the downloads.

---

## 3. How LangGraph coordinates the agents

LangGraph models the workflow as a **graph of nodes that share one state object** (`graph/state.py`):

- Each node is a plain function: `state → partial update`. Fields such as `sources` and `claims` use an
  **append reducer** (`operator.add`), so search rounds accumulate evidence instead of overwriting it.
- **Conditional edges** (`graph/routing.py`) make the decisions:

| After node | Condition | Goes to |
|---|---|---|
| START | plan already approved (resume) | `research` (skips planning) |
| planner | user asked to review the plan | **END: pause for human approval** |
| extract | too few sources or claims, and the round budget is not used up | `refine_queries` → `research` |
| verify | more than 50% of claims unverified, and extra rounds are allowed | `gap_search` → `research` |
| validate_citations | the draft cites sources that don't exist (first attempt) | `write_report` (rewrite with feedback) |

Every loop has a limit set by the depth preset (`graph/depth.py`), so every run ends.

**Agents and nodes.** The 7 agents map to 10 nodes. Only the steps that need judgement call the LLM. Query refinement
on failure, gap search, citation validation, reference building and the methodology section are deterministic code.
That is cheaper, faster and cannot hallucinate.

| Agent | Node(s) | Model |
|---|---|---|
| Research Planner | `planner` | main model (gpt-oss-120b) |
| Web Research | `research`, `refine_queries`, `gap_search` | search APIs (+ fast model to refine queries) |
| Information Extraction | `extract` | fast model (gpt-oss-20b) |
| Fact Verification | `verify` | RAG + fast-model labels + deterministic status |
| Research Analyst | `analyze` | main model |
| Perspective Analyst (2.0) | `perspectives` (runs after `analyze`) | main model; confidence capped by verified evidence |
| Report Generation | `write_report` + `validate_citations` | main model + deterministic validator |

**Error policy.** Planner, research, report and validation are *critical*: if one fails, the run fails with a clear
message. Extraction, verification, analysis and perspectives are *non-critical*: if one fails, it is logged and the run continues
with the data it has. A single failing website or source never stops a run.

**Human in the loop.** With "review the plan first" ticked, the graph ends after `planner` and the status becomes
`awaiting_approval`. The user edits the questions in the UI and approves them. The runner then restarts the graph
from the saved plan, and `route_start` skips the planner. Because the plan is stored in the database rather than in
memory, this survives server restarts.

### How verification works (and why it can be trusted)
1. When a claim is extracted, it must include a **verbatim quote**. `quote_in_text()` checks that quote against the
   source text, and claims whose quote can't be found are discarded.
2. For each claim, ChromaDB retrieves **semantically similar passages from other sources**.
3. The LLM only *labels* each passage: supports, partially supports, contradicts or irrelevant. It can only refer to
   passage IDs that the code created.
4. **Code, not the LLM, decides the status.** It is *supported* if a source on a different domain supports the
   claim, *contradicted* if any passage contradicts it, *partially supported* if support is partial or only from the
   same domain, and *unverified* otherwise.

### How fabricated citations are prevented
- The report writer may only cite numbers from a supplied source list.
- The validator finds every `[n]`. If a number doesn't exist, the writer gets one rewrite with feedback; if invalid
  numbers remain, they are removed.
- Paragraphs in the findings with no citation are marked *(no source cited)*.
- **The reference list is built from the collected sources, never from LLM text.**

### How prompt injection from web pages is handled
Web text is cleaned, and lines that look like instructions to an AI ("ignore previous instructions…") are
neutralized. The text is wrapped in `<source_document>` tags, and the system prompts say it is untrusted data. Every
output is validated against a schema, and IDs and citations are checked against the run's own state. So even a
successful injection cannot add a source or change a verification status.

---

## 4. Tech stack and external services

| Need | Choice | Why |
|---|---|---|
| LLM | **Groq** via `langchain-groq`: `openai/gpt-oss-120b` (main) + `openai/gpt-oss-20b` (fast) | Fast, free tier. Groq retired its Llama chat models, so the open-weight gpt-oss models are used instead. Any Groq model can be set in `.env`. |
| Orchestration | **LangGraph** | Conditional loops, shared state, streaming updates |
| Search | **Tavily** (recommended) or **DuckDuckGo** (`ddgs`, no key) | Tavily is built for agents. DuckDuckGo needs no setup but is flaky. |
| Extraction | **Trafilatura**, with BeautifulSoup as fallback | Best open-source main-content extractor |
| Embeddings | all-MiniLM-L6-v2 via Chroma's ONNX runtime | Same model as Sentence Transformers but without the ~2 GB PyTorch download. Set `EMBEDDING_BACKEND=sentence-transformers` to switch. |
| Vector DB | **ChromaDB** (persistent, one collection per project) | Embedded; no extra server |
| DB | **MySQL 8** via SQLAlchemy 2 + PyMySQL (SQLite for tests) | Same code for any SQL database; tests need no server |
| Background jobs | thread pool (dev) / **Celery + Redis** (prod) | No Redis needed while learning |
| PDF | **ReportLab** | Pure Python, works on Windows. WeasyPrint needs GTK. |
| Auth | bcrypt + JWT (PyJWT) | Passwords never stored in plain text |

API keys:
- **Groq** (required): https://console.groq.com/keys. Check the console for the models currently available and
  update `GROQ_MODEL` / `GROQ_FAST_MODEL` if needed.
- **Tavily** (optional, strongly recommended): https://tavily.com

---

## 5. Run locally (Windows, no Docker needed)

### Database (MySQL, one time)
1. Open `backend/setup_mysql.sql`, replace `YOUR_PASSWORD`, and run it as MySQL root (Workbench or `mysql -u root -p < backend/setup_mysql.sql`).
2. Put the same password into `DATABASE_URL` in `backend/.env`.
Tables are created automatically on first start.

### Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env        # then edit .env: set GROQ_API_KEY (and TAVILY_API_KEY)
uvicorn app.main:app --reload --port 8000
```
Check http://localhost:8000/api/health. You should see `"llm_configured": true`. Interactive API docs are at
http://localhost:8000/docs.

> The first research run downloads the embedding model (~80 MB) into `~/.cache/chroma`.

### Frontend (second terminal)
```powershell
cd frontend
npm install
npm run dev
```
Open http://localhost:5173, register, and start a **Quick** research run.

### Tests (offline, about 15 seconds)
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest
```
The 54 backend tests cover URL deduplication, the injection sanitizer, quote checking, credibility scoring, chunking,
verification status rules, citation validation, every routing decision, the **full LangGraph workflow with fake
services** (deduplication, failed pages, invented quotes, invented passage IDs, invented citations, invented
contradiction sources), plan-approval pause and resume, auth, authorization (users can't see each other's projects),
PDF and Markdown export, and deletion. Version 2.0 adds tests for perspectives (including the confidence cap),
gap analysis, follow-up versions and their limits, report comparison and its authorization, the knowledge graph,
progress/logs, DOCX export, pagination, the SSE stream and stream-token scoping, dashboard/usage/eval stats, profile,
password and account deletion, login rate limiting, SSRF blocking, source evaluation rules, title cleaning and the
v1 → v2 database migration. Version 2.1 adds token accounting, share links, report Q&A (citation filtering), academic
sources, document upload (file-type checks, ownership, one project per document), scheduled refresh, password reset
(single use) and email verification.

**Frontend unit tests** (Vitest + Testing Library, about 3 seconds):
```powershell
cd frontend
npm test
```

**Browser tests** (Playwright). These start their own API on port 8001 (with offline fakes, so no keys or internet are needed) and
their own website on port 5174, so your normal servers on 8000 and 5173 can keep running:
```powershell
cd frontend
npx playwright install chromium   # first time only (or: $env:PW_CHANNEL="chrome" to use your installed Chrome)
npm run test:e2e
```
They sign up, run research with a document and academic papers, ask the report a question, share a link and open it
logged out, schedule a refresh, reset a forgotten password and verify an email address.

**CI:** `.github/workflows/ci.yml` runs all three suites on every push and pull request, plus the Alembic migrations
(upgrade, downgrade, upgrade, `alembic check`) on a real MySQL 8.4 server.

### Evaluation (real Groq + real web search)
```powershell
cd backend
python -m eval.run_eval --only verify    # verifier accuracy on 8 labelled cases (cheap)
python -m eval.run_eval --limit 2        # + 2 full research runs
```
This reports verification accuracy, contradiction precision and recall, source relevance, reference-domain hit
rate, citation correctness, claim support rate, unsupported-claim rate, uncited-paragraph rate, completion time and
workflow failure rate. Results are saved to `backend/eval/results/*.json`, and the **Usage & evaluation** page shows them. It shows
nothing until you have actually run the suite. Add your own cases to `eval/dataset.json`.

### Database migrations
The schema is managed by Alembic and upgraded automatically when the backend starts. An existing 1.x database is
detected, marked as the baseline (`0001`) and upgraded to the latest revision (`0003` in 2.1). Nothing is dropped, and existing projects and reports are
kept. To run it by hand: `cd backend; .\.venv\Scripts\python.exe -m alembic upgrade head`.

---

## 6. Run with Docker (MySQL + Redis + Celery + nginx)
```bash
cp .env.example .env     # set GROQ_API_KEY, JWT_SECRET, MYSQL_PASSWORD, MYSQL_ROOT_PASSWORD, optional TAVILY_API_KEY
docker compose up --build
```
Open http://localhost:8080. Compose runs `mysql`, `redis`, `backend` (API), `worker` (Celery) and `frontend`
(nginx serving the React build and proxying `/api`).

See **[DEPLOY.md](DEPLOY.md)** for a step-by-step guide to putting it on a server with HTTPS and email.

**Deploying to AWS:** the simplest path is an EC2 instance (t3.medium) with Docker, running the same compose file.
Put it behind an HTTPS load balancer or Caddy, and set `CORS_ORIGINS` to your domain. A more managed setup uses ECS
Fargate for backend/worker/frontend, RDS MySQL, ElastiCache Redis, and EFS (or a Chroma server) for the vector
store.

---

## 7. REST API

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/auth/register` · `/api/auth/login` | Returns a JWT |
| GET | `/api/auth/me` | Current user |
| POST | `/api/research` | Start research `{topic, depth: quick/detailed/deep, require_plan_approval, include_academic, document_ids}` → 202 |
| GET | `/api/research` | History |
| GET | `/api/research/{id}` | Status, plan, questions, sources, claims + verification, logs |
| POST | `/api/research/{id}/approve` | Approve (optionally edited) plan `{questions?}` |
| POST | `/api/research/{id}/cancel` · DELETE `/api/research/{id}` | Cancel / delete |
| GET | `/api/research/{id}/report[?version=n]` · `/reports` | Report JSON / versions |
| GET | `/api/research/{id}/report/pdf` · `/report/markdown` · `/report/docx` | Downloads |
| GET | `/api/research?page=&page_size=&q=&status=` | Paginated history `{items, total, page, page_size}` |
| POST | `/api/research/{id}/follow-up` | Follow-up research `{questions: [...]}` → 202 (409 if not completed, 429 past the round limit) |
| GET | `/api/research/{id}/progress` · `/logs?after_id=` · `/graph` | Progress snapshot, incremental logs, knowledge graph |
| POST | `/api/research/{id}/stream-token` | Short-lived token for the live stream |
| GET | `/api/research/{id}/events?token=` | Server-Sent Events: `progress`, `logs`, `done` |
| GET | `/api/reports/compare?base_project_id=&target_project_id=&base_version=&target_version=` | Report diff |
| GET | `/api/stats/dashboard?days=` · `/api/stats/usage` · `/api/eval/results` | Dashboard, usage and evaluation data |
| PATCH | `/api/auth/me` · POST `/api/auth/me/password` · DELETE `/api/auth/me` | Profile, password, delete account |
| GET | `/api/health` | Version, uptime, DB latency, schema revision |
| POST | `/api/documents` (multipart `file`) · GET `/api/documents?unused=` · DELETE `/api/documents/{id}` | Upload / list / delete your documents (attach with `document_ids` when starting research) |
| POST · DELETE | `/api/research/{id}/share` | Create (or return) / turn off the public read-only link |
| GET | `/api/public/reports/{token}` · `/api/public/reports/{token}/pdf` | Shared report, no login |
| POST | `/api/research/{id}/ask` `{question}` · GET `/api/research/{id}/questions` | Ask the report (cited answer) / past questions |
| PUT | `/api/research/{id}/schedule` `{interval_days: 1-90 or null}` | Scheduled refresh on / off |
| POST | `/api/auth/forgot-password` · `/api/auth/reset-password` | Email a reset link (always 202) / set a new password with it |
| POST | `/api/auth/verify-email/send` · `/api/auth/verify-email` | Send a verification link / confirm it |

---

## 8. Technical challenges and how they're handled

| Challenge | Solution |
|---|---|
| LLM hallucinating facts or citations | Verbatim quote check, evidence-based status, citation validator, references built in code |
| Groq free-tier rate limits (TPM/TPD) | fast model for high-volume steps, text truncation, batched verification, depth budgets, automatic retry with backoff |
| Flaky or blocked websites | Timeouts, size limit, HTML-only, robots.txt respected, fallback to search snippet (labelled), per-source error isolation |
| Unreliable free search | Several DuckDuckGo backends tried in turn, with Tavily as the reliable option |
| Duplicate sources | URL normalization (tracking parameters, www, http/https) + content hash |
| Invalid JSON from the LLM | JSON mode + Pydantic validation + one repair round trip |
| Long-running work | Async background execution, saving after each node, polling UI, cancellation, interrupted runs recovered on restart |
| Prompt injection | Sanitizer, delimiters, system rules, schema validation, ID whitelisting |
| Runaway agent loops | Every loop bounded by depth presets; LangGraph recursion limit |

---

## 9. Roadmap status

| Version | Feature | Status |
|---|---|---|
| 1.x | Auth, depth levels, planning, search, extraction, verification, credibility, contradictions, gaps, RAG, plan approval, versions, PDF/Markdown, usage limit | ✅ |
| 2.0 | SSE live execution, multi-perspective analysis, follow-up research with change tracking, report comparison, knowledge graph, multi-factor source evaluation, gap intelligence, DOCX, dashboards, evaluation page | ✅ |
| 2.0 | Alembic, rate limiting, in-run cancellation, JSON logs, SSRF/CSP/JWT hardening, pagination | ✅ |
| 2.1 | Your own documents, academic papers, ask the report, share links, scheduled refresh, token usage, password reset, email verification | ✅ |
| 2.1 | Frontend unit tests, browser tests, GitHub Actions CI, deployment guide | ✅ |

**Known limitations**
- Cancellation is checked between steps and before every AI call; an AI call already in flight finishes first.
- Scanned PDFs (images only) are not read: there is no OCR. Run OCR first, or paste the text into a .txt file.
- Academic sources use the paper abstract, not the full paper.
- Emails need an SMTP server (for example Gmail with an app password); without one, links appear in the backend log.
- Email verification is shown in Settings but does not block any feature.
- Scheduled refreshes run inside the API process: with several API processes, enable the scheduler on one only.
- The knowledge graph shows at most 150 claims.
- SSRF checks resolve DNS before fetching; a DNS-rebinding attack between check and connect is still theoretically possible.
- The SSE token travels in the query string (EventSource cannot send headers); it is short-lived and scoped to one project.
- Reports created before 2.0 have no claims snapshot, so comparing against them falls back to sources and counts.
- Accounts are single-user: there are no shared team workspaces.

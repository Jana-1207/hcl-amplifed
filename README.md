# LearnPath

**A personalised learning path recommender that sequences, not just suggests.**

Most course recommenders answer *"what should I watch?"*. LearnPath answers a harder question:

```
current skill state  →  target state  →  gap  →  optimal ordered sequence
```

It builds a learner model from natural language, measures it against what a role
actually requires, orders the remaining work against a prerequisite graph, and
then keeps rewriting the plan as evidence arrives — showing the learner exactly
what changed and why.

---

## Table of contents

- [What it does](#what-it-does)
- [Architecture](#architecture)
- [Accounts and sessions](#accounts-and-sessions)
- [How the intelligence works](#how-the-intelligence-works)
- [AI integration](#ai-integration)
- [Setup](#setup)
- [Environment variables](#environment-variables)
- [Database](#database)
- [Project layout](#project-layout)
- [API reference](#api-reference)
- [Demo script](#demo-script)
- [Testing](#testing)
- [Design decisions](#design-decisions)

---

## What it does

| Capability | How it works |
|---|---|
| **Accounts** | Sign up with a name and password, then a bearer-token session. Every learner profile is owned by an account and invisible to the others. |
| **Conversational onboarding** | Free-text description → structured profile (goal, skills, proficiency, hours, preferences). Negation-aware, so "I haven't worked with deep learning, LLMs or RAG" records three *gaps*, not three claims. |
| **Learner model** | Three separate proficiency channels per skill — self-reported, assessed, and system-estimated — blended into one belief with a confidence score and an auditable evidence trail. |
| **Skill knowledge graph** | 38 skills in a validated DAG with prerequisites, difficulty, hour estimates and assessment topics. Stored in the database, not recalled by a model. |
| **Gap analysis** | Required skills (plus their transitive prerequisites) minus current ability, ranked by gap size × goal importance × downstream leverage × readiness. |
| **Adaptive assessment** | Difficulty walks up and down with performance. Produces a proficiency estimate, a hardest-level-passed ceiling, and per-topic strengths and weaknesses. |
| **Transparent recommendation** | Six weighted components (30/20/15/15/10/10) plus adjustments. Every score is returned to the UI and rendered as a breakdown. |
| **Roadmap generation** | Topological sort of the prerequisite graph, tie-broken by curricular stage → depth → gap priority, grouped into readable phases with resources, practice, a project, an assessment and a milestone. |
| **Adaptive loop** | Assessments, completions, feedback and assistant messages all update the model, regenerate the plan, diff it against the previous version, and store a revision with reasons. |
| **Explainability** | Every recommendation, phase and skill placement has a "why", generated from real data — gap sizes, prerequisite edges, importance weights. |
| **AI assistant** | Answers from the live profile and can request one validated plan change per message. |
| **Job-description mode** | Paste a posting → requirements mapped onto the skill graph → gap analysis → job-specific roadmap you can adopt as your goal. |

---

## Architecture

```
                        React + TypeScript (Vite, Tailwind)
                                      │  typed REST
┌─────────────────────────────────────┼──────────────────────────────────────┐
│  FastAPI                            ▼                                      │
│  ┌──────────────┐  ┌───────────────────────────────────────────────────┐   │
│  │ AI layer     │  │  Deterministic engines                            │   │
│  │              │  │                                                   │   │
│  │ extraction   │→ │  skill_graph    DAG ops, topo sort, blockers      │   │
│  │ jd_parser    │→ │  learner_model  3-channel proficiency blending    │   │
│  │ assistant    │  │  gap_analysis   requirements − ability = gaps     │   │
│  │ llm (cache,  │  │  recommender    weighted transparent scoring      │   │
│  │  fallback)   │  │  path_planner   phases, scheduling, diffing       │   │
│  │              │  │  assessment     adaptive difficulty + estimation  │   │
│  │              │  │  adaptation     the event → replan → revision loop│   │
│  │              │  │  explain        data-derived justifications       │   │
│  └──────────────┘  └───────────────────────────────────────────────────┘   │
│                                      │                                      │
│                          SQLAlchemy  ▼                                      │
│   catalog: skills · prerequisites · roles · resources · questions           │
│   learner: profile · skill beliefs · assessments · activities · paths ·     │
│            revisions · feedback · chat · job targets                        │
└─────────────────────────────────────────────────────────────────────────────┘
```

**The division of labour is deliberate.** The LLM handles what language models are
good at — reading messy human text and writing prose. Every decision that must be
correct, reproducible and explainable — ordering, ranking, scoring, scheduling —
is deterministic code over a curated database. That is why the whole product still
works with no API key at all.

---

## Accounts and sessions

The first screen is sign-up (with a log-in switch), sharing the landing page's
layout and copy so it reads as part of the product. After authenticating you
land on the onboarding page; a returning account skips straight to its
dashboard.

**Passwords** are hashed with PBKDF2-HMAC-SHA256 (240k iterations, 16-byte
per-user salt) from the standard library - no bcrypt/passlib dependency for a
prototype. The password itself is never stored, logged or returned.

**Sessions** are bearer tokens sent as `Authorization: Bearer <token>`. Only the
token's SHA-256 digest is persisted, so a leaked `auth_sessions` table cannot be
replayed. Tokens expire after 14 days and expired rows are deleted on sight.

**Isolation is enforced, not decorative.** Every learner route resolves through
a dependency that checks ownership, and the routes keyed by assessment id carry
their own check. Another account's learner returns **404, not 403** - a 403
would confirm the id exists, which is enough to enumerate other people's
profiles.

Two details worth knowing:

- **Login failures are indistinguishable.** A wrong password and an unknown
  name return the same status, the same message, and do the same amount of
  work (a dummy hash is verified when the user does not exist), so the endpoint
  cannot be used to discover which names are registered.
- **Sessions survive a reload but are re-validated.** The token is kept in
  `localStorage`; on boot the app calls `/api/auth/me` before rendering, and any
  401 anywhere in the app signs the user out rather than showing a broken screen.

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/auth/signup` | Create an account and open a session |
| `POST` | `/api/auth/login` | Open a session; returns the account's existing profile id |
| `GET` | `/api/auth/me` | Validate the current token |
| `POST` | `/api/auth/logout` | End this session |
| `POST` | `/api/auth/logout-everywhere` | End every session for the account |

> **Scope note:** this is prototype-grade auth. It has no email verification,
> password reset, rate limiting on login attempts, or refresh-token rotation -
> all of which a production deployment would need.

---

## How the intelligence works

### 1. Learner model — three channels, one belief

Each skill tracks `self_reported`, `assessed` and a completion signal separately,
then blends them (`engine/learner_model.py`):

- Self-reports are discounted by 12% — people overestimate.
- Once an assessment exists it carries 75% of the weight.
- Completed resources contribute `coverage × 22` points, capped at 55.
- **Prerequisite implication:** credible ability in a skill implies a floor of 70%
  of that value in its prerequisites. Say you know RAG and the system infers you
  must have some embeddings knowledge — without you listing it.
- Every change appends to an evidence trail, surfaced in the UI as "How we know".

### 2. Gap analysis — priority, not just difference

```
priority = (gap / target) × importance × (1 + 0.12 × unlocked_skills) × readiness_factor
```

Requirements are expanded through the prerequisite closure first, so a roadmap can
never ask you to start Transformers before you have trained a neural network.

### 3. Recommendation — a transparent 100-point score

| Component | Weight | Meaning |
|---|---|---|
| Skill gap relevance | 30 | resource coverage × how much of the skill is missing |
| Goal relevance | 20 | importance of that skill for the target role |
| Prerequisite fit | 15 | how ready the learner is to start it now |
| Difficulty fit | 15 | Gaussian around the level that suits current proficiency |
| Format preference | 10 | matches stated learning preferences |
| Time fit | 10 | fits inside the weekly study budget |

Plus adjustments for editorial quality, continuity, low ratings, and remediation.
The full breakdown is returned to the client and rendered under "Why this?".

### 4. Sequencing — why the roadmap reads like a curriculum

Ordering precedence, strongest first:

1. **Prerequisite constraints** (enforced by the topological sort itself)
2. **Curricular stage** — Programming → Mathematics → Data → Practice → ML → Deep
   Learning → NLP → Generative AI → Deployment
3. **Prerequisite depth** — foundations before things built on them
4. **Gap priority** — only as a tie-break

Contiguous runs are then grouped into phases and merged down to a digestible
number. Merging adjacent groups can never break ordering, so the result is always
valid.

### 5. The adaptive loop

```
event → update learner model → recompute gaps → regenerate path
      → diff vs previous version → store revision with reasons
```

A poor assessment does four things: lowers the measured proficiency, flags the
weak sub-topics, **inserts targeted revision material at the front of the phase**,
and softens unverified claims about skills that depend on it (fail backpropagation
and your unassessed CNN self-report is reduced, with the reason recorded).

If regeneration produces a structurally identical plan, **no revision is written**.
The system never fabricates a change just because an event fired.

---

## AI integration

`backend/app/ai/llm.py` supports **Groq** (primary) and **Google Gemini** (fallback). Both expose
an OpenAI-compatible `/chat/completions` endpoint, so a single ~400-line HTTP
client covers both and switching providers is one environment variable. No
vendor SDK is required - `httpx` is the only dependency.

Five rules govern the layer:

1. **The app must work without an API key.** Every call site has a
   deterministic fallback; the client returns `None` on any failure rather than
   raising, so callers simply take that path.
2. **Structured output only.** Extraction declares a JSON schema and the result
   is validated with Pydantic before anything downstream sees it. Providers
   differ in JSON-Schema coverage, so requests degrade down a ladder -
   `json_schema` -> `json_object` -> schema-in-prompt - and the strategy that
   works is remembered for the process.
3. **Reasoning is dialled down.** Current Groq and Gemini models think before
   answering. Measured on live `gemini-3.6-flash`, `reasoning_effort: low` cut a
   structured extraction from **6.2s / 191 tokens to 2.7s / 32 tokens**. Those
   hidden tokens are also billed against `max_tokens`, so the client adds
   headroom automatically - without it a request for a short answer returns
   *nothing* (`finish_reason: length`, empty content).
4. **Failure is cheap.** A real per-request timeout, bounded retries, an overall
   deadline, and a circuit breaker: after two consecutive provider failures the
   client stops calling out for 60 seconds and serves the deterministic path
   instantly. Without it, a rate-limited key made every request wait ~33s for
   the same failure.
5. **Never claim more than is true.** The app performs one live round-trip at
   startup; the UI shows "AI-assisted" only when a call has actually succeeded,
   and switches to "AI paused - using rules" while the breaker is open.

| Task | With an API key | Without |
|---|---|---|
| Profile extraction | Semantic mapping, grounded by passing the real skill/role vocabulary (names *and* aliases) into the prompt | Clause-level keyword extraction with negation scoping and qualifier attachment |
| Onboarding replies | Model-written, from the extracted summary | Templated from the same structured data |
| Job description parsing | Reads implied skills ("ship LLM features" -> RAG, APIs, Docker) | Word-boundary alias matching, weighted by section heading |
| Assistant | Answers from injected JSON context, proposes one validated action | Intent rules + answers composed from the learner's real data |
| Ranking, sequencing, scoring, scheduling | **Deterministic** | **Deterministic** |

### Verifying your setup

Model ids change between provider releases, and a wrong one fails silently.
Run the check before demoing:

```bash
cd backend && .venv/Scripts/python -m app.ai.check
```

It resolves your configuration, lists the model ids your key can actually
reach, then runs a real text call and a real structured extraction, reporting
latency and the strategy that worked.

## Setup

**Requirements:** Python 3.10+, Node 18+.

### Backend

```bash
cd backend
python -m venv .venv
```

```bash
.venv/Scripts/python -m pip install -r requirements.txt
```

(macOS/Linux: `.venv/bin/python -m pip install -r requirements.txt`)

```bash
.venv/Scripts/python -m uvicorn app.main:app --reload --port 8000
```

The database is created and the catalog seeded automatically on first start.
API docs: <http://127.0.0.1:8000/docs>

### Frontend

```bash
cd frontend && npm install && npm run dev
```

Open <http://localhost:5173>. The dev server proxies `/api` to port 8000.

### Docker Deployment (Recommended for Production)

Run the entire application (React Frontend + FastAPI Backend) in a single container:

```bash
# Option A: Using Docker Compose
docker compose up --build
```

```bash
# Option B: Direct Docker Build & Run
docker build -t learnpath .
docker run -p 8000:8000 --env-file .env learnpath
```

Open <http://localhost:8000>. Both the React web application and `/api` are served seamlessly.

### Running with AI enabled (optional)

```bash
cp .env.example .env
```

Add your key as `GROQ_API_KEY` or `GEMINI_API_KEY` and restart the backend.
Everything works without one.

---

## Environment variables

All optional — the defaults run the full product.

| Variable | Default | Purpose |
|---|---|---|
| `GROQ_API_KEY` | *(empty)* | Groq key (primary) - [console.groq.com/keys](https://console.groq.com/keys). |
| `GEMINI_API_KEY` | *(empty)* | Google Gemini key (fallback) - [aistudio.google.com/apikey](https://aistudio.google.com/apikey). |
| `DATABASE_URL` | `sqlite:///backend/learnpath.db` | Any SQLAlchemy URL, e.g. `postgresql+psycopg://user:pass@localhost/learnpath`. |
| `CORS_ORIGINS` | `http://localhost:5173,...` | Comma-separated allowed origins. |
| `AUTH_PBKDF2_ITERATIONS` | `240000` | Password hashing work factor. Raise for production hardware. |
| `AUTH_SESSION_DAYS` | `14` | How long a session stays valid. |
| `LOG_LEVEL` | `INFO` | `DEBUG` / `INFO` / `WARNING` / `ERROR`. |

No secret is ever hardcoded, logged, or sent to the browser.

---

## Database

SQLite by default so the project runs with zero infrastructure; WAL mode and
foreign keys are enabled so concurrent request threads are safe. Point
`DATABASE_URL` at PostgreSQL and nothing else changes — all models use portable
column types.

**Catalog tables** (seeded, idempotent — editing the source files and restarting
updates them in place without touching learner data):

`skills` · `skill_prerequisites` · `skill_relations` · `roles` · `role_skills` ·
`resources` · `resource_skills` · `questions`

**Account tables:**

`users` · `auth_sessions`

**Learner tables** (each row owned by a user):

`learners` · `learner_skills` · `assessments` · `assessment_answers` ·
`activities` · `learning_paths` · `path_revisions` · `feedback_events` ·
`chat_messages` · `job_targets`

Reseed manually with:

```bash
cd backend && .venv/Scripts/python -m app.seed.seed
```

### Content provenance

Resources are tagged so the UI can be honest about what they are:

- **`curated_public`** — real, externally published material with a working URL
  (fast.ai, Karpathy's Zero to Hero, the Hugging Face NLP course, 3Blue1Brown,
  Kaggle Learn, PyTorch and FastAPI docs, CS231n, CS224n, and similar).
- **`platform`** — practice drills and projects authored inside LearnPath. These
  have no external link and are completed in the app.

139 assessment items are authored for this platform and tagged by skill, topic
and difficulty.

---

## Project layout

```
backend/
  app/
    main.py            FastAPI app, middleware, error handlers, lifespan
    config.py          Typed settings from environment
    database.py        Engine, session, SQLite pragmas
    models.py          SQLAlchemy models (catalog + learner state)
    schemas.py         Pydantic request/response contracts
    api/               Route modules: onboarding, learners, assessments,
                       assistant, jobs, meta
    engine/            Deterministic intelligence (see architecture above)
    ai/                LLM client, extraction, JD parsing, assistant
    seed/              Skill graph, roles, resources, question bank, seeder
  tests/               End-to-end test of the full demo scenario
frontend/
  src/
    api/               Typed client + response types mirroring the backend
    components/        UI primitives, skill meter, resource card, assessment
    pages/             Onboarding, Dashboard, Roadmap, Skills, Assistant, Jobs
    state/             Active learner + cross-screen adaptation signal
```

---

## API reference

Interactive docs at `/docs`. Main endpoints:

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/meta` | Service info, AI mode, catalog counts, roles |
| `POST` | `/api/onboarding/message` | Extract a draft profile from the transcript |
| `POST` | `/api/onboarding/complete` | Create the learner and generate the first roadmap |
| `POST` | `/api/onboarding/demo` | Create the canonical demo learner in one call |
| `GET` | `/api/learners/{id}` | Profile with all three proficiency channels |
| `GET` | `/api/learners/{id}/gaps` | Full gap report with priorities and blockers |
| `GET` | `/api/learners/{id}/path` | Active roadmap, skipped skills, next action |
| `GET` | `/api/learners/{id}/path/revisions` | Adaptation history with reasons |
| `GET` | `/api/learners/{id}/dashboard` | Everything the dashboard needs, in one call |
| `GET` | `/api/learners/{id}/recommendations` | Ranked resources with score breakdowns |
| `GET` | `/api/learners/{id}/explain/{skill_id}` | "Why this skill, now?" |
| `POST` | `/api/learners/{id}/activities` | Start / complete / rate a resource |
| `POST` | `/api/learners/{id}/feedback` | already_known, too_easy, too_hard, availability, goal change |
| `POST` | `/api/learners/{id}/assessments` | Start an adaptive assessment |
| `POST` | `/api/assessments/{id}/answer` | Answer; returns the next question or the result + adaptation |
| `POST` | `/api/learners/{id}/chat` | Assistant message; may return an applied plan change |
| `POST` | `/api/learners/{id}/jobs` | Analyse a job description |
| `POST` | `/api/learners/{id}/jobs/{job_id}/adopt` | Retarget the roadmap at that job |

---

## Demo script

Roughly four minutes, all of it real behaviour.

1. **Onboarding** — paste:
   > *"I want to become an AI engineer. I know Python well and basic machine
   > learning but I haven't worked with deep learning, LLMs, RAG or deployment.
   > I can spend 8 hours per week."*

   Watch the profile panel fill in live. Note that the four negated items are
   recorded as **gaps**, and that "well" and "basic" produce different proficiency
   estimates for Python and ML. *(Or click **Load demo profile** to skip ahead.)*

2. **Dashboard** — goal coverage, next best action with its reasoning, and the
   pace needed to hit the stated deadline.

3. **Skills & gaps** — open any skill for its evidence trail. Statistics has a
   value nobody typed: it was inferred from the prerequisite graph.

4. **Roadmap** — 12 prerequisite-ordered phases. Expand phase one for the
   resources and their score breakdowns under "Why this?".

5. **Assessment** — start the phase assessment and answer badly. The result shows
   measured proficiency, weak sub-topics, and the roadmap updating: revision
   material inserted at the front of the phase, version bumped, reasons listed.

6. **Assistant** — *"I already know CNNs."* The plan is rebuilt and CNN moves to
   "Not teaching you these again". Then *"I only have 4 hours this week"* to
   reschedule.

7. **Roadmap → Changes** — the full audit trail of every adaptation and its trigger.

8. **Job match** — click **Use sample**, analyse, and see the posting mapped onto
   the graph with evidence quotes, honest reporting of what the catalog does not
   cover (Kubernetes, Terraform), and a job-specific roadmap. **Use this as my
   goal** retargets the entire product.

---

## Testing

```bash
cd backend && .venv/Scripts/python -m pytest -q
```

16 end-to-end tests run the complete workflow against a throwaway database **with
the LLM disabled**, proving the deterministic path satisfies every acceptance
criterion — including that the roadmap never violates a prerequisite edge, that
every recommendation carries an explanation, that a poor assessment inserts
revision, and that "I already know this" shortens the plan.

Frontend:

```bash
cd frontend && npm run typecheck && npm run build
```

---

## Design decisions

**Synchronous route handlers.** FastAPI runs `def` handlers in a worker thread
pool, so a slow LLM call blocks one worker rather than the event loop, and
SQLAlchemy's synchronous session stays correct. This keeps the data layer simple
without sacrificing responsiveness.

**SQLite over PostgreSQL by default.** The spec allows either. Zero-infrastructure
startup matters more for a prototype than a database server, and switching is a
one-line environment change.

**No chart library.** The dashboard needs a progress ring, proficiency bars and a
phase timeline. All three are ~40 lines of SVG and CSS; a charting dependency
would add weight and take away control. Total frontend bundle: ~77 kB gzipped.

**The graph is data, not prompt.** Prerequisite ordering is an editorial decision
that must be stable and auditable. Asking a model to re-derive it per request
would make the same learner get different plans on different days.

**Honest UI.** Provenance badges distinguish real external resources from platform
activities; the AI mode is always visible; job-description terms the catalog
cannot teach are reported rather than quietly dropped; and the system says when a
number came from a self-report rather than a measurement.

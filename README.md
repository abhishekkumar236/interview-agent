# ai-agent: mock interview coach

FastAPI backend and Next.js web app (`web/`, see [web/README.md](web/README.md)) for a mock-interview coach for any field. See [docs/plan.md](docs/plan.md) for the
milestones, [docs/decisions.md](docs/decisions.md) for why things are built the way they are, and
`docs/m<N>-walkthrough.md` to read the code bottom-up.

## Run it locally

Needs Docker and [uv](https://docs.astral.sh/uv/).

```bash
docker compose up -d --wait     # Postgres 18 + pgvector on 127.0.0.1:5433, Redis on 127.0.0.1:6381
uv run alembic upgrade head     # create/upgrade the tables in the dev database
uv run ai-agent                 # API on http://127.0.0.1:3001, docs at /docs
uv run ai-agent-worker          # in a second terminal: processes uploaded documents
```

`.env` holds every setting (see `src/ai_agent/core/config.py`). Use `127.0.0.1` rather than
`localhost` in the URLs: on Windows `localhost` tries IPv6 first and the containers listen on IPv4 only.

## Checks

```bash
uv run pytest                          # needs the containers running; uses ai_agent_test + Redis db 1
uv run mypy src tests migrations       # strict
uv run ruff check && uv run ruff format --check
uv run alembic check                   # models and migrations match
```

## Try the API

In `/docs`: `POST /v1/auth/register` → `POST /v1/auth/login` → press **Authorize** and paste
the `access_token` → `PUT /v1/profile` → `GET /v1/me`.

Documents (worker running): `POST /v1/documents` (a PDF/DOCX resume, `kind=resume`) →
`GET /v1/documents/{id}` until `status` is `ready` → `GET /v1/documents/{id}/search?q=leadership`.

Interview (both documents ready): `POST /v1/interviews` → `POST /v1/interviews/{id}/continue` (streams the first
question) → `POST /v1/interviews/{id}/answers` with `{"question_number": 1, "answer": "..."}` (streams the evaluation
and the next question) → … → `GET /v1/interviews/{id}` for the transcript. Swagger shows streamed responses only at
the end; `curl -N` shows them live.

## Layout

```
src/ai_agent/
  core/       config, errors, JSON logging, rate limiter, file storage
  db/         SQLAlchemy base + connection pool
  llm/        LLMProvider + Embedder ports, OpenAI-compatible adapters (Gemini, Groq, Ollama)
  agent/      Tool, Toolbox and the Agent loop (streamed text or validated JSON)
  api/        shared dependencies, error handlers, health routes
  modules/    one folder per feature: router -> service -> repository -> models
    auth/       register, login, refresh, logout, /v1/me
    profiles/   GET/PUT /v1/profile
    documents/  upload, parse, chunk, embed (worker + Postgres job queue), search, delete
    interviews/ the mock interview: plan, ask, evaluate, summarise (streamed)
    account/    DELETE /v1/me (erase everything)
  worker.py   the background worker process
migrations/   Alembic, one table per migration
tests/        real Postgres + Redis (test stores), fakes for the LLM and embeddings
data/files/   uploaded files (git-ignored)
```

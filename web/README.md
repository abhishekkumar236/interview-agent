# web: Interview Coach frontend

Next.js 16 (App Router) + TypeScript + Tailwind CSS 4 + shadcn/ui (Radix). It talks to the FastAPI
backend through its own server ("backend for frontend"): the browser never sees a token.
How it works, bottom-up: [../docs/web-walkthrough.md](../docs/web-walkthrough.md).

## Run it

Needs the backend running (see the repo README): Postgres + Redis, the API on port 3001, the worker.

```bash
cp .env.example .env.local     # API_BASE_URL=http://127.0.0.1:3001
npm install
npm run dev                    # http://localhost:3000
```

## Scripts

| Command                           | What it does                                                            |
| --------------------------------- | ----------------------------------------------------------------------- |
| `npm run dev`                     | Dev server with hot reload                                              |
| `npm run build` / `npm start`     | Production build / serve it                                             |
| `npm run typecheck`               | `tsc --noEmit` (strict)                                                 |
| `npm run lint`                    | ESLint (Next.js rules)                                                  |
| `npm run format` / `format:check` | Prettier, with Tailwind class sorting                                   |
| `npm test`                        | Vitest unit tests (SSE parser, errors, token refresh, WAV encoding)     |
| `npm run e2e`                     | Playwright end-to-end tests (see below)                                 |
| `npm run api:types`               | Regenerates `src/lib/api/schema.d.ts` from the backend's OpenAPI schema |

## End-to-end tests

They run against the real stack. In the repo root, first:

```bash
docker compose up -d --wait
AUTH_RATE_LIMIT_PER_MINUTE=60 uv run uvicorn ai_agent.main:create_app --factory --host 127.0.0.1 --port 3001
uv run ai-agent-worker
```

(The higher sign-in limit: locally every test signs in from the same IP.) Then `npm run e2e`:
Playwright builds this app, serves it on port 3100, creates a test user and deletes it at the end.

- The interview tests fake the interview endpoints (deterministic, no model calls).
- The voice tests use Chrome's fake microphone, which plays `e2e/fixtures/spoken-answer.wav` (a spoken answer
  made with the Windows speech engine). The browser's voice is replaced by a recorder, so the tests can check what
  was spoken.
- `REAL_LLM=1 npx playwright test e2e/real-interview.spec.ts` runs one interview with the real model
  and saves screenshots to `test-results/screens`.

## Layout

```
src/
  app/                    routes only: pages are thin and render a feature
    (auth)/               sign in, register (static pages)
    (app)/                the signed-in app, inside the AppShell
    api/auth/*            sign in / register / sign out: tokens -> httpOnly cookies
    api/v1/[...path]      the proxy to the API (adds the token, refreshes, streams)
  proxy.ts                redirects by "has a session cookie" before pages render
  features/<name>/        api.ts (queries + mutations), components/, hooks
  components/             app shell, shared pieces; components/ui = shadcn (our code now)
  lib/                    API client, errors, SSE reader, formatting; lib/server = server only
e2e/                      Playwright tests and the fake interview server
```

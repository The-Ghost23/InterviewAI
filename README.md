# InterviewAI — Days 1–14

A mock-interview application with local AI feedback and optional browser voice built with React, TypeScript, Vite, Tailwind CSS, FastAPI, and Ollama Qwen3 4B.

Project location: `/Users/dipyamanbhowmick/Desktop/Personal/Projects/InterviewAI`

## What works

- Interview setup with role, topic, difficulty, and 3, 5, or 10 planned questions.
- Start interview opens a room with a generated first question, selected settings, session ID, and current-question indicator.
- Typed answers receive AI feedback with validated response structure and score ranges for technical accuracy, completeness, clarity, and reasoning.
- Next question preserves session settings and sends previously asked questions to the model to discourage repeats.
- The final answer completes the session with an overall score, category averages, practice suggestions, and expandable question/answer/feedback reviews.
- Refresh reopens the current question, submitted answers, feedback, or completed summary using the session ID in the URL; Back to setup retains your settings.
- Independent backend health and model readiness indicators.
- Create an interview and generate its first question through React → FastAPI → Ollama.
- Supabase-backed interviews persist across restarts. Without DATABASE_URL, temporary memory mode retains up to 100 sessions for four hours and clears them on restart; the app labels this mode explicitly.
- Clear loading states, validation, model failures, and retry controls.
- Backend tests for input validation, CORS, unavailable models, and malformed/truncated model responses.

Day 3 supports the full typed flow: start → answer → feedback → next question → final summary. Optional browser dictation and question read-aloud are available in Day 5. User accounts and database persistence are later milestones. Scores are AI coaching estimates, not validated assessments; feedback can still be imperfect and a small Day 4 reference benchmark exists, but broad scoring consistency is not validated.

## Start the app

Use three Terminal tabs. Stop each process with Control+C when finished.

**Terminal 1 — Ollama**

```bash
ollama serve
```

This starts the local AI service on `127.0.0.1:11434`. If it says the address is already in use, Ollama may already be running. Check `curl http://127.0.0.1:11434/api/tags` before starting another instance.

Download the model once, in a separate Terminal tab:

```bash
ollama pull qwen3:4b
```

The model is approximately 2.5 GB and is stored in `~/.ollama/models`, outside this repository. It runs locally after downloading. The API disables thinking for short questions, limits context to 4,096 tokens, requests validated JSON output and caps question output at 256 tokens and evaluation output at 1,000 tokens, and lets Ollama unload the model after five idle minutes. This is a conservative starting configuration for the 16 GB Mac M5; it is not a full performance benchmark.

**Terminal 2 — Python backend**

```bash
cd /Users/dipyamanbhowmick/Desktop/Personal/Projects/InterviewAI/backend
uv sync --locked
uv run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

`uv sync --locked` installs the versions recorded in `uv.lock` into the project’s `.venv`. The project uses Python 3.14 (`.python-version`); `uv` can obtain it if needed. `uvicorn` serves the API; `--reload` reloads it when Python files change.

Optional settings: copy `.env.example` to `.env` in `backend/` and adjust `OLLAMA_BASE_URL` or `OLLAMA_MODEL`. Defaults already work without this file. Restart the backend after changing settings.

**Terminal 3 — React frontend**

```bash
cd /Users/dipyamanbhowmick/Desktop/Personal/Projects/InterviewAI/frontend
npm ci
npm run dev
```

`npm ci` installs the versions in `package-lock.json`. `npm run dev` serves React on `http://127.0.0.1:5173`. Open that URL and click **Check connection**, choose your interview settings, then **Start interview**. The room displays **Question 1 of 5** (or your selected count). Type an answer and choose **Submit answer** to receive feedback. Choose **Next question** after reviewing it. The final submitted answer opens the summary. Refresh to restore submitted progress, or use **Back to setup** to start another interview. Unsubmitted text is not saved across refresh.

Vite forwards `/api` requests to FastAPI on port 8000. For interview API requests, the browser talks to Vite and FastAPI calls Ollama. Optional browser speech recognition may contact the browser vendor’s speech service separately. No AI API keys are needed. Both app servers bind to your Mac’s loopback interface. They are not published online.

## API

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Backend liveness; stays OK if Ollama is offline |
| GET | `/api/ai/status` | `ready`, `missing`, or `unavailable` for the configured model |
| POST | `/api/interview/question` | Day 1 standalone question endpoint (retained) |
| POST | `/api/interviews` | Create a session and generate its first question; returns 201 |
| GET | `/api/interviews/{session_id}` | Retrieve current question, status, history, feedback, and summary |
| POST | `/api/interviews/{session_id}/answers` | Evaluate and save the current answer |
| POST | `/api/interviews/{session_id}/next` | Generate the next question after feedback |

API explorer: `http://127.0.0.1:8000/docs`

Example request:

```bash
curl http://127.0.0.1:8000/api/interviews \
  -H 'Content-Type: application/json' \
  -d '{"role":"Software Engineer","topic":"Data Structures","difficulty":"Beginner","question_count":5}'
```

The create response includes `id`, `created_at`, `role`, `topic`, `difficulty`, `question_count`, `question_number`, `question`, and `model`, plus `status`, `history`, and `summary`. Open the room at `http://127.0.0.1:5173/#session/ID`, replacing ID with that response’s `id`.

The API accepts an integer `question_count` between 1 and 10; the UI offers 3, 5, and 10. Missing or expired session IDs return 404; malformed UUIDs return 422. Sessions are scoped to one backend process; keep a single worker during this milestone.

Accepted difficulties: `Beginner`, `Intermediate`, `Advanced`. Roles and topics must be 2–100 characters after trimming. Failures return 422 for invalid input, 503 for an unavailable model service, or 502 for an incomplete model response. Requests to Ollama time out after 120 seconds. Out-of-order, conflicting, or concurrent session actions return 409; missing sessions return 404.

## Verification commands

From `backend/`:

```bash
uv run --locked pytest -q
```

From `frontend/`:

```bash
npm run build
```

The backend tests mock model calls, so they can run offline. Test actual model inference with the page or the example request above. The frontend build checks TypeScript and creates `dist/`; production hosting will need an API routing configuration because the Vite development proxy does not ship with `dist/`.

## Folder guide

```text
InterviewAI/
├── frontend/              React, Vite, Tailwind, npm lockfile
│   ├── src/App.tsx        Setup and session URL handling
│   ├── src/InterviewRoom.tsx  Answers, feedback, next question, and summary
│   ├── src/types.ts       Shared frontend data types
│   ├── src/api.ts         API requests and timeouts
│   └── vite.config.ts     Tailwind plugin and local API proxy
├── backend/
│   ├── app/main.py        Routes and input validation
│   ├── app/main_types.py  Shared request/response validation
│   ├── app/sessions.py    Temporary session models and bounded store
│   ├── app/provider.py    Structured question generation and answer evaluation
│   ├── app/evaluation.py  Feedback validation and score calculation
│   ├── app/config.py      Environment settings
│   ├── tests/            API, session, validation, and model failure tests
│   └── uv.lock            Pinned Python dependencies
└── README.md
```

## References

- [Tailwind with Vite](https://tailwindcss.com/docs/installation/using-vite)
- [Vite guide](https://vite.dev/guide/)
- [FastAPI testing](https://fastapi.tiangolo.com/tutorial/testing/)
- [Ollama chat API](https://docs.ollama.com/api/chat)
- [Qwen3 4B model](https://ollama.com/library/qwen3:4b)

## Day 2 verification

See Day 2 verification (local file: `docs/day2-verification.md`; excluded from Git) for checks and browser screenshots. Day 1’s original verification remains in `docs/day1-verification.md`.

## Day 3 answer and progression API

Submit an answer with the number of the question currently displayed:

```json
{"question_number": 1, "answer": "A stack follows last-in, first-out order..."}
```

Send this body to `POST /api/interviews/ID/answers`. Answers are trimmed and must contain 2–4,000 characters. The backend stores the answer only after complete, valid feedback is returned. The model receives the question, answer, role, topic, and difficulty as data.

Feedback includes four integer ratings (0–10), strengths, missing concepts, suggestions, and `score`, the equal-weight mean of the four ratings rounded to one decimal. The model does not choose that overall score.

After feedback, send `{"question_number": 1}` to `POST /api/interviews/ID/next`. The backend refuses to skip unanswered questions. Repeating an identical answer submission or the same next-question request returns the saved result instead of advancing twice. Another in-flight session action returns 409. Failed model requests leave the saved state unchanged, allowing retries. If the browser times out after the server saved a result, refresh to retrieve it.

Session states: `awaiting_answer` → `feedback` → `awaiting_answer`; the final answer goes directly to `completed`. The summary is computed from saved feedback, with the average of per-question scores, per-category averages, and up to five deduplicated practice suggestions. All question/answer/feedback records remain available in `history`. In Supabase mode they persist across restarts; only the optional temporary-memory mode expires or clears them.

Day 3 verification (local file: `docs/day3-verification.md`; excluded from Git) records automated tests and real local-model browser checks. Startup commands are unchanged; no new dependencies are required.

Known quality limit: the Day 3 local-model smoke test produced an incorrect MySQL NULL-handling suggestion and some suggestions that repeated concepts already in the answer. These are recorded in the verification report. Schema validation does not verify factual correctness. Evaluate coaching quality on a curated reference set before treating the ratings as dependable.

## Day 4 feedback-quality checks

The evaluator now uses the measured `day4-v2` prompt and a fixed evaluation seed (42). Startup commands and the interface are unchanged. Question generation remains unseeded.

On 12 authored beginner examples, score-band agreement improved from 9/12 to 11/12; complete answers receiving no missing-concept claims improved from 1/4 to 4/4. The revised prompt met all six score bands on the held-out-topic check. A second seed also met 11/12 bands. These are small-sample regression measurements, not validated grading accuracy. One brief indexing answer is still over-scored, and some suggestions are redundant or too broad.

Read the full Day 4 comparison and limitations (local file: `docs/day4-quality-report.md`; excluded from Git), [reference cases and methods](backend/quality/README.md), and saved raw feedback under `backend/quality/results/`.

To run a new local quality check from `backend/` (Ollama must be running):

```bash
uv run --locked python -m quality.run --variant candidate --split all --seed 42 --output quality/results/my-check.json
```

Results are saved after every answer and matching runs can resume. Use a new output filename for a fresh run. These model measurements are separate from the offline regression tests.

## Day 5 — Record and transcribe on the server

The original browser speech-recognition experiment has been replaced. Visitors do **not** download a speech model, enable Brave on-device speech, or depend on the browser vendor's recognition service.

1. Open the app, start an interview, and click **Record answer**. Allow microphone access if prompted.
2. Speak your answer in English, keeping this tab visible. The recording timer stays active until you stop or the three-minute limit is reached.
3. Click **Stop and transcribe**. The microphone turns off and the audio is sent to InterviewAI's backend for transcription. At three minutes this happens automatically.
4. Review and edit the resulting text, then click **Submit answer** to request evaluation. Transcription does not automatically submit an answer for scoring.

Typed answers and **Read question aloud** remain available. A failed transcription retains the browser's in-memory clip for **Retry transcription**. Beginning a new recording replaces that clip. Leaving the question or hiding the tab cancels an unfinished capture. Transcripts append to existing text and respect the 4,000-character answer limit. Recognition can mishear technical terms, so review before submitting.

### Backend setup (already completed on this Mac)

The Python dependencies now include `faster-whisper`, which uses PyAV and CTranslate2. The server runs the English `base.en` Whisper model with CPU int8 inference. On this Mac its model directory occupies approximately 141 MiB. This installation is on the backend host, not in each visitor's browser.

For a new developer machine or backend host, run once from `backend/`:

```bash
uv sync --locked
uv run --locked python -m app.setup_speech
```

The weights are stored in `backend/.models/whisper-base.en/`, ignored by Git. Override `SPEECH_MODEL_DIR` in `backend/.env` if needed. Runtime inference uses local files only; a missing model produces a server-unavailable message instead of downloading during a visitor request. The existing three startup commands are unchanged on this Mac.

### Audio API and privacy

- `GET /api/speech/status`: reports readiness and the 180-second recording limit.
- `POST /api/speech/transcribe`: accepts raw audio bytes with an `audio/*` content type (or `application/octet-stream`). It returns `text` and `duration_seconds`.
- The server caps uploads at 15 MiB and decoded audio at 180 seconds. It rejects empty, invalid, video-containing, or unintelligible uploads. A busy transcription worker returns a retryable 503.
- Audio is uploaded only to the app's backend. The raw body and decoded samples are processed in memory; no audio recording is persisted by application code. The app does not send it to a third-party speech API. The one-time model download fetches model files only.
- On a future hosted deployment, visitors' audio will go to that hosted backend. Server compute/model storage and a suitable request timeout must be provisioned there; this local setup is not an online deployment.

Browser capture requires localhost or HTTPS and microphone permission. The browser selects a supported recording format; WebM/Opus and MP4/AAC were exercised through the local API.

From `frontend/`, run `npm test` and `npm run build`. From `backend/`, run `uv run --locked pytest -q`. See server transcription verification (local file: `docs/day5-server-transcription.md`; excluded from Git) for test results and the remaining real-microphone check.


## Day 6 — Supabase PostgreSQL and interview history

Backend storage uses a private PostgreSQL schema named `interviewai`. The browser never receives the database connection string. The backend connects with the database owner role. Day 7 adds Supabase Auth and explicit ownership checks to every interview read and write; the private schema is not exposed through the Data API. Deployment hardening is still a separate milestone.

### Connection and migration

1. In Supabase, open **Connect**. A Direct connection is suitable for this persistent FastAPI server if its endpoint is reachable. Use Session pooler on port 5432 if the direct endpoint is not reachable from the network.
2. Put the URI in `backend/.env` as `DATABASE_URL="..."`. Replace the password placeholder completely; do not keep its surrounding square brackets unless they are real password characters. Percent-encode reserved password characters such as `@`, `#`, `/`, and `?`. The `.env` file remains ignored by Git.
3. From `backend/`, run:

```bash
uv sync --locked
uv run --locked alembic upgrade head
```

This creates `interviewai.interviews` and `interviewai.interview_turns`, plus an Alembic version table. It enables row-level security and revokes public schema/table access. It does not change Supabase's Auth or Storage schemas or expose the app schema through the Data API. The owner connection can access its own tables; there are no browser/public read policies.

4. Restart FastAPI after changing `.env`. Check `/api/storage/status`; a working configured connection reports `backend: supabase`, `persistent: true`, `ready: true`.

A configured but failing database does not silently fall back to memory. With no DATABASE_URL, the existing temporary-memory mode remains available and is identified in the UI.

### Saved interview behavior

Use **History** in the header to see the newest interviews, ten per page. **Resume interview** reopens an unfinished question/feedback state. **View report** reopens a completed interview. Completed reports are calculated from the stored answer/feedback history. Supabase interviews do not expire after four hours and are not deleted when the backend restarts. Earlier in-memory interviews cannot be recovered after a restart.

An interview row stores settings, the current question, status, timestamps, and a revision number. Evaluated turns are separate rows with question, answer, and validated feedback JSONB. Saving a transition and its new turn is one database transaction. Revision checks reject stale updates with 409 rather than overwriting newer progress. Local in-flight guards avoid duplicate work within one backend process; concurrent workers may still perform redundant model inference before the revision check rejects a stale save.

History responses contain summaries and scores, not answer text. Full answers remain available when reopening a specific interview. All database access runs off the FastAPI event loop.

### Tests

```bash
cd backend
uv run --locked pytest -q
# Explicit, reversible PostgreSQL test against the configured project:
RUN_SUPABASE_TESTS=1 uv run --locked pytest -q tests/test_storage.py
```

The opt-in test creates one synthetic interview, saves its completed feedback, disposes/recreates the connection pool, verifies restored data and revision conflicts, checks RLS flags, then removes only its own test row. It does not delete existing interviews.

To review migration SQL without connecting:

```bash
uv run --locked alembic upgrade head --sql
```

The migration files and application source belong in Git. Real `.env` files, local notes, screenshots, model weights, and recordings remain ignored.

## Day 7 — Google and email authentication

The sign-in screen offers Google or email/password, account creation with a display username, confirmation-email handling, password reset, and sign-out. Passwords are managed by Supabase Auth; InterviewAI does not store passwords in its interview tables. The display username is profile metadata, not a unique login identifier.

### Local configuration

Copy `frontend/.env.example` to `frontend/.env` if needed, then fill:

```dotenv
VITE_SUPABASE_URL=https://YOUR_PROJECT_REF.supabase.co
VITE_SUPABASE_PUBLISHABLE_KEY=YOUR_PUBLIC_PUBLISHABLE_KEY
```

In `backend/.env`, keep the existing `DATABASE_URL` and add the same public configuration:

```dotenv
SUPABASE_URL=https://YOUR_PROJECT_REF.supabase.co
SUPABASE_PUBLISHABLE_KEY=YOUR_PUBLIC_PUBLISHABLE_KEY
```

A legacy anon key is also accepted. Never place a service-role key, secret API key, database URL, or Google client secret in the frontend. Both real `.env` files are ignored by Git; only empty example templates are committed.

Install and migrate, then restart the development servers:

```bash
cd backend
uv sync --locked
uv run --locked alembic upgrade head
uv run --locked uvicorn app.main:app --reload
```

In another terminal:

```bash
cd frontend
npm ci
npm run dev
```

Ollama must also be running for question generation. Authentication itself uses Supabase and does not require Ollama.

### Provider configuration

1. In Supabase Authentication, enable the Email provider. Retain email confirmation for signup. Configure SMTP when moving beyond development delivery limits.
2. Under URL Configuration, use `http://127.0.0.1:5173/` for the local Site URL and allow both `http://127.0.0.1:5173/` and `http://localhost:5173/` as redirect URLs. Start signup and finish confirmation in the same browser/origin for the PKCE verifier.
3. In Google Cloud, configure Google Auth Platform branding, audience and OAuth consent. If the app is in testing, add your Google account as a test user.
4. Create an OAuth client of type **Web application**. Add the Supabase Google provider callback URL (`https://YOUR_PROJECT_REF.supabase.co/auth/v1/callback`) as an Authorized redirect URI. Copy the exact callback displayed in Supabase.
5. In Supabase Authentication → Sign In / Providers → Google, enable Google and save the client ID and client secret. Keep the client secret in the provider dashboard, never in frontend source or chat.
6. Open the app, test email signup/confirmation/login and sign-out, then Google sign-in. These real account flows require the account holder to complete the authentication prompts.

Google setup reference: https://supabase.com/docs/guides/auth/social-sign-in/auth-google

### Ownership and API behavior

The frontend uses the official Supabase SDK with PKCE, persisted sessions and automatic token refresh. It sends the access token in an Authorization bearer header. The backend verifies each protected request with the configured project's Supabase Auth user endpoint, obtains the verified user ID, and scopes storage operations to that ID. It does not trust client-provided owner IDs or decode unsigned claims. Anonymous or expired sessions receive 401; unavailable or missing authentication configuration fails closed.

Interview creation, history, session retrieval, answer submission, next-question generation, standalone question generation, and speech transcription require authentication. Health/readiness endpoints remain public. Another user's interview returns the same 404 as a missing interview. New sessions receive ownership on the server. Database updates check both owner and revision. RLS policies additionally describe per-user access for the authenticated role; the owner-role backend still enforces explicit filters because owner connections bypass RLS. No new public schema grants were added.

The additive ownership migration preserves existing interviews with NULL owner IDs. Those legacy interviews are hidden from all signed-in accounts; they are not assigned to the first person who signs in. They can be deliberately migrated to a verified account later.

### Verification

```bash
cd backend
uv run --locked pytest -q
RUN_SUPABASE_TESTS=1 uv run --locked pytest -q tests/test_storage.py
```

```bash
cd frontend
npm test
npm run build
```

Backend tests cover missing/invalid tokens, unavailable auth, server-assigned owners, cross-user reads/writes, private legacy rows and live PostgreSQL isolation. Frontend tests cover private-content gating, Google redirect parameters, rejected password login, signup confirmation and recovery/sign-out state transitions. Mocked UI tests do not replace a real Google consent or confirmation-email round trip.

## Day 8 — free deployment with Gemini

Current target: **Vercel Hobby frontend → Render Free FastAPI → Gemini free-tier API**, with Supabase Free for Auth/PostgreSQL. Qwen GPU hosting is not required. Docker is not required. Your Mac can be off after deployment. These are quota-limited free plans, not unlimited production capacity. Keep the Gemini project on the Free tier with paid billing disabled; the application cannot inspect your Google billing status or guarantee zero cost if you enable billing yourself.

### Gemini setup

Create a key in Google AI Studio using a project with free-tier access. Paste it privately into `backend/.env` for testing and into Render's environment settings for hosting:

```dotenv
AI_PROVIDER=gemini
SPEECH_PROVIDER=gemini
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_API_KEY=YOUR_PRIVATE_KEY
```

The initial model is Gemini 3.5 Flash-Lite, currently listed with free text/audio input and output. Model availability and quotas depend on the project and can change; verify access in AI Studio. New projects should not assume access to the older 2.5 models. There is no automatic fallback to a paid model or Runpod, and no automatic generation retry when quota is exceeded. Keep keys out of chat and GitHub.

Questions and feedback use Gemini's JSON-schema response format and the existing application validation. Audio is recorded in the browser, bounded to 15 MB on upload, decoded and checked against the three-minute limit, normalized to mono WAV, and sent to Gemini for a transcript. No local Whisper inference or browser speech-model download is required in hosted mode. You can edit the transcript before sending your answer. Transcription and evaluation are separate API calls and share the project's quota.

Google's free-tier terms allow prompts, responses and uploaded content to be used to improve its products. The application displays a processing disclosure when Gemini is active. Do not use sensitive personal information in a public demo.

Official references:
- Pricing/free eligibility: https://ai.google.dev/gemini-api/docs/pricing#gemini-3.5-flash-lite
- Audio: https://ai.google.dev/gemini-api/docs/audio
- Structured outputs: https://ai.google.dev/gemini-api/docs/structured-output

### 1. Apply database migrations from your Mac

Render Free does not support the paid pre-deploy command. Apply migrations to the same Supabase database before deploying:

```bash
cd backend
uv sync --locked
uv run --locked alembic upgrade head
```

If already at head, the command makes no schema changes. It does not delete or automatically assign legacy interview rows.

### 2. Create the Render Free backend

Connect the GitHub repository and use repository-root `render.yaml`, or manually create a Web Service with:

```text
Runtime: Python 3
Root Directory: backend
Instance type: Free
Build Command: uv sync --locked --no-dev --python 3.12
Start Command: .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port $PORT
Health Check Path: /api/health
PYTHON_VERSION: 3.12.16
UV_VERSION: 0.13.7
```

No model download or Whisper preparation command belongs in this cloud build. `faster-whisper` is an optional/local development dependency and is excluded by `--no-dev` without extras. The cloud keeps only bounded audio decoding dependencies; inference runs remotely. Start with one backend instance. Render Free's CPU/memory and ephemeral filesystem still impose limits, so verify real audio uploads and memory after deployment. The service sleeps after inactivity, which causes a cold-start delay.

Use `backend/.env.production.example` as the environment checklist. Set `APP_ENV=production`, Gemini text/speech, the private API key, Supabase database/auth values and explicit HTTPS `CORS_ORIGINS`. Production startup rejects local-only storage/inference configuration. Choose a Supabase direct or Session pooler endpoint reachable from Render and use SSL. Real credentials belong in Render environment settings, not the Blueprint.

Render Free reference: https://render.com/docs/free
Native Python/uv: https://render.com/docs/python-version and https://render.com/docs/uv-version

### 3. Create the Vercel Hobby frontend

Import the GitHub repository and set Root Directory to `frontend`. `frontend/vercel.json` builds Vite with `npm run build`, serves `dist`, and sets basic response headers while permitting microphone capture. The app uses hash routes; no SPA rewrite is required.

Set these public build-time variables:

```dotenv
VITE_SUPABASE_URL=https://YOUR_PROJECT_REF.supabase.co
VITE_SUPABASE_PUBLISHABLE_KEY=YOUR_PUBLIC_KEY
VITE_API_BASE_URL=https://YOUR_BACKEND.onrender.com
```

Use the backend origin without `/api`; the client appends paths. Requests go directly to Render, including bearer authentication and audio uploads. Never put GEMINI_API_KEY, DATABASE_URL or Google client secrets in Vercel frontend variables. Vercel Hobby is intended for personal/non-commercial projects; remain within its free limits.

On Render, set `CORS_ORIGINS` to a JSON array of exact HTTPS frontend origins without trailing slashes, e.g. `["https://YOUR_APP.vercel.app"]`. Add a custom domain explicitly if using one; do not allow every preview domain. Redeploy Render after env changes. Redeploy Vercel after `VITE_` changes because those values are substituted at build time.

### 4. Update production authentication URLs

In Supabase Auth URL Configuration, set Site URL to the production frontend and allow its exact root redirect URL. Keep local URLs for development. Add the production origin to the Google client's JavaScript origins if using that configuration. Google's authorized redirect URI stays the Supabase `/auth/v1/callback` URL. Sign in through Google and through confirmed email/password after deploying.

### 5. Verify the deployed app

Check API health, persistent database readiness, and Gemini model metadata readiness. Metadata readiness verifies model access but does not prove generation quota remains. Speech status in Gemini mode confirms a configured key, not a completed transcription. Then:

- Start an interview and submit an answer; check ratings and suggestions.
- Reopen the report after a backend restart and check another account cannot access it.
- Record a short answer, verify the transcript, edit it and submit it.
- Check quota errors preserve your typed answer/progress, and observe cold-start delays.
- Monitor free-tier usage; do not enable paid services or billing to bypass quota exhaustion.

Publishing source alone does not deploy anything. Cloud account setup, secret configuration and live smoke checks are still required.

### Local development remains available

The default local configuration remains Ollama plus Whisper:

```dotenv
AI_PROVIDER=ollama
SPEECH_PROVIDER=local
```

`uv sync --locked` includes local speech tooling in the development dependency group. For a production-style local install that still needs Whisper, explicitly install `uv sync --locked --no-dev --extra local-speech`. The optional `scripts/prepare_speech.py` helper is for local Whisper preparation only and is not used by Render. A blank frontend `VITE_API_BASE_URL` uses the existing Vite proxy.

## Day 9 — progress and targeted practice

Open **Progress** in the header to see counts, average coaching scores, per-dimension ratings, a recent-session chart, and topic averages. Only completed interviews contribute scores. In-progress answers count toward submitted-answer totals, but do not contribute incomplete scores. Each completed interview has equal weight, matching report score rounding; a zero is a real score, while absent scores show a dash.

The view uses at most the newest 200 interviews belonging to the authenticated user. When older interviews exist, a notice explains the limit. The chart shows at most ten completed sessions in start-date order and links to their reports. Expand its dates/scores list for a text alternative. Temporary-memory mode is labelled and has the existing expiration limits.

The suggested topic is the lowest average topic in this view, with sample size shown. **Set up focused practice** fills a three-question setup using the latest role/difficulty for that topic; review or adjust it before starting. The button does not invoke Gemini or create a session. The lowest coaching dimension is suggested as something to pay attention to; it does not change the generation prompt or claim a diagnosed weakness.

A comparison appears only with six completed sessions matching the most recent completed session's role, topic, difficulty and saved model. It compares the recent three with the preceding three, ordered by start date. Different questions and AI variability still affect scores. These are descriptive coaching estimates, not a validated assessment or evidence of a change in ability.

`GET /api/progress` requires a verified account and scopes all reads to its owner ID. PostgreSQL reads a bounded set of numeric ratings without retrieving answer text or feedback prose. The dashboard performs no model inference and needs no migration or extra paid service. Gemini 3.5 Flash-Lite and all model settings remain unchanged.

Validation covers empty/unfinished histories, valid zero scores, equal interview weighting, bounded windows, matched comparison groups, cross-user access, unauthenticated rejection, database failures, live Supabase parity with reports, and focused-practice navigation without automatic creation. Run the existing backend/frontend test and build commands before publishing. Deploy the backend first, then the frontend, so the new progress endpoint is available. No new cloud environment variables are needed.


## Day 10 — usage budgets and reliable recovery

Model requests have application limits of 6 attempts per UTC minute per account, 60 per UTC day per account, and 100 per UTC day across the app. Override these defaults with `AI_REQUESTS_PER_MINUTE`, `AI_REQUESTS_PER_DAY`, and `AI_GLOBAL_REQUESTS_PER_DAY` in the backend environment (see the environment templates for exact names). Failed provider attempts count, while ordinary reads and confirmed cached answer/next-question replays do not. Provider quotas can be lower; application limits do not guarantee provider capacity or replace keeping paid billing disabled.

The setup panel shows your remaining personal allowance. A quota response supplies a retry delay and temporarily disables submission. Requests are never automatically replayed. Slow requests show a server wake-up notice. After an uncertain answer or next-question failure, **Check saved progress** reads the saved session before you decide whether to try again.

Typed answers are saved in tab-local session storage, separated by account, interview and question. They survive refresh in that tab and clear after confirmed submission or sign-out. If browser storage is blocked, the answer remains only in memory. Audio recordings do not survive refresh. Drafts are accessible to application code on this origin, so avoid sensitive information.

Migration `0003_usage_budgets` adds private request counters with Row Level Security and no public API grants. PostgreSQL updates the budgets in one transaction, sharing limits across backend workers and restarts. Temporary-memory mode resets with the process. The authenticated `GET /api/usage` endpoint returns only the current account's personal counters.

Before deploying the backend, run:

```sh
cd backend
uv run --locked alembic upgrade head
```

The migration has already been applied to the configured development Supabase database; running it again is safe. If production uses a different database, apply it there using that database's private configuration. Deploy Render first, then Vercel. No new paid service, frontend secrets, or model change is required.


## Day 11 — resume and job-based practice

In interview setup, optionally paste resume text (4,000 characters), a job description (3,000 characters), or both. You can extract a text-based PDF resume up to 2 MB and 3 pages. Extraction does not invoke Gemini or create an interview; review and edit the text, remove contact details, and confirm the checkbox before starting. Any edit clears that confirmation. Ordinary topic practice still works without these fields. Unsaved context is kept in component memory only and clears on refresh or sign-out.

PDF extraction happens in an isolated subprocess with a 10-second wall timeout, a CPU limit and, on Linux production, memory limits. One PDF per backend process is parsed at a time. Password-protected, malformed, oversized, scanned/empty or overlong-page documents offer a paste-text fallback. Extracted text above 4,000 characters is explicitly truncated for editing. PDF extraction uses one application request attempt; invalid type/size/signature checks do not. Text-based PDFs do not use OCR or any model call. Images use the Gemini extraction flow below. Text extraction can reorder columns: always check the preview. See [pypdf extraction limitations](https://pypdf.readthedocs.io/en/latest/user/extract-text.html).

PDF bytes are handled in memory and discarded. Only the reviewed text sent when starting an interview is saved to the existing private owner-scoped interview record, then supplied to first questions, follow-up questions and feedback. It is not automatically anonymized. In Gemini mode the text is sent to Google under the existing free-tier data-use terms. Prompt instructions treat document contents as untrusted reference data; feedback still grades the actual question rather than resume claims or unrelated job requirements. Personalization is AI-generated and may be imperfect.

Migration `0004_interview_context` adds two bounded text columns with empty defaults so old interviews continue to work. It uses the existing private schema, RLS and ownership checks. The migration is already applied to the configured Supabase database. For a different database, configure its private `DATABASE_URL` and run `uv run --locked alembic upgrade head` from `backend` before deployment. Deploy Render before Vercel. No new environment variables or model changes are needed. The locked install includes pypdf for PDFs and Pillow for image validation.

Validation: PDF extraction and truncation; encrypted/scanned/malformed/oversized/page-limit rejection; authenticated extraction without model calls; context limits and null-byte rejection before inference; context propagation to every turn; prompt data boundaries; cross-account denial; live Supabase context round-trip and restart; frontend review reset, extraction preview and failure preservation. Test the backend on Python 3.12 as used by Render in addition to local Python 3.14.


### Resume screenshots and photos

The same resume input accepts PNG, JPEG/JPG and WebP images up to 2 MB and 16 megapixels. After selecting an image, **Extract image with Gemini** is an explicit separate step: this sends the image to Google before the extracted text can be reviewed. Crop out personal contact details first; free-tier data-use terms apply. Cancel selection to retain existing pasted text without transmitting the image. HEIC, SVG, GIF and animated images are unsupported; export photos as JPEG or PNG.

The backend validates/decode-checks actual image contents in a bounded subprocess, applies orientation, fits to 2,400 pixels, and re-encodes to JPEG without original metadata. The processed image is sent inline using the existing backend `GEMINI_API_KEY` and `GEMINI_MODEL`; no model change, Files API upload, extra cloud service or database migration is required. This also works during local Ollama text practice when the Gemini key is configured. Without that key, paste text or use a text-based PDF. See [Gemini image inputs](https://ai.google.dev/gemini-api/docs/image-understanding).

Images are not saved by this app. OCR is model-generated and may contain omissions or reading-order errors: review the editable text and confirm it before starting. At most 4,000 characters enter resume context, with a truncation notice. One image extraction uses one existing application request attempt, including provider failures; invalid image format/size/dimensions are rejected before the model call. Quota responses use the existing cooldown. Existing text is retained on failure. Tests use synthetic image bytes and mocked Gemini replies, including metadata removal, format validation, dimensions, errors, truncation and consent; no real resume images or keys are committed.


## Day 12 — adaptive follow-up questions

After an answer is evaluated, **Next question** now uses the latest saved answer and coaching feedback. When there is a useful answer to build on, alternate steps probe a gap, ask for clearer reasoning, request a beginner-friendly example, or explore a trade-off at higher difficulty. An admission such as “I don’t know”, or accuracy/completeness of 3 or less, instead moves directly to a different concept. A fresh concept follows each follow-up slot so the session keeps breadth. Follow-ups are included in the selected question total: a three-question session still ends after three answers. A one-question session still completes immediately. The initial question and scoring/report calculations retain their existing behavior.

The server selects a follow-up intent with simple coaching heuristics: after first moving on from inability or accuracy/completeness of 3 or less, missing concepts, technical accuracy or completeness below 6 suggest clarification; otherwise clarity or reasoning below 6 suggests explanation; otherwise the chosen difficulty selects example versus trade-off. Even-numbered answered slots also request a new concept. For standard setup topics, the backend selects an unasked focus from a trusted topic list using saved questions, with session-specific ordering. Move-on requests omit the old answer and gap notes to avoid anchoring the model back to the failed concept. Responses that do not mention the selected focus are rejected without advancing; retries remain explicit. This improves concept diversity but cannot guarantee semantic uniqueness for every model output. This is coaching guidance, not a validated diagnosis of ability. Model-generated questions can vary. The prompt tells the model to check notes against the actual answer, avoid repeating covered points, and use neutral clarification when the evidence is unclear.

Only the latest answer (up to 1,600 characters, with truncation explicitly marked), four numeric ratings, and at most two short missing-concept/suggestion notes each are added to the question request. Earlier questions still support duplicate avoidance; reviewed resume/job context continues to be supplied. Candidate text and coaching notes are reference data, never prompt instructions. Exact repeats differing only in casing, punctuation or whitespace are rejected. Semantically similar wording cannot be ruled out completely.

There is no extra AI call, additional question slot, automatic submission/retry, new environment variable, model change or database migration. A next question uses the existing single request attempt. Cached successful retries still use none; failures preserve the answered question and feedback for an explicit retry. Ownership checks and revision conflict protection stay in effect. Follow-up guidance is reconstructed from saved history after a restart. Deploy the backend first, then the frontend when ready; this change uses the existing API response shape.

Validation covers intent selection, bounded context, untrusted prompt data, duplicate rejection, owner isolation, request accounting/idempotency, failure recovery, unchanged question totals, saved-history reconstruction and frontend next-action behavior. Test against Render's Python 3.12 in addition to local Python 3.14 before deploying.


## Day 13 — evidence-linked improvement plans

Completed reports include a plan built from saved feedback without an extra AI request. The owner-authenticated `GET /api/interviews/{id}/plan` endpoint returns up to three noted strengths and three practice priorities. Repeated notes are grouped case-insensitively with whitespace normalized. Frequent notes come first; ties use source-answer scores (lower for priorities, higher for strengths), then question order. This coaching heuristic is not a validated ranking of ability.

Priorities use missing-concept notes when available; otherwise the screen labels them as suggestions for extending practice rather than confirmed gaps. Each links to up to three source questions. **Review question** opens the saved question, answer and feedback. Steps ask you to verify the note, review the concept, explain an example and practise again. The app does not generate new factual explanations or invent evidence. Plans reconstruct from stored history after refresh/restart. Plan errors can be retried while the original report remains readable.

**Set up practice for priority** fills an editable three-question setup using the original role, topic and difficulty plus a practice focus up to 240 characters. It does not start an interview or copy resume/job text. Review the focus, then start normally. The first question targets the focus; Day 12 move-on guidance takes priority later so inability to answer does not trap you on that concept. Feedback still grades the actual question and answer rather than assuming the note is correct.

Progress lists up to ten recent focused sessions and their total within the existing latest-200-interview window, including unfinished work and valid zero scores. These records identify practice context; scores do not establish concept mastery or causal improvement. Existing topic averages and matched-session comparisons keep their existing interpretation.

Migration `0005_practice_focus` adds one bounded private text column, defaulting empty for old interviews. It has already been applied to the configured Supabase database. For another database, configure its private `DATABASE_URL` and run `uv run --locked alembic upgrade head` from `backend` before deploying. Deploy Render before Vercel. No new environment variables, model changes, paid services or quotas are required.

Validation covers completed-only access, account isolation, no model/quota use when reading plans, note grouping and limits, suggestion fallback, private-context exclusion, focus validation and prompt boundaries, live Supabase persistence and reconstructed plans, progress parity, evidence navigation, editable setup without auto-submission, error/retry states and navigation cancellation. Runtime checks include Render's Python 3.12.


## Day 14 — interview data controls

History now offers **Download all interviews PDF**, **Delete interview**, and **Clear saved history**. Individual deletion requires typing `DELETE`; clearing history requires `DELETE ALL`. Confirmations are tied to the selected interview and reset when the target changes. No mutation runs when opening or cancelling a confirmation. Success refreshes history and clears only the affected account/interview answer drafts in this browser tab. Failures retain drafts and show an error; uncertain network responses instruct you to refresh history before retrying. The client never automatically repeats a DELETE request.

These controls delete currently saved app interviews and their answers, feedback, reviewed resume/job text and derived plans. They do not delete your Supabase sign-in account, request counters, downloaded copies, other tabs' cached displays or data held by an AI provider. Close interviews in other tabs before deleting. An already-running request to create a new interview can finish after clearing saved history; the clear operation removes records present when it executes. Existing saved-interview updates cannot resurrect deleted records: PostgreSQL revision guards and memory-store existence checks reject late saves. Child answer rows use the existing cascading foreign key. No database migration is needed.

All operations require the existing verified account and apply an owner filter inside the store. Nonexistent and other-owner individual IDs both return `deleted: false`. Bulk deletion returns only the number deleted for that account. `DELETE /api/interviews/{id}` expects `{ "confirmation": "DELETE" }`; `DELETE /api/interviews` expects `{ "confirmation": "DELETE ALL" }`. CORS now permits DELETE for the existing allowed frontend origins. Memory-store operations use a reentrant lock so concurrent deletes, exports and saves cannot corrupt iteration or restore deleted records.

`GET /api/account/export?limit=25&cursor=...` returns bounded pages of at most 25 owner-scoped interviews using creation-time/UUID cursors, with `Cache-Control: no-store`. It includes incomplete and completed interviews, answers, feedback, summaries, practice focus and reviewed resume/job text; credentials, access tokens and database settings are excluded. The frontend collects all pages and saves one readable PDF only after the whole export succeeds. Cancellation, malformed responses or page failures do not save a partial file. Keep history unchanged while exporting; pages are consistent individually, not one transaction across the entire download. New interviews created after the export begins may not be included.

Exports are local browser downloads named `interviewai-data-YYYY-MM-DD.pdf`; keep them private. This filename pattern is ignored by Git in case an export is saved inside the repository. No model call or request allowance is used for deletion, export or reading plans/progress. There are no new environment variables, paid services or migrations. PDF exports use ReportLab on the backend and a lazily loaded pdf-lib module in the browser. Deploy Render first, then Vercel.

Validation covers explicit confirmation, verified sign-in, cross-owner protection, repeated deletion, quota preservation, complete paginated exports with tied timestamps, invalid cursors, real PostgreSQL cascade and cursor behavior using synthetic records, stale-save protection, target-specific browser confirmation, draft scoping, download cancellation/partial-failure handling and history refresh. Tests never delete real user history. Existing React lint advisories and the Vite bundle-size advisory are non-blocking; test and build failures must be resolved before publishing.


### Readable PDF download

History downloads a PDF rather than a raw JSON file. It contains interview settings, dates, practice focus, reviewed resume/job context, questions, answers, coaching scores, strengths, missing concepts, suggestions and completed-session improvement plans. Long answers flow across pages. The backend builds a PDF section for each authorized export page (`format=pdf`), then the browser combines all sections into one numbered PDF. No browser-print step, extra model call or server-stored export file is required.

Original interview data is attached inside the PDF as `interviewai-data.json` so exact text and structured records remain available in PDF readers with attachment support. Portable fonts support common Latin/Greek/Cyrillic text; unavailable glyphs are explicitly marked with Unicode identifiers rather than silently omitted, with original text retained in that attachment. Keep the PDF private because it includes saved resume and answer text. Both older JSON exports and PDF exports matching the generated filename are ignored by Git. Deploy the backend before the frontend so the PDF response field is available. The plain JSON API remains for internal transport/backwards compatibility; the user-facing download is PDF.


Each History entry also has **Download this interview PDF**. This selects only that owner-authorized interview via `session_id` on the export API, with a distinct filename and review title. It works for completed reports and in-progress sessions; incomplete sessions show submitted feedback and the current unanswered question. No new model call occurs. The all-history PDF download remains available. Selected downloads validate that the returned record matches the selection, support cancellation, and prevent concurrent history changes in the same view.


## Day 16 — release performance and regression checks

The signed-in workspace, History, Progress and InterviewRoom are loaded on demand. Login keeps its styles without downloading the interview screens. Visible loading states and error boundaries handle unavailable screen modules; recovery is an explicit reload, with no automatic page reload or model-request retry. Previously saved browser-tab drafts and server interviews are retained. Changing routes resets the screen error boundary. Late session responses after navigation are ignored.

From `frontend`, run `npm run check:release` before publishing. This runs the frontend tests, production build, lint and a manifest-based bundle check. The initial JavaScript import graph must remain below 500 KB uncompressed and 150 KB gzip; individual JavaScript chunks must remain below 500 KB, and workspace/screens must remain dynamic imports. These are asset-size budgets, not measured loading-time promises. PDF code remains lazy-loaded. Build output and its manifest stay ignored by Git.

Release regression tests exercise lazy-screen loading/failure, starting an interview, submitting an answer, advancing, restoring a selected interview and its tab draft, ignoring late restoration, and selected/all-history PDF actions. These UI integration tests use synthetic sessions and mocked API/download boundaries; existing PDF tests verify actual PDF assembly separately. They do not verify a deployed Google login or real-device rendering.

After deployment, check on desktop and a phone: sign in with email and Google; start a short session; submit an answer and use the timer; navigate to History and resume; finish and inspect the report/Progress; download both selected and all-history PDFs and open them; sign out and verify private screens disappear. Confirm saved history after a refresh. No new environment variables, migrations, model changes or paid services are required for Day 16. Nothing needs changing in Render for this frontend-only release.


## Day 17 — question variety and consistent difficulty

Question planning reads only the authenticated owner’s latest 12 saved sessions, then uses up to 24 distinct questions from the same topic and difficulty. New-concept selection prefers concepts not yet asked in the current session, then concepts with fewer recent appearances, breaking ties by least-recent appearance and session UUID. New sessions receive a suggested first concept; this is prompt guidance rather than a guarantee of semantic novelty. Reviewed resume text, answers and coaching notes from other sessions are not added to the prompt. Clearing/deleting history removes those records from future planning; temporary-memory history is lost on restart.

At most six recent question texts are sent as untrusted avoidance references, keeping prompt growth bounded. Exact normalized repeats of those references are rejected with an explicit retry message, without saving a new question or automatically calling the model again. Genuine follow-ups and explicit practice focus may revisit prior concepts. Existing within-session repeat and move-on checks remain. The built-in eight topic catalogs provide concept balancing; custom topics retain general variation guidance without catalog-based selection. Concept recognition uses keyword prefixes with word boundaries to avoid collisions such as `sets` matching `reset`.

Difficulty anchors keep Beginner questions foundational and concrete, Intermediate questions practical and mechanism-based, and Advanced questions tied to constraints and justified trade-offs. Later questions deepen within the chosen level. Low accuracy/completeness or a short inability answer still moves on to a different concept, with the opening-depth guidance for that selected level. Coaching scores remain unchanged; this is interview guidance, not validated adaptive testing.

Planning uses saved history reads, no additional model inference, no automatic retries, no new tables, no migration and no environment/model changes. History lookup happens before consuming a model allowance. A failed generation still consumes its normal attempt. Cross-session variety is best effort: parallel new sessions may choose similar concepts, unavailable/deleted history cannot inform coverage, and semantic rephrasing cannot be perfectly detected with keyword rules.

Validation covers owner/topic/difficulty/session isolation, bounded history and prompt payloads, least-covered and least-recent selection, keyword collisions, explicit-focus priority, all three difficulty anchors, unknown topics, exact-repeat rejection without extra model calls, history failure without consuming allowance, and stable move-on guidance for an unchanged session/history. Deploy the backend on Render before the frontend on Vercel.

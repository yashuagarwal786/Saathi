# Scheme Saathi

Scheme Saathi helps people explore public-benefit schemes through a simple, multilingual conversation. It records only facts a person states, evaluates structured rules with deterministic three-valued logic (`ELIGIBLE`, `NOT_ELIGIBLE`, `UNKNOWN`), shows official source links, asks a targeted next question and groups document preparation steps. A final decision always belongs to the relevant government department.

## Run locally on Windows

Requirements: Node.js 22+, Python 3.11+, and PowerShell.

1. Open this project folder in PowerShell.
2. Install the app's dependencies:

   ```powershell
   python -m pip install -r backend/requirements.txt
   npm ci
   npm run typecheck
   ```

3. Start the app:

   ```powershell
   ./start-local.ps1
   ```

Open <http://localhost:5173/>. The API is at <http://localhost:8000/> and its interactive API page is at <http://localhost:8000/docs>.

## Free public hosting with a free web address

This repository is prepared for Railway's free plan. Railway can give the app a public `*.up.railway.app` address and a persistent volume for SQLite, so you do not need to buy a domain or create a separate database. The free plan currently includes $5 of monthly usage credit, no credit card requirement, and up to 0.5 GB of volume storage. Free services sleep after a few minutes of inactivity and wake when someone visits; if usage reaches the monthly allowance, they pause until the next billing cycle. Check Railway's [current Free plan details](https://docs.railway.com/pricing/free-plan) before deploying.

The app is already in the GitHub repository at <https://github.com/yashuagarwal786/Saathi>.

1. Sign in to Railway with GitHub and create a new project from the `yashuagarwal786/Saathi` repository.
2. Wait for the first build and deployment to finish. Railway detects the root `Dockerfile`. Set the health check path to `/api/health` in the service's Deploy settings.
3. In the service's Volumes settings, add a volume mounted at `/data`. The container stores SQLite at `/data/saathi.sqlite3`.
4. (Optional) In the service's Variables settings, add `OPENAI_API_KEY` from your OpenAI API dashboard and `OPENAI_MODEL=gpt-6.3-astra`. Keep the key in Railway's secret variables; never commit it. The chat remains rules based when no key is set. Each person must separately opt in before their recent messages are sent to the configured AI provider.
5. In the service's Networking settings, choose **Generate Domain**. Open the resulting `*.up.railway.app` link; Railway provides HTTPS for the generated address.

Railway deploys the `main` branch when new commits are pushed. The Docker Compose setup below remains available for local use or a VPS.

### VPS alternative

The `docker-compose.yml` file runs the website, API, Caddy HTTPS proxy, and a persistent SQLite volume on one Linux VPS. This option needs a VPS, a domain pointed at its public IPv4 address, Docker Engine, and ports 22, 80, and 443 open in the provider firewall. On the VPS, clone the repository, create `.env` with `SAATHI_DOMAIN=yourdomain.com`, then run `docker compose up --build -d`. Keep regular backups of the `saathi-data` volume. `docker compose down` keeps that data; `docker compose down -v` deletes it.

## Run with Docker on your own computer

Install Docker Desktop and start it first. From this project folder, run:

```powershell
docker compose up --build -d
```

Open <http://localhost/>. The frontend and API share the same website address, and SQLite is stored in the `saathi-data` volume. Check status with `docker compose ps`, read logs with `docker compose logs -f`, and stop with `docker compose down`. The named database volume is retained when you stop the app. For this local Compose setup, `.env` should contain `SAATHI_DOMAIN=:80` so the site opens over local HTTP.

## Working features

- Eight seed scheme records, with official source links and rule citations where an official rule excerpt has been reviewed.
- Deterministic rule evaluation and missing-field tracking; no LLM is used to decide eligibility.
- Optional explicit-consent AI replies with three read-only tools (scheme search, deterministic eligibility lookup and document checklist); redacts common identifiers and safely falls back to rules based chat if the model is unavailable. AI use is capped at 30 responses per session in a rolling 24-hour period.
- Per-scheme source review labels and a clear AI data-sharing choice; model calls never submit applications or alter a profile.
- Draft rules stay `UNKNOWN` until each criterion has a recent reviewed citation. Benefit figures and document lists need their own claim-specific citations and remain hidden until reviewed.
- New chat messages have common email, phone, ID, and long-number patterns redacted before persistence. Existing stored messages are not rewritten automatically.
- Quote-backed, explicitly stated profile facts; simple Hindi/English intake and a greedy question chosen from missing criteria.
- Source-linked responses, an agent trace, and a grouped document preparation guide.
- Local SQLite session and reminder storage. Creating a simulated reminder requires consent and verifies it by reading it back.
- SHA-256 hash-chained audit records with an API endpoint to verify the chain.
- Browser speech input and speech output when supported, three-dimensional artwork, responsive layouts, scroll transitions, reduced-motion support and a saved dark theme.

## API

- `GET /api/health`, `GET /api/schemes`
- `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/logout`
- `POST /api/session`, `GET /api/session/{id}/state`, `POST /api/session/{id}/message`
- `POST /api/session/{id}/profile`, `POST /api/session/{id}/consent`, `POST /api/session/{id}/reminders`
- `GET /api/audit/{id}`, `GET /api/audit/verify/{id}`
- `DELETE /api/session/{id}`

## Current limits

Scheme rules and source excerpts are seed data, not a live verification service. Unknown fields remain `UNKNOWN`; a reported match or a seed-rule pass is not a government decision. The sample directory is not exhaustive. Voice depends on the browser’s Web Speech API. Reminders are stored in SQLite for demonstration and do not send notifications. Application packs, live portal integrations, password recovery, email verification and production audit immutability are not included. Username accounts isolate each person’s saved conversation; passwords are stored as salted hashes and browser sessions use HTTP-only cookies. If AI is enabled, recent chat history is sent only after that person opts in; the provider's data handling and API billing apply. This remains a demonstration using seed scheme data, so avoid sensitive real-citizen information.

## Technology

React, TypeScript, Vite, Tailwind CSS, Three.js / React Three Fiber, Framer Motion, FastAPI, Pydantic and SQLite. Optional OpenAI Responses API tool calling is isolated in `backend/app/assistant.py`. Eligibility evaluation and next-question selection remain in `backend/app/engine.py`; the model cannot override them. The small curated dataset uses lexical retrieval; a vector database or agent framework would add overhead before source coverage grows.

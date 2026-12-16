# Saathi implementation gap analysis

## Existing project

- **Frontend:** React 19 + TypeScript, built with Vite. The chat, trace panel, source cards, plan view, account dialog, consent controls, and speech input/output live in `src/App.tsx`; styles are in `src/styles.css` and `src/dark-mode.css`.
- **Backend:** Python FastAPI in `backend/app/main.py`. Existing routes cover health, schemes, account login/register/logout, per-account sessions, messages, profile consent, reminders, and audit verification.
- **Storage:** SQLite via direct `sqlite3` connections. The root Dockerfile serves the frontend and API together; Railway persistence depends on mounting a volume at `/data`.
- **Deployment:** Dockerfile builds the Vite app and Python API into one service. Docker Compose also describes a web/API/Caddy arrangement for local/VPS use. The existing Railway plan is a single root Docker service, not a frontend + API + PostgreSQL stack.
- **Conversation:** A custom deterministic orchestrator extracts explicit facts, searches the eight-record JSON catalogue lexically, evaluates the rules engine, and selects a missing-field question. The optional OpenAI Responses API assistant has read-only scheme, evaluation, and checklist tools, with explicit consent and a rules-based fallback.

## Brief coverage

| Area | Already present | Remaining gap |
|---|---|---|
| Eligibility | Three-valued deterministic rule engine | No counterfactual explanations; rules with incomplete evidence must stay `UNKNOWN` |
| Sources | Citation URLs, excerpts, review flags, verification dates | No live source fetching, hash comparison, stale/conflict detection, or claim-level render guard |
| Retrieval | Small lexical search over eight curated records | No maintained source corpus or need yet for a vector database |
| Orchestration | Custom Python flow with trace and bounded read-only AI tools | No LangGraph/checkpointer or server-sent event streaming |
| Planning | Groups document names from matching schemes | No prerequisites DAG, evidence-backed time/cost estimates, or baseline comparison |
| Privacy and consent | Account isolation, explicit AI/profile/reminder consent, audit hash chain | New messages now redact common identifiers before persistence; old stored messages are not retroactively rewritten |
| Persistence | SQLite on a Railway volume | No PostgreSQL/SQLAlchemy migration or portable database URL |
| Monitoring | Structured assistant logs, audit verification, response mode and tool count | No dedicated trace table or human-labelled evaluation set |
| Frontend | Existing responsive UI, theme toggle, chat trace, cards, plan, voice controls | Chat response is request/response rather than live SSE; voice transcript can be edited before sending |

## Integration choices

Keep the current React + FastAPI single-service Railway deployment. The existing repository and public deployment path are already organized around that setup. Keep the rules engine authoritative and use a small custom orchestrator: eight records do not justify LangGraph state persistence or Chroma indexing yet. Continue using SQLite on Railway's persistent volume for this hackathon deployment; plan PostgreSQL when multiple services or concurrent traffic make a migration worthwhile.

The code now labels rule data `VERIFIED` only when every rule field maps to a reviewed citation with a URL, quote, matching source span, and a verification date within 90 days. Other records are `DRAFT`; their rule-based eligibility result is `UNKNOWN` until a maintainer reviews the evidence. Benefit and document claims use separate evidence scopes and stay `DRAFT` until they have their own citation. The UI hides unreviewed amounts and checklists. No source is fetched automatically, and no new verification claim is made by this check.

## Open risks

- The official-source pages and excerpts still need a human review pass before draft records can be treated as verified.
- Existing user messages may include identifiers from before the new redaction behavior. This change only protects newly submitted messages; the authenticated `DELETE /api/session/{id}` endpoint removes a session and its messages.
- AI use requires a secret API key and explicit per-session consent. The model can fail; deterministic replies remain available.
- SQLite persistence requires Railway's `/data` volume. Without it, a container replacement may lose account data.
- Source freshness, evaluation metrics, counterfactuals, document dependencies, and simulated application tracking are not implemented.

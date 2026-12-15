# Scheme Saathi

Scheme Saathi helps people explore public-benefit schemes through a simple, multilingual conversation. It records only facts a person states, evaluates structured rules with deterministic three-valued logic (`ELIGIBLE`, `NOT_ELIGIBLE`, `UNKNOWN`), shows official source links, asks a targeted next question and groups document preparation steps. A final decision always belongs to the relevant government department.

## Run locally on Windows

Requirements: Node.js 22+, Python 3.11+, and PowerShell.

1. Open this project folder in PowerShell.
2. Install the app's dependencies:

   ```powershell
   python -m pip install -r backend/requirements.txt
   npm install
   ```

3. Start the app:

   ```powershell
   ./start-local.ps1
   ```

Open <http://localhost:5173/>. The API is at <http://localhost:8000/> and its interactive API page is at <http://localhost:8000/docs>.

## Put it on the internet (domain + backend + database)

The simplest way to run the existing setup is one small Linux VPS (a rented server) with Docker, plus a domain name. The Docker Compose file starts three parts together: the website, the API, and Caddy, which provides HTTPS. The SQLite database is kept in a persistent Docker volume. You do not need to create a separate database account.

You will need a VPS with a public IPv4 address, a domain name, and a GitHub account to transfer the project to the server. These services may cost money. Compare current prices before purchasing. You can first deploy using the VPS IP for a temporary check, but automatic HTTPS needs a domain pointed at the server.

### 1. Prepare the project on GitHub

Create a **private** GitHub repository, then upload this project folder to it. Do not upload `.env`, database files, or `node_modules`. The `.gitignore` file excludes those local files. If you are new to GitHub, use GitHub Desktop: sign in, choose **File → Add Local Repository**, select this project folder, then publish it as a private repository.

### 2. Create a Linux VPS

In your hosting provider's website, create an Ubuntu Linux server and copy its public IPv4 address. Keep the server login details private. In the provider's firewall settings, allow inbound ports **22 (SSH), 80 (HTTP), and 443 (HTTPS)**.

### 3. Point your domain at the server

At the company where you bought the domain, open DNS settings and add an **A** record: host/name `@`, value the VPS IPv4 address. If you want `www.yourdomain.com` too, add another A record with host/name `www` and the same IP. DNS changes can take some time to spread.

### 4. Start the app on the VPS

Connect to the VPS using SSH (Windows PowerShell has an `ssh` command). Replace the example address and domain with your own:

```powershell
ssh YOUR_SERVER_USER@YOUR_SERVER_IP
```

Install Docker Engine and the Docker Compose plugin by following Docker's official Ubuntu instructions. Then, on the VPS, clone your GitHub repository, enter its project folder, and create the domain setting:

```bash
git clone YOUR_PRIVATE_REPOSITORY_URL scheme-saathi
cd scheme-saathi
echo 'SAATHI_DOMAIN=yourdomain.com' > .env
docker compose up --build -d
```

For a **private** GitHub repository, GitHub may ask you to authenticate before cloning. If these commands feel unfamiliar, stop at this point and follow along one command at a time; do not paste the example values unchanged.

When the containers finish building, open `https://yourdomain.com`. To see whether they are running, use `docker compose ps`. To view startup logs, use `docker compose logs -f`; press Ctrl+C to leave the log view. To stop the app, use `docker compose down`. This keeps the database volume. Do not use `docker compose down -v`, because that deletes the database volume.

### 5. Update after changing the code

After you upload a new version to GitHub, connect to the VPS, go to the `scheme-saathi` folder, and run:

```bash
git pull
docker compose up --build -d
```

### Database backup

The live SQLite file is inside the `saathi-data` Docker volume on the server. Back it up regularly and keep a copy somewhere separate from the VPS. A server or volume failure without a backup can lose saved sessions and reminders.

## Run with Docker on your own computer

Install Docker Desktop and start it first. From this project folder, run:

```powershell
docker compose up --build -d
```

Open <http://localhost/>. The frontend and API share the same website address, and SQLite is stored in the `saathi-data` volume. Check status with `docker compose ps`, read logs with `docker compose logs -f`, and stop with `docker compose down`. The named database volume is retained when you stop the app.

## Working features

- Eight seed scheme records, with official source links and rule citations where an official rule excerpt has been reviewed.
- Deterministic rule evaluation and missing-field tracking; no LLM is used to decide eligibility.
- Quote-backed, explicitly stated profile facts; simple Hindi/English intake and a greedy question chosen from missing criteria.
- Source-linked responses, an agent trace, and a grouped document preparation guide.
- Local SQLite session and reminder storage. Creating a simulated reminder requires consent and verifies it by reading it back.
- SHA-256 hash-chained audit records with an API endpoint to verify the chain.
- Browser speech input and speech output when supported, three-dimensional artwork, responsive layouts and reduced-motion support.

## API

- `GET /api/health`, `GET /api/schemes`
- `POST /api/session`, `GET /api/session/{id}/state`, `POST /api/session/{id}/message`
- `POST /api/session/{id}/profile`, `POST /api/session/{id}/consent`, `POST /api/session/{id}/reminders`
- `GET /api/audit/{id}`, `GET /api/audit/verify/{id}`
- `DELETE /api/session/{id}`

## Current limits

Scheme rules and source excerpts are seed data, not a live verification service. Unknown fields remain `UNKNOWN`; a reported match or a seed-rule pass is not a government decision. The sample directory is not exhaustive. Voice depends on the browser’s Web Speech API. Reminders are stored in SQLite for demonstration and do not send notifications. Application packs, portal integrations, accounts and production audit immutability are not included. This MVP does not include user sign-in or access controls, so treat a public deployment as a demonstration and do not collect sensitive real-citizen information until those protections are added.

## Technology

React, TypeScript, Vite, Tailwind CSS, Three.js / React Three Fiber, Framer Motion, FastAPI, Pydantic and SQLite. Eligibility evaluation and question selection are implemented in `backend/app/engine.py`.

# PosterAI

PosterAI creates promotional PNGs from a typed or dictated brief. Open Workspace directly, optionally add and select a business, choose a format and reference image, then generate and download. Refreshing or closing the tab clears the brief, businesses and preview. Dashboard intentionally contains no history.

## Website preview

**Workspace** — Describe the poster, choose an aspect ratio and optionally add business details or a reference image.

![PosterAI workspace with the poster brief, voice input and format controls](docs/images/workspace.png)

**Poster generation** — Follow progress with the selected dimensions and elapsed time.

![PosterPilot creating a poster with a progress indicator](docs/images/generation.png)

## System Architecture

```mermaid
flowchart TD
  Brief("Poster brief") --> Ref("Reference image?")
  Ref -->|Yes| Vision("Cloudflare Qwen Vision")
  Ref -->|No| Text("Cloudflare GPT-OSS 120B")
  Vision -. Eligible failure .-> VisionBackup("Cerebras Vision")
  Vision --> Text
  VisionBackup --> Text
  Text -. Eligible failure .-> TextBackup("Cerebras GPT-OSS 120B")
  Text --> Image("Cloudflare FLUX.2 Klein 9B")
  TextBackup --> Image
  Image -. Eligible failure .-> ImageBackup("Second Cloudflare Account")
  Image --> Pillow("Pillow Processing")
  ImageBackup --> Pillow
  Pillow --> Output("PNG Preview and Download")
  classDef step fill:#03294a,stroke:#263e53,color:#97cfff,stroke-width:2px
  classDef decision fill:#00101e,stroke:#174466,color:#97cfff,stroke-dasharray:4 4,stroke-width:2px
  class Brief,Vision,VisionBackup,Text,TextBackup,Image,ImageBackup,Pillow,Output step
  class Ref decision
  linkStyle default stroke:#929292,stroke-width:2px
```

Solid arrows show the normal path. Dashed arrows show the single optional fallback for each eligible failure.

[Download PNG](docs/images/posterai-models-linkedin.png) · [Editable SVG](docs/images/posterai-models-linkedin.svg)


## Local Development Setup

Use Git, Python 3.12 with venv and pip, and Node.js 24 (the Docker version) or 26 with npm. Commands below use a Linux shell. The combined launcher also needs Bash 4.3+, curl, grep and util-linux (flock and setsid).

### 1. Clone and install

Run these commands in a new directory. Start each subsequent terminal at the repository root.

```sh
git clone https://github.com/MOHANK-07/poster-ai.git
cd poster-ai
cp .env.example .env
python3.12 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
(cd frontend && npm ci)
```

The Python requirements pin the backend dependencies. npm uses the committed lockfile. Fetching the repository, packages and optional test browser requires network access. Once installed, the local UI and API can start independently of Render. The public app needs no PostgreSQL, migrations, SMTP, persistent storage or AI keys to start.

### 2. Configure local access

Keep `FRONTEND_URL=http://localhost:3000` in the root `.env`. FastAPI reads this file directly. The launcher sets the browser API URL automatically. Manual Next.js startup defaults to `http://localhost:8000`. For a different backend port, copy `frontend/.env.example` to `frontend/.env.local` and adjust `NEXT_PUBLIC_API_URL` for manual startup. Compose reads its URL from the root file. Never put secrets in frontend variables.

**Real generation requires internet access and your own valid provider credentials.** For UI development and the mocked checks below, leave all keys blank. For live use, edit only the root `.env` and restart the backend.

- Set `CLOUDFLARE_ACCOUNT_ID` to your 32-character hexadecimal account ID and `CLOUDFLARE_API_TOKEN` to a token with Workers AI access for that account.
- Keep the template's Cloudflare base URL and model IDs for GPT-OSS 120B (text), Qwen3.8-27B (reference analysis) and FLUX.2 Klein 9B (artwork).
- Set `CLOUDFLARE_WORKERS_FREE_CONFIRMED=true` only after verifying Workers Free on every configured account.
- Optionally set both `CLOUDFLARE_FALLBACK_ACCOUNT_ID` and `CLOUDFLARE_FALLBACK_API_TOKEN` for a separate Workers Free account. Only supply `CEREBRAS_API_KEY` for a Free Trial without purchased credits or auto-recharge.

### 3. Start the app

Run `./start-posterai.sh` on Linux, or use the adjacent Start PosterAI desktop shortcut if your desktop supports trusted launchers. Keep the terminal open. Ctrl+C stops the stack. Use `./start-posterai.sh --check` for a temporary startup check on isolated ports.

Alternatively start the two processes separately in two terminals.

```sh
# Terminal 1
cd backend
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

```sh
# Terminal 2
cd frontend
npm run dev -- --webpack --hostname 127.0.0.1 --port 3000
```

Open [Workspace](http://localhost:3000) and [API health](http://localhost:8000/api/health). Run `./scripts/check-stack.sh` from the root to check both processes. Docker users can instead run `docker compose up --build` with Compose v2 after copying the environment template, skipping native dependency installs.

### Troubleshooting

- **Missing venv or npm** — install Python 3.12 with its venv package and a supported Node version. Recreate the environment and run npm ci inside frontend.
- **Address in use** — stop the conflicting service on 3000 or 8000. Use only one startup method at a time.
- **Origin rejected** — open localhost exactly as configured. Changing localhost to 127.0.0.1 changes the origin. Restart after editing environment files.
- **Health reports false configuration flags** — expected with blank keys. Check the account ID, token, confirmation flag and exact model IDs against the template. Health cannot test quota or permissions.

## HTTP contract and limits

- `GET /api/health` reports process health and configuration checks. It makes no model calls and cannot verify credentials, capacity or quota.
- `POST /api/generate` accepts JSON with instructions, format, width, height, optional business and optional reference. See `backend/app/main.py` for the schema. Reference and business logo are PNG, JPEG or WebP data URLs, each up to 5 MiB before and after sanitizing, single frame, at most 12 megapixels. Output is capped at 16 megapixels.
- Requests require the configured origin and `X-PosterAI: 1`. The single worker admits one job at a time and up to six starts per minute across all visitors. Busy requests return 429. The response is a no-store PNG attachment or a sanitized JSON error. A timed-out provider operation may finish in the worker before the slot is released.

## Test and deploy

Run these checks from the root after setup. Stop the dev server before building. The stateless suite mocks provider calls and exercises LangGraph and Pillow with and without a reference.

```sh
(cd backend && .venv/bin/python -m pytest -q tests/test_stateless.py)
(cd frontend && NEXT_PUBLIC_API_URL=/ npm run build && npm run typecheck)
```

For browser tests, install Chromium with `(cd frontend && npx playwright install chromium)` or export `CHROMIUM_PATH` pointing to a compatible local Chrome executable in terminal 3. On minimal Linux systems, Playwright may also require system libraries via `npx playwright install-deps chromium` in frontend.

```sh
# Terminal 1, after building
(cd frontend && NEXT_PUBLIC_API_URL=/ npm start -- --hostname 127.0.0.1 -p 3015)
# Terminal 2
(cd backend && FRONTEND_URL=http://127.0.0.1:3015 .venv/bin/python -m tests.browser_workflow)
# Terminal 3
node frontend/tests/workflow.cjs
node frontend/tests/generation.cjs
```

The tests intercept generation locally. The workflow test uses the mock FastAPI fixture on port 8015. Stop both servers with Ctrl+C. Unfiltered pytest also covers retired account features and requires a separate disposable migrated PostgreSQL database and legacy settings. Never point tests at production.

Render uses Dockerfile.render and scripts/start-render.sh. Next.js proxies /api to loopback FastAPI, using the Render public URL as the allowed origin. No migrations or database connections run at startup. The existing Blueprint database declaration is retained solely to preserve legacy infrastructure. No disk or storage service is required.

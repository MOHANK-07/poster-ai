# PosterAI

[Open the live Render preview](https://posterai-lnqm.onrender.com)

PosterAI includes a [service status page](http://localhost:3000), [registration](http://localhost:3000/register), [login](http://localhost:3000/login) and [password recovery](http://localhost:3000/forgot-password). Next.js checks service health on the server. Authentication forms call FastAPI directly with credentialed browser requests. PostgreSQL holds account, challenge, rate limit and session data. Alembic manages the schema.

## Agent workflow

PosterAI uses a Python LangGraph state graph to turn an authenticated brief into a private PNG.

```mermaid
flowchart LR
  A["Authenticated brief"] --> B["Validate owned assets"]
  B -->|Reference supplied| C["Vision · extract visual notes"]
  B -->|No reference| D["Prompt engineering"]
  C --> D
  D --> E["Cloudflare FLUX.2 · generate image"]
  E --> F["Pillow · compose final PNG"]
  F --> G["Private storage and PostgreSQL result"]
  G --> H["Authenticated preview and download"]
```

| Node | Inputs and outputs |
| --- | --- |
| `reference` | Resolves owner-scoped reference and logo files and validates uploaded images. |
| `vision` | Uses Cloudflare Qwen 3.8 27B for visual notes, with optional Cerebras Qwen 3.8 27B fallback. Runs only when a reference exists. |
| `prompt` | Converts the brief and optional notes into plain-text creative direction using Cloudflare GPT-OSS 120B, with optional Cerebras GPT-OSS 120B fallback. |
| `image` | Calls the configured Cloudflare FLUX.2 Klein model. Eligible failures allow one attempt on a configured secondary Cloudflare account using the same payload. Pillow fits the artwork to the target size and composes the selected logo. |

FastAPI accepts a versioned generation POST and returns HTTP 202. An in-process background task runs the graph with PostgreSQL checkpointing. Uploaded pixels stay outside the graph state. The browser polls the workflow status. Active or successful jobs are reused on duplicate submission, and failures preserve the draft. Image retrieval checks the authenticated poster owner.

- [LangGraph state and routing](backend/app/workflow/graph.py)
- [Generation API, persistence and job lifecycle](backend/app/workflow/routes.py)
- [Text and vision adapters](backend/app/workflow/providers.py) and [image adapter](backend/app/images/provider.py)

## Render preview

The [Render Blueprint](render.yaml) provisions one Docker web service and a fresh PostgreSQL database. Next.js forwards same-origin `/api/*` requests to FastAPI. The container applies Alembic migrations on startup and Render checks `/api/health`.

The free database expires after 30 days. Uploaded and generated images live on temporary disk and can be lost when the service restarts or redeploys. Configure the SMTP and AI provider variables documented below in Render before using registration, password recovery or generation. The SMTP relay must support an outbound port allowed by Render Free. [Render Free service limits](https://render.com/docs/free)


## One-click launch on Linux

Open **Start PosterAI.desktop** in the project folder. If your desktop shows **Allow Launching**, enable it once. The shortcut points to this checkout. From a terminal in the project folder, the equivalent command is:

```sh
./start-posterai.sh
```

The launcher uses the existing root `.env` and PostgreSQL database, applies pending Alembic migrations, starts FastAPI and Next.js, and opens [PosterAI](http://localhost:3000) after the health check. Leave the terminal open while you work. Press **Ctrl+C** to stop the services the launcher started. Use `./start-posterai.sh --check` for a smoke test that exits after checking the stack.

The launcher expects the native Python and Node dependencies from **Without Docker** below. If PostgreSQL is already running, it uses the connection configured in `.env`. For this checkout's existing PostgreSQL 19 data directory, the executable tools are under the ignored `.postgres-tools` folder. If the tools are removed, install matching PostgreSQL 19 tools or restore the same Linux x86-64 package from the project root:

```sh
npm install --ignore-scripts --no-audit --no-fund --prefix .postgres-tools https://registry.npmjs.org/@embedded-postgres/linux-x64/-/linux-x64-19.0.0-beta.20.tgz
node .postgres-tools/node_modules/@embedded-postgres/linux-x64/scripts/hydrate-symlinks.js
```

For a fresh checkout with no database, follow the Docker or native setup below first.

## Local development

Use Docker with Compose v2. From a fresh checkout, create the root environment file once.

```sh
(umask 077 && test ! -e .env && sed -e "s/^POSTGRES_PASSWORD=$/POSTGRES_PASSWORD=$(openssl rand -hex 24)/" -e "s/^SECRET_KEY=$/SECRET_KEY=$(openssl rand -hex 32)/" .env.example > .env)
# Configure SMTP in .env before registering an account.
docker compose up --build -d --wait
./scripts/check-stack.sh
```

Open [the status page](http://localhost:3000) or [API docs](http://localhost:8000/docs). The API returns HTTP 200 from `GET /api/health` when the query succeeds and 503 when PostgreSQL is unavailable. Use **Check again** to fetch fresh results.

Compose starts PostgreSQL with a named volume, runs migrations before serving the API, then starts Next.js. All published ports bind to loopback. Use `docker compose down` to stop the stack and retain data. Keep the original database password when reusing a volume. Rebuild after changing dependencies.

```sh
docker compose exec backend python -m pytest -q
docker compose exec backend alembic check
docker compose exec frontend npm run typecheck
docker compose run --rm --no-deps frontend npm run build
```

## Without Docker

Use Python 3.12, Node 24, npm and a running development PostgreSQL database. Create the root .env as above and match POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_PORT and POSTGRES_DB to the existing database. Alternatively set DATABASE_URL to a PostgreSQL connection URI in .env for native runs. Compose always uses its own db service. Keep .env private.

In one terminal from the repository root, run

```sh
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
alembic upgrade head
alembic check
python -m pytest -q
uvicorn app.main:app --reload --no-access-log --no-proxy-headers
```

In a second terminal from the repository root, pass only the API addresses to Next.js. The browser uses localhost on both ports. Open the site using localhost so the origin matches FRONTEND_URL. The frontend does not need database credentials.

```sh
cd frontend
test -f .env.local || cp .env.example .env.local
export NEXT_PUBLIC_API_URL=http://localhost:8000
npm ci
npm run typecheck
npm run build
npm run dev
```

Next.js reads `frontend/.env.local` when started from `frontend`. Set the server-only `API_BASE_URL` there to the FastAPI origin, including protocol and port. The root `.env` and backup files ending in `.save` do not supply Next.js settings. Restart Next.js after changes. Compose supplies its internal API origin directly. A missing or malformed setting shows a configuration warning. An unreachable backend leaves the status page available.

Run `./scripts/check-stack.sh` from the root after both servers start. See the [implementation checklist](docs/checklist.md).

## Authentication setup

For an existing Phase 1 checkout, preserve the database settings. Add missing variables from `.env.example` to the ignored root `.env`, generate a fresh secret with `openssl rand -hex 32`, install the updated dependencies and run `alembic upgrade head` from the backend. Restart both services. Do not copy the root environment file into the frontend.

| Setting | Use |
|---|---|
| SECRET_KEY | Required, at least 32 characters. Use a random value shared across backend workers. Rotation invalidates sessions, outstanding codes and rate limit keys. |
| FRONTEND_URL | Exact trusted browser origin, including scheme and port, with no path. Local default is http://localhost:3000. |
| NEXT_PUBLIC_API_URL | Public API origin used by the browser. Set before building Next.js. Compose passes this to its dev server. For native runs export it in the frontend shell. |
| API_BASE_URL | Internal URL used by the Next.js health check. |
| COOKIE_SECURE | Set true for HTTPS. False is restricted to local frontend hosts for HTTP development. Use HTTPS and same-site frontend and API hosts in deployment. |
| SESSION_SECONDS | Absolute login lifetime, 86400 seconds by default. |
| SMTP_HOST, EMAIL_FROM | Required for sending email. Use the provider's hostname and verified sender address. |
| SMTP_TLS, SMTP_PORT | Use starttls with port 587 or ssl with port 465 as specified by your provider. |
| SMTP_USERNAME, SMTP_PASSWORD | Set both for authenticated SMTP. Leave both empty only for a trusted relay that requires no login. |

SMTP is optional for local startup and automated tests. Missing or failed delivery during registration returns 503 and rolls back account creation. Resend and recovery use in-process background delivery with a generic response. Delivery failures log a warning without identifying the recipient. A process restart can interrupt delivery. Request a fresh code after the cooldown.

## Authentication API

All paths below use the `/api/auth` prefix. POST requests require the configured Origin and `X-PosterAI: 1` with JSON bodies. Include cookies on cross-origin requests. Errors use `{"error":{"code":"...","message":"..."}}`. See the [OpenAPI documentation](http://localhost:8000/docs) for request fields. Use the web forms to exercise the browser origin policy.

| Method and path | Purpose |
|---|---|
| POST /register | Email, username, password and confirm_password. Credentials remain inactive pending verification. |
| POST /verify-email, POST /resend-verification | Confirm email with a six-digit OTP or request another code. |
| POST /login | Supply identifier and password. Returns account details and sets an HttpOnly SameSite=Lax cookie. |
| GET /me, POST /logout | Read the current identity or invalidate the current session. |
| POST /forgot-password | Request a reset code by email. Responses are generic for both known and unknown addresses. |
| POST /verify-otp | Consume the reset code and issue a separate five-minute HttpOnly reset cookie. |
| POST /reset-password | Require the reset cookie and matching password fields. Revoke all sessions and reset grants. |

Email and username are stored lowercase. Use ASCII email addresses and 3–32 letter, digit or underscore usernames beginning with a letter. Passwords require 12–128 characters with uppercase, lowercase and a digit. Password hashes use Argon2id. PostgreSQL stores keyed digests of codes and session tokens. Browser session storage holds only pending email addresses, resend timers and success messages.

Codes expire after five minutes and allow five attempts. Resend and recovery requests are limited to once a minute and five per hour per address and purpose. Per 15 minutes, the API permits 10 registrations and 20 login requests per IP, 10 login requests per identifier and 30 requests per IP for each other authentication POST route. Counts include successful requests. Configure trusted proxy addresses explicitly when deploying behind a proxy. Keep request bodies, cookies and query strings out of access logs.

Use a migrated development database for pytest. Authentication tests wrap each case in a rolled-back transaction and intercept mail delivery. Run the health smoke test separately against running services. For a browser check with configured mail, register, verify, sign in, sign out, reset the password and sign in again with the new password.

## Business management

Sign in to open [My businesses](http://localhost:3000/dashboard). Select a business to manage it at `/dashboard/{id}`. Return to **All businesses** to switch profiles. The first business becomes the default and the first branch becomes primary. Deleting either promotes the oldest remaining sibling. A business address is independent of its branches. Branch removal deletes only that branch and its contacts. All assets belong to the business. Deleting a profile removes its own contacts, branches, images and poster drafts.

### Updating an existing installation

Use PostgreSQL 15 or newer for the unique indexes that treat null branch IDs as equal. Back up the database and private files together. In the backend environment install the updated requirements, then run `alembic upgrade head` and `alembic check`. Restart the backend and rebuild the frontend. Migration 0003 adds business_profiles, business_branches, business_contacts and brand_assets. Downgrading to 0002 drops all four tables and their data. It does not remove stored files. Only exercise downgrades on a disposable database or after a backup.

### Business API

All routes start with `/api/businesses`. Send the existing session cookie on every request. Writes also require the configured Origin and `X-PosterAI: 1`. Owner IDs come from the session. Missing or inaccessible resources return 404. Use the returned updated_at value in a quoted If-Match header on profile, branch and contact edits or deletions to detect stale changes. Refresh after a 409. Operations for a user serialize through the existing authentication row lock.

| Relative path | Methods | Details |
|---|---|---|
| Collection root | GET, POST | List with offset and limit (default 50, maximum 100), or create with name and optional profile fields |
| /{id} | GET, PATCH, DELETE | Profile, primary address, website, branch count and logo ID |
| /{id}/default | PATCH | Select the account default |
| /{id}/branches | GET, POST | Locations with their own address, email and description |
| /{id}/branches/{branch_id} | GET, PATCH, DELETE | Set is_primary to true to switch the primary branch |
| /{id}/contacts | GET, POST | Supply type (phone or email), value and optional label, description, is_primary and branch_id |
| /{id}/contacts/{contact_id} | GET, PATCH, DELETE | Use a null branch_id for a business-wide contact |
| /{id}/assets | GET, POST | List metadata or upload multipart fields file and kind (logo, secondary_logo or reference) |
| /{id}/assets/{asset_id} | GET, DELETE | Read private PNG bytes or remove the asset |

Contacts are unique by normalized value, type and scope. A scope can have one primary contact of each type. Primary status does not grant permission to publish anything. When creating a poster, explicitly select a profile, optional branch, individual global and branch contacts, and whether to use a logo.

### Private files

- ASSET_ROOT defaults to backend/.assets for native use. The example relative path resolves from the backend working directory. Keep it outside any public web root and use a dedicated private directory. Compose mounts the brand_assets volume at /var/lib/posterai/assets.
- ASSET_MAX_BYTES defaults to 5242880 (5 MiB per incoming file). Include Content-Length and allow up to 64 KiB extra for multipart framing. The service checks MIME against actual decoded PNG, JPEG or WebP content, rejects animated or oversized images above 12 megapixels, and writes fresh metadata-free PNGs using random keys. Stored PNGs may exceed the incoming byte size. SVG is unsupported.
- Uploading a logo replaces the previous one of that kind. Reference images accumulate. Profile and optional logo saves are separate requests. If just the upload fails, retry from the saved profile. No poster retention policy applies to brand assets.
- The storage dependency in backend/app/business/storage.py implements read and transactional change. Local writes stage removals until database commit and restore files on ordinary rollback. Filesystem and PostgreSQL commits cannot be atomic across process crashes. After an interrupted write reconcile private .delete- files and unreferenced keys against brand_assets before disposal. Use one persistent filesystem shared by all instances serving these files.
- To move to R2 or S3, copy objects to a private bucket using the existing keys, verify the copies and replace the storage dependency with a Storage adapter. Upload new objects before database commit, remove uncommitted uploads on failure and queue old keys for deletion after commit. Keep ownership checks in the routes. Never expose bucket credentials or public object paths.

Run `python -m pytest -q` in the backend with a migrated test database and permission to create a disposable schema for the migration test. Tests use real sessions, intercepted email, temporary asset directories and rolled-back transactions. Use `ruff check app tests migrations/env.py migrations/versions/0003_businesses.py` to check the application, tests and Phase 3 migration without editing historical revisions.

## Dashboard and manual poster drafts

Sign in at [the dashboard](http://localhost:3000/dashboard). Choose a business to see its recent projects, newest edit first. Select **Create new poster** to start [the four-step form](http://localhost:3000/posters/new). Choose an optional branch, enter instructions or dictate and edit a transcript, set the size, then opt into any contacts and logo. Click **Create draft** to persist the project. Open an existing project at `/posters/{id}`, edit the title, brief or any of the eight content fields, and use **Save draft** before leaving. Choose **Generate** instead to save the project and start direct generation.

### Setup and data lifecycle

Phase 4 uses the existing authentication, PostgreSQL and private storage configuration. No new package or key is needed. From the backend virtual environment run `alembic upgrade head` and `alembic check`. Restart the API, then rebuild and restart Next.js. Revision 0004 creates poster_projects and adds composite unique constraints on business_profiles and brand_assets for the ownership and reference foreign keys. Downgrading to 0003 drops all poster drafts. Exercise downgrade only on a disposable schema.

- Project setup, including business, branch, format, contact selections and image choices, is fixed at creation. Start another draft to change these choices. Saved business and branch names and selected contact values are snapshots. Changing or deleting a saved contact does not erase copied text in existing drafts. The manual contact field is independently editable and does not modify the address book.
- All contact fields and the logo are opt-in. Only business-wide contacts and contacts for the selected branch can be selected. Up to 64 contact IDs plus business email, branch email and website are supported. WhatsApp is a label on a saved phone contact. Logo selection records the preference to use the business logo, not a separate copy.
- One optional reference per project is supported. An upload is validated, re-encoded and stored as a reusable private business reference in the same operation as project creation. It uses the Phase 3 file limits. Deleting a draft keeps this image. Removing a reference under Brand assets clears the link on all affected drafts. Removing a branch clears the branch link but retains the name and copied details. Deleting the business deletes its projects.
- Voice input uses browser speech recognition in US English when available. Browsers may use an external speech service. No audio is uploaded to PosterAI. Only the edited transcript is saved. Use HTTPS or localhost, allow microphone access, or type instead. Manual editing does not send content to the AI providers.

### Formats

| API value | Width × height in pixels | Intended use |
|---|---|---|
| instagram_portrait | 1080 × 1350 | 4:5 |
| instagram_square | 1080 × 1080 | 1:1 |
| instagram_story | 1080 × 1920 | 9:16 |
| whatsapp | 1080 × 1080 | Square chat-sharing preset chosen for this app |
| a4 | 2480 × 3508 | A4 portrait at approximately 300 pixels per inch |
| custom | 128–6000 per side | Whole pixels, maximum 16,000,000 total |

### Poster API

Use the existing session cookie. Writes require the configured Origin and X-PosterAI header. Omit user IDs, status and raw contact snapshots. For PATCH and DELETE pass the last returned updated_at value as a quoted If-Match header. A missing version returns 428 and a stale version returns 409. Reload the draft before reapplying edits. Missing and inaccessible projects both return 404. All drafts use the status `draft`.

| Route | Purpose |
|---|---|
| POST /api/posters | Create from JSON with business_id, poster_format, width, height, and user_instructions or voice_transcription. Optional fields include title, branch_id, reference_asset_id, selected_contact_ids, include_business_email, include_branch_email, include_website and include_logo. |
| POST /api/posters/with-reference | Create with multipart fields payload (the same JSON without a reference ID) and file. |
| GET /api/posters | Recent summaries, optionally filtered by business_id. Offset defaults to 0 and limit defaults to 20, maximum 100. |
| GET /api/posters/{id} | Retrieve the draft and its summary, content and contact snapshot. |
| PATCH /api/posters/{id} | Edit title, instructions, transcript or individual fields of the content object. |
| DELETE /api/posters/{id} | Delete only this draft. |

### Verification

Run `python -m pytest -q`, `ruff check app tests migrations/env.py migrations/versions/0004_poster_drafts.py` and `alembic check` in backend. Run `npm run build` and `npm run typecheck` in frontend. For a browser check, sign in with two business profiles, switch profiles, pick a branch, test blank instructions and oversized custom dimensions, preview and remove a reference, and opt into one branch phone only. Save a headline, reload, check the selected contacts, reopen from recent projects and delete the draft. Repeat at a mobile width.

## Direct poster generation

Run `alembic upgrade head` from the backend before starting the updated API. The launcher handles this automatically. Migration 0007 extends the workflow status constraint to allow a finished image without an approval timestamp. Existing renders remain accessible. A legacy project with only generated text can start a new job from its saved brief.

Open **Workspace**, describe the poster, choose an aspect ratio, and select **Generate**. Attach a reference or opt in to saved company details as needed. Follow progress in the Workspace, then preview or download the PNG.

### Cloudflare Workers AI

Cloudflare Workers AI handles text and reference-image analysis using the same account and token as artwork. Set the following IDs through the existing backend configuration after confirming account access on Workers Free. A missing or different text or vision ID prevents that operation from sending a request. Settings left over from previous providers are ignored.

| Workflow | Model |
|---|---|
| Prompt engineering | `CLOUDFLARE_TEXT_MODEL=@cf/openai/gpt-oss-120b` |
| Optional reference analysis | `CLOUDFLARE_VISION_MODEL=@cf/qwen/qwen3.8-27b` |
| Artwork | `CLOUDFLARE_IMAGE_MODEL=@cf/black-forest-labs/flux-2-klein-9b` |

Keep the existing `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_BASE_URL`, and `CLOUDFLARE_WORKERS_FREE_CONFIRMED` on the backend. Cloudflare controls billing. PosterAI’s free-plan flag records an operator confirmation and cannot detect a later plan change. Each language node sends at most one request per provider. The image node sends at most one request per configured account. Transport retries and redirects are disabled. A valid `Retry-After` delays manual retry, and Cloudflare code `3036` blocks the affected workflow until at least midnight UTC. Code `3040` is temporary capacity pressure. The browser polls status during a cooldown without submitting generation.

The backend reads the repository root `.env`. The image adapter accepts the configured Klein 9B or Klein 4B model. The graph sends the saved brief, transcript, business name, branch, selected contacts, format, dimensions and logo placement preference to the text model. Only select references and details you can share with Cloudflare and, when enabled, Cerebras. A reference triggers one vision call before prompt engineering. Its design notes are untrusted visual guidance. Both models return plain text. The exact templates are in [prompts.py](backend/app/workflow/prompts.py).

### Optional Cerebras fallback

Set `CEREBRAS_API_KEY` in the repository-root `.env` **only for a Free Trial account without purchased credits or auto-recharge**. Providing a key enables fallback. Omit it to keep everything on Cloudflare. Remove it before switching plans. The application cannot verify the balance or billing tier. See [Cerebras trial limits](https://inference-docs.cerebras.ai/support/rate-limits).

On timeout, connection failure, rate limiting, temporary 500/502/503/504 responses or invalid provider output, the failing language node can send the same messages once to Cerebras Chat Completions. Prompt engineering uses `gpt-oss-120b` (2,048 completion tokens) and reference analysis uses `qwen-3.8-27b` (1,536 completion tokens) with a single sanitized inline PNG. Both require plain text. Authentication, unsupported requests, invalid assets, safety refusals and internal errors stop the node. Logs correlate both attempts by workflow ID and stage. A double failure stores both categories in the existing failure field. The image node always uses Cloudflare.

### Artwork

Optional image failover uses `CLOUDFLARE_FALLBACK_ACCOUNT_ID` and `CLOUDFLARE_FALLBACK_API_TOKEN` from the same root environment. Confirm Workers Free for both accounts before enabling it. Missing credentials, a malformed ID, an unsafe token or a duplicate account ID leave the primary route alone. PosterAI cannot check the account plan or token permissions offline.

A rate limit (HTTP 429), connection failure, timeout or temporary HTTP 500/502/503/504 can send the same multipart body once to the second account using the same model. Explicit daily exhaustion (3036), permission, policy, model and payload errors stop immediately. A timeout can occur after the primary service has accepted the request, so both accounts may consume usage. If both attempts fail, the workflow stores both categories and honors the later retry deadline. The browser receives the final category.

Klein receives the creative prompt and, when selected, a revalidated PNG reference up to 496 pixels per side as multipart `input_image_0`. Inference targets roughly one megapixel within 256–1920 pixels per axis. The model draws the entire poster, including lettering. Check the spelling, contact details and factual claims before publishing. Pillow fits the full image to the requested dimensions with padding when necessary, adds the selected logo locally and writes a private 300 ppi PNG.

### API and persistence

Under `/api/posters/{id}`, POST `generate-image` with the session, CSRF headers, quoted poster If-Match timestamp and `{"revision":0}` for a new job. Poll GET `image-status` or `workflow` after HTTP 202. The response includes status, revision, optional stage, error details, retry eligibility and the authenticated image URL when ready. GET `image` previews the PNG and GET `image?download=true` downloads it.

One in-process background job runs the graph. PostgreSQL saves checkpoints and the result together. Stage details are local to the active worker. Repeated submissions reuse a running or finished job. An interrupted job becomes eligible for manual retry after six minutes. Manual retries use the returned workflow revision and start a fresh run, which can consume quota again. No approval step or automatic retry runs.

### Offline verification

Use a migrated test database for `python -m pytest -q` and `alembic check`. For the browser test, start the frontend on localhost:3015 with `NEXT_PUBLIC_API_URL=http://localhost:8015`. From the backend with the virtual environment active, run `node ../frontend/tests/workflow.cjs` with Playwright and Chromium available. The fixture uses an isolated schema, temporary files, intercepted mail and mocked inference. It exercises manual edits, a rate limit, a user-initiated retry, private preview, PNG download and direct generation from the wizard.

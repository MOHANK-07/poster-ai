# PosterAI implementation checklist

## Phase 1 · Foundation

- [x] Separate frontend and backend in one Git repository
- [x] Root environment template, ignored local secrets and backend configuration validation
- [x] SQLAlchemy engine, session factory and PostgreSQL driver
- [x] Alembic baseline upgrade, downgrade, re-upgrade and drift check
- [x] FastAPI health endpoint, database error handling and CORS tests
- [x] Next.js App Router status page, production build and TypeScript check
- [x] Dockerfiles and Docker Compose configuration validation
- [x] Native startup, live query, database outage and recovery through both services
- [ ] Additional verification on a Docker host — build and start containers and run scripts/check-stack.sh. Docker daemon unavailable during native verification.

## Phase 2 · Authentication

- [x] Migration 0002 applied and checked against PostgreSQL
- [x] Registration, normalized unique identities, password confirmation and Argon2id
- [x] Email verification, resend cooldown, OTP expiry, attempt limits and single use
- [x] Login by username or email, current account, logout and session expiry
- [x] Generic recovery responses, OTP verification, scoped reset cookie and session revocation
- [x] Request validation, credentialed CORS, CSRF checks, PostgreSQL rate limits and centralized errors
- [x] Six responsive forms and signed-in account view
- [x] All 29 backend tests, TypeScript check and production build
- [x] Chromium registration, verification, login, logout and mobile-width password recovery against FastAPI with a mock inbox
- [x] External SMTP delivery verified by the project owner. Automated tests continue to intercept email.

## Phase 3 · Business management

- [x] Migration 0003, foreign keys, unique defaults, scoped contact indexes and database cascade rules
- [x] Account-owned profile CRUD, pagination, profile selection and default switching
- [x] Primary address, branch management, primary branch selection and fallback on deletion
- [x] Multiple labeled phone and email contacts with branch and business scopes
- [x] Private image storage, logo replacement, secondary logos and reference images
- [x] Dashboard, detail page, validated forms, confirmations and privacy notice
- [x] Two-user isolation tests, nested resource checks, stale edits and upload failure recovery
- [x] Isolated PostgreSQL migration upgrade, downgrade and re-upgrade, plus schema check
- [x] 51 backend tests, Ruff on application, tests and new migration, Next.js production build and TypeScript
- [x] Chromium dashboard workflows at 1280 and 360 pixels and unauthenticated redirect
- [x] Local storage and object storage migration notes in README.md

## Phase 4 · Dashboard and poster creation

- [x] Business selector, business management shortcuts, account menu, sign out, recent drafts and empty states
- [x] Four-step private draft creation, optional branch, editable instructions and voice transcript
- [x] Private reference preview, removal and upload with rollback, or reuse of an existing reference
- [x] Six formats with explicit dimensions and server-enforced size limits
- [x] Opt-in contacts and logo, validated contact snapshots and eight editable manual content sections
- [x] Owner-only draft API, pagination, version checks, explicit save and delete
- [x] Reversible migration 0004 applied and checked, with isolated upgrade and downgrade tests
- [x] 78 backend tests passed. Ruff passed for app, tests, migration environment and revisions 0003–0004. Historical revision 0002 retains five style warnings.
- [x] Next.js production build and TypeScript passed. Chromium workflows at 1280 and 360 pixels included reload, contact selection and simulated voice fallback and denial.
- [ ] Optional hardware check using a live microphone in a supported browser
- [x] Phase 5 authorized

## Phase 5 · AI content
- [x] Input analysis, optional vision guidance, structured text, validation and one corrective attempt
- [x] Direct content providers gated by free-plan confirmations, private reference checks and controlled errors
- [x] PostgreSQL checkpoints, review interrupt, editing, regeneration and explicit approval
- [x] Revision 0005 applied and tested in both directions. 104 backend tests passed.
- [x] Mocked browser workflow, production build, TypeScript and scoped Ruff checks passed
- [ ] Verify a full live content workflow including reference analysis.

## Phase 6 · Artwork and export
- [x] Load the server health origin from frontend/.env.local and handle missing or invalid configuration and offline API
- [x] Keep final artwork on the configured Workers Free model
- [x] Require matching approval and ownership, reuse reference style, compose exact text and logo privately
- [x] Apply revision 0006 and test rollback in an isolated schema
- [x] Exercise mocked generation, private preview and PNG download in Chromium at 360 px
- [x] Production build, TypeScript, backend regression suite and scoped lint
- [x] Load Cloudflare settings from the existing project-root environment and require Workers Free confirmation
- [x] Use FLUX.2 Klein 4B with multipart requests, quota errors and no paid fallback
- [x] Test a selected, resized reference, ownership checks, provider failures and exact output sizes with mocked requests
- [x] Verify one live 1024 × 1024 JPEG from Cloudflare, then private mobile preview and 1080 × 1080 PNG download for Ember & Bean
- [x] Phase 6 complete for the live square image workflow. Live reference editing and other formats were outside the one-call check.

## Generation error handling
- [x] Distinguish content provider, workflow, Cloudflare, rendering and persistence failures. Log safe categories and correlation IDs.
- [x] Preserve edits after failed regeneration and approval after artwork errors. Verify manual retries and quota guards.
- [x] 160 backend tests, mocked browser recovery, scoped Ruff, TypeScript and production build passed. No live inference ran for this fix.

## Cloudflare-only generation
- [x] Route text through GPT-OSS 120B and reference analysis through Qwen 3.8 27B, with explicit model opt-in and the existing Workers Free confirmation.
- [x] Preserve FLUX artwork, approval, checkpoints, private storage, and export.
- [x] Distinguish temporary capacity from daily neuron exhaustion and retain retry deadlines.
- [ ] Account-specific model access and live generation require separate authorization.

## Later phases
- [ ] 7 · History, versions, object storage, 30-day retention and cleanup
- [ ] 8 · Full journey, security, failure handling and mobile checks

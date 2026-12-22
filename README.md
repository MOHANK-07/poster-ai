# PosterAI

[Open the Render preview](https://posterai-lnqm.onrender.com) · [API health](https://posterai-lnqm.onrender.com/api/health)

PosterAI creates promotional PNGs from a typed or dictated brief. Open Workspace directly, optionally add and select a business, choose a format and reference image, then generate and download. Refreshing or closing the tab clears the brief, businesses and preview. Dashboard intentionally contains no history.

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

[Download PNG](docs/images/posterai-architecture-linkedin.png) · [Editable SVG](docs/images/posterai-architecture-linkedin.svg)

## PosterAI – AI Agent Workflow

```mermaid
flowchart TD
  Brief["Instructions, format and optional business"] --> Ref["reference · check for a reference image"]
  Ref -->|Image present| Vision["vision · ask the vision model for visual notes"]
  Ref -->|No image| Prompt["prompt · ask the text model for creative direction"]
  Vision -->|Visual notes| Prompt
  Prompt --> Image["image · format the prompt and call the image model"]
  Image -->|Artwork| Render["Pillow · fit the canvas and apply the optional logo"]
  Render -->|Final PNG| Preview["Show the poster"]
  Vision -.-> Failure["Unresolved error · return a safe message"]
  Prompt -.-> Failure
  Image -.-> Failure
  Render -.-> Failure
  classDef graphStep fill:#29242f,stroke:#c6a0ff,color:#fff
  class Ref,Vision,Prompt,Image graphStep
```

The four violet boxes are nodes in one sequential LangGraph workflow. Only `vision` is conditional. The `prompt` node combines the brief and selected business details with any visual notes. The `image` node can also send the prepared reference to the image model. Pillow runs inside that node after inference. Dashed arrows show exceptions handled by FastAPI outside the graph.

## PosterAI – Backend Processing Workflow

```mermaid
flowchart TD
  UI["Next.js · brief, business, format and images"] --> API["POST /api/generate"]
  API --> Check["Check origin, limits, brief, pixels and configuration"]
  Check -->|Rejected| Error["Sanitized JSON error"]
  Check -->|Valid| Graph["Invoke LangGraph without checkpoints"]
  Graph --> Language["Workers AI · vision or text"]
  Language -. Eligible failure per call .-> Cerebras["Cerebras · one optional fallback"]
  Language -->|Success| LanguageResult{"Result type?"}
  Cerebras -->|Success| LanguageResult
  LanguageResult -->|Vision notes · run text next| Language
  LanguageResult -->|Text direction| Art["Workers AI · FLUX.2"]
  Art -. Eligible failure .-> Second["Second Cloudflare account"]
  Art -->|Artwork| Pillow["Pillow · compose PNG in memory"]
  Second -->|Artwork| Pillow
  Pillow --> Response["HTTP 200 · image/png · no-store"]
  Response --> Browser["Preview and download latest PNG in memory"]
  Graph -. Unhandled generation failure .-> Error
```

This view follows the HTTP request across the browser, FastAPI and provider boundaries. Each eligible language call can fall back to Cerebras once. Artwork can use a second configured Cloudflare account for transient failures. A daily image quota error does not trigger that switch. No login, database, poster history or permanent file URL is involved.

The shared App Router layout holds React state in one tab. Only the selected business is included. Voice input uses the browser's speech recognition service where available. Each generation uses a fresh LangGraph invocation without checkpoints or tracing. Workers AI handles language and image requests. The existing optional Cerebras fallback is limited to eligible language failures. The optional second Workers Free account handles eligible artwork failures. Logo pixels stay out of model requests.

PosterAI sends the brief, selected business details and optional reference to the relevant AI providers for processing. Their data policies apply. PosterAI itself keeps no accounts, session cookies, database records, uploaded files, poster history or permanent download URLs. A browser blob URL holds the current PNG until discarded. Keep your downloaded copy.

## Run locally

Use Python 3.12 and Node 24. Create a root `.env` from `.env.example` only if you do not already have one. Set `FRONTEND_URL=http://localhost:3000`. Account, SMTP, database and file storage settings are unnecessary.

```sh
python3.12 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
(cd frontend && npm ci)
./start-posterai.sh
```

Alternatively run `docker compose up --build`. Open [Workspace](http://localhost:3000). The API listens on port 8000.

For generation, configure these backend variables privately.

- `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_BASE_URL=https://api.cloudflare.com/client/v4`
- `CLOUDFLARE_TEXT_MODEL=@cf/openai/gpt-oss-120b` and `CLOUDFLARE_VISION_MODEL=@cf/qwen/qwen3.8-27b`
- `CLOUDFLARE_IMAGE_MODEL=@cf/black-forest-labs/flux-2-klein-9b` for Klein 9B
- Set `CLOUDFLARE_WORKERS_FREE_CONFIRMED=true` only after verifying Workers Free for each configured account.
- Optional `CLOUDFLARE_FALLBACK_ACCOUNT_ID` and `CLOUDFLARE_FALLBACK_API_TOKEN` must belong to a separate confirmed Workers Free account. Supply `CEREBRAS_API_KEY` only for a confirmed Free Trial without purchased credits or automatic recharge.

## HTTP contract and limits

- `GET /api/health` reports process health and configuration checks. It makes no model calls and cannot verify credentials, capacity or quota.
- `POST /api/generate` accepts JSON with instructions, format, width, height, optional business and optional reference. See `backend/app/main.py` for the schema. Reference and business logo are PNG, JPEG or WebP data URLs, each up to 5 MiB before and after sanitizing, single frame, at most 12 megapixels. Output is capped at 16 megapixels.
- Requests require the configured origin and `X-PosterAI: 1`. The single worker admits one job at a time and up to six starts per minute across all visitors. Busy requests return 429. The response is a no-store PNG attachment or a sanitized JSON error. A timed-out provider operation may finish in the worker before the slot is released.

## Test and deploy

Run `cd backend && .venv/bin/python -m pytest tests/test_stateless.py` for the public API with mocked models. The full pytest suite also tests the retired account stack through `tests/legacy_app.py` and needs a disposable migrated PostgreSQL database and legacy settings. Never point regression tests at production.

In frontend run `NEXT_PUBLIC_API_URL=/ npm run build`, `npm run typecheck` and `npm start -- -p 3015`. For browser tests run `FRONTEND_URL=http://127.0.0.1:3015 .venv/bin/python -m tests.browser_workflow` in backend and `node frontend/tests/workflow.cjs` from the root with Playwright and Chromium available. The browser suite intercepts generation and uses the loopback fixture.

Render uses Dockerfile.render and scripts/start-render.sh. Next.js proxies /api to loopback FastAPI, using the Render public URL as the allowed origin. No migrations or database connections run at startup. The existing Blueprint database declaration is retained solely to preserve legacy infrastructure. No disk or storage service is required.

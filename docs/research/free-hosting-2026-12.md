# Free deployment plan for WicketWise (verified 2026-12-17)

## Headline findings (read these first)

1. **Hugging Face Spaces is no longer a free backend host.** CPU Basic still has "no hourly cost," but HF now gates compute-running Spaces behind a subscription: *"CPU Basic has no hourly cost, but creating a new Space that runs on compute (Gradio or Docker) requires a paid plan. Static Spaces are free for everyone"* — the only free-account exception is *"up to 2 Gradio Spaces running on ZeroGPU."* A Docker SDK Space (what a FastAPI backend needs) therefore requires PRO/Team. Treat HF Spaces as **not free** for this project. (`spaces-gpus.md`, `spaces-overview.md`)
2. **Vercel Hobby is contractually non-commercial**: Vercel ToS §4 — *"You shall only use the Services under a Hobby plan for your personal or non-commercial use."* Fine for a portfolio/demo of WicketWise; not fine if it is ever monetised. Also: **Hobby teams cannot connect to Git-organization repos** — the repo must live under a personal GitHub account or you deploy via CLI token.
3. **The 300–700 MB RAM estimate rules out most "512 MB free" boxes.** Render free (512 MB / 0.1 CPU) and Koyeb free (512 MB / 0.1 vCPU) are at or under the working-set estimate; LangChain + google-genai import alone is usually 250–400 MB. Pick a host where you can set **1 GiB**.
4. **Google Cloud Run free tier is the only genuinely free option that gives 1 GiB + Docker + scale-to-zero**, at the cost of requiring a billing account (card on file).
5. `gemini-1.5-flash` **is retired** (1.5-flash-001 retired 2025-05-24, -002 retired 2025-09-25; Google's stated migration target is `gemini-2.5-flash-lite` / `gemini-2.5-flash`, with `gemini-3.5-flash`/`3.8-flash` current). Every agent in `python_backend/agents/` must be re-pointed or the deployed backend returns 404 model errors. (Vertex model-versions page; `aistudio.google.com` blocks automated fetches, so confirm the exact Developer-API ID in AI Studio.)

---

## Frontend (Next.js 15 App Router, server actions + Genkit flows)

| | **Vercel Hobby** | **Netlify Free (credit-based)** | **Cloudflare Workers Free (OpenNext)** |
|---|---|---|---|
| Compute model | Fluid compute functions, **2 GB / 1 vCPU**, max duration **300 s** | Netlify Functions (AWS Lambda) | Workers isolate, **128 MB**, **10 ms CPU per invocation** (free) |
| Monthly allowance | 100 GB fast data transfer, 1 M invocations, **4 CPU-hrs active CPU**, 360 GB-hrs provisioned memory, 1 M CDN requests | **300 credits, hard cap, no auto-recharge**: 1 GB bandwidth = 20 credits, 10 k requests = 2 credits, 1 GB-hr functions = 10 credits, **1 production deploy = 15 credits** (≈20 prod deploys/month) | 100,000 requests/day; static assets free + unlimited (20,000 files/version) |
| Sleep / cold start | No sleep; serverless cold start | No sleep | No sleep, ~0 ms cold start |
| Card required | No | No ("You'll never be charged for the Free plan") | No |
| Deploy non-interactively | `vercel deploy --prod --token=$VERCEL_TOKEN`, or Git integration (**not org repos on Hobby**) | `netlify deploy --prod --auth $NETLIFY_AUTH_TOKEN` | `wrangler deploy` + `CLOUDFLARE_API_TOKEN` |
| Commercial use | **Prohibited on Hobby** (ToS §4) | No restriction found | No restriction found |
| Fit for this app | **Best.** Native support for `'use server'` Genkit flows, Node runtime, 300 s budget covers slow LLM round-trips | **Good fallback.** Works, but the 15-credit-per-production-deploy charge punishes iteration; exceeding 300 credits hard-stops | **Weakest.** Node-API-heavy Genkit + Firebase SDK in a 128 MB isolate with a **10 ms CPU** ceiling will throw "Exceeded CPU limit" on SSR; OpenNext itself works on free, the runtime budget is the problem |

**Primary: Vercel Hobby. Fallback: Netlify Free.** Cloudflare only if you first move all Gemini calls out of the frontend into the FastAPI backend and keep the Next.js layer near-static.

**Config needed:** none mandatory. `vercel.json` is only worth adding to pin a region close to the backend and raise per-route duration:

```json
{ "$schema": "https://openapi.vercel.sh/vercel.json", "regions": ["bom1"],
  "functions": { "src/app/api/**/route.ts": { "maxDuration": 60 } } }
```

Keep `next.config.ts`'s `ignoreBuildErrors`/eslint ignores **out** of the deployed config long-term — with them on, a type error in a server action ships to production silently (not changing repo files here, just flagging the deploy consequence).

---

## Backend (Python 3.12 FastAPI + Gemini + 12 MB read-only SQLite, ~300–700 MB RAM)

| Platform | RAM / CPU (free) | Sleep / cold start | Monthly limits | Card? | Docker | Non-interactive deploy | Fit |
|---|---|---|---|---|---|---|---|
| **Google Cloud Run** | **you choose** (set 1 GiB / 1 vCPU) | Scale-to-zero; cold start ~5–15 s for a LangChain image (`--no-cpu-throttling`/startup boost helps) | 2 M requests, **180,000 vCPU-s + 360,000 GiB-s** (= ~50 CPU-hrs, ~100 GiB-hrs → ~100 h of in-request time at 1 GiB), 1 GiB NA egress, 0.5 GB Artifact Registry | **Yes** (billing account required for Free Tier) | Native | `gcloud run deploy --source .` with SA key or Workload Identity Federation | **Best fit** |
| **Render Free** | 512 MB / 0.1 CPU | Spins down after **15 min idle**, ~**1 min** to wake | 750 instance-hrs/workspace, 5 GB bandwidth, 500 build min | No | Yes ("Docker builds" on all tiers) | `render.yaml` blueprint + deploy hook or `POST /v1/services/{id}/deploys` with API key | Fallback; **OOM risk** at 512 MB, 0.1 CPU makes SQL+embedding work slow, 1-min wake is a bad demo |
| **Fly.io Free plan** | **$5 usage/month once a card is added** → `shared-cpu-1x` 512 MB = $3.69/mo, 1 GB = $6.70/mo; max 3 machines | `auto_stop_machines` scale-to-zero, wake ~1–3 s | $5 credit; $1 only without a card; overage auto-moves you to Developer (pay-as-you-go) | **Yes** for $5 | Native | `flyctl deploy --remote-only` + `FLY_API_TOKEN` | **Best fallback** — 512 MB always-on inside the allowance, or 1 GB with autostop |
| **Northflank Sandbox** | **"Up to $20/mo of resources"**; smallest plan `nf-compute-50` = 0.5 vCPU / 1 GB = $12/mo; "always on, no sleeping"; 2 services, 2 jobs, 1 DB | None | $20 compute allowance | **Yes** ("valid payment method required to help prevent abuse") | Yes | CLI/API token | Strong alternative: **1 GB always-on, no cold start** |
| **Hugging Face Spaces** | CPU Basic = 2 vCPU / 16 GB / 50 GB disk, sleeps after **48 h** idle, auto-wakes on visit | 48 h sleep (great for demos) | — | PRO sub | Docker SDK | `git push https://USER:$HF_TOKEN@huggingface.co/spaces/USER/SPACE main`, or `huggingface/hub-sync@v0.3.0` action | **Disqualified: Docker Spaces require a paid plan** |
| **Koyeb Free Instance** | 0.1 vCPU / 512 MB / 2 GB SSD, 1 per org, Frankfurt or Washington only | Scales to zero after **1 h** idle | 1 free instance | No | Yes (`--git-builder docker`) | `koyeb app init ... --git-builder docker` (CLI token) | Too small/slow |
| **Railway** | Trial = **$5 one-time credit, 30 days**, up to 2 vCPU / 1 GB; Hobby $5/mo | Trial apps stop when credits run out | — | No (trial) | Yes | CLI token | Not a durable free tier |
| **Azure Container Apps** | you choose; consumption plan | Scale-to-zero | **180,000 vCPU-s + 360,000 GiB-s + 2 M requests free per subscription/month** | Yes | Native | `az containerapp up` with SP | Credible Cloud Run equivalent |
| **Leapcell Hobby** | up to 3 vCPU / 4 GB per project, 20 projects | serverless (undocumented) | **100 k invocations, 3 GB-hrs compute**, 2 GB egress | No | FastAPI supported; Dockerfile support undocumented | GitHub integration | 3 GB-hrs ≈ 3 h at 1 GB — demo-only |
| **PythonAnywhere Beginner** | 512 MB disk, **100 CPU-s/day**, outbound internet **whitelist-only**, ASGI support explicitly beta ("we have not worked out the long-term pricing") | — | — | No | No | No | **Disqualified** — whitelisted egress blocks `generativelanguage.googleapis.com` and FastAPI/ASGI is beta |
| **Oracle Cloud Always Free** | 4 Ampere A1 vCPU / 24 GB, always-on VM | None | Always Free VM | Yes (verify card) | Yes (self-managed) | SSH/CI | Most RAM, but you own OS/TLS/patching; `oracle.com` blocked our fetch — verify terms |

**Primary: Google Cloud Run (1 GiB, min-instances 0). Fallback: Fly.io Free plan (512 MB, always-on, inside the $5 allowance).** If "no credit card anywhere" is a hard requirement, the only card-free picks are **Render Free** (accept 512 MB + 1-min wake) and **Koyeb Free Instance**.

---

## Exact files to add

**`python_backend/Dockerfile`** (Python 3.12 — also solves the local "3.14 only" problem; build/run everything in Docker):

```dockerfile
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8080
WORKDIR /app
RUN useradd -m -u 1000 user
COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=user . .
USER user
EXPOSE 8080
CMD exec uvicorn main:app --host 0.0.0.0 --port ${PORT} --workers 1
```

`${PORT}` covers every platform: Cloud Run injects `PORT`, Render injects `PORT` (bind `0.0.0.0`), Fly maps `internal_port`, and an HF Space would need `app_port: 8080` in the README header.

**`python_backend/.dockerignore`**: `__pycache__/`, `*.pyc`, `agents/agents.zip`, `0.6.18`, `.git`, `*.md` — keeps the 12 MB `.db` but drops the committed junk. (Keep `wicketwise.db` **in** the image: it is read-only, so an ephemeral filesystem is fine and no paid disk is needed.)

**`python_backend/requirements.txt`** — must be created and pinned (`fastapi`, `uvicorn[standard]`, `langchain`, `langchain-google-genai`, `google-genai`, `pydantic-settings`). Without it no PaaS can build.

**Cloud Run deploy (non-interactive):**

```bash
gcloud run deploy wicketwise-api --source python_backend --region asia-south1 \
  --allow-unauthenticated --memory 1Gi --cpu 1 --concurrency 10 \
  --min-instances 0 --max-instances 3 --timeout 120 \
  --set-secrets GOOGLE_API_KEY=gemini-api-key:latest
```
Needs `run.googleapis.com`, `cloudbuild.googleapis.com`, `artifactregistry.googleapis.com`, `secretmanager.googleapis.com`; CI auth via `google-github-actions/auth` (WIF preferred over an SA JSON key).

**`render.yaml`** (fallback, repo root):

```yaml
services:
  - type: web
    name: wicketwise-api
    runtime: docker
    plan: free
    region: singapore
    dockerfilePath: ./python_backend/Dockerfile
    dockerContext: ./python_backend
    healthCheckPath: /docs
    envVars:
      - key: GOOGLE_API_KEY
        sync: false          # set in dashboard, never in git
      - key: ALLOWED_ORIGINS
        value: https://wicketwise.vercel.app
```

**`python_backend/fly.toml`** (fallback):

```toml
app = "wicketwise-api"
primary_region = "bom"
[build]
  dockerfile = "Dockerfile"
[http_service]
  internal_port = 8080
  force_https = true
  auto_stop_machines = "suspend"
  auto_start_machines = true
  min_machines_running = 0
[[vm]]
  size = "shared-cpu-1x"
  memory = "512mb"      # $3.69/mo, inside the $5 Free-plan allowance
```
`fly secrets set GOOGLE_API_KEY=...` then `flyctl deploy --remote-only` with `FLY_API_TOKEN`.

**HF Spaces README header** (only if you buy PRO) — first lines of `README.md`:
```yaml
---
title: WicketWise API
emoji: 🏏
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 8080
pinned: false
---
```

---

## Wiring the frontend to the backend

- Set **`BACKEND_URL=https://wicketwise-api-xxxx.a.run.app`** as a *server-only* env var in Vercel (Production + Preview). **Do not** use `NEXT_PUBLIC_` — that pins the URL into client JS and forces CORS.
- Replace every hardcoded `http://localhost:8000` / `127.0.0.1:8000` with `process.env.BACKEND_URL` read inside server components / route handlers / server actions, and delete or re-point `src/services/python-ai.ts` (`:5000/answer` does not exist on any deploy).
- Prefer a thin proxy route handler (`src/app/api/backend/[...path]/route.ts`) that forwards to `BACKEND_URL`. Then the browser only ever talks to the Vercel origin → **zero CORS config, backend URL never exposed, and you can add caching/rate limiting in one place.**
- Only if the browser must call the backend directly, add in `main.py`:
  ```python
  app.add_middleware(CORSMiddleware,
      allow_origins=os.environ["ALLOWED_ORIGINS"].split(","),  # exact https origins
      allow_credentials=False, allow_methods=["GET","POST"], allow_headers=["*"])
  ```
  Never `allow_origins=["*"]` together with credentials. Vercel preview URLs are per-deployment, so use `allow_origin_regex=r"https://.*-yourteam\.vercel\.app"` for previews.
- Cold-start UX: with Cloud Run/Fly the first request after idle costs seconds, with Render ~1 minute. Keep a `/health` endpoint and have the frontend fire it on page load so the model-building request isn't the one that pays the cold start. Avoid cron "keep-alive" pings on Render — they burn the 750 instance-hours and defeat the point.

## Secrets

- Rotate the two keys committed in ~6 backend files (`AIzaSyCG…`, `AIzaSyAm…`) **before** the first deploy — any PaaS build log, image layer, or public repo exposes them, and Google's key scanning will not save you. Restrict the new key to the Generative Language API in Cloud Console.
- Store one key per environment: Google Secret Manager → `--set-secrets` (Cloud Run), `fly secrets set`, Render dashboard with `sync: false`, Vercel Project → Environment Variables (for the Genkit `'use server'` flows, which need their own `GOOGLE_API_KEY` / `GEMINI_API_KEY` on the frontend side).
- Add a `.gitignore` (`__pycache__/`, `.env*`, `.next/`, `node_modules/`, `*.zip`) before wiring any CI, so the fix doesn't get re-broken.

## To verify yourself (automated fetches were blocked)

`huggingface.co/pricing`, `aistudio.google.com/docs/*` and `oracle.com/cloud/free` all return 403 to automated clients — the HF facts above come from the canonical `hub-docs` markdown that renders those pages, but confirm PRO's price and the exact Gemini Developer-API model ID in the browser.

## Sources

- https://vercel.com/docs/plans/hobby · https://vercel.com/docs/limits · https://vercel.com/docs/limits/fair-use-guidelines · https://vercel.com/legal/terms (§4 Hobby, non-commercial)
- https://www.netlify.com/pricing/ · https://docs.netlify.com/manage/billing/billing-for-credit-based-plans/credit-based-pricing-plans/
- https://developers.cloudflare.com/workers/platform/pricing/ · https://developers.cloudflare.com/workers/platform/limits/ · https://opennext.js.org/cloudflare
- https://raw.githubusercontent.com/huggingface/hub-docs/main/docs/hub/spaces-gpus.md · …/spaces-overview.md · …/spaces-sdks-docker.md · …/spaces-config-reference.md · …/spaces-github-actions.md
- https://render.com/docs/free · https://render.com/pricing · https://render.com/docs/docker
- https://docs.fly.io/about/pricing
- https://cloud.google.com/run/pricing · https://docs.cloud.google.com/free/docs/free-cloud-features · https://docs.cloud.google.com/run/docs/deploying-source-code
- https://northflank.com/pricing · https://www.koyeb.com/docs/reference/instances · https://www.koyeb.com/docs/build-and-deploy/deploy-with-git · https://www.koyeb.com/pricing
- https://railway.com/pricing · https://leapcell.io/pricing · https://modal.com/pricing · https://www.pythonanywhere.com/pricing/ · https://help.pythonanywhere.com/pages/ASGICommandLine/ · https://azure.microsoft.com/en-us/pricing/details/container-apps/
- https://docs.cloud.google.com/vertex-ai/generative-ai/docs/learn/model-versions (1.5-flash retirement)
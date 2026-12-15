# Stacker Stash — Coins, Paper Currency & Bullion Collection Tracker

**Status: Live in Production** — [stackerstash.com](https://stackerstash.com) · [System Status](https://stackerstash.com/status) · [Public Tools](https://stackerstash.com/tools/melt) · [Releases](https://github.com/Trec-TorConsulting/stackerstash/releases)

An enterprise-grade, multi-tenant SaaS & self-hosted PWA for collectors and precious-metals stackers. Catalog coins, paper banknotes, 1 kg copper bars, Geiger silver slabs, rounds, coin flips, and PCGS/NGC/PMG graded slabs in one unified vault.

> **New to Stacker Stash?** Read the [User Guide & Migration How-Tos](docs/USER_GUIDE.md) for step-by-step instructions on scanning items, configuring BYOK keys, and migrating from CoinSnap, Numista, or PCGS/NGC.

---

## Key Features

- **Unified Polymorphic Catalog**: Track Coins, Paper Currency, Bars/Ingots, Rounds, Graded Slabs, and Coin Flips with multi-photo attachments (obverse, reverse, slab label, assay, receipt).
- **Hierarchical Physical Containers**: Model your real-world storage (`Safe / Vault` → `Monster Box` → `Coin Tube` / `Binder`) with rolled-up item counts, melt value, and market value.
- **Live Spot Prices & Normalized Bullion Math**:
  - Fetches live quotes from `gold-api.com` for Gold (`XAU`), Silver (`XAG`), Platinum (`XPT`), Palladium (`XPD`), and Copper (`HG`, automatically converted from USD/lb to USD/troy oz).
  - Auto-refreshes on the Dashboard (with a one-click inline refresh icon) and via Celery Beat every 5 minutes.
  - Supports troy ounces (`ozt`), grams (`g`), kilograms (`kg`), and avoirdupois ounces (`oz`).
- **Multi-Platform CSV Migration Wizard**:
  - Auto-detects exports from **CoinSnap**, **Numista**, **PCGS/NGC Set Registry**, **Stacker Stash**, or custom spreadsheets.
  - Interactive column mapper with live sample preview, currency/metal/grade normalization, title synthesis, and optional best-effort photo URL importing.
- **Trading Cards & Collectible Cards**: First-class `CARD` category with card-specific specs (game, set, card number), PSA/BGS/CGC/SGC grading services and cert lookups, and card pricing sources (PriceCharting, Pokémon TCG API, TCGplayer, Collectr).
- **Goldbacks & Silverbacks**: Dedicated currency taxonomy with all official Goldback denominations and states, 24K `.9999` purity (1 Goldback = 1/1000 ozt), and live-spot melt pricing.
- **Local-First OCR & Intake**: Server-side RapidOCR (`rapidocr-onnxruntime`) reads slab labels and cert numbers before any cloud call, with a client-side Vision worker, per-photo caching, and a deferred AI-enrichment queue for fast bulk intake.
- **Vision AI & Valuation Waterfall (BYOK)**:
  - **Vision AI**: Workspace Bring-Your-Own-Key **Gemini Vision** primary with automatic fallback to **OpenAI**, **Anthropic Claude**, **Groq**, **OpenRouter**, and self-hosted **Ollama** vision models, plus manual entry.
  - **Collector Pricing**: PCGS cert lookup, Greysheet CDN (BYOK), NumisMedia FMV, Numista, eBay sold/active comps, official cert verification URLs (PCGS, NGC, PMG, PCGS Banknote, CACG, ANACS), and clearly labeled AI Estimates (`is_estimate=true`).
  - **All 20 BYOK providers** (encrypted at rest, per-vault override or inherited from your Default vault): `GEMINI`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `PCGS`, `GREYSHEET_KEY`, `GREYSHEET_TOKEN`, `NUMISTA_KEY`, `NUMISMEDIA_KEY`, `EBAY_CLIENT_ID`, `EBAY_CLIENT_SECRET`, `PRICECHARTING_API_KEY`, `PSA_API_TOKEN`, `POKEMON_TCG_API_KEY`, `TCGPLAYER_CLIENT_ID`, `TCGPLAYER_CLIENT_SECRET`, `COLLECTR_API_KEY`, `OLLAMA_URL`, `OLLAMA_MODEL`.
- **Multiple & Shared Vaults, Roles and Billing**: Isolated multi-vault workspaces, role-based sharing (`OWNER` / `EDITOR` / `VIEWER`) with invite links, and tiered plans (Free, Plus, Unlimited, Dealer Pro, Dedicated Server) with Monthly/Annual billing, Stripe Checkout & Billing Portal. Self-hosters can disable paywalls with `BILLING_ENFORCE_TIERS=false`.
- **Native Mobile App (`mobile/`)**: React Native iOS & Android client with a guided camera, offline queue, vault/portfolio parity, and secure-store sessions. Local Xcode / Android builds only — see [`mobile/README.md`](mobile/README.md).
- **Portfolio Analytics & Reporting**: Total Market vs. Melt Value, Cost Basis & Unrealized P&L, Gold/Silver Ratio (GSR), Average Cost per Troy Oz (DCA), Top Valuable Items, CSV/JSON exports, and print-ready Insurance Reports.

---

## Architecture

- **Backend (`backend/`)**: Django 5 + Django Ninja (OpenAPI 3.1 at `/api/v1/docs`) + PostgreSQL (or SQLite for local dev) + Celery/Redis + Django Admin at **`/super-admin/`** (operator superusers only).
- **Frontend (`frontend/`)**: React 19 + TypeScript + Vite + Tailwind CSS v4 + TanStack Query + `vite-plugin-pwa`. The in-app **Global Admin Portal** lives at **`/admin`** (React route for Global Admins) and is distinct from Django Admin (`/super-admin/`).
- **Mobile (`mobile/`)**: React Native + React Navigation + TanStack Query (iOS & Android); local Xcode / Android Studio builds.
- **K3s Deployment**: Live release is Helm chart `~/Projects/Personal/HomeLab-Redo/stackerstash` (namespace `stackerstash`, hosts `stackerstash.com` and `www`). This repo's `deploy/chart/` is a sketch and must not be installed over that release. Deploy contract: [`openspec/specs/k3s-deployment/spec.md`](openspec/specs/k3s-deployment/spec.md).

---

## Quick Start

### Option 1: Full Stack via Docker Compose
```bash
cp .env.example .env
docker compose up --build
```
- Frontend PWA: `http://localhost:8080`
- Backend API & OpenAPI Docs: `http://localhost:8000/api/v1/docs`
- Django Admin (operators): `http://localhost:8000/super-admin/`
- Global Admin Portal (in-app, Global Admins): `http://localhost:8080/admin`

### Option 2: Local Development

**Backend:**
```bash
cd backend
uv sync
.venv/bin/python manage.py migrate
.venv/bin/python manage.py createsuperuser   # optional, for /super-admin/
.venv/bin/python manage.py runserver 8000
```

**Frontend PWA:**
```bash
cd frontend
npm install
npm run dev
```

**Mobile app (local device):**
```bash
cd mobile
npm install
npm start
# first native install, or after native dep changes:
npx expo run:ios --device
# later JS-only refresh from repo root:
# make ios-install
```

---

## Testing & Verification

Run the combined security, static analysis, and coverage gate (backend 100% line + branch, frontend 100% lines/statements/functions with a branch threshold, mobile Jest with `coverageThreshold`) from the repository root:

```bash
bash scripts/security_and_coverage.sh
```

Or run the individual checks per service:

```bash
# Backend lint, SAST, dependency audit, deploy security check & 100% coverage tests
cd backend
.venv/bin/ruff check .
.venv/bin/bandit -r apps config -q
.venv/bin/pip-audit
DJANGO_DEBUG=false \
  DJANGO_SECRET_KEY="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(50))')" \
  DJANGO_ALLOWED_HOSTS=localhost \
  FIELD_ENCRYPTION_KEY="$(.venv/bin/python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')" \
  .venv/bin/python manage.py check --deploy --fail-level WARNING
.venv/bin/pytest --cov=apps --cov=config --cov-branch --cov-report=term-missing --cov-fail-under=100

# Frontend dependency audit, typecheck, 100% coverage Vitest & production build
cd frontend
npm audit --audit-level=high
npx tsc --noEmit
npm run test:coverage
npm run build

# Mobile audit, typecheck & Jest coverage
cd mobile
npm audit --audit-level=high
npx tsc --noEmit
npm test -- --ci --coverage

# Helm chart validation (sketch only — do not install this chart on the cluster)
helm lint deploy/chart
helm template stackerstash deploy/chart > /dev/null
```

---

## Deploy to K3S

Local dev stays on SQLite or Docker Compose. Production data is database `stackerstash` on the cluster Postgres. Do not point a laptop `DATABASE_URL` at that server.

The installed chart is `~/Projects/Personal/HomeLab-Redo/stackerstash`. Build the images here, then upgrade that release. `deploy/chart/` still points at `registry.homelab.local`, `traefik/traefik-gateway`, and `redis.redis.svc`.

The chart pins image tags in `~/Projects/Personal/HomeLab-Redo/stackerstash/values.yaml`. Helm does not pick up a new tag on its own, so a release needs three steps: build and push both images under a new version, write that version into the `image:` lines in `values.yaml`, and commit that file in HomeLab-Redo before the upgrade. An upgrade with unchanged tags quietly redeploys the old images.

Check Colima before building. The default profile is an aarch64 VM with Rosetta. Build arm64 natively and amd64 with `--builder default` so Rosetta translates x86_64. Do not use the `multiarch` buildx builder: its QEMU emulator segfaults `uv`, and the backend pods run on amd64 nodes.

```bash
colima list
colima status

cd ~/Projects/Personal/Stackers-coins-paper-collection-tracking

# Next release version, for example 0.1.36. Each image has its own tag in values.yaml;
# the examples use the same $TAG for both.
export TAG=<next-version>

docker buildx build --builder default --platform linux/arm64 --push \
  -t registry.maddscientist.com/stackerstash-backend:$TAG-arm64 \
  -f backend/Dockerfile backend
docker buildx build --builder default --platform linux/amd64 --push \
  -t registry.maddscientist.com/stackerstash-backend:$TAG-amd64 \
  -f backend/Dockerfile backend
docker buildx imagetools create \
  -t registry.maddscientist.com/stackerstash-backend:$TAG \
  registry.maddscientist.com/stackerstash-backend:$TAG-arm64 \
  registry.maddscientist.com/stackerstash-backend:$TAG-amd64

docker buildx build --builder default --platform linux/arm64 --push \
  -t registry.maddscientist.com/stackerstash-frontend:$TAG-arm64 \
  -f frontend/Dockerfile frontend
docker buildx build --builder default --platform linux/amd64 --push \
  -t registry.maddscientist.com/stackerstash-frontend:$TAG-amd64 \
  -f frontend/Dockerfile frontend
docker buildx imagetools create \
  -t registry.maddscientist.com/stackerstash-frontend:$TAG \
  registry.maddscientist.com/stackerstash-frontend:$TAG-arm64 \
  registry.maddscientist.com/stackerstash-frontend:$TAG-amd64

# Set both image tags in HomeLab-Redo/stackerstash/values.yaml to $TAG, commit that file, then:
helm upgrade --install stackerstash ~/Projects/Personal/HomeLab-Redo/stackerstash -n stackerstash \
  --rollback-on-failure --timeout 10m
kubectl rollout status deployment/stackerstash-backend -n stackerstash
kubectl rollout status deployment/stackerstash-frontend -n stackerstash
```

`--rollback-on-failure` replaces the deprecated `--atomic` flag in Helm 4. It rolls the release back if the upgrade fails, and it makes Helm wait for resources to become ready.

If `docker buildx --push` cannot reach `registry.maddscientist.com` (`192.168.4.7:443`), export an OCI archive and push it with `skopeo` from the Mac. Leave Secret `stackerstash-secrets` in place. Full rules, including TLS and the `/media` production gap, are in [`openspec/specs/k3s-deployment/spec.md`](openspec/specs/k3s-deployment/spec.md).

---

## OpenSpec Workflow & Documentation

Active changes live under `openspec/changes/`; completed changes are archived under `openspec/changes/archive/` and their requirements are folded into `openspec/specs/`:
- [`openspec/specs/k3s-deployment/spec.md`](openspec/specs/k3s-deployment/spec.md) — How production on K3S is actually deployed
- [`openspec/specs/catalog-migration-importer/spec.md`](openspec/specs/catalog-migration-importer/spec.md) — Multi-platform CSV migration wizard (CoinSnap, Numista, PCGS/NGC)
- [`openspec/specs/native-mobile-client/spec.md`](openspec/specs/native-mobile-client/spec.md) — Native iOS/Android client
- [`openspec/specs/quality-and-security-assurance/spec.md`](openspec/specs/quality-and-security-assurance/spec.md) — Coverage and security gates
- [`openspec/specs/user-documentation/spec.md`](openspec/specs/user-documentation/spec.md) — User guide and README requirements
- [`openspec/changes/archive/`](openspec/changes/archive/) — Historical changes such as `2026-11-13-mvp-core-platform`, `2026-11-13-migration-csv-importer`, and `2026-11-13-user-docs-and-howtos`

Validate specs anytime with:
```bash
openspec validate --all --strict
```

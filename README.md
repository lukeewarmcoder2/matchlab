# MatchLab — Production-Grade 18+ Compatibility-Matching Web App

MatchLab is a full-stack, science-backed 18+ compatibility-matching web application for **DATING** and **FRIENDSHIP**, built with **Python 3.12**, **FastAPI (async)**, **SQLAlchemy 2.0 + asyncpg**, **Alembic**, **Pydantic v2**, **Vectorized NumPy**, **PostgreSQL 16**, **Redis 7**, and **Next.js 14 (App Router, TypeScript strict, Tailwind, React Query, Zod)**.

## Architecture Overview (14 Lines)
1. **Client Layer**: Next.js 14 App Router (`strict` TypeScript, Tailwind CSS, React Query, Zod) communicates with `/api/v1` REST and `/api/v1/chat/ws/{match_id}` WebSocket endpoints.
2. **Edge & Security Middleware**: Enforces strict CSP (`frame-ancestors 'none'`), `SameSite=Strict` cookies, double-submit CSRF tokens (`X-CSRF-Token`), and zero-PII structured JSON request logging.
3. **Authentication**: Argon2id password hashing, 15-minute JWT access tokens, and rotating refresh token families in `httpOnly Secure SameSite=Strict` cookies with automatic token-reuse family revocation.
4. **Rate Limiting**: Atomic Redis Lua sliding-window limiters protect `/auth`, `/swipes`, `/chat`, and `/reports`, paired with exponential login lockout backoff.
5. **Layered Backend**: FastAPI Routers -> Domain Services (`AuthService`, `MatchingService`, `StubPhotoModerationService`) -> Async SQLAlchemy 2.0 Repositories (`MatchingRepository`).
6. **Candidate Pipeline (Stage 1 — SQL Hard Filters)**: Parameterized SQLAlchemy queries filter active/verified 18+ users by bidirectional gender/`interested_in`, mutual age range, coarse geohash bounding box, intent overlap (`DATING | FRIENDSHIP | BOTH`), blocks/swipes exclusions, and opt-in private height/weight bounds.
7. **Candidate Pipeline (Stage 2 — Pure Vectorized NumPy Engine)**: `score_candidates_vectorized` computes directional scores $A \to B$ and $B \to A$ using directional viewer tag coverage ($\sum \min(w_A,w_B)/\sum w_{\text{viewer}}$) with dynamic missing-data weight renormalization, directional dealbreaker zeroing, and mutual geometric mean $\sqrt{S(A\to B)\cdot S(B\to A)}$.
8. **Caching & Performance**: Top-N matches per user are precomputed in <200 ms for 10,000 candidates (benchmarked via scripts/seed.py) and cached in Redis (`matchlab:top_matches:{user_id}`), invalidating automatically on questionnaire updates.
9. **Media & Privacy**: Uploaded photos are validated, stripped of all EXIF/GPS metadata, re-encoded to WebP, and passed through `PhotoModerationProvider`. Private height/weight are encrypted at rest and never used in compatibility scoring.

## Quick Start (Docker Compose)

```bash
cp .env.example .env
docker compose up --build -d
```

- **Backend OpenAPI Docs**: `http://localhost:8000/docs`
- **Health Check**: `http://localhost:8000/health`
- **Frontend App**: `http://localhost:3000`

## Running Tests, Typechecks & 10k-Candidate Benchmark

```bash
cd backend
pytest -v
python3 scripts/seed.py --benchmark-only
ruff check .
mypy --strict app tests scripts
```

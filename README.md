# AI Success Insights Dashboard perfect!!!

> An explainable Customer Success analytics dashboard for exploring account health, renewal risk, and portfolio performance.

AI Success Insights turns account and usage data into a portfolio view. Upload a CSV or generate sample data, inspect account metrics, understand health-score drivers, and request AI-assisted summaries.

**Portfolio demonstration project — not a production-ready multi-tenant SaaS product.** Project documentation states that authentication and per-user data isolation are not implemented. Do not upload confidential customer information or personal data.

## Capabilities

- CSV ingestion for account, adoption, support, and commercial metrics.
- Explainable account health scoring with Green, Amber, and Red buckets.
- Portfolio dashboard visualizations and account-level views.
- Filtering, sorting, and pagination for account lists.
- Contextual Customer Success playbooks.
- Optional OpenAI-powered summaries and recommendations.
- Next.js frontend with a FastAPI + SQLModel backend.
- Local development using Docker Compose.

AI output depends on a configured provider key and should be reviewed by a human.

## Technology

| Area | Technologies |
|---|---|
| Frontend | Next.js 16.5, React 19.2, TypeScript |
| UI | Tailwind CSS 4, Radix UI, Recharts, Lucide |
| Backend | Python 3.12, FastAPI, SQLModel, Pydantic |
| Data processing | Pandas |
| Database | SQLite in supplied Docker Compose configuration; PostgreSQL driver included |
| AI | OpenAI Python SDK (optional) |
| Local orchestration | Docker Compose |

## Architecture

    Browser
      |
      v
    Next.js application (App Router / Server Actions)
      | Server-side request over the Compose network
      v
    FastAPI service
      ├── CSV ingestion and validation
      ├── Account and metric persistence
      ├── Explainable health scoring
      ├── Playbook recommendations
      └── Optional AI insight generation
             |
             v
         SQLModel database

The main dashboard workflows use Next.js Server Actions to call FastAPI from the server, so the Docker-only backend hostname is not exposed to the browser. A same-origin /api rewrite is also configured for the shared API client. In Docker Compose, BACKEND_API_URL must be present both at build time (for the rewrite configuration) and at runtime (for Server Actions). The supplied Compose setup exposes the frontend on port 3000 and backend on port 8000.

## Repository layout

    .
    ├── backend/
    │   ├── app/
    │   │   ├── main.py            # FastAPI routes and app setup
    │   │   ├── models.py          # SQLModel data models
    │   │   ├── database.py        # Database engine and sessions
    │   │   ├── health_scoring.py  # Explainable health calculations
    │   │   ├── playbooks.py       # Contextual recommendations
    │   │   └── ai_service.py      # Optional AI integration
    │   ├── Dockerfile
    │   └── requirements.txt
    ├── frontend/
    │   ├── src/app/               # Next.js App Router
    │   ├── src/components/
    │   ├── src/lib/
    │   └── package.json
    ├── docker-compose.yml
    ├── docker-compose.dev.yml
    ├── .env.example
    ├── sample_upload.csv
    └── SECURITY_COMPLIANCE.md

## Run locally with Docker Compose

Prerequisites: Docker Desktop or Docker Engine with the Compose plugin.

Create a local .env file at the repository root:

    OPENAI_API_KEY=

The supplied Compose configuration uses SQLite by default. The OpenAI key is optional for AI-assisted insights. Never commit real credentials. For running the frontend directly with `npm run dev`, create `frontend/.env.local` from `frontend/.env.example` and set `BACKEND_API_URL=http://127.0.0.1:8000`. Docker Compose supplies `BACKEND_API_URL=http://backend:8000` to the frontend build and runtime.

Start the application:

    docker compose up --build

Open:
- Frontend: http://localhost:3000
- Backend API: http://localhost:8000
- API documentation: http://localhost:8000/docs

Stop services:

    docker compose down

The default Compose configuration declares a named volume for backend data. Removing volumes is destructive to local database state; do not use docker compose down -v unless you intend to delete it.

### Development mode

    docker compose -f docker-compose.dev.yml up --build

## CSV input

A sample dataset is provided at sample_upload.csv. The backend ingestion endpoint requires at least these columns:

- name
- arr
- segment

Additional columns can supply industry, region, renewal date, customer success owner, adoption, support, and commercial metrics. Use the sample file and live API documentation as the source of truth for the accepted schema.

## Health scoring and AI

Health scoring is implemented in backend/app/health_scoring.py. It is an application-defined calculation; interpret scores using the factors and weights in that module. AI-generated insights are an optional supporting layer, not the source of truth for account health.

This README intentionally makes no benchmark-accuracy, hallucination-reduction, or model-version claims. Those require reproducible evaluation evidence and a pinned model configuration.

## Security and production limitations

CSV ingestion rejects files larger than 10 MB (HTTP 413). The application-level limit should also be matched by the reverse proxy or hosting platform's request-body limit. The current project documentation identifies these limitations:

- No authentication or authorization boundary.
- Shared data environment; uploads and changes may be visible to other users of the same deployment.
- The destructive `/ingest/generate-mock` endpoint is disabled by default. Only isolated demo deployments should explicitly set `ENABLE_DEMO_DATA_ENDPOINT=true`; never enable it on a deployment containing real customer data.
- No tenant isolation suitable for confidential customer data.
- Production hardening remains necessary, including rate limiting, monitoring, audit logging, security headers, and LLM input/output safeguards.

See SECURITY_COMPLIANCE.md for the project's security assessment and hardening plan. It is a project artifact, not an independent security certification.

## Quality checks

Backend dependencies are pinned in `backend/requirements.txt`; test dependencies are in `backend/requirements-dev.txt`.

Run backend unit tests:

    cd backend
    pip install -r requirements-dev.txt
    python -m pytest -q tests

The current backend unit tests cover score normalization, health-score boundaries, deterministic playbook recommendations, and CSV upload size/filename validation.

The frontend now uses Next.js 16.5.3, React 19.2.2, ESLint 10.17.0, and a native flat ESLint config. The latest dependency audit reports zero known npm vulnerabilities.

Frontend checks:

    cd frontend
    npm ci
    npm run lint
    npm run build

GitHub Actions has completed the current PR checks successfully: backend syntax checks and unit tests passed (**9 passed, 7 warnings**); frontend dependency installation, lint, and Next.js production build passed; both backend and frontend Docker image builds passed. The npm audit reported **0 known vulnerabilities**. ESLint reported a non-blocking React effect/state warning, and npm emitted peer-dependency warnings because ESLint 10 is newer than the peer range declared by some Next.js ESLint plugins. API-level integration and frontend end-to-end coverage remain future work.

## Roadmap

- Add authentication, authorization, and account-level tenant isolation.
- Expand CSV schema validation, verify upload limits at the hosting layer, and improve safer error reporting.
- Expand backend tests to cover CSV ingestion, persistence, and API edge cases.
- Add frontend component and end-to-end tests, plus TypeScript type-checking.
- Add privacy-safe screenshots and a reproducible demo walkthrough.

## License

See LICENSE for the repository's license terms.


## Demo data safety

The destructive `/ingest/generate-mock` endpoint is disabled by default. It deletes all existing account, daily-metric, and health-snapshot records before generating sample data. To enable it for a disposable local database only, set both `ENABLE_DEMO_DATA_ENDPOINT=true` and `APP_ENV=development` (or `APP_ENV=local`). The endpoint remains disabled when `APP_ENV` is unset or set to a production value, even if the enable flag is accidentally present. Never enable it against a database containing real customer data. This endpoint is not an authenticated administrative operation; the environment guard is a safety barrier, not a substitute for authentication and authorization.

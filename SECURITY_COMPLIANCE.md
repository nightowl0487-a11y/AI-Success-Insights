# Security Review and Production Readiness

## Scope and status

This repository is a portfolio demonstration, not a production-ready multi-tenant SaaS application. This document describes the controls that are actually present in the repository and the gaps that must be closed before handling real customer information.

**No independent penetration test, compliance audit, or security certification has been performed.** References to OWASP below are a review checklist, not a claim of compliance.

## Current implementation

- FastAPI validates request payloads using Pydantic/SQLModel schemas.
- Database access uses SQLModel/SQLAlchemy rather than building SQL statements from user input.
- The backend CORS middleware uses explicit origins. CORS is a browser policy, not authentication or authorization.
- The Next.js application uses Server Actions for key workflows and keeps the backend service URL on the server for those requests. This hides an internal service address from browser code; it does not authenticate callers or authorize access to records.
- The supplied Docker Compose configuration uses a persistent SQLite volume by default. PostgreSQL support in dependencies does not mean a production PostgreSQL deployment has been provisioned or tested.
- OpenAI integration is optional and requires a server-side API key.

## Critical limitations

- **No authentication or authorization:** API operations are not protected by user identity or role checks.
- **No tenant isolation:** the application uses one shared dataset. Uploads, edits, account details, and generated insights may be visible to other users of the same deployment.
- **No production access boundary:** Server Actions and CORS do not prevent direct API access or protect shared records.
- **No demonstrated rate limiting or abuse protection:** public endpoints, CSV ingestion, and AI-backed operations need request limits and monitoring.
- **No independent security certification:** this project has not been assessed for SOC 2, ISO 27001, GDPR compliance, or equivalent standards.
- **No verified production infrastructure in this repository:** diagrams or examples of AWS, Vercel, or database services are deployment concepts unless separately provisioned and tested.

Do not upload confidential customer data, personal data, credentials, or regulated information to a public or shared deployment of this demo.

## OWASP-oriented review checklist

| Area | Current assessment |
|---|---|
| Broken access control | Not addressed: no authenticated user context or tenant isolation |
| Cryptographic failures | API keys should remain server-side; production transport and secret management must be configured by the operator |
| Injection | ORM and schema validation reduce common risks; they do not replace security testing |
| Insecure design | Shared data and unauthenticated mutations are known demo limitations |
| Security misconfiguration | CORS is explicitly configured; deployment origins and secrets still require environment-specific review |
| Vulnerable components | CI dependency audit reports known package advisories; repeat scans before releases |
| Identification and authentication failures | Not addressed: no real user authentication |
| Software and data integrity failures | CI builds and tests exist; deployment provenance and data integrity controls need review |
| Logging and monitoring failures | Production-grade audit logging, alerting, and incident response are not established |
| SSRF | Review every server-side URL fetch and restrict destinations before production use |

## Required production work

1. Implement server-enforced authentication and authorization.
2. Add tenant ownership to every account, metric, upload, insight, and related database query; enforce it in the backend.
3. Add database migrations and a production database configuration with backups and restore testing.
4. Keep the 10 MB CSV application limit aligned with reverse-proxy request-body limits; add strict CSV schema/content validation, request timeouts, rate limiting, and abuse controls.
5. Add structured logs, audit trails, monitoring, alerting, and a documented incident-response process.
6. Review AI prompt-injection exposure, sensitive-data handling, retention, and output validation.
7. Configure production secrets and TLS at the hosting layer; verify CORS against the actual deployed frontend origins.
8. Run automated security tests and an independent security review before accepting real customer data.

## Validation performed in this repository

The GitHub Actions workflow runs backend syntax/unit checks, frontend lint/build, and Docker image builds. Passing CI verifies those defined checks only. It does not establish authentication, tenant isolation, deployment security, regulatory compliance, or resistance to penetration testing.

## Safe use

Use synthetic or non-sensitive sample data only. Treat the running application as a shared demonstration environment until the production work above is completed and independently verified.

## Database schema lifecycle (verified repository behavior)

The current backend startup path calls `SQLModel.metadata.create_all(engine)`. The repository does not contain an Alembic configuration, versioned migration scripts, or a migration history table. This creates missing tables for a fresh database; it is not a versioned schema migration system and should not be treated as a mechanism for safely upgrading an existing production database when models change.

Before any production deployment that changes the schema:

1. Introduce a versioned migration system and commit reviewed migration scripts.
2. Test both a fresh database install and an upgrade from a copy of the previous schema with representative data.
3. Define and test any data backfill, uniqueness, foreign-key, and index changes; do not silently discard or arbitrarily select legacy records.
4. Take a verified backup and test restoration before applying production migrations.
5. Run migrations as an explicit release step with a documented rollback or forward-fix plan, rather than assuming application startup will migrate existing tables.

No production database migration or backup/restore test has been performed as part of this repository review.

## AI input trust and diagnostic logging

Account names, regions, risk-factor labels, imported portfolio values, and other text derived from CSV or stored records are untrusted input when included in AI prompts. The application-level system instructions now explicitly tell the model to treat these values as data rather than instructions. This is a defense-in-depth prompt measure only; it does not reliably prevent prompt injection or replace authorization, input validation, output validation, or human review.

AI prompt text, model responses, and failed model output are intentionally not written to application debug logs because they can contain imported business or customer information. Operators should still review hosting-provider request logs, exception reporting, tracing, and third-party AI-provider retention settings before using any non-synthetic data. This code change does not establish a data-retention guarantee or prove that all infrastructure logs are free of sensitive data.

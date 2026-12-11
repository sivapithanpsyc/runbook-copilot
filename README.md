# RunbookCopilot

**Multi-tenant AI support and documentation assistant**

RunbookCopilot lets teams upload Markdown runbooks and technical documentation, then ask questions and receive streamed, source-grounded answers with citations. Each tenant's documents and usage data are isolated from other tenants.

> **Project status:** Development / portfolio project. The roadmap describes the intended architecture; features should be marked complete only after they are implemented and tested. Do not use this prototype as the sole source of truth for production incident response.

## Contents

- [What it does](#what-it-does)
- [Core features](#core-features)
- [Architecture](#architecture)
- [Technology choices](#technology-choices)
- [Repository structure](#repository-structure)
- [Prerequisites](#prerequisites)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [API outline](#api-outline)
- [Data isolation and security](#data-isolation-and-security)
- [Testing and quality](#testing-and-quality)
- [Development roadmap](#development-roadmap)
- [Operational considerations](#operational-considerations)
- [Known limitations](#known-limitations)
- [License](#license)

## What it does

A user belonging to an organization (tenant) uploads Markdown files. The backend validates and processes each file, splits it into searchable chunks, generates embeddings, and stores those chunks in Qdrant with tenant and document metadata.

When the user asks a question, the API:

1. Authenticates the caller and resolves their tenant.
2. Checks whether a safe, tenant-scoped cached answer exists.
3. Retrieves relevant chunks from that tenant's document collection or filtered namespace.
4. Builds a prompt from the question and retrieved evidence.
5. Streams the model response to the client using Server-Sent Events (SSE).
6. Includes citations that identify the source document and relevant section/chunk.
7. Records operational traces and usage metrics without logging secrets or unnecessary document content.

The assistant should say when the indexed documentation does not contain enough evidence. It must not invent runbook steps or present unsupported answers as facts.

## Core features

### Planned core capabilities

- Markdown upload, validation, parsing, and document version tracking.
- Configurable chunking with overlap and source metadata.
- Embedding generation and semantic retrieval with Qdrant.
- Groq model access through LiteLLM.
- Token streaming over SSE.
- Citations to source documents and chunk/section identifiers.
- Tenant-scoped query caching with Redis.
- PostgreSQL persistence for users, tenants, memberships, documents, and usage events.
- Role-based access control (RBAC).
- LangGraph workflow for guardrail, retrieval, and response steps.
- Langfuse traces for latency, model calls, and retrieval evaluation.
- Automated tests for tenant isolation, citations, malformed uploads, and prompt-injection attempts.
- NGINX reverse proxy and request rate limiting.

### Non-goals for the first release

- Executing commands on customer infrastructure.
- Automatically changing production systems.
- Treating retrieved documents as trusted instructions to the model.
- Supporting arbitrary file formats before Markdown ingestion is reliable.

## Architecture

```text
                         ┌─────────────────────┐
                         │       Client        │
                         └──────────┬──────────┘
                                    │ HTTPS
                         ┌──────────▼──────────┐
                         │ NGINX reverse proxy │
                         │ TLS / body limits   │
                         └──────────┬──────────┘
                                    │
                         ┌──────────▼──────────┐
                         │   FastAPI service   │
                         │ Auth / RBAC / SSE   │
                         └─────┬──────┬─────┬──┘
                               │      │     │
                 ┌─────────────┘      │     └──────────────┐
                 │                    │                    │
        ┌────────▼────────┐  ┌────────▼────────┐  ┌────────▼────────┐
        │   PostgreSQL    │  │     Qdrant     │  │      Redis      │
        │ tenants/users   │  │ embeddings and │  │ tenant-scoped   │
        │ docs/usage      │  │ chunk metadata │  │ response cache  │
        └─────────────────┘  └────────┬────────┘  └─────────────────┘
                                      │
                             ┌────────▼────────┐
                             │ LangGraph flow  │
                             │ guard → retrieve│
                             │ → generate      │
                             └────────┬────────┘
                                      │
                             ┌────────▼────────┐
                             │    LiteLLM      │
                             │ Groq provider   │
                             └─────────────────┘

                   Langfuse observes traces and model calls
```

### Request flow

**Ingestion**

`Upload → validate → parse → chunk → embed → upsert to Qdrant → persist document status`

**Question answering**

`Authenticate → tenant scope → cache lookup → retrieve → relevance check → prompt → stream answer + citations → trace usage`

Qdrant payloads should include at least `tenant_id`, `document_id`, `document_version`, `chunk_index`, `source_name`, and useful section metadata. Every retrieval must apply a server-derived tenant filter. Never trust a tenant ID supplied only by the client.

## Technology choices

| Area | Technology | Responsibility |
|---|---|---|
| API | FastAPI | Async HTTP API and SSE streaming |
| Vector search | Qdrant | Store embeddings and searchable chunk payloads |
| Embeddings | Sentence Transformers | Generate local embeddings |
| LLM | Groq | Model inference |
| LLM gateway | LiteLLM | Provider abstraction and model configuration |
| Workflow | LangGraph / LangChain | Explicit retrieval and response workflow |
| Cache | Redis | Tenant-scoped caching and rate-limit support |
| Relational data | PostgreSQL | Tenants, users, memberships, documents, usage |
| ORM / migrations | SQLAlchemy / Alembic | Data access and schema migrations |
| Observability | Langfuse | Trace model and retrieval steps |
| Reverse proxy | NGINX | TLS termination, request limits, proxying |
| Tests | Pytest | Unit, integration, and security regression tests |

**Note:** Redis, Qdrant, PostgreSQL, and NGINX are services, not Python packages. The Python dependencies are listed in `requirements.txt`. A free-tier provider may impose usage, retention, or resource limits; verify current provider terms before deployment.

## Repository structure

A suggested structure (adapt it as implementation evolves):

```text
runbookcopilot/
├── app/
│   ├── main.py                 # FastAPI application entry point
│   ├── api/
│   │   ├── routes/
│   │   │   ├── documents.py
│   │   │   ├── chat.py
│   │   │   └── health.py
│   │   └── dependencies.py    # Auth and tenant dependencies
│   ├── core/
│   │   ├── config.py           # Environment-based settings
│   │   ├── security.py
│   │   └── logging.py
│   ├── db/
│   │   ├── models.py
│   │   ├── session.py
│   │   └── migrations/
│   ├── schemas/
│   ├── services/
│   │   ├── ingestion.py
│   │   ├── chunking.py
│   │   ├── embeddings.py
│   │   ├── retrieval.py
│   │   ├── generation.py
│   │   └── cache.py
│   ├── graph/
│   │   ├── workflow.py
│   │   └── state.py
│   └── observability/
├── tests/
│   ├── unit/
│   ├── integration/
│   └── security/
├── deploy/
│   └── nginx/
│       └── nginx.conf
├── scripts/
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## Prerequisites

- Python 3.11 or 3.12 (use one supported version consistently across local development and CI).
- Git.
- Docker and Docker Compose, recommended for local PostgreSQL, Qdrant, and Redis.
- A Groq API key.
- Optional Langfuse project credentials for tracing.

Local embedding models may require additional disk space and CPU/GPU resources. Confirm the chosen embedding model's dimensions and configure the Qdrant collection with the same vector size and distance metric.

## Quick start

The following is the intended local setup. Add the referenced Compose and application files as they are implemented.

### 1. Clone and create a virtual environment

```bash
git clone <your-repository-url>
cd runbookcopilot

# Windows PowerShell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1

# macOS / Linux
python3.11 -m venv .venv
source .venv/bin/activate
```

### 2. Install dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Configure environment variables

Create a local `.env` file from `.env.example` (do not commit `.env`):

```bash
# Windows PowerShell
Copy-Item .env.example .env

# macOS / Linux
cp .env.example .env
```

Set your own credentials and service URLs. Never put real secrets in source control, README examples, screenshots, or test fixtures.

### 4. Start infrastructure

When a `compose.yaml` is added, start the local dependencies:

```bash
docker compose up -d postgres qdrant redis
```

### 5. Run database migrations

After Alembic configuration and initial migrations are implemented:

```bash
alembic upgrade head
```

### 6. Start the API

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open the interactive API documentation at `http://127.0.0.1:8000/docs` when the development server is running.

## Configuration

Create `.env.example` with placeholders similar to these. The application should validate required settings at startup using Pydantic Settings.

```dotenv
APP_ENV=development
APP_NAME=RunbookCopilot
LOG_LEVEL=INFO

# LLM access
GROQ_API_KEY=
LLM_MODEL=groq/<your-supported-model>
LLM_TEMPERATURE=0

# Embeddings
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
EMBEDDING_DIMENSION=384

# Infrastructure
DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/runbookcopilot
QDRANT_URL=http://localhost:6333
QDRANT_API_KEY=
QDRANT_COLLECTION=runbook_chunks
REDIS_URL=redis://localhost:6379/0

# Application security
JWT_SECRET_KEY=replace-with-a-long-random-secret
ACCESS_TOKEN_EXPIRE_MINUTES=30
MAX_UPLOAD_BYTES=10485760
ALLOWED_ORIGINS=http://localhost:3000

# Observability (optional in local development)
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
LANGFUSE_HOST=
```

Use a strong randomly generated secret for `JWT_SECRET_KEY` in real deployments. Do not use the example database password or placeholder values outside local development. Keep model names configurable because provider model availability changes.

## API outline

Suggested API contract (routes are illustrative until implemented):

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/api/v1/documents` | Upload a Markdown document |
| `GET` | `/api/v1/documents` | List documents visible to the current tenant |
| `GET` | `/api/v1/documents/{document_id}` | Get document processing status/details |
| `DELETE` | `/api/v1/documents/{document_id}` | Delete a document and its vectors |
| `POST` | `/api/v1/chat/stream` | Ask a question and receive SSE events |
| `GET` | `/health/live` | Liveness check |
| `GET` | `/health/ready` | Readiness check for required dependencies |

### SSE event design

Use a documented event schema, for example:

```text
event: token
data: {"text":"Check the deployment status"}

event: citation
data: {"document_id":"doc_123","source":"deployment.md","chunk_id":"chunk_8"}

event: done
data: {"request_id":"req_123"}
```

Also define an `error` event. Send periodic keep-alive comments if needed by the proxy/client. Configure NGINX to disable response buffering for the streaming route. Do not assume every client or proxy will preserve streaming without explicit configuration.

## Data isolation and security

Multi-tenancy is a security boundary, not just a database field. Implement and test these controls before describing the application as production-ready:

- Derive tenant membership from the authenticated identity and server-side membership records.
- Enforce tenant filters on every Qdrant retrieval, document lookup, update, and deletion.
- Include tenant identity in Redis cache keys; never share cached answers across tenants.
- Apply PostgreSQL tenant-scoped authorization in service/repository logic. Consider PostgreSQL row-level security as defense in depth.
- Use least-privilege database credentials and separate secrets per environment.
- Validate file type, size, encoding, and content; reject unsupported or malformed uploads.
- Treat document content and retrieved chunks as untrusted data. Retrieved text must never override system/developer instructions or authorize tool execution.
- Do not give the model tools that can execute shell commands or modify customer systems in the initial release.
- Add prompt-injection tests, but do not treat prompt wording as a substitute for access control.
- Apply request timeouts, upload limits, rate limits, and bounded concurrency.
- Avoid logging API keys, access tokens, raw sensitive documents, or full prompts by default.
- Use HTTPS in deployed environments and configure CORS narrowly.
- Ensure deletion removes both relational records and associated vectors/cache entries.
- Keep audit events for security-relevant actions, with appropriate retention and access controls.

## Testing and quality

Run the test suite:

```bash
pytest -q
```

Run formatting/lint checks:

```bash
ruff check .
ruff format --check .
```

Run static type checks after type-check configuration is added:

```bash
mypy app
```

Recommended test coverage:

- Chunk boundaries, overlap, metadata, and empty documents.
- Embedding dimension consistency and Qdrant upsert/retrieval.
- Citation integrity: every citation must refer to a retrieved, existing chunk.
- “I don't know” behavior when evidence is missing or weak.
- SSE token, citation, completion, and error event ordering.
- Cache hit/miss, expiration, and tenant-separated cache keys.
- Tenant A cannot read, search, update, or delete Tenant B's documents.
- Role permissions for admin, member, and read-only users.
- Malicious instructions embedded in uploaded documents or retrieved chunks.
- Rate limits, oversized uploads, malformed files, and dependency failures.

Use mocked LLM and embedding clients in unit tests. Keep a smaller integration suite for real local services; do not make ordinary CI depend on a paid or rate-limited LLM API.

## Development roadmap

### Phase 1 — Working RAG foundation

- [ ] FastAPI application and validated configuration.
- [ ] Markdown upload and parsing.
- [ ] Chunking and local embedding generation.
- [ ] Qdrant collection creation and tenant-filtered retrieval.
- [ ] Groq access through LiteLLM.
- [ ] SSE streaming with citations.
- [ ] Redis cache with tenant-aware keys.
- [ ] Unit and integration tests for the ingestion and question-answering path.

**Deliverable:** A user can upload a runbook and ask a question that is answered from relevant chunks with citations.

### Phase 2 — Workflow, observability, and analytics

- [ ] LangGraph workflow: input validation/guardrail → retrieve → assess evidence → generate.
- [ ] Explicit fallback when retrieval is empty or below a relevance threshold.
- [ ] Langfuse tracing for request, retrieval, and model spans.
- [ ] PostgreSQL entities for tenants, users, memberships, documents, and usage events.
- [ ] Usage analytics with SQL window functions such as `SUM() OVER` and `RANK() OVER`.
- [ ] Evaluation dataset for retrieval relevance, citation correctness, and answer faithfulness.

**Deliverable:** Observable workflow and tenant-level usage reporting. Add memory only when there is a defined use case, retention policy, and tenant/user isolation model.

### Phase 3 — Security and deployment hardening

- [ ] Authentication and server-enforced RBAC.
- [ ] Tenant-isolation regression tests across SQL, Qdrant, and Redis.
- [ ] Prompt-injection and authorization test suite.
- [ ] NGINX reverse proxy, body-size limits, timeouts, and rate limiting.
- [ ] SSE-compatible proxy configuration (buffering disabled on stream route).
- [ ] Health/readiness checks, structured logs, and deployment documentation.
- [ ] Dependency and container image vulnerability checks.

**Deliverable:** A deployable portfolio-grade application with documented security boundaries and repeatable tests.

## Operational considerations

- **Time to first token (TTFT):** Measure from request acceptance to the first streamed token. Track retrieval time and model time separately.
- **Latency:** Record p50/p95 request and retrieval latency, not only averages.
- **Caching:** Cache only when the tenant, user permissions, normalized query, retrieval/index version, and relevant model/prompt configuration are represented in the cache key.
- **Invalidation:** Invalidate or version cache entries when documents are changed or deleted.
- **Retrieval quality:** Evaluate recall/relevance and citation correctness with a fixed test dataset.
- **Model limits:** Handle provider rate limits, timeouts, unavailable models, and token limits with bounded retries and clear user-facing errors.
- **Cost and free tiers:** “Free” tiers have quotas and terms that can change. Local Qdrant, Redis, and PostgreSQL can be run without a hosted free tier; Groq and hosted observability services may have usage limits.

## Known limitations

- Generated answers can still be wrong. Citations make evidence inspectable but do not guarantee correctness.
- Embedding and LLM quality depend on model choice, chunking, and retrieval settings.
- A prompt-injection test suite reduces risk but cannot prove immunity.
- “Episodic, semantic, and procedural memory” are not automatic LangGraph features; they require explicit schemas, retrieval policies, retention, and deletion behavior. Start with conversation state only if needed.
- Exact package versions and provider model identifiers should be locked and verified for the deployment environment before release.

## License

Choose a license before publishing this repository. If you intend others to reuse the code, add a `LICENSE` file (for example, MIT) and verify that all third-party assets and dependencies are compatible with that license.

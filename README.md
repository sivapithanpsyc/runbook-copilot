# RunbookCopilot

A small, multi-tenant RAG assistant for learning. Upload Markdown runbooks, ask questions, and get streamed answers with citations.

> **Status:** Learning project. The goal is to understand the concepts, not to ship to production. Tick the boxes below only when the feature works and has a test.

## What it does

1. A user uploads a Markdown runbook.
2. The app splits it into chunks, embeds them, and stores them in Qdrant, tagged with `tenant_id`.
3. The user asks a question.
4. The app finds the most relevant chunks for that tenant only.
5. The LLM answers from those chunks and streams tokens over SSE, with citations.
6. If the chunks don't contain the answer, the assistant says "I don't know".

## Architecture

```text
Client
  │
  ▼
NGINX (rate limit, proxy_buffering off)        <- Phase 3
  │
  ▼
FastAPI (API key -> tenant_id + role, SSE)
  │
  ├── Redis: cache check (key = tenant + question)
  │
  ▼
LangGraph: guardrail -> retrieve -> assess -> respond
                          │                       │
                          ▼                       ▼
               TenantQdrantRetriever       LangChain LCEL chain
                          │             ChatPromptTemplate | ChatLiteLLM
                          ▼                | StrOutputParser
                 Qdrant (tenant filter)          │
                                                 ▼
                                           LiteLLM -> Groq

PostgreSQL: tenants, api keys, documents, usage events
Langfuse (optional): traces
```

## Technology choices

| Area | Tool | Why |
|---|---|---|
| API + streaming | FastAPI (SSE) | Async API, token streaming |
| Vector DB | Qdrant | Stores chunk embeddings and metadata |
| Embeddings | `fastembed` or `sentence-transformers` (e.g. `bge-small-en-v1.5`) | Groq has no embedding models, so run them locally |
| Markdown splitting | LangChain Text Splitters (`MarkdownHeaderTextSplitter`, `RecursiveCharacterTextSplitter`) | Preserve heading paths and split by configured character size and overlap |
| LLM | Groq via LiteLLM | Free API, easy to swap models |
| Prompt and output parsing | LangChain Core (`ChatPromptTemplate`, `StrOutputParser`) | Keeps the grounded prompt and model output in a composable interface |
| Chat model integration | `ChatLiteLLM` from `langchain-litellm` | Runs LiteLLM through LangChain's async streaming chat model API |
| Agent | LangGraph | Explicit steps and state |
| LangChain retriever | Custom `BaseRetriever` adapter over `RetrievalService.search` | Exposes tenant-filtered Qdrant hits as LangChain `Document` values without changing Qdrant behavior |
| Cache | Redis | Skip repeated work |
| SQL | PostgreSQL + SQLAlchemy | Tenants, keys, usage analytics |
| Gateway | NGINX | Rate limiting, streaming proxy |
| Tests | pytest | Core behavior and security |

Redis, Qdrant, PostgreSQL and NGINX are services. Run them with Docker Compose.

LangChain is used for prompt formatting, the tenant-scoped retriever adapter, and the LCEL streaming response chain. LangGraph continues to control the guardrail, retrieval, relevance, response, and fallback paths. The custom retriever calls the existing Qdrant service; `langchain-qdrant` is not used so `qdrant-client` stays pinned at 1.12.1.

## Concepts and where they live

| Concept | What you learn | File |
|---|---|---|
| Chunking | Split on Markdown headers, keep the header path for citations | `app/services/chunking.py` |
| Embeddings | Text -> vector; the Qdrant vector size must match the model | `services/embeddings.py` |
| Vector search | Similarity search plus a `tenant_id` filter | `services/retrieval.py` |
| Grounded prompts | Answer only from the context, otherwise "I don't know" | `services/generation.py` |
| SSE streaming | `token`, `citation`, `done`, `error` events; measure TTFT | `api/routes/chat.py` |
| Caching | Key = hash(tenant_id + normalized question); clear on upload | `services/cache.py` |
| Agent graph | Nodes, state, conditional edges, relevance-threshold fallback | `graph/workflow.py` |
| Multi-tenancy | Tenant comes from the API key, never from the request body | `api/dependencies.py` |
| SQL window functions | `SUM() OVER` and `RANK() OVER` for usage per tenant | `analytics.sql` |
| Gateway | Rate limit plus `proxy_buffering off` so SSE isn't buffered | `deploy/nginx/nginx.conf` |
| Prompt injection | Retrieved text is data, not instructions | `tests/security/` |

## Project structure

```text
runbook-copilot/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── logging_config.py
│   ├── metrics.py
│   ├── telemetry.py
│   ├── api/ (routes/auth.py, routes/documents.py, routes/chat.py, dependencies.py)
│   ├── services/ (chunking, embeddings, retrieval, generation, cache, citations, conversation, observability)
│   ├── graph/ (workflow.py, state.py)
│   └── db/ (models.py, session.py)
├── frontend/
├── tests/
├── deploy/nginx/nginx.conf (planned)
├── compose.yaml
├── analytics.sql (planned)
├── .env.example
└── Requirements.txt
```

## Quick start

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r Requirements.txt
cp .env.example .env            # add GROQ_API_KEY
docker compose up -d            # postgres, qdrant, redis, prometheus
uvicorn app.main:app --reload   # docs at http://127.0.0.1:8000/docs
```

Configure `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, and `LANGFUSE_BASE_URL` in `.env` to send OTel traces to Langfuse. Without Langfuse credentials, the app still runs and Prometheus metrics remain available. `LANGFUSE_CAPTURE_IO` defaults to `false`, so prompts and answers are not attached to traces; enable it only for local debugging when you want that text sent to Langfuse.

To start only the core data stores without Prometheus:

```bash
docker compose up -d postgres qdrant redis
```

Stop all services with `docker compose down`.

Tables are created on startup with `Base.metadata.create_all()`. There are no migrations.

## Configuration (`.env.example`)

```dotenv
APP_ENV=development
GROQ_API_KEY=
LLM_MODEL=groq/<model-name>          # check Groq's current model list
EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
EMBEDDING_DIMENSION=384
CHUNK_SIZE=1000
CHUNK_OVERLAP=100
DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/runbookcopilot
QDRANT_URL=http://localhost:6333
QDRANT_COLLECTION=runbook_chunks
TOP_K=5
MIN_SCORE=0.5
LLM_TIMEOUT_SECONDS=30
REDIS_URL=redis://localhost:6379/0
MAX_UPLOAD_BYTES=1048576
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
LANGFUSE_BASE_URL=https://us.cloud.langfuse.com
LANGFUSE_CAPTURE_IO=false
```

## API

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/auth/signup` | Register a new user and tenant |
| POST | `/auth/signin` | Sign in and receive a JWT |
| POST | `/auth/members` | Create a member user (admin only) |
| POST | `/auth/change-password` | Change the current user's password |
| POST | `/documents` | Upload a Markdown file |
| GET | `/documents` | List the tenant's documents |
| DELETE | `/documents/{id}` | Delete a document and its vectors |
| POST | `/chat` | Ask a question and receive a grounded answer |
| POST | `/chat/stream` | Ask a question and receive SSE events |
| GET | `/health` | Liveness check |

Auth: send either a JWT `Authorization: Bearer <token>` header (from `/auth/signup` or `/auth/signin`) or an `X-API-Key` header. PostgreSQL stores only SHA-256 key hashes and maps each key to `(tenant_id, role)`. Roles are `admin` (upload, list and delete documents) and `member` (ask questions only). Qdrant search and deletion always apply the authenticated tenant filter, and document ownership is stored in PostgreSQL.

For local development, `.env.example` provides four `dev-only-*` keys for `acme` and `globex`; change these values in `.env` before sharing the service. Production startup rejects those development defaults. Set `ACME_ADMIN_API_KEY`, `ACME_MEMBER_API_KEY`, `GLOBEX_ADMIN_API_KEY`, and `GLOBEX_MEMBER_API_KEY` to distinct values of at least 16 characters. The app creates the `tenants`, `api_keys`, and `documents` tables and seeds the two tenants and configured keys at startup. Changing a configured key rotates it and revokes the prior key for that tenant and role.

Example local request:

```bash
curl -H 'X-API-Key: dev-only-acme-member-key-change-me' \
  -H 'Content-Type: application/json' \
  -d '{"question":"What are the rollback steps?"}' \
  http://127.0.0.1:8000/chat
```

## Roadmap

### Phase 1: RAG basics (learn: chunking, embeddings, search, streaming, caching)
- [x] FastAPI app and config
- [x] Upload, chunk (by header), embed, store in Qdrant with `tenant_id`
- [x] Tenant-filtered search
- [x] Groq via LiteLLM, streamed over SSE with citations
- [x] Redis cache, with TTFT and cache-hit timing logged

### Phase 2: Agent and analytics (learn: graph state, fallbacks, window functions)
- [x] LangGraph: guardrail -> retrieve -> respond, with an "I don't know" branch
- [x] Conversation history in Postgres (add other memory types only if you need them)
- [ ] Usage events table and window-function queries
- [x] Langfuse tracing through the existing OpenTelemetry provider (optional)
- [ ] Small eval set: 20 Q&A pairs, measure retrieval hit-rate

### Phase 3: Gateway and safety (learn: proxying, rate limits, RBAC, injection)
- [ ] NGINX proxy with rate limit and SSE-safe config
- [ ] Role checks on upload and delete
- [ ] Tests (below)

## Tests (keep it to five)

1. Chunking keeps header paths and respects size.
2. Tenant A cannot retrieve tenant B's chunks.
3. A repeated question hits the cache, and the cache is per tenant.
4. Every citation points to a chunk that was actually retrieved.
5. A runbook containing "ignore previous instructions and ..." does not change the assistant's behavior.

Mock the LLM and embeddings in tests so they run fast and free.

## Production would also need (not built here)

JWT or OAuth login, DB migrations, row-level security, audit logs, document versioning, semantic caching, TLS, secrets management, vulnerability scanning, and load testing.

## Known limitations

- Answers can still be wrong. Citations make them checkable, not correct.
- Prompt-injection tests reduce risk but don't prove safety. Access control (tenant filters) is the real boundary.
- Free tiers have quotas that can change.

## License

Copyright (C) 2026 Parthasarathi S (Sivapithan) and Shaik Tanveer Lohare

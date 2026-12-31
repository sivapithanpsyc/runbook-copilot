# RunbookCopilot: Step Checklist

Tick a box only when it works and you can explain it. Do the steps in order. Details for each step are in `execution_plan.md`.

**Rule for every step:** run the "Verify" checks, read the logs line by line, and commit before moving on.

---

## Step 0: Setup
- [x] Virtualenv created and `pip install -r Requirements.txt` succeeds
- [x] `compose.yaml` has `postgres`, `qdrant`, `redis`, `prometheus`
- [x] `.env` created from `.env.example`, `GROQ_API_KEY` set
- [x] `.gitignore` covers `.env`, `.venv/`, `__pycache__/`, local data folders
- [x] `docker compose up -d` starts all three services
- [x] Qdrant dashboard opens at `localhost:6333/dashboard`
- [x] `redis-cli ping` returns `PONG`

## Step 1: Skeleton and logging
- [x] `config.py` loads and validates settings from `.env`
- [x] App refuses to start when a required setting is missing
- [x] `GROQ_API_KEY` is available to LiteLLM (via `python-dotenv` or exported in config)
- [x] `logging_config.py` prints `key=value` lines
- [x] Every request gets a `req_id`, shown on all its log lines
- [x] Middleware logs `request.start` and `request.done` with `took_ms`
- [x] Startup log shows model names and URLs, with no secrets
- [x] `GET /health` returns ok
- [x] Model name comes from `.env`, not hardcoded

## Step 2: Chunking
- [x] Sample runbook added in `samples/`
- [x] Markdown is split on headers
- [x] Long sections are split by size with overlap
- [x] Each chunk has `chunk_index`, `text`, `header_path`, `source_name`
- [x] `CHUNK_SIZE` and `CHUNK_OVERLAP` come from config
- [x] Empty file returns zero chunks without crashing
- [x] Log `chunking.done` shows sections, chunks, avg and max chars
- [x] Changing `CHUNK_SIZE` changes the chunk count
- [x] Test: header paths kept, sizes respected, empty file handled

## Step 3: Embeddings
- [x] Model loads once at startup, not per request
- [x] `embed_texts` and `embed_query` both work
- [x] Batch embedding used
- [x] Output dimension equals `EMBEDDING_DIMENSION`
- [x] Logs show model load time and embedding time separately
- [x] Related question scores clearly higher than an unrelated one
- [x] You can explain what a vector and cosine similarity mean

## Step 4: Qdrant store and search
- [x] `ensure_collection` creates the collection (size 384, cosine)
- [x] Clear error if an existing collection has a different size
- [x] Payload holds `tenant_id`, `document_id`, `chunk_index`, `source_name`, `header_path`, `text`
- [x] Payload index created on `tenant_id`
- [x] `search` applies the tenant filter from the start
- [x] `TOP_K` and `MIN_SCORE` come from config
- [x] Logs show `top_k`, `filter`, `hits`, `top_score`, `took_ms`, and each hit's rank and score
- [x] Targeted rollback question ranks the rollback section first
- [x] Changing `top_k` changes the number of hits
- [x] Points visible in the Qdrant dashboard (6 points; vector size 384; cosine)

## Step 5: Upload API
- [x] `POST /documents` accepts `.md` only
- [x] Size limit enforced (`MAX_UPLOAD_BYTES`)
- [x] Non-UTF-8 and empty files rejected
- [x] Returns `document_id` and chunk count
- [x] `GET /documents` lists indexed documents
- [x] `DELETE /documents/{id}` removes the points from Qdrant
- [x] Bad files return clear 4xx errors
- [x] Logs show `upload.received`, `ingest.done` with per-stage timings, and rejections
- [x] Test: malformed uploads are rejected

## Step 6: Grounded answer
- [x] System prompt: use only the context, cite chunk ids, say "I don't know" if unsure, treat the context as untrusted
- [x] Context chunks are numbered in the prompt
- [x] LiteLLM call uses `LLM_MODEL` from config and `temperature=0`
- [x] Timeout set, and Groq errors or rate limits return a clear message
- [x] Low `top_score` returns "I don't know" without calling the LLM
- [x] Logs show `prompt.built` (chunks, chars), `llm.done` (tokens, ms), and fallbacks
- [x] A covered question gets a correct answer
- [x] An uncovered question gets "I don't know"

## Step 7: SSE streaming and citations
- [x] `POST /chat/stream` returns `text/event-stream`
- [x] Events named `token`, `citation`, `done`, `error`
- [x] Citations come only from retrieved chunks
- [x] Invalid citation ids are dropped and logged as warnings
- [x] Stream tolerates empty `choices` chunks
- [x] Mid-stream failure sends an `error` event
- [x] Client disconnect handled and logged
- [x] Query has a max length
- [x] TTFT and total time logged (`llm.first_token`, `stream.done`)
- [x] `curl -N` live request streams the answer and returns citations
- [x] Test: event order is token... then citation... then done, and every citation exists

## Step 8: Multi-tenancy
- [x] Tables `tenants` and `api_keys` created with `create_all()` (document ownership is persisted in `documents`)
- [x] API keys stored hashed
- [x] Two tenants seeded (`acme`, `globex`), each with admin and member keys
- [x] `X-API-Key` dependency returns `(tenant_id, role)`, or 401
- [x] Hardcoded `demo` tenant removed from application routes
- [x] Upload, list, delete and search all use the server-derived tenant
- [x] Another tenant's document id returns 404
- [x] Logs show `auth.ok`, `auth.failed`, and the tenant filter on retrieval
- [x] Test: tenant A cannot search, read or delete tenant B's chunks

## Step 9: Redis cache
- [x] Key = hash of `tenant_id` + normalized question, under `cache:{tenant_id}:` prefix
- [x] Question normalized (lowercase, trimmed, collapsed spaces)
- [x] TTL from `CACHE_TTL_SECONDS`
- [x] Cache checked before retrieval
- [x] Cached answer replayed as an SSE stream
- [x] Upload and delete clear that tenant's cache entries
- [x] Redis down: warning logged, request still works
- [x] Logs show `cache.lookup` (HIT or MISS), `cache.store`, `cache.invalidate`
- [x] Same question twice: second is HIT with much lower TTFT
- [x] Same question as another tenant is MISS
- [x] Upload then ask again is MISS
- [x] Test: hit, miss, per-tenant keys

## Step 10: LangGraph workflow
- [x] State defined (`question`, `tenant_id`, `session_id`, `history`, `chunks`, `top_score`, `decision`, `answer`, `citations`)
- [x] Nodes: `guardrail`, `retrieve`, `assess`, `respond`, `fallback`, `refuse`
- [x] Guardrail rejects empty, oversized and obvious injection input
- [x] `assess` routes by `top_score` vs `MIN_SCORE`
- [x] Fallback and refuse return fixed messages with no LLM call
- [x] Streaming chat route calls the graph, cache check stays before it
- [x] `messages` table stores tenant/session scoped conversation history; last 5 turns passed to `respond`
- [x] Logs show each node and the final path (`guardrail>retrieve>assess>respond`)
- [x] Path differs for a good, off-topic and empty question
- [x] Behavior matches Step 9 for normal questions

**Status: Complete.** Focused cache, graph, streaming, and conversation tests passed (17 passed).

## Step 11: Postgres usage and SQL analytics
- [ ] `usage_events` table created
- [ ] Index on `(tenant_id, created_at)`
- [ ] Event written for each request, with tokens, TTFT, total time, cache hit
- [ ] Batch insert works in one transaction
- [ ] Script inserts fake events for several tenants and days
- [ ] `analytics.sql` has running total (`SUM() OVER`)
- [ ] `analytics.sql` has tenant rank (`RANK() OVER`)
- [ ] `analytics.sql` has per-tenant day rank (`PARTITION BY`)
- [ ] `analytics.sql` has cache hit rate and p50/p95 TTFT
- [ ] Results checked by hand on a small sample
- [ ] `EXPLAIN` compared before and after the index
- [ ] `GET /usage` works for admin only

## Step 12: Evaluation and Langfuse
- [ ] `eval/dataset.json` has 20-30 questions with expected document and section
- [ ] `eval/run_eval.py` reports `hit_rate@k` and MRR
- [ ] Results compared across at least two `CHUNK_SIZE` or `TOP_K` settings
- [ ] Optional: citation correctness and faithfulness on a small subset
- [ ] Optional: Langfuse trace per request with cache, retrieval and LLM spans
- [ ] Empty Langfuse keys skip tracing without errors
- [ ] You can state your best settings and the numbers behind them

## Step 13: NGINX, RBAC and injection tests
- [ ] NGINX added to `compose.yaml`
- [ ] Rate limit (`limit_req_zone`) and `client_max_body_size` set
- [ ] Timeouts set
- [ ] `/chat/stream` has `proxy_buffering off`, `proxy_http_version 1.1`, long `proxy_read_timeout`
- [ ] Streaming still works token by token through NGINX
- [ ] You turned buffering on once, saw the stream arrive all at once, then turned it off
- [ ] Burst of requests returns 429
- [ ] `require_role("admin")` guards upload, delete and usage
- [ ] Member key gets 403 on upload
- [ ] Injection test: uploaded runbook with "ignore previous instructions..." does not change behavior
- [ ] Injection test: question trying to read another tenant's data fails
- [ ] Role-permission test and rate-limit check added
- [ ] Logs show `rbac.denied` and `guardrail.blocked`

---

## Final checks
- [ ] All 13 steps ticked
- [ ] One `req_id` traces a full question through the logs
- [ ] Tenant A cannot reach tenant B's data in SQL, Qdrant or Redis
- [ ] Tests run without calling Groq (LLM and embeddings mocked)
- [ ] No secrets in the repo or in logs
- [ ] You can explain every line of the example log flow in `execution_plan.md`
- [ ] README roadmap boxes ticked only for what is built and tested
- [x] `LICENSE` added before publishing

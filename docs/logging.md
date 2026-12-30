# Logging, tracing and metrics

## Run locally
`docker compose up -d`, then start the app.
- Traces (Jaeger): http://localhost:16686
- Metrics (Prometheus): http://localhost:9090

## Follow one request
Each log line has `req_id`, `trace_id` and `span_id`.
Copy `trace_id` into "Lookup by Trace ID" in Jaeger.
Lines outside a traced request show `-`.

## Spans
- Automatic: HTTP requests, SQL queries, Redis commands
- Manual: `embed.texts`, `embed.query`, `qdrant.search`,
  `qdrant.upsert_chunks`, `graph.retrieve`, `llm.chat`

## Metrics
- `http.server.duration`
- `rag.cache.lookups`, `rag.graph.runs`
- `llm.ttft`, `llm.completion_tokens`

## Settings
See `.env.example`. Set `OTEL_SDK_DISABLED=true` where no
Jaeger or Prometheus is available.

## Limits
- Prompt tokens are not counted.
- `/chat` (non-streaming) has no `llm.chat` span.
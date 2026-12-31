# RunbookCopilot frontend

## Run locally

```sh
npm install
cp .env.example .env
npm run dev
```

The example uses `/api`, which Vite proxies to `http://127.0.0.1:8000` during development. Set `VITE_API_PROXY_TARGET` to proxy to another local API origin. For production, route `/api` to FastAPI with a same-origin reverse proxy, or enable CORS on FastAPI before setting `VITE_API_BASE_URL` to a separate browser origin. The frontend uses the backend's `X-API-Key` authentication and stores that key in browser local storage. Never put a provider credential in a `VITE_` variable.

## Implemented API contract

- `GET /health` for service availability.
- `POST /auth/signup`, `POST /auth/signin`, `POST /auth/members`, and `POST /auth/change-password` for JWT Bearer authentication and user management.
- `GET /documents`, `POST /documents` (`multipart/form-data`, field `file`) and `DELETE /documents/{document_id}`. The backend requires an admin role/key for these routes.
- `POST /chat/stream` accepts `{ question, session_id?, document_ids? }` and emits `token`, `citation`, `done` and `error` SSE events. Conversation continuity uses the returned `session_id`; the backend does not expose a conversation list.
- `POST /chat` is available in the API client for non-streamed requests.

The stream handler renders Markdown, associates citation events with their document source and allows a citation to filter the knowledge base. Tenant identity and authorization are derived by the backend from the JWT or `X-API-Key`.

## Backend capabilities not currently available

The current FastAPI application has no conversation listing, usage analytics, latency or TTFT endpoints. The frontend marks those surfaces as unavailable instead of simulating data or making unsupported requests. The API exposes no endpoint for reading an indexed document or citation chunk, so citations link to the matching file in the knowledge-base view rather than displaying source contents.

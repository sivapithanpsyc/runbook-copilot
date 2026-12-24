# Execution & Backlog

## Problem Noticed: Large Document Upload Timeout & Slow Embedding (`POST /documents`)

- **Observed on:** `md_test_files_06_max_size_1mb_recipes.md` (1 MB, 5,223 markdown sections / chunks)
- **Symptoms:**
  1. **500 Internal Server Error (`ResponseHandlingException: timed out` / `httpx.ReadTimeout`):**
     `RetrievalService.upsert_chunks` sends all 5,223 points in a single `self._client.upsert(..., wait=True)` call, exceeding `qdrant_client`'s default 5-second HTTP read timeout (`took_ms=5361.48`).
  2. **Slow embedding generation (~63.8s):**
     `EmbeddingService.embed_texts` runs on CPU with `batch_size=32` for 5,223 chunks (`took_ms=63810.91`).
- **Constraint:** Do **not** merge small markdown sections in chunking—preserve exact section-level granularity and retrieval quality.

---

## Backlog

- [ ] **Batch Qdrant upserts** in `app/services/retrieval.py` (`upsert_chunks`) into smaller chunks (e.g., 250–500 points per request) and/or increase `QdrantClient` timeout to prevent `ReadTimeout` on large documents.
- [ ] **Auto-detect GPU for embeddings** in `app/services/embeddings.py` (`EmbeddingService`): use `CUDAExecutionProvider` when available (e.g., RTX 5060) and fall back to `CPUExecutionProvider` on CPU-only machines, with an optional env var override.
- [ ] **Tune embedding `batch_size`** (e.g., `64`–`128` on CPU, higher on GPU) without altering chunking behavior.

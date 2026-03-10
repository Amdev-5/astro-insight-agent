# System Audit

Audit date: 2026-03-10

## Scope
- API layer (`main.py`)
- Orchestration pipeline (`graph.py`)
- LLM providers (`llm_provider.py`)
- Retrieval/ingestion (`retrieval.py`, `ingest.py`)
- Memory/session store (`memory.py`)
- Profile computation (`profile.py`)
- Evaluation stack (`scripts/run_eval.py`, test scenarios)
- Shareability/deployment readiness

## Findings (Ordered by Severity)

1. **Critical**: Retrieval bootstrap hard-failed without network model download  
   - Impact: system could fail before any chat/eval due to sentence-transformer download dependency.  
   - Evidence: test/eval setup crashed at embedding initialization in restricted/offline environments.  
   - Fix implemented: offline-safe `HashEmbeddingFunction` fallback with `EMBEDDING_PROVIDER=auto|hash|sentence-transformer`.

2. **High**: Async request handling blocked by synchronous provider calls (Gemini/GLM)  
   - Impact: event loop blocking under concurrency increases p95/p99 latency and reduces throughput.  
   - Fix implemented: wrapped synchronous SDK calls with `asyncio.to_thread(...)`.

3. **High**: Western chart timezone was hardcoded to IST  
   - Impact: incorrect astrological chart computation for non-India birth locations.  
   - Fix implemented: city-to-timezone mapping and dynamic offset resolution via `zoneinfo`.

4. **Medium**: Evaluation workflow was not reusable for product/demo surfaces  
   - Impact: repeated ad-hoc eval execution and inconsistent artifacts.  
   - Fix implemented: shared `eval_harness` used by CLI and Gradio, producing deterministic CSV + markdown outputs.

5. **Medium**: No shareable assessment UI tied to API flow  
   - Impact: stakeholders needed terminal access to inspect results.  
   - Fix implemented: Gradio dashboard for health checks, scenario execution, and downloadable artifacts.

## Residual Risks
- Hash embedding fallback maintains availability but degrades semantic quality relative to sentence-transformers.
- API keys/rate limits can still throttle long eval runs; sleep pacing is configurable but not adaptive yet.
- Session analytics are process-local (in-memory observability object) and not persisted across restarts.

## Recommended Next Best Steps
1. Add adaptive rate limiting/retry with jitter in eval harness.
2. Persist observability metrics to database for long-term comparisons.
3. Add CI job for offline-mode smoke tests (`EMBEDDING_PROVIDER=hash`).
4. Add explicit load test for concurrent `/chat` requests.

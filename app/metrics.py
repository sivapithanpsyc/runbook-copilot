from opentelemetry import metrics

meter = metrics.get_meter("runbook-copilot")

cache_lookups = meter.create_counter("rag.cache.lookups")
graph_runs = meter.create_counter("rag.graph.runs")
completion_tokens_total = meter.create_counter("llm.completion_tokens")
ttft = meter.create_histogram("llm.ttft", unit="ms")
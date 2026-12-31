import json
from datetime import datetime
from types import SimpleNamespace

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.services.generation import stream_answer
from app.services.retrieval import SearchHit


def make_hit(text="private runbook context"):
    return SearchHit(
        point_id="point-1",
        score=0.9,
        tenant_id="demo",
        document_id="doc-1",
        chunk_index=3,
        source_name="deploy.md",
        header_path="Deploy > Rollback",
        text=text,
    )


class FakeStream:
    def __aiter__(self):
        async def iterate():
            yield SimpleNamespace(
                choices=[SimpleNamespace(delta=SimpleNamespace(content="safe answer"))]
            )
            yield SimpleNamespace(
                choices=[],
                usage=SimpleNamespace(prompt_tokens=17, completion_tokens=4),
            )

        return iterate()


@pytest.mark.asyncio
async def test_stream_emits_langfuse_generation_attributes_without_raw_io(monkeypatch):
    async def fake_acompletion(**kwargs):
        return FakeStream()

    monkeypatch.setattr("app.services.generation.acompletion", fake_acompletion)

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("langfuse-smoke")

    with tracer.start_as_current_span("llm.chat"):
        output = [
            part
            async for part in stream_answer(
                "private question",
                [make_hit("private runbook context")],
                model="groq/test-model",
                timeout_seconds=1,
            )
        ]

    provider.shutdown()
    assert output == ["safe answer"]
    span = exporter.get_finished_spans()[0]
    attributes = span.attributes
    assert attributes["gen_ai.usage.input_tokens"] == 17
    assert attributes["gen_ai.usage.output_tokens"] == 4
    assert attributes["langfuse.observation.prompt.name"] == "runbook-copilot-grounded-answer"
    assert datetime.fromisoformat(
        attributes["langfuse.observation.completion_start_time"]
    )
    assert "langfuse.observation.input" not in attributes
    assert "langfuse.observation.output" not in attributes


@pytest.mark.asyncio
async def test_capture_io_is_opt_in(monkeypatch):
    async def fake_acompletion(**kwargs):
        return FakeStream()

    monkeypatch.setattr("app.services.generation.acompletion", fake_acompletion)

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("langfuse-capture-opt-in")

    with tracer.start_as_current_span("llm.chat"):
        async for _ in stream_answer(
            "private question",
            [make_hit("private runbook context")],
            model="groq/test-model",
            timeout_seconds=1,
            capture_io=True,
        ):
            pass

    provider.shutdown()
    attributes = exporter.get_finished_spans()[0].attributes
    assert "private question" in json.loads(attributes["langfuse.observation.input"])[-1]["content"]
    assert json.loads(attributes["langfuse.observation.output"]) == "safe answer"

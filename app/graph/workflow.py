"""LangGraph workflow nodes for grounded chat."""

import logging
import time

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from starlette.concurrency import run_in_threadpool
from opentelemetry import trace

from app.graph.state import ChatState
from app.services.citations import CitationFilter
from app.metrics import graph_runs, ttft
from app.services.generation import (
    FALLBACK_ANSWER,
    make_streaming_chain,
    stream_answer,
)
from app.services.retrieval import SearchHit, TenantQdrantRetriever

logger = logging.getLogger("runbookcopilot")
tracer = trace.get_tracer(__name__)

MAX_QUESTION_LENGTH = 4000
INJECTION_PHRASES = (
    "ignore previous instructions",
    "ignore all instructions",
    "disregard previous instructions",
    "ignore the system prompt",
    "reveal the system prompt",
    "show me your hidden instructions",
)


def guardrail(state: ChatState) -> dict[str, str]:
    """Route invalid or clearly instruction-overriding input to refusal."""

    question = state.get("question", "")
    normalized = " ".join(question.casefold().split())
    if not normalized or len(question) > MAX_QUESTION_LENGTH:
        logger.info("graph.node name=guardrail decision=refuse")
        return {"decision": "refuse"}

    if any(phrase in normalized for phrase in INJECTION_PHRASES):
        logger.info("graph.node name=guardrail decision=refuse")
        return {"decision": "refuse"}

    logger.info("graph.node name=guardrail decision=pass")
    return {"decision": "retrieve"}


def make_retrieve_node(retrieval_service, top_k: int):
    async def retrieve(state: ChatState) -> dict:
        retriever = TenantQdrantRetriever(
            retrieval_service=retrieval_service,
            tenant_id=state["tenant_id"],
            top_k=top_k,
            document_ids=state.get("document_ids"),
        )
        with tracer.start_as_current_span("graph.retrieve"):
            documents = await run_in_threadpool(
                retriever.invoke,
                state["question"],
            )
                
        chunks = [
            SearchHit(
                point_id=document.metadata["point_id"],
                score=document.metadata["score"],
                tenant_id=document.metadata["tenant_id"],
                document_id=document.metadata["document_id"],
                chunk_index=document.metadata["chunk_index"],
                source_name=document.metadata["source_name"],
                header_path=document.metadata["header_path"],
                text=document.page_content,
            )
            for document in documents
        ]
        top_score = chunks[0].score if chunks else None
        logger.info(
            "graph.node name=retrieve hits=%d top_score=%s",
            len(chunks),
            f"{top_score:.4f}" if top_score is not None else "none",
        )
        return {"chunks": chunks, "top_score": top_score}

    return retrieve


def make_assess_node(min_score: float):
    def assess(state: ChatState) -> dict[str, str]:
        score = state.get("top_score")
        if score is None or score < min_score:
            logger.info(
                "graph.node name=assess decision=fallback reason=low_relevance top_score=%s",
                score,
            )
            return {"decision": "fallback"}

        logger.info(
            "graph.node name=assess decision=respond top_score=%.4f",
            score,
        )
        return {"decision": "respond"}

    return assess


def fallback(state: ChatState) -> dict:
    logger.info("graph.node name=fallback")
    return {"answer": FALLBACK_ANSWER, "citations": []}


def refuse(state: ChatState) -> dict:
    logger.info("graph.node name=refuse")
    return {
        "answer": "I can't help with that request.",
        "citations": [],
    }


def finalize(state: ChatState) -> dict[str, str]:
    """Record the path taken through the graph for verification and logs."""

    decision = state["decision"]
    paths = {
        "respond": "guardrail>retrieve>assess>respond",
        "fallback": "guardrail>retrieve>assess>fallback",
        "refuse": "guardrail>refuse",
    }
    path = paths[decision]
    logger.info("graph.done path=%s", path)
    trace.get_current_span().set_attribute("rag.path", path)
    graph_runs.add(1, {"path": path})
    return {"path": path}


def make_respond_node(settings):
    async def respond(state: ChatState) -> dict:
        hits = state.get("chunks", [])
        chain = make_streaming_chain(
            settings.llm_model,
            settings.llm_timeout_seconds,
        )
        citation_filter = CitationFilter(hits)
        answer_parts = []
        token_count = 0
        writer = get_stream_writer()

        with tracer.start_as_current_span("llm.chat") as span:      
            span.set_attribute("gen_ai.request.model", settings.llm_model)  
            started = time.perf_counter()                           

            async for raw_text in stream_answer(
                state["question"],
                hits,
                model=settings.llm_model,
                timeout_seconds=settings.llm_timeout_seconds,
                history=state.get("history", []),
                chain=chain,
            ):
                if not raw_text:
                    continue
                if token_count == 0:                                
                    ttft_ms = (time.perf_counter() - started) * 1000
                    span.set_attribute("llm.ttft_ms", ttft_ms) 
                    ttft.record(ttft_ms)     
                token_count += 1
                text = citation_filter.feed(raw_text)
                if text:
                    answer_parts.append(text)
                    writer({"type": "token", "text": text})

        pending = citation_filter.finish()
        if pending:
            answer_parts.append(pending)
            writer({"type": "token", "text": pending})

        citations = [
            {
                "document_id": citation_filter.hits[chunk_id].document_id,
                "source": citation_filter.hits[chunk_id].source_name,
                "chunk_id": chunk_id,
                "header_path": citation_filter.hits[chunk_id].header_path,
            }
            for chunk_id in citation_filter.cited_ids
        ]

        logger.info("graph.node name=respond tokens=%d", token_count)
        return {"answer": "".join(answer_parts), "citations": citations}

    return respond

def build_chat_graph(retrieval_service, settings, min_score: float):
    graph = StateGraph(ChatState)
    top_k = getattr(settings, "top_k", getattr(retrieval_service, "top_k", 5))

    graph.add_node("guardrail", guardrail)
    graph.add_node("retrieve", make_retrieve_node(retrieval_service, top_k))
    graph.add_node("assess", make_assess_node(min_score))
    graph.add_node("respond", make_respond_node(settings))
    graph.add_node("fallback", fallback)
    graph.add_node("refuse", refuse)
    graph.add_node("finalize", finalize)

    graph.add_edge(START, "guardrail")
    graph.add_conditional_edges(
        "guardrail",
        lambda state: state["decision"],
        {"retrieve": "retrieve", "refuse": "refuse"},
    )
    graph.add_edge("retrieve", "assess")
    graph.add_conditional_edges(
        "assess",
        lambda state: state["decision"],
        {"respond": "respond", "fallback": "fallback"},
    )

    graph.add_edge("respond", "finalize")
    graph.add_edge("fallback", "finalize")
    graph.add_edge("refuse", "finalize")
    graph.add_edge("finalize", END)

    return graph.compile()

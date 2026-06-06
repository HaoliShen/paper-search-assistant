from fastapi import FastAPI
from fastapi.responses import StreamingResponse
import json
import time
import schemas
import requests
from llm_client import LLM_BASE_URL, LLM_MODEL, chat_completion, stream_chat_completion
from paper_search import (
    answer_question,
    build_paper_rankings,
    build_passages_from_scored,
    delete_paper_vectors,
    recall_and_score_candidates,
    rerank_candidates,
    search_papers_with_status,
    score_chunks_with_status,
    select_full_paper_context,
    stream_answer_question,
)


app = FastAPI()


URL = LLM_BASE_URL
MODEL = LLM_MODEL


def paper_rankings_from_scope(
    papers: list[schemas.PaperMetadata],
    chunks: list[schemas.PaperChunk],
    paper_scores: dict[int, float] | None = None,
) -> list[schemas.PaperRanking]:
    paper_scores = paper_scores or {}
    chunk_counts: dict[int, int] = {}
    for chunk in chunks:
        chunk_counts[chunk.paper_id] = chunk_counts.get(chunk.paper_id, 0) + 1
    rankings = [
        schemas.PaperRanking(
            paper_id=paper.paper_id,
            paper_title=paper.title,
            score=float(paper_scores.get(paper.paper_id, 1.0)),
            passage_count=chunk_counts.get(paper.paper_id, 0),
            top_sections=[],
        )
        for paper in papers
    ]
    return rankings


@app.post("/chat/stream/")
async def chat_stream(conversation: schemas.Conversation):
    return StreamingResponse(stream_chat_completion([m.model_dump() for m in conversation.messages]))


@app.post("/chat/", response_model=schemas.ConversationResponse)
async def chat(conversation: schemas.Conversation):
    answer, model, _ = chat_completion([m.model_dump() for m in conversation.messages])
    return schemas.ConversationResponse(
        id="local-response",
        object="chat.completion",
        created=0,
        model=model,
        system_fingerprint="",
        choices=[schemas.ConversationResponseChoice(
            index=0,
            message=schemas.Message(role="assistant", content=answer or "模型 API 暂不可用。"),
            finish_reason="stop",
        )],
        usage=schemas.ConversationResponseUsage(prompt_tokens=0, completion_tokens=0, total_tokens=0),
    )


@app.delete("/paper-vectors/{paper_id}")
async def delete_vectors(paper_id: int, request: schemas.PaperVectorDeleteRequest):
    deleted = delete_paper_vectors(paper_id, request.chunk_ids)
    return {
        "paper_id": paper_id,
        "deleted": deleted,
    }


@app.post("/paper-search", response_model=schemas.PaperSearchResponse)
async def paper_search(search_request: schemas.PaperSearchRequest):
    if search_request.use_full_papers:
        selected_papers, selected_chunks, budget, paper_rerank_status = select_full_paper_context(
            search_request.question,
            search_request.papers,
            search_request.chunks,
        )
        passages = []
        rerank_status = schemas.RerankStatus(
            enabled=paper_rerank_status.enabled,
            model=paper_rerank_status.model,
            provider=paper_rerank_status.provider or "paper-scope",
            reason=paper_rerank_status.reason or "关闭重新检索：当前推荐范围内论文级排序后全文问答",
            candidate_count=len(selected_papers),
        )
        paper_scores = {int(key): value for key, value in budget.get("paper_scores", {}).items()}
        paper_rankings = paper_rankings_from_scope(selected_papers, selected_chunks, paper_scores)
    else:
        passages, paper_rankings, rerank_status = search_papers_with_status(
            search_request.question,
            search_request.chunks,
            search_request.top_k,
            search_request.papers,
            search_request.recommendation_top_k,
        )
    answer, model, provider = answer_question(
        search_request.question,
        passages,
        paper_rankings,
        search_request.messages,
        selected_chunks if search_request.use_full_papers else search_request.chunks,
        search_request.use_full_papers,
    )
    return schemas.PaperSearchResponse(
        answer=answer,
        passages=passages,
        paper_rankings=paper_rankings,
        rerank_status=rerank_status,
        used_model=model,
        provider=provider,
    )


@app.post("/paper-search/stream")
async def paper_search_stream(search_request: schemas.PaperSearchRequest):
    def generator():
        def event(name: str, payload: dict):
            return "event: " + name + "\n" + "data: " + json.dumps(payload, ensure_ascii=False) + "\n\n"

        if search_request.use_full_papers:
            scope_started = time.perf_counter()
            selected_papers, selected_chunks, budget, paper_rerank_status = select_full_paper_context(
                search_request.question,
                search_request.papers,
                search_request.chunks,
            )
            paper_scores = {int(key): value for key, value in budget.get("paper_scores", {}).items()}
            scoped_rankings = paper_rankings_from_scope(selected_papers, selected_chunks, paper_scores)
            scope_ms = (time.perf_counter() - scope_started) * 1000
            yield event("stage", {
                "stage": "recall",
                "status": "completed",
                "label": "论文级粗排",
                "duration_ms": scope_ms,
                "detail": f"已在当前推荐范围 {budget['input_papers']} 篇中完成论文级粗排",
                "candidate_count": len(scoped_rankings),
            })

            context_started = time.perf_counter()
            full_chunk_count = len(selected_chunks)
            context_ms = (time.perf_counter() - context_started) * 1000
            rerank_status = schemas.RerankStatus(
                enabled=paper_rerank_status.enabled,
                model=paper_rerank_status.model,
                provider=paper_rerank_status.provider or "paper-scope",
                reason=paper_rerank_status.reason or "关闭重新检索：论文级精排后直接构建全文上下文",
                candidate_count=len(scoped_rankings),
            )
            rerank_state = "completed" if rerank_status.enabled else "fallback"
            rerank_detail = (
                f"已启用论文级精排 {rerank_status.model}"
                if rerank_status.enabled
                else f"论文级精排不可用，使用 metadata 粗排：{rerank_status.reason or '本地排序'}"
            )
            yield event("stage", {
                "stage": "rerank",
                "status": rerank_state,
                "label": "论文级精排",
                "duration_ms": context_ms,
                "detail": f"{rerank_detail}；已选取 {budget['selected_papers']} 篇全文，{full_chunk_count} 个原文块，未做字符截断",
                "model": rerank_status.model,
                "provider": rerank_status.provider,
                "candidate_count": len(scoped_rankings),
            })
            yield "event: sources\n"
            yield "data: " + json.dumps({
                "mode": "full_paper_scope",
                "passages": [],
                "paper_rankings": [p.model_dump() for p in scoped_rankings],
                "rerank_status": rerank_status.model_dump(),
                "context_budget": budget,
            }, ensure_ascii=False) + "\n\n"

            used_model = None
            provider = None
            llm_started = time.perf_counter()
            yield event("stage", {
                "stage": "llm",
                "status": "running",
                "label": "LLM 回复",
            })
            for content, model, item_provider in stream_answer_question(
                search_request.question,
                [],
                scoped_rankings,
                search_request.messages,
                selected_chunks,
                True,
            ):
                used_model = model
                provider = item_provider
                yield "event: delta\n"
                yield "data: " + json.dumps({"content": content}, ensure_ascii=False) + "\n\n"
            llm_ms = (time.perf_counter() - llm_started) * 1000
            yield event("stage", {
                "stage": "llm",
                "status": "completed",
                "label": "LLM 回复",
                "duration_ms": llm_ms,
                "detail": f"{provider or 'unknown'} / {used_model or 'unknown'}",
                "model": used_model,
                "provider": provider,
            })
            yield "event: done\n"
            yield "data: " + json.dumps({
                "used_model": used_model,
                "provider": provider,
            }, ensure_ascii=False) + "\n\n"
            return

        recall_started = time.perf_counter()
        yield event("stage", {
            "stage": "recall",
            "status": "running",
            "label": "粗排（召回）",
        })
        passages, paper_rankings, rerank_status = search_papers_with_status(
            search_request.question,
            search_request.chunks,
            search_request.top_k,
            search_request.papers,
            search_request.recommendation_top_k,
        )
        recall_ms = (time.perf_counter() - recall_started) * 1000
        yield event("stage", {
            "stage": "recall",
            "status": "completed",
            "label": "粗排（召回）",
            "duration_ms": recall_ms,
            "detail": f"已完成论文级 rerank 与全文 chunk dense 融合，推荐 {len(paper_rankings)} 篇论文",
            "candidate_count": len(paper_rankings),
        })

        rerank_started = time.perf_counter()
        yield event("stage", {
            "stage": "rerank",
            "status": "running",
            "label": "精排",
            "candidate_count": rerank_status.candidate_count,
        })
        rerank_ms = (time.perf_counter() - rerank_started) * 1000
        rerank_state = "completed" if rerank_status.enabled else "fallback"
        rerank_detail = (
            f"已启用 {rerank_status.model}"
            if rerank_status.enabled
            else f"fallback：{rerank_status.reason or '本地融合排序'}"
        )
        yield event("stage", {
            "stage": "rerank",
            "status": rerank_state,
            "label": "精排",
            "duration_ms": rerank_ms,
            "detail": rerank_detail,
            "model": rerank_status.model,
            "provider": rerank_status.provider,
            "reason": rerank_status.reason,
            "candidate_count": rerank_status.candidate_count,
        })

        yield "event: sources\n"
        yield "data: " + json.dumps({
            "passages": [p.model_dump() for p in passages],
            "paper_rankings": [p.model_dump() for p in paper_rankings],
            "rerank_status": rerank_status.model_dump(),
        }, ensure_ascii=False) + "\n\n"

        used_model = None
        provider = None
        llm_started = time.perf_counter()
        yield event("stage", {
            "stage": "llm",
            "status": "running",
            "label": "LLM 回复",
        })
        for content, model, item_provider in stream_answer_question(
            search_request.question,
            passages,
            paper_rankings,
            search_request.messages,
            search_request.chunks,
            search_request.use_full_papers,
        ):
            used_model = model
            provider = item_provider
            yield "event: delta\n"
            yield "data: " + json.dumps({"content": content}, ensure_ascii=False) + "\n\n"
        llm_ms = (time.perf_counter() - llm_started) * 1000
        llm_state = "fallback" if provider == "local" or used_model == "local-extractive" else "completed"
        yield event("stage", {
            "stage": "llm",
            "status": llm_state,
            "label": "LLM 回复",
            "duration_ms": llm_ms,
            "detail": f"{provider or 'unknown'} / {used_model or 'unknown'}",
            "model": used_model,
            "provider": provider,
        })
        yield "event: done\n"
        yield "data: " + json.dumps({
            "used_model": used_model,
            "provider": provider,
        }, ensure_ascii=False) + "\n\n"

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

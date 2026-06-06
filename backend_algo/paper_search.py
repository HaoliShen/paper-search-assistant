import math
import os
import re
from collections import Counter
from pathlib import Path

import schemas
from llm_client import chat_completion, embed_texts, rerank_texts, stream_chat_content

VECTOR_DIM = 256
VECTOR_DB_PATH = str(Path(__file__).with_name("data_vector_db"))
PAPER_COLLECTION = "paper_metadata_dashscope_embedding_v4"
CHUNK_COLLECTION = "paper_chunks_dashscope_embedding_v4"


def tokenize(text: str) -> list[str]:
    result = []
    word = []
    for ch in (text or "").lower():
        if "a" <= ch <= "z" or "0" <= ch <= "9" or ch == "_":
            word.append(ch)
        else:
            if word:
                result.append("".join(word))
                word = []
            if "\u4e00" <= ch <= "\u9fff":
                result.append(ch)
    if word:
        result.append("".join(word))
    return result


def hash_embedding(text: str) -> list[float]:
    vector = [0.0] * VECTOR_DIM
    for token in tokenize(text):
        index = hash(token) % VECTOR_DIM
        vector[index] += 1.0
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


def paper_metadata_text(paper: schemas.PaperMetadata) -> str:
    if paper.metadata_text.strip():
        return paper.metadata_text
    parts = [
        f"Title: {paper.title}",
        f"Authors: {paper.authors}",
        f"Abstract: {paper.abstract}",
    ]
    if paper.keywords:
        parts.append(f"Keywords: {paper.keywords}")
    if paper.venue:
        parts.append(f"Venue: {paper.venue}")
    if paper.publish_year:
        parts.append(f"Year: {paper.publish_year}")
    if paper.arxiv_id:
        parts.append(f"arXiv: {paper.arxiv_id}")
    return "\n".join(parts)


def fallback_papers_from_chunks(chunks: list[schemas.PaperChunk]) -> list[schemas.PaperMetadata]:
    papers = {}
    for chunk in chunks:
        paper = papers.setdefault(chunk.paper_id, {
            "paper_id": chunk.paper_id,
            "title": chunk.paper_title,
            "abstract": "",
        })
        if len(paper["abstract"]) < 900:
            paper["abstract"] += " " + chunk.content[:300]
    return [schemas.PaperMetadata(**paper) for paper in papers.values()]


def vector_score_from_distance(distance: float) -> float:
    return 1.0 / (1.0 + float(distance))


def ensure_paper_vectors(collection, papers: list[schemas.PaperMetadata]):
    ids = [str(paper.paper_id) for paper in papers]
    existing = set(collection.get(ids=ids).get("ids", [])) if ids else set()
    missing = [paper for paper in papers if str(paper.paper_id) not in existing]
    if not missing:
        return
    documents = [paper_metadata_text(paper) for paper in missing]
    embeddings, _, _ = embed_texts(documents)
    if not embeddings:
        raise RuntimeError("embedding api unavailable")
    collection.upsert(
        ids=[str(paper.paper_id) for paper in missing],
        documents=documents,
        embeddings=embeddings,
        metadatas=[{
            "paper_id": paper.paper_id,
            "title": paper.title,
            "authors": paper.authors,
            "keywords": paper.keywords,
            "venue": paper.venue,
            "publish_year": paper.publish_year or 0,
            "arxiv_id": paper.arxiv_id,
        } for paper in missing],
    )


def ensure_chunk_vectors(collection, chunks: list[schemas.PaperChunk]):
    ids = [str(chunk.chunk_id) for chunk in chunks]
    existing = set(collection.get(ids=ids).get("ids", [])) if ids else set()
    missing = [chunk for chunk in chunks if str(chunk.chunk_id) not in existing]
    if not missing:
        return
    embeddings, _, _ = embed_texts([chunk.content for chunk in missing])
    if not embeddings:
        raise RuntimeError("embedding api unavailable")
    collection.upsert(
        ids=[str(chunk.chunk_id) for chunk in missing],
        documents=[chunk.content for chunk in missing],
        embeddings=embeddings,
        metadatas=[{
            "paper_id": chunk.paper_id,
            "paper_title": chunk.paper_title,
            "page": chunk.page,
            "section_title": chunk.section_title,
            "section_path": chunk.section_path,
            "block_type": chunk.block_type,
        } for chunk in missing],
    )


def delete_paper_vectors(paper_id: int, chunk_ids: list[int]) -> dict:
    import chromadb

    client = chromadb.PersistentClient(path=VECTOR_DB_PATH)
    paper_collection = client.get_or_create_collection(name=PAPER_COLLECTION)
    chunk_collection = client.get_or_create_collection(name=CHUNK_COLLECTION)

    paper_vector_ids = [str(paper_id)]
    chunk_vector_ids = [str(chunk_id) for chunk_id in chunk_ids]
    try:
        paper_collection.delete(ids=paper_vector_ids)
    except Exception:
        pass
    try:
        if chunk_vector_ids:
            chunk_collection.delete(ids=chunk_vector_ids)
        else:
            chunk_collection.delete(where={"paper_id": int(paper_id)})
    except Exception:
        pass

    return {
        "paper_vector_ids": paper_vector_ids,
        "chunk_vector_ids": chunk_vector_ids,
    }


def paper_recall(
    question: str,
    papers: list[schemas.PaperMetadata],
    top_p: int,
) -> list[tuple[float, schemas.PaperMetadata]]:
    if not papers:
        return []
    try:
        import chromadb

        client = chromadb.PersistentClient(path=VECTOR_DB_PATH)
        collection = client.get_or_create_collection(name=PAPER_COLLECTION)
        ensure_paper_vectors(collection, papers)
        query_embeddings, _, _ = embed_texts([question])
        if not query_embeddings:
            raise RuntimeError("embedding api unavailable")
        result = collection.query(
            query_embeddings=query_embeddings,
            n_results=min(top_p, len(papers)),
        )
        paper_map = {str(paper.paper_id): paper for paper in papers}
        recalled = []
        for paper_id, distance in zip(result.get("ids", [[]])[0], result.get("distances", [[]])[0]):
            paper = paper_map.get(str(paper_id))
            if paper:
                recalled.append((vector_score_from_distance(distance), paper))
        return recalled
    except Exception:
        query_vector = hash_embedding(question)
        recalled = []
        for paper in papers:
            paper_vector = hash_embedding(paper_metadata_text(paper))
            score = sum(a * b for a, b in zip(query_vector, paper_vector))
            if score > 0:
                recalled.append((score, paper))
        recalled.sort(key=lambda item: item[0], reverse=True)
        return recalled[:min(top_p, len(papers))]


def chunk_vector_recall(
    question: str,
    chunks: list[schemas.PaperChunk],
    top_n: int,
    candidate_paper_ids: set[int] | None = None,
) -> list[tuple[float, schemas.PaperChunk]]:
    if not chunks:
        return []
    try:
        import chromadb

        client = chromadb.PersistentClient(path=VECTOR_DB_PATH)
        collection = client.get_or_create_collection(name=CHUNK_COLLECTION)
        ensure_chunk_vectors(collection, chunks)
        query_embeddings, _, _ = embed_texts([question])
        if not query_embeddings:
            raise RuntimeError("embedding api unavailable")
        n_results = min(max(top_n, 1), len(chunks))
        query_kwargs = {
            "query_embeddings": query_embeddings,
            "n_results": n_results,
        }
        if candidate_paper_ids:
            query_kwargs["where"] = {"paper_id": {"$in": list(candidate_paper_ids)}}
        try:
            result = collection.query(**query_kwargs)
        except Exception:
            result = collection.query(query_embeddings=query_embeddings, n_results=n_results)

        chunk_map = {str(chunk.chunk_id): chunk for chunk in chunks}
        recalled = []
        for chunk_id, distance in zip(result.get("ids", [[]])[0], result.get("distances", [[]])[0]):
            chunk = chunk_map.get(str(chunk_id))
            if chunk and (not candidate_paper_ids or chunk.paper_id in candidate_paper_ids):
                recalled.append((vector_score_from_distance(distance), chunk))
        return recalled
    except Exception:
        query_vector = hash_embedding(question)
        recalled = []
        for chunk in chunks:
            if candidate_paper_ids and chunk.paper_id not in candidate_paper_ids:
                continue
            chunk_vector = hash_embedding(chunk.content)
            score = sum(a * b for a, b in zip(query_vector, chunk_vector))
            if score > 0:
                recalled.append((score, chunk))
        recalled.sort(key=lambda item: item[0], reverse=True)
        return recalled[:min(top_n, len(recalled))]


def lexical_score(question: str, chunk: schemas.PaperChunk) -> float:
    query_terms = Counter(tokenize(question))
    if not query_terms:
        return 0.0
    terms = Counter(tokenize(chunk.content))
    overlap = sum(min(count, terms.get(term, 0)) for term, count in query_terms.items())
    phrase_bonus = 2 if question.lower() in chunk.content.lower() else 0
    return (overlap + phrase_bonus) / math.sqrt(max(len(terms), 1))


def section_bonus(chunk: schemas.PaperChunk) -> float:
    section = f"{chunk.section_title} {chunk.section_path}".lower()
    if any(key in section for key in ["abstract", "摘要", "conclusion", "结论"]):
        return 0.08
    if any(key in section for key in ["method", "methodology", "approach", "方法"]):
        return 0.05
    if chunk.block_type == "table":
        return 0.03
    return 0.0


def rerank_candidates(
    question: str,
    scored: list[tuple[float, schemas.PaperChunk]],
    top_k: int,
) -> tuple[list[tuple[float, schemas.PaperChunk]], schemas.RerankStatus]:
    if not scored:
        return [], schemas.RerankStatus(reason="no_candidates")
    shortlist = scored[:min(len(scored), max(top_k * 5, 20))]
    documents = [
        (
            f"论文：{chunk.paper_title}\n"
            f"页码：第 {chunk.page} 页\n"
            f"章节：{clean_section_label(chunk.section_path or chunk.section_title) or infer_section_from_content(chunk.content) or '题名/正文前置部分'}\n"
            f"类型：{chunk.block_type}\n"
            f"正文：{chunk.content[:1600]}"
        )
        for _, chunk in shortlist
    ]
    reranked, model, provider, reason = rerank_texts(question, documents, top_n=min(len(documents), max(top_k * 3, top_k)))
    status = schemas.RerankStatus(
        enabled=bool(reranked and provider != "local"),
        model=model,
        provider=provider,
        reason=reason,
        candidate_count=len(shortlist),
    )
    if not reranked or provider == "local":
        return scored[:top_k], status

    max_base = max((score for score, _ in shortlist), default=1.0) or 1.0
    rerank_map = {index: score for index, score in reranked}
    merged = []
    for index, (base_score, chunk) in enumerate(shortlist):
        if index not in rerank_map:
            continue
        normalized_base = base_score / max_base
        final_score = 0.78 * rerank_map[index] + 0.22 * normalized_base
        merged.append((final_score, chunk))
    merged.sort(key=lambda item: item[0], reverse=True)
    return merged[:top_k], status


def rerank_paper_candidates(
    question: str,
    scored: list[tuple[float, schemas.PaperMetadata]],
    top_k: int,
) -> tuple[list[tuple[float, schemas.PaperMetadata]], schemas.RerankStatus]:
    if not scored:
        return [], schemas.RerankStatus(reason="no_candidate_papers")
    shortlist = scored[:min(len(scored), max(top_k * 3, top_k))]
    documents = [
        (
            f"标题：{paper.title}\n"
            f"作者：{paper.authors}\n"
            f"年份：{paper.publish_year or ''}\n"
            f"关键词：{paper.keywords}\n"
            f"摘要：{paper.abstract}\n"
        )
        for _, paper in shortlist
    ]
    reranked, model, provider, reason = rerank_texts(question, documents, top_n=min(len(documents), top_k))
    status = schemas.RerankStatus(
        enabled=bool(reranked and provider != "local"),
        model=model,
        provider=provider,
        reason=reason,
        candidate_count=len(shortlist),
    )
    if not reranked or provider == "local":
        return shortlist[:top_k], status

    max_base = max((score for score, _ in shortlist), default=1.0) or 1.0
    rerank_map = {index: score for index, score in reranked}
    merged = []
    for index, (base_score, paper) in enumerate(shortlist):
        if index not in rerank_map:
            continue
        normalized_base = base_score / max_base
        final_score = 0.82 * rerank_map[index] + 0.18 * normalized_base
        merged.append((final_score, paper))
    merged.sort(key=lambda item: item[0], reverse=True)
    return merged[:top_k], status


def metadata_relevance_score(question: str, paper: schemas.PaperMetadata | None) -> float:
    if not question or paper is None:
        return 0.0
    query_terms = Counter(tokenize(question))
    if not query_terms:
        return 0.0
    text = " ".join([
        paper.title or "",
        paper.authors or "",
        paper.abstract or "",
        paper.keywords or "",
        paper.venue or "",
    ])
    terms = Counter(tokenize(text))
    overlap = sum(min(count, terms.get(term, 0)) for term, count in query_terms.items())
    title_terms = Counter(tokenize(paper.title or ""))
    title_overlap = sum(min(count, title_terms.get(term, 0)) for term, count in query_terms.items())
    return (overlap + 2 * title_overlap) / math.sqrt(max(len(terms), 1))


def section_coverage_score(sections: list[str]) -> float:
    buckets = {
        "abstract": ["abstract", "摘要"],
        "intro": ["introduction", "intro", "引言", "绪论"],
        "method": ["method", "methodology", "approach", "方法"],
        "experiment": ["experiment", "evaluation", "result", "实验", "评估", "结果"],
        "conclusion": ["conclusion", "discussion", "结论", "讨论"],
    }
    joined_sections = "\n".join(sections).lower()
    covered = sum(1 for keys in buckets.values() if any(key in joined_sections for key in keys))
    return min(covered / 3, 1.0)


def rrf_score(ranks: list[int], k: int = 60) -> float:
    return sum(1.0 / (k + rank) for rank in ranks)


def build_paper_rankings(
    passages: list[schemas.PaperSearchPassage],
    question: str = "",
    papers: list[schemas.PaperMetadata] | None = None,
    algorithm: str | None = None,
) -> list[schemas.PaperRanking]:
    grouped: dict[int, dict] = {}
    paper_map = {paper.paper_id: paper for paper in (papers or [])}
    for rank, passage in enumerate(passages, start=1):
        item = grouped.setdefault(passage.paper_id, {
            "paper_id": passage.paper_id,
            "paper_title": passage.paper_title,
            "score": 0.0,
            "passage_count": 0,
            "top_sections": [],
            "_scores": [],
            "_ranks": [],
        })
        item["score"] = max(item["score"], passage.score)
        item["passage_count"] += 1
        item["_scores"].append(float(passage.score))
        item["_ranks"].append(rank)
        section = passage.section_path or passage.section_title
        if section and section not in item["top_sections"]:
            item["top_sections"].append(section)

    algorithm = (algorithm or os.getenv("PAPER_RANKING_ALGORITHM", "weighted")).lower()
    max_chunk = max((max(item["_scores"]) for item in grouped.values()), default=1.0) or 1.0
    max_meta = max(
        (metadata_relevance_score(question, paper_map.get(paper_id)) for paper_id in grouped),
        default=1.0,
    ) or 1.0

    rankings = []
    for paper_id, item in grouped.items():
        scores = sorted(item.pop("_scores"), reverse=True)
        ranks = item.pop("_ranks")
        item["top_sections"] = item["top_sections"][:3]
        if algorithm == "max":
            final_score = max(scores) if scores else 0.0
        elif algorithm == "rrf":
            metadata_rank = 1
            if paper_map:
                metadata_order = sorted(
                    paper_map,
                    key=lambda pid: metadata_relevance_score(question, paper_map.get(pid)),
                    reverse=True,
                )
                metadata_rank = metadata_order.index(paper_id) + 1 if paper_id in metadata_order else len(metadata_order) + 1
            final_score = rrf_score([min(ranks), metadata_rank])
        else:
            top_chunk_score = (scores[0] / max_chunk) if scores else 0.0
            avg_top3_score = (sum(scores[:3]) / len(scores[:3]) / max_chunk) if scores else 0.0
            metadata_score = metadata_relevance_score(question, paper_map.get(paper_id)) / max_meta
            coverage_score = section_coverage_score(item["top_sections"])
            w_meta = float(os.getenv("PAPER_RANK_WEIGHT_METADATA", "0.50"))
            w_top = float(os.getenv("PAPER_RANK_WEIGHT_TOP_CHUNK", "0.30"))
            w_avg = float(os.getenv("PAPER_RANK_WEIGHT_AVG_TOP3", "0.15"))
            w_cov = float(os.getenv("PAPER_RANK_WEIGHT_SECTION_COVERAGE", "0.05"))
            final_score = (
                w_meta * metadata_score
                + w_top * top_chunk_score
                + w_avg * avg_top3_score
                + w_cov * coverage_score
            )
        item["score"] = float(final_score)
        rankings.append(schemas.PaperRanking(**item))
    rankings.sort(key=lambda item: (item.score, item.passage_count), reverse=True)
    return rankings


def recall_and_score_candidates(
    question: str,
    chunks: list[schemas.PaperChunk],
    top_k: int,
    papers: list[schemas.PaperMetadata] | None = None,
) -> list[tuple[float, schemas.PaperChunk]]:
    papers = papers or fallback_papers_from_chunks(chunks)
    top_p = min(max(top_k, 3), len(papers)) if papers else 0
    recalled_papers = paper_recall(question, papers, top_p)
    paper_scores = {paper.paper_id: score for score, paper in recalled_papers}
    candidate_paper_ids = set(paper_scores.keys())

    paper_first = chunk_vector_recall(
        question,
        chunks,
        top_n=max(top_k * 5, 20),
        candidate_paper_ids=candidate_paper_ids or None,
    )
    global_fallback = chunk_vector_recall(
        question,
        chunks,
        top_n=max(top_k * 2, 8),
        candidate_paper_ids=None,
    )

    vector_scores: dict[int, float] = {}
    candidates: dict[int, schemas.PaperChunk] = {}
    for score, chunk in [*paper_first, *global_fallback]:
        candidates[chunk.chunk_id] = chunk
        vector_scores[chunk.chunk_id] = max(score, vector_scores.get(chunk.chunk_id, 0.0))

    if not candidates:
        candidates = {chunk.chunk_id: chunk for chunk in chunks}

    scored = []
    for chunk in candidates.values():
        chunk_score = vector_scores.get(chunk.chunk_id, 0.0)
        paper_score = paper_scores.get(chunk.paper_id, 0.0)
        score = (
            0.58 * chunk_score
            + 0.24 * paper_score
            + 0.14 * lexical_score(question, chunk)
            + section_bonus(chunk)
        )
        if score > 0:
            scored.append((score, chunk))

    scored.sort(key=lambda item: item[0], reverse=True)
    return scored


def build_passages_from_scored(
    scored: list[tuple[float, schemas.PaperChunk]],
    top_k: int,
) -> list[schemas.PaperSearchPassage]:
    return [
        schemas.PaperSearchPassage(
            paper_id=chunk.paper_id,
            paper_title=chunk.paper_title,
            chunk_id=chunk.chunk_id,
            page=chunk.page,
            chunk_index=chunk.chunk_index,
            section_title=chunk.section_title,
            section_path=chunk.section_path,
            block_type=chunk.block_type,
            content=chunk.content,
            score=float(score),
        )
        for score, chunk in scored[:top_k]
    ]


def rrf_fuse_orders(route_orders: dict[str, list[int]], weights: dict[str, float] | None = None, k: int = 60):
    weights = weights or {}
    scores: dict[int, float] = {}
    ranks: dict[int, dict[str, int]] = {}
    for route, order in route_orders.items():
        weight = weights.get(route, 1.0)
        seen: set[int] = set()
        for rank, paper_id in enumerate(order, start=1):
            if paper_id in seen:
                continue
            seen.add(paper_id)
            ranks.setdefault(paper_id, {})[route] = rank
            scores[paper_id] = scores.get(paper_id, 0.0) + weight / (k + rank)
    fused = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    return fused, ranks


def chunk_hits_to_paper_order(
    chunk_hits: list[tuple[float, schemas.PaperChunk]],
    max_chunks_per_paper: int = 3,
):
    order: list[int] = []
    seen: set[int] = set()
    evidence: dict[int, list[tuple[float, schemas.PaperChunk]]] = {}
    for score, chunk in chunk_hits:
        if chunk.paper_id not in seen:
            seen.add(chunk.paper_id)
            order.append(chunk.paper_id)
        bucket = evidence.setdefault(chunk.paper_id, [])
        if len(bucket) < max_chunks_per_paper:
            bucket.append((score, chunk))
    return order, evidence


def build_rankings_from_order(
    paper_order: list[int],
    scores: dict[int, float],
    papers: list[schemas.PaperMetadata],
    evidence: dict[int, list[tuple[float, schemas.PaperChunk]]] | None = None,
) -> list[schemas.PaperRanking]:
    paper_map = {paper.paper_id: paper for paper in papers}
    evidence = evidence or {}
    rankings = []
    for paper_id in paper_order:
        paper = paper_map.get(paper_id)
        if not paper:
            continue
        chunks = evidence.get(paper_id, [])
        sections: list[str] = []
        for _, chunk in chunks:
            section = chunk.section_path or chunk.section_title
            if section and section not in sections:
                sections.append(section)
        rankings.append(schemas.PaperRanking(
            paper_id=paper.paper_id,
            paper_title=paper.title,
            score=float(scores.get(paper_id, 0.0)),
            passage_count=len(chunks),
            top_sections=sections[:3],
        ))
    return rankings


def build_passages_for_ranked_papers(
    paper_order: list[int],
    evidence: dict[int, list[tuple[float, schemas.PaperChunk]]],
    top_k: int,
) -> list[schemas.PaperSearchPassage]:
    passages: list[schemas.PaperSearchPassage] = []
    for paper_id in paper_order:
        chunks = evidence.get(paper_id, [])
        for score, chunk in chunks[:2]:
            passages.append(schemas.PaperSearchPassage(
                paper_id=chunk.paper_id,
                paper_title=chunk.paper_title,
                chunk_id=chunk.chunk_id,
                page=chunk.page,
                chunk_index=chunk.chunk_index,
                section_title=chunk.section_title,
                section_path=chunk.section_path,
                block_type=chunk.block_type,
                content=chunk.content,
                score=float(score),
            ))
            if len(passages) >= top_k:
                return passages
    return passages


def search_papers_with_status(
    question: str,
    chunks: list[schemas.PaperChunk],
    top_k: int,
    papers: list[schemas.PaperMetadata] | None = None,
    recommendation_top_k: int = 18,
) -> tuple[list[schemas.PaperSearchPassage], list[schemas.PaperRanking], schemas.RerankStatus]:
    papers = papers or fallback_papers_from_chunks(chunks)
    if not papers or not chunks:
        return [], [], schemas.RerankStatus(reason="no_papers_or_chunks")

    final_depth = min(max(1, min(int(recommendation_top_k or 18), 30)), len(papers))
    paper_recall_depth = min(max(final_depth * 5, 60), len(papers))
    chunk_recall_depth = min(max(final_depth * 12, 80), len(chunks))

    paper_hits = paper_recall(question, papers, paper_recall_depth)
    paper_reranked, rerank_status = rerank_paper_candidates(question, paper_hits, final_depth)
    paper_rerank_order = [paper.paper_id for _, paper in paper_reranked]
    paper_rerank_scores = {paper.paper_id: score for score, paper in paper_reranked}

    chunk_hits = chunk_vector_recall(question, chunks, chunk_recall_depth)
    chunk_order, chunk_evidence = chunk_hits_to_paper_order(chunk_hits)

    fused, _ = rrf_fuse_orders(
        {
            "paper_rerank": paper_rerank_order,
            "chunk_dense": chunk_order,
        },
        {
            "paper_rerank": 1.0,
            "chunk_dense": 1.0,
        },
    )
    final_order = [paper_id for paper_id, _ in fused[:final_depth]]
    final_scores = {paper_id: score for paper_id, score in fused}
    for paper_id, score in paper_rerank_scores.items():
        final_scores[paper_id] = final_scores.get(paper_id, 0.0) + 0.001 * score

    passages = build_passages_for_ranked_papers(final_order, chunk_evidence, top_k)
    if len(passages) < top_k:
        used = {passage.chunk_id for passage in passages}
        final_paper_ids = set(final_order)
        supplemental = [
            (score, chunk)
            for score, chunk in chunk_hits
            if chunk.chunk_id not in used and chunk.paper_id in final_paper_ids
        ]
        passages.extend(build_passages_from_scored(supplemental, top_k - len(passages)))

    rankings = build_rankings_from_order(final_order, final_scores, papers, chunk_evidence)
    if rerank_status.reason:
        rerank_status.reason = f"paper-rerank + chunk-dense RRF ensemble; {rerank_status.reason}"
    else:
        rerank_status.reason = "paper-rerank + chunk-dense RRF ensemble"
    return passages[:top_k], rankings, rerank_status


def select_full_paper_context(
    question: str,
    papers: list[schemas.PaperMetadata],
    chunks: list[schemas.PaperChunk],
) -> tuple[list[schemas.PaperMetadata], list[schemas.PaperChunk], dict, schemas.RerankStatus]:
    max_papers = int(os.getenv("FULL_PAPER_MAX_PAPERS", "3"))
    recalled = paper_recall(question, papers, len(papers)) if papers else []
    recalled_ids = {paper.paper_id for _, paper in recalled}
    scored_by_id = {paper.paper_id: score for score, paper in recalled}
    for paper in papers:
        if paper.paper_id not in recalled_ids:
            score = metadata_relevance_score(question, paper)
            if score > 0:
                scored_by_id[paper.paper_id] = score
    if not scored_by_id:
        scored_by_id = {
            paper.paper_id: 1.0 / (index + 1)
            for index, paper in enumerate(papers)
        }
    scored_papers = [
        (scored_by_id[paper.paper_id], paper)
        for paper in papers
        if paper.paper_id in scored_by_id
    ]
    scored_papers.sort(key=lambda item: item[0], reverse=True)
    selected_scored, rerank_status = rerank_paper_candidates(question, scored_papers, max_papers)
    paper_order = [paper.paper_id for _, paper in selected_scored]
    paper_score = {paper.paper_id: score for score, paper in selected_scored}
    chunk_map: dict[int, list[schemas.PaperChunk]] = {}
    for chunk in chunks:
        if chunk.paper_id in paper_order:
            chunk_map.setdefault(chunk.paper_id, []).append(chunk)

    selected_chunks: list[schemas.PaperChunk] = []
    selected_paper_ids: list[int] = []
    for paper_id in paper_order:
        paper_chunks = sorted(
            chunk_map.get(paper_id, []),
            key=lambda item: (item.chunk_index, item.page, item.chunk_id),
        )
        if paper_chunks:
            selected_chunks.extend(paper_chunks)
            selected_paper_ids.append(paper_id)

    selected_set = set(selected_paper_ids)
    selected_papers = sorted(
        [paper for paper in papers if paper.paper_id in selected_set],
        key=lambda paper: paper_order.index(paper.paper_id),
    )
    used_total = sum(len(chunk.content or "") for chunk in selected_chunks)
    budget = {
        "selected_papers": len(selected_papers),
        "input_papers": len(papers),
        "selected_chunks": len(selected_chunks),
        "input_chunks": len(chunks),
        "used_chars": used_total,
        "max_papers": max_papers,
        "max_total_chars": 0,
        "max_chars_per_paper": 0,
        "paper_scores": {str(paper_id): paper_score.get(paper_id, 0.0) for paper_id in paper_order},
    }
    return selected_papers, selected_chunks, budget, rerank_status


def score_chunks_with_status(
    question: str,
    chunks: list[schemas.PaperChunk],
    top_k: int,
    papers: list[schemas.PaperMetadata] | None = None,
) -> tuple[list[schemas.PaperSearchPassage], schemas.RerankStatus]:
    passages, _, rerank_status = search_papers_with_status(question, chunks, top_k, papers)
    return passages, rerank_status


def score_chunks(
    question: str,
    chunks: list[schemas.PaperChunk],
    top_k: int,
    papers: list[schemas.PaperMetadata] | None = None,
) -> list[schemas.PaperSearchPassage]:
    passages, _ = score_chunks_with_status(question, chunks, top_k, papers)
    return passages


def build_extractive_answer(question: str, passages: list[schemas.PaperSearchPassage]) -> str:
    if not passages:
        return (
            "## 论文证据不足\n\n"
            "当前论文库没有检索到能直接支持该问题的片段。可以继续换关键词提问，或上传更相关的论文。\n\n"
            "## 通用知识补充\n\n"
            "最终生成模型当前不可用，因此这里不补充模型参数知识，避免把未由论文库支持的内容误写成结论。"
        )
    rankings = build_paper_rankings(passages)
    passages_by_paper: dict[int, list[schemas.PaperSearchPassage]] = {}
    for passage in passages:
        passages_by_paper.setdefault(passage.paper_id, []).append(passage)

    lines = [
        "最终生成模型当前不可用，以下为本地抽取式 fallback，格式仍按论文排序组织。",
        "",
    ]
    for paper_index, ranking in enumerate(rankings, start=1):
        paper_passages = sorted(
            passages_by_paper.get(ranking.paper_id, []),
            key=lambda item: (item.chunk_index, item.page, item.chunk_id),
        )
        if not paper_passages:
            continue
        first = paper_passages[0]
        lines.extend([
            f"## {paper_index}. 《{ranking.paper_title}》",
            "",
            f"**概括：** 该论文在当前问题下命中了 {ranking.passage_count} 个片段，最高相关度 {ranking.score:.3f}。由于最终 LLM 不可用，此处只根据命中片段做保守概括。",
            "",
            "**命中章节和章节内容：**",
        ])
        for passage in paper_passages:
            section = (
                clean_section_label(passage.section_path or passage.section_title)
                or infer_section_from_content(passage.content)
                or "题名/正文前置部分"
            )
            snippet = passage.content[:320].strip()
            lines.append(
                f"- 《{passage.paper_title}》第 {passage.page} 页，{section}：{snippet}"
            )
        lines.append("")
    lines.extend([
        "## 通用知识补充",
        "",
        "最终生成模型当前不可用，因此本地 fallback 不补充模型参数知识；以上内容均来自检索片段。建议打开右侧论文详情核对原文上下文。",
    ])
    return "\n".join(lines)


def clean_section_label(section: str) -> str:
    raw_parts = [
        " ".join(raw_part.split()).strip(" -:：;；")
        for raw_part in (section or "").split(">")
    ]
    raw_parts = [part for part in raw_parts if part]
    only_abstract = len(raw_parts) == 1 and raw_parts[0].lower() in {"abstract", "摘要"}
    cleaned_parts = []
    for part in raw_parts:
        if part.lower() in {"abstract", "摘要"} and not only_abstract:
            continue
        has_letters = bool(re.search(r"[A-Za-z\u4e00-\u9fff]", part))
        if not has_letters:
            continue
        cleaned_parts.append(part)
    return " > ".join(cleaned_parts)


def infer_section_from_content(content: str) -> str:
    text = " ".join((content or "").split())
    patterns = [
        r"\b(\d+(?:\.\d+)*)\s+([A-Z][A-Za-z][A-Za-z \-/]{2,80})",
        r"\b([IVX]+)\.\s+([A-Z][A-Za-z][A-Za-z \-/]{2,80})",
        r"\b(Intro(?:duction)?|Related Work|Background|Method(?:ology)?|Approach|Experiment(?:s)?|Evaluation|Results|Discussion|Conclusion)\b",
        r"(引言|绪论|相关工作|背景|方法|实验|评估|结果|讨论|结论)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if not match:
            continue
        if len(match.groups()) >= 2:
            section = f"{match.group(1)} {match.group(2)}"
        else:
            section = match.group(1)
        section = section.strip(" .:-;，。；：")
        if section and section.lower() not in {"abstract", "摘要"}:
            return section[:120]
    return ""


def passage_context_line(passage: schemas.PaperSearchPassage) -> str:
    section = (
        clean_section_label(passage.section_path or passage.section_title)
        or infer_section_from_content(passage.content)
        or "题名/正文前置部分"
    )
    return (
        f"页码：第 {passage.page} 页；章节：{section}；段落类型：{passage.block_type}\n"
        f"{passage.content}"
    )


def chunk_context_line(chunk: schemas.PaperChunk) -> str:
    section = (
        clean_section_label(chunk.section_path or chunk.section_title)
        or infer_section_from_content(chunk.content)
        or "题名/正文前置部分"
    )
    return (
        f"页码：第 {chunk.page} 页；章节：{section}；段落类型：{chunk.block_type}\n"
        f"{chunk.content}"
    )


def build_rag_messages(
    question: str,
    passages: list[schemas.PaperSearchPassage],
    paper_rankings: list[schemas.PaperRanking] | None = None,
    history: list[schemas.Message] | None = None,
    full_chunks: list[schemas.PaperChunk] | None = None,
    use_full_papers: bool = False,
) -> list[dict]:
    paper_rankings = paper_rankings or build_paper_rankings(passages)
    passages_by_paper = {}
    for passage in passages:
        passages_by_paper.setdefault(passage.paper_id, []).append(passage)
    full_chunks_by_paper: dict[int, list[schemas.PaperChunk]] = {}
    for chunk in full_chunks or []:
        full_chunks_by_paper.setdefault(chunk.paper_id, []).append(chunk)
    context_parts = []
    for paper_index, paper in enumerate(paper_rankings, start=1):
        context_parts.append(
            f"论文 {paper_index}：《{paper.paper_title}》"
        )
        if use_full_papers and full_chunks_by_paper.get(paper.paper_id):
            ordered_chunks = sorted(
                full_chunks_by_paper[paper.paper_id],
                key=lambda item: (item.chunk_index, item.page, item.chunk_id),
            )
            context_parts.append("全文抽取内容：")
            context_parts.extend(chunk_context_line(chunk) for chunk in ordered_chunks)
        else:
            paper_passages = sorted(
                passages_by_paper.get(paper.paper_id, []),
                key=lambda item: (item.chunk_index, item.page, item.chunk_id),
            )
            if not paper_passages:
                continue
            context_parts.append("检索命中内容：")
            context_parts.extend(passage_context_line(passage) for passage in paper_passages)
    context = "\n\n".join(context_parts)
    history_text = "\n".join(
        f"{message.role}: {message.content[:700]}"
        for message in (history or [])[-8:]
        if message.role in {"user", "assistant"} and message.content.strip()
    )
    context_label = "候选论文全文抽取内容" if use_full_papers else "候选论文检索片段"
    prompt = (
        "请根据用户问题回答。下面给出的是系统检索到的候选论文上下文，可能包含多篇论文和 PDF 抽取噪声。\n"
        "用户指令优先：如果用户只问某一篇，就只回答那一篇；如果用户要求比较或概括多篇，再使用多篇内容。\n"
        "回答时尽量基于给定上下文，引用论文内容时写清论文标题、页码或章节；上下文不足时直接说明证据不足。\n\n"
        f"历史对话：\n{history_text or '无'}\n\n"
        f"用户问题：\n{question}\n\n"
        f"{context_label}：\n{context or '无相关内容'}"
    )
    return [
        {
            "role": "system",
            "content": "你是严谨的中文论文问答助手。按用户意图回答，不编造引用，不把上下文外信息伪装成论文证据。",
        },
        {"role": "user", "content": prompt},
    ]


def answer_question(
    question: str,
    passages: list[schemas.PaperSearchPassage],
    paper_rankings: list[schemas.PaperRanking] | None = None,
    history: list[schemas.Message] | None = None,
    full_chunks: list[schemas.PaperChunk] | None = None,
    use_full_papers: bool = False,
) -> tuple[str, str, str]:
    answer, model, provider = chat_completion(
        build_rag_messages(question, passages, paper_rankings, history, full_chunks, use_full_papers)
    )
    if not answer:
        return build_extractive_answer(question, passages), model, provider
    return answer, model, provider


def stream_answer_question(
    question: str,
    passages: list[schemas.PaperSearchPassage],
    paper_rankings: list[schemas.PaperRanking] | None = None,
    history: list[schemas.Message] | None = None,
    full_chunks: list[schemas.PaperChunk] | None = None,
    use_full_papers: bool = False,
):
    yielded = False
    try:
        for content, model, provider in stream_chat_content(
            build_rag_messages(question, passages, paper_rankings, history, full_chunks, use_full_papers)
        ):
            yielded = True
            yield content, model, provider
    except Exception:
        yielded = False
    if not yielded:
        yield build_extractive_answer(question, passages), "local-extractive", "local"

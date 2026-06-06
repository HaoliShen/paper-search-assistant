from datetime import datetime, timedelta, timezone
import math
import re
import json
import time
import xml.etree.ElementTree as ET
from typing import Annotated, List
from pathlib import Path

import jwt
from fastapi import Depends, FastAPI, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jwt.exceptions import InvalidTokenError
from pydantic import BaseModel

from sqlalchemy.orm import Session
from sqlalchemy import text

import crud, models, schemas
from database import SessionLocal, engine
from security import verify_password

import requests
from paper_utils import (
    extract_document_chunks,
    extract_paper_metadata,
    normalize_paper_url,
    stored_filename,
)


# to get a string like this run:
# openssl rand -hex 32
SECRET_KEY = "09d25e094faa6ca2556c818166b7a9563b93f7099f6f0f4caa6cf63b88e8d3e7"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30
ADMIN_KEY = "1234"


models.Base.metadata.create_all(bind=engine)
PAPER_LIBRARY_DIR = Path(__file__).with_name("paper_library")
PAPER_LIBRARY_DIR.mkdir(exist_ok=True)


def ensure_database_schema():
    alter_statements = [
        "ALTER TABLE papers ADD COLUMN document_type VARCHAR(32) DEFAULT 'pdf'",
        "ALTER TABLE papers ADD COLUMN file_path VARCHAR(512) DEFAULT ''",
        "ALTER TABLE papers ADD COLUMN source_url VARCHAR(1024) DEFAULT ''",
        "ALTER TABLE papers ADD COLUMN arxiv_id VARCHAR(64) DEFAULT ''",
        "ALTER TABLE papers ADD COLUMN keywords TEXT",
        "ALTER TABLE papers ADD COLUMN venue VARCHAR(256) DEFAULT ''",
        "ALTER TABLE papers ADD COLUMN publish_year INT NULL",
        "ALTER TABLE papers ADD COLUMN metadata_text TEXT",
        "ALTER TABLE paper_chunks ADD COLUMN section_title VARCHAR(512) DEFAULT ''",
        "ALTER TABLE paper_chunks ADD COLUMN section_path VARCHAR(1024) DEFAULT ''",
        "ALTER TABLE paper_chunks ADD COLUMN block_type VARCHAR(64) DEFAULT 'paragraph'",
        "ALTER TABLE users ADD COLUMN is_active BOOLEAN DEFAULT TRUE",
        "ALTER TABLE users ADD COLUMN is_superuser BOOLEAN DEFAULT FALSE",
    ]
    with engine.begin() as conn:
        for statement in alter_statements:
            try:
                conn.execute(text(statement))
            except Exception:
                pass
        for statement in [
            "UPDATE papers SET keywords = '' WHERE keywords IS NULL",
            "UPDATE papers SET venue = '' WHERE venue IS NULL",
            "UPDATE papers SET metadata_text = '' WHERE metadata_text IS NULL",
            "UPDATE papers SET metadata_text = CONCAT('Title: ', COALESCE(title, ''), '\nAuthors: ', COALESCE(authors, ''), '\nAbstract: ', COALESCE(abstract, '')) WHERE metadata_text = ''",
            "UPDATE users SET is_active = TRUE WHERE is_active IS NULL",
            "UPDATE users SET is_superuser = FALSE WHERE is_superuser IS NULL",
        ]:
            conn.execute(text(statement))


ensure_database_schema()


class Token(BaseModel):
    access_token: str
    token_type: str


class TokenData(BaseModel):
    username: str | None = None


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

app = FastAPI()
ALGO_BASE_URL = "http://localhost:8001"


def fetch_arxiv_metadata(arxiv_id: str) -> dict:
    if not arxiv_id:
        return {}
    try:
        response = requests.get(
            "https://export.arxiv.org/api/query",
            params={"id_list": arxiv_id},
            timeout=12,
            headers={"User-Agent": "paper-search-assistant/1.0"},
        )
        response.raise_for_status()
        root = ET.fromstring(response.content)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        entry = root.find("atom:entry", ns)
        if entry is None:
            return {}
        title = " ".join((entry.findtext("atom:title", default="", namespaces=ns) or "").split())
        abstract = " ".join((entry.findtext("atom:summary", default="", namespaces=ns) or "").split())
        authors = [
            " ".join((author.findtext("atom:name", default="", namespaces=ns) or "").split())
            for author in entry.findall("atom:author", ns)
        ]
        published = entry.findtext("atom:published", default="", namespaces=ns) or ""
        year_match = re.match(r"(\d{4})", published)
        return {
            "title_hint": title,
            "authors_hint": ", ".join(author for author in authors if author),
            "abstract_hint": abstract,
            "publish_year_hint": int(year_match.group(1)) if year_match else None,
        }
    except Exception:
        return {}


# Dependency
def get_session():
    with SessionLocal() as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


def authenticate_user(db: Session, username: str, password: str):
    user = crud.get_user_by_username(db, username)
    if not user:
        return False
    if not verify_password(password, user.hashed_password):
        return False
    return user


def verify_admin_request(is_superuser: bool, admin_key: str):
    if is_superuser and admin_key != ADMIN_KEY:
        raise HTTPException(status_code=403, detail="Invalid administrator key")


def ensure_superuser(current_user: models.User):
    if not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Administrator permission required")


def create_access_token(data: dict, expires_delta: timedelta | None = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=15)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


async def get_current_user(
        token: Annotated[str, Depends(oauth2_scheme)],
        db: SessionDep
):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
        token_data = TokenData(username=username)
    except InvalidTokenError:
        raise credentials_exception
    user = crud.get_user_by_username(db, username=token_data.username)
    if user is None:
        raise credentials_exception
    return user


async def get_current_active_user(
    current_user: Annotated[schemas.User, Depends(get_current_user)],
):
    if not current_user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    return current_user


@app.post("/token")
async def login_for_access_token(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: SessionDep
) -> Token:
    user = authenticate_user(db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled",
        )
    requested_role = form_data.scopes[0] if form_data.scopes else "normal"
    admin_key = form_data.scopes[1] if len(form_data.scopes) > 1 else ""
    if requested_role == "admin":
        if admin_key != ADMIN_KEY:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid administrator key")
        if not user.is_superuser:
            user = crud.set_user_superuser(db, user, True)
    elif user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator account requires administrator login",
        )
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.username}, expires_delta=access_token_expires
    )
    return Token(access_token=access_token, token_type="bearer")


@app.get("/users/me/", response_model=schemas.User)
async def read_users_me(
    current_user: Annotated[schemas.User, Depends(get_current_active_user)],
):
    return current_user


@app.post("/users/", response_model=schemas.User)
def create_user(user: schemas.UserCreate, db: SessionDep):
    verify_admin_request(user.is_superuser, user.admin_key)
    db_user = crud.get_user_by_username(db, user.username)
    if db_user:
        raise HTTPException(status_code=400, detail="Username already registered")
    return crud.create_user(db=db, user=user)


@app.get("/users/", response_model=schemas.UserList)
async def read_users(
        current_user: Annotated[models.User, Depends(get_current_active_user)],
        db: SessionDep,
        skip: int = 0,
        limit: int = 100,
):
    ensure_superuser(current_user)
    users = crud.get_users(db, skip=skip, limit=limit)
    return schemas.UserList(total=crud.count_users(db), users=users)


@app.get("/users/{user_id}", response_model=schemas.User)
async def read_user(
        current_user: Annotated[models.User, Depends(get_current_active_user)],
        user_id: int,
        db: SessionDep
):
    ensure_superuser(current_user)
    db_user = crud.get_user(db, user_id=user_id)
    if db_user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return db_user


def _local_search(question: str, chunks: list[dict], top_k: int):
    def terms(text: str):
        result = []
        word = []
        for ch in text.lower():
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

    query_terms = set(terms(question))
    scored = []
    for chunk in chunks:
        text = chunk["content"].lower()
        score = sum(text.count(term) for term in query_terms if term)
        if score:
            scored.append((score / math.sqrt(max(len(text), 1)), chunk))
    scored.sort(key=lambda item: item[0], reverse=True)
    passages = []
    for score, chunk in scored[:top_k]:
        passages.append({
            **chunk,
            "score": float(score),
        })
    if passages:
        answer = "算法层暂不可用，以下是业务层基于关键词检索得到的参考片段摘要：\n" + "\n".join(
            f"{idx + 1}. {p['paper_title']} 第 {p['page']} 页：{p['content'][:180]}"
            for idx, p in enumerate(passages[:3])
        )
    else:
        answer = "未在当前论文库中检索到相关内容。请先上传 PDF 或 DOCX 论文，或换一个更具体的问题。"
    return {
        "answer": answer,
        "passages": passages,
        "paper_rankings": build_paper_rankings_from_passages(passages),
        "rerank_status": {
            "enabled": False,
            "model": "",
            "provider": "business-fallback",
            "reason": "算法层不可用，使用业务层关键词融合排序",
            "candidate_count": len(scored),
        },
        "used_model": "local-keyword",
        "provider": "business-fallback",
    }


def build_paper_rankings_from_passages(passages: list[dict]):
    grouped = {}
    for passage in passages:
        item = grouped.setdefault(passage["paper_id"], {
            "paper_id": passage["paper_id"],
            "paper_title": passage["paper_title"],
            "score": 0.0,
            "passage_count": 0,
            "top_sections": [],
        })
        item["score"] = max(item["score"], float(passage.get("score", 0.0)))
        item["passage_count"] += 1
        section = passage.get("section_path") or passage.get("section_title") or ""
        if section and section not in item["top_sections"]:
            item["top_sections"].append(section)
    rankings = list(grouped.values())
    for item in rankings:
        item["top_sections"] = item["top_sections"][:3]
    rankings.sort(key=lambda item: (item["score"], item["passage_count"]), reverse=True)
    return rankings


def build_paper_payload(papers: list[models.Paper], ordered_ids: list[int] | None = None):
    if ordered_ids:
        order = {paper_id: index for index, paper_id in enumerate(ordered_ids)}
        papers = sorted(papers, key=lambda paper: order.get(paper.id, len(order)))
    return [{
        "paper_id": paper.id,
        "title": paper.title,
        "authors": paper.authors or "",
        "abstract": paper.abstract or "",
        "keywords": paper.keywords or "",
        "venue": paper.venue or "",
        "publish_year": paper.publish_year,
        "metadata_text": paper.metadata_text or "",
        "source_url": paper.source_url or "",
        "arxiv_id": paper.arxiv_id or "",
    } for paper in papers]


def build_search_payload(db: Session, search_request: schemas.PaperSearchRequest):
    rows = crud.get_all_chunks(db)
    candidate_order = search_request.candidate_paper_ids or []
    candidate_ids = set(candidate_order)
    if candidate_ids:
        rows = [(chunk, paper) for chunk, paper in rows if paper.id in candidate_ids]
    chunks = [{
        "chunk_id": chunk.id,
        "paper_id": paper.id,
        "paper_title": paper.title,
        "page": chunk.page,
        "chunk_index": chunk.chunk_index,
        "section_title": chunk.section_title or "",
        "section_path": chunk.section_path or "",
        "block_type": chunk.block_type or "paragraph",
        "content": chunk.content,
    } for chunk, paper in rows]
    paper_map = {}
    for _, paper in rows:
        paper_map[paper.id] = paper
    return {
        "question": search_request.question,
        "top_k": search_request.top_k,
        "recommendation_top_k": search_request.recommendation_top_k,
        "messages": [message.model_dump() for message in search_request.messages],
        "candidate_paper_ids": search_request.candidate_paper_ids,
        "use_full_papers": search_request.use_full_papers,
        "papers": build_paper_payload(list(paper_map.values()), candidate_order),
        "chunks": chunks,
    }


def create_paper_from_document(
        db: Session,
        data: bytes,
        filename: str,
        content_type: str = "",
        source_url: str = "",
        arxiv_id: str = "",
        metadata_hints: dict | None = None,
):
    if not data:
        raise HTTPException(status_code=400, detail="Document is empty")
    try:
        chunks, document_type = extract_document_chunks(data, filename, content_type)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse document: {exc}") from exc
    if not chunks:
        raise HTTPException(status_code=400, detail="No extractable text was found in this document")
    stored_name = stored_filename(filename, data)
    stored_path = PAPER_LIBRARY_DIR / stored_name
    stored_path.write_bytes(data)
    metadata_hints = metadata_hints or {}
    metadata = extract_paper_metadata(
        chunks,
        filename,
        source_url=source_url,
        arxiv_id=arxiv_id,
        title_hint=metadata_hints.get("title_hint", ""),
        authors_hint=metadata_hints.get("authors_hint", ""),
        abstract_hint=metadata_hints.get("abstract_hint", ""),
        publish_year_hint=metadata_hints.get("publish_year_hint"),
    )
    return crud.create_paper(
        db=db,
        title=metadata["title"],
        authors=metadata["authors"],
        source_filename=filename,
        document_type=document_type,
        file_path=str(stored_path.relative_to(Path(__file__).parent)),
        source_url=source_url,
        arxiv_id=arxiv_id,
        abstract=metadata["abstract"],
        keywords=metadata["keywords"],
        venue=metadata["venue"],
        publish_year=metadata["publish_year"],
        metadata_text=metadata["metadata_text"],
        chunks=chunks,
    )


@app.post("/papers/upload", response_model=schemas.Paper)
async def upload_paper(
        current_user: Annotated[schemas.User, Depends(get_current_active_user)],
        db: SessionDep,
        file: UploadFile = File(...)
):
    filename = file.filename or "paper"
    document_type = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if document_type not in {"pdf", "docx"}:
        raise HTTPException(status_code=400, detail="Only PDF and DOCX files are supported")
    data = await file.read()
    return create_paper_from_document(db, data, filename, file.content_type or "")


@app.post("/papers/import-url", response_model=schemas.Paper)
async def import_paper_url(
        current_user: Annotated[schemas.User, Depends(get_current_active_user)],
        db: SessionDep,
        request: schemas.PaperImportRequest,
):
    download_url, arxiv_id = normalize_paper_url(str(request.url))
    try:
        response = requests.get(download_url, timeout=45, headers={"User-Agent": "paper-search-assistant/1.0"})
        response.raise_for_status()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to download document: {exc}") from exc
    parsed_name = Path(download_url.split("?", 1)[0]).name or "downloaded_paper.pdf"
    if arxiv_id:
        parsed_name = f"arxiv_{arxiv_id}.pdf"
    metadata_hints = fetch_arxiv_metadata(arxiv_id)
    return create_paper_from_document(
        db,
        response.content,
        parsed_name,
        response.headers.get("content-type", ""),
        source_url=request.url,
        arxiv_id=arxiv_id,
        metadata_hints=metadata_hints,
    )


@app.get("/papers", response_model=schemas.PaperList)
async def list_papers(
        current_user: Annotated[schemas.User, Depends(get_current_active_user)],
        db: SessionDep,
        skip: int = 0,
        limit: int = 1000,
):
    return schemas.PaperList(
        total=crud.count_papers(db),
        papers=crud.get_papers(db, skip=skip, limit=limit),
    )


@app.get("/papers/{paper_id}", response_model=schemas.PaperDetail)
async def paper_detail(
        current_user: Annotated[schemas.User, Depends(get_current_active_user)],
        paper_id: int,
        db: SessionDep
):
    paper = crud.get_paper(db, paper_id=paper_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="Paper not found")
    return paper


@app.get("/papers/{paper_id}/file")
async def paper_file(
        current_user: Annotated[schemas.User, Depends(get_current_active_user)],
        paper_id: int,
        db: SessionDep
):
    paper = crud.get_paper(db, paper_id=paper_id)
    if paper is None or not paper.file_path:
        raise HTTPException(status_code=404, detail="Paper file not found")
    file_path = Path(__file__).parent / paper.file_path
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Paper file not found")
    return FileResponse(file_path, filename=paper.source_filename)


@app.delete("/papers/{paper_id}")
async def delete_paper(
        current_user: Annotated[models.User, Depends(get_current_active_user)],
        paper_id: int,
        db: SessionDep,
):
    ensure_superuser(current_user)
    paper = crud.get_paper(db, paper_id=paper_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="Paper not found")

    chunk_ids = [chunk.id for chunk in paper.chunks]
    stored_file = None
    if paper.file_path:
        candidate = (Path(__file__).parent / paper.file_path).resolve()
        library_root = PAPER_LIBRARY_DIR.resolve()
        if str(candidate).startswith(str(library_root)) and candidate.exists():
            stored_file = candidate

    try:
        resp = requests.delete(
            f"{ALGO_BASE_URL}/paper-vectors/{paper_id}",
            json={"chunk_ids": chunk_ids},
            timeout=20,
        )
        resp.raise_for_status()
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Failed to delete Chroma vectors before deleting paper: {exc}",
        ) from exc

    crud.delete_paper(db, paper)
    if stored_file is not None:
        try:
            stored_file.unlink()
        except Exception:
            pass
    return {
        "message": "Paper deleted",
        "paper_id": paper_id,
        "total": crud.count_papers(db),
    }


@app.post("/paper-search", response_model=schemas.PaperSearchResponse)
async def paper_search(
        current_user: Annotated[schemas.User, Depends(get_current_active_user)],
        search_request: schemas.PaperSearchRequest,
        db: SessionDep
):
    payload = build_search_payload(db, search_request)
    chunks = payload["chunks"]
    if not chunks:
        return schemas.PaperSearchResponse(
            answer="论文库为空。请先上传 PDF 或 DOCX 论文后再提问。",
            papers=[],
            passages=[],
            paper_rankings=[],
            rerank_status=schemas.RerankStatus(reason="论文库为空"),
            used_model="none",
            provider="business",
        )
    try:
        resp = requests.post(f"{ALGO_BASE_URL}/paper-search", json=payload, timeout=90)
        resp.raise_for_status()
        result = resp.json()
    except Exception:
        result = _local_search(search_request.question, chunks, search_request.top_k)

    paper_ids = []
    for passage in result.get("passages", []):
        if passage["paper_id"] not in paper_ids:
            paper_ids.append(passage["paper_id"])
    for ranking in result.get("paper_rankings", []):
        if ranking["paper_id"] not in paper_ids:
            paper_ids.append(ranking["paper_id"])
    papers = [crud.get_paper(db, paper_id) for paper_id in paper_ids]
    papers = [paper for paper in papers if paper is not None]
    return schemas.PaperSearchResponse(
        answer=result.get("answer", ""),
        papers=papers,
        passages=result.get("passages", []),
        paper_rankings=result.get("paper_rankings", []),
        rerank_status=result.get("rerank_status", {}),
        used_model=result.get("used_model"),
        provider=result.get("provider"),
    )


@app.post("/paper-search/stream")
async def paper_search_stream(
        current_user: Annotated[schemas.User, Depends(get_current_active_user)],
        search_request: schemas.PaperSearchRequest,
        db: SessionDep
):
    payload = build_search_payload(db, search_request)
    chunks = payload["chunks"]

    if not chunks:
        def empty_generator():
            yield "event: stage\n"
            yield "data: " + json.dumps({
                "stage": "recall",
                "status": "completed",
                "label": "粗排（召回）",
                "duration_ms": 0,
                "detail": "论文库为空",
                "candidate_count": 0,
            }, ensure_ascii=False) + "\n\n"
            yield "event: stage\n"
            yield "data: " + json.dumps({
                "stage": "rerank",
                "status": "fallback",
                "label": "精排",
                "duration_ms": 0,
                "detail": "无候选片段",
                "candidate_count": 0,
            }, ensure_ascii=False) + "\n\n"
            yield "event: sources\n"
            yield "data: " + json.dumps({
                "passages": [],
                "paper_rankings": [],
                "rerank_status": {
                    "enabled": False,
                    "model": "",
                    "provider": "business",
                    "reason": "论文库为空",
                    "candidate_count": 0,
                },
            }, ensure_ascii=False) + "\n\n"
            yield "event: stage\n"
            yield "data: " + json.dumps({
                "stage": "llm",
                "status": "fallback",
                "label": "LLM 回复",
                "duration_ms": 0,
                "detail": "论文库为空，未调用模型",
                "model": "none",
                "provider": "business",
            }, ensure_ascii=False) + "\n\n"
            yield "event: delta\n"
            yield "data: " + json.dumps({"content": "论文库为空。请先上传 PDF 或 DOCX 论文后再提问。"}, ensure_ascii=False) + "\n\n"
            yield "event: done\n"
            yield "data: {\"used_model\": \"none\", \"provider\": \"business\"}\n\n"

        return StreamingResponse(
            empty_generator(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    def generator():
        try:
            with requests.post(
                f"{ALGO_BASE_URL}/paper-search/stream",
                json=payload,
                stream=True,
                timeout=120,
            ) as resp:
                resp.raise_for_status()
                for chunk in resp.iter_content(chunk_size=64):
                    if chunk:
                        yield chunk
        except Exception:
            recall_started = time.perf_counter()
            yield "event: stage\n"
            yield "data: " + json.dumps({
                "stage": "recall",
                "status": "running",
                "label": "粗排（召回）",
            }, ensure_ascii=False) + "\n\n"
            result = _local_search(search_request.question, chunks, search_request.top_k)
            recall_ms = (time.perf_counter() - recall_started) * 1000
            yield "event: stage\n"
            yield "data: " + json.dumps({
                "stage": "recall",
                "status": "completed",
                "label": "粗排（召回）",
                "duration_ms": recall_ms,
                "detail": f"业务层关键词 fallback，候选 {len(result['passages'])} 条",
                "candidate_count": len(result["passages"]),
            }, ensure_ascii=False) + "\n\n"
            yield "event: stage\n"
            yield "data: " + json.dumps({
                "stage": "rerank",
                "status": "fallback",
                "label": "精排",
                "duration_ms": 0,
                "detail": "算法层不可用，未调用 rerank",
                "model": "",
                "provider": "business-fallback",
                "candidate_count": len(result["passages"]),
            }, ensure_ascii=False) + "\n\n"
            yield "event: sources\n"
            yield "data: " + json.dumps({
                "passages": result["passages"],
                "paper_rankings": result.get("paper_rankings", []),
                "rerank_status": result.get("rerank_status", {}),
            }, ensure_ascii=False) + "\n\n"
            llm_started = time.perf_counter()
            yield "event: stage\n"
            yield "data: " + json.dumps({
                "stage": "llm",
                "status": "running",
                "label": "LLM 回复",
            }, ensure_ascii=False) + "\n\n"
            yield "event: delta\n"
            yield "data: " + json.dumps({"content": result["answer"]}, ensure_ascii=False) + "\n\n"
            llm_ms = (time.perf_counter() - llm_started) * 1000
            yield "event: stage\n"
            yield "data: " + json.dumps({
                "stage": "llm",
                "status": "fallback",
                "label": "LLM 回复",
                "duration_ms": llm_ms,
                "detail": f"{result['provider']} / {result['used_model']}",
                "model": result["used_model"],
                "provider": result["provider"],
            }, ensure_ascii=False) + "\n\n"
            yield "event: done\n"
            yield "data: " + json.dumps({
                "used_model": result["used_model"],
                "provider": result["provider"],
            }, ensure_ascii=False) + "\n\n"

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/users/name/{username}", response_model=schemas.User)
async def read_user(
        current_user: Annotated[models.User, Depends(get_current_active_user)],
        username: str,
        db: SessionDep
):
    if username != current_user.username:
        ensure_superuser(current_user)
    # print(current_user.username)
    db_user = crud.get_user_by_username(db, username=username)
    if db_user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return db_user


@app.patch("/users/name/{username}/status", response_model=schemas.User)
async def update_user_status(
        current_user: Annotated[models.User, Depends(get_current_active_user)],
        username: str,
        payload: schemas.UserStatusUpdate,
        db: SessionDep,
):
    ensure_superuser(current_user)
    db_user = crud.get_user_by_username(db, username=username)
    if db_user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if db_user.username == current_user.username and not payload.is_active:
        raise HTTPException(status_code=400, detail="Cannot disable current administrator")
    return crud.set_user_active(db, db_user, payload.is_active)


@app.delete("/users/name/{username}")
async def delete_user_by_name(
        current_user: Annotated[models.User, Depends(get_current_active_user)],
        username: str,
        db: SessionDep,
):
    ensure_superuser(current_user)
    db_user = crud.get_user_by_username(db, username=username)
    if db_user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if db_user.username == current_user.username:
        raise HTTPException(status_code=400, detail="Cannot delete current administrator")
    crud.delete_user(db, db_user)
    return {"message": "User deleted"}


@app.post("/chat", response_model=schemas.ChatResponse)
async def chat(
        current_user: Annotated[schemas.User, Depends(get_current_active_user)],
        chat_request: schemas.ChatRequest
):
    resp = requests.post(f'{ALGO_BASE_URL}/chat', json={
        'messages': [
            {
                'role': 'user',
                'content': chat_request.prompt,
            }
        ]
    }, timeout=90)
    return schemas.ChatResponse(response=resp.json()['choices'][0]['message']['content'])

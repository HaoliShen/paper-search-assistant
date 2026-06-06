import os
import re
import json
from pathlib import Path

import requests


LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "deepseek-v3.2")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "text-embedding-v4")
RERANK_MODEL = os.getenv("RERANK_MODEL", "qwen3-rerank")
COURSE_BASE_URL = os.getenv("COURSE_BASE_URL", "")
COURSE_MODEL = os.getenv("COURSE_MODEL", "qwen2.5:7b")


def _read_official_api_txt() -> tuple[str | None, str | None]:
    for parent in [Path.cwd(), *Path.cwd().parents]:
        for api_file in parent.glob("*api.txt"):
            text = api_file.read_text(encoding="utf-8", errors="ignore")
            key_match = re.search(r"sk-[A-Za-z0-9_-]+", text)
            base_match = re.search(r"https?://\S+", text)
            if key_match:
                return key_match.group(0), (base_match.group(0).rstrip("/") if base_match else None)
    return None, None


def get_llm_config() -> tuple[str | None, str, str]:
    key = os.getenv("LLM_API_KEY")
    base_url = os.getenv("LLM_BASE_URL", LLM_BASE_URL)
    if not key:
        file_key, file_base_url = _read_official_api_txt()
        key = file_key
        base_url = file_base_url or base_url
    return key, base_url.rstrip("/"), os.getenv("LLM_MODEL", LLM_MODEL)


def chat_completion(messages: list[dict], temperature: float = 0.2) -> tuple[str, str, str]:
    if COURSE_BASE_URL:
        try:
            resp = requests.post(f"{COURSE_BASE_URL.rstrip('/')}/chat/completions", json={
                "model": COURSE_MODEL,
                "messages": messages,
                "stream": False,
                "temperature": temperature,
            }, timeout=45)
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"], COURSE_MODEL, "course"
        except Exception:
            pass

    key, base_url, model = get_llm_config()
    if key:
        try:
            resp = requests.post(f"{base_url}/chat/completions", headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            }, json={
                "model": model,
                "messages": messages,
                "stream": False,
                "temperature": temperature,
            }, timeout=60)
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"], model, "dashscope"
        except Exception:
            pass

    return "", "local-extractive", "local"


def stream_chat_completion(messages: list[dict]):
    key, base_url, model = get_llm_config()
    if not key:
        yield b'data: {"choices":[{"delta":{"content":"API key is not configured."}}]}\n'
        yield b"data: [DONE]\n"
        return

    with requests.post(f"{base_url}/chat/completions", headers={
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }, json={
        "model": model,
        "messages": messages,
        "stream": True,
    }, stream=True, timeout=60) as resp:
        for raw_line in resp.iter_lines(chunk_size=1):
            if raw_line:
                yield raw_line + b"\n"


def stream_chat_content(messages: list[dict], temperature: float = 0.2):
    key, base_url, model = get_llm_config()
    if not key:
        yield "API key is not configured.", model, "local"
        return

    with requests.post(f"{base_url}/chat/completions", headers={
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }, json={
        "model": model,
        "messages": messages,
        "stream": True,
        "temperature": temperature,
    }, stream=True, timeout=60) as resp:
        resp.raise_for_status()
        for raw_line in resp.iter_lines(chunk_size=1):
            if not raw_line:
                continue
            line = raw_line.decode("utf-8").strip()
            if not line.startswith("data: "):
                continue
            data = line[len("data: "):]
            if data == "[DONE]":
                break
            payload = json.loads(data)
            delta = payload.get("choices", [{}])[0].get("delta", {})
            content = delta.get("content")
            if content:
                yield content, model, "dashscope"


def embed_texts(texts: list[str]) -> tuple[list[list[float]], str, str]:
    key, base_url, _ = get_llm_config()
    if not key:
        return [], "", ""
    resp = requests.post(f"{base_url}/embeddings", headers={
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }, json={
        "model": os.getenv("EMBEDDING_MODEL", EMBEDDING_MODEL),
        "input": texts,
    }, timeout=60)
    resp.raise_for_status()
    data = resp.json()["data"]
    ordered = sorted(data, key=lambda item: item["index"])
    return [item["embedding"] for item in ordered], os.getenv("EMBEDDING_MODEL", EMBEDDING_MODEL), "dashscope"


def _rerank_error_message(resp: requests.Response) -> str:
    try:
        data = resp.json()
    except Exception:
        return f"HTTP {resp.status_code}"
    error = data.get("error") if isinstance(data.get("error"), dict) else {}
    code = data.get("code") or error.get("code") or f"HTTP {resp.status_code}"
    message = data.get("message") or error.get("message") or ""
    if code == "Arrearage":
        return "Arrearage: 账号欠费或额度不可用"
    if code in {"InvalidApiKey", "InvalidAuthentication", "Unauthorized"}:
        return f"{code}: API Key 无效或权限不足"
    return f"{code}: {message[:180]}" if message else str(code)


def rerank_texts(query: str, documents: list[str], top_n: int | None = None) -> tuple[list[tuple[int, float]], str, str, str]:
    key, base_url, _ = get_llm_config()
    if not key or not documents:
        reason = "api_key_missing" if not key else "no_documents"
        return [], os.getenv("RERANK_MODEL", RERANK_MODEL), "local", reason

    rerank_base = os.getenv("RERANK_BASE_URL", "")
    if not rerank_base:
        rerank_base = base_url.replace("/compatible-mode/v1", "/compatible-api/v1")
    model = os.getenv("RERANK_MODEL", RERANK_MODEL)
    payload = {
        "model": model,
        "query": query,
        "documents": documents,
        "top_n": top_n or len(documents),
        "return_documents": False,
    }
    try:
        resp = requests.post(f"{rerank_base.rstrip('/')}/reranks", headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        }, json=payload, timeout=45)
        if not resp.ok:
            return [], model, "local", _rerank_error_message(resp)
        data = resp.json()
    except Exception as exc:
        return [], model, "local", f"{type(exc).__name__}: {str(exc)[:180]}"

    raw_results = data.get("results") or data.get("output", {}).get("results", [])
    results = []
    for item in raw_results:
        index = item.get("index")
        score = item.get("relevance_score", item.get("score"))
        if index is not None and score is not None:
            results.append((int(index), float(score)))
    results.sort(key=lambda item: item[1], reverse=True)
    return results, model, "dashscope-rerank", ""

from typing import List, Optional

from pydantic import BaseModel


class Message(BaseModel):
    role: str
    content: str


class Conversation(BaseModel):
    messages: List[Message]


class ConversationResponseUsage(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class ConversationResponseChoice(BaseModel):
    index: int
    message: Message
    finish_reason: Optional[str]


class ConversationResponse(BaseModel):
    id: str
    object: str
    created: int
    model: str
    system_fingerprint: str
    choices: List[ConversationResponseChoice]
    usage: ConversationResponseUsage


class PaperChunk(BaseModel):
    chunk_id: int
    paper_id: int
    paper_title: str
    page: int
    chunk_index: int = 0
    section_title: str = ""
    section_path: str = ""
    block_type: str = "paragraph"
    content: str


class PaperMetadata(BaseModel):
    paper_id: int
    title: str
    authors: str = ""
    abstract: str = ""
    keywords: str = ""
    venue: str = ""
    publish_year: Optional[int] = None
    metadata_text: str = ""
    source_url: str = ""
    arxiv_id: str = ""


class PaperSearchRequest(BaseModel):
    question: str
    chunks: List[PaperChunk]
    papers: List[PaperMetadata] = []
    top_k: int = 5
    recommendation_top_k: int = 18
    messages: List[Message] = []
    candidate_paper_ids: List[int] = []
    use_full_papers: bool = False


class PaperVectorDeleteRequest(BaseModel):
    chunk_ids: List[int] = []


class PaperSearchPassage(BaseModel):
    paper_id: int
    paper_title: str
    chunk_id: int
    page: int
    chunk_index: int = 0
    section_title: str = ""
    section_path: str = ""
    block_type: str = "paragraph"
    content: str
    score: float


class PaperRanking(BaseModel):
    paper_id: int
    paper_title: str
    score: float
    passage_count: int
    top_sections: List[str] = []


class RerankStatus(BaseModel):
    enabled: bool = False
    model: str = ""
    provider: str = ""
    reason: str = ""
    candidate_count: int = 0


class PaperSearchResponse(BaseModel):
    answer: str
    passages: List[PaperSearchPassage]
    paper_rankings: List[PaperRanking] = []
    rerank_status: RerankStatus = RerankStatus()
    used_model: Optional[str] = None
    provider: Optional[str] = None

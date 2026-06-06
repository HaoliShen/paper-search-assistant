from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class UserBase(BaseModel):
    username: str
    email: str
    first_name: str
    last_name: str


class UserCreate(UserBase):
    password: str
    is_superuser: bool = False
    admin_key: str = ""


class UserStatusUpdate(BaseModel):
    is_active: bool


class User(UserBase):
    is_active: bool
    is_superuser: bool

    class Config:
        # orm_mode = True
        from_attributes = True

class UserList(BaseModel):
    total: int
    users: List[User]


class ChatRequest(BaseModel):
    prompt: str


class ChatResponse(BaseModel):
    response: str


class ChatMessage(BaseModel):
    role: str
    content: str


class PaperChunk(BaseModel):
    id: int
    paper_id: int
    page: int
    chunk_index: int
    section_title: str = ""
    section_path: str = ""
    block_type: str = "paragraph"
    content: str

    class Config:
        from_attributes = True


class Paper(BaseModel):
    id: int
    title: str
    authors: str = ""
    source_filename: str
    document_type: str = "pdf"
    file_path: str = ""
    source_url: str = ""
    arxiv_id: str = ""
    abstract: str = ""
    keywords: str = ""
    venue: str = ""
    publish_year: Optional[int] = None
    metadata_text: str = ""
    uploaded_at: datetime

    class Config:
        from_attributes = True


class PaperDetail(Paper):
    chunks: List[PaperChunk] = []


class PaperList(BaseModel):
    total: int
    papers: List[Paper]


class PaperSearchRequest(BaseModel):
    question: str
    top_k: int = 5
    recommendation_top_k: int = 18
    messages: List[ChatMessage] = []
    candidate_paper_ids: List[int] = []
    use_full_papers: bool = False


class PaperImportRequest(BaseModel):
    url: str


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
    papers: List[Paper]
    passages: List[PaperSearchPassage]
    paper_rankings: List[PaperRanking] = []
    rerank_status: RerankStatus = RerankStatus()
    used_model: Optional[str] = None
    provider: Optional[str] = None

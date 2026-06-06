from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    username = Column(String(50), unique=True)
    email = Column(String(256), unique=True, index=True)
    first_name = Column(String(128))
    last_name = Column(String(128))
    hashed_password = Column(String(256))
    is_active = Column(Boolean, default=True)
    is_superuser = Column(Boolean, default=False)


class Paper(Base):
    __tablename__ = "papers"

    id = Column(Integer, primary_key=True)
    title = Column(String(256), index=True)
    authors = Column(String(512), default="")
    source_filename = Column(String(256))
    document_type = Column(String(32), default="pdf")
    file_path = Column(String(512), default="")
    source_url = Column(String(1024), default="")
    arxiv_id = Column(String(64), default="")
    abstract = Column(Text, default="")
    keywords = Column(Text, default="")
    venue = Column(String(256), default="")
    publish_year = Column(Integer, nullable=True)
    metadata_text = Column(Text, default="")
    uploaded_at = Column(DateTime, default=datetime.utcnow)

    chunks = relationship("PaperChunk", back_populates="paper", cascade="all, delete-orphan")


class PaperChunk(Base):
    __tablename__ = "paper_chunks"

    id = Column(Integer, primary_key=True)
    paper_id = Column(Integer, ForeignKey("papers.id"), index=True)
    page = Column(Integer, default=1)
    chunk_index = Column(Integer, default=0)
    section_title = Column(String(512), default="")
    section_path = Column(String(1024), default="")
    block_type = Column(String(64), default="paragraph")
    content = Column(Text)

    paper = relationship("Paper", back_populates="chunks")

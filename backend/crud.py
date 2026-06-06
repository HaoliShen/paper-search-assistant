from sqlalchemy.orm import Session

import models, schemas

from security import get_password_hash


def get_user(db: Session, user_id: int):
    return db.query(models.User).filter(models.User.id == user_id).first()


def get_user_by_username(db: Session, username: str):
    return db.query(models.User).filter(models.User.username == username).first()


def get_user_by_email(db: Session, email: str):
    return db.query(models.User).filter(models.User.email == email).first()


def get_users(db: Session, skip: int = 0, limit: int = 100):
    return db.query(models.User).offset(skip).limit(limit).all()


def count_users(db: Session):
    return db.query(models.User).count()


def create_user(db: Session, user: schemas.UserCreate):
    hashed_password = get_password_hash(user.password)
    db_user = models.User(
        username=user.username,
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        hashed_password=hashed_password,
        is_superuser=user.is_superuser,
        is_active=True,
    )
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user


def set_user_active(db: Session, user: models.User, is_active: bool):
    user.is_active = is_active
    db.commit()
    db.refresh(user)
    return user


def set_user_superuser(db: Session, user: models.User, is_superuser: bool):
    user.is_superuser = is_superuser
    db.commit()
    db.refresh(user)
    return user


def delete_user(db: Session, user: models.User):
    db.delete(user)
    db.commit()


def create_paper(
        db: Session,
        title: str,
        authors: str,
        source_filename: str,
        abstract: str,
        chunks: list[dict],
        document_type: str = "pdf",
        file_path: str = "",
        source_url: str = "",
        arxiv_id: str = "",
        keywords: str = "",
        venue: str = "",
        publish_year: int | None = None,
        metadata_text: str = "",
):
    db_paper = models.Paper(
        title=title,
        authors=authors,
        source_filename=source_filename,
        document_type=document_type,
        file_path=file_path,
        source_url=source_url,
        arxiv_id=arxiv_id,
        abstract=abstract,
        keywords=keywords,
        venue=venue,
        publish_year=publish_year,
        metadata_text=metadata_text,
    )
    db.add(db_paper)
    db.flush()
    for chunk in chunks:
        db.add(models.PaperChunk(
            paper_id=db_paper.id,
            page=chunk["page"],
            chunk_index=chunk["chunk_index"],
            section_title=chunk.get("section_title", ""),
            section_path=chunk.get("section_path", ""),
            block_type=chunk.get("block_type", "paragraph"),
            content=chunk["content"],
        ))
    db.commit()
    db.refresh(db_paper)
    return db_paper


def get_papers(db: Session, skip: int = 0, limit: int = 100):
    return db.query(models.Paper).order_by(models.Paper.uploaded_at.desc()).offset(skip).limit(limit).all()


def count_papers(db: Session):
    return db.query(models.Paper).count()


def get_paper(db: Session, paper_id: int):
    return db.query(models.Paper).filter(models.Paper.id == paper_id).first()


def delete_paper(db: Session, paper: models.Paper):
    db.delete(paper)
    db.commit()


def get_all_chunks(db: Session):
    return db.query(models.PaperChunk, models.Paper).join(models.Paper).all()

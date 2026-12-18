
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.resume_tailoring import ResumeTailoring
from app.schemas.resume_tailoring import ResumeTailoringResult


def save_resume_tailoring(
    db: Session,
    resume_id: int,
    job_id: int,
    analysis_id: int,
    tailoring_result: ResumeTailoringResult,
    model_name: str,
) -> ResumeTailoring:
    """
    Save a generated resume-tailoring result.

    The caller is responsible for committing or rolling back.
    """

    record = ResumeTailoring(
        resume_id=resume_id,
        job_id=job_id,
        analysis_id=analysis_id,
        tailoring_result=tailoring_result.model_dump(mode="json"),
        model_name=model_name,
    )

    db.add(record)
    db.flush()
    db.refresh(record)

    return record


def get_resume_tailoring_history(
    db: Session,
    resume_id: int,
    page: int = 1,
    page_size: int = 10,
) -> list[ResumeTailoring]:
    """
    Retrieve paginated tailoring history for a resume.
    """

    if page < 1:
        raise ValueError("Page must be greater than or equal to 1.")

    if page_size < 1 or page_size > 100:
        raise ValueError("Page size must be between 1 and 100.")

    offset = (page - 1) * page_size

    statement = (
        select(ResumeTailoring)
        .where(ResumeTailoring.resume_id == resume_id)
        .order_by(
            ResumeTailoring.created_at.desc(),
            ResumeTailoring.id.desc(),
        )
        .offset(offset)
        .limit(page_size)
    )

    return list(db.scalars(statement).all())

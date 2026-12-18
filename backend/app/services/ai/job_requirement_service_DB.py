
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.job_requirement_analysis import JobRequirementAnalysis
from app.schemas.job_requirement_analysis import JobRequirementResult


def get_latest_job_requirement_analysis(
    db: Session,
    job_id: int,
) -> JobRequirementAnalysis | None:

    statement = (
        select(JobRequirementAnalysis)
        .where(JobRequirementAnalysis.job_id == job_id)
        .order_by(
            JobRequirementAnalysis.analysis_version.desc(),
            JobRequirementAnalysis.id.desc(),
        )
        .limit(1)
    )

    return db.scalar(statement)


def save_job_requirement_analysis(
    db: Session,
    job_id: int,
    source_hash: str,
    requirement_data: JobRequirementResult,
    model_name: str | None = None,
) -> JobRequirementAnalysis:

    latest_version = db.scalar(
        select(func.max(JobRequirementAnalysis.analysis_version))
        .where(JobRequirementAnalysis.job_id == job_id)
    )

    record = JobRequirementAnalysis(
        job_id=job_id,
        analysis_version=(latest_version or 0) + 1,
        source_hash=source_hash,
        requirement_data=requirement_data.model_dump(mode="json"),
        model_name=model_name,
    )

    db.add(record)
    db.flush()
    db.refresh(record)

    return record


def get_job_requirement_analysis_history(
    db: Session,
    job_id: int,
    page: int = 1,
    page_size: int = 10,
) -> list[JobRequirementAnalysis]:

    if page < 1:
        raise ValueError("Page must be greater than or equal to 1.")

    if page_size < 1 or page_size > 100:
        raise ValueError("Page size must be between 1 and 100.")

    offset = (page - 1) * page_size

    statement = (
        select(JobRequirementAnalysis)
        .where(JobRequirementAnalysis.job_id == job_id)
        .order_by(
            JobRequirementAnalysis.analysis_version.desc(),
            JobRequirementAnalysis.id.desc(),
        )
        .offset(offset)
        .limit(page_size)
    )

    return list(db.scalars(statement).all())

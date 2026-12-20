
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.resume_job_match import ResumeJobMatch


def save_resume_job_match(
    db: Session,
    *,
    resume_id: int,
    job_id: int,
    analysis_id: int,
    job_requirement_analysis_id: int,
    match_result: dict,
    ai_explanation: dict | None = None,
    ai_explanation_status: str = "skipped",
    model_name: str | None = None,
) -> ResumeJobMatch:
    """
    Persist a resume-to-job matching result.

    The caller owns the transaction and must commit or roll back.
    """

    if ai_explanation_status not in {"completed", "failed", "skipped"}:
        raise ValueError("Invalid AI explanation status.")

    record = ResumeJobMatch(
        resume_id=resume_id,
        job_id=job_id,
        analysis_id=analysis_id,
        job_requirement_analysis_id=job_requirement_analysis_id,
        match_result=match_result,
        ai_explanation=ai_explanation,
        ai_explanation_status=ai_explanation_status,
        model_name=model_name,
    )

    db.add(record)
    db.flush()
    db.refresh(record)

    return record


def get_resume_job_match_by_id(
    db: Session,
    *,
    match_id: int,
    resume_id: int,
) -> ResumeJobMatch | None:
    """Retrieve a specific match belonging to a resume."""

    statement = select(ResumeJobMatch).where(
        ResumeJobMatch.id == match_id,
        ResumeJobMatch.resume_id == resume_id,
    )

    return db.scalar(statement)


def get_latest_resume_job_match(
    db: Session,
    *,
    resume_id: int,
    job_id: int,
) -> ResumeJobMatch | None:
    """Retrieve the latest saved match for a resume and job."""

    statement = (
        select(ResumeJobMatch)
        .where(
            ResumeJobMatch.resume_id == resume_id,
            ResumeJobMatch.job_id == job_id,
        )
        .order_by(
            desc(ResumeJobMatch.created_at),
            desc(ResumeJobMatch.id),
        )
        .limit(1)
    )

    return db.scalar(statement)

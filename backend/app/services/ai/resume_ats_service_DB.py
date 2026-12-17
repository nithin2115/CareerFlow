
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.resume_ats_analysis import ResumeATSAnalysis
from app.schemas.resume_ats import ResumeATSAnalysisResponse


def save_ats_evaluation(
    db: Session,
    evaluation: ResumeATSAnalysisResponse,
) -> ResumeATSAnalysis:
    """
    Save or update deterministic ATS evaluation.

    One ATS evaluation is maintained per resume analysis version.
    Existing AI feedback is preserved during deterministic updates.
    """

    existing_evaluation = db.scalar(
        select(ResumeATSAnalysis).where(
            ResumeATSAnalysis.analysis_id == evaluation.analysis_id
        )
    )

    evaluation_data = {
        "resume_id": evaluation.resume_id,
        "analysis_id": evaluation.analysis_id,
        "ats_score": evaluation.ats_score,
        "sections": evaluation.sections.model_dump(mode="json"),
        "parsing_checks": evaluation.parsing_checks.model_dump(mode="json"),
        "recommendations": evaluation.recommendations,
        "evaluated_at": evaluation.evaluated_at,
    }

    if existing_evaluation:
        for field, value in evaluation_data.items():
            setattr(existing_evaluation, field, value)

        db.flush()
        db.refresh(existing_evaluation)

        return existing_evaluation

    ats_record = ResumeATSAnalysis(**evaluation_data)

    db.add(ats_record)
    db.flush()
    db.refresh(ats_record)

    return ats_record


def get_ats_evaluation(
    db: Session,
    analysis_id: int,
) -> ResumeATSAnalysis | None:
    """Retrieve ATS evaluation for a resume analysis version."""

    return db.scalar(
        select(ResumeATSAnalysis).where(
            ResumeATSAnalysis.analysis_id == analysis_id
        )
    )


def get_resume_ats_history(
    db: Session,
    resume_id: int,
) -> list[ResumeATSAnalysis]:
    """Retrieve ATS evaluation history for a resume."""

    statement = (
        select(ResumeATSAnalysis)
        .where(ResumeATSAnalysis.resume_id == resume_id)
        .order_by(ResumeATSAnalysis.evaluated_at.desc())
    )

    return list(db.scalars(statement).all())


def update_ats_ai_feedback(
    db: Session,
    analysis_id: int,
    feedback: dict[str, Any] | None,
    status: str,
) -> ResumeATSAnalysis | None:
    """
    Update AI feedback without changing deterministic ATS results.

    If feedback is None, preserve previously saved feedback.
    """

    if status not in {"pending", "completed", "failed"}:
        raise ValueError("Invalid AI feedback status.")

    ats_record = get_ats_evaluation(db, analysis_id)

    if ats_record is None:
        return None

    if feedback is not None:
        ats_record.ai_feedback = feedback

    ats_record.ai_feedback_status = status

    db.flush()
    db.refresh(ats_record)

    return ats_record

from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.resume_quality import ResumeQuality
from app.schemas.resume_quality import ResumeQualityCheckResponse
from app.schemas.resume_quality_ai import ResumeQualityAIFeedback

def save_quality_evaluation(db: Session,evaluation: ResumeQualityCheckResponse) -> ResumeQuality:

    existing_evaluation = db.scalar(
        select(ResumeQuality).where(
            ResumeQuality.analysis_id == evaluation.analysis_id
        )
    )

    evaluation_data = {
        "resume_id": evaluation.resume_id,
        "analysis_id": evaluation.analysis_id,
        "completeness_score": evaluation.completeness_score,
        "sections": evaluation.sections.model_dump(mode="json"),
        "recommendations": evaluation.recommendations,
    }

    if existing_evaluation:
        for field, value in evaluation_data.items():
            setattr(existing_evaluation, field, value)

        db.flush()
        db.refresh(existing_evaluation)

        return existing_evaluation

    quality_record = ResumeQuality(**evaluation_data)

    db.add(quality_record)
    db.flush()
    db.refresh(quality_record)

    return quality_record


def get_quality_evaluation(db: Session,analysis_id: int) -> ResumeQuality | None:

    return db.scalar(
        select(ResumeQuality).where(
            ResumeQuality.analysis_id == analysis_id
        )
    )

def get_resume_quality_history(db: Session,resume_id: int) -> list[ResumeQuality]:

    statement = (
        select(ResumeQuality)
        .where(ResumeQuality.resume_id == resume_id)
        .order_by(ResumeQuality.evaluated_at.desc())
    )

    return list(db.scalars(statement).all())

def update_resume_quality_ai_feedback(
    db: Session,
    analysis_id: int,
    feedback: ResumeQualityAIFeedback | None,
    status: str,
) -> ResumeQuality | None:
    """
    Update AI feedback without changing deterministic evaluation data.
    """

    if status not in {"pending", "completed", "failed"}:
        raise ValueError("Invalid AI feedback status.")

    quality_record = get_quality_evaluation(db, analysis_id)

    if quality_record is None:
        return None
 
 # feedback=None. We want to preserve the previous successful feedback when a retry fails.
    if feedback is not None:
        quality_record.ai_feedback = feedback.model_dump(mode="json")  

    quality_record.ai_feedback_status = status

    db.flush()
    db.refresh(quality_record)

    return quality_record


from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.resume_comparison import ResumeComparison
from app.schemas.resume_comparison import (
    ResumeComparisonAISummary,
    ResumeComparisonResult,
)


def save_resume_comparison(
    db: Session,
    comparison_result: ResumeComparisonResult,
    ai_summary: ResumeComparisonAISummary | None = None,
    ai_summary_status: str = "pending",
    model_name: str | None = None,
) -> ResumeComparison:
    """
    Save a resume comparison.

    The caller is responsible for committing or rolling back.
    """

    if ai_summary_status not in {"pending", "completed", "failed"}:
        raise ValueError("Invalid AI summary status.")

    if ai_summary_status == "completed" and ai_summary is None:
        raise ValueError(
            "AI summary is required when status is completed."
        )

    record = ResumeComparison(
        old_resume_id=comparison_result.old_resume_id,
        new_resume_id=comparison_result.new_resume_id,
        old_analysis_id=comparison_result.old_analysis_id,
        new_analysis_id=comparison_result.new_analysis_id,
        comparison_result=comparison_result.model_dump(mode="json"),
        ai_summary=(
            ai_summary.model_dump(mode="json")
            if ai_summary is not None
            else None
        ),
        ai_summary_status=ai_summary_status,
        model_name=model_name,
    )

    db.add(record)
    db.flush()
    db.refresh(record)

    return record


def update_resume_comparison_ai_summary(
    db: Session,
    comparison_id: int,
    ai_summary: ResumeComparisonAISummary | None,
    status: str,
    model_name: str | None = None,
) -> ResumeComparison | None:
    """
    Update AI summary without changing deterministic comparison data.
    """

    if status not in {"pending", "completed", "failed"}:
        raise ValueError("Invalid AI summary status.")

    if status == "completed" and ai_summary is None:
        raise ValueError(
            "AI summary is required when status is completed."
        )

    record = get_resume_comparison_by_id(db, comparison_id)

    if record is None:
        return None

    # Preserve a previously successful summary if a retry fails.
    if ai_summary is not None:
        record.ai_summary = ai_summary.model_dump(mode="json")

    record.ai_summary_status = status

    if model_name is not None:
        record.model_name = model_name

    db.flush()
    db.refresh(record)

    return record


def get_resume_comparison_by_id(
    db: Session,
    comparison_id: int,
) -> ResumeComparison | None:
    """Retrieve one saved comparison by its ID."""

    return db.get(ResumeComparison, comparison_id)


def get_resume_comparison_history(
    db: Session,
    resume_id: int,
    page: int = 1,
    page_size: int = 10,
) -> list[ResumeComparison]:
    """
    Retrieve paginated comparisons involving a resume.

    Includes comparisons where the resume is either the old
    or the new resume. Historical analysis comparisons are
    also included.
    """

    if page < 1:
        raise ValueError(
            "Page must be greater than or equal to 1."
        )

    if page_size < 1 or page_size > 100:
        raise ValueError(
            "Page size must be between 1 and 100."
        )

    offset = (page - 1) * page_size

    statement = (
        select(ResumeComparison)
        .where(
            or_(
                ResumeComparison.old_resume_id == resume_id,
                ResumeComparison.new_resume_id == resume_id,
            )
        )
        .order_by(
            ResumeComparison.created_at.desc(),
            ResumeComparison.id.desc(),
        )
        .offset(offset)
        .limit(page_size)
    )

    return list(db.scalars(statement).all())

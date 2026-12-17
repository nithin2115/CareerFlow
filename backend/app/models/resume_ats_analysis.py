
from datetime import datetime
from typing import Any, TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base import Base

if TYPE_CHECKING:
    from app.models.resume import Resume
    from app.models.resume_analysis import ResumeAnalysis


class ResumeATSAnalysis(Base):
    __tablename__ = "resume_ats_analyses"

    __table_args__ = (
        UniqueConstraint(
            "analysis_id",
            name="uq_resume_ats_analysis_analysis",
        ),
        CheckConstraint(
            "ats_score >= 0 AND ats_score <= 100",
            name="ck_resume_ats_score_range",
        ),
        CheckConstraint(
            "ai_feedback_status IN ('pending', 'completed', 'failed')",
            name="ck_resume_ats_ai_feedback_status",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )

    resume_id: Mapped[int] = mapped_column(
        ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    analysis_id: Mapped[int] = mapped_column(
        ForeignKey("resume_analyses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    ats_score: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    sections: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
    )

    parsing_checks: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
    )

    recommendations: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
    )

    ai_feedback: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    ai_feedback_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
        server_default=text("'pending'"),
    )

    evaluated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    resume: Mapped["Resume"] = relationship(
        "Resume",
        back_populates="ats_evaluations",
    )

    analysis: Mapped["ResumeAnalysis"] = relationship(
        "ResumeAnalysis",
        back_populates="ats_evaluation",
    )

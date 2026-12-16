from datetime import datetime
from typing import Any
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
from typing import TYPE_CHECKING 
if TYPE_CHECKING :
    from app.models.resume import Resume
    from app.models.resume_analysis import ResumeAnalysis
class ResumeQuality(Base):
    __tablename__ = "resume_quality"

    __table_args__ = (
        UniqueConstraint(
            "analysis_id",
            name="uq_resume_quality_analysis",
        ),
        CheckConstraint(
            "completeness_score >= 0 AND completeness_score <= 100",
            name="ck_resume_quality_score_range",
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

    completeness_score: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    sections: Mapped[dict[str, Any]] = mapped_column(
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
    back_populates="quality_evaluations",
)

    analysis: Mapped["ResumeAnalysis"] = relationship(
    "ResumeAnalysis",
    back_populates="quality_evaluation",
)
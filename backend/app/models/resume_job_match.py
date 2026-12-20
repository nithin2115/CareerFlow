
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base

class ResumeJobMatch(Base):
    __tablename__ = "resume_job_matches"

    __table_args__ = (
        CheckConstraint(
            "resume_id > 0",
            name="ck_resume_job_matches_resume_id_positive",
        ),
        CheckConstraint(
            "job_id > 0",
            name="ck_resume_job_matches_job_id_positive",
        ),
        Index(
            "ix_resume_job_matches_resume_created",
            "resume_id",
            "created_at",
        ),
        Index(
            "ix_resume_job_matches_job_created",
            "job_id",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    resume_id: Mapped[int] = mapped_column(
        ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
    )

    job_id: Mapped[int] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"),
        nullable=False,
    )

    analysis_id: Mapped[int] = mapped_column(
        ForeignKey("resume_analyses.id", ondelete="CASCADE"),
        nullable=False,
    )

    job_requirement_analysis_id: Mapped[int] = mapped_column(
        ForeignKey(
            "job_requirement_analyses.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    match_result: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
    )

    ai_explanation: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    ai_explanation_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="skipped",
    )

    model_name: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

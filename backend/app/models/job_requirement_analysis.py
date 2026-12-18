
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base


class JobRequirementAnalysis(Base):
    __tablename__ = "job_requirement_analyses"

    __table_args__ = (
        UniqueConstraint(
            "job_id",
            "analysis_version",
            name="uq_job_requirement_analysis_version",
        ),
        CheckConstraint(
            "analysis_version >= 1",
            name="ck_job_requirement_analysis_version_positive",
        ),
        Index(
            "ix_job_requirement_analyses_job_created",
            "job_id",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )

    job_id: Mapped[int] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    analysis_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    source_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )

    requirement_data: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
    )

    model_name: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
